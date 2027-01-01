"""Typed errors of the service layer. Same wire shape as mcl_core: {'error': {code, message, retryable, [field]}}.

Messages are static English sentences chosen by this module. They never contain catalog text, queries,
filesystem paths or project names: the caller already knows what it sent.

F05-005: an error may also carry ``reason``, a machine-readable code from a closed set written by MCL (for example
STORE_MIGRATION_REQUIRED or DESTINATION_EXISTS). It is never free text and never echoes input.
"""
from mcl_core.errors import CoreError

CODES = ('INVALID_ARGUMENT', 'NOT_FOUND', 'CONFLICT', 'REFUSED', 'UNAVAILABLE', 'INTERNAL')
# Core codes that are preserved verbatim when a CoreError crosses the service boundary.
CORE_CODES = ('INVALID_ARGUMENT', 'NOT_FOUND', 'TIMEOUT', 'CURSOR_STALE', 'SCHEMA_UNSUPPORTED', 'UNAVAILABLE')

_CORE_MESSAGES = {
    'INVALID_ARGUMENT': 'the catalog rejected an argument',
    'NOT_FOUND': 'the catalog has no such item',
    'TIMEOUT': 'the catalog query exceeded its deadline; narrow the query or filters',
    'CURSOR_STALE': 'the cursor is no longer valid; restart the search without it',
    'SCHEMA_UNSUPPORTED': 'the catalog schema version is not supported by this MCL',
    'UNAVAILABLE': 'the catalog is unavailable',
}


class ServiceError(Exception):
    code = 'INTERNAL'

    def __init__(self, code, message, field=None, retryable=False, reason=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field
        self.retryable = retryable
        self.reason = reason

    def to_dict(self):
        err = {'code': self.code, 'message': self.message, 'retryable': self.retryable}
        if self.field:
            err['field'] = self.field
        if self.reason:
            err['reason'] = self.reason
        return {'error': err}


def invalid(message, field=None, reason=None):
    return ServiceError('INVALID_ARGUMENT', message, field, reason=reason)


def not_found(message='not found', field=None):
    return ServiceError('NOT_FOUND', message, field)


def conflict(message, field=None, reason=None):
    return ServiceError('CONFLICT', message, field, reason=reason)


def refused(message, field=None, reason=None):
    return ServiceError('REFUSED', message, field, reason=reason)


def unavailable(message, retryable=True, reason=None):
    return ServiceError('UNAVAILABLE', message, None, retryable, reason=reason)


def from_core(exc):
    """Map a mcl_core CoreError keeping its code, field and retryable flag, with a static message."""
    code = exc.code if exc.code in CORE_CODES else 'INTERNAL'
    msg = _CORE_MESSAGES.get(code, 'internal error')
    return ServiceError(code, msg, getattr(exc, 'field', None), bool(getattr(exc, 'retryable', False)))


def to_error(exc):
    """Any exception -> ServiceError. Unexpected ones reveal only a generic message."""
    if isinstance(exc, ServiceError):
        return exc
    if isinstance(exc, CoreError):
        return from_core(exc)
    return ServiceError('INTERNAL', 'internal error', None, False)


def error_response(exc):
    return to_error(exc).to_dict()
