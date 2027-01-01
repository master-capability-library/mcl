"""What this process may touch: one new folder. A guard for mistakes of this code, not a sandbox against hostile code.

begin(root) forgets every MCL_* variable, sends the temporary files inside `root` and refuses, for the rest of the process, the network,
other programs, any write outside `root` and any database outside `root`, also to read it: the catalogue of the user has no way in, and
SQLite writes next to a file that it only reads. An audit hook cannot be removed, so begin() is called by the program and never by a library.
Adapted from prototypes/s05_product/isolation.py of PRODUCT 12 (32263c0), without its exceptions for git and for child processes.

What it does not see: a compiled library that writes by itself (none is loaded: ctypes is refused), and a connection that replaced the rule
about ATTACH with one of its own, as the engine (a stricter one) and code/migrate.py do.
"""
import os
import re
import sqlite3
import sys
import tempfile
from urllib.parse import unquote, urlsplit

_NEVER = frozenset((
    'socket.__new__', 'socket.connect', 'socket.bind', 'socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyaddr', 'socket.getnameinfo', 'socket.sendto',
    'urllib.Request', 'webbrowser.open',
    'subprocess.Popen', 'os.system', 'os.startfile', 'os.exec', 'os.spawn', 'os.posix_spawn', 'os.fork', 'os.forkpty', 'pty.spawn', '_winapi.CreateProcess', 'os.kill', 'os.killpg',
    '_winapi.OpenProcess', '_winapi.TerminateProcess', '_winapi.CreateFile', '_winapi.CreateNamedPipe', 'ctypes.dlopen', 'sqlite3.enable_load_extension', 'sqlite3.load_extension',
    'winreg.SetValue', 'winreg.CreateKey', 'winreg.DeleteKey', 'winreg.DeleteValue', 'winreg.LoadKey', 'winreg.SaveKey'))
# Which arguments of the event are places that change. Of a hard link both: what is written in the new name changes the old file.
_WRITES = {'os.remove': (0,), 'os.rename': (0, 1), 'os.rmdir': (0,), 'os.mkdir': (0,), 'os.link': (0, 1), 'os.symlink': (1,), 'os.truncate': (0,), 'os.chmod': (0,),
           'os.utime': (0,), 'shutil.rmtree': (0,), 'shutil.move': (0, 1), 'shutil.copyfile': (1,), '_winapi.CopyFile2': (1,), '_winapi.CreateJunction': (0, 1)}
_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND | getattr(os, 'O_TEMPORARY', 0)       # the last one removes the file when it is closed
_DEVICE = re.compile(r'(?i)(con|prn|aux|nul|conin\$|conout\$|(com|lpt)[0-9\u00b9\u00b2\u00b3])[ ]*([.:].*)?')
_root = None


class Outside(PermissionError):
    """The message is the name of the event. Never a path."""


def _inside(path):
    if isinstance(path, int):
        return True                                             # a descriptor that was already open
    p = os.path.normcase(os.path.realpath(os.fsdecode(path)))
    if p == os.path.normcase(os.path.realpath(os.devnull)):
        return True
    # A name of a device inside a folder is a file in one Windows and the device in another: what was written would be lost.
    return p == _root or p.startswith(_root + os.sep) and not _DEVICE.fullmatch(os.path.basename(p))


def _database(name):
    name = os.fsdecode(name)
    if not name.startswith('file:'):
        return name in (':memory:', '') or _inside(name)
    path = unquote(urlsplit(name).path)
    return _inside(path.lstrip('/') if os.name == 'nt' else path)


def _attach(action, name, *_more):
    """ATTACH and VACUUM INTO open a file without any event. A name that SQLite does not tell (it was a bound value) is refused."""
    return sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_ATTACH and (name is None or not _database(name)) else sqlite3.SQLITE_OK


def _watched(connect):
    def connection(*args, **more):                              # there is an event for a new connection, but it comes before it can take a rule
        c = connect(*args, **more)
        c.set_authorizer(_attach)
        return c
    return connection


def _hook(event, args):
    if _root is None:
        return
    if event in _NEVER:
        raise Outside(event)
    if event == 'open':
        path, mode, flags = args
        writes = any(m in mode for m in 'wax+') if isinstance(mode, str) else bool((flags or 0) & _FLAGS)
        if writes and path is not None and not _inside(path):
            raise Outside(event)
    elif event == 'sqlite3.connect':
        if not _database(args[0]):
            raise Outside(event)
    elif event in _WRITES:
        for i in _WRITES[event]:
            if i < len(args) and args[i] is not None and not _inside(args[i]):
                raise Outside(event)


def begin(root):
    global _root
    if _root is not None:
        raise RuntimeError('already limited')
    root = os.path.realpath(root)
    for name in [n for n in os.environ if n.upper().startswith('MCL_')]:
        del os.environ[name]
    for name in ('TEMP', 'TMP', 'TMPDIR'):
        os.environ[name] = root
    tempfile.tempdir, sys.dont_write_bytecode = root, True
    _root = os.path.normcase(root)
    sqlite3.connect = _watched(sqlite3.connect)
    sys.addaudithook(_hook)
