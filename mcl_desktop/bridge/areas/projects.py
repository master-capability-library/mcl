"""Projects, their candidates, what happened in them, and the memory that is off until the person turns it on.

Every answer comes from ProjectService, ManagerService, CatalogService or mcl_experience.Store. This area adds no rule of its own:

- five questions about a candidate have five answers, each one read from its own record (questions());
- who acts is always the word 'user', written here: no question of contract/projects.txt has a place for it;
- a change carries the revision that the person was looking at, and the service refuses it if the project changed since;
- nothing here gives a permission, makes a plan or copies a file. The services that could prepare that are not asked;
- the memory of a project is kept under the identifier of the project, never under its name. Only record() writes in it, and only what the
  person wrote in that moment.
"""
import re

from mcl_core.ranking import name_key
from mcl_experience.store import ExperienceError, Store
from mcl_mcp.tools import Tools
from mcl_services import ProjectService, ServiceError
from mcl_services import validation as V
from mcl_services.manager import ManagerService

from .. import wire
from ..fixtures import projects as example
from ..session import collection_of, foreign

ACTOR = 'user'                                                  # a label that is declared, not an identity: that is why nothing depends on it
PAGE, HISTORY_MAX, LOOK_INSIDE = 50, 300, 100                   # candidates at once; entries of the history; projects opened to say where one is
_TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:+#/@-]{0,127}')   # what the memory takes as a version
_SEEN = {'VERIFIED': 'yes', 'MISMATCH': 'no'}


def _said(answer, why, at=None, **more):
    return {'answer': answer, 'why': why, 'at': at, **more}


def questions(row, item):
    """`row` is a candidate of ManagerService.view and `item` its record in the library now, or None -> the five answers.

    Each line reads only its own record, so one answer cannot come from another. 'unknown' is an answer: nobody looked, or could not look."""
    c, seen, live = row['candidate'], row['install']['last_observation'], row['grant_records']['live']
    audit = item['audit_status'] if item else 'UNKNOWN'
    return {
        'candidate': _said('yes', c['origin'], c['added_at']),
        'selected': _said('yes' if c['review_state'] == 'selected' else 'no', c['review_state'], None if c['review_state'] == 'proposed' else c['updated_at']),
        'authorized': _said('yes', 'RECORD_ONLY') if live else _said('no', 'NOBODY_CAN'),
        'installed': _said('unknown', row['install']['state_now']) if seen is None else
        _said(_SEEN.get(seen['result'], 'unknown'), seen['result'], seen['observed_at'], drift=seen['drift'], counts=seen['counts']),
        'evaluated': _said({'NOT_CHECKED': 'no', 'UNKNOWN': 'unknown'}.get(audit, 'yes'), audit, evidence=item['evidence']['level'] if item else 'UNKNOWN')}


def _same(values):
    """If one of them is not known, nobody can say that they are the same (None)."""
    return None if {None, '', 'UNKNOWN', 'NOT_CHECKED'} & set(values) else len(set(values)) == 1


class Area:
    def __init__(self, session):
        self.s = session
        self._examples = set()

    # the services are made for each question: the catalogue may have been opened again since the last one
    @property
    def projects(self):
        return ProjectService(self.s.projects, self.s.catalog)

    @property
    def manager(self):
        return ManagerService(self.s.projects, self.s.catalog)

    @property
    def memory_file(self):
        return Store(self.s.memory)                              # it does not exist until somebody turns a memory on

    def _item(self, observation):
        """The record in the library, or None if it is not there any more (its import was removed)."""
        try:
            return self.s.catalog.get_observation(observation)['item']
        except ServiceError as e:
            if e.code != 'NOT_FOUND':
                raise
            return None

    def _brief(self, p):
        return {**{k: p[k] for k in ('id', 'name', 'state', 'revision', 'updated_at')}, 'candidates': p['candidate_count'], 'example': p['id'] in self._examples}

    def _who(self, candidate):
        """What the interface needs to name a candidate: its book, or its identifiers if the library does not have it any more."""
        item = self._item(candidate['observation_id'])
        book = self.s.book(item) if item else {'slot': None, 'untrusted': foreign()}
        return item, {'observation': candidate['observation_id'], 'declared_ref': candidate['declared_version'].get('declared_ref'), 'in_library': item is not None,
                      'slot': book['slot'], 'untrusted': book['untrusted']}

    def _evidence(self, observation):
        """How many reviews and trials the page of evidence has of this exact version. They do not change any answer: the library is the one that says
        if it was evaluated. None if that page could not be asked, because a page that fails does not take this one with it."""
        try:
            got = self.s.world('evidence').about(observation)
            return {k: int(got[k]) for k in ('reviews', 'experiments')}
        except Exception:
            return None

    # projects ----------------------------------------------------------------------------------------------------
    def all(self, observation=None):
        """Every project. With an observation each active one says whether that exact version is already in it, and in which state."""
        rows = [self._brief(p) for p in self.projects.list_projects(include_archived=True)['projects']]
        looked = observation is not None and sum(p['state'] == 'active' for p in rows) <= LOOK_INSIDE
        for p in rows if looked else ():
            if p['state'] == 'active':
                p['has'] = next((c['review_state'] for c in self.projects.list_candidates(p['id'])['candidates'] if c['observation_id'] == observation), None)
        return {'items': rows, 'looked_inside': looked}

    def open(self, id, offset=0):
        view, listed = self.manager.view(id, limit=PAGE, offset=offset), self.projects.list_candidates(id)['candidates']
        mine, seen = {c['observation_id'] for c in listed}, self.s.survey()
        items = []
        for row in view['candidates']:
            c = row['candidate']
            item, who = self._who(c)
            items.append({'id': c['id'], 'review_state': c['review_state'], **who, 'questions': questions(row, item), 'has_plan': row['plan'] is not None, 'reason': c['untrusted'],
                          'evidence': self._evidence(c['observation_id']), **self._near(item, seen, mine)})
        p, page = view['project'], view['page']
        try:
            memory = self._memory_state(id)
        except wire.Refused:                                    # it is another file: the project is shown without it
            memory = None
        return {'project': {**self._brief(p), 'archived_at': p['archived_at']}, 'items': items, 'next': offset + page['returned'] if page['has_more'] else None,
                'near_complete': seen['complete'], 'memory': memory,
                'held': {'candidates': page['total'], 'plans': self.manager.list_plans(id, limit=1)['page']['total'],
                         'checks': self.manager.install_history(id, limit=1)['page']['total'], 'history': len(self.projects.history(id)['entries'])}}

    def _near(self, item, seen, mine):
        """What may be taken for this candidate and is not: other versions of its place, and other places with its name. Each says if it is in the project."""
        out = {'versions': [], 'twins': []}
        if item is None:
            return out
        path, key = item['untrusted'].get('path'), name_key(item['untrusted']['name'])
        for i in seen['items']:
            if i['id'] == item['id']:
                continue
            kind = 'versions' if i['untrusted'].get('path') == path else 'twins' if key and name_key(i['untrusted']['name']) == key else None
            if kind:
                out[kind].append({'id': i['id'], 'declared_ref': i['version']['declared_ref'], 'here': i['id'] in mine, 'untrusted': foreign(collection=(collection_of(i), 64))})
        return out

    def create(self, name):
        return self._brief(self.projects.create_project(name, ACTOR)['project'])

    def rename(self, id, name, revision):
        return self._brief(self.projects.rename_project(id, name, ACTOR, expected_revision=revision)['project'])

    def archive(self, id, on, revision):
        change = self.projects.archive_project if on else self.projects.unarchive_project
        return self._brief(change(id, ACTOR, expected_revision=revision)['project'])

    def delete(self, id, revision):
        """The project, its history and its memory. They are two files: if the second one fails, the answer says that the memory is still there."""
        got = self.projects.delete_project(id, ACTOR, confirm=True, purge_history=True, expected_revision=revision)
        self._examples.discard(id)
        try:
            memory = self.forget(id)
        except Exception:                                       # the project is gone already: that has to be told, not turned into an error
            memory = None
        return {'removed': got['removed'], 'compacted': got['vacuumed'], 'memory': memory}

    def example(self):
        there = {p['id'] for p in self.projects.list_projects(include_archived=True)['projects']}
        for old in self._examples & there:
            return {'id': old, 'created': False}
        new = example.build(self.s)
        self._examples.add(new)
        return {'id': new, 'created': True}

    # candidates --------------------------------------------------------------------------------------------------
    def add(self, id, observation, revision, reason=None):
        got = self.projects.add_candidate(id, observation, ACTOR, reason=reason, expected_revision=revision)
        return {'candidate': got['candidate']['id'], 'review_state': got['candidate']['review_state'], 'created': got['created']}

    def remove(self, id, candidate, revision):
        return {'removed': self.projects.remove_candidate(id, candidate, ACTOR, expected_revision=revision)['removed']}

    def review(self, id, candidate, to, revision):
        got = self.projects.set_review_state(id, candidate, to, ACTOR, expected_revision=revision)
        return {'review_state': got['candidate']['review_state'], 'plans_closed': len(got['invalidated']['plans_invalidated'])}

    def compare(self, id, candidates):
        """Side by side, never merged and never ranked. Two candidates of one place are found with LibraryService.versions."""
        got, columns, place = self.manager.compare(id, candidates), [], {}
        for c, source in zip(got['candidates'], got['sources']):
            item, who = self._who(c)
            theirs = item['untrusted'] if item else {}
            columns.append({'id': c['id'], 'review_state': c['review_state'], **who, 'package_sha256': source.get('package_sha256'), 'audit_status': item['audit_status'] if item else None,
                            'evidence': item['evidence']['level'] if item else None, 'license_status': item['classification']['license']['status'] if item else None,
                            'untrusted': foreign(name=(theirs.get('name'), 200), summary=(theirs.get('summary'), 400), collection=(collection_of(item) if item else None, 64),
                                                 license=(theirs.get('license'), 200))})
            if item:
                family = min(v['id'] for v in self.s.library_service.versions(item['id'])['versions'])
                place.setdefault(family, []).append(c['id'])
        same = {k: _same([x[k] for x in columns]) for k in ('declared_ref', 'package_sha256', 'review_state', 'audit_status', 'evidence')}
        same |= {k: _same([x['untrusted'].get(k) for x in columns]) for k in ('name', 'collection', 'summary', 'license')}
        return {'columns': columns, 'same': same, 'merged': got['merged'], 'same_name': [g['candidate_ids'] for g in got['same_declared_name']],
                'same_place': [ids for ids in place.values() if len(ids) > 1]}

    # what happened -----------------------------------------------------------------------------------------------
    def history(self, id):
        """The newest first. The service keeps identifiers and fixed words; the name is the one that the library has now."""
        entries = self.projects.history(id)['entries']
        names = {c['id']: self._who(c)[1] for c in self.projects.list_candidates(id)['candidates']}
        plans, more = {}, True
        while more:                                             # a plan belongs to a candidate, and its history only names the plan
            page = self.manager.list_plans(id, limit=200, offset=len(plans))
            plans |= {p['id']: p['candidate_id'] for p in page['plans']}
            more = page['page']['has_more']
        items = []
        for e in entries[:-HISTORY_MAX - 1:-1]:
            who = names.get(plans.get(e['subject_id'], e['subject_id']))
            items.append({**{k: e[k] for k in ('at', 'action', 'detail', 'actor')}, 'about': who and {k: who[k] for k in ('declared_ref', 'slot', 'untrusted')}})
        return {'items': items, 'total': len(entries), 'example': id in self._examples}

    # memory ------------------------------------------------------------------------------------------------------
    def _memory_state(self, id):
        try:
            all_ = self.memory_file.status()
        except ExperienceError:
            raise wire.Refused('MEMORY_FILE', 'the file of the memory was not used') from None
        mine = all_.get('projects', {}).get(id, {})
        return {'on': mine.get('recording', False), 'since': mine.get('consent_at'), 'off_since': mine.get('disabled_at'), 'events': mine.get('events', 0)}

    def memory(self, id, before=None):
        candidates = {c['observation_id'] for c in self.projects.list_candidates(id)['candidates']}
        state, page = self._memory_state(id), self.memory_file.events_page(id, limit=PAGE, before_id=before)
        items = []
        for e in page['events']:
            item = self._item(e['observation_id'])
            theirs = self.s.book(item)['untrusted'] if item else {}
            items.append({**{k: e[k] for k in ('id', 'at', 'kind', 'result', 'evidence', 'actor')}, 'observation': e['observation_id'], 'declared_ref': e['capability_version'],
                          'here': e['observation_id'] in candidates, 'untrusted': foreign(name=(theirs.get('name'), 200), collection=(theirs.get('collection'), 64), note=(e['note'], 500))})
        return {**state, 'items': items, 'total': page['total'], 'next': page['next_before_id']}

    def remember(self, id, on):
        p = self.projects.get_project(id)['project']            # a consent is for a project that exists
        if on and p['state'] != 'active':
            raise wire.Refused('ARCHIVED', 'an archived project does not start to remember')
        try:
            self.memory_file.enable(id) if on else self.memory_file.disable(id)
        except ExperienceError:
            raise wire.Refused('MEMORY_FILE', 'the file of the memory was not used') from None
        return self._memory_state(id)

    def record(self, id, candidate, result, note=None):
        """What the person says about one candidate, as a statement. With the memory off the store keeps nothing, and that is told."""
        c = next((c for c in self.projects.list_candidates(id)['candidates'] if c['id'] == candidate), None)
        if c is None:
            raise wire.Refused('NOT_FOUND', 'the candidate is not in this project', field='candidate')
        ref = c['declared_version'].get('declared_ref')
        try:
            note = V.reason((note or '').strip() or None)       # the same rules as a reason: the memory alone lets invisible signs pass
        except ServiceError:
            raise wire.Refused('NOTE_REFUSED', 'that note is not kept', field='note') from None
        self._memory_state(id)                                  # a file that cannot be used is told as that, not as a bad note
        try:
            got = self.memory_file.record(id, 'outcome', c['observation_id'], actor=ACTOR, capability_version=ref if ref and _TOKEN.fullmatch(ref) else None,
                                          dataset_token=c['dataset_token'], result=result, evidence='user_statement', note=note)
        except ExperienceError:                                 # everything else was written here: only the note can be the reason
            raise wire.Refused('NOTE_REFUSED', 'the memory does not take that note', field='note') from None
        if not got['recorded']:
            raise wire.Refused('MEMORY_OFF', 'the memory of this project is off: nothing was kept')
        return self._memory_state(id)

    def forget(self, id):
        """Everything that is remembered of the project, and the consent. It also works if the project is gone."""
        V.opaque_id('prj', id, 'id')
        try:
            got = self.memory_file.delete(id)
        except ExperienceError:
            raise wire.Refused('MEMORY_FILE', 'the memory could not be deleted completely', retryable=True) from None
        return {'events': got['deleted_events'], 'checked': got.get('verified', True)}

    # agents ------------------------------------------------------------------------------------------------------
    def agents(self, id):
        """What can be said without guessing: which records of this project carry the label 'agent', and what the MCP server of MCL offers.
        The label is declared by whoever writes. This program has no connection with an agent and cannot see one."""
        candidates, entries = self.projects.list_candidates(id)['candidates'], self.projects.history(id)['entries']
        return {'candidates': sum(c['origin'] == 'agent_declared' for c in candidates), 'changes': sum(e['actor'] == 'agent' for e in entries),
                'grants': self.manager.list_grants(id, limit=1)['page']['total'], 'executions': self.manager.list_executions(id, limit=1)['page']['total'],
                'tools': [{'name': t['name'], 'read_only': t['annotations']['readOnlyHint']} for t in Tools(self.s.catalog).listing()]}
