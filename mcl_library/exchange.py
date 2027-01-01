"""Versioned exchange format for local catalogs (mcl-exchange/0.1), version history and verified backups.

Layout of an exchange directory:
  records.jsonl.gz   one JSON record per line (UTF-8), gzip
  manifest.json      written LAST: schema, counts, sha256 of the uncompressed records and of the .gz file

Only snapshot 'local' is exported: research snapshots carry third-party text whose redistribution is not reviewed.
Importing treats the directory as untrusted: sizes are capped (also after decompression), every record is validated,
identity is recomputed from original_key + package hash, absolute or parent paths are rejected, and declared signals
are kept as declarations of the exporter (inspection says so). Nothing in a record is executed or followed.

JSON is parsed strictly (F05-004-R1, finding F-13): each line is read with a byte limit before it is parsed; nesting is
measured before parsing, outside strings (quotes and escapes respected); duplicate keys at any level, NaN, Infinity and
numbers that overflow to infinity are refused; a bad record is rejected with a fixed reason code (its text is never
echoed) and the scan goes on with the next line. The hashes prove integrity against the manifest, not authenticity:
anyone can write a consistent exchange.

A record of another kind (an MCP server, a plugin...) has the same fields: `path` ends in the name of its manifest, which is what says its
kind, and `skill_md_sha256` is the digest of that file. A version of MCL that only knows skills rejects that record with BAD_PATH.
"""
import gzip, hashlib, json, math, os, re, secrets, sqlite3, stat, sys, time, zlib
from pathlib import Path

from . import quiet
from . import skills_import as si

_CODE = Path(__file__).resolve().parents[1] / 'code'
if str(_CODE) not in sys.path:
    sys.path.insert(0, str(_CODE))
import db_identity as dbi  # noqa: E402
import migrate  # noqa: E402  (already a dependency of mcl_library through library.py)

_MIGRATIONS = _CODE / 'migrations'

SCHEMA = 'mcl-exchange/0.1'
MAX_MANIFEST = 64 * 1024
MAX_GZ = 512 * 1024 * 1024
MAX_RAW = 2 * 1024 * 1024 * 1024
MAX_LINE = 64 * 1024
MAX_RECORDS = 2_000_000
MAX_REJECTED = 10_000   # each rejection is kept in memory and written: 620 bytes of gzip could ask for two million
FIELDS = ('source_id', 'original_key', 'name', 'summary', 'path', 'license', 'declared_ref', 'signals',
          'skill_md_sha256', 'package_sha256', 'consulted_at')
_HEX64 = re.compile(r'[0-9a-f]{64}')
_SIGNAL = re.compile(r'static:[a-z_]{1,64}')
_ABS = re.compile(r'^([A-Za-z]:|[\\/]|~)|(^|[\\/])\.\.([\\/]|$)')
_TS = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z')


class ExchangeError(Exception):
    pass


class LeftInPlace(ExchangeError):
    """The same refusal, plus the names of the temporary files that stayed: they repeat the name of the destination."""


MAX_DEPTH = 16  # a record is an object holding one list of strings (depth 2); the manifest has depth 2


class StrictJSONError(ValueError):
    """A JSON document refused by strict_loads. ``code`` is a fixed reason; the input text is never included."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _pairs(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise StrictJSONError('DUPLICATE_KEY')
    return dict(pairs)


def _finite(text):
    v = float(text)
    if not math.isfinite(v):  # 1e999 becomes inf without ever reaching parse_constant
        raise StrictJSONError('NON_FINITE_NUMBER')
    return v


def _constant(name):
    raise StrictJSONError('NON_FINITE_NUMBER')  # NaN, Infinity, -Infinity


def _too_deep(text, limit):
    """Nesting deeper than ``limit``, counted outside strings (quotes and backslash escapes respected), BEFORE parsing.
    Linear; a line with no more openers than the limit (any line of a normal record) is not even walked."""
    if text.count('[') + text.count('{') <= limit:
        return False
    depth, in_str, esc = 0, False, False
    for ch in text:
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch == '[' or ch == '{':
            depth += 1
            if depth > limit:
                return True
        elif ch == ']' or ch == '}':
            depth -= 1
    return False


def _has_lone_surrogate(value):
    """True if any string of the parsed document (object keys included) holds a UTF-16 surrogate code point
    (U+D800..U+DFFF). Valid UTF-8 bytes never decode to one; only a JSON escape such as \\ud800 written without its
    pair produces it, and such a string cannot be encoded as UTF-8 (by SQLite, a file or a hash) later. A properly
    paired escape (\\ud83d\\ude00) decodes to ONE supplementary character and is accepted. Iterative; the depth is
    already bounded by _too_deep."""
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            if not v.isascii() and any('\ud800' <= ch <= '\udfff' for ch in v):
                return True
        elif isinstance(v, dict):
            stack.extend(v.keys())
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
    return False


def strict_loads(data, max_depth=MAX_DEPTH):
    """Parse one JSON document strictly. Raises StrictJSONError with one of: NOT_JSON (not UTF-8 or not JSON),
    JSON_TOO_DEEP, DUPLICATE_KEY, NON_FINITE_NUMBER, INVALID_UNICODE (F05-004-R1.1, GPT-R1-04: a lone surrogate
    escape in any key or value; checked here so every later step only ever sees encodable text)."""
    doc = _strict_parse(data, max_depth)
    if _has_lone_surrogate(doc):
        raise StrictJSONError('INVALID_UNICODE')
    return doc


def _strict_parse(data, max_depth):
    try:
        text = bytes(data).decode('utf-8') if isinstance(data, (bytes, bytearray)) else data
    except UnicodeDecodeError:
        raise StrictJSONError('NOT_JSON') from None
    if _too_deep(text, max_depth):
        raise StrictJSONError('JSON_TOO_DEEP')
    try:
        return json.loads(text, object_pairs_hook=_pairs, parse_float=_finite, parse_constant=_constant)
    except StrictJSONError:
        raise
    except RecursionError:  # defence in depth: the pre-check should already have refused it
        raise StrictJSONError('JSON_TOO_DEEP') from None
    except ValueError:
        raise StrictJSONError('NOT_JSON') from None


def _ro(db):
    """Read-only connection to an existing library. The URI is percent-encoded (F05-004 fix): a raw `file:{path}` let
    '#' or '%XX' in a path open ANOTHER file read-write-create, so backup copied an empty database as 'ok'."""
    p = Path(db)
    if not p.is_file():
        raise ExchangeError('library not found')
    c = sqlite3.connect(p.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        c.execute('PRAGMA schema_version').fetchone()
    except sqlite3.Error as e:  # any other problem is told by whoever reads next
        if quiet.is_interrupted_write(e):
            c.close()
            raise ExchangeError(quiet.INTERRUPTED) from None
    return c


def _sha_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def export(db, out_dir):
    """Write the local snapshot of `db` to a NEW directory. Returns the manifest."""
    out = Path(out_dir)
    if out.exists():
        raise ExchangeError('the export directory already exists; MCL never overwrites it')
    if not out.parent.is_dir():
        raise ExchangeError('the parent folder of the export directory does not exist')
    tmp = out.with_name('.partial-' + out.name)
    if tmp.exists():
        raise ExchangeError('a partial export from an interrupted run exists next to the target; remove it first')
    c = _ro(db)  # before anything is created: a library that cannot be opened leaves no .partial- folder behind
    raw_h, n = hashlib.sha256(), 0
    try:
        tmp.mkdir()
        q = ("SELECT o.source_id,o.original_key,o.name,o.summary,o.path,o.license,o.declared_ref,o.risk_json,"
             "(SELECT digest FROM hashes WHERE observation_id=o.id AND method IN ('local-skill-md-sha256','local-manifest-sha256')),"
             "(SELECT digest FROM hashes WHERE observation_id=o.id AND method='local-package-sha256-v1'),"
             "o.consulted_at FROM observations o JOIN source_files f ON f.id=o.file_id "
             "WHERE o.snapshot='local' ORDER BY o.id")
        with gzip.open(tmp / 'records.jsonl.gz', 'wb', compresslevel=6) as gz:
            for r in c.execute(q):
                rec = dict(zip(FIELDS, (r[0], r[1], r[2], r[3], r[4], r[5], r[6], json.loads(r[7] or '[]'), r[8], r[9], r[10])))
                line = (json.dumps(rec, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')
                raw_h.update(line); gz.write(line); n += 1
    finally:
        c.close()
    manifest = {'schema': SCHEMA, 'created_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'snapshot': 'local',
                'records': n, 'records_sha256': raw_h.hexdigest(), 'gz_sha256': _sha_file(tmp / 'records.jsonl.gz'),
                'fields': list(FIELDS),
                'rights': 'Each record keeps the license DECLARED by its source; not verified. Review before sharing.'}
    (tmp / 'manifest.json').write_text(json.dumps(manifest, indent=1), encoding='utf-8')
    os.replace(tmp, out)  # the directory only appears complete
    return manifest


def _check_record(rec):
    if not isinstance(rec, dict) or set(rec) != set(FIELDS):
        return 'FIELDS_MISMATCH'
    for k in ('source_id', 'original_key', 'name', 'summary', 'path', 'license', 'declared_ref', 'consulted_at'):
        if not isinstance(rec[k], str):
            return f'BAD_TYPE:{k}'
    if not rec['original_key'].startswith('local:') or len(rec['original_key']) > 600:
        return 'BAD_ORIGINAL_KEY'
    if not all(isinstance(rec[k], str) and _HEX64.fullmatch(rec[k]) for k in ('package_sha256', 'skill_md_sha256')):
        return 'BAD_HASH'
    if rec['source_id'] != 'L-' + hashlib.sha256((rec['original_key'] + '\0' + rec['package_sha256']).encode()).hexdigest()[:24]:
        return 'SOURCE_ID_MISMATCH'
    if _ABS.search(rec['path']) or len(rec['path']) > 1000 or not (rec['path'].endswith('SKILL.md') or si.kind_of(rec['path'])):
        return 'BAD_PATH'
    if not isinstance(rec['signals'], list) or len(rec['signals']) > 32 or not all(isinstance(s, str) and _SIGNAL.fullmatch(s) for s in rec['signals']):
        return 'BAD_SIGNALS'
    if rec['declared_ref'] and not si._TOKEN.fullmatch(rec['declared_ref']):
        return 'BAD_DECLARED_REF'
    if not _TS.fullmatch(rec['consulted_at']):
        return 'BAD_TIMESTAMP'
    return None


def scan_exchange(src):
    """Preview an exchange directory: verify manifest, hashes and every record. Pure read."""
    try:
        return _scan_exchange(src)
    except (gzip.BadGzipFile, EOFError, zlib.error):  # its hash can agree with the manifest: one hand writes both
        raise ExchangeError('records.jsonl.gz is not a complete gzip file') from None


def _scan_exchange(src):
    src = Path(src)
    man_p, gz_p = src / 'manifest.json', src / 'records.jsonl.gz'
    if not man_p.is_file():
        raise ExchangeError('manifest.json missing: not a complete exchange (an interrupted export never has one)')
    if man_p.stat().st_size > MAX_MANIFEST or not gz_p.is_file() or gz_p.stat().st_size > MAX_GZ:
        raise ExchangeError('manifest or records file missing or too large')
    try:
        man = strict_loads(man_p.read_bytes())
    except StrictJSONError as e:
        raise ExchangeError(f'manifest.json is not valid UTF-8 JSON ({e.code})') from None
    if not isinstance(man, dict) or man.get('schema') != SCHEMA or man.get('snapshot') != 'local' or man.get('fields') != list(FIELDS):
        raise ExchangeError(f'unsupported exchange (expected {SCHEMA}, snapshot local, the documented fields)')
    count = man.get('records')
    if not isinstance(count, int) or isinstance(count, bool) or not 0 <= count <= MAX_RECORDS:
        raise ExchangeError('manifest record count invalid')
    if _sha_file(gz_p) != man.get('gz_sha256'):
        raise ExchangeError('records.jsonl.gz does not match the manifest hash')
    report = {'root_label': 'exchange', 'scan_rules': SCHEMA, 'accepted': [], 'rejected': [], 'skipped': []}
    raw_h, total, n, seen = hashlib.sha256(), 0, 0, set()
    with gzip.open(gz_p, 'rb') as gz:
        while True:
            line = gz.readline(MAX_LINE + 1)
            if not line:
                break
            n += 1; total += len(line)
            raw_h.update(line)
            too_long = len(line) > MAX_LINE
            while too_long and not line.endswith(b'\n'):  # drain the rest of an overlong line in chunks: one line = one record
                line = gz.readline(MAX_LINE + 1)
                if not line:
                    break
                total += len(line); raw_h.update(line)
                if total > MAX_RAW:
                    break
            if total > MAX_RAW or n > MAX_RECORDS:
                raise ExchangeError('decompressed records exceed the size limit')
            if len(report['rejected']) >= MAX_REJECTED:
                raise ExchangeError(f'more than {MAX_REJECTED} records are not valid; this exchange was not read to the end')
            loc = f'record {n}'
            if too_long or not line.endswith(b'\n'):
                report['rejected'].append({'locator': loc, 'reason': 'LINE_TOO_LONG_OR_UNTERMINATED'}); continue
            try:
                rec = strict_loads(line)
            except StrictJSONError as e:  # a fixed code, never the line: the record is rejected, the scan goes on
                report['rejected'].append({'locator': loc, 'reason': e.code}); continue
            bad = _check_record(rec)
            if bad:
                report['rejected'].append({'locator': loc, 'reason': bad}); continue
            if rec['source_id'] in seen:
                report['rejected'].append({'locator': loc, 'reason': 'DUPLICATE_IN_EXCHANGE'}); continue
            seen.add(rec['source_id'])
            kind = si.kind_of(rec['path']) or 'skill'            # by the name of its file, as in a folder: a record cannot say another one
            report['accepted'].append({
                'locator': si.clean(rec['path'], 1000), 'original_key': rec['original_key'], 'source_id': rec['source_id'],
                'name': si.clean(rec['name'], si.MAX_NAME) or 'unnamed', 'summary': si.clean(rec['summary'], si.MAX_SUMMARY),
                'license': si.clean(rec['license'], 200) or 'UNKNOWN', 'declared_ref': rec['declared_ref'],
                'skill_md_sha256': rec['skill_md_sha256'], 'package_sha256': rec['package_sha256'], 'package_bytes': 0,
                'signals': sorted(set(rec['signals'])), 'flags': ['SIGNALS_DECLARED_BY_EXCHANGE'], **({} if kind == 'skill' else {'kind': kind})})
    if n != man['records'] or raw_h.hexdigest() != man.get('records_sha256'):
        raise ExchangeError('record count or content hash differs from the manifest (truncated or altered exchange)')
    report['plan_sha256'] = si.plan_sha256(report)  # every applied field (F05-004-R1, F-11), as for directory imports
    report['counts'] = {k: len(report[k]) for k in ('accepted', 'rejected', 'skipped')}
    by_reason = {}
    for r in report['rejected']:
        by_reason[r['reason']] = by_reason.get(r['reason'], 0) + 1
    report['rejected_by_reason'] = dict(sorted(by_reason.items()))
    report['authenticity'] = 'NOT_VERIFIED: the hashes match the manifest (integrity); nothing proves who wrote it'
    return report


EXCHANGE_INSPECTION = ['exchange:' + SCHEMA, 'signals_declared_by_exporter', 'package_not_rescanned']


def versions(db, key_or_id):
    """Read-only history of one place (original_key) in the local snapshot, oldest first, with field changes."""
    c = _ro(db)
    try:
        key = key_or_id
        if key_or_id.startswith('mcl:obs:local:'):
            r = c.execute("SELECT original_key FROM observations WHERE snapshot='local' AND source_id=?", (key_or_id.split(':', 3)[3],)).fetchone()
            if not r:
                raise ExchangeError('observation not found in the local snapshot')
            key = r[0]
        rows = c.execute(
            "SELECT o.source_id,o.consulted_at,o.declared_ref,o.license,o.risk_json,o.name,o.summary,"
            "(SELECT digest FROM hashes WHERE observation_id=o.id AND method='local-package-sha256-v1'),f.member "
            "FROM observations o JOIN source_files f ON f.id=o.file_id WHERE o.snapshot='local' AND o.original_key=? ORDER BY o.id", (key,)).fetchall()
    finally:
        c.close()
    out, prev = [], None
    for sid, at, ref, lic, risk, name, summ, pkg, batch in rows:
        v = {'id': 'mcl:obs:local:' + sid, 'imported_at': at, 'batch': batch, 'declared_ref': ref or None, 'license': lic,
             'signals': json.loads(risk or '[]'), 'package_sha256': pkg}
        if prev:
            v['changed'] = [k for k, a, b in (('content', prev['package_sha256'], pkg), ('declared_ref', prev['declared_ref'], ref or None),
                                               ('license', prev['license'], lic), ('signals', prev['signals'], v['signals']),
                                               ('name', prev['_name'], name), ('description', prev['_summary'], summ)) if a != b]
        v['_name'], v['_summary'] = name, summ
        out.append(v); prev = v
    for v in out:
        v.pop('_name'); v.pop('_summary')
    return {'original_key': key, 'versions': out,
            'note': 'A change is not an improvement; signals of one version do not carry over to another.'}


_REPARSE = 0x400               # FILE_ATTRIBUTE_REPARSE_POINT
_NAME_SURROGATE = 0x20000000   # reparse tags that point to another path (symbolic links, junctions)
_TMP_SUFFIXES = ('', '-journal', '-wal', '-shm')


def _is_link(path, st):
    """Symbolic link or junction (a name-surrogate reparse point), judged from lstat: never followed."""
    if stat.S_ISLNK(st.st_mode) or os.path.isjunction(path):
        return True
    return bool(getattr(st, 'st_file_attributes', 0) & _REPARSE and getattr(st, 'st_reparse_tag', 0) & _NAME_SURROGATE)


def _link_on_the_way(directory):
    """True if ``directory`` or one of its parents (below the drive root) is a symbolic link or junction."""
    for d in (directory, *directory.parents):
        if d.parent == d:
            break
        try:
            if _is_link(d, os.lstat(d)):
                return True
        except OSError:
            return True  # an unreadable step of the path is not trusted
    return False


def _copy(src_conn, dst_conn):
    """The SQLite backup API in one step: every page of the source snapshot the read transaction holds."""
    src_conn.backup(dst_conn)


_TMP_ATTEMPTS = 8


def new_file_destination(dest, what):
    """The absolute path where ``what`` ('backup', 'restored library') may be created, or ExchangeError. Nothing may
    exist under that name (lstat: a dangling link counts), its folder must be a real directory with no link on the way,
    and no SQLite side file may be waiting next to it: SQLite plays a stale -wal or -journal of that name back over the
    new file the first time it is opened (S01: `backup` answered verified and the file then showed other rows, or was
    damaged)."""
    dest = Path(os.path.abspath(dest))
    if os.name == 'nt' and ':' in dest.name:
        raise ExchangeError(f'the name of the {what} may not contain ":" (Windows would hide it inside another file)')
    if os.path.lexists(dest):
        raise ExchangeError(f'{what} destination exists; MCL never overwrites it')
    try:
        pst = os.lstat(dest.parent)
    except OSError:
        raise ExchangeError(f'the folder of the {what} does not exist') from None
    if not stat.S_ISDIR(pst.st_mode) or _link_on_the_way(dest.parent):
        raise ExchangeError(f'the folder of the {what} must be a real directory with no symbolic link or junction on the way')
    waiting = side_files(dest)
    if waiting:
        raise ExchangeError(f'side files of another database are waiting next to the {what} ({", ".join(waiting)}): SQLite '
                            'would apply them to the new file; move them away or choose another name')
    for suffix in _TMP_SUFFIXES[1:]:
        if dest.name.lower().endswith(suffix) and os.path.lexists(str(dest)[:-len(suffix)]):
            raise ExchangeError(f'the name of the {what} is the {suffix} side file of an existing database')
    return dest


def side_files(path):
    """Suffixes of the SQLite side files (-journal, -wal, -shm) that exist next to ``path``."""
    return [s for s in _TMP_SUFFIXES[1:] if os.path.lexists(str(path) + s)]


def _create_own_temp(parent, stem, kind='backup'):
    """F05-004-R1.1 (GPT-R1-03). Create the temporary file of this call and PROVE it is ours: a random name in
    ``parent``, created with O_EXCL, whose (st_dev, st_ino) is taken from the open descriptor. A name is given up,
    without opening or removing anything, if the file or any SQLite side file of that name (-journal, -wal, -shm)
    already exists, before or right after the creation; up to _TMP_ATTEMPTS names are tried.
    Returns (path, owned identity)."""
    for _ in range(_TMP_ATTEMPTS):
        tmp = parent / f'.{stem}.mcl-{kind}-{secrets.token_hex(16)}.tmp'
        if any(os.path.lexists(str(tmp) + s) for s in _TMP_SUFFIXES):
            continue  # someone else's name, or a leftover: never opened, never removed
        try:
            fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_BINARY', 0), 0o600)
        except FileExistsError:
            continue
        try:
            st = os.fstat(fd)
        finally:
            os.close(fd)
        owned = (st.st_dev, st.st_ino)
        if any(os.path.lexists(str(tmp) + s) for s in _TMP_SUFFIXES[1:]):
            _remove_owned(tmp, owned)  # a side file appeared meanwhile: give this name up
            continue
        return tmp, owned
    raise ExchangeError('no free temporary name next to the %s after %d attempts; nothing was written'
                        % (kind, _TMP_ATTEMPTS))


def _is_owned(path, owned):
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(st.st_mode) and not _is_link(path, st) and (st.st_dev, st.st_ino) == owned


def _remove_owned(tmp, owned):
    """Remove the temporary file of this call only if it is still the very file created (same st_dev and st_ino, a
    regular file, not a link). SQLite side files of that name are NEVER removed: creating the main file exclusively
    does not prove who created them. Returns the names left in place (to be reported, not hidden)."""
    kept = []
    if _is_owned(tmp, owned):
        try:
            os.unlink(tmp)
        except OSError:
            kept.append(Path(tmp).name)
    elif os.path.lexists(tmp):
        kept.append(Path(tmp).name)
    kept += [Path(tmp).name + s for s in _TMP_SUFFIXES[1:] if os.path.lexists(str(tmp) + s)]
    return kept


def _library_problems(conn):
    """F05-004-R1.1 (GPT-R1-02): why the database behind ``conn`` is NOT a store this backup supports, as fixed codes
    ([] = compatible with the MCL catalog/library profile of its version, which is not authenticity). The migration
    ledger must be consistent (code/migrate.py status rules) and the structure must match the profile derived from
    MCL's own SQL for that version (1 = code/001.sql, 2 = + migration 002). Run inside the caller's read snapshot."""
    try:
        migrate.status(conn, _MIGRATIONS)
    except ValueError:
        return ['SCHEMA_STATE']
    return migrate.profile_problems(conn, _MIGRATIONS) + (['TRIGGER'] if dbi.trigger_digest(conn) else [])


def _identity_of_file(path):
    """Logical identity of a database FILE, read through a new read-only connection in one read transaction, with its
    profile problems (the copy is checked on its own, not only for being equal to the library)."""
    c = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        c.execute('BEGIN')
        ok = c.execute('PRAGMA integrity_check').fetchone()[0]
        ident = dbi.identity(c)
        problems = _library_problems(c)
        c.execute('COMMIT')
        return ok, ident, problems
    finally:
        c.close()


def _publish(tmp, dest, owned, what='backup'):
    """Give the verified temporary file its final name WITHOUT ever replacing an existing file: a hard link fails
    if ``dest`` exists. Where hard links are unavailable, Windows rename also fails if ``dest`` exists; elsewhere
    the backup is refused rather than risk an overwrite (os.replace is never used). Afterwards ``dest`` must be the
    very file that was verified (same st_dev/st_ino) and the temporary name is removed only if it is still ours."""
    linked = True
    try:
        os.link(tmp, dest)
    except FileExistsError:
        raise ExchangeError(f'{what} destination exists; MCL never overwrites it') from None
    except OSError:
        if os.name != 'nt':
            raise ExchangeError(f'this file system cannot publish the {what} without risking an overwrite') from None
        try:
            os.rename(tmp, dest)
        except FileExistsError:
            raise ExchangeError(f'{what} destination exists; MCL never overwrites it') from None
        linked = False
    if not _is_owned(dest, owned):
        raise ExchangeError(f'the {what} name does not point to the verified copy after publishing (changed by '
                            'another process?); do not use it')
    if not linked:
        return []
    if not _is_owned(tmp, owned):
        return ['the temporary name no longer points to the verified copy; it was left in place']
    try:
        os.unlink(tmp)
    except OSError:
        return [f'the temporary copy could not be removed after publishing; it is a duplicate of the {what}']
    return []


def backup(db, dest):
    """Verified copy of a library into a NEW file (F05-004-R1, finding F-08).

    1. The library must be an existing regular file (links are not followed) whose header is SQLite, that passes
       integrity_check, has a consistent migration ledger and is compatible with the MCL catalog/library profile of
       its version (F05-004-R1.1: structure derived from MCL's own SQL; table names alone are not enough). All of
       this is checked BEFORE anything is created. Compatible with a profile is not authenticity.
    2. ``dest`` must not exist (lstat: a dangling link, the library itself or an alias of it counts as existing) and
       its folder must be a real directory with no symbolic link or junction on the way. No -wal, -shm or -journal of
       that name may be waiting there (new_file_destination).
    3. One read transaction on the library holds a consistent snapshot: its logical identity (code/db_identity.py)
       and the page copy (SQLite backup API) come from that same snapshot.
    4. The copy goes to a temporary file created exclusively (O_EXCL) with an unpredictable name in the same folder,
       is switched to journal_mode=DELETE, closed, and re-opened read-only: its identity (schema, user_version,
       row counts per table, typed content digest) must equal the library's and the copy must pass the same profile
       check on its own. An empty or different copy fails.
    5. Publication never overwrites (hard link, or Windows rename; never os.replace) and the final name must then
       be the verified file (same st_dev/st_ino). On any failure only the temporary file this call PROVABLY created
       (O_EXCL, same st_dev/st_ino) is removed; a name whose file or SQLite side file already existed is never used,
       and side files are never removed (F05-004-R1.1, GPT-R1-03): they are reported as left in place.

    Limits: no protection against a hostile process of the same user changing paths between the checks and their
    use; no promise of durability across a power loss; a hash says nothing about authenticity.
    """
    src = Path(db)
    try:
        sst = os.lstat(src)
    except OSError:
        raise ExchangeError('library not found') from None
    if _is_link(src, sst) or not stat.S_ISREG(sst.st_mode):
        raise ExchangeError('the library must be a regular file (links are not followed)')
    try:
        dbi.read_header(src)
    except (dbi.IdentityError, OSError) as e:
        raise ExchangeError(f'the library is not usable: {e}') from None
    dest = new_file_destination(dest, 'backup')
    parent = dest.parent
    conn = _ro(src)
    tmp, owned, dst, published, warnings = None, None, None, False, []
    try:
        try:
            conn.execute('BEGIN')
            if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ExchangeError('the library fails its integrity check; nothing was written')
            src_ident = dbi.identity(conn)
            src_problems = _library_problems(conn)
        except sqlite3.DatabaseError:
            raise ExchangeError('the library cannot be read as an SQLite database; nothing was written') from None
        if src_problems:  # F05-004-R1.1 (GPT-R1-02): table NAMES alone were accepted before
            raise ExchangeError('the file is not compatible with the MCL library profile of its version ('
                                + ', '.join(src_problems[:8]) + '); nothing was written')
        tmp, owned = _create_own_temp(parent, dest.name)  # F05-004-R1.1: ownership proven, not assumed
        dst = sqlite3.connect(os.fspath(tmp))
        _copy(conn, dst)
        dst.execute('PRAGMA journal_mode=DELETE').fetchall()
        dst.close()
        dst = None
        conn.execute('COMMIT')
        ok, tmp_ident, tmp_problems = _identity_of_file(tmp)
        problems = ([] if ok == 'ok' else ['integrity_check of the copy is not ok']) + dbi.differences(src_ident, tmp_ident)
        problems += ['profile: ' + p for p in tmp_problems[:8]]
        if problems:
            raise ExchangeError('the copy does not match the library (' + '; '.join(problems) + '); nothing was published')
        sha = _sha_file(tmp)
        if side_files(dest):  # again: the copy may have taken minutes
            raise ExchangeError('side files of another database appeared next to the backup; nothing was published')
        warnings += _publish(tmp, dest, owned)
        published = True
    except BaseException as e:
        if dst is not None:
            try:
                dst.close()
            except sqlite3.Error:
                pass
        kept = _remove_owned(tmp, owned) if owned is not None and not published else []
        if kept:
            note = ('left in place (not proven to be created by this backup): ' + ', '.join(kept))
            if isinstance(e, ExchangeError):
                raise LeftInPlace(f'{e}; {note}') from None
            e.add_note(note)
        raise
    finally:
        conn.close()
    if src_ident['rows_total'] == 0:
        warnings.append('the library has no rows')
    return {'backup': dest.name, 'sha256': sha, 'integrity_check': 'ok', 'verified': True,
            'identity': {k: src_ident[k] for k in ('user_version', 'schema_sha256', 'tables', 'rows_total', 'content_sha256')},
            'verification': 'same schema, user_version, row counts per table and content digest as the library, read in '
                            'one snapshot; a hash is not authenticity',
            'warnings': warnings,
            'restore': 'python -m mcl_library restore BACKUP NEW_LIBRARY --sha256 SHA (a new file; MCL never overwrites a library)'}
