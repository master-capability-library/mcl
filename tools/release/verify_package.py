"""Compare an extracted MCL package with its manifest. Standard library only; reads, never writes.

  python -I -B tools/release/verify_package.py [FOLDER] [--manifest-sha256 DIGEST]

FOLDER is the package root (by default, the one this file is in). JSON on stdout; exit 0 when every file is the one the
manifest names and there is no other, 2 otherwise. Bytecode folders (__pycache__) count as extra files: Python would
run them instead of the source, and the package brings none. Run MCL with -B, or keep your data in another folder.

The manifest proves integrity, not origin: whoever can change a file can change the manifest. To know that the package
is the one somebody gave you, compare DIGEST (or the digest of the archive) with one received by another way.
"""
import argparse, hashlib, json, os, re, stat, sys
from pathlib import Path

FORMAT = 'mcl-package/1'
MANIFEST = 'PACKAGE_MANIFEST.json'
_PART = re.compile(r'[A-Za-z0-9_.-]*[A-Za-z0-9_-]')


def portable(path):
    """A relative path made of plain names: no parent folder, drive, backslash, empty part or trailing dot."""
    return isinstance(path, str) and all(_PART.fullmatch(p) for p in path.split('/'))


def _unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError('repeated key')
    return out


def read_manifest(data):
    """-> {path: (bytes, sha256)}; ValueError when it is not a manifest of this format."""
    man = json.loads(data.decode('utf-8'), object_pairs_hook=_unique)
    if not isinstance(man, dict) or man.get('format') != FORMAT or not isinstance(man.get('files'), list) or not man['files']:
        raise ValueError('not a manifest of ' + FORMAT)
    files = {}
    for f in man['files']:
        if not (isinstance(f, dict) and portable(f.get('path')) and type(f.get('bytes')) is int
                and isinstance(f.get('sha256'), str) and re.fullmatch('[0-9a-f]{64}', f['sha256'])):
            raise ValueError('a file entry is not valid')
        if f['path'] in files or f['path'] == MANIFEST:
            raise ValueError('a file entry is repeated')
        files[f['path']] = (f['bytes'], f['sha256'])
    return files


def _is_link(entry):
    st = entry.stat(follow_symlinks=False)
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, 'st_file_attributes', 0) & 0x400)     # 0x400: any reparse point


def _walk(folder, prefix=''):
    """(relative path, 'file' | 'other') of everything below, without following links. Empty folders are not reported."""
    with os.scandir(folder) as it:
        for e in sorted(it, key=lambda x: x.name):
            rel = prefix + e.name
            if _is_link(e):
                yield rel, 'other'
            elif e.is_dir(follow_symlinks=False):
                yield from _walk(e.path, rel + '/')
            else:
                yield rel, 'file' if e.is_file(follow_symlinks=False) else 'other'


def verify(root, manifest_sha256=None):
    root = Path(root)
    out = {'ok': False, 'files': 0, 'missing': [], 'changed': [], 'extra': [], 'error': None, 'manifest_sha256': None}
    try:
        data = (root / MANIFEST).read_bytes()
    except OSError:
        return dict(out, error='NO_MANIFEST: this is not the root of an MCL package')
    out['manifest_sha256'] = hashlib.sha256(data).hexdigest()
    if manifest_sha256 is not None and manifest_sha256.lower() != out['manifest_sha256']:
        return dict(out, error='MANIFEST_DIGEST: the manifest is not the one with the digest you gave')
    try:
        expected = read_manifest(data)
    except (ValueError, RecursionError):
        return dict(out, error='BAD_MANIFEST: the manifest is not valid')
    here = dict(_walk(root))
    here.pop(MANIFEST, None)
    out['extra'] = sorted(p for p in here if p not in expected or here[p] != 'file')
    for path, (size, digest) in sorted(expected.items()):
        if here.get(path) != 'file':
            out['missing'].append(path)
            continue
        h = hashlib.sha256()
        n = 0
        with open(root / path, 'rb') as f:
            while b := f.read(1 << 20):
                h.update(b)
                n += len(b)
        if (n, h.hexdigest()) != (size, digest):
            out['changed'].append(path)
    out['files'] = len(expected)
    out['ok'] = not (out['missing'] or out['changed'] or out['extra'])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog='verify_package')
    ap.add_argument('folder', nargs='?', default=str(Path(__file__).resolve().parents[2]))
    ap.add_argument('--manifest-sha256')
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    res = verify(a.folder, a.manifest_sha256)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res['ok'] else 2


if __name__ == '__main__':
    sys.exit(main())
