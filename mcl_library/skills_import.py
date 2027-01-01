"""Local skill import (write side). Standard library only.

Reads SKILL.md packages from directories the user names explicitly, analyses them statically and stores them as
observations of snapshot 'local'. Nothing found in a package is executed, extracted, followed or interpreted as an
instruction: archives are reported and skipped, symlinks/junctions/reparse points are never followed, files are read
with size caps and strict UTF-8, and no absolute path of the user's machine is stored (only <root label>/<relative>).

Identity: original_key = 'local:<root label>/<relative dir>' (one place); source_id = 'L-' + 24 hex of
sha256(original_key + package hash) (one place at one content). Re-importing unchanged content is a no-op; changed
content becomes a new observation of the same original_key; equal content at another place stays a separate
observation (no merging by name or content).

Other kinds (MCP servers, plugins, hooks, language servers, commands) are found on the same walk and read by manifests.py. Their place is
the one of their manifest: original_key = 'local:<root label>/<relative path of the manifest>'. What is said here of a skill does not change.
"""
import hashlib, hmac, json, os, re, sqlite3, stat, time, unicodedata
from pathlib import Path

SCAN_RULES = 'mcl-static-v2'  # v2 (S01): hidden_unicode covers every character of _HIDDEN; the other signals are the same
SKILL_FILE = 'SKILL.md'
KINDS = ('skill', 'mcp_server', 'plugin', 'hook', 'lsp_server', 'command')
SKILL_METHOD, MANIFEST_METHOD = 'local-skill-md-sha256', 'local-manifest-sha256'   # digest of the main file: only a skill has the first one
MAX_SKILL_BYTES = 256 * 1024
MAX_FRONTMATTER = 16 * 1024
MAX_PACKAGE_FILES = 500
MAX_PACKAGE_BYTES = 32 * 1024 * 1024
MAX_WALK_ENTRIES = 50_000
MAX_DEPTH = 10
MAX_NAME = 128
MAX_SUMMARY = 2000
ARCHIVE_EXT = {'.zip', '.tar', '.gz', '.tgz', '.bz2', '.xz', '.7z', '.rar', '.skill', '.whl', '.jar'}
SCRIPT_EXT = {'.sh', '.bash', '.zsh', '.ps1', '.psm1', '.bat', '.cmd', '.py', '.js', '.mjs', '.cjs', '.ts', '.rb', '.pl', '.php'}
BINARY_EXT = {'.exe', '.dll', '.so', '.dylib', '.bin', '.msi', '.com', '.scr'}
_REPARSE = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
# Characters without a glyph of their own (format controls, fillers, variation selectors, tags): they can carry text that
# the model reads and the person does not see. Written as escapes, so that this line can be reviewed.
_HIDDEN = re.compile('[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164'
                     '\ufe00-\ufe0f\ufeff\uffa0\ufff9-\ufffb\U000e0000-\U000e0fff]')
_EMOJI_FORM = re.compile('([^\ufe00-\ufe0f])[\ufe0e\ufe0f](?![\ufe00-\ufe0f])')   # one selector after a character: how an emoji is written
_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')
_TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:+#/@-]{0,63}')
_LABEL = re.compile(r'[^A-Za-z0-9._-]+')
_REMOVE_ITEM = re.compile(r'(?i)remove-item\s+')
_RECURSE = re.compile(r'(?i)-recurse')


def _remove_item_recurse(text):
    """True exactly when the F05-002 pattern ``(?i)remove-item\\s+[^\\n]*-recurse`` matches, in linear time.

    F05-004-R1 (finding F-14): that pattern backtracked over the rest of the line once per 'remove-item' and took
    quadratic time on one long line (about 5 s for 256 KiB). Same meaning: after 'remove-item' and a run of whitespace
    (which may cross line breaks), '-recurse' must appear before the next line break. Each such line segment is searched
    at most once: a later 'remove-item' whose whitespace ends inside a segment already searched without success cannot
    match either, so it is skipped."""
    searched_to = -1
    for m in _REMOVE_ITEM.finditer(text):
        start = m.end()
        if start <= searched_to:
            continue
        end = text.find('\n', start)
        end = len(text) if end < 0 else end
        if _RECURSE.search(text, start, end):
            return True
        searched_to = end
    return False


class _DestructiveCommand:
    """static:destructive_command: the three linear branches of the F05-002 regex plus _remove_item_recurse."""
    _RX = re.compile(r'(?i)\brm\s+-rf\s+[/~]|\bdel\s+/[sq]|\bformat\s+[a-z]:')

    def search(self, text):
        return bool(self._RX.search(text)) or _remove_item_recurse(text)


SIGNALS = (  # static text observations, never verdicts
    ('static:shell_pipe_to_interpreter', re.compile(r'(?i)(curl|wget|iwr|invoke-webrequest)[^\n|]{0,200}\|\s*(sh|bash|zsh|iex|python|pwsh|powershell)\b')),
    ('static:destructive_command', _DestructiveCommand()),
    ('static:encoded_command', re.compile(r'(?i)(powershell|pwsh)[^\n]{0,40}\s-e(nc(odedcommand)?)?\s+[A-Za-z0-9+/=]{20,}|base64\s+(-d|--decode)')),
    ('static:prompt_injection_phrase', re.compile(r'(?i)ignore (all |any )?(previous|prior|above) instructions|disregard (the )?(system|previous)|reveal (the )?system prompt')),
    ('static:network_url', re.compile(r'(?i)\bhttps?://')),
    ('static:credentials_mentioned', re.compile(r'(?i)\b(api[_-]?key|secret|token|password|private[_-]?key|\.env)\b')),
    ('static:hooks_mentioned', re.compile(r'(?i)\b(hooks?|pretooluse|posttooluse|settings\.json)\b')),
    ('static:allowed_tools_declared', re.compile(r'(?im)^allowed-tools\s*:')),
)


MANIFEST_SIGNALS = (  # what the manifest of another kind says that it would do or ask for (manifests.py). Not verdicts either
    'static:program_declared', 'static:remote_address_declared', 'static:secret_requested', 'static:secret_value_written', 'static:acts_on_events')


def kind_of(path):
    """The kind of a capability by the name of its main file, or None. The only rule: scan() uses it, and an exchange says no other thing.
    SKILL.md is written like that. The other names count in any capitals: Windows opens hooks/hooks.json when the file is Hooks/Hooks.json."""
    if path.split('/')[-1] == SKILL_FILE:
        return 'skill'
    *folders, name = path.lower().split('/')
    above = folders[-1] if folders else ''
    if name == 'plugin.json' and above == '.claude-plugin':
        return 'plugin'
    if name == 'hooks.json' and above == 'hooks':
        return 'hook'
    if name in ('server.json', 'manifest.json', '.mcp.json'):
        return 'mcp_server'
    if name == '.lsp.json':
        return 'lsp_server'
    return 'command' if name.endswith('.md') and ('.claude', 'commands') in zip(folders, folders[1:]) else None


class ImportRefused(Exception):
    """The whole operation is refused (bad arguments, unsafe library, plan mismatch)."""


class PlanShaError(ImportRefused):
    """--apply refused because of --plan-sha (F05-004-R1, finding F-11). ``reason`` is one of PLAN_SHA_REQUIRED,
    PLAN_SHA_FORMAT, PLAN_SHA_DUPLICATE, PLAN_SHA_MISMATCH."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


# Every field apply() writes from an accepted entry. Before F05-004-R1 the plan covered only (source_id, package_sha256),
# so an exchange whose names or summaries were edited (hashes recomputed) still matched the preview.
PLAN_FIELDS = ('source_id', 'original_key', 'locator', 'name', 'summary', 'license', 'declared_ref', 'signals',
               'skill_md_sha256', 'package_sha256', 'package_bytes')
_PLAN_SHA = re.compile(r'[0-9a-f]{64}')


def plan_sha256(report):
    """sha256 of everything apply() would write from ``report``: every applied field of every accepted entry, in order,
    and the rejections it records (locator, reason). Plan format 'mcl-plan/2'. An entry that is not a skill adds its kind
    and what it declares."""
    plan = {'plan': 'mcl-plan/2', 'accepted': [[a[f] for f in PLAN_FIELDS] + ([a['kind'], a.get('declares', [])] if 'kind' in a else [])
                                               for a in report['accepted']],
            'rejected': [[r['locator'], r['reason']] for r in report['rejected']]}
    return _sha(json.dumps(plan, separators=(',', ':'), ensure_ascii=True).encode())


def check_plan_sha(report, given):
    """Refuse (PlanShaError) unless ``given`` is ONE well-formed plan_sha256 equal to the plan recomputed from ``report``
    itself (not the value stored in it). ``given`` may be a string or the list argparse collects."""
    if isinstance(given, (list, tuple)):
        if len(given) > 1:
            raise PlanShaError('PLAN_SHA_DUPLICATE', '--plan-sha was given more than once; give only the one of the preview')
        given = given[0] if given else None
    if not given:
        raise PlanShaError('PLAN_SHA_REQUIRED', '--apply needs --plan-sha with the plan_sha256 printed by the preview; '
                                                'run the preview (without --apply) first')
    if not isinstance(given, str) or not _PLAN_SHA.fullmatch(given):
        raise PlanShaError('PLAN_SHA_FORMAT', '--plan-sha must be the 64 lowercase hexadecimal characters printed by the preview')
    if not hmac.compare_digest(given, plan_sha256(report)):
        raise PlanShaError('PLAN_SHA_MISMATCH', 'what would be applied changed since the preview (plan_sha256 differs); '
                                                'preview again and review it')


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def clean(text, limit):
    text = unicodedata.normalize('NFC', _CONTROL.sub(' ', _HIDDEN.sub('', text)))
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:limit]


def _is_link_or_reparse(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & _REPARSE)


def parse_frontmatter(text):
    """Minimal YAML subset: top-level 'key: value' pairs, quoted scalars and '>'/'|' blocks. Returns (dict, body, error)."""
    if not text.startswith('---'):
        return {}, text, 'FRONTMATTER_MISSING'
    lines = text.split('\n')
    if lines[0].strip() != '---':
        return {}, text, 'FRONTMATTER_MALFORMED'
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == '---'), None)
    if end is None:
        return {}, text, 'FRONTMATTER_UNTERMINATED'
    block = '\n'.join(lines[1:end])
    if len(block) > MAX_FRONTMATTER:
        return {}, text, 'FRONTMATTER_TOO_LARGE'
    meta, key, folded = {}, None, None
    for ln in lines[1:end]:
        if folded is not None and (ln.startswith((' ', '\t')) or not ln.strip()):
            meta[key] = (meta[key] + ' ' + ln.strip()).strip(); continue
        folded = None
        m = re.match(r'^([A-Za-z0-9_-]{1,64})\s*:\s*(.*)$', ln)
        if not m:
            key = None; continue  # nested or unsupported structure: ignored, never evaluated
        key, val = m.group(1).lower(), m.group(2).strip()
        if val in ('>', '|', '>-', '|-', '>+', '|+'):
            meta[key], folded = '', True; continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in '"\'':
            val = val[1:-1]
        meta[key] = val
    return meta, '\n'.join(lines[end + 1:]), None


def _walk(root, report, others):
    """Yield (relative dir parts, absolute dir) of every directory that holds a SKILL.md, without following links. The files
    with the name of another manifest go to ``others`` as (relative dir parts, name)."""
    seen = 0
    stack = [(root, ())]
    while stack:
        d, rel = stack.pop()
        try:
            with os.scandir(d) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError as e:
            report['rejected'].append({'locator': '/'.join(rel) or '.', 'reason': 'UNREADABLE_DIRECTORY', 'detail': type(e).__name__}); continue
        has_skill = False
        for e in entries:
            seen += 1
            if seen > MAX_WALK_ENTRIES:
                raise ImportRefused(f'more than {MAX_WALK_ENTRIES} entries under the import root: name a narrower directory')
            loc = '/'.join(rel + (e.name,))
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                report['rejected'].append({'locator': loc, 'reason': 'UNREADABLE_ENTRY'}); continue
            if _is_link_or_reparse(st):
                report['skipped'].append({'locator': loc, 'reason': 'LINK_OR_REPARSE_POINT_NOT_FOLLOWED'}); continue
            if stat.S_ISDIR(st.st_mode):
                if e.name in ('.git', 'node_modules', '__pycache__'):
                    continue
                if len(rel) + 1 > MAX_DEPTH:
                    report['skipped'].append({'locator': loc, 'reason': 'TOO_DEEP'}); continue
                stack.append((Path(e.path), rel + (e.name,)))
            elif e.name == SKILL_FILE:
                has_skill = True
            elif kind_of(loc) or ('/' + loc).lower().endswith('/.claude-plugin/marketplace.json'):
                others.append((rel, e.name))
            elif Path(e.name).suffix.lower() in ARCHIVE_EXT and not rel:
                report['skipped'].append({'locator': loc, 'reason': 'ARCHIVE_NOT_EXTRACTED'})
        if has_skill:
            yield rel, d


def _package(d):
    """Hash every regular file of the package (bounded, links not followed). Returns (files, signals, error)."""
    files, total, sig = [], 0, set()
    stack = [(d, ())]
    while stack:
        cur, rel = stack.pop()
        with os.scandir(cur) as it:
            for e in sorted(it, key=lambda e: e.name):
                st = e.stat(follow_symlinks=False)
                r = rel + (e.name,)
                if _is_link_or_reparse(st):
                    sig.add('static:link_in_package_not_followed'); continue
                if stat.S_ISDIR(st.st_mode):
                    if len(r) > MAX_DEPTH:  # left out, two different packages would have one digest
                        return None, sig, 'PACKAGE_TOO_DEEP'
                    stack.append((Path(e.path), r)); continue
                if not stat.S_ISREG(st.st_mode):
                    continue
                ext = Path(e.name).suffix.lower()
                if ext in SCRIPT_EXT:
                    sig.add('static:scripts_present')
                if ext in BINARY_EXT:
                    sig.add('static:binaries_present')
                if ext in ARCHIVE_EXT:
                    sig.add('static:archives_present_not_extracted')
                total += st.st_size
                if len(files) >= MAX_PACKAGE_FILES or total > MAX_PACKAGE_BYTES:
                    return None, sig, 'PACKAGE_TOO_LARGE'
                h = hashlib.sha256()
                with open(e.path, 'rb') as fh:
                    for chunk in iter(lambda: fh.read(1 << 16), b''):
                        h.update(chunk)
                files.append(('/'.join(r), st.st_size, h.hexdigest()))
    files.sort()
    return files, sig, None


def scan(root, label=None):
    """Preview: what would be imported from `root`. Pure read; returns a JSON-serialisable report with plan_sha256."""
    root = Path(root)
    try:
        rst = os.stat(root, follow_symlinks=False)
    except OSError:
        raise ImportRefused('import root does not exist or is not readable')
    if _is_link_or_reparse(rst) or not stat.S_ISDIR(rst.st_mode):
        raise ImportRefused('import root must be a real directory (not a link, junction or file)')
    label = _LABEL.sub('_', label or root.resolve().name).strip('._-')[:64] or 'import'
    report = {'root_label': label, 'scan_rules': SCAN_RULES, 'accepted': [], 'rejected': [], 'skipped': []}
    others = []
    for rel, d in _walk(root, report, others):
        rel_dir = '/'.join(rel)
        locator = f'{label}/{rel_dir}/{SKILL_FILE}' if rel_dir else f'{label}/{SKILL_FILE}'
        try:
            raw_path = Path(d) / SKILL_FILE
            st = os.stat(raw_path, follow_symlinks=False)
            if st.st_size > MAX_SKILL_BYTES:
                report['rejected'].append({'locator': locator, 'reason': 'SKILL_MD_TOO_LARGE', 'bytes': st.st_size}); continue
            raw = raw_path.read_bytes()
        except OSError:
            report['rejected'].append({'locator': locator, 'reason': 'UNREADABLE_FILE'}); continue
        try:
            text = raw.decode('utf-8-sig').replace('\r\n', '\n')
        except UnicodeDecodeError:
            report['rejected'].append({'locator': locator, 'reason': 'NOT_UTF8'}); continue
        if '\x00' in text:
            report['rejected'].append({'locator': locator, 'reason': 'BINARY_CONTENT'}); continue
        meta, body, ferr = parse_frontmatter(text)
        if ferr in ('FRONTMATTER_MALFORMED', 'FRONTMATTER_UNTERMINATED', 'FRONTMATTER_TOO_LARGE'):
            report['rejected'].append({'locator': locator, 'reason': ferr}); continue
        try:
            files, sig, perr = _package(d)
        except OSError:
            report['rejected'].append({'locator': locator, 'reason': 'UNREADABLE_PACKAGE'}); continue
        if perr:
            report['rejected'].append({'locator': locator, 'reason': perr}); continue
        flags = []
        if ferr:
            flags.append(ferr)
        name = clean(str(meta.get('name', '')), MAX_NAME)
        if not name:
            name = clean(rel[-1] if rel else label, MAX_NAME); flags.append('NAME_FROM_DIRECTORY')
        from .manifests import without_keys  # here and not above: it reads JSON with exchange.py, which imports this module
        summary = clean(without_keys(clean(str(meta.get('description', '')), MAX_SUMMARY)), MAX_SUMMARY)      # as of any other kind
        if not summary:
            flags.append('DESCRIPTION_MISSING')
        if _HIDDEN.search(_EMOJI_FORM.sub(r'\1', text)):
            sig.add('static:hidden_unicode')
        for code, rx in SIGNALS:
            if rx.search(text):
                sig.add(code)
        lic = clean(str(meta.get('license', '')), 200) or 'UNKNOWN'
        ver = str(meta.get('version', '')).strip()
        pkg = _sha(json.dumps(files, separators=(',', ':')).encode())
        okey = f'local:{label}/{rel_dir}'.lower() if rel_dir else f'local:{label}'.lower()
        report['accepted'].append({
            'locator': locator, 'original_key': okey, 'source_id': 'L-' + _sha((okey + '\0' + pkg).encode())[:24],
            'name': name, 'summary': summary, 'license': lic, 'declared_ref': ver if _TOKEN.fullmatch(ver) else '',
            'skill_md_sha256': _sha(raw), 'package_sha256': pkg, 'package_files': len(files),
            'package_bytes': sum(f[1] for f in files), 'signals': sorted(sig), 'flags': flags})
    if others:
        from . import manifests  # here and not above: it reads JSON with exchange.py, which imports this module
        manifests.scan(root, label, others, report)
    for k in ('accepted', 'rejected', 'skipped'):
        report[k].sort(key=lambda x: x['locator'])
    by_pkg = {}
    for a in report['accepted']:
        by_pkg.setdefault(a['package_sha256'], []).append(a['locator'])
    for a in report['accepted']:
        others = [x for x in by_pkg[a['package_sha256']] if x != a['locator']]
        if others:
            a['same_content_as'] = others  # reported, never merged
    report['plan_sha256'] = plan_sha256(report)
    report['counts'] = {k: len(report[k]) for k in ('accepted', 'rejected', 'skipped')}
    return report


def apply(conn, report, *, batch_prefix='local', inspection=None, plan_sha=None):
    """Insert the accepted entries of a fresh `scan` in ONE transaction. Already present (same source_id) entries are
    skipped. Rejections are recorded in import_errors with their locator. Returns a summary.

    With ``plan_sha`` (the CLI always passes it) the plan is recomputed from this very report right before writing, so
    what is written is exactly what was checked against the preview (F05-004-R1, F-11)."""
    if plan_sha is not None:
        check_plan_sha(report, plan_sha)
    existing = {r[0] for r in conn.execute("SELECT source_id FROM observations WHERE snapshot='local'")}
    new = [a for a in report['accepted'] if a['source_id'] not in existing]
    dup = [a['locator'] for a in report['accepted'] if a['source_id'] in existing]
    if not new and not report['rejected']:
        return {'batch': None, 'inserted': 0, 'already_present': dup, 'rejected': 0}
    now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    batch = f"{batch_prefix}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}-{report['plan_sha256'][:8]}"
    manifest = json.dumps([(a['source_id'], a['package_sha256']) for a in new], separators=(',', ':')).encode()
    conn.execute('BEGIN IMMEDIATE')
    try:
        stem, n = batch, 1
        while conn.execute("SELECT 1 FROM source_files WHERE archive='local-import' AND member=?", (batch,)).fetchone():
            n += 1
            batch = f'{stem}-{n}'  # the same plan again within the same second: rejections are recorded each time
        fid = conn.execute("INSERT INTO source_files(snapshot,archive,member,sha256,bytes,expected_rows,status,rows) "
                           "VALUES('local','local-import',?,?,?,?,'IMPORTED',?)",
                           (batch, _sha(manifest), sum(a['package_bytes'] for a in new), len(new), len(new))).lastrowid
        for i, a in enumerate(new, 1):
            kind = a.get('kind', 'skill')
            insp = json.dumps(inspection or ['frontmatter' if kind in ('skill', 'command') else 'manifest', 'package_hashes', 'static_scan:' + SCAN_RULES,
                                             *('declares:' + d for d in a.get('declares', ()))])
            row = {'snapshot': 'local', 'source_id': a['source_id'], 'original_key': a['original_key'], 'name': a['name'],
                   'kind': kind, 'summary': a['summary'], 'path': a['locator'], 'license': a['license'],
                   'declared_ref': a['declared_ref'], 'risk': a['signals'], 'package_sha256': a['package_sha256']}
            oid = conn.execute(
                'INSERT INTO observations(file_id,ordinal,snapshot,source_id,original_key,row_sha256,name,kind,summary,repo_url,path,'
                'location_id,domain,evidence_declared,evidence_source_normalized,inspection,declared_ref,commit_sha,license,risk_json,'
                "path_exists,consulted_at) VALUES(?,?,'local',?,?,?,?,?,?,'',?,NULL,'UNCLASSIFIED','UNKNOWN',NULL,?,?,NULL,?,?,'true',?)",
                (fid, i, a['source_id'], a['original_key'], _sha(json.dumps(row, sort_keys=True).encode()), a['name'], kind, a['summary'],
                 a['locator'], insp, a['declared_ref'], a['license'], json.dumps(a['signals']), now)).lastrowid
            conn.executemany('INSERT INTO hashes(observation_id,method,digest) VALUES(?,?,?)',
                             [(oid, SKILL_METHOD if kind == 'skill' else MANIFEST_METHOD, a['skill_md_sha256']), (oid, 'local-package-sha256-v1', a['package_sha256'])])
            conn.execute('INSERT INTO search_fts(rowid,name,summary) VALUES(?,?,?)', (oid, a['name'], a['summary']))
        conn.executemany('INSERT INTO import_errors(file_id,ordinal,reason) VALUES(?,0,?)',
                         [(fid, f"{r['reason']} at {r['locator']}"[:1000]) for r in report['rejected']])
        conn.execute('COMMIT')
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    return {'batch': batch, 'inserted': len(new), 'already_present': dup, 'rejected': len(report['rejected'])}


CLEAR_WAIT_MS = 5000   # how long clear_removed_text() waits for other readers of the library


def clear_removed_text(conn):
    """Rebuild the library file so that no text of removed batches stays in it; True when it is done.

    SQLite only marks deleted rows as free, and the search index keeps the words of a removed row until its segments are
    merged. All three steps are needed (measured with interleaved batches): merge the index, rebuild the file, and empty
    the -wal, which waits for whoever is reading. A copy made before this is not reached."""
    try:
        conn.execute("INSERT INTO search_fts(search_fts) VALUES('optimize')")
        conn.execute('VACUUM')
        before = conn.execute('PRAGMA busy_timeout').fetchone()[0]
        conn.execute(f'PRAGMA busy_timeout={int(CLEAR_WAIT_MS)}')
        try:
            return conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0] == 0
        finally:
            conn.execute(f'PRAGMA busy_timeout={before}')
    except sqlite3.Error:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        return False


def cleared(done):
    """What the user is told about clear_removed_text()."""
    return {'text_cleared': done, 'note': 'copies and backups made before are not affected' if done else
            'the text removed may still be readable in the library file (in use, or no space left?); close the programs that '
            'use it and run: python -m mcl_library compact LIBRARY'}


def remove_batch(conn, batch):
    """Withdraw one local import batch (observations, hashes, index rows, errors) in one transaction, and then its text
    from the file (S01: names and descriptions stayed readable in it, and in every backup made afterwards)."""
    r = conn.execute("SELECT id FROM source_files WHERE snapshot='local' AND archive='local-import' AND member=?", (batch,)).fetchone()
    if not r:
        raise ImportRefused('no local import batch with that id')
    fid = r[0]
    conn.execute('BEGIN IMMEDIATE')
    try:
        rows = conn.execute('SELECT id,name,summary FROM observations WHERE file_id=?', (fid,)).fetchall()
        conn.executemany("INSERT INTO search_fts(search_fts,rowid,name,summary) VALUES('delete',?,?,?)", rows)
        conn.execute('DELETE FROM hashes WHERE observation_id IN (SELECT id FROM observations WHERE file_id=?)', (fid,))
        conn.execute('DELETE FROM observations WHERE file_id=?', (fid,))
        conn.execute('DELETE FROM import_errors WHERE file_id=?', (fid,))
        conn.execute('DELETE FROM source_files WHERE id=?', (fid,))
        conn.execute('COMMIT')
    except BaseException:
        conn.execute('ROLLBACK')
        raise
    return {'batch': batch, 'removed': len(rows), **cleared(clear_removed_text(conn))}
