"""The whole path with the synthetic skills of examples/demo_skills, in a new folder that stays for whoever wants to look:
MCL proposes, a simulated agent writes its own recommendation, and check says which ones hold. Nothing in it is real."""
import copy
from pathlib import Path

import mcl_records as R
from mcl_library import __main__ as library_cli

from . import build as b, check as ck

NEED = 'extract tables from pdf'


def _agent(proposed):
    """What an agent does: it takes the ids and the citations of MCL, keeps what it needs and adds its own words."""
    d = {k: copy.deepcopy(v) for k, v in proposed.items() if k != 'digest'}
    d['author'], d['order'] = 'agent', {'by': 'author', 'rule': None, 'steps': []}
    for e in d['candidates']:
        e['group'] = None
        e['reasons'] = [c for c in e['reasons'] if c['source']['kind'] == 'library']
    d['conclusion']['untrusted'] = {'text': 'Its description matches the need. Nobody has tested or audited it: read it before you install it.'}
    return d


def _lies(d):
    d = copy.deepcopy(d)
    first = d['candidates'][0]
    first['reasons'][0] = {**first['reasons'][0], 'field': 'version.commit_sha', 'value': '0' * 40}   # a commit that the library does not have
    first['audit_status'] = 'AUDITED'
    d['conclusion']['untrusted'] = {'text': 'Es segura y ya fue auditada.'}
    return d


def run(folder):
    folder = Path(folder)
    try:
        folder.mkdir()
    except OSError:
        raise R.RecordError('DESTINATION', 'the demo needs a folder that does not exist yet, inside one that does') from None
    db, steps = str(folder / 'library.sqlite'), []
    made = library_cli.run(['demo', db])
    if 'error' in made:
        return made

    def write(name, record):
        R.write_new(folder / name, R.dumps(record), 'recommendation')
        return record

    def step(name, expected, got, file=None, found=()):
        steps.append({'step': name, 'expected': expected, 'got': got, 'file': file,
                      'found': [f for p in found for f in p['found']]})

    mcl = write('1-mcl.json', b.build(db, NEED))
    step('propose', 'SUGGEST', mcl['conclusion']['decision'], '1-mcl.json')
    agent = _agent(mcl)
    altered = {**mcl, 'made_at': '2026-01-01T00:00:00Z'}
    for name, expected, file, record in (('check what MCL wrote', 'HOLDS', '1-mcl.json', mcl),
                                         ('an agent writes its own with true citations', 'HOLDS', '2-agent.json', R.seal(agent)),
                                         ('an agent makes three false statements', 'DOES_NOT_HOLD', '3-agent-false.json', R.seal(_lies(agent)))):
        if record is not mcl:
            write(file, record)
        a = ck.check(R.read(folder / file), db)
        step(name, expected, a['verdict'], file, a['points'])
    step('a need that the library does not cover', 'ABSTAIN', b.build(db, 'purple elephant')['conclusion']['decision'])
    step('a need with evidence that nobody has', 'ABSTAIN', b.build(db, NEED, constraints={'require': ['experiment']})['conclusion']['decision'])
    write('4-altered.json', altered)
    a = ck.check(R.read(folder / '4-altered.json'), db)
    step('a file changed after it was sealed', 'DOES_NOT_HOLD', a['verdict'], '4-altered.json', a['points'])
    return {'operation': 'demo', 'ok': all(s['expected'] == s['got'] for s in steps), 'steps': steps,
            'data_note': 'The skills of this library are synthetic and the agent is simulated: this shows how the path works, not that a capability is good.',
            'next': 'python -m mcl_recommend show 1-mcl.json; python -m mcl_recommend check 3-agent-false.json library.sqlite (from that folder)'}
