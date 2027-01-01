"""MCL Core Engine (F03). Read-only query layer over the MCL staging SQLite database.

Standard library only. The public contract is documented in docs/F03_CORE_CONTRACT.md.
"""
from .engine import CONTRACT_VERSION, Engine, error_response
from .errors import CoreError, InvalidArgument, NotFound, QueryTimeout, SchemaUnsupported, StaleCursor

__all__ = ['CONTRACT_VERSION', 'Engine', 'error_response', 'CoreError', 'InvalidArgument', 'NotFound',
           'QueryTimeout', 'SchemaUnsupported', 'StaleCursor']
__version__ = '0.1.0-alpha.1'
