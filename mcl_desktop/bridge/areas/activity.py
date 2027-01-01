"""What agents ask to the MCP server of MCL, and what it answers, while somebody looks at the campus. Nothing of it is kept.

watch() is asked about once a second. It touches a file, which is how the servers know that somebody is looking, and takes the small files that
they left in the folder `activity` of this session: they are read once and removed. rest() takes the file away, and nobody writes any more.
The folder goes with the session.

Whoever can write in the folder of this account can write here, so a file is only believed to be what it says when it has exactly this shape,
and even then it is a picture: nothing is decided with it. An id that is not in this library is counted and is not shown. The name of a client is
what it says of itself: it is under `untrusted`, and without it the session is of somebody unknown.
"""
import json
import os
import re
import stat
import time

from mcl_mcp.activity import CLIENT, DID, FOLDER, FORMAT, ID, IDS, WATCHED, WORDS

from ..session import foreign

ALWAYS, WHAT = {'v', 'session', 'n', 'at', 'state', 'did'}, frozenset(DID.values())
SHAPES = {'asked': (ALWAYS, WHAT), 'answered': (ALWAYS | {'ok', 'ids'}, WHAT), 'left': (ALWAYS, frozenset(['left']))}       # and `client`, in the first two
NAME = re.compile(r'[0-9a-f]{16}-[0-9]{6,9}')
LONGEST, AT_ONCE, AGENTS = 4096, 80, 64
TURN_S = 0.25                                                   # with more than AT_ONCE files, what one question spends on them: the whole bridge waits for it
NOW_S = 20                                                      # what is older is not told: the window was hidden, and it did not happen now


def _once(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError('a key is twice')
    return out


def read(path):
    """One event, or None. No link is followed and nothing is read of a file that is not of this shape."""
    st = os.lstat(path)
    if st.st_size == 0 and abs(time.time() - st.st_mtime) <= NOW_S:
        raise BlockingIOError('somebody has just made it and is about to write')
    if not stat.S_ISREG(st.st_mode) or getattr(st, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or not 0 < st.st_size <= LONGEST:
        return None
    with open(path, 'rb') as f:
        line = f.read(LONGEST + 1)
    try:
        doc = json.loads(line.decode('ascii'), object_pairs_hook=_once) if line.endswith(b'\n') else None
    except (ValueError, RecursionError):
        return None
    state = doc.get('state') if isinstance(doc, dict) else None
    keys, dids = SHAPES.get(state, (None, ())) if isinstance(state, str) else (None, ())
    if keys is None or set(doc) != (keys | {'client'} if 'client' in doc and state != 'left' else keys) or doc['v'] != FORMAT:
        return None
    ids, client = doc.get('ids', []), doc.get('client', 'x')
    if not isinstance(doc['session'], str) or type(doc['n']) is not int or type(doc['at']) is not int or not 0 <= doc['at'] < 2**40 or type(doc.get('ok', True)) is not bool or not isinstance(doc['did'], str) or doc['did'] not in dids \
            or os.path.basename(path) != f"{doc['session']}-{doc['n']:06d}" or not isinstance(client, str) or not re.fullmatch(CLIENT, client) \
            or not isinstance(ids, list) or len(ids) > IDS or not all(isinstance(i, str) and re.fullmatch(ID, i) for i in ids):
        return None
    return doc


class Area:
    def __init__(self, session):
        self.s, self._agents, self._count, self._on, self._late = session, {}, 0, False, 0

    def watch(self):
        """What happened since the last time, in order -> {'events': [{'agent', 'state', 'did', 'ok', 'books', 'elsewhere', 'untrusted': {'client'?}}],
        'dropped'}. `ok`, `books` and `elsewhere` mean something only with state 'answered'. An `asked` may come without its `answered`, and the other
        way round: the window came in the middle, something was lost, or that server was ended by force."""
        folder = self.s.place(FOLDER)
        mark = folder / WATCHED
        if not self._on:                                        # what was left from before is of nobody: it is not told as if it were now
            self._take(folder, None)
            mark.unlink(missing_ok=True)
            with open(mark, 'xb') as f:                         # a new one: the name could have been planted as a link to another file
                f.write(WORDS)
            self._on = True
            return {'events': [], 'dropped': 0}
        os.utime(mark)
        found, now = [], time.time()
        dropped = self._take(folder, found.append)
        found = [d for d in found if abs(now - d['at']) <= NOW_S]
        found.sort(key=lambda d: (d['at'], d['session'], d['n']))
        return {'events': [self._event(d) for d in found], 'dropped': dropped}

    def rest(self):
        """The person is not looking: from now on the servers write nothing."""
        folder = self.s.place(FOLDER)
        (folder / WATCHED).unlink(missing_ok=True)
        self._take(folder, None)
        self._on = False
        return {}

    def _take(self, folder, use):
        """Reads each file once and removes it, the newest first. How many were not used: too many at once, late, or not one of ours. After the first
        AT_ONCE it stops at TURN_S. What is still there is removed the next times and is never told: something newer already was."""
        began, until, found, all_ = time.time_ns(), time.perf_counter() + TURN_S, [], True
        with os.scandir(folder) as entries:
            for e in entries:
                if e.name != WATCHED:
                    found.append((e.stat(follow_symlinks=False).st_mtime_ns, e.name))
                if len(found) % 256 == 255 and time.perf_counter() > until - TURN_S / 2:
                    all_ = False
                    break
        found.sort(reverse=True)
        dropped = used = 0
        for n, (when, name) in enumerate(found):
            if n >= AT_ONCE and time.perf_counter() > until:
                all_ = False
                break
            path = os.path.join(folder, name)
            try:
                doc = read(path) if use and used < AT_ONCE and when > self._late and NAME.fullmatch(name) else None
                os.unlink(path)                                 # before it is used: what cannot be removed yet is read the next time, and is not told twice
            except OSError:
                continue
            if doc:
                use(doc)
                used += 1
            elif use:
                dropped += 1
        if not all_:
            self._late = began
        return dropped

    def _event(self, doc):
        books, elsewhere, ids = [], 0, doc.get('ids', [])
        survey = self.s.survey() if ids else {'items': [], 'complete': True}
        known = {i['id']: i for i in survey['items']}
        for id in ids:
            item = known.get(id) or (None if survey['complete'] else self._item(id))
            if item:
                books.append(self.s.book(item))
            else:
                elsewhere += 1
        return {'agent': self._agent(doc['session']), 'state': doc['state'], 'did': doc['did'], 'ok': doc.get('ok', True), 'books': books, 'elsewhere': elsewhere,
                'untrusted': foreign(client=(doc.get('client'), 40))}

    def _agent(self, session):
        """A number of this window for each server that told something. It is not used again for another one."""
        if session not in self._agents:
            if len(self._agents) >= AGENTS:
                del self._agents[next(iter(self._agents))]
            self._count += 1
            self._agents[session] = self._count
        return self._agents[session]

    def _item(self, id):
        try:
            return self.s.catalog.get_observation(id)['item']
        except Exception:                                       # it is not in this library, or the library does not answer: the picture goes on without it
            return None
