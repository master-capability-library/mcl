"""Looking for a capability, counting what was looked at, its exact card, its original text and what changed between two of its versions.

The search, its order and the filters by kind and by version are the engine's. The engine has no filter by collection or by license: books() applies those
two to the records that it looks at, and says how many they were (`looked`), so that nobody reads "none" where it means "none so far".
"""
import hashlib
import json
import os
import re
from pathlib import Path

from mcl_core import text as core_text
from mcl_core.ranking import name_key
from mcl_library import diff, manifests, skills_import as si
from mcl_library.exchange import ExchangeError
from mcl_services import fsguard, pathrules

from ..session import PAGE, SURVEY_MAX, collection_of, foreign
from ..wire import Refused

ORIGINS = ('sources', 'sources_old', 'sources_kinds')                            # beside the library: the folders that fixtures/library.py imported
TEXT_MAX = 128 * 1024
LINE_MAX = 3 * TEXT_MAX                                         # of the same text written as JSON, where a control character takes six signs
SKILL_MD, PACKAGE = si.SKILL_METHOD, 'local-package-sha256-v1'
_WORSE = ('NOT_HERE', 'OUTSIDE', 'UNREADABLE', 'TOO_LARGE', 'PACKAGE_CHANGED', 'CHANGED', 'NOT_UTF8')      # which reason is told when each folder gives one


def original(roots, path, digest):
    """(bytes, text, None) of the SKILL.md that an import saw, or (None, None, reason). `path` was written by somebody else.

    What is returned always has the digest that the library recorded: the bytes are read once, and those are the ones that are compared
    and decoded. So a file that somebody swaps in the middle gives CHANGED, and never another text."""
    try:
        parts = pathrules.check_relative_path(path)
    except pathrules.PathRefused:
        return None, None, 'OUTSIDE'
    reasons = {'NOT_HERE'}
    for root in roots:
        data, reason = _read(Path(root), parts)
        if data is not None and hashlib.sha256(data).hexdigest() != digest:
            reason = 'CHANGED'
        elif data is not None:
            try:
                return data, data.decode('utf-8-sig').replace('\r\n', '\n'), None
            except UnicodeDecodeError:
                reason = 'NOT_UTF8'
        reasons.add(reason)
    return None, None, max(reasons, key=_WORSE.index)


def told(roots, path, main, package):
    """(facts, None) of what the manifest that an import saw says, or ({}, reason). As original(): never of another file, nor of a folder where something changed."""
    try:
        parts = pathrules.check_relative_path(path)
    except pathrules.PathRefused:
        return {}, 'OUTSIDE'
    reasons = {'NOT_HERE'}
    for root in roots:
        data, reason = _read(Path(root), parts, si.MAX_SKILL_BYTES) if len(parts) > 1 else (None, 'NOT_HERE')
        if data is not None and hashlib.sha256(data).hexdigest() != main:
            reason = 'CHANGED'
        elif data is not None:
            try:                                                # it reads everything again, and the digests that it gives are of what it read
                entry, facts = manifests.look(Path(root) / parts[0], parts[0], tuple(parts[1:-1]), parts[-1])
                if (entry['skill_md_sha256'], entry['package_sha256']) == (main, package):
                    return facts, None
                reason = 'PACKAGE_CHANGED'
            except manifests.Left as e:
                reason = 'UNREADABLE' if e.reason.startswith('UNREADABLE') else 'PACKAGE_CHANGED'
            except OSError:
                reason = 'UNREADABLE'
        reasons.add(reason)
    return {}, max(reasons, key=_WORSE.index)


def _read(root, parts, most=TEXT_MAX):
    """(bytes, None) or (None, reason). Every folder on the way has to be a real one: no link or junction is followed."""
    try:
        at, found = root, fsguard.lstat_kind(root)[0]
        for name in parts:
            if found != 'dir':
                break
            at = at / name
            found = fsguard.lstat_kind(at)[0]
        else:
            real, top = os.path.realpath(at), os.path.realpath(root)
            if found == 'file' and real.startswith(top + os.sep):
                with open(at, 'rb') as f:
                    data = f.read(most + 1)
                return (data, None) if len(data) <= most else (None, 'TOO_LARGE')
        return None, 'NOT_HERE' if found in ('absent', 'dir') else 'OUTSIDE'
    except (fsguard.FsRefused, OSError):
        return None, 'UNREADABLE'


class Area:
    def __init__(self, session):
        self.s = session
        self._licenses = (None, {})                             # state of the library, {id: status}

    def _license(self, id):
        token = self.s.catalog.info()['dataset']['token']
        if self._licenses[0] != token:
            self._licenses = (token, {})
        known = self._licenses[1]
        if id not in known:
            known[id] = self.s.catalog.get_observation(id)['item']['classification']['license']['status']
        return known[id]

    def _has(self, kind):
        """The engine refuses a kind that the library does not have, and that is not a mistake of whoever asks: there are none."""
        return kind is None or kind in self.s.catalog.info()['filters']['kinds']

    def books(self, query=None, cursor=None, match='any', kind=None, version=None, collection=None, license=None):
        """What the engine gives, in its order: by words, or as the records came in. `collection` is '' for the ones without a collection."""
        if query is not None and not query.strip():
            query = None
        if not self._has(kind):
            return {'items': [], 'next_cursor': None, 'looked': 0, 'total': {'value': 0, 'at_least': False}, 'none': None}
        kinds = kind and [kind]

        def kept(i):
            return (collection is None or _name(i) == collection) and (license is None or (self._license(i['id']) == 'DECLARED') == (license == 'declared'))
        items, looked, first, more, sifted = [], 0, None, True, collection is not None or license is not None
        while more and len(items) < PAGE and looked < SURVEY_MAX:
            got = self.s.catalog.search(query, limit=PAGE, cursor=cursor, match=match if query else 'all', kinds=kinds, version=version, include_total=first is None)
            first = first or got
            looked += len(got['items'])
            items += [i for i in got['items'] if kept(i)]
            cursor, more = got['page']['next_cursor'], got['page']['has_more']
            if not sifted:
                break
        total, why = first['total'], first['diagnostics']
        return {'items': [self.s.book(i) for i in items], 'next_cursor': cursor if more else None, 'looked': looked,
                'total': {'value': total['value'], 'at_least': total['is_lower_bound']} if total['computed'] else None,
                'none': {'missing': why['terms_without_index_matches'], 'any': why['match_any_has_results'] is True} if why else None}

    def _kinds(self, query, match):
        """How many records of each kind a search has. The engine counts them all, not only the first ones."""
        out = []
        for kind in self.s.catalog.info()['filters']['kinds']:
            n = self.s.catalog.search(query, limit=1, match=match, kinds=[kind])['total']
            if n['value']:
                out.append({'kind': kind, 'records': n['value'], 'at_least': n['is_lower_bound']})
        return sorted(out, key=lambda k: si.KINDS.index(k['kind']) if k['kind'] in si.KINDS else len(si.KINDS))

    def facets(self, query=None, match='any', kind=None):
        """How many of the first SURVEY_MAX records of a search, or of its records of one kind, are in each collection and declare a version and a
        license. `kinds` is always of the whole search: it is what another kind would give."""
        if query is None or not query.strip():
            query, match = None, 'all'
        if query is None and kind is None:
            seen = self.s.survey()
            items, complete = seen['items'], seen['complete']
        else:
            items, cursor, more = [], None, self._has(kind)
            while more and len(items) < SURVEY_MAX:
                got = self.s.catalog.search(query, limit=PAGE, cursor=cursor, match=match, kinds=kind and [kind], include_total=False)
                items += got['items']
                cursor, more = got['page']['next_cursor'], got['page']['has_more']
            complete = not more
        slots, sizes, versions = self.s.survey()['slots'], {}, {'immutable': 0, 'not_pinned': 0, 'unknown': 0}
        for i in items:
            sizes[collection_of(i)] = sizes.get(collection_of(i), 0) + 1
            versions[{'IMMUTABLE_COMMIT_DECLARED': 'immutable', 'REF_DECLARED_NOT_PINNED': 'not_pinned'}.get(i['version']['status'], 'unknown')] += 1
        declared = sum(self._license(i['id']) == 'DECLARED' for i in items)
        return {'looked': len(items), 'complete': complete, 'kinds': self._kinds(query, match), 'without_collection': sizes.get(None, 0),
                'collections': [{'slot': slots.get(n), 'records': sizes[n], 'untrusted': foreign(name=(n, 64))} for n in sorted(k for k in sizes if k is not None)],
                'version': versions, 'license': {'declared': declared, 'missing': len(items) - declared}, 'checked': sum(i['audit_status'] != 'NOT_CHECKED' for i in items)}

    def card(self, id):
        """One capability in one exact version, and what is near it: other versions of its place and other places with its name."""
        item = self.s.catalog.get_observation(id)['item']
        history, seen = self.s.library_service.versions(item['id']), self.s.survey()
        theirs, when = item['untrusted'], str(item['classification']['consulted_at'])
        versions = [{'id': v['id'], 'declared_ref': v['declared_ref'], 'package_sha256': v['package_sha256'], 'imported_at': v['imported_at'],
                     'changed': v.get('changed', []), 'this': v['id'] == item['id']} for v in history['versions']]
        here, key = {v['id'] for v in versions}, name_key(theirs['name'])
        book = self.s.book(item)
        declares, facts, reason = self._declares(item)
        said = foreign_facts(facts)
        brings, part_of = self._inside(item, seen['items'])
        return {**book, 'version': item['version'], 'hashes': item['hashes']['items'],
                'evidence': {k: item['evidence'][k] for k in ('scheme', 'level')}, 'license': {**item['classification']['license'], 'verified': False},
                'uncertainty': item['uncertainty'], 'imported_at': when if re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', when) else None,
                'batch': core_text.token(item['provenance']['member']), 'sent': item['provenance']['member'].startswith('exchange-'),      # a card of another library: its file did not come
                'declared_signals': item['risk']['declared_signal_count'], 'versions': versions,
                'same_name': [self.s.book(i) for i in seen['items'] if i['id'] not in here and key and name_key(i['untrusted']['name']) == key],
                'same_name_complete': seen['complete'], 'declares': declares, 'facts': {'available': reason is None, 'reason': reason},
                'brings': [self.s.book(i) for i in brings], 'part_of': part_of and self.s.book(part_of),
                'body': {'available': False, 'reason': 'NOT_STORED'},       # the library keeps the digest of SKILL.md, not its text: see text()
                'untrusted': {**theirs, 'collection': book['untrusted'].get('collection'), 'facts': said['facts'],
                              'injection_signals': sorted({*theirs['injection_signals'], *said['injection_signals']})}}

    def _origins(self):
        return [self.s.library.parent / name for name in ORIGINS]

    def _declares(self, item):
        """(codes, facts, reason): what the library keeps of a manifest, None when it was not read here; the texts behind it, or why they are not told."""
        digests, theirs = {h['method']: h['digest'] for h in item['hashes']['items']}, item['untrusted']
        if item['kind'] == 'skill':
            data, text, reason = original(self._origins(), theirs.get('path'), digests[SKILL_MD]) if SKILL_MD in digests else (None, None, 'NO_DIGEST')
            meta = si.parse_frontmatter(text)[0] if text else {}
            return [], {k: [si.clean(shown(meta[name]), manifests.LONGEST)] for k, name, shown in (('works_with', 'compatibility', manifests.without_keys), ('tools', 'allowed-tools', manifests.tools_told)) if meta.get(name)}, reason
        looked = theirs.get('inspection') or []
        declares = [c for c in manifests.DECLARES if 'declares:' + c in looked] if any(str(x).startswith('static_scan:') for x in looked) else None
        if not {si.MANIFEST_METHOD, PACKAGE} <= set(digests):
            return declares, {}, 'NO_DIGEST'
        return declares, *told(self._origins(), theirs.get('path'), digests[si.MANIFEST_METHOD], digests[PACKAGE])

    @staticmethod
    def _inside(item, items):
        """(what a plugin has in its folder, the plugin that has this in its folder), of the records of `items`, which are in the order in which they came in.

        The library does not keep what files a package has: it is told by the place where each one was found. Of the versions of one place, a plugin has
        the last one that was there when it was imported. A record that came in a file of somebody else says a place that nobody saw, and is left out."""
        place = lambda i: (i['untrusted'].get('path') or '').lower()
        seen = [i for i in items if i['provenance']['member'].startswith('local-')]
        at = {i['id']: n for n, i in enumerate(seen)}

        def brings(plugin):
            folder, last = place(plugin).removesuffix(manifests.PLUGIN), {}
            for i in seen:
                if i['id'] != plugin['id'] and place(i).startswith(folder) and place(i) != place(plugin) and (at[i['id']] < at[plugin['id']] or i['provenance']['member'] == plugin['provenance']['member']):
                    last[place(i)] = i
            return list(last.values())
        if item['id'] not in at:                                # after the first SURVEY_MAX, or not seen here
            return [], None
        around = [p for p in seen if p['kind'] == 'plugin' and p['id'] != item['id'] and place(item).startswith(place(p).removesuffix(manifests.PLUGIN))]
        around = [p for p in around if any(i['id'] == item['id'] for i in brings(p))]
        return brings(item) if item['kind'] == 'plugin' else [], max(around, key=lambda p: (len(place(p)), at[p['id']]), default=None)

    def text(self, id):
        """The original SKILL.md of a skill, only if it is still in the folders that this session imported and is, byte by byte, the one that was seen."""
        item = self.s.catalog.get_observation(id)['item']
        if item['kind'] != 'skill':
            return {'available': False, 'reason': 'NOT_A_SKILL'}
        digest = next((h['digest'] for h in item['hashes']['items'] if h['method'] == SKILL_MD), None)
        if digest is None:
            return {'available': False, 'reason': 'NO_DIGEST'}
        data, text, reason = original(self._origins(), item['untrusted'].get('path'), digest)
        if not reason and len(json.dumps(text, ensure_ascii=False).encode('utf-8')) > LINE_MAX:
            reason = 'TOO_LARGE'
        if reason:
            return {'available': False, 'reason': reason}
        return {'available': True, 'sha256': digest, 'bytes': len(data),      # as it is: cleaning it would take off its lines. The page marks what cannot be seen
                'untrusted': {'trust': core_text.TRUST, 'truncated': [], 'injection_signals': core_text.signals(text), 'text': text}}

    def change(self, older, newer):
        """What changed between two versions of one place, as MCL compares them. Two places are never compared as versions."""
        try:
            d = diff.diff(self.s.library, older, newer)
        except ExchangeError:
            raise Refused('NOT_ONE_PLACE', 'those are not two versions of one place') from None
        return {'changed': d['changed'], 'skill_md_changed': d['content']['skill_md_changed'],
                'untrusted': {k: v for k, v in d['untrusted'].items() if k in ('trust', 'truncated', 'injection_signals', 'description_changes', 'description_changes_exact')}}


def foreign_facts(facts):
    """The texts of a manifest as the block `untrusted` has them, with what the engine sees in them."""
    out = core_text.Untrusted()
    for key, texts in facts.items():
        out.texts(key, texts, manifests.LONGEST, manifests.MOST)
    done = out.build()
    return {'facts': {k: done[k] for k in facts}, 'injection_signals': done['injection_signals']}


def _name(item):
    """The name of its collection as the window has it, or ''."""
    return foreign(name=(collection_of(item), 64)).get('name') or ''
