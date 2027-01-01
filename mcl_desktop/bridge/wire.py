"""mcl-desktop/0.2 (candidate): what the window may ask and how the answer travels. One JSON object per line, UTF-8, over stdin and stdout.

    >  {"v": "mcl-desktop/0.2", "id": 7, "op": "library.card", "args": {"id": "mcl:obs:local:L-..."}}
    <  {"v": "mcl-desktop/0.2", "id": 7, "ok": true, "result": {...}}
    <  {"v": "mcl-desktop/0.2", "id": 7, "ok": false, "error": {"code", "message", "retryable", ["field"], ["reason"]}}

The first line is written by this side, before any question: {"v", "ready": true, "mode": "synthetic"}. The folder contract/ is the whole list
of questions: there is none that takes SQL, a path, a URL or a program. A key or a value that the list does not allow refuses the request.
A line that is too long loses the framing, so it is answered once with id 0 and the process ends.
"""
import json
import re
from pathlib import Path

PROTOCOL = 'mcl-desktop/0.2'
REQUEST_MAX, RESPONSE_MAX, ID_MAX = 32 * 1024, 512 * 1024, 2 ** 31 - 1
_KEYS = {'v', 'id', 'op', 'args'}


_HALF = re.compile('[\ud800-\udfff]')                           # half of a character cannot be written in UTF-8: no file or library takes it


def _text(most):
    return lambda v: isinstance(v, str) and len(v) <= most and '\x00' not in v and not _HALF.search(v)


_id = _text(200)


def _kind(word):
    """'text:256' -> a function that says whether a value is allowed. An unknown word is a mistake of ours: it stops the program."""
    name, _, rest = word.partition(':')
    if name == 'text':
        return _text(int(rest))
    if name == 'int':
        low, high = map(int, rest.split(':'))
        return lambda v: type(v) is int and low <= v <= high
    if name == 'one' and rest:
        words = frozenset(rest.split('|'))
        return lambda v: isinstance(v, str) and v in words
    if name == 'ids':
        most = int(rest)
        return lambda v: isinstance(v, list) and len(v) <= most and all(map(_id, v))
    return {'id': _id, 'sha': lambda v: isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v) is not None, 'flag': lambda v: type(v) is bool}[word]


def _questions(folder):
    out = {}
    for path in sorted(folder.glob('*.txt')):
        for line in path.read_text(encoding='utf-8').splitlines():
            verb, *args = line.split('#')[0].split() or [None]
            if verb is None:
                continue
            op, spec = f'{path.stem}.{verb}', {}
            if op in out or not re.fullmatch(r'[a-z]+\.[a-z_]+', op):
                raise ValueError('a question is repeated or has a bad name')
            for a in args:
                name, kind = a.split('=', 1)
                spec[name.rstrip('?')] = (not name.endswith('?'), _kind(kind))
            out[op] = spec
    return out


ARGS = _questions(Path(__file__).with_name('contract'))        # question -> {argument: (required, allowed(value))}


class Refused(Exception):
    """An answer of an area that is a no. The code is ours; the message says it in English for a log and never repeats what came in."""

    def __init__(self, code, message='', retryable=False, **more):
        super().__init__(message)
        self.code, self.retryable, self.more = code, retryable, more

    def error(self):
        return {**self.more, 'code': self.code, 'message': str(self), 'retryable': self.retryable}


class BadRequest(Refused):
    """A request that is not answered by any service."""

    def __init__(self, message, id=0, code='BAD_REQUEST', **more):
        super().__init__(code, message, **more)
        self.id = id


class Unframed(BadRequest):
    """Where the next request starts is not known any more."""


def read_line(stream):
    """The next request as bytes, or None when the other side closed. An unfinished last line is a closed side, not a request."""
    line = stream.readline(REQUEST_MAX + 1)
    if len(line) > REQUEST_MAX:
        raise Unframed('the request is too long', code='TOO_LARGE')
    return line if line.endswith(b'\n') else None


def _once(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError('repeated key')
    return out


def _no_constant(_name):
    raise ValueError('not a JSON number')


def parse(line):
    """bytes -> (id, op, args), or BadRequest."""
    try:
        doc = json.loads(line.decode('utf-8'), object_pairs_hook=_once, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        raise BadRequest('the request is not one JSON object in UTF-8') from None
    if not isinstance(doc, dict):
        raise BadRequest('the request is not one JSON object in UTF-8')
    n = doc.get('id')
    if type(n) is not int or not 1 <= n <= ID_MAX:
        raise BadRequest('the request has no valid id', field='id')
    if set(doc) != _KEYS or doc['v'] != PROTOCOL:
        raise BadRequest('the request is not of this protocol', n)
    op, args = doc['op'], doc['args']
    if not isinstance(op, str) or op not in ARGS:
        raise BadRequest('there is no such question', n, field='op')
    if not isinstance(args, dict) or not set(args) <= set(ARGS[op]):
        raise BadRequest('the question does not take those arguments', n, field='args')
    for name, (required, allowed) in ARGS[op].items():
        if name not in args:
            if required:
                raise BadRequest('an argument is missing', n, field=name)
        elif not allowed(args[name]):
            raise BadRequest('an argument does not have an allowed value', n, field=name)
    return n, op, args


def _encode(doc):
    # A name of a file in Windows may have half of a character. The host does not read a line with it, not even escaped, and would take us for dead.
    return _HALF.sub('\ufffd', json.dumps(doc, ensure_ascii=False, allow_nan=False, separators=(',', ':'))).encode('utf-8') + b'\n'


def ready(mode):
    return _encode({'v': PROTOCOL, 'ready': True, 'mode': mode})


def answer(id, result):
    line = _encode({'v': PROTOCOL, 'id': id, 'ok': True, 'result': result})
    if len(line) > RESPONSE_MAX:
        return failure(id, {'code': 'TOO_LARGE', 'message': 'the answer is too long', 'retryable': False})
    return line


def failure(id, error):
    """Always one line that the host can read, also when what an area put in its refusal does not fit in JSON or is too long."""
    try:
        line = _encode({'v': PROTOCOL, 'id': id, 'ok': False, 'error': error})
        if len(line) <= RESPONSE_MAX:
            return line
    except (TypeError, ValueError, RecursionError):
        pass
    return _encode({'v': PROTOCOL, 'id': id, 'ok': False, 'error': {'code': 'INTERNAL', 'message': 'internal error', 'retryable': False}})
