"""Where the bytes of a package are and exactly what they are (ADR-AUTH-001 section 6.3).

The library stores only metadata and hashes of a locally imported skill, not its bytes or its file list. This is
the minimal bridge, not a content store: given an observation of the library, it re-reads the package from a
content root that the host supplied explicitly and accepts it only if the bytes read NOW reproduce the identity
the library recorded when the package was imported:

  1. the observation must be a local import that has a package hash (a research observation, pinned or not, is
     refused: SOURCE_NOT_INSTALLABLE; nothing is downloaded, guessed or taken from a declared reference);
  2. the bytes must be reachable under a configured content root (else BYTES_NOT_AVAILABLE);
  3. every entry is a real directory or a regular file with one name (a link, a special file, a hard link or an
     empty directory refuses the whole package);
  4. the list (path, size, SHA-256), hashed with the importer's formula, must equal the library's package hash
     (else SOURCE_CHANGED), SKILL.md must equal the library's SKILL.md hash, and the observation id must be the
     one that place and content produce (else SOURCE_IDENTITY_MISMATCH);
  5. the folder must not be a plugin too: it would bring what a plan for a skill does not tell (else
     SOURCE_NOT_INSTALLABLE).

No manifest shipped inside the package is trusted. The SKILL.md hash is not a package hash.
"""
import hashlib
import os
import re

from . import fsguard, install_plan, pathrules
from . import validation as V
from .errors import ServiceError, refused

_SHA = re.compile(r'[0-9a-f]{64}')
_LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')      # the importer's label never starts with a dot
_SKILL_METHOD = 'local-skill-md-sha256'
_PLUGIN = '.claude-plugin/plugin.json'                       # of the folder itself; in lower case, as Windows opens it
_LIMIT_REASON = {'PLAN_TOO_MANY_FILES': 'PACKAGE_TOO_MANY_FILES', 'PLAN_FILE_TOO_LARGE': 'PACKAGE_FILE_TOO_LARGE',
                 'PLAN_TOTAL_TOO_LARGE': 'PACKAGE_TOO_LARGE'}


def _no(reason, message='the package cannot be used as the source of an install plan'):
    return refused(message, reason=reason)


class PackageResolver:
    def __init__(self, catalog, content_roots=None):
        """catalog: a CatalogService over the library. content_roots: {root label: directory} or a RootSet. The
        label is the one given to the import; with no roots configured no package has bytes."""
        self._catalog = catalog
        self._roots = content_roots if isinstance(content_roots, fsguard.RootSet) else \
            fsguard.RootSet(content_roots, purpose='content')

    def identity(self, observation_id):
        """What the library recorded for this observation, without touching any package bytes. REFUSED with
        SOURCE_NOT_INSTALLABLE unless it is a local import with a package hash."""
        V.observation_id(observation_id)
        if self._catalog is None:
            raise ServiceError('UNAVAILABLE', 'no catalog is configured', None, False)
        res = self._catalog.get_observation(observation_id)
        item = res.get('item') or {}
        version = item.get('version') or {}
        if item.get('snapshot') != 'local':
            raise _no('SOURCE_NOT_INSTALLABLE', 'this observation is a research record, not an imported package: its '
                                                'version is declared, not verified, and MCL holds no bytes for it')
        digests = {}
        for h in (item.get('hashes') or {}).get('items') or []:
            digests.setdefault(h.get('method'), []).append(h.get('digest'))
        pkg, skill = digests.get(install_plan.PACKAGE_METHOD, []), digests.get(_SKILL_METHOD, [])
        if len(pkg) != 1 or len(skill) != 1 or not all(isinstance(d, str) and _SHA.fullmatch(d) for d in pkg + skill):
            raise _no('SOURCE_NOT_INSTALLABLE')
        untrusted = item.get('untrusted') or {}
        locator = untrusted.get('path')
        token = (res.get('dataset') or {}).get('token')
        if not isinstance(locator, str) or 'path' in (untrusted.get('truncated') or []) or not isinstance(token, str):
            raise _no('SOURCE_NOT_INSTALLABLE')
        parts = locator.split('/')
        if len(parts) < 2 or parts[-1] != install_plan.SKILL_FILE or not _LABEL.fullmatch(parts[0]):
            raise _no('SOURCE_NOT_INSTALLABLE')
        rel = parts[1:-1]
        try:
            for name in rel:        # the locator is catalog text: it only becomes a path if every name is plain
                pathrules.check_component(name)
        except pathrules.PathRefused:
            raise _no('SOURCE_PATH_UNSUPPORTED') from None
        ref = version.get('declared_ref')
        if not isinstance(ref, str) or not install_plan.DECLARED_REF.fullmatch(ref):
            ref = ''        # a declared version is decoration, never identity: anything unusual is dropped
        return {'observation_id': item.get('id'), 'source_id': item.get('source_id'), 'dataset_token': token,
                'package_sha256': pkg[0], 'skill_md_sha256': skill[0], 'content_root_id': parts[0], 'relative': rel,
                'declared_ref': ref,
                'audit_status': item.get('audit_status', 'NOT_CHECKED'),
                'license_status': ((item.get('classification') or {}).get('license') or {}).get('status', 'UNKNOWN'),
                'declared_risk_signals': (item.get('risk') or {}).get('declared_signal_count', 0)}

    def resolve(self, observation_id):
        """Re-read the package and return its exact identity:
        {'source': <plan source object>, 'files': [{path, size, sha256}], 'directory': path, 'facts': {...}}."""
        ident = self.identity(observation_id)
        try:
            root, _ = self._roots.directory(ident['content_root_id'])
        except ServiceError:
            raise _no('BYTES_NOT_AVAILABLE', 'the bytes of this package are not available: no content root is '
                                             'configured for the place it was imported from') from None
        directory = root
        for name in ident['relative']:
            directory = directory / name
            try:
                k, _ = fsguard.lstat_kind(directory)
            except fsguard.FsRefused:
                k = 'absent'
            if k == 'link':
                raise _no('SOURCE_HAS_LINKS')
            if k != 'dir':
                raise _no('BYTES_NOT_AVAILABLE')
        files = self._read(directory)
        source = {'observation_id': ident['observation_id'], 'dataset_token': ident['dataset_token'],
                  'package_method': install_plan.PACKAGE_METHOD, 'package_sha256': ident['package_sha256'],
                  'skill_md_sha256': ident['skill_md_sha256'], 'content_root_id': ident['content_root_id'],
                  'declared_ref': ident['declared_ref']}
        if install_plan.package_sha256(files) != ident['package_sha256']:
            raise _no('SOURCE_CHANGED', 'the package bytes are not the ones the library recorded; import it again '
                                        'and review the new observation')
        skill = [f for f in files if f['path'] == install_plan.SKILL_FILE]
        if len(skill) != 1 or skill[0]['sha256'] != ident['skill_md_sha256']:
            raise _no('SOURCE_CHANGED')
        okey = ('local:' + '/'.join([ident['content_root_id']] + ident['relative'])).lower()
        expected = 'L-' + hashlib.sha256((okey + '\0' + ident['package_sha256']).encode()).hexdigest()[:24]
        if expected != ident['source_id']:
            raise _no('SOURCE_IDENTITY_MISMATCH')
        if any(f['path'].lower() == _PLUGIN for f in files):
            raise _no('SOURCE_NOT_INSTALLABLE', 'this folder is a skill and also a plugin: a client can load it as the plugin, with its '
                                                'hooks and servers, and a plan for a skill does not say that')
        return {'source': source, 'files': files, 'directory': directory,
                'facts': {'audit_status': ident['audit_status'], 'license_status': ident['license_status'],
                          'declared_risk_signals': ident['declared_risk_signals'],
                          'version': 'LOCAL_BYTES_HASHED', 'declared_ref': ident['declared_ref'] or None}}

    @staticmethod
    def _read(directory):
        """[{path, size, sha256}] sorted by path, or REFUSED. Bounded by the plan limits."""
        try:
            entries = fsguard.walk(directory, install_plan.MAX_FILES * 2 + 64, pathrules.MAX_FILE_DEPTH)
        except fsguard.FsRefused as exc:
            raise _no('PACKAGE_TOO_MANY_FILES' if exc.code == 'TOO_MANY_ENTRIES' else 'BYTES_NOT_AVAILABLE') from None
        files, total, parents = [], 0, set()
        for rel, kind, _ in entries:
            if kind == 'link':
                raise _no('SOURCE_HAS_LINKS')
            if kind == 'too_deep':
                raise _no('SOURCE_TOO_DEEP')
            if kind == 'other':
                raise _no('SOURCE_HAS_SPECIAL_FILES')
            if '/' in rel:
                parents.add(rel.rsplit('/', 1)[0])
        for rel, kind, st in entries:
            if kind == 'dir':
                if rel not in parents:
                    raise _no('SOURCE_HAS_EMPTY_DIRECTORY')
                continue
            if len(files) >= install_plan.MAX_FILES:
                raise _no('PACKAGE_TOO_MANY_FILES')
            try:
                size, digest, _ = fsguard.hash_regular_file(os.path.join(str(directory), *rel.split('/')),
                                                            install_plan.MAX_FILE_BYTES)
            except fsguard.FsRefused as exc:
                raise _no({'HARDLINK': 'SOURCE_HAS_HARDLINKS', 'LINK': 'SOURCE_HAS_LINKS',
                           'FILE_TOO_LARGE': 'PACKAGE_FILE_TOO_LARGE'}.get(exc.code, 'SOURCE_CHANGED')) from None
            total += size
            if total > install_plan.MAX_TOTAL_BYTES:
                raise _no('PACKAGE_TOO_LARGE')
            files.append({'path': rel, 'size': size, 'sha256': digest})
        if not files:
            raise _no('BYTES_NOT_AVAILABLE')
        try:
            pathrules.check_file_set([f['path'] for f in files])
        except pathrules.PathRefused as exc:
            raise _no(exc.code, 'a file name of the package is not safe on every supported system') from None
        files.sort(key=lambda f: f['path'])
        return files
