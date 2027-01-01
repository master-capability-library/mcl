"""MCP 2026-07-28 over stdio, tools only (standard library only; no network, no subprocess, no file access:
the one exception of the package is activity.py, off by default).

Wire rules implemented (official schema/2026-07-28 and spec pages, read 2026-12-10):
- one UTF-8 JSON-RPC message per line; nothing but MCP messages on stdout; logs to stderr; exit on stdin EOF;
- every request carries params._meta with io.modelcontextprotocol/protocolVersion and .../clientCapabilities;
- methods: server/discover, tools/list, tools/call; every result has resultType 'complete' and _meta serverInfo;
  discover and tools/list are cacheable (ttlMs, cacheScope);
- unsupported version -> -32022 {supported, requested}; unknown tool -> -32602; unknown method -> -32601.
Not implemented (MVP, ADR-F04 D2): the legacy initialize era, subscriptions/listen, resources, prompts, progress.
"""
import json, sys, time

from mcl_core import CONTRACT_VERSION

from . import tools as T

PROTOCOL_VERSION = '2026-07-28'
SUPPORTED_VERSIONS = [PROTOCOL_VERSION]
SERVER_INFO = {'name': 'mcl-mcp', 'version': '0.1.0-alpha.1', 'title': 'MCL capability catalog (read-only)'}
META_VERSION = 'io.modelcontextprotocol/protocolVersion'
META_CAPS = 'io.modelcontextprotocol/clientCapabilities'
META_CLIENT = 'io.modelcontextprotocol/clientInfo'  # optional and self-reported: only activity.py looks at it, and nothing depends on it
MAX_LINE_BYTES = 64 * 1024
MAX_DEPTH = 32
LIST_TTL_MS = 3_600_000
INSTRUCTIONS = ('Read-only search over the MCL catalog of agent capabilities (observations from research snapshots). '
                + T.COMMON + ' Use mcl_search first, then mcl_get_observation / mcl_get_location / mcl_get_versions for detail, '
                'and mcl_stats for valid filter values and limits.')

PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND, INVALID_PARAMS, INTERNAL_ERROR = -32700, -32600, -32601, -32602, -32603
UNSUPPORTED_VERSION = -32022


class RpcError(Exception):
    def __init__(self, code, message, data=None):
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


def _depth(obj, limit):
    """Iterative nesting depth check (no recursion on attacker-controlled input)."""
    stack = [(obj, 1)]
    while stack:
        o, d = stack.pop()
        if d > limit:
            return False
        if isinstance(o, dict):
            stack.extend((v, d + 1) for v in o.values())
        elif isinstance(o, list):
            stack.extend((v, d + 1) for v in o)
    return True


def _echoable(s):
    """False if `s` holds a lone UTF-16 surrogate: a JSON escape such as \\ud800 is parsed, but it has no UTF-8 form, so
    a message that repeats it could not be written."""
    return s.isascii() or not any('\ud800' <= ch <= '\udfff' for ch in s)


def _valid_id(i):
    return (isinstance(i, str) and len(i) <= 256 and _echoable(i)) or (isinstance(i, int) and not isinstance(i, bool))


def _requested(version):
    """The version the client asked for, as it goes in the error; None if it is not a short string that can be written."""
    return version if isinstance(version, str) and len(version) <= 64 and _echoable(version) else None


class Server:
    def __init__(self, engine, log=None, teller=None):
        self.tools = T.Tools(engine)
        self.log = log or (lambda msg: None)
        self.teller, self.told = teller, None       # activity.py, None by default; `told`: what to tell it when the line is written

    # ------------------------------------------------------------------ framing
    @staticmethod
    def _line(obj):
        return T.dumps(obj).encode('utf-8') + b'\n'

    def _result(self, rid, result):
        return {'jsonrpc': '2.0', 'id': rid, 'result': {**result, 'resultType': 'complete',
                                                        '_meta': {'io.modelcontextprotocol/serverInfo': SERVER_INFO}}}

    @staticmethod
    def _error(rid, code, message, data=None):
        err = {'code': code, 'message': message}
        if data is not None:
            err['data'] = data
        return {'jsonrpc': '2.0', 'id': rid, 'error': err}

    # ------------------------------------------------------------------ one line in, zero or one line out
    def handle_line(self, raw):
        """raw: bytes of one line without the trailing newline. Returns bytes to write (with newline) or None."""
        t0, self.told = time.perf_counter(), None
        try:
            msg = json.loads(raw.decode('utf-8'))
        except (UnicodeDecodeError, ValueError, RecursionError):
            self.log('parse_error')
            return self._line(self._error(None, PARSE_ERROR, 'Parse error'))
        if not _depth(msg, MAX_DEPTH):
            return self._line(self._error(None, INVALID_REQUEST, 'Invalid request: nesting too deep'))
        if not isinstance(msg, dict) or msg.get('jsonrpc') != '2.0':
            return self._line(self._error(None, INVALID_REQUEST, 'Invalid request'))
        method = msg.get('method')
        if method is None:
            return None  # a response from the client: this server never sends requests, so it is ignored
        if not isinstance(method, str):
            return self._line(self._error(msg.get('id') if _valid_id(msg.get('id')) else None, INVALID_REQUEST, 'Invalid request'))
        if 'id' not in msg:
            self.log(f'notification method_len={len(method)}')
            return None  # notifications (e.g. notifications/cancelled) need no answer; requests run synchronously
        rid = msg['id']
        if not _valid_id(rid):
            return self._line(self._error(None, INVALID_REQUEST, 'Invalid request: id must be a string or an integer'))
        try:
            out = self.dispatch(method, msg.get('params'), rid)
            line = self._line(out)  # inside: a result that cannot be written is an internal error, not the end of the server
        except RpcError as ex:
            out = self._error(rid, ex.code, ex.message, ex.data)
            line = self._line(out)
        except Exception as ex:  # never leak tracebacks, paths or input
            self.told = self.told and (self.told[0], True, None)
            self.log(f'internal {type(ex).__name__}')
            out = self._error(rid, INTERNAL_ERROR, 'Internal error', {'class': type(ex).__name__})
            line = self._line(out)
        self.log(f'method={method if method in ("server/discover", "tools/list", "tools/call") else "other"} '
                 f'ok={"error" not in out} bytes={len(line)} ms={round((time.perf_counter() - t0) * 1000, 1)}')
        return line

    def _check_meta(self, params, method):
        if method == 'initialize':  # legacy era: answer with the versions this server supports (spec: SHOULD name them)
            req = params.get('protocolVersion') if isinstance(params, dict) else None
            raise RpcError(UNSUPPORTED_VERSION, 'Unsupported protocol version',
                           {'supported': SUPPORTED_VERSIONS, 'requested': _requested(req)})
        if not isinstance(params, dict) or not isinstance(params.get('_meta'), dict):
            raise RpcError(INVALID_PARAMS, 'Invalid params: _meta is required')
        meta = params['_meta']
        ver = meta.get(META_VERSION)
        if not isinstance(ver, str):
            raise RpcError(INVALID_PARAMS, f'Invalid params: _meta["{META_VERSION}"] is required')
        if ver not in SUPPORTED_VERSIONS:
            raise RpcError(UNSUPPORTED_VERSION, 'Unsupported protocol version',
                           {'supported': SUPPORTED_VERSIONS, 'requested': _requested(ver)})
        if not isinstance(meta.get(META_CAPS), dict):
            raise RpcError(INVALID_PARAMS, f'Invalid params: _meta["{META_CAPS}"] is required')

    def dispatch(self, method, params, rid):
        if method not in ('server/discover', 'tools/list', 'tools/call', 'initialize'):
            raise RpcError(METHOD_NOT_FOUND, 'Method not found')
        self._check_meta(params, method)
        if method == 'server/discover':
            return self._result(rid, {'supportedVersions': SUPPORTED_VERSIONS, 'capabilities': {'tools': {'listChanged': False}},
                                      'instructions': INSTRUCTIONS, 'ttlMs': LIST_TTL_MS, 'cacheScope': 'private'})
        if method == 'tools/list':
            if 'cursor' in params:
                raise RpcError(INVALID_PARAMS, 'Invalid params: this server never issues a tools/list cursor')
            return self._result(rid, {'tools': self.tools.listing(), 'ttlMs': LIST_TTL_MS, 'cacheScope': 'private'})
        # tools/call
        name, args = params.get('name'), params.get('arguments', {})
        if not isinstance(name, str) or name not in self.tools.by_name:
            raise RpcError(INVALID_PARAMS, 'Unknown tool')
        if not isinstance(args, dict):
            raise RpcError(INVALID_PARAMS, 'Invalid params: arguments must be an object')

        def frame(structured, is_error):
            return self._line(self._result(rid, self._tool_result(structured, is_error)))
        if self.teller is not None:                 # neither of its two calls waits or fails
            self.teller.asked(name, params['_meta'].get(META_CLIENT))
            self.told = (name, True, None)          # until there is an answer: what was asked never stays without an end
        structured, is_error = self.tools.call(name, args, frame)
        if self.teller is not None:
            self.told = (name, is_error, structured)
        return self._result(rid, self._tool_result(structured, is_error))

    @staticmethod
    def _tool_result(structured, is_error):
        res = {'content': [{'type': 'text', 'text': T.dumps(structured)}], 'structuredContent': structured}
        if is_error:
            res['isError'] = True
        return res

    # ------------------------------------------------------------------ stdio loop
    def serve(self, rfile, wfile):
        """rfile/wfile: binary streams. Returns when rfile reaches EOF."""
        while True:
            raw = rfile.readline(MAX_LINE_BYTES + 1)
            if not raw:
                return
            if len(raw) > MAX_LINE_BYTES and not raw.endswith(b'\n'):
                while raw and not raw.endswith(b'\n'):  # discard the rest of the oversized line without buffering it
                    raw = rfile.readline(MAX_LINE_BYTES)
                self.log('oversized_line')
                self.told = None
                out = self._line(self._error(None, INVALID_REQUEST, 'Invalid request: message too large'))
            else:
                raw = raw.rstrip(b'\r\n')
                if not raw.strip():
                    continue
                out = self.handle_line(raw)
            if out is not None:
                wfile.write(out)
                wfile.flush()
                if self.told is not None:
                    self.teller.answered(*self.told)


def stderr_log(msg):
    """Log lines carry no query text, tool arguments or paths."""
    try:
        sys.stderr.write(f'mcl-mcp {time.strftime("%H:%M:%S")} {msg}\n')
        sys.stderr.flush()
    except OSError:  # the client closed the log: the answers do not depend on it
        pass


__all__ = ['Server', 'PROTOCOL_VERSION', 'SUPPORTED_VERSIONS', 'CONTRACT_VERSION']
