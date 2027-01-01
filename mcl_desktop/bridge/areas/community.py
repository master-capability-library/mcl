"""The table between whoever contributes and whoever takes care of the library: prepare a file, read one that arrived, decide piece by piece,
bring in what was accepted and take it out again.

The work is of mcl_community.flow and of the importer of mcl_library, used here as their own commands do. What this module adds is short: an
id for each file (a path never goes in nor out), what a person decided and the log. MCL keeps no decisions: these last as long as this process.
A decision is about one piece of one file in front of one library: `seen` is the digest of the three, and if any of them is another, the
decision does not count. It gives no permission; bringing in is another question, with its own plan.
"""
import hashlib
import os
import socket
import tempfile
from pathlib import Path

import mcl_records as R
from mcl_community import CommunityError, flow, privacy
from mcl_core.text import visible
from mcl_library import __main__ as library_command, skills_import as si

from .. import wire
from ..session import foreign

LEFT_OUT = {'the files of each capability': 'FILES', 'the hour of each import': 'HOUR', 'the import batch and what it rejected': 'BATCH',
            'the experience store': 'EXPERIENCE', 'any other capability or record': 'OTHERS'}
YOURS_MAX, LOG_MAX = 4, 100                                     # versions of ours that are shown next to a piece; what is told of the log


def _asked(call, *args, **kw):
    """A function of mcl_community; its refusal has a fixed code and never repeats a text of the file."""
    try:
        return call(*args, **kw)
    except CommunityError as e:
        raise wire.Refused(e.code, str(e)) from None


def _license(declared):
    """The same rule that stops an export, or None. receive() does not say it, and whoever decides has to know it."""
    return None if declared is None else next((f['rule'] for f in flow._license_findings(declared, '')), None)


def _session_names():
    """The login and the machine, that mcl_community takes from variables that the host does not pass on. They are only searched."""
    try:
        return {'USERNAME': os.getlogin(), 'COMPUTERNAME': socket.gethostname()}
    except OSError:
        return {}


def _would_add(item):
    return item['in_your_library']['importer'].startswith('would add')


class Area:
    def __init__(self, session):
        self.s, self.files, self.log, self.brought = session, {}, [], {}
        self.written = session.place('contributions')
        for path in session.world('community'):
            self.receive(path)

    def receive(self, path, mine=False):
        """A file on the table. Only our code gives a path."""
        name = 'file-%d' % (len(self.files) + 1)
        self.files[name] = {'path': Path(path), 'mine': mine}
        return name

    def _file(self, file):
        if file not in self.files:
            raise wire.Refused('NO_SUCH_FILE', 'there is no such file on the table', field='file')
        return self.files[file]

    def _open(self, file):
        """What receive() reads in the file now, against the library now, with the author that only verify() tells."""
        path = self._file(file)['path']
        seen, author = _asked(flow.receive, path, self.s.library), _asked(flow.verify, path)['author']
        return {**seen, 'texts': {'file': (path.name, 120), 'author': (author and author['untrusted']['name'], 200)}}

    # --- whoever contributes ---

    def _choice(self, ids, author, keep):
        """The arguments of prepare() and export(). The names that must not leave are used to search and are not kept."""
        env = {**_session_names(), **os.environ, privacy.NAMES_VARIABLE: (keep or '').replace(',', ';')}
        return (self.s.library, ids), {'author': (author or '').strip() or None, 'env': env}

    def prepare(self, ids, author=None, keep=None):
        args, how = self._choice(ids, author, keep)
        seen = _asked(flow.prepare, *args, **how)
        leaves, findings = seen['would_leave'], []
        for f in seen['blocking'] + seen['notices']:
            piece, _, field = f['where'].partition(', ')
            number = piece.startswith('item ') and int(piece[5:])
            findings.append({'stops': f['level'] == flow.BLOCK, 'rule': f['rule'], 'piece': number or None, 'field': field if number else piece})
        return {'ready': seen['status'] == 'READY', 'plan_sha256': seen['plan_sha256'], 'package': seen['package'],
                'pieces': [self._piece(i) for i in leaves['items']], 'author': leaves['author'] if isinstance(leaves['author'], dict) else None,
                'findings': findings, 'left_out': [LEFT_OUT[x['what']] for x in seen['left_out']], 'names_searched': len(privacy.private_names(how['env'])[0])}

    def write(self, ids, plan, author=None, keep=None):
        args, how = self._choice(ids, author, keep)
        path = self.written / ('aporte-%d.zip' % (sum(f['mine'] for f in self.files.values()) + 1))
        done = _asked(flow.export, *args, path, plan, **how)
        file = self.receive(path, mine=True)
        self._note('written', file, done['package']['sha256'])
        return {'file': file, 'name': path.name, **done['package'], 'pieces': len(ids)}

    # --- whoever takes care of the library ---

    @staticmethod
    def _piece(item):
        """One card, as flow shows it. `untrusted` has null in what must not leave: without its path, nobody knows of what kind it is."""
        return {**{k: item[k] for k in ('number', 'package_sha256', 'skill_md_sha256', 'declared_version', 'signals', 'imported_on')}, 'id': item['observation_id'],
                'kind': si.kind_of(item['untrusted']['path'] or ''), 'how': item['provenance']['how'], 'license_rule': _license(item['untrusted']['license']), 'not_shown': item.get('not_shown', []), 'untrusted': item['untrusted']}

    @staticmethod
    def _ties(seen, item):
        return {'package': seen['package']['sha256'], 'plan': seen['import_plan_sha256'], 'piece': item['observation_id'], 'version': item['package_sha256'],
                'library': R.digest(item['in_your_library'])}

    def _decided(self, file, seen, item):
        """The last decision about this piece of this file, and whether it still counts."""
        last = next((d for d in reversed(self.log) if d['file'] == file and d.get('piece') == item['observation_id']), None)
        if last is None:
            return None
        now, then = self._ties(seen, item), last['ties']
        changed = {k for k in now if now[k] != then[k]}
        if changed == {'library'} and self._in_library(file):   # it was this file that changed the library, as decided
            changed = set()
        return {**self._told(last), 'expired': 'FILE_CHANGED' if changed - {'library'} else 'LIBRARY_CHANGED' if changed else None}

    def _gate(self, file, seen):
        """The importer takes a whole file: what would come in has to be accepted, all of it. -> why it cannot, or None."""
        come = [i for i in seen['items'] if _would_add(i)]
        decided = [self._decided(file, seen, i) for i in come]
        return next((code for code, wrong in (('LIBRARY_REFUSES', not seen['library_accepts_imports']), ('NOTHING_NEW', not come), ('NOT_DECIDED', None in decided),
            ('NOT_ACCEPTED', any(d and d['what'] != 'accept' for d in decided)), ('DECISION_EXPIRED', any(d and d['expired'] for d in decided))) if wrong), None)

    def _in_library(self, file):
        """The import that this file made, if it is still there."""
        mine = self.brought.get(file)
        return mine if mine and any(b['batch'] == mine['batch'] for b in self.s.library_service.batches()['local_batches']) else None

    def table(self):
        out = []
        for name, f in self.files.items():
            data = f['path'].read_bytes()
            entry = {'id': name, 'mine': f['mine'], 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(), 'problem': None, 'pieces': [], 'brought': False,
                     'untrusted': foreign(file=(f['path'].name, 120))}
            try:
                seen = self._open(name)
                decided = [self._decided(name, seen, i) for i in seen['items']]
                entry.update(brought=self._in_library(name) is not None, untrusted=foreign(**seen['texts']),
                             pieces=[{'state': i['in_your_library']['state'], 'decided': d and not d['expired'] and d['what'] or None, 'untrusted': foreign(name=(i['untrusted']['name'], 200))}
                                     for i, d in zip(seen['items'], decided)])
            except wire.Refused as e:                           # a file that is not in order stays on the table, and says why
                entry['problem'] = e.code
            out.append(entry)
        return {'files': out, 'log': [self._told(e) for e in self.log[:-LOG_MAX - 1:-1]], 'log_total': len(self.log)}

    def look(self, file):
        seen = self._open(file)
        return {'id': file, 'mine': self.files[file]['mine'], **seen['package'], 'records': len(seen['records']), 'pieces': [self._read(file, seen, i) for i in seen['items']],
                'waits_for': self._gate(file, seen), 'brought': self._in_library(file), 'untrusted': foreign(**seen['texts'])}

    def _read(self, file, seen, item):
        here = item['in_your_library']
        ours = here.get('yours') or ([item['observation_id']] if here['state'] != 'NEW' else [])
        return {**self._piece(item), 'state': here['state'], 'reason': here.get('reason'), 'differs': here.get('differs', []), 'enters': _would_add(item),
                'yours': [self._ours(i) for i in ours[-YOURS_MAX:]], 'yours_total': len(ours), 'seen': R.digest(self._ties(seen, item)), 'decision': self._decided(file, seen, item)}

    def _ours(self, id):
        item = self.s.catalog.get_observation(id)['item']
        theirs = item['untrusted']
        return {'id': item['id'], 'declared_version': item['version']['declared_ref'],
                'package_sha256': next((h['digest'] for h in item['hashes']['items'] if h['method'] == R.PACKAGE), None),
                'untrusted': foreign(name=(theirs.get('name'), 200), summary=(theirs.get('summary'), 2000), license=(theirs.get('license'), 200))}

    def decide(self, file, piece, seen, choice, who, reason):
        who, reason = visible(who), visible(reason)
        for text, field in ((who, 'who'), (reason, 'reason')):
            if not text:
                raise wire.Refused(field.upper() + '_MISSING', 'a decision says who made it and why', field=field)
        got = self._open(file)
        item = next((i for i in got['items'] if i['observation_id'] == piece), None)
        if item is None or R.digest(self._ties(got, item)) != seen:
            raise wire.Refused('NOT_WHAT_WAS_SEEN', 'the file, the piece or the library is not the one that was read; look again', True)
        self._note(choice, file, got['package']['sha256'], piece=piece, ties=self._ties(got, item), version=item['declared_version'],
                   texts={'name': (item['untrusted']['name'], 200), 'who': (who, 80), 'reason': (reason, 600)})
        return self.look(file)

    # --- bringing in, and the way back ---

    def _import(self, file, plan=None):
        """The importer of mcl_library over the checked content of the file, in a folder of its own that is removed. Without `plan` it only tells."""
        seen = self._open(file)
        why = self._gate(file, seen)
        if why:
            raise wire.Refused(why, 'what would come in has to be new and accepted, all of it')
        if plan is not None and plan != seen['import_plan_sha256']:
            raise wire.Refused('PLAN_SHA_MISMATCH', 'what would come in is not what was reviewed; look at it again', True)
        with tempfile.TemporaryDirectory(dir=self.s.folder) as tmp:
            _asked(flow.unpack, self.files[file]['path'], Path(tmp) / 'open')
            order = ['import-exchange', str(Path(tmp) / 'open' / 'exchange'), '--library', str(self.s.library)]
            done = library_command.run(order + (['--apply', '--plan-sha', plan] if plan else []))
        if 'error' in done:
            raise wire.Refused(done['error'].get('reason') or done['error']['code'], 'the importer of MCL refused')
        if not plan and done['plan_sha256'] != seen['import_plan_sha256']:
            raise wire.Refused('PLAN_SHA_MISMATCH', 'the importer reads something else in this file', True)
        return seen, done

    def entry(self, file):
        seen, plan = self._import(file)
        return {'plan_sha256': plan['plan_sha256'], 'records_now': self.s.catalog.stats()['stats']['observations_total'],
                'pieces': [{'id': i['observation_id'], 'enters': _would_add(i), 'declared_version': i['declared_version'], 'untrusted': foreign(name=(i['untrusted']['name'], 200))}
                           for i in seen['items']]}

    def bring(self, file, plan):
        self.s.changed()                                        # the catalogue is closed first: nobody reads the library while it is written
        seen, done = self._import(file, plan)
        self.s.changed()
        self.brought[file] = {'batch': done['batch'], 'records': done['inserted']}
        self._note('brought', file, seen['package']['sha256'], records=done['inserted'])
        return self.look(file)

    def withdraw(self, file, batch):
        """remove-batch, only for an import that this table made."""
        f, mine = self._file(file), self._in_library(file)
        if mine is None or mine['batch'] != batch:
            raise wire.Refused('NOT_BROUGHT', 'this file has nothing in the library', field='batch')
        self.s.changed()
        done = self.s.library_service.remove_batch(batch, confirm=True)
        self.s.changed()
        del self.brought[file]
        self._note('withdrawn', file, hashlib.sha256(f['path'].read_bytes()).hexdigest(), records=done['removed'])
        return {**self.look(file), 'text_cleared': done['text_cleared']}

    # --- the log ---

    def _note(self, what, file, sha256, texts=None, **more):
        self.log.append({'what': what, 'at': R.now(), 'file': file, 'file_sha256': sha256, 'untrusted': foreign(file=(self.files[file]['path'].name, 120), **(texts or {})), **more})

    @staticmethod
    def _told(entry):
        ties = entry.get('ties')
        return {**{k: v for k, v in entry.items() if k != 'ties'}, 'version_sha256': ties and ties['version']}

