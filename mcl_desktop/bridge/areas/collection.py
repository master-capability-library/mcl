"""What a person does with their library: bring capabilities in, take an import out, keep a copy, get it back and look at how it is.

The work is done by LibraryService, mcl_library.restore and mcl_library.diagnosis; this area calls them, chooses and counts. Nothing here takes a
path: a folder to import is one of the three of fixtures/collection.py, and a copy is a number that this area gave.

A restoration makes a new library in the folder of the session. It never replaces the one in use, and it does not touch the files of the
projects nor of their memory: a copy of the library does not hold them (tests/test_desktop_collection.py looks at it). Those two files have no
backup in MCL, and an old copy of them put back by hand gives back what was withdrawn without a word (ADR-AUTH-001, open risk d). This window
does not offer it: that is what NOT_OFFERED says. It is a door that stays closed, not a repair.
"""
import hashlib
import re
from datetime import datetime, timezone

from mcl_library import quiet
from mcl_library.diagnosis import diagnose
from mcl_library.exchange import ExchangeError
from mcl_library.restore import restore
from mcl_services import CatalogService, ProjectService, ServiceError
from mcl_services import validation as V

from .. import wire
from ..session import PAGE, collection_of, foreign

COPIES = 9                                                      # of each kind in one session; the contract says the same number
SHOWN, COMPARED = 60, 2000                                      # names that go one by one; records of a library that are compared
NOT_OFFERED = {'what': 'PRIVATE_STORES', 'why': 'WITHDRAWN_WOULD_RETURN'}
_BATCH = re.compile(r'local-(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z-[0-9a-f]{8}(-\d+)?')
# Answers of the diagnosis that mean "it could not be looked at", which is not "it is wrong".
_UNSEEN = {'NOT_FOUND', 'IS_A_LINK', 'NOT_A_REGULAR_FILE', 'UNREADABLE', 'BUSY', 'WAL_PENDING', 'JOURNAL_PENDING', 'CHANGED_DURING_CHECK'}


def _when(batch):
    m = _BATCH.fullmatch(batch)
    return '%s-%s-%sT%s:%s:%sZ' % m.groups()[:6] if m else None


def _now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _sha(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


class Area:
    def __init__(self, session):
        self.s = session
        self.copies, self.restored = [], []                     # what was made in this session, in order: the number of one is its place

    # what came in -------------------------------------------------------------------------------------------------
    def summary(self):
        seen = self.s.survey()
        brought = {}
        for i in seen['items']:
            brought.setdefault(i['provenance']['member'], []).append(i)
        batches = []
        for b in self.s.library_service.batches()['local_batches'][::-1]:
            items = brought.get(b['batch'], [])
            names = sorted({collection_of(i) for i in items} - {None})
            batches.append({'batch': b['batch'], 'at': _when(b['batch']), 'records': b['rows'], 'books': [self._short(i) for i in items[:SHOWN]],
                            'untrusted': foreign(collection=(names[0] if len(names) == 1 else None, 64))})
        return {'records': self.s.catalog.stats()['stats']['observations_total'], 'complete': seen['complete'], 'batches': batches, 'copies': [self._copy(c) for c in self.copies],
                'restored': self.restored, 'most': COPIES, 'not_offered': [NOT_OFFERED]}

    def _short(self, item):
        book = self.s.book(item)
        return {'id': item['id'], 'slot': book['slot'], 'declared_ref': book['declared_ref'], 'untrusted': foreign(name=(item['untrusted'].get('name'), 200), collection=(collection_of(item), 64))}

    # bringing in --------------------------------------------------------------------------------------------------
    def preview(self, folder):
        """What the importer of MCL would do with the folder. Nothing is written."""
        got = self.s.library_service.import_preview(self.s.world('collection')[folder])
        accepted = []
        for a in got['accepted']:
            id, theirs = 'mcl:obs:local:' + a['source_id'], a['untrusted']
            accepted.append({'id': id, 'kind': a.get('kind', 'skill'), 'what': self._known(id, theirs['original_key']), 'declared_ref': a['declared_ref'] or None, 'files': a['package_files'], 'bytes': a['package_bytes'],
                             'signals': a['signals'], 'untrusted': theirs})
        count = lambda what: sum(a['what'] == what for a in accepted)
        return {'folder': folder, 'plan': got['plan_sha256'], 'accepted': accepted, 'rejected': got['rejected'], 'skipped': got['skipped'],
                'counts': {'new': count('NEW'), 'new_version': count('NEW_VERSION'), 'here': count('HERE'), 'rejected': len(got['rejected']), 'skipped': len(got['skipped'])},
                'untrusted': foreign(collection=(got['root_label'], 64))}

    def _known(self, id, place):
        try:
            self.s.catalog.get_observation(id)
            return 'HERE'
        except ServiceError as e:
            if e.code != 'NOT_FOUND':
                raise
        return 'NEW_VERSION' if self.s.library_service.versions(place)['versions'] else 'NEW'

    def apply(self, folder, plan, confirmed):
        """Imports what the preview with that digest showed. If the folder is not the same any more, nothing comes in."""
        V.confirm(confirmed)
        try:
            done = self.s.library_service.import_apply(self.s.world('collection')[folder], plan)
        except ServiceError as e:
            if e.field == 'plan_sha':
                raise wire.Refused('FOLDER_CHANGED', 'the folder is not the one of the preview; nothing was imported') from None
            raise
        finally:
            self.s.changed()
        return {'batch': done['batch'], 'inserted': done['inserted'], 'here': len(done['untrusted']['already_present']), 'rejected': done['rejected']}

    # taking out ---------------------------------------------------------------------------------------------------
    def batch(self, batch):
        """What is lost if this import is taken out, and what will point at something that is not there."""
        rows = self._batch(batch)
        seen = self.s.survey()
        items = [i for i in seen['items'] if i['provenance']['member'] == batch]
        return {'batch': batch, 'at': _when(batch), 'records': rows, 'listed': len(items) == rows, 'books': [self._short(i) for i in items[:SHOWN]], 'projects': self._projects({i['id'] for i in items}),
                'copies': [n for n, c in enumerate(self.copies, 1) if batch in c['batches']]}

    def _batch(self, batch):
        for b in self.s.library_service.batches()['local_batches']:
            if b['batch'] == batch:
                return b['rows']
        raise wire.Refused('NO_BATCH', 'the library has no import with that identifier')

    def _projects(self, ids):
        """The projects with a candidate of `ids`, or None if their file cannot be read."""
        service, out = ProjectService(self.s.projects), []
        try:
            for p in service.list_projects(include_archived=True)['projects']:
                n = sum(c['observation_id'] in ids for c in service.list_candidates(p['id'])['candidates'])
                if n:
                    out.append({'id': p['id'], 'candidates': n, 'untrusted': foreign(name=(p['name'], 200))})
        except ServiceError:
            return None
        return out

    def remove(self, batch, confirmed):
        V.confirm(confirmed)
        self._batch(batch)
        self.s.changed()                                        # the library is closed first: MCL then rewrites the file without the text that goes away
        try:
            done = self.s.library_service.remove_batch(batch, confirm=confirmed)
        finally:
            self.s.changed()
        return {'removed': done['removed'], 'text_cleared': done['text_cleared']}

    # copies -------------------------------------------------------------------------------------------------------
    def _file(self, n, folder='respaldos'):
        return self.s.place(folder) / f'{n}.sqlite'

    @staticmethod
    def _copy(c):
        return {k: c[k] for k in ('copy', 'at', 'bytes', 'sha256', 'records')}

    def _made(self, n):
        if n > len(self.copies):
            raise wire.Refused('NO_COPY', 'there is no copy with that number')
        return self.copies[n - 1]

    def backup(self):
        """A verified copy of the library in a new file."""
        n = len(self.copies) + 1
        if n > COPIES:
            raise wire.Refused('TOO_MANY', 'this session does not keep more copies')
        batches = [b['batch'] for b in self.s.library_service.batches()['local_batches']]
        done = self.s.library_service.backup(self._file(n))
        self.copies.append({'copy': n, 'at': _now(), 'bytes': self._file(n).stat().st_size, 'sha256': done['sha256'], 'records': done['identity']['tables']['observations'], 'batches': batches})
        return self._copy(self.copies[-1])

    def check(self, copy):
        """Whether the copy is still the file that was made and a whole library, and in what it differs from the library in use."""
        made, path = self._made(copy), self._file(copy)
        report = diagnose(library=path)['diagnosis']['library']
        same = path.is_file() and _sha(path) == made['sha256']
        return {'copy': copy, 'same_file': same, 'whole': report['ok'], 'problems': report['problems'], 'compared': self._compare(path) if same and report['ok'] else None}

    def restore(self, copy, sha, confirmed):
        """A new library from the copy. The one in use, the projects and their memory stay as they are, and the answer says that it was looked at."""
        V.confirm(confirmed)
        self._made(copy)
        n, source = len(self.restored) + 1, self._file(copy)
        if n > COPIES:
            raise wire.Refused('TOO_MANY', 'this session does not keep more restored libraries')
        target, private = self._file(n, 'restauradas'), (self.s.library, self.s.projects, self.s.memory)
        self.s.changed()
        before = [quiet.state(p) for p in private]
        try:
            done = restore(source, target, expected_sha256=sha)
        except ExchangeError:                                   # its text names files: it stays here
            if not source.is_file() or _sha(source) != sha:
                raise wire.Refused('COPY_CHANGED', 'the copy is not the one with that digest; nothing was restored') from None
            raise wire.Refused('COPY_REFUSED', 'the copy was refused; nothing was restored') from None
        if [quiet.state(p) for p in private] != before:
            target.unlink()                                     # it was made just now, and nobody can vouch for it
            raise wire.Refused('SOMETHING_MOVED', 'a file that a restoration does not touch changed meanwhile')
        self.restored.append({'number': n, 'copy': copy, 'at': _now(), 'records': done['identity']['tables']['observations'], 'verified': done['verified'] and done['backup_sha256_checked']})
        return {**self.restored[-1], 'compared': self._compare(target)}

    def _compare(self, path):
        """The library in use and another one, by identifier. An identifier is a place with an exact content, so the same one is the same capability."""
        with CatalogService(path) as other:
            (there, all_there), (here, all_here) = self._walk(other), self._walk(self.s.catalog)
        side = lambda mine, its: {'count': len(mine.keys() - its.keys()), 'books': [self._short(i) for id, i in mine.items() if id not in its][:SHOWN]}
        return {'both': len(there.keys() & here.keys()), 'only_there': side(there, here), 'only_here': side(here, there), 'complete': all_there and all_here}

    @staticmethod
    def _walk(catalog):
        items, cursor, more = {}, None, True
        while more and len(items) < COMPARED:
            page = catalog.search(None, limit=PAGE, cursor=cursor)
            items.update((i['id'], i) for i in page['items'])
            cursor, more = page['page']['next_cursor'], page['page']['has_more']
        return items, not more

    # how it is ----------------------------------------------------------------------------------------------------
    def diagnose(self):
        """The diagnosis of MCL over the library and the two private files, if somebody made them. It reads and changes nothing."""
        files = {'library': self.s.library, 'project_store': self.s.projects, 'experience_store': self.s.memory}
        there = {k: p for k, p in files.items() if k == 'library' or p.exists()}
        got, out = diagnose(**there)['diagnosis'], []
        for what in files:
            r = got.get(what)
            if r is None:
                out.append({'what': what, 'state': 'NOT_MADE', 'problems': [], 'warnings': [], 'bytes': None, 'counts': None, 'lost': None})
                continue
            state = 'GOOD' if r['ok'] else 'NOT_SEEN' if _UNSEEN & set(r['problems']) else 'WRONG'
            out.append({'what': what, 'state': state, 'problems': r['problems'], 'warnings': r['warnings'], 'bytes': r.get('bytes'), 'counts': r.get('counts'),
                        'lost': r.get('observations_not_in_library')})
        return {'at': _now(), 'files': out}
