"""Create a gzip backup of a closed MCL SQLite database plus a JSON manifest (F02-002).

Usage: python backup_db.py <db.sqlite> <backup.sqlite.gz>
Refuses to overwrite, refuses if the WAL holds uncheckpointed frames, and records the
SHA-256 of the database bytes (the value restore_db.py needs) and of the archive.
The manifest is written next to the archive as <backup>.manifest.json.
"""
import gzip, hashlib, json, os, sqlite3, sys, time
from pathlib import Path


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        raise SystemExit(__doc__)
    db, out = Path(argv[0]), Path(argv[1])
    wal = db.with_name(db.name + '-wal')
    if wal.exists() and wal.stat().st_size > 0:
        raise SystemExit('WAL is not empty: checkpoint/close writers before backing up')
    c = sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        user_version = c.execute('pragma user_version').fetchone()[0]
    finally:
        c.close()
    manifest_path = out.with_name(out.name + '.manifest.json')
    # lexists (F05-004-R1, F-08): a dangling symbolic link counts as existing, so nothing is written through it
    if os.path.lexists(out) or os.path.lexists(manifest_path):
        raise SystemExit('backup or manifest already exists')
    t = time.perf_counter(); h = hashlib.sha256(); size = 0
    created = False
    try:
        with db.open('rb') as f, gzip.open(out, 'xb', compresslevel=6) as g:
            created = True  # 'xb' created the archive exclusively: it is ours to remove if anything fails below
            while b := f.read(1 << 20):
                h.update(b); g.write(b); size += len(b)
        if size != db.stat().st_size:
            raise SystemExit('database changed while backing up')
    except BaseException:
        if created:
            out.unlink(missing_ok=True)  # never leave a partial archive with the backup name
        raise
    gh = hashlib.sha256()
    with out.open('rb') as f:
        while b := f.read(1 << 20):
            gh.update(b)
    manifest = {'db_name': db.name, 'db_bytes': size, 'db_sha256': h.hexdigest(), 'user_version': user_version,
                'backup_name': out.name, 'backup_bytes': out.stat().st_size, 'backup_sha256': gh.hexdigest(),
                'gzip_level': 6, 'seconds': round(time.perf_counter() - t, 1),
                'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                'restore': 'python restore_db.py <backup> <new output path> <db_sha256>'}
    with manifest_path.open('x', encoding='utf-8') as f:
        json.dump(manifest, f, indent=1)
    print(json.dumps(manifest, indent=1))


if __name__ == '__main__':
    main()
