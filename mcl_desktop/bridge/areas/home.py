"""The home page: how the library is, over how many records each count was made, what was brought in and where to go on.

Every number comes from the engine, from a service or from counting the records that Session.survey() looked at. A record is one version of
one capability in one place, so there are more records than capabilities. The counts are of what each author declares: nothing is verified here.
"""
import re

from mcl_services import ProjectService, ServiceError

from ..session import SLOTS, collection_of, foreign

_BATCH = re.compile(r'local-(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)(\d\d)Z-[0-9a-f]{8}')
SHOWN, LICENSES, IMPORTS, PENDING = 3, 4, 12, 50                # how many go one by one; the total always goes with them


def _place(item):
    return item['untrusted'].get('path') or item['id']


def _lacks(item):
    """What its author did not write. The engine says it: here it is only read."""
    return [word for word, missing in (('version', item['version']['declared_ref'] is None), ('license', any(u.startswith('LICENSE_') for u in item['uncertainty'])),
                                       ('summary', not (item['untrusted'].get('summary') or '').strip())) if missing]


class Area:
    def __init__(self, session):
        self.s, self._licenses = session, (None, None)

    def summary(self):
        seen, stats = self.s.survey(), self.s.catalog.stats()['stats']
        items, sizes, slots = seen['items'], seen['sizes'], seen['slots']
        complete = seen['complete'] and len(items) == stats['observations_total']
        lacks = [(i, _lacks(i)) for i in items]
        pending = [{'id': i['id'], 'lacks': what, 'suspect': bool(i['untrusted']['injection_signals']), 'untrusted': foreign(name=(i['untrusted'].get('name'), 200))}
                   for i, what in lacks if what or i['untrusted']['injection_signals']]
        return {'records': stats['observations_total'], 'counted': {'records': len(items), 'complete': complete},
                'places': len({_place(i) for i in items}) if complete else None,
                'checked': sum(i['audit_status'] != 'NOT_CHECKED' for i in items),
                **{'with_' + word: sum(word not in what for _, what in lacks) for word in ('version', 'license', 'summary')},
                'suspect': sum(bool(i['untrusted']['injection_signals']) for i in items),
                'collections': [{'slot': slots[n], 'records': sizes[n], 'untrusted': foreign(name=(n, 64))} for n in sorted(k for k in sizes if k is not None)],
                'without_collection': sizes.get(None, 0), 'licenses': self._by_license(seen),
                'pending': {'total': len(pending), 'items': pending[:PENDING]}, 'several': self._several(items),
                'imports': self._imports(items, slots), 'projects': self._projects()}

    def _by_license(self, seen):
        """Records for each declared license and each colour: [slot 0, slot 1, slot 2, the others]. The text of a license is only in the full record."""
        token, made = self._licenses
        if token == seen['token']:
            return made
        rows = {}
        for i in seen['items']:
            text = None if 'license' in _lacks(i) else self.s.catalog.get_observation(i['id'])['item']['untrusted'].get('license')
            slot = seen['slots'].get(collection_of(i))
            rows.setdefault(text, [0] * (SLOTS + 1))[SLOTS if slot is None else slot] += 1
        none = rows.pop(None, None)
        order = sorted(rows, key=lambda t: (-sum(rows[t]), t))
        made = [{'kind': 'DECLARED', 'texts': 1, 'by_slot': rows[t], 'untrusted': foreign(license=(t, 64))} for t in order[:LICENSES]]
        if order[LICENSES:]:
            made.append({'kind': 'OTHERS', 'texts': len(order) - LICENSES, 'by_slot': [sum(n) for n in zip(*(rows[t] for t in order[LICENSES:]))], 'untrusted': foreign()})
        if none:
            made.append({'kind': 'NOT_DECLARED', 'texts': 0, 'by_slot': none, 'untrusted': foreign()})
        made = [{**m, 'records': sum(m['by_slot'])} for m in made]
        self._licenses = seen['token'], made
        return made

    def _several(self, items):
        """Places with more than one version, the last one that came in first, and the last two versions of each one."""
        by = {}
        for i in items:
            by.setdefault(_place(i), []).append(i)
        more = [group for group in by.values() if len(group) > 1]
        out = []
        for group in more[::-1][:SHOWN]:
            versions, last = self.s.library_service.versions(group[-1]['id'])['versions'], group[-1]['untrusted']
            out.append({'versions': len(versions), 'last': [{'id': v['id'], 'declared_ref': v['declared_ref']} for v in versions[-2:]], 'changed': versions[-1].get('changed', []),
                        'untrusted': foreign(name=(last.get('name'), 200), collection=(collection_of(group[-1]), 64))})
        return {'places': len(more), 'items': out}

    def _imports(self, items, slots):
        """The batches of the library, the last one first, and the collection that each one brought when it was only one."""
        brought = {}
        for i in items:
            brought.setdefault(i['provenance']['member'], set()).add(collection_of(i))
        batches, out = self.s.library_service.batches()['local_batches'], []
        for b in batches[::-1][:IMPORTS]:
            when, names = _BATCH.fullmatch(b['batch']), brought.get(b['batch'], set())
            name = next(iter(names)) if len(names) == 1 else None
            out.append({'records': b['rows'], 'at': '%s-%s-%sT%s:%s:%sZ' % when.groups() if when else None, 'slot': slots.get(name), 'untrusted': foreign(collection=(name, 64))})
        return {'total': len(batches), 'records': sum(b['rows'] for b in batches), 'items': out}

    def _projects(self):
        """How many there are and what was last done in the most recent ones. If their file cannot be read, the page still opens: count is null."""
        service = ProjectService(self.s.projects)
        try:
            got = service.list_projects()
            last = sorted(got['projects'], key=lambda p: p['updated_at'], reverse=True)[:SHOWN]
            recent = []
            for p in last:
                done = service.history(p['id'])['entries'][-1:]
                recent.append({'id': p['id'], 'candidates': p['candidate_count'], 'updated_at': p['updated_at'], 'action': done[0]['action'] if done else None,
                               'untrusted': foreign(name=(p['name'], 200))})
        except ServiceError:
            return {'count': None, 'store_exists': None, 'recent': []}
        return {'count': len(got['projects']), 'store_exists': got['store_exists'], 'recent': recent}
