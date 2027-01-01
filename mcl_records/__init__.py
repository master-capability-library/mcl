"""What the records of MCL have in common: recommendations, review sheets, experiments and contributions.

A record is one JSON object. Its `digest` is the SHA-256 of its canonical form without that key, so two people can tell
whether they hold the same record; it does not say who wrote it. What a third party wrote travels only under a key named
`untrusted`. Nothing here opens a database, a connection or a process. Standard library only.
"""
import hashlib, json, os, time
from pathlib import Path

from mcl_library import exchange
from mcl_library.exchange import StrictJSONError

MAX_BYTES = 4 * 1024 * 1024
PACKAGE, SKILL_MD = 'local-package-sha256-v1', 'local-skill-md-sha256'
SAME, DIFFERENT, UNKNOWN = 'SAME', 'DIFFERENT', 'UNKNOWN'
COMPUTED_HERE, DECLARED = 'COMPUTED_HERE', 'DECLARED'


class RecordError(Exception):
    """`code` is fixed; the message never repeats text of the record."""

    def __init__(self, code, message):
        super().__init__(f'{code}: {message}')
        self.code = code


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def canonical(value):
    """The bytes that are hashed: sorted keys, no spaces, UTF-8, no NaN or infinity, only string keys."""
    todo = [value]
    while todo:
        v = todo.pop()
        if isinstance(v, dict):
            if not all(isinstance(k, str) for k in v):
                raise RecordError('BAD_RECORD', 'the keys of a record are strings')
            todo += v.values()
        elif isinstance(v, (list, tuple)):
            todo += v
        elif not (v is None or isinstance(v, (str, int, float))):
            raise RecordError('BAD_RECORD', 'a record holds only JSON values')
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8')
    except ValueError:                       # NaN, infinity or a lone surrogate
        raise RecordError('BAD_RECORD', 'a record holds only finite numbers and valid Unicode') from None


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def seal(body):
    if 'digest' in body:
        raise RecordError('BAD_RECORD', 'the record already has a digest')
    return {**body, 'digest': digest(body)}


def intact(record):
    return isinstance(record, dict) and record.get('digest') == digest({k: v for k, v in record.items() if k != 'digest'})


def loads(data):
    """One record from bytes, strictly: repeated keys, NaN, lone surrogates, excessive depth or size are refused."""
    if len(data) > MAX_BYTES:
        raise RecordError('TOO_LARGE', f'a record has at most {MAX_BYTES} bytes')
    try:
        value = exchange.strict_loads(data)
    except StrictJSONError as e:
        raise RecordError(e.code, 'the file is not a strict JSON record') from None
    if not isinstance(value, dict):
        raise RecordError('BAD_RECORD', 'a record is a JSON object')
    return value


def read(path):
    try:
        with open(path, 'rb') as f:
            data = f.read(MAX_BYTES + 1)
    except OSError:
        raise RecordError('UNREADABLE', 'the file cannot be read') from None
    return loads(data)


def dumps(record):
    """The readable form for a file. The digest does not depend on it."""
    canonical(record)
    return (json.dumps(record, ensure_ascii=False, indent=1) + '\n').encode('utf-8')


def write_new(path, data, what='record'):
    """Write bytes under a name that nobody uses. Never overwrites, never goes through a link; the name appears only with
    the whole content under it. Returns the SHA-256 of the file."""
    try:
        dest = exchange.new_file_destination(path, what)
        tmp, owned = exchange._create_own_temp(dest.parent, dest.name, 'record')
    except exchange.ExchangeError as e:
        raise RecordError('DESTINATION', str(e)) from None
    except OSError:
        raise RecordError('DESTINATION', 'the file cannot be created there') from None
    try:
        with open(tmp, 'r+b') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        if Path(tmp).read_bytes() != data:
            raise RecordError('DESTINATION', 'what was written is not what was read back')
        exchange._publish(tmp, dest, owned, what)
    except exchange.ExchangeError as e:
        exchange._remove_owned(tmp, owned)
        raise RecordError('DESTINATION', str(e)) from None
    except BaseException:
        exchange._remove_owned(tmp, owned)
        raise
    return hashlib.sha256(data).hexdigest()


# --- which version of a capability a record speaks of -----------------------------------------------------------------------

def _digests(item):
    return {h['method']: h['digest'] for h in (item.get('hashes') or {}).get('items', ()) if h['method'] in (PACKAGE, SKILL_MD)}


def hash_origin(item):
    """COMPUTED_HERE if MCL read the package when it was imported; DECLARED if somebody else wrote its digests (an exchange);
    None if there are none. Only the importer of MCL writes `inspection` in the local snapshot, and only what it did."""
    if not _digests(item):
        return None
    said = (item.get('untrusted') or {}).get('inspection') or ()
    here = item.get('snapshot') == 'local' and 'package_hashes' in said and 'package_not_rescanned' not in said
    return COMPUTED_HERE if here else DECLARED


def subject(item):
    """The version an observation of mcl_core names. Nothing is guessed: what the library does not know is None, and that
    includes a digest that it only holds because somebody declared it (hash_origin says so)."""
    by = _digests(item) if hash_origin(item) == COMPUTED_HERE else {}
    return {'observation_id': item['id'], 'package_sha256': by.get(PACKAGE), 'skill_md_sha256': by.get(SKILL_MD),
            'commit_sha': (item.get('version') or {}).get('commit_sha')}


def same_version(a, b):
    """SAME, DIFFERENT or UNKNOWN. The package digest decides. Without it, only the same observation pinned to the same commit
    is the same version: a name, a path or a declared version prove nothing."""
    x, y = a.get('package_sha256'), b.get('package_sha256')
    if x and y:
        return SAME if x == y else DIFFERENT
    x, y = a.get('commit_sha'), b.get('commit_sha')
    if x and y and a.get('observation_id') == b.get('observation_id'):
        return SAME if x == y else DIFFERENT
    return UNKNOWN
