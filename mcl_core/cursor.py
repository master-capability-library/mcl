"""Opaque keyset cursors.

A cursor carries the sort key of the last item returned, a prefix of the dataset token
and a prefix of the request fingerprint. It is rejected if the dataset token changed
(CURSOR_STALE), if it is reused with a different query/filters (INVALID_ARGUMENT) or if
its checksum does not match (accidental corruption).

Limits, stated plainly (F03-AUDIT-001 AUD-14): the cursor is opaque by convention but NOT
tamper-proof. The checksum is an unkeyed hash, so a caller can forge a cursor that skips
ahead; that only changes which rows *it* is shown, because key values are only ever bound
as SQL parameters. The sort key reveals an internal row id. The dataset token fingerprints
the import ledger and migrations, not row contents.
"""
import base64, hashlib, json, math

from .errors import InvalidArgument, StaleCursor

MAX_CURSOR_LEN = 512
SQLITE_INT_MAX = 2 ** 63 - 1
_KEYS = {'v', 't', 'f', 'k', 'c'}


def _canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def fingerprint(obj):
    return hashlib.sha256(_canon(obj).encode()).hexdigest()


def _check(body):
    return hashlib.sha256(_canon(body).encode()).hexdigest()[:16]


def encode(token, fp, key):
    body = {'v': 1, 't': token[:16], 'f': fp[:16], 'k': list(key)}
    body['c'] = _check(body)
    return base64.urlsafe_b64encode(_canon(body).encode()).decode().rstrip('=')


def _strict(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError('duplicate key')
        d[k] = v
    return d


def decode(cursor, token, fp, key_shape):
    """key_shape: tuple of python types, e.g. (float, int) or (int,)."""
    if not isinstance(cursor, str) or not cursor or len(cursor) > MAX_CURSOR_LEN:
        raise InvalidArgument('invalid cursor', field='cursor')
    try:
        raw = base64.urlsafe_b64decode(cursor + '=' * (-len(cursor) % 4))
        body = json.loads(raw.decode('ascii'), object_pairs_hook=_strict,
                          parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))
    except (ValueError, UnicodeDecodeError):
        raise InvalidArgument('invalid cursor', field='cursor') from None
    if not isinstance(body, dict) or set(body) != _KEYS or body['v'] != 1:
        raise InvalidArgument('invalid cursor', field='cursor')
    c = body.pop('c')
    if c != _check(body):
        raise InvalidArgument('invalid cursor (checksum)', field='cursor')
    if body['t'] != token[:16]:
        raise StaleCursor('cursor belongs to a different dataset state; restart the search', field='cursor')
    if body['f'] != fp[:16]:
        raise InvalidArgument('cursor does not belong to this query and filters', field='cursor')
    k = body['k']
    if not isinstance(k, list) or len(k) != len(key_shape):
        raise InvalidArgument('invalid cursor', field='cursor')
    out = []
    for v, t in zip(k, key_shape):
        if t is int and (isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= SQLITE_INT_MAX):
            raise InvalidArgument('invalid cursor', field='cursor')
        if t is float and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)):
            raise InvalidArgument('invalid cursor', field='cursor')
        out.append(t(v))
    return tuple(out)
