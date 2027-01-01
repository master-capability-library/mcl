"""Library use cases over the existing mcl_library functions (no logic is copied here).

Import is two-step: import_preview writes nothing and returns plan_sha256; import_apply re-scans and refuses
unless the caller passes the plan_sha256 of the preview and the packages are unchanged since.

What a package says about itself (name, description, licence, folder and file names) is third-party text: it leaves only
under `untrusted`, cleaned and with its heuristic signals (F-06). Outside it there are codes, hashes, counts and
identifiers written by MCL. The projection lists what may go outside: a field it does not know is not returned.
"""
import os
import re
import sqlite3

from mcl_core import text as core_text
from mcl_library import exchange as ex
from mcl_library import library as lib
from mcl_library import skills_import as si

from . import validation as V
from .errors import ServiceError, invalid, refused

_SHA = re.compile(r'[0-9a-f]{64}')
_MCL_ERRORS = (lib.LibraryError, si.ImportRefused, ex.ExchangeError)


def _guard(fn):
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except ServiceError:
            raise
        except _MCL_ERRORS as exc:  # static sentences written by mcl_library; capped, never a path
            raise refused(str(exc)[:200]) from None
        except ValueError:
            raise refused('the library operation was refused') from None
        except sqlite3.OperationalError:
            raise ServiceError('UNAVAILABLE', 'the library is unavailable', None, True) from None
        except sqlite3.DatabaseError:
            raise refused('the file is not a usable MCL library') from None
        except Exception:
            raise ServiceError('INTERNAL', 'internal error') from None
    wrapper.__name__ = fn.__name__
    return wrapper


PACKAGE_TRUST = 'untrusted_package_text'
_TEXT_MAX = 2000        # above every limit of mcl_library for these fields
_ACCEPTED = ('source_id', 'declared_ref', 'skill_md_sha256', 'package_sha256', 'package_files', 'package_bytes', 'signals', 'flags', 'kind', 'declares')
_ACCEPTED_TEXT = ('name', 'summary', 'license', 'locator', 'original_key', 'same_content_as')
_LEFT_OUT = ('reason', 'bytes', 'detail')       # of an entry that is rejected or skipped
_VERSION = ('id', 'imported_at', 'batch', 'declared_ref', 'signals', 'package_sha256', 'changed')


def _untrusted(source, keys):
    """The given texts of `source` (a string or a list of strings each) as one container of data."""
    u = core_text.Untrusted()
    for key in keys:
        value = source.get(key)
        if isinstance(value, (list, tuple)):
            u.texts(key, value, _TEXT_MAX, len(value))
        elif value is not None:
            u.text(key, value, _TEXT_MAX)
    out = u.build()
    out['trust'] = PACKAGE_TRUST
    return out


def _entry(source, outside, texts):
    return {**{k: source[k] for k in outside if k in source}, 'untrusted': _untrusted(source, texts)}


def _path_arg(value, field):
    """A filesystem path argument: str or PathLike, non-empty. The path itself is never echoed in errors."""
    if not isinstance(value, (str, os.PathLike)) or value == '':
        raise invalid('must be a filesystem path', field)
    return value


class LibraryService:
    def __init__(self, library_path):
        self._lib = library_path

    @_guard
    def import_preview(self, directory, label=None):
        report = si.scan(_path_arg(directory, 'directory'), label=label)
        return {'root_label': report['root_label'], 'scan_rules': report['scan_rules'],
                'accepted': [_entry(a, _ACCEPTED, _ACCEPTED_TEXT) for a in report['accepted']],
                'rejected': [_entry(r, _LEFT_OUT, ('locator',)) for r in report['rejected']],
                'skipped': [_entry(r, _LEFT_OUT, ('locator',)) for r in report['skipped']],
                'plan_sha256': report['plan_sha256'], 'counts': report['counts'], 'mode': 'preview (nothing written)'}

    @_guard
    def import_apply(self, directory, plan_sha, label=None):
        _path_arg(directory, 'directory')
        if not isinstance(plan_sha, str) or not _SHA.fullmatch(plan_sha):
            raise refused('import_apply needs the plan_sha256 returned by import_preview', 'plan_sha')
        report = si.scan(directory, label=label)
        if report['plan_sha256'] != plan_sha:
            raise refused('the packages changed since the preview (plan_sha256 differs); preview again', 'plan_sha')
        c = lib.open_for_write(self._lib)
        try:
            res = si.apply(c, report)
        finally:
            c.close()
        return {'batch': res['batch'], 'inserted': res['inserted'], 'rejected': res['rejected'], 'counts': report['counts'],
                'untrusted': _untrusted(res, ('already_present',))}

    @_guard
    def batches(self):
        return {'local_batches': lib.doctor(self._lib).get('local_batches', [])}

    @_guard
    def remove_batch(self, batch, confirm=False):
        V.confirm(confirm)
        if not isinstance(batch, str) or not batch or len(batch) > 200:
            raise invalid('malformed batch id', 'batch')
        c = lib.open_for_write(self._lib)
        try:
            return si.remove_batch(c, batch)
        finally:
            c.close()

    @_guard
    def doctor(self):
        return lib.doctor(self._lib)

    @_guard
    def export(self, out_dir):
        return {'manifest': ex.export(self._lib, _path_arg(out_dir, 'out_dir'))}

    @_guard
    def backup(self, dest):
        return ex.backup(self._lib, _path_arg(dest, 'dest'))

    @_guard
    def versions(self, key_or_id):
        if not isinstance(key_or_id, str) or not key_or_id or len(key_or_id) > 1200:
            raise invalid('malformed key or observation id', 'key')
        res = ex.versions(self._lib, key_or_id)
        return {'versions': [_entry(v, _VERSION, ('license',)) for v in res['versions']], 'note': res['note'],
                'untrusted': _untrusted(res, ('original_key',))}
