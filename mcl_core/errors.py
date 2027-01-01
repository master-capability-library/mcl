"""Typed errors of the MCL Core Engine contract. Every public failure maps to one code.

Messages are static English sentences written by the engine; they never contain catalog
text, query text or filesystem paths (only a file *name* when a database is missing)."""


class CoreError(Exception):
    code = 'INTERNAL'
    retryable = False

    def __init__(self, message, *, field=None):
        super().__init__(message)
        self.message = message
        self.field = field

    def to_dict(self):
        err = {'code': self.code, 'message': self.message, 'retryable': self.retryable}
        if self.field:
            err['field'] = self.field
        return {'error': err}


class InvalidArgument(CoreError):
    code = 'INVALID_ARGUMENT'


class NotFound(CoreError):
    code = 'NOT_FOUND'


class QueryTimeout(CoreError):
    code = 'TIMEOUT'
    retryable = True  # with a narrower query or filters


class StaleCursor(CoreError):
    code = 'CURSOR_STALE'
    retryable = True  # restart the search without the cursor


class SchemaUnsupported(CoreError):
    code = 'SCHEMA_UNSUPPORTED'


class Unavailable(CoreError):
    """Database missing, locked/busy, unreadable, or engine used from a non-owner thread."""
    code = 'UNAVAILABLE'

    def __init__(self, message, *, field=None, retryable=True):
        super().__init__(message, field=field)
        self.retryable = retryable
