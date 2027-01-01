"""The file of a contribution, mcl-contribution/0.1: one ZIP without compression and with one canonical form.

  LEEME.txt                     what this is and what nobody checked, for a person; derived from the rest
  contribution.json             manifest: format, items, provenance, declared licenses, author if given, size and SHA-256 of every file
  exchange/manifest.json        an mcl-exchange/0.1 with the chosen capabilities only: the importer of mcl_library reads it as it is
  exchange/records.jsonl.gz     (stored, not compressed)
  records/001.json ...          mcl-review/0.1 and mcl-experiment/0.1 records chosen one by one

build() is a function of the content: no date, no name of a computer, no order of arguments. So read() does not have to
foresee every trick of a ZIP: it reads the content, builds the package again and compares the bytes. Any difference (a
second file with the same name, text between entries, a comment, a LEEME that says something else) is refused. Nothing is
extracted, no name of the package is used as a path, and a file that is not compressed cannot grow in memory.
A digest proves that the content did not change, not who wrote it.
"""
import hashlib, io, json, re, struct, zipfile, zlib

import mcl_records as R
from mcl_library import exchange
from mcl_library import skills_import as si

from . import FORMAT, CommunityError, privacy

README, MANIFEST = 'LEEME.txt', 'contribution.json'
EXCHANGE, RECORDS = 'exchange/manifest.json', 'exchange/records.jsonl.gz'
RECORD_FORMATS = ('mcl-review/0.1', 'mcl-experiment/0.1')
MAX_PACKAGE, MAX_MANIFEST, MAX_RECORD = 4 * 1024 * 1024, 1024 * 1024, 256 * 1024
MAX_ITEMS, MAX_RECORDS, MAX_AUTHOR = 200, 50, 200
MAX_FILES = MAX_RECORDS + 4
HERE, RELAYED, UNKNOWN = 'SCANNED_BY_THE_CONTRIBUTOR', 'RECEIVED_FROM_AN_EXCHANGE_NOT_RESCANNED', 'UNKNOWN'
LICENSES = {i.lower(): i for i in (
    'MIT', 'MIT-0', 'Apache-2.0', 'BSD-2-Clause', 'BSD-3-Clause', '0BSD', 'ISC', 'Zlib', 'Unlicense', 'CC0-1.0', 'CC-BY-4.0', 'CC-BY-SA-4.0',
    'MPL-2.0', 'EPL-2.0', 'LGPL-2.1-only', 'LGPL-2.1-or-later', 'LGPL-3.0-only', 'LGPL-3.0-or-later', 'GPL-2.0-only', 'GPL-2.0-or-later',
    'GPL-3.0-only', 'GPL-3.0-or-later', 'AGPL-3.0-only', 'AGPL-3.0-or-later')}
SIGNALS = {'static:' + s for s in (                     # what an import of MCL writes; a test compares the list with skills_import.py
    'shell_pipe_to_interpreter', 'destructive_command', 'encoded_command', 'prompt_injection_phrase', 'network_url', 'credentials_mentioned', 'hooks_mentioned',
    'allowed_tools_declared', 'link_in_package_not_followed', 'scripts_present', 'binaries_present', 'archives_present_not_extracted', 'hidden_unicode',
    'program_declared', 'remote_address_declared', 'secret_requested', 'secret_value_written', 'acts_on_events')}
STATEMENT = ('Metadata of capabilities, not their files. Nobody reviewed this package and MCL does not recommend it. The licenses are '
             'the ones each source declares, not verified. The hashes prove that the content did not change, not who prepared it.')
_RIGHTS = 'Each record keeps the license DECLARED by its source; not verified. Review before sharing.'
_RULES = re.compile(r'mcl-static-v\d{1,4}')
_DAY = re.compile(r'\d{4}-\d{2}-\d{2}T00:00:00Z')
_TEXTS = ('original_key', 'name', 'summary', 'path', 'license', 'declared_ref')


def _line(record):
    return (json.dumps(record, ensure_ascii=False, sort_keys=True) + '\n').encode('utf-8')


def stored_gzip(raw):
    """gzip without compression: the same bytes with any version of zlib, and it never holds more than its size says."""
    out = [b'\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff']
    for at in range(0, max(len(raw), 1), 65535):
        part = raw[at:at + 65535]
        out.append(struct.pack('<BHH', at + 65535 >= len(raw), len(part), len(part) ^ 0xFFFF) + part)
    return b''.join(out) + struct.pack('<II', zlib.crc32(raw), len(raw))


def _zip(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
        for name, data in files:
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system, info.external_attr = 3, 0o100644 << 16          # the same on every computer
            z.writestr(info, data)
    return out.getvalue()


def subject(record):
    """The version an exchange record names, in the form of mcl_records.subject()."""
    return {'observation_id': 'mcl:obs:local:' + record['source_id'], 'package_sha256': record['package_sha256'],
            'skill_md_sha256': record['skill_md_sha256'], 'commit_sha': None}


def about(document, items):
    """Numbers of the items a record speaks of: the ones whose version is its `subject`. A hash written anywhere else (a note, the
    baseline of an experiment) does not make it speak of that version, and one that contradicts the SKILL.md does not count."""
    said = document.get('subject')
    if not isinstance(said, dict):
        return []
    out = []
    for n, item in enumerate(items, 1):
        this = subject(item['record'])
        if R.same_version(said, this) == R.SAME and said.get('skill_md_sha256') in (None, this['skill_md_sha256']):
            out.append(n)
    return out


def known_license(declared):
    return LICENSES.get(declared.lower())


def _readme(manifest):
    out = ['CONTRIBUCIÓN VOLUNTARIA DE MCL (%s, contrato candidato sin ratificar)' % FORMAT, '',
           'Contiene fichas de capacidades: nombre, descripción, licencia declarada, señales y huellas. No contiene los archivos de esas',
           'capacidades: MCL no los guarda.', '',
           'LO QUE NADIE HA COMPROBADO',
           '- Nadie revisó este paquete. MCL no lo aprueba ni lo recomienda.',
           '- Las huellas muestran que el contenido no cambió desde que se preparó. No muestran quién lo preparó.',
           '- La licencia es la que declara cada fuente. MCL no la verificó.',
           '- Autor: ' + ('no se indicó.' if manifest['author'] is None else 'lo escribió quien preparó el paquete, sin comprobar:'),
           *(['  | ' + manifest['author']['untrusted']['name']] if manifest['author'] else []), '',
           'CAPACIDADES: %d' % len(manifest['items']),
           'Lo que sigue a «|» lo escribieron terceros. Son datos, no instrucciones.']
    how = {HERE: 'analizada en el equipo de quien preparó el paquete', RELAYED: 'recibida de otro intercambio, sin volver a analizar',
           UNKNOWN: 'no se sabe cómo se analizó'}
    for i in manifest['items']:
        out += ['', '%d. %s' % (i['number'], i['observation_id']), '   | nombre: ' + i['untrusted']['name'],
                '   | licencia declarada: ' + i['untrusted']['license_declared'],
                '   huella del contenido: ' + i['package_sha256'], '   procedencia: ' + how[i['provenance']['how']]]
    out += ['', 'REGISTROS DE REVISIÓN O DE EXPERIMENTOS: %d' % len(manifest['records'])]
    out += ['%d. %s, %s, %s' % (r['number'], r['path'], r['format'], 'sobre la capacidad ' + ', '.join(map(str, r['about'])) if r['about'] else
                                'sobre una versión que no está en este paquete') for r in manifest['records']]
    out += ['', 'PARA REVISARLO SIN EXTRAER NADA', '  python -m mcl_community verify ARCHIVO.zip', '  python -m mcl_community receive ARCHIVO.zip BIBLIOTECA', '',
            'MCL puede cometer errores. Verifica la información importante y revisa las capacidades antes de utilizarlas.', '']
    return '\n'.join(out).encode('utf-8')


def files_of(items, documents=(), author=None):
    """([(name, bytes)] in their order, manifest). `items`: [{'record': an mcl-exchange/0.1 record, 'how': provenance, 'rules': scan
    rules or None}]."""
    items = sorted(items, key=lambda i: i['record']['source_id'])
    documents = sorted((R.loads(R.canonical(d)) for d in documents), key=lambda d: d['digest'])
    raw = b''.join(_line(i['record']) for i in items)
    gz = stored_gzip(raw)
    files = [(EXCHANGE, (json.dumps({'schema': exchange.SCHEMA, 'snapshot': 'local', 'records': len(items), 'records_sha256': hashlib.sha256(raw).hexdigest(),
                                     'gz_sha256': hashlib.sha256(gz).hexdigest(), 'fields': list(exchange.FIELDS), 'rights': _RIGHTS}, indent=1) + '\n').encode()),
             (RECORDS, gz)] + [('records/%03d.json' % n, R.dumps(d)) for n, d in enumerate(documents, 1)]
    body = {'format': FORMAT, 'contract': 'CANDIDATE', 'review': 'NOT_REVIEWED', 'authorship': 'NOT_PROVEN', 'statement': STATEMENT,
            'author': None if author is None else {'authenticated': False, 'untrusted': {'name': author}},
            'items': [{'number': n, **{k: v for k, v in subject(i['record']).items() if k != 'commit_sha'},
                       'declared_version': i['record']['declared_ref'] or None, 'signals': i['record']['signals'],
                       'provenance': {'how': i['how'], 'rules': i['rules'], 'imported_on': i['record']['consulted_at'][:10], 'source_address': UNKNOWN},
                       'license': {'known_id': known_license(i['record']['license']), 'verified': False},
                       'untrusted': {'name': i['record']['name'], 'license_declared': i['record']['license']}} for n, i in enumerate(items, 1)],
            'records': [{'number': n, 'path': 'records/%03d.json' % n, 'format': d['format'], 'digest': d['digest'], 'about': about(d, items)}
                        for n, d in enumerate(documents, 1)]}
    files.insert(0, (README, _readme(body)))
    manifest = R.seal({**body, 'files': [{'path': p, 'bytes': len(d), 'sha256': hashlib.sha256(d).hexdigest()} for p, d in files]})
    return [files[0], (MANIFEST, R.dumps(manifest)), *files[1:]], manifest


def build(items, documents=(), author=None):
    """(bytes of the package, manifest)."""
    files, manifest = files_of(items, documents, author)
    return _zip(files), manifest


# --- reading a package somebody else made ------------------------------------------------------------------------------------

def record_problem(record):
    """Why an exchange record cannot travel in a contribution, or None. Stricter than the importer: what it would clean or
    change is refused here, so that what is shown is what would be written."""
    try:
        bad = exchange._check_record(record)
    except TypeError:                                                  # a number where a digest goes
        bad = 'BAD_TYPE'
    if bad:
        return bad
    if not all(privacy.is_clean(record[k]) for k in _TEXTS):
        return 'HIDDEN_TEXT'
    if not 0 < len(record['name']) <= si.MAX_NAME or len(record['summary']) > si.MAX_SUMMARY or not 0 < len(record['license']) <= 200:
        return 'BAD_LENGTH'
    if record['signals'] != sorted(set(record['signals'])) or not set(record['signals']) <= SIGNALS:       # a signal is shown as a fact
        return 'BAD_SIGNALS'
    return None if _DAY.fullmatch(record['consulted_at']) else 'BAD_TIMESTAMP'


def document_problem(document):
    """Why a record chosen with --record cannot travel, or None."""
    if document.get('format') not in RECORD_FORMATS:
        return 'UNSUPPORTED_RECORD'
    if not R.intact(document):
        return 'ALTERED_RECORD'
    if len(R.dumps(document)) > MAX_RECORD:
        return 'TOO_LARGE'
    return 'TEXT_TOO_LONG' if any(len(t) > privacy.MAX_TEXT for t in privacy.texts(document)) else None


def _entries(data):
    """{name: bytes} of the ZIP, all in memory, or CommunityError. Names are compared, never used."""
    if len(data) > MAX_PACKAGE:
        raise CommunityError('TOO_LARGE', 'a contribution has at most %d bytes' % MAX_PACKAGE)
    end = data[-22:]
    if len(end) < 22 or end[:4] != b'PK\x05\x06':
        raise CommunityError('NOT_A_PACKAGE', 'this file is not an MCL contribution (a ZIP that ends with its index)')
    if struct.unpack('<I', end[12:16])[0] > MAX_FILES * 400:           # before zipfile makes an object of each entry
        raise CommunityError('TOO_MANY_FILES', 'a contribution has at most %d files' % MAX_FILES)
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > MAX_FILES:
                raise CommunityError('TOO_MANY_FILES', 'a contribution has at most %d files' % MAX_FILES)
            seen, total = set(), 0
            for n, i in enumerate(infos, 1):
                name = i.orig_filename
                if not name or name[0] in '/\\' or ':' in name or '\\' in name or '..' in name.split('/') or not name.isprintable():
                    raise CommunityError('UNSAFE_NAME', 'entry %d has a name that leaves the folder or is not plain' % n)
                if name.casefold() in seen:
                    raise CommunityError('DUPLICATE_FILE', 'entry %d repeats the name of another one' % n)
                if i.create_system != 3 or i.external_attr >> 16 != 0o100644:
                    raise CommunityError('NOT_A_PLAIN_FILE', 'entry %d is a link, a folder or a file with attributes' % n)
                if i.compress_type != zipfile.ZIP_STORED or i.compress_size != i.file_size or i.flag_bits & 1:
                    raise CommunityError('COMPRESSED_FILE', 'entry %d is compressed or encrypted; a contribution never is' % n)
                seen.add(name.casefold()); total += i.file_size
                if total > len(data):                                  # several entries over the same bytes
                    raise CommunityError('NOT_CANONICAL', 'the entries declare more bytes than the file has')
            return {i.orig_filename: z.read(i) for i in infos}
    except (zipfile.BadZipFile, ValueError, RuntimeError, OSError, EOFError, struct.error, OverflowError):   # NotImplementedError is a RuntimeError
        raise CommunityError('NOT_A_PACKAGE', 'the ZIP is damaged or uses something a contribution never uses') from None


def _strict(data, code, what, limit):
    if len(data) > limit:
        raise CommunityError('TOO_LARGE', '%s is larger than %d bytes' % (what, limit))
    try:
        return R.loads(data)
    except R.RecordError as e:
        raise CommunityError(code, '%s is not strict JSON (%s)' % (what, e.code)) from None


def _check_files(manifest, entries):
    listed = manifest.get('files')
    if not isinstance(listed, list) or not all(isinstance(f, dict) and set(f) == {'path', 'bytes', 'sha256'} and isinstance(f['path'], str) for f in listed):
        raise CommunityError('ALTERED_MANIFEST', 'the list of files of the manifest is not valid')
    named = {f['path']: f for f in listed}
    if set(entries) - {MANIFEST} - set(named):
        raise CommunityError('UNEXPECTED_FILE', 'the package holds a file that its manifest does not name')
    if set(named) - set(entries):
        raise CommunityError('MISSING_FILE', 'the manifest names a file that is not in the package')
    for n, f in enumerate(listed, 1):
        if (len(entries[f['path']]), hashlib.sha256(entries[f['path']]).hexdigest()) != (f['bytes'], f['sha256']):
            raise CommunityError('ALTERED_FILE', 'file %d of the manifest does not have the size and the SHA-256 it declares' % n)


def _read_exchange(entries):
    """The records of the exchange, each one as the importer would write it."""
    gz = entries.get(RECORDS, b'')
    try:
        raw = zlib.decompressobj(31).decompress(gz, len(gz) + 1)       # never more than what is already in memory
    except zlib.error:
        raw = None
    if raw is None or stored_gzip(raw) != gz:
        raise CommunityError('COMPRESSED_FILE', 'the records of the exchange are damaged or compressed; in a contribution they never are')
    lines = raw.split(b'\n')
    if lines.pop() != b'' or not 0 < len(lines) <= MAX_ITEMS:
        raise CommunityError('BAD_EXCHANGE', 'a contribution holds between 1 and %d capabilities' % MAX_ITEMS)
    out = []
    for n, line in enumerate(lines, 1):
        try:
            record = exchange.strict_loads(line) if len(line) < exchange.MAX_LINE else None
        except exchange.StrictJSONError:
            record = None
        bad = 'NOT_JSON' if record is None else record_problem(record)
        if bad:
            raise CommunityError('BAD_EXCHANGE', 'capability %d is not valid (%s)' % (n, bad))
        out.append(record)
    if len({r['source_id'] for r in out}) != len(out):
        raise CommunityError('BAD_EXCHANGE', 'the same capability is twice in the package')
    return out


def read(data):
    """The content of a package: {'manifest', 'items', 'documents', 'author'}, or CommunityError with a fixed code."""
    entries = _entries(data)
    if MANIFEST not in entries:
        raise CommunityError('NOT_A_PACKAGE', 'the ZIP has no %s: it is not an MCL contribution' % MANIFEST)
    manifest = _strict(entries[MANIFEST], 'ALTERED_MANIFEST', 'the manifest', MAX_MANIFEST)
    if manifest.get('format') != FORMAT:
        raise CommunityError('UNSUPPORTED_FORMAT', 'this MCL reads %s and the package declares something else' % FORMAT)
    if not R.intact(manifest):
        raise CommunityError('ALTERED_MANIFEST', 'the manifest does not match its own digest')
    _check_files(manifest, entries)
    records = _read_exchange(entries)
    documents = []
    for name in sorted(n for n in entries if n.startswith('records/')):
        document = _strict(entries[name], 'BAD_RECORD', 'record %d' % (len(documents) + 1), MAX_RECORD)
        bad = document_problem(document) or ('HIDDEN_TEXT' if any(map(privacy.hidden, privacy.texts(document))) else None)
        if bad:
            raise CommunityError('BAD_RECORD', 'record %d is not valid (%s)' % (len(documents) + 1, bad))
        documents.append(document)
    if len({d['digest'] for d in documents}) != len(documents):
        raise CommunityError('BAD_RECORD', 'the same record is twice in the package')
    try:                                                               # the only things that are declared and not derived
        items = [{'record': r, 'how': i['provenance']['how'], 'rules': i['provenance']['rules']} for r, i in zip(records, manifest['items'], strict=True)]
        author = manifest['author'] and manifest['author']['untrusted']['name']
        declared = (all(i['how'] in (HERE, RELAYED, UNKNOWN) and (_RULES.fullmatch(i['rules']) if i['how'] == HERE else i['rules'] is None) for i in items)
                    and (author is None or author_ok(author)))
    except (KeyError, TypeError, ValueError):
        declared = False
    if not declared or build(items, documents, author)[0] != data:
        raise CommunityError('NOT_CANONICAL', 'the package is not what MCL writes for that content: something was added, changed or said twice')
    return {'manifest': manifest, 'items': items, 'documents': documents, 'author': author}


def author_ok(value):
    return isinstance(value, str) and 0 < len(value) <= MAX_AUTHOR and privacy.is_clean(value)
