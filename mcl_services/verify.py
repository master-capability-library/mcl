"""Compare a directory with the file list of an install plan. Read-only: it never copies, creates or repairs.

One verifier for both stages of ADR-AUTH-001: the manual stage (did the user's own copy match the plan?) and the
internal executor (is the staged or published tree exactly the plan?).

Exact comparison: every planned file must be there as a regular file with one name, the planned size and the
planned SHA-256; nothing else may be there (extra files, extra or empty directories); links of any kind are
differences and are never followed. Names are compared as exact strings, so a copy that changed the case or the
Unicode form of a name shows up as one missing and one extra entry.

Not checked (the standard library cannot list them): NTFS alternate data streams, ACLs and extended attributes.
A VERIFIED result means "these bytes under these names", not "safe", "licensed" or "compatible".
"""
import os

from mcl_core import text as core_text

from . import fsguard

MAX_DIFFERENCES = 50      # reported; the counts are exact up to the abort bound
MAX_EXTRA_ENTRIES = 200   # entries beyond the planned ones before the scan stops
NAME_MAX = 240
RESULTS = ('VERIFIED', 'MISMATCH', 'NOT_ACCESSIBLE')
NOT_CHECKED = ['alternate_data_streams', 'acls', 'extended_attributes', 'content_safety', 'license', 'host_compatibility']


def planned_dirs(paths):
    dirs = set()
    for p in paths:
        parts = p.split('/')
        for n in range(1, len(parts)):
            dirs.add('/'.join(parts[:n]))
    return dirs


def verify_tree(target, files, max_file_bytes, expect_identity=None):
    """target: the directory to look at. files: the plan's list of {path, size, sha256}.
    expect_identity: (st_dev, st_ino) the directory must have, when the caller knows it (the executor does).

    Returns {'result', 'reason', 'counts', 'differences', 'untrusted', 'truncated', 'identity', 'not_checked'}.
    `differences` name planned files by their index in the plan; names found on disk that the plan does not know
    are third-party text and go only into `untrusted.extra_paths`.
    """
    counts = {'missing': 0, 'extra': 0, 'changed': 0, 'type': 0}
    diffs, extras, truncated = [], [], False

    def out(result, reason, ident=None):
        u = core_text.Untrusted().texts('extra_paths', extras, NAME_MAX, MAX_DIFFERENCES).build()
        u['trust'] = 'untrusted_filesystem_names'
        return {'result': result, 'reason': reason, 'counts': counts, 'differences': diffs[:MAX_DIFFERENCES],
                'untrusted': u, 'truncated': truncated or len(diffs) > MAX_DIFFERENCES,
                'identity': None if ident is None else [str(ident[0]), str(ident[1])], 'not_checked': list(NOT_CHECKED)}

    try:
        k, st = fsguard.lstat_kind(target)
    except fsguard.FsRefused:
        return out('NOT_ACCESSIBLE', 'TARGET_UNREADABLE')
    if k == 'absent':
        return out('NOT_ACCESSIBLE', 'TARGET_ABSENT')
    if k != 'dir':
        counts['type'] += 1
        diffs.append({'kind': 'type', 'at': 'target', 'found': k})
        return out('MISMATCH', 'TARGET_IS_NOT_A_DIRECTORY')
    ident = fsguard.identity(st)
    if expect_identity is not None and ident != tuple(expect_identity):
        counts['type'] += 1
        diffs.append({'kind': 'identity', 'at': 'target'})
        return out('MISMATCH', 'TARGET_IDENTITY_CHANGED', ident)
    index = {f['path']: i for i, f in enumerate(files)}
    dirs = planned_dirs(index)
    try:
        entries = fsguard.walk(target, len(index) + len(dirs) + MAX_EXTRA_ENTRIES, 64)
    except fsguard.FsRefused as exc:
        truncated = exc.code == 'TOO_MANY_ENTRIES'
        counts['extra' if truncated else 'type'] += 1
        diffs.append({'kind': 'scan', 'code': exc.code})
        return out('MISMATCH' if truncated else 'NOT_ACCESSIBLE', 'TARGET_SCAN_' + exc.code, ident)
    seen = set()
    for rel, kind, est in entries:
        if rel in index:
            seen.add(rel)
            f, i = files[index[rel]], index[rel]
            if kind != 'file':
                counts['type'] += 1
                diffs.append({'kind': 'type', 'file': i, 'found': kind})
            elif est.st_nlink != 1:
                counts['type'] += 1
                diffs.append({'kind': 'hardlink', 'file': i})
            elif est.st_size != f['size']:
                counts['changed'] += 1
                diffs.append({'kind': 'size', 'file': i})
            else:
                try:
                    _, digest, _ = fsguard.hash_regular_file(os.path.join(str(target), *rel.split('/')), max_file_bytes)
                except fsguard.FsRefused as exc:
                    counts['changed'] += 1
                    diffs.append({'kind': 'unreadable', 'file': i, 'code': exc.code})
                else:
                    if digest != f['sha256']:
                        counts['changed'] += 1
                        diffs.append({'kind': 'content', 'file': i})
        elif rel in dirs:
            if kind != 'dir':
                counts['type'] += 1
                diffs.append({'kind': 'type', 'at': 'planned_directory', 'found': kind})
        else:
            counts['extra'] += 1
            extras.append(rel)
            diffs.append({'kind': 'extra', 'found': kind, 'extra': len(extras) - 1})
    for path, i in index.items():
        if path not in seen:
            counts['missing'] += 1
            diffs.append({'kind': 'missing', 'file': i})
    if any(counts.values()):
        return out('MISMATCH', 'TREE_DIFFERS', ident)
    return out('VERIFIED', 'TREE_MATCHES_PLAN', ident)
