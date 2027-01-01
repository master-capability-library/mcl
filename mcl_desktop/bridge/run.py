"""The program that the host starts, always with the same words:  python -I -B <repo>/mcl_desktop/bridge/run.py --synthetic

It builds its own invented library in a new temporary folder, answers the questions of wire.py until the other side closes stdin, and
removes the folder. There is no argument, variable or question that makes it open another library: the catalogue of the user has no way in.

A bridge that is ended by force cannot remove its folder, so the next one does (sweep). Every bridge keeps a file of its own, MARK, open in
its folder during its whole life, and Windows does not let a folder with an open file change its name: the one that can be renamed is not
used by anybody. A folder without the exact mark is never touched, whatever its name is, and no link or junction is followed.
"""
import os
import shutil
import stat
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:                                   # last: no file of the repository takes the place of the standard library
    sys.path.append(str(ROOT))

from mcl_desktop.bridge import guard, wire  # noqa: E402
from mcl_desktop.bridge.session import Session  # noqa: E402
from mcl_services.errors import to_error  # noqa: E402

PREFIX, MARK = 'mcl-desktop-', 'mcl-desktop.session'
WORDS = b'A session of mcl-desktop, with invented data only. The next session removes this folder if nobody is using it.\n'
SWEEP_S = 3                                                     # the host waits 30 s for the first line


def _real(path, kind):
    """A folder or a file itself: not a link, not a junction."""
    st = os.lstat(path)
    return kind(st.st_mode) and not getattr(st, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT


def _ours(folder):
    mark = os.path.join(folder, MARK)
    try:
        if not _real(folder, stat.S_ISDIR) or not _real(mark, stat.S_ISREG):
            return False
        with open(mark, 'rb') as f:
            return f.read(len(WORDS) + 1) == WORDS
    except OSError:
        return False


def _remove(folder):
    """The mark goes last: if this stops half way, or a file is still in use, another bridge goes on later."""
    try:
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if name != MARK:
                shutil.rmtree(path) if _real(path, stat.S_ISDIR) else os.unlink(path)       # of a link or a junction, only itself
        os.unlink(os.path.join(folder, MARK))
        os.rmdir(folder)
    except OSError:
        pass


def sweep(where):
    """Removes the folders of bridges that ended by force."""
    if os.name != 'nt':                                         # elsewhere a folder in use can be renamed: this proves nothing
        return
    until = time.perf_counter() + SWEEP_S
    for name in os.listdir(where):
        old = os.path.join(where, name)
        if not name.startswith(PREFIX) or not _ours(old):
            continue
        if time.perf_counter() > until:
            return
        gone = os.path.join(where, f'{PREFIX}gone-{os.urandom(8).hex()}')
        try:
            os.rename(old, gone)
        except OSError:                                         # in use
            continue
        if _ours(gone):
            _remove(gone)


def reply(session, line):
    try:
        n, op, args = wire.parse(line)
    except wire.BadRequest as e:
        return wire.failure(e.id, e.error())
    try:
        return wire.answer(n, session.answer(op, args))
    except wire.Refused as e:
        return wire.failure(n, e.error())
    except (Exception, SystemExit) as e:                        # an unexpected one becomes INTERNAL, without its text; no area ends the program
        return wire.failure(n, to_error(e).to_dict()['error'])


def serve(session, source, target):
    def send(line):
        target.write(line)
        target.flush()
    send(wire.ready('synthetic'))
    while True:
        try:
            line = wire.read_line(source)
        except wire.Unframed as e:
            send(wire.failure(0, e.error()))
            return 3
        if line is None:
            return 0
        send(reply(session, line))


def main(argv):
    if argv != ['--synthetic']:
        sys.stderr.write('mcl-desktop: the only mode is --synthetic\n')
        return 2
    source, target = sys.stdin.buffer, sys.stdout.buffer
    sys.stdin, sys.stdout = None, sys.stderr                    # a stray print never becomes an answer, nor a stray input() eats a question
    try:
        sweep(tempfile.gettempdir())
    except OSError:                                             # to clean is not what the person asked for: it never stops the start
        pass
    folder = tempfile.mkdtemp(prefix=PREFIX)
    with open(os.path.join(folder, MARK), 'xb') as mark:
        mark.write(WORDS)
        mark.flush()
        guard.begin(folder)
        try:
            with Session(folder) as session:
                code = serve(session, source, target)
        except OSError:                                         # the host is gone
            code = 4
        except BaseException:
            mark.close()
            _remove(folder)
            raise
    _remove(folder)
    return code


if __name__ == '__main__':
    code = main(sys.argv[1:])
    sys.stderr.flush()
    os._exit(code)                                              # the window is closed: no thread or handler delays the end
