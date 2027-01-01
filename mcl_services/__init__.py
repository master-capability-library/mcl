"""MCL application services (F05-004): typed use cases shared by the CLI and the future GUI.

Standard library only. Not imported by mcl_core or mcl_mcp; nothing here is exposed through MCP.
Presentation layers call these services and never SQL.
"""
from .catalog import CatalogService
from .errors import ServiceError, error_response
from .library import LibraryService
from .projects import ProjectService
from .projects_store import CONTRACT as PROJECTS_CONTRACT

__all__ = ['CatalogService', 'LibraryService', 'ProjectService', 'ServiceError', 'error_response', 'PROJECTS_CONTRACT']
__version__ = '0.1.0-alpha.1'
