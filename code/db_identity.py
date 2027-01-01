"""Logical identity of an SQLite database (F05-004-R1, findings F-08 and F-10). Standard library only, read-only.

Two pieces, shared by mcl_library.exchange.backup and code/migrate.py --backup:

- read_header(path): the first 100 bytes of the file, parsed WITHOUT opening SQLite (no -wal/-shm can appear). It
  refuses empty, short and non-SQLite files. Its user_version may be stale while a WAL holds frames for page 1.
- identity(conn): schema digest, user_version, application_id, per-table row counts and one canonical content digest.
  Every table that stores rows is read in a total order (rowid, or every column for WITHOUT ROWID tables); every value
  is framed with its SQLite storage class (typeof) and its length, so 1, 1.0, '1' and x'31' never collide. Rows are
  streamed (fetchmany); nothing is loaded whole. Virtual tables are skipped: their rows live in their shadow tables,
  which are read like any other table.

identity() does not open a transaction itself: for a consistent snapshot the caller runs it inside ONE read
transaction (BEGIN; ... COMMIT) of the connection it passes. Equal identities mean the same logical content, not
byte-identical files and not authenticity: a hash says nothing about who wrote the data.

F05-004-R1.1 (GPT-R1-02): two databases can be equal to each other and still not be an MCL store. A third, separate
check compares the STRUCTURE of a database with a reference profile (structure(), profile_problems()). The reference is
built by the caller from MCL's own versioned SQL (code/migrate.py: reference_profile); nothing here ever runs SQL taken
from the database under inspection: only PRAGMAs that read the schema. Four different things, never mixed:
  1. SQLite integrity (PRAGMA integrity_check)   2. logical identity (identity(), differences())
  3. compatibility with an MCL profile (profile_problems())   4. authenticity: NOT provided by any of them.
"""
import hashlib
import struct

SQLITE_MAGIC = b'SQLite format 3\x00'
FETCH = 512


class IdentityError(Exception):
    pass


def read_header(path):
    """Parse the 100-byte SQLite header of ``path`` without SQLite. Raises IdentityError for empty/short/foreign."""
    with open(path, 'rb') as f:
        head = f.read(100)
    if not head:
        raise IdentityError('the file is empty: not a database')
    if len(head) < 100 or not head.startswith(SQLITE_MAGIC):
        raise IdentityError('the file is not an SQLite database (header)')
    page_size = struct.unpack('>H', head[16:18])[0]
    return {'page_size': 65536 if page_size == 1 else page_size, 'write_version': head[18], 'read_version': head[19],
            'wal': head[18] == 2 or head[19] == 2, 'user_version': struct.unpack('>i', head[60:64])[0],
            'application_id': struct.unpack('>i', head[68:72])[0]}


def _q(name):
    return '"' + name.replace('"', '""') + '"'


def _frame(h, tag, payload):
    h.update(tag)
    h.update(struct.pack('>Q', len(payload)))
    h.update(payload)


_TAGS = {b'null': b'n', b'integer': b'i', b'real': b'r', b'text': b't', b'blob': b'b'}


def _value(h, kind, v):
    tag = _TAGS.get(kind if isinstance(kind, bytes) else str(kind).encode('ascii'))
    if tag is None:
        raise IdentityError('unexpected SQLite storage class')
    if tag == b'n':
        payload = b''
    elif tag == b'i':
        payload = str(int(v)).encode('ascii')
    elif tag == b'r':
        payload = float(v).hex().encode('ascii')
    else:  # text and blob arrive as bytes (text_factory=bytes): raw stored bytes, no decoding
        payload = bytes(v)
    _frame(h, tag, payload)


def _tables(conn):
    """[(name, without_rowid)] of every table that stores rows, sorted by name. Views and virtual tables excluded."""
    out = []
    for row in conn.execute('PRAGMA main.table_list'):
        schema, name, typ, wr = row[0], row[1], row[2], row[4]
        name = name.decode('utf-8') if isinstance(name, bytes) else name
        typ = typ.decode('ascii') if isinstance(typ, bytes) else typ
        if (schema if isinstance(schema, str) else schema.decode()) != 'main' or typ not in ('table', 'shadow'):
            continue
        if name in ('sqlite_schema', 'sqlite_master', 'sqlite_temp_master', 'sqlite_temp_schema'):
            continue
        out.append((name, bool(wr)))
    return sorted(out)


def identity(conn):
    """Logical identity of the database behind ``conn`` (see module docstring). Read-only."""
    old_factory = conn.text_factory
    conn.text_factory = bytes
    try:
        uv = conn.execute('PRAGMA user_version').fetchone()[0]
        app = conn.execute('PRAGMA application_id').fetchone()[0]
        hs = hashlib.sha256()
        for row in conn.execute('SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name'):
            for v in row:
                _frame(hs, b's', b'' if v is None else bytes(v))
        hc = hashlib.sha256()
        counts = {}
        for name, without_rowid in _tables(conn):
            cols = [r[1].decode('utf-8') if isinstance(r[1], bytes) else r[1]
                    for r in conn.execute(f'PRAGMA main.table_info({_q(name)})')]
            sel = ', '.join(f'typeof({_q(c)}), {_q(c)}' for c in cols)
            if without_rowid:
                order = ', '.join(str(2 * i + 2) for i in range(len(cols)))
                sql = f'SELECT {sel} FROM main.{_q(name)} ORDER BY {order}'
            else:
                sql = f'SELECT _rowid_, {sel} FROM main.{_q(name)} ORDER BY _rowid_'
            _frame(hc, b'T', name.encode('utf-8'))
            _frame(hc, b'C', '\x00'.join(cols).encode('utf-8'))
            n = 0
            cur = conn.execute(sql)
            while True:
                rows = cur.fetchmany(FETCH)
                if not rows:
                    break
                for r in rows:
                    hc.update(b'R')
                    if without_rowid:
                        vals = r
                    else:
                        _frame(hc, b'k', str(int(r[0])).encode('ascii'))
                        vals = r[1:]
                    for i in range(0, len(vals), 2):
                        _value(hc, vals[i], vals[i + 1])
                    n += 1
            _frame(hc, b'N', str(n).encode('ascii'))
            counts[name] = n
        return {'user_version': uv, 'application_id': app, 'schema_sha256': hs.hexdigest(), 'tables': counts,
                'rows_total': sum(counts.values()), 'content_sha256': hc.hexdigest()}
    finally:
        conn.text_factory = old_factory


def _affinity(decl):
    """SQLite column affinity of a declared type (https://sqlite.org/datatype3.html, section 3.1)."""
    t = (decl or '').upper()
    if 'INT' in t:
        return 'INTEGER'
    if 'CHAR' in t or 'CLOB' in t or 'TEXT' in t:
        return 'TEXT'
    if 'BLOB' in t or not t:
        return 'BLOB'
    if 'REAL' in t or 'FLOA' in t or 'DOUB' in t:
        return 'REAL'
    return 'NUMERIC'


def _s(v):
    return v.decode('utf-8', 'replace') if isinstance(v, bytes) else v


def _object(conn, name, typ, without_rowid):
    """Structure of one table-like object of ``main`` from PRAGMAs (table_xinfo, index_list, index_xinfo,
    foreign_key_list). Only called for names of the REFERENCE whose type already matched, so a hostile view or
    virtual table posing under another name is never expanded."""
    if typ == 'virtual':
        # Not expanded further: the kind is compared, and the shadow tables are compared as ordinary tables. Limit,
        # measured (F05-004-R1.1 probe P1_probe_b_vtab_connect, SQLite 3.45.3): PRAGMA table_list, like the
        # integrity_check every caller already runs, CONNECTS a virtual table's module; FTS5 then runs its own fixed
        # "SELECT k, v FROM <name>_config". That is compiled SQLite code (no extension loading is ever enabled),
        # not SQL text taken from the inspected file.
        return {'type': typ, 'without_rowid': without_rowid}
    q = _q(name)
    cols = [(_s(r[1]), _affinity(_s(r[2])), int(r[3]), int(r[5]), int(r[6]))
            for r in conn.execute(f'PRAGMA main.table_xinfo({q})')]
    obj = {'type': typ, 'without_rowid': without_rowid, 'columns': cols}
    pk = [r for r in conn.execute(f'PRAGMA main.table_xinfo({q})') if r[5]]
    obj['rowid_alias'] = bool(not without_rowid and len(pk) == 1 and (_s(pk[0][2]) or '').upper() == 'INTEGER')
    uniq, idx = set(), {}
    for r in conn.execute(f'PRAGMA main.index_list({q})'):
        iname, unique, origin, partial = _s(r[1]), int(r[2]), _s(r[3]), int(r[4])
        keys = tuple(_s(k[2]) for k in conn.execute(f'PRAGMA main.index_xinfo({_q(iname)})') if k[5])
        if origin in ('u', 'pk'):
            uniq.add((origin, unique, keys))
        else:
            idx[iname] = (unique, partial, keys)
    obj['unique'] = sorted(uniq)
    obj['indexes'] = idx
    obj['foreign_keys'] = sorted((_s(r[2]), _s(r[3]), _s(r[4]) if r[4] is not None else None)
                                 for r in conn.execute(f'PRAGMA main.foreign_key_list({q})'))
    return obj


def _table_list(conn):
    out = {}
    for row in conn.execute('PRAGMA main.table_list'):
        if _s(row[0]) != 'main':
            continue
        name = _s(row[1])
        if name.startswith('sqlite_'):  # SQLite's own tables (sqlite_schema, sqlite_stat1, sqlite_sequence)
            continue
        out[name] = (_s(row[2]), bool(row[4]))
    return out


def structure(conn):
    """Structural profile of every table, virtual table and shadow table of ``main`` (SQLite's own tables excluded),
    plus user_version and application_id. Read-only; meant for the REFERENCE database built from MCL's own SQL."""
    old_factory = conn.text_factory
    conn.text_factory = bytes
    try:
        objects = {name: _object(conn, name, typ, wr) for name, (typ, wr) in sorted(_table_list(conn).items())
                   if typ in ('table', 'virtual', 'shadow')}
        return {'user_version': conn.execute('PRAGMA user_version').fetchone()[0],
                'application_id': conn.execute('PRAGMA application_id').fetchone()[0], 'objects': objects}
    finally:
        conn.text_factory = old_factory


# Exactly what SQLite writes for a table, an index or a view. A row edited by hand can say another type (SQLite runs a trigger
# whose type is TRIGGER) or another text; what is not one of these is taken for a trigger.
_NOT_A_TRIGGER = """(type='table' AND (sql GLOB 'CREATE TABLE *' OR sql GLOB 'CREATE VIRTUAL TABLE *'))
 OR (type='index' AND (sql IS NULL OR sql GLOB 'CREATE INDEX *' OR sql GLOB 'CREATE UNIQUE INDEX *'))
 OR (type='view' AND sql GLOB 'CREATE VIEW *')"""


def trigger_digest(conn):
    """None if ``main`` has no trigger; otherwise a sha256 over the name, table and text of all of them. A trigger acts on
    every write, whoever makes it, so a file that MCL is going to write to or to call verified may only have the ones MCL
    creates (a catalog or library: none). profile_problems() tolerates extra objects and does not look at them."""
    rows = conn.execute(f"SELECT name, tbl_name, sql FROM main.sqlite_master WHERE ({_NOT_A_TRIGGER}) IS NOT 1 ORDER BY name").fetchall()
    return hashlib.sha256(repr([tuple(map(_s, r)) for r in rows]).encode('utf-8', 'surrogatepass')).hexdigest() if rows else None


def profile_problems(conn, expected):
    """Fixed codes describing where the database behind ``conn`` departs from the reference profile ``expected``
    (from structure()); [] means COMPATIBLE WITH THAT MCL PROFILE, which is not authenticity. Every object of the
    reference must exist with the same kind (ordinary/virtual/shadow; a view does not count), WITHOUT ROWID flag,
    columns (name, affinity, NOT NULL, primary-key position, hidden), rowid alias, UNIQUE/PRIMARY KEY constraints,
    foreign keys and named indexes (columns, uniqueness, partial). Extra objects are tolerated. CHECK constraints and
    the text of partial-index conditions are not compared. Codes only name objects of the reference (never text read
    from the inspected file). user_version and application_id must equal the reference's."""
    old_factory = conn.text_factory
    conn.text_factory = bytes
    try:
        out = []
        if conn.execute('PRAGMA user_version').fetchone()[0] != expected['user_version']:
            out.append('USER_VERSION')
        if conn.execute('PRAGMA application_id').fetchone()[0] != expected['application_id']:
            out.append('APPLICATION_ID')
        have = _table_list(conn)
        for name, ref in expected['objects'].items():
            if name not in have:
                out.append('MISSING:' + name)
                continue
            typ, wr = have[name]
            if typ != ref['type']:
                out.append('KIND:' + name)
                continue
            if wr != ref['without_rowid']:
                out.append('WITHOUT_ROWID:' + name)
                continue
            got = _object(conn, name, typ, wr)
            for key in ('columns', 'rowid_alias', 'unique', 'foreign_keys'):
                if key in ref and got.get(key) != ref[key]:
                    out.append(key.upper() + ':' + name)
            for iname, idef in ref.get('indexes', {}).items():
                if got['indexes'].get(iname) != idef:
                    out.append('INDEX:' + iname)
        return out
    finally:
        conn.text_factory = old_factory


def differences(a, b):
    """Human-readable list of what differs between two identities (empty list: same logical content)."""
    out = []
    for k, label in (('user_version', 'schema version (user_version)'), ('application_id', 'application_id'),
                     ('schema_sha256', 'schema'), ('tables', 'row counts'), ('content_sha256', 'content')):
        if a.get(k) != b.get(k):
            out.append(label + ' differs')
    return out
