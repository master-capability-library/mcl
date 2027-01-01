"""Shared helpers of tests/test_s01_core_*.py: synthetic libraries in temporary folders and tree comparison."""
import hashlib, json, os, shutil, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT, ROOT / 'tests', ROOT / 'code'):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
from mcl_library import exchange as ex, library as lib, skills_import as si  # noqa: E402

DEMO = ROOT / 'examples' / 'demo_skills'
ODD_NAMES = (('C#dir', 'lib#1.sqlite'), ('pct', 'l%41b.sqlite'), ('con espacios y acentos', 'colección ñandú.sqlite'))
_LAUNCH = 'import runpy,sys; sys.path.insert(0, sys.argv[1]); m=sys.argv[2]; sys.argv=[m]+sys.argv[3:]; runpy.run_module(m, run_name="__main__")'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tree(root):
    """name -> (size, mtime in ns, sha256) of everything under ``root`` (directories too, links not followed)."""
    out = {}
    for d, dirs, files in os.walk(root):
        for n in sorted(dirs + files):
            p = Path(d) / n
            st = os.lstat(p)
            rel = p.relative_to(root).as_posix()
            if p.is_symlink() or os.path.isjunction(p):
                out[rel] = ('link', os.readlink(p))
            else:
                out[rel] = ('dir',) if p.is_dir() else (st.st_size, st.st_mtime_ns, sha(p))
    return out


def run_cli(module, *args, cwd=None):
    """The real command in its own process: (exit code, parsed stdout, stderr)."""
    p = subprocess.run([sys.executable, '-I', '-B', '-c', _LAUNCH, str(ROOT), module] + [str(a) for a in args],
                       capture_output=True, cwd=str(cwd) if cwd else None, timeout=120)
    out = p.stdout.decode('utf-8')
    try:
        doc = json.loads(out)
    except ValueError:
        doc = out
    return p.returncode, doc, p.stderr.decode('utf-8', 'replace')


def close_side_files(db):
    """Fold the WAL into the main file and leave the library alone in its folder (still a WAL-mode file)."""
    c = sqlite3.connect(db)
    c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchall(); c.close()
    for s in ('-wal', '-shm'):
        Path(str(db) + s).unlink(missing_ok=True)


def demo_library(path):
    lib.create(path)
    c = lib.open_for_write(path)
    try:
        si.apply(c, si.scan(DEMO, label='demo_skills'), batch_prefix='demo')
    finally:
        c.close()
    close_side_files(path)
    return Path(path)


def write_skill(folder, name='tool', description='first', version='1.0', license_='MIT', body='Body.\n'):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: {description}\nversion: {version}\nlicense: {license_}\n---\n{body}',
                                     encoding='utf-8', newline='\n')


def import_dir(db, folder, label='src'):
    c = lib.open_for_write(db)
    try:
        return si.apply(c, si.scan(folder, label=label))
    finally:
        c.close()


def make_link(link, target):
    """Directory symlink, or on Windows a junction. None if the platform refuses both."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return 'symlink'
    except (OSError, NotImplementedError):
        pass
    if os.name == 'nt':
        r = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)], capture_output=True)
        if r.returncode == 0:
            return 'junction'
    return None


def orphan_wal(src, dest_dir, name='lib.sqlite', with_shm=True):
    """A copy of ``src`` whose last rows live only in its -wal, as an interrupted process leaves it."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    work = dest_dir.with_name(dest_dir.name + '-work'); work.mkdir()
    db = work / name
    shutil.copyfile(src, db)
    c = sqlite3.connect(db, isolation_level=None)
    try:
        c.execute('PRAGMA wal_autocheckpoint=0').fetchall()
        c.execute("UPDATE source_files SET status='IMPORTED' WHERE id=(SELECT min(id) FROM source_files)")
        c.execute("INSERT INTO import_errors(file_id,ordinal,reason) VALUES((SELECT min(id) FROM source_files),0,'synthetic pending frame')")
        for s in ('', '-wal') + (('-shm',) if with_shm else ()):
            with open(str(db) + s, 'rb') as f:
                data = f.read()
            (dest_dir / (name + s)).write_bytes(data)
    finally:
        c.close()
    shutil.rmtree(work)
    return dest_dir / name


_KILLED = ('import os, sqlite3, sys\nsys.path[:0] = [sys.argv[1]]\nreal = sqlite3.connect\n'
           'class C(sqlite3.Connection):\n'
           '    def execute(self, q, *a):\n'
           '        if q == "COMMIT" and getattr(self, "writes", False): os._exit(77)\n'
           '        r = super().execute(q, *a)\n'
           '        if q == "BEGIN IMMEDIATE": self.writes = True; super().execute("PRAGMA cache_size=1")\n'      # pages reach the file before COMMIT
           '        return r\n'
           'sqlite3.connect = lambda *a, **k: real(*a, **{"factory": C, **k})\n')


def killed_before_commit(code, *args):
    """Run ``code`` (its arguments are in sys.argv[2:]) in a process that dies at its first COMMIT, with part of the
    transaction already in the file and the -journal of SQLite waiting next to it."""
    p = subprocess.run([sys.executable, '-I', '-B', '-c', _KILLED + code, str(ROOT)] + [str(a) for a in args], capture_output=True, timeout=120)
    if p.returncode != 77:
        raise AssertionError((p.returncode, p.stderr.decode('utf-8', 'replace')[-600:]))


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='s01core_')).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
