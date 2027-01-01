"""What the areas share: one folder, one invented library, its catalogue, and how a record becomes a book of the interface.

An area is a module of areas/ with a class Area(session): each question `area.verb` of contract/ is its method `verb`, with the arguments by
name, and returns something that fits in JSON. It is loaded with its first question, so an area that is broken does not stop the others. An
invented world is a module of fixtures/ with build(session): it is made once, when an area first needs it.

Texts that somebody else wrote (names, summaries, licenses, the name of a collection) leave below `untrusted`, cleaned by MCL. Outside it
there are identifiers, digests, codes, counts and dates. A count says over how many records it was made; what was not counted is null.
"""
import importlib
import sys
from pathlib import Path

from mcl_core.engine import CONTRACT_VERSION
from mcl_core.text import Untrusted
from mcl_services import CatalogService, LibraryService

from . import wire

PAGE = 50                                                       # the most that the engine gives at once
SURVEY_MAX = 400                                                # records looked at to count and to find collections; never the whole catalogue
SLOTS = 3                                                       # collections with a colour of their own; the rest share "others"
AREAS = sorted({op.split('.')[0] for op in wire.ARGS} - {'desk'})


def collection_of(item):
    """The folder of the import where the package was. Its author or whoever imported it gave it that name."""
    first, slash, _ = (item['untrusted'].get('path') or '').partition('/')
    return first if slash else None


def foreign(**texts):
    """foreign(name=('...', 200)) -> the block `untrusted` with each text cleaned and cut at that length."""
    out = Untrusted()
    for key, (value, longest) in texts.items():
        out.text(key, value, longest)
    return out.build()


class Session:
    def __init__(self, folder):
        self.folder = Path(folder)
        self._areas, self._worlds, self._catalog, self._survey, self._slots = {}, {}, None, None, {}
        self.library = self.world('library')                    # path of library.sqlite
        self.projects = self.folder / 'projects.sqlite'         # it does not exist until somebody makes a project
        self.memory = self.folder / 'memory.sqlite'             # of the projects; it does not exist until somebody turns it on
        self.library_service = LibraryService(self.library)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.changed()

    def answer(self, op, args):
        area, verb = op.split('.')
        if area == 'desk':
            return self.status()
        if area not in self._areas:
            self._areas[area] = self._module(area).Area(self)
        return getattr(self._areas[area], verb)(**args)

    @staticmethod
    def _module(area):
        return importlib.import_module(f'mcl_desktop.bridge.areas.{area}')      # a name of AREAS, never of a request

    def world(self, name):
        """What fixtures/<name>.py builds, once. `name` is written in our code."""
        if name not in self._worlds:
            self._worlds[name] = importlib.import_module(f'mcl_desktop.bridge.fixtures.{name}').build(self)
        return self._worlds[name]

    def place(self, name):
        """A folder of this session for one area."""
        path = self.folder / name
        path.mkdir(exist_ok=True)
        return path

    @property
    def catalog(self):
        if self._catalog is None:
            self._catalog = CatalogService(self.library)
        return self._catalog

    def changed(self):
        """After an import, a removal or a restoration: the catalogue is opened again with the next question."""
        if self._catalog is not None:
            self._catalog.close()
        self._catalog = self._survey = None

    def survey(self):
        """The first SURVEY_MAX records -> {'items', 'complete', 'sizes': {collection: records}, 'slots': {collection: 0..2 or None}}."""
        token = self.catalog.info()['dataset']['token']
        if self._survey and self._survey['token'] == token:
            return self._survey
        items, cursor, more = [], None, True
        while more and len(items) < SURVEY_MAX:
            page = self.catalog.search(None, limit=PAGE, cursor=cursor)
            items += page['items']
            cursor, more = page['page']['next_cursor'], page['page']['has_more']
        sizes = {}
        for i in items:
            sizes[collection_of(i)] = sizes.get(collection_of(i), 0) + 1
        for n in sorted(n for n in sizes if n is not None and n not in self._slots):     # a colour stays the whole session, whatever comes in later
            self._slots[n] = len(self._slots) if len(self._slots) < SLOTS else None
        self._survey = {'token': token, 'items': items, 'complete': not more, 'sizes': sizes, 'slots': {n: self._slots[n] for n in sizes if n is not None}}
        return self._survey

    def book(self, item):
        """An item of the engine -> what the interface calls a Book (types.ts)."""
        collection, theirs = collection_of(item), item['untrusted']
        self.survey()                                           # it gives the colours; a collection that was taken out keeps its own
        return {'id': item['id'], 'kind': item['kind'], 'slot': self._slots.get(collection), 'declared_ref': item['version']['declared_ref'],
                'audit_status': item['audit_status'],
                'untrusted': foreign(name=(theirs.get('name'), 200), summary=(theirs.get('summary'), 400), collection=(collection, 64))}

    def _answers(self, area):
        """Whether every question of the contract has who answers it. It loads the module; its world is not built."""
        try:
            its = self._module(area).Area
            return all(callable(getattr(its, op.split('.')[1], None)) for op in wire.ARGS if op.startswith(area + '.'))
        except Exception:
            return False

    def status(self):
        """What Help may tell: no path, no name of the user. It answers also when the library does not (dataset_token is null then)."""
        try:
            token = self.catalog.info()['dataset']['token']
        except Exception:
            token = None
        areas = {a: self._answers(a) for a in AREAS}
        return {'mode': 'synthetic', 'core_contract': CONTRACT_VERSION, 'dataset_token': token, 'python': '%d.%d.%d' % sys.version_info[:3],
                'areas': [a for a in AREAS if areas[a]], 'unavailable': [a for a in AREAS if not areas[a]]}
