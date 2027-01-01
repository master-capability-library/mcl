"""Read-only catalog use cases. A thin wrapper over mcl_core.Engine: search, ranking and ids are the core's.

The engine is bound to the thread that created it, so this service keeps one lazily opened engine per thread.
It never writes (the engine opens the database read-only) and never reimplements a query.
"""
import threading

from mcl_core import Engine
from mcl_core.errors import CoreError

from . import validation as V
from .errors import ServiceError, from_core, invalid, unavailable


class CatalogService:
    def __init__(self, db_path):
        self._path = db_path
        self._local = threading.local()

    # lifecycle -----------------------------------------------------------------------------------------------
    def _engine(self):
        e = getattr(self._local, 'engine', None)
        if e is None:
            try:
                e = Engine(self._path)
            except CoreError as exc:
                raise from_core(exc) from None
            except Exception:
                raise unavailable('the catalog could not be opened', retryable=False) from None
            self._local.engine = e
        return e

    def close(self):
        """Close the engine owned by the calling thread (other threads close their own)."""
        e = getattr(self._local, 'engine', None)
        if e is not None:
            self._local.engine = None
            try:
                e.close()
            except Exception:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _run(self, fn, *a, **kw):
        eng = self._engine()
        try:
            return getattr(eng, fn)(*a, **kw)
        except CoreError as exc:
            raise from_core(exc) from None

    # operations ----------------------------------------------------------------------------------------------
    def info(self):
        return self._run('info')

    def search(self, query=None, **contract_args):
        """Arguments are the core contract's (snapshots, kinds, domains, evidence, has_location, version, match,
        limit, cursor, include_total, deadline_ms). They are passed through untouched."""
        return self._run('search', query, **contract_args)

    def get_observation(self, obs_id, **kw):
        return self._run('get_observation', obs_id, **kw)

    def get_location(self, loc_id, **kw):
        return self._run('get_location', loc_id, **kw)

    def get_versions(self, public_id, **kw):
        return self._run('get_versions', public_id, **kw)

    def stats(self, **kw):
        return self._run('stats', **kw)

    def resolve_reference(self, obs_id):
        """Minimal exact reference to one observation, as declared by the catalog (nothing is verified or upgraded)."""
        V.observation_id(obs_id)
        res = self._run('get_observation', obs_id)
        item = res.get('item') or {}
        ver = item.get('version') or {}
        loc = (item.get('location') or {}).get('id')
        token = (res.get('dataset') or {}).get('token')
        if not isinstance(item.get('id'), str) or not token:
            raise ServiceError('INTERNAL', 'internal error')
        return {'observation_id': item['id'], 'location_id': loc if isinstance(loc, str) else None,
                'version': {'status': ver.get('status', 'UNKNOWN'), 'commit_sha': ver.get('commit_sha'),
                            'declared_ref': ver.get('declared_ref'), 'verified': False},
                'dataset_token': token, 'audit_status': item.get('audit_status', 'NOT_CHECKED')}
