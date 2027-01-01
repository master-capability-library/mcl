"""Prepare, export, verify, receive, unpack. Only export() and unpack() write, and only a new name that the person gives.

The library is read without leaving anything next to it (mcl_library/quiet.py). The importer of mcl_library is the only one
that writes in a library: receive() shows what it would write, and the plan it prints is the plan that importer computes.
"""
import hashlib, os, re, sqlite3
from pathlib import Path

import mcl_records as R
from mcl_core import ids
from mcl_core.errors import InvalidArgument
from mcl_core.text import TRUST, Untrusted
from mcl_library import diff, exchange, library as lib, quiet
from mcl_library import skills_import as si

from . import FORMAT, CommunityError, package, privacy
from .privacy import BLOCK, NOTICE

PREVIEW = 'mcl-contribution-preview/0.1'
FIELDS = ('name', 'summary', 'license', 'path', 'original_key')        # third-party text, and names of folders of the person
NOT_SENT = 'MCL sends nothing. The file is written on this computer and nobody receives it unless a person takes it somewhere.'
DECLARED = ('hashes, signals, versions, licenses, provenance and author are what whoever prepared the package says: the files of the '
            'capabilities are not in it, so this computer could not check them')
LEFT_OUT = [
    {'what': 'the files of each capability', 'why': 'MCL keeps their hashes, not the files'},
    {'what': 'the hour of each import', 'why': 'only the day leaves'},
    {'what': 'the import batch and what it rejected', 'why': 'they describe this library, not the capability'},
    {'what': 'the experience store', 'why': 'it is not read: mcl-contribution/0.1 has no place for experiences'},
    {'what': 'any other capability or record', 'why': 'only what was named one by one leaves; there is no option for everything'}]
_RESTRICTIVE = re.compile(r'proprietary|propietari[ao]|all rights reserved|todos los derechos reservados|confidential|no redistribu|not for redistribution|'
                          r'do not (?:re)?distribute|internal use|uso interno|unlicensed|no license|sin licencia')
_NO_LICENSE = {'', 'unknown', 'none', 'n/a', 'null', 'tbd', 'other', 'noassertion', 'desconocida', 'ninguna'}
_SHA = re.compile(r'[0-9a-f]{64}')


# --- reading ------------------------------------------------------------------------------------------------------------------

def _query(library, use):
    """use(connection) on the library, read whole and unchanged in the meantime."""
    before = quiet.state(library)
    try:
        c = diff._open(library)
        try:
            out = use(c)
        finally:
            c.close()
    except exchange.ExchangeError as e:
        raise CommunityError('LIBRARY', str(e)) from None
    except sqlite3.Error:
        raise CommunityError('LIBRARY', 'the library cannot be read') from None
    if quiet.state(library) != before:
        raise CommunityError('LIBRARY_CHANGED', 'the library changed while it was being read; repeat')
    return out


def _source_ids(wanted):
    if not 0 < len(wanted) <= package.MAX_ITEMS:
        raise CommunityError('SELECTION', 'name between 1 and %d capabilities' % package.MAX_ITEMS)
    out = []
    for n, public_id in enumerate(wanted, 1):
        try:
            kind, snapshot, source_id = (*ids.parse(public_id), None)[:3]
        except InvalidArgument:
            raise CommunityError('BAD_ID', 'id number %d is not an MCL id' % n) from None
        if (kind, snapshot) != ('obs', 'local'):
            raise CommunityError('NOT_LOCAL', 'id number %d is not one of the capabilities you imported (mcl:obs:local:...): the text of the '
                                              'research catalogue is of third parties and its redistribution is not reviewed' % n)
        if source_id in out:
            raise CommunityError('SELECTION', 'id number %d is repeated' % n)
        out.append(source_id)
    return out


def _provenance(inspection):
    values = inspection if isinstance(inspection, list) else []
    if 'exchange:' + exchange.SCHEMA in values:
        return package.RELAYED, None
    rules = [v[12:] for v in values if isinstance(v, str) and v.startswith('static_scan:') and package._RULES.fullmatch(v[12:])]
    return (package.HERE, rules[0]) if len(rules) == 1 else (package.UNKNOWN, None)


def _item(c, source_id, number):
    r = c.execute("SELECT o.source_id,o.original_key,o.name,o.summary,o.path,o.license,o.declared_ref,o.risk_json,"
                  "(SELECT digest FROM hashes WHERE observation_id=o.id AND method IN ('local-skill-md-sha256','local-manifest-sha256')),"
                  "(SELECT digest FROM hashes WHERE observation_id=o.id AND method='local-package-sha256-v1'),o.consulted_at,o.inspection "
                  "FROM observations o WHERE o.snapshot='local' AND o.source_id=?", (source_id,)).fetchone()
    if r is None:
        raise CommunityError('NOT_FOUND', 'capability number %d is not in this library' % number)
    record = dict(zip(exchange.FIELDS, r[:11]))
    try:
        record['signals'] = sorted(set(exchange.strict_loads(record['signals'] or '[]')))
        inspection = exchange.strict_loads(r[11] or '[]')
    except (exchange.StrictJSONError, TypeError):
        raise CommunityError('LIBRARY', 'capability number %d has values that an import of MCL does not write' % number) from None
    record['declared_ref'] = record['declared_ref'] or ''
    record['consulted_at'] = str(record['consulted_at'])[:10] + 'T00:00:00Z'
    how, rules = _provenance(inspection)
    return {'record': record, 'how': how, 'rules': rules}


def _document(path, number):
    try:
        document = R.read(path)
    except R.RecordError as e:
        raise CommunityError('BAD_RECORD', 'record number %d cannot be used (%s)' % (number, e.code)) from None
    bad = package.document_problem(document)
    if bad:
        raise CommunityError('BAD_RECORD', 'record number %d cannot be used (%s); the formats accepted are %s'
                                           % (number, bad, ' and '.join(package.RECORD_FORMATS)))
    return document


# --- what a person sees -------------------------------------------------------------------------------------------------------

def _finding(level, rule, detail, where):
    return {'level': level, 'rule': rule, 'where': where, 'detail': detail}


def _license_findings(declared, where):
    low = privacy.fold(declared).strip()
    if low in _NO_LICENSE:
        return [_finding(BLOCK, 'LICENSE_NOT_DECLARED', 'without a license nobody gave permission to share it; if it is yours, declare one in its '
                                                       'SKILL.md or in its manifest, if its format has a field for it, and import it again', where)]
    if _RESTRICTIVE.search(low):
        return [_finding(BLOCK, 'LICENSE_RESTRICTS', 'the license declared does not seem to let anybody share it', where)]
    if package.known_license(declared) is None:
        return [_finding(NOTICE, 'LICENSE_NOT_RECOGNISED', 'it is not an identifier this MCL knows: read it before sharing', where)]
    return []


def _item_findings(item, number, names):
    out, where = [], 'item %d, ' % number
    for field in FIELDS:
        value = item['record'][field]
        out += [_finding(*f, where + field) for f in privacy.find(value, names)]
        if not privacy.is_clean(value):
            out.append(_finding(BLOCK, 'HIDDEN_TEXT', privacy.WHY['HIDDEN_TEXT'], where + field))
    out += [_finding(*f, where + 'declared_ref') for f in privacy.find(item['record']['declared_ref'], names, digest_field=True)]
    if not set(item['record']['signals']) <= package.SIGNALS:
        out.append(_finding(BLOCK, 'UNKNOWN_SIGNAL', 'it has a signal that no import of MCL writes: whoever made it chose its name', where + 'signals'))
    if item['how'] != package.HERE:
        out.append(_finding(NOTICE, 'NOT_SCANNED_HERE', 'its hashes and signals are the ones another person declared: this computer never saw its files', where + 'provenance'))
    return out + _license_findings(item['record']['license'], where + 'license')


def _show_item(item, number, hide=()):
    """One capability field by field. A text with a blocking finding is not repeated: only where it is."""
    r = item['record']
    u = Untrusted()
    for field in FIELDS:
        if 'item %d, %s' % (number, field) in hide:
            u.data[field] = None
        else:
            u.text(field, r[field], 2000)
    out = {'number': number, 'observation_id': 'mcl:obs:local:' + r['source_id'], 'package_sha256': r['package_sha256'],
           'skill_md_sha256': r['skill_md_sha256'], 'declared_version': r['declared_ref'] or None, 'signals': r['signals'],
           'imported_on': r['consulted_at'][:10], 'provenance': {'how': item['how'], 'rules': item['rules'], 'source_address': package.UNKNOWN},
           'license': {'known_id': package.known_license(r['license']), 'verified': False}, 'untrusted': u.build()}
    if 'item %d, declared_ref' % number in hide:
        out['declared_version'] = None
    withheld = [f for f in (*FIELDS, 'declared_ref') if 'item %d, %s' % (number, f) in hide]
    if 'item %d, signals' % number in hide:
        out['signals'] = None; withheld.append('signals')
    return {**out, 'not_shown': withheld} if withheld else out


def _show_document(document, number, items, hide=()):
    out = {'number': number, 'format': document['format'], 'digest': document['digest'], 'about': package.about(document, items)}
    if any(where.startswith('record %d, ' % number) for where in hide):
        return {**out, 'not_shown': ['the whole record']}
    return {**out, 'untrusted': {'trust': TRUST, 'injection_signals': privacy.injection_signals(document), 'record': document}}


def _show_author(author):
    return None if author is None else {'authenticated': False, 'untrusted': Untrusted().text('name', author, package.MAX_AUTHOR).build()}


# --- prepare and export -------------------------------------------------------------------------------------------------------

def _plan(library, wanted, records=(), author=None, env=None):
    """(preview, bytes of the package or None). Reads; writes nothing."""
    names, given = privacy.private_names(os.environ if env is None else env)
    source_ids = _source_ids(wanted)
    if len(records) > package.MAX_RECORDS:
        raise CommunityError('SELECTION', 'a contribution takes at most %d records' % package.MAX_RECORDS)
    if author is not None and not package.author_ok(author):
        raise CommunityError('AUTHOR', 'the author is one line of 1 to %d visible characters' % package.MAX_AUTHOR)
    items = _query(library, lambda c: [_item(c, s, n) for n, s in enumerate(source_ids, 1)])
    items.sort(key=lambda i: i['record']['source_id'])                 # the order of the package, whatever order was given
    documents = sorted((_document(p, n) for n, p in enumerate(records, 1)), key=lambda d: d['digest'])
    if len({d['digest'] for d in documents}) != len(documents):
        raise CommunityError('SELECTION', 'the same record was given twice')
    findings = [] if given else [_finding(NOTICE, 'PRIVATE_NAMES_NOT_GIVEN', privacy.NAMES_VARIABLE + ' is empty: only the login, the machine and the '
                                          'folder of this session were searched. Put there the names that must not leave (yours, a client, a project)', 'everything')]
    for n, item in enumerate(items, 1):
        found = _item_findings(item, n, names)
        bad = package.record_problem(item['record'])
        if bad and not any(f['level'] == BLOCK for f in found):
            found.append(_finding(BLOCK, 'NOT_EXPORTABLE', 'it has something that a contribution does not take (%s)' % bad, 'item %d' % n))
        findings += found
    for n, document in enumerate(documents, 1):
        findings += [_finding(level, rule, detail, 'record %d, %s' % (n, where)) for level, rule, detail, where in privacy.find_in_record(document, names)]
        if not package.about(document, items):
            findings.append(_finding(NOTICE, 'RECORD_OF_ANOTHER_VERSION', 'it speaks of a version that is not in this package', 'record %d' % n))
    if author is not None:                                             # the person wrote it on purpose: a name or an address is told, a key is stopped
        findings += [_finding(NOTICE if rule in ('PRIVATE_NAME', 'EMAIL', 'PHONE') else level, rule, detail, 'author')
                     for level, rule, detail in privacy.find(author, names)]
    blocking = [f for f in findings if f['level'] == BLOCK]
    hide = {f['where'] for f in blocking if not f['rule'].startswith('LICENSE_')}
    data = manifest = None
    if not blocking:
        data, manifest = package.build(items, documents, author)
        if len(data) > package.MAX_PACKAGE:
            raise CommunityError('TOO_LARGE', 'a contribution has at most %d bytes: choose fewer pieces' % package.MAX_PACKAGE)
    preview = {
        'format': PREVIEW, 'status': 'BLOCKED' if blocking else 'READY', 'sending': NOT_SENT,
        'would_leave': {'items': [_show_item(i, n, hide) for n, i in enumerate(items, 1)],
                        'records': [_show_document(d, n, items, hide) for n, d in enumerate(documents, 1)],
                        'author': 'not shown' if 'author' in hide else _show_author(author),
                        'files': None if manifest is None else [*manifest['files'], {'path': package.MANIFEST, 'bytes': len(R.dumps(manifest)),
                                                                                    'sha256': hashlib.sha256(R.dumps(manifest)).hexdigest()}]},
        'left_out': LEFT_OUT, 'blocking': blocking, 'notices': [f for f in findings if f['level'] == NOTICE],
        'not_checked': ['who wrote each text', 'whether the declared licenses are true', 'private data that no rule describes: read every field above'],
        'package': None if data is None else {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}, 'plan_sha256': None}
    if data is not None:                                               # the plan is the package byte by byte and what the person was told about it
        preview['plan_sha256'] = R.digest({'plan': 'mcl-contribution-plan/1', 'package_sha256': preview['package']['sha256'], 'findings': findings})
    return preview, data


def prepare(library, wanted, records=(), author=None, env=None):
    preview, _ = _plan(library, wanted, records, author, env)
    preview['next'] = ('take out of the selection, or correct, what "blocking" names and repeat' if preview['status'] == 'BLOCKED' else
                       'if every field above can be public, repeat the same command with export, --plan-sha %s and --out NEW.zip' % preview['plan_sha256'])
    return preview


def _one_sha(given):
    given = [given] if isinstance(given, str) else list(given or ())
    if len(given) != 1:
        raise CommunityError('PLAN_SHA_DUPLICATE' if given else 'PLAN_SHA_REQUIRED', 'export needs one --plan-sha: the plan_sha256 of the preview')
    if not _SHA.fullmatch(given[0]):
        raise CommunityError('PLAN_SHA_FORMAT', '--plan-sha is the 64 lowercase hexadecimal characters printed by prepare')
    return given[0]


def export(library, wanted, out, plan_sha, records=(), author=None, env=None):
    """Write the reviewed package under a new name. Refused if one byte or one notice differs from the preview."""
    sha = _one_sha(plan_sha)
    if Path(out).suffix.lower() != '.zip':
        raise CommunityError('DESTINATION', 'the name of the package ends in .zip')
    preview, data = _plan(library, wanted, records, author, env)
    if data is None:
        raise CommunityError('BLOCKED', 'something in the selection must not leave (%s); run prepare to see where'
                                        % ', '.join(sorted({f['rule'] for f in preview['blocking']})))
    if sha != preview['plan_sha256']:
        raise CommunityError('PLAN_SHA_MISMATCH', 'what would be written is not what was reviewed; run prepare again and read it')
    package.read(data)                                                 # what whoever receives it will do
    try:
        R.write_new(out, data, 'contribution')
    except R.RecordError as e:
        raise CommunityError(e.code, str(e)) from None
    names, _ = privacy.private_names(os.environ if env is None else env)
    told = [_finding(NOTICE, rule, detail, 'the name of the file') for level, rule, detail in privacy.find(Path(out).stem, names) if level == BLOCK]
    return {'written': True, 'package': preview['package'], 'plan_sha256': sha, 'sending': NOT_SENT, 'notices': preview['notices'] + told,
            'next': 'whoever receives it runs: python -m mcl_community verify PACKAGE.zip'}


# --- verify, receive and unpack -----------------------------------------------------------------------------------------------

def _read_file(path):
    try:
        with open(path, 'rb') as f:
            data = f.read(package.MAX_PACKAGE + 1)
    except OSError:
        raise CommunityError('UNREADABLE', 'the package cannot be read') from None
    return data, package.read(data)


def _accepted(items):
    """The report of exchange.scan_exchange() for these records. read() refuses every record that function would change, so
    each field is the one of the record; tests/test_community_flow.py compares the two."""
    out = []
    for r in (i['record'] for i in items):
        kind = si.kind_of(r['path']) or 'skill'
        out.append({**{k: r[k] for k in exchange.FIELDS if k not in ('path', 'consulted_at')}, 'locator': r['path'], 'package_bytes': 0,
                    **({} if kind == 'skill' else {'kind': kind})})
    return out


def _import_plan(items):
    return si.plan_sha256({'accepted': _accepted(items), 'rejected': []})


def verify(path):
    data, content = _read_file(path)
    return {'format': FORMAT, 'status': 'INTACT', 'package': {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()},
            'integrity': 'every file matches the manifest, and the package is byte by byte what MCL writes for this content',
            'authorship': 'NOT_PROVEN: anybody can prepare a package whose hashes match. A correct digest does not say who made it',
            'review': 'NOT_REVIEWED: nobody checked the texts, the licenses or the capabilities',
            'declared': DECLARED, 'author': _show_author(content['author']),
            'items': [_show_item(i, n) for n, i in enumerate(content['items'], 1)],
            'records': [_show_document(d, n, content['items']) for n, d in enumerate(content['documents'], 1)],
            'files': content['manifest']['files'], 'extracted': False}


def _compare(c, item):
    """What the importer would do with one record, and what a person has to know first."""
    r = item['record']
    rows = c.execute("SELECT o.source_id,o.original_key,o.name,o.summary,o.path,o.license,o.declared_ref,o.risk_json,"
                     "(SELECT digest FROM hashes WHERE observation_id=o.id AND method='local-package-sha256-v1'),"
                     "(SELECT digest FROM hashes WHERE observation_id=o.id AND method IN ('local-skill-md-sha256','local-manifest-sha256')) FROM observations o "
                     "WHERE o.snapshot='local' AND (o.source_id=? OR o.original_key=? OR o.id IN "
                     "(SELECT observation_id FROM hashes WHERE method='local-package-sha256-v1' AND digest=?)) ORDER BY o.id",
                     (r['source_id'], r['original_key'], r['package_sha256'])).fetchall()
    out = {'state': 'NEW', 'importer': 'would add it'}
    same = [x for x in rows if x[0] == r['source_id']]
    place = [x[0] for x in rows if x[1] == r['original_key'] and x[0] != r['source_id']]
    if same:
        mine = dict(zip(('original_key', 'name', 'summary', 'path', 'license', 'declared_ref'), same[0][1:7]))
        try:
            signals = sorted(set(exchange.strict_loads(same[0][7] or '[]')))
        except (exchange.StrictJSONError, TypeError):
            signals = None
        differs = [k for k, v in mine.items() if (v or '') != r[k]] + (['signals'] if signals != r['signals'] else [])
        out = {'state': 'ALREADY_PRESENT', 'importer': 'would skip it'}
        if differs:
            out = {'state': 'CONFLICT', 'reason': 'SAME_CONTENT_OTHER_DESCRIPTION', 'differs': differs, 'importer': 'would skip it: yours stays'}
    elif place:
        out = {'state': 'CONFLICT', 'reason': 'SAME_PLACE_OTHER_CONTENT', 'yours': ['mcl:obs:local:' + s for s in place],
               'importer': 'would add it as one more version of a place of yours, although it comes from another computer'}
    twins = [x for x in rows if x[8] == r['package_sha256']]
    false = ['mcl:obs:local:' + x[0] for x in twins if x[9] != r['skill_md_sha256']]
    if false:                                                          # the hash of a package covers its SKILL.md: both cannot be true
        out = {'state': 'CONFLICT', 'reason': 'CONTRADICTORY_HASHES', 'yours': false, 'importer': 'would skip it: yours stays' if same else 'would add it',
               'detail': 'it declares the package hash of something of yours with another SKILL.md; do not extend to it what you know of yours'}
    elsewhere = ['mcl:obs:local:' + x[0] for x in twins if x[0] != r['source_id']]
    return {**out, 'same_declared_hash_elsewhere': elsewhere} if elsewhere else out


def _refusal(c):
    """Why the importer would not write in this library, or None. The same check it does."""
    try:
        lib._check_writable(c, False)
    except (lib.LibraryError, ValueError) as e:
        return str(e)
    return None


def receive(path, library):
    """What would enter the library. A preview: the import is done with mcl_library import-exchange."""
    data, content = _read_file(path)
    states, refusal = _query(library, lambda c: ([_compare(c, i) for i in content['items']], _refusal(c)))
    return {'status': 'PREVIEW', 'written': False, 'package': {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()},
            'authorship': 'NOT_PROVEN', 'review': 'NOT_REVIEWED', 'declared': DECLARED,
            'counts': {s: sum(x['state'] == s for x in states) for s in ('NEW', 'ALREADY_PRESENT', 'CONFLICT')},
            'items': [{**_show_item(i, n), 'in_your_library': s} for n, (i, s) in enumerate(zip(content['items'], states), 1)],
            'records': [_show_document(d, n, content['items']) for n, d in enumerate(content['documents'], 1)],
            'library_accepts_imports': refusal is None, **({'library_problem': refusal} if refusal else {}),
            'import_plan_sha256': _import_plan(content['items']),
            'next': ['python -m mcl_community unpack PACKAGE.zip NEW_FOLDER',
                     'python -m mcl_library import-exchange NEW_FOLDER/exchange --library LIBRARY   (its plan_sha256 must be import_plan_sha256)',
                     'the same command with --apply --plan-sha ' + _import_plan(content['items'])],
            'note': 'The importer takes the whole package: to leave something out, ask for another one. It can be undone with '
                    '"python -m mcl_library remove-batch". Records of reviews and experiments are not imported: they are files.'}


def unpack(path, out):
    """Write the files of a verified package in a new folder, for the importer of mcl_library. The names are the ones MCL
    computes for that content, and the importer reads the folder before it gets its name."""
    content = _read_file(path)[1]
    entries, _ = package.files_of(content['items'], content['documents'], content['author'])
    try:
        dest = exchange.new_file_destination(out, 'folder')
        tmp = dest.with_name('.partial-' + dest.name)
        os.mkdir(tmp)
    except exchange.ExchangeError as e:
        raise CommunityError('DESTINATION', str(e)) from None
    except OSError:
        raise CommunityError('DESTINATION', 'the folder cannot be created there, or a .partial- folder of an interrupted run is waiting') from None
    made = []
    try:
        for name, data in entries:
            target = tmp.joinpath(*name.split('/'))
            if target.parent != tmp and target.parent not in made:
                os.mkdir(target.parent); made.append(target.parent)
            with open(target, 'xb') as f:
                made.append(target); f.write(data)
        if exchange.scan_exchange(tmp / 'exchange')['plan_sha256'] != _import_plan(content['items']):
            raise CommunityError('IMPORT_PLAN', 'the importer reads something else in this package; nothing was left')
        os.rename(tmp, dest)
    except BaseException as e:
        for p in reversed(made):                                       # only what this call created
            p.rmdir() if p.is_dir() else p.unlink(missing_ok=True)
        tmp.rmdir()
        if isinstance(e, (OSError, exchange.ExchangeError)):
            raise CommunityError('DESTINATION', 'the folder could not be written; nothing was left') from None
        raise
    return {'written': True, 'files': [name for name, _ in entries], 'import_plan_sha256': _import_plan(content['items']),
            'next': 'python -m mcl_library import-exchange NEW_FOLDER/exchange --library LIBRARY'}
