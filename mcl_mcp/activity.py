"""What an agent asked, told to a window of MCL that somebody is looking at. Off unless the environment says MCL_ACTIVITY=live.

CANDIDATE (docs/proposals/ADR-EVT-002_ACTIVIDAD_EN_VIVO.md). It is not a record: a window that shows the campus keeps a folder `activity` inside its own
temporary folder, with a file WATCHED that it touches while it looks. Only then is something written there, one small file for each thing that
happened, and the window removes it when it reads it. Without a window nothing is written, and nothing is kept for later.

What is told: that a valid call of one of the five tools came in (asked); that its answer was written, whether it was an error and the ids of
the records in it (answered); and that the client left. With the first two, the name that the client declares of itself, if it is a plain
token: nobody verifies it. Never the query, a filter, another argument, a text of the library, the id of the request, a path, or the version,
the title or anything else that the client says.

asked() is called before the library is looked at and answered() when the answer has already left. Both only put a small tuple in a queue with
a limit; the folder is looked for and written in a thread of its own, which can lose events and cannot stop an answer. A server that is ended
by force says nothing more: whoever shows an `asked` must not wait for ever for its `answered`. Another program of the same account can read or
invent these files, as it can do with everything else of that account: they are a picture for a person, never a reason to allow something.
"""
import json
import os
import queue
import re
import stat
import threading
import time

FORMAT = 'mcl-activity/0.2'
WINDOW, FOLDER, WATCHED = 'mcl-desktop-', 'activity', 'watched'
WORDS = b'mcl-activity/0.2: a window of MCL is looking here\n'
FRESH_S = 6                                                     # the window touches WATCHED about once a second
WAITING, WINDOWS, IDS = 64, 4, 20                                # each question leaves two
CLOSE_S = 0.5
DID = {'mcl_search': 'search', 'mcl_get_observation': 'record', 'mcl_get_versions': 'versions', 'mcl_get_location': 'place', 'mcl_stats': 'stats'}
ID = r'mcl:obs:(?:claude-I\+II|gpt-I|gpt-II|local):[A-Za-z0-9][A-Za-z0-9._-]{0,63}'
CLIENT = r'[A-Za-z0-9](?:[A-Za-z0-9._-]{0,38}[A-Za-z0-9])?'        # no space, @, slash or colon: not a phrase, an address or a path


def ids_of(did, answer):
    """The ids of the records of an answer of the server, in its order. Nothing else of it is looked at."""
    if did == 'search':
        found = [i.get('id') for i in answer['items']]
    elif did == 'place':
        found = [i.get('id') for i in answer['observations']]
    elif did == 'stats':
        found = []
    else:
        found = [answer['item' if did == 'record' else 'subject'].get('id')]
    return [i for i in found if isinstance(i, str) and re.fullmatch(ID, i)][:IDS]


def name_of(info):
    """The name that a client declares in its `clientInfo`, if it is a token of CLIENT. Anything else is as if it had not said it."""
    name = info.get('name') if isinstance(info, dict) else None
    return name if isinstance(name, str) and re.fullmatch(CLIENT, name) else None


def _real(path, kind):
    """A folder or a file itself: not a link, not a junction."""
    st = os.lstat(path)
    return st if kind(st.st_mode) and not getattr(st, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT else None


def watched(where, now):
    """The folders of the windows that are looking now, the last ones that looked. `where` is the temporary folder of this account."""
    out = []
    with os.scandir(where) as all_:
        names = [e.name for e in all_ if e.name.startswith(WINDOW)]
    for name in names:
        window = os.path.join(where, name)
        folder = os.path.join(window, FOLDER)
        try:
            if _real(window, stat.S_ISDIR) and _real(folder, stat.S_ISDIR):
                st = _real(os.path.join(folder, WATCHED), stat.S_ISREG)
                if st and st.st_size == len(WORDS) and -FRESH_S <= now - st.st_mtime <= FRESH_S:
                    out.append((st.st_mtime, folder))
        except OSError:                                         # it is closing, or it is not one of ours
            continue
    return [folder for _, folder in sorted(out, reverse=True)[:WINDOWS]]


class Teller:
    def __init__(self, where, clock=time.time):
        self._where, self._clock, self._session = where, clock, os.urandom(8).hex()        # the session says nothing of the computer or the client
        self._queue, self._thread, self._number, self._client = queue.Queue(WAITING), None, 0, None
        self.written = self.lost = 0

    def asked(self, tool, info):
        """A valid call came in and nothing of it was looked for yet. It never waits and never fails."""
        try:
            self._client = name_of(info)
            self._put({'state': 'asked', 'did': DID[tool]})
        except Exception:                                       # a picture is not a reason to stop the server
            self.lost += 1

    def answered(self, tool, is_error, answer):
        """The answer of that call was written. The requests are attended one by one: it is the one of the last asked(). The same here."""
        try:
            did = DID[tool]
            self._put({'state': 'answered', 'did': did, 'ok': not is_error, 'ids': [] if is_error else ids_of(did, answer)})
        except Exception:
            self.lost += 1

    def _put(self, what):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='mcl-activity', daemon=True)
            self._thread.start()
        try:
            self._queue.put_nowait({'at': int(self._clock()), **what, **({'client': self._client} if self._client else {})})
        except queue.Full:
            self.lost += 1

    def close(self):
        """The client left. What is waiting, and this, have CLOSE_S to be written."""
        if self._thread is None:                                # it did not ask anything: nobody saw it come in
            return
        until = time.perf_counter() + CLOSE_S
        for what in ({'at': int(self._clock()), 'state': 'left', 'did': 'left'}, None):
            try:
                self._queue.put(what, timeout=max(0, until - time.perf_counter()))
            except queue.Full:
                self.lost += 1
        self._thread.join(max(0, until - time.perf_counter()))

    def _run(self):
        while (what := self._queue.get()) is not None:
            try:
                self._write(what)
            except Exception:                                   # a folder that went away, a full disk: the next one is tried again
                self.lost += 1

    def _write(self, what):
        self._number += 1
        folders = watched(self._where, self._clock())
        line = json.dumps({'v': FORMAT, 'session': self._session, 'n': self._number, **what}, separators=(',', ':')).encode('ascii') + b'\n'
        for folder in folders:
            try:
                self._leave(os.path.join(folder, f'{self._session}-{self._number:06d}'), line)
                self.written += 1
            except OSError:                                     # that window is closing: the others are told all the same
                self.lost += 1

    @staticmethod
    def _leave(path, line):
        at = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOINHERIT', 0), 0o600)
        try:
            os.write(at, line)                                  # its last sign is the end of the line: a window does not take a file without it
        finally:
            os.close(at)


__all__ = ['Teller', 'FORMAT']
