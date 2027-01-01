"""Filesystem access that never follows a link (ADR-AUTH-001 sections 6.3 and 8).

Used by the package resolver, the tree verifier and the internal executor. Everything here classifies with lstat,
refuses symbolic links, junctions, other reparse points and files with more than one name (hard links), and
re-checks the identity (st_dev, st_ino) of what it opened against what it looked at.

What this cannot do with the standard library on Windows: open relative to a directory handle or refuse to follow
at open time (no O_NOFOLLOW, no dir_fd). Between an lstat and the open that follows it, another process of the
same user can swap a directory for a link. The identity re-check narrows that window; it does not close it.
"""
import hashlib
import os
import stat
import sys
from pathlib import Path

from . import pathrules
from .errors import refused

_REPARSE = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT
CHUNK = 1 << 16
_O_BINARY = getattr(os, 'O_BINARY', 0)
_O_NOFOLLOW = getattr(os, 'O_NOFOLLOW', 0)
_TARGET_DOMAIN = b'MCL-TARGET\x00mcl-install-plan/1\x00'
CODES = ('LINK', 'NOT_A_REGULAR_FILE', 'NOT_A_DIRECTORY', 'HARDLINK', 'FILE_TOO_LARGE', 'CHANGED_WHILE_READING',
         'TOO_MANY_ENTRIES', 'TOO_DEEP', 'UNREADABLE', 'ABSENT')


class FsRefused(Exception):
    """Something on disk is not what the rules allow. ``code`` is one of CODES; no path is in the message."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def is_link(st, path):
    if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & _REPARSE:
        return True
    isj = getattr(os.path, 'isjunction', None)
    return bool(isj and isj(path))


def kind(st, path):
    """'link' (symlink, junction or any reparse point), 'dir', 'file' or 'other'. Links are never followed."""
    if is_link(st, path):
        return 'link'
    if stat.S_ISDIR(st.st_mode):
        return 'dir'
    if stat.S_ISREG(st.st_mode):
        return 'file'
    return 'other'


def identity(st):
    return (st.st_dev, st.st_ino)


def lstat_kind(path):
    """(kind, stat) or ('absent', None)."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return 'absent', None
    except OSError:
        raise FsRefused('UNREADABLE') from None
    return kind(st, path), st


def hash_regular_file(path, max_bytes):
    """(size, sha256 hex, identity) of a regular file that is not a link and has exactly one name. The bytes are
    read once; the handle is checked to be the file that lstat saw."""
    k, st = lstat_kind(path)
    if k == 'absent':
        raise FsRefused('ABSENT')
    if k == 'link':
        raise FsRefused('LINK')
    if k != 'file':
        raise FsRefused('NOT_A_REGULAR_FILE')
    if st.st_nlink != 1:
        raise FsRefused('HARDLINK')
    if st.st_size > max_bytes:
        raise FsRefused('FILE_TOO_LARGE')
    try:
        fd = os.open(path, os.O_RDONLY | _O_BINARY | _O_NOFOLLOW)
    except OSError:
        raise FsRefused('UNREADABLE') from None
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or identity(fst) != identity(st):
            raise FsRefused('CHANGED_WHILE_READING')
        h, n = hashlib.sha256(), 0
        while True:
            chunk = os.read(fd, CHUNK)
            if not chunk:
                break
            n += len(chunk)
            if n > max_bytes:
                raise FsRefused('FILE_TOO_LARGE')
            h.update(chunk)
    except OSError:
        raise FsRefused('UNREADABLE') from None
    finally:
        os.close(fd)
    if n != st.st_size:
        raise FsRefused('CHANGED_WHILE_READING')
    return n, h.hexdigest(), identity(st)


def walk(top, max_entries, max_depth):
    """Every entry under `top`, links not followed: a sorted list of (relative path with '/', kind, stat).
    Directories are listed too. Raises FsRefused(TOO_MANY_ENTRIES) past the bound; entries deeper than max_depth
    are reported with kind 'too_deep' and not descended.

    The bound limits the work, not only the result (F05-005-R1, GPT-005-03): it is one budget for the whole walk,
    every entry of every directory counts once, and a directory is read only up to what is left of the budget plus
    ONE look-ahead entry, which is enough to know the bound is exceeded. Names are never collected beyond that, and
    only that bounded collection is sorted. The iterator is closed on every path (context manager)."""
    out, stack = [], [(top, ())]
    while stack:
        cur, rel = stack.pop()
        left = max_entries - len(out)                 # what the whole walk may still accept
        names = []
        try:
            with os.scandir(cur) as it:
                for e in it:
                    if len(names) >= left:            # this entry is one more than the budget allows
                        raise FsRefused('TOO_MANY_ENTRIES')
                    names.append(e.name)
        except OSError:
            raise FsRefused('UNREADABLE') from None
        names.sort()
        for name in names:
            parts = rel + (name,)
            full = os.path.join(cur, name)
            try:
                st = os.lstat(full)     # DirEntry.stat has no identity or link count on Windows
            except OSError:
                raise FsRefused('UNREADABLE') from None
            k = kind(st, full)
            if k == 'dir' and len(parts) >= max_depth:
                k = 'too_deep'
            out.append(('/'.join(parts), k, st))
            if k == 'dir':
                stack.append((full, parts))
    out.sort(key=lambda e: e[0])
    return out


# --- roots: a closed list given by whoever composes the service ------------------------------------------------
class RootSet:
    """{id: directory} supplied by the host. Empty by default: without it nothing can be read or written there.
    `purpose` only words the refusal ('content' roots hold package bytes, 'target' roots are destinations)."""

    def __init__(self, mapping=None, purpose='target'):
        self._roots = {}
        self.purpose = purpose
        for key, value in (mapping or {}).items():
            if not isinstance(key, str) or not isinstance(value, (str, os.PathLike)):
                raise refused('a root must be an id and a directory path', reason='ROOT_INVALID')
            self._roots[key] = Path(value)

    def __contains__(self, root_id):
        return root_id in self._roots

    def __bool__(self):
        return bool(self._roots)

    def ids(self):
        return sorted(self._roots)

    def directory(self, root_id):
        """(path, stat) of a configured root that is a real directory right now."""
        path = self._roots.get(root_id) if isinstance(root_id, str) else None
        if path is None:
            raise refused('no %s root with that id is configured' % self.purpose, reason='ROOT_NOT_CONFIGURED')
        try:
            k, st = lstat_kind(path)
        except FsRefused:
            k, st = 'absent', None
        if k != 'dir':
            raise refused('the %s root is not a real directory (missing, a link or a file)' % self.purpose,
                          reason='ROOT_NOT_USABLE')
        return path, st


class Destination:
    """One destination under a target root, resolved now. Nothing is created or changed by resolving."""

    def __init__(self, roots, root_id, relative_dir):
        pathrules.check_root_id(root_id)
        self.parts = pathrules.check_relative_dir(relative_dir)
        self.root_id, self.relative_dir = root_id, relative_dir
        self.root, st = roots.directory(root_id)
        self.root_dev, self.root_ino = str(st.st_dev), str(st.st_ino)
        self.path = self.root.joinpath(*self.parts)
        self.parent = self.path.parent
        self.target_key = target_key(self.root, self.parts)

    def same_root(self, plan_destination):
        """The configured root is the very directory the plan was built for (identity, not name)."""
        return (self.root_dev, self.root_ino) == (plan_destination['root_dev'], plan_destination['root_ino'])

    def root_matches(self, plan_destination):
        return (self.root_dev, self.root_ino, self.target_key) == (
            plan_destination['root_dev'], plan_destination['root_ino'], plan_destination['target_key'])

    def ancestors_state(self):
        """'ok' when every directory between the root and the destination's parent is a real directory;
        otherwise 'parent_missing' or 'unsafe' (a link, a file or anything else in the way)."""
        cur = self.root
        for name in self.parts[:-1]:
            cur = cur / name
            try:
                k, _ = lstat_kind(cur)
            except FsRefused:
                return 'unsafe'
            if k == 'absent':
                return 'parent_missing'
            if k != 'dir':
                return 'unsafe'
        return 'ok'

    def state(self):
        """'absent', 'dir', 'file', 'link' or 'other' for the destination itself; 'unsafe'/'parent_missing' when
        an ancestor is not a real directory."""
        anc = self.ancestors_state()
        if anc != 'ok':
            return anc
        try:
            k, _ = lstat_kind(self.path)
        except FsRefused:
            return 'unsafe'
        return k


def target_key(root, parts):
    """Identity of the effective destination: SHA-256 over the case-normalised real path. Two root ids that reach
    the same directory, or two spellings that differ by case, give the same key. Only the hash is ever stored:
    the absolute path of the user's machine is not."""
    effective = os.path.normcase(os.path.realpath(os.path.join(str(root), *parts)))
    return hashlib.sha256(_TARGET_DOMAIN + effective.encode('utf-8', 'surrogatepass')).hexdigest()


# --- primitives used only by the internal executor -----------------------------------------------------------------
def has_noreplace_rename():
    """True where os.rename refuses an existing destination (Windows). Elsewhere it replaces silently, and the
    standard library offers no portable non-replacing rename: the executor reports BLOCKED there."""
    return sys.platform == 'win32'


def rename_noreplace(src, dst):
    if not has_noreplace_rename():
        raise FsRefused('UNREADABLE')
    os.rename(src, dst)      # FileExistsError if dst exists; never os.replace


def create_exclusive(path):
    """A new file that did not exist: O_CREAT|O_EXCL. Returns the descriptor."""
    return os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_BINARY | _O_NOFOLLOW, 0o600)
