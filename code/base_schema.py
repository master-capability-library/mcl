"""The base schema of an MCL catalog or library (001.sql). Standard library only.

Apart from build.py, the importer of the research catalog, because mcl_library needs only this to create a library.
"""
from pathlib import Path


def prepare_schema(c):
    """F03-002 (AUD-01): create schema 001 only on an empty database (user_version 0).
    On an existing database never re-run 001.sql (it ends with PRAGMA user_version=1 and would
    downgrade a migrated database); validate its state with the migration runner's rules instead
    and refuse newer, drifted or inconsistent schemas before any write."""
    v = c.execute('pragma user_version').fetchone()[0]
    if v == 0:
        c.executescript(Path(__file__).with_name('001.sql').read_text(encoding='utf-8'))
        return 1
    import migrate
    migrate.status(c, Path(__file__).with_name('migrations'))
    c.execute('pragma foreign_keys=ON')
    return v
