"""What changed between two versions of ONE place (original_key) of the local snapshot (R13). Read-only.

A version is what an import saw at a place: hashes of its files, the frontmatter fields and the static signals. MCL does
not keep the files, so the report names the kind of change and compares the texts it has; it cannot show lines of code.
Names, descriptions and licenses were written by third parties: they are returned only inside ``untrusted``, through the
same cleaning as the engine (mcl_core/text.py). A change is not an improvement and nothing here is a recommendation.
"""
import difflib, json, sqlite3

from mcl_core import text

from . import diagnosis as dg
from . import quiet
from . import skills_import as si
from .exchange import ExchangeError

LOCAL_ID = 'mcl:obs:local:'
MAX_WORK = 90_000   # words x words compared one by one; above it the middle is given as one block (difflib is cubic at worst)
NOTE = ('A change is not an improvement; signals of one version do not carry over to another. MCL keeps hashes of the '
        'files, not the files: to see lines, compare the folders you imported.')
_FIELDS = ('source_id', 'imported_at', 'declared_ref', 'license', 'risk', 'name', 'description', 'package_sha256',
           'skill_md_sha256', 'batch', 'inspection')


def _open(library):
    problem = dg._path_problem(library)
    if problem:
        raise ExchangeError('the library cannot be read: ' + dg.HELP[problem])
    try:
        c = quiet.reader(library)
    except quiet.QuietError as e:
        raise ExchangeError(f'the library cannot be read without writing next to it: {e}') from None
    try:
        if not {'observations', 'source_files', 'hashes'} <= dg._tables(c):
            raise ExchangeError('this file is not an MCL library')
        return c
    except sqlite3.DatabaseError as e:
        c.close()
        if quiet.is_interrupted_write(e):
            raise ExchangeError(quiet.INTERRUPTED) from None
        raise ExchangeError('this file is not a readable MCL library') from None
    except BaseException:
        c.close()
        raise


def _place(c, observation_id):
    if not observation_id.startswith(LOCAL_ID):
        raise ExchangeError('only capabilities of the local snapshot have versions here (ids that start with ' + LOCAL_ID + ')')
    r = c.execute("SELECT original_key FROM observations WHERE snapshot='local' AND source_id=?",
                  (observation_id[len(LOCAL_ID):],)).fetchone()
    if not r:
        raise ExchangeError('observation not found in the local snapshot')
    return r[0]


def _history(c, key):
    rows = c.execute(
        "SELECT o.source_id, o.consulted_at, o.declared_ref, o.license, o.risk_json, o.name, o.summary,"
        "(SELECT digest FROM hashes WHERE observation_id=o.id AND method='local-package-sha256-v1'),"
        "(SELECT digest FROM hashes WHERE observation_id=o.id AND method IN ('local-skill-md-sha256','local-manifest-sha256')), f.member, o.inspection "
        "FROM observations o JOIN source_files f ON f.id=o.file_id WHERE o.snapshot='local' AND o.original_key=? ORDER BY o.id", (key,))
    return [dict(zip(_FIELDS, r), number=n, id=LOCAL_ID + r[0]) for n, r in enumerate(rows, 1)]


def _choose(c, first, second):
    """(key, all versions of the place, from, to) of what was asked, or ExchangeError."""
    if second is not None:
        if not (first.startswith('mcl:obs:') and second.startswith('mcl:obs:')):
            raise ExchangeError('to compare two versions give two observation ids (mcl:obs:local:...)')
        if first == second:
            raise ExchangeError('both ids name the same version')
        key = _place(c, first)
        if _place(c, second) != key:
            raise ExchangeError('the two ids belong to different places; MCL never merges places by name or content')
        versions = _history(c, key)
        by_id = {v['id']: v for v in versions}
        return key, versions, by_id[first], by_id[second]
    named = first.startswith('mcl:obs:')
    key = _place(c, first) if named else first
    versions = _history(c, key)
    if not versions:
        raise ExchangeError('no version with that key in the local snapshot')
    at = next(i for i, v in enumerate(versions) if v['id'] == first) if named else len(versions) - 1
    if at == 0:
        raise ExchangeError('only one version is known at that place' if len(versions) == 1 else
                            'that is the first version known at that place; there is nothing before it')
    return key, versions, versions[at - 1], versions[at]


def word_changes(a, b):
    """([{'op': 'same'|'removed'|'added', 'text'}], exact). ``exact`` is False when the texts were too long to compare
    word by word and everything between their common start and end is given as one block."""
    x, y = a.split(), b.split()
    head = 0
    while head < min(len(x), len(y)) and x[head] == y[head]:
        head += 1
    tail = 0
    while tail < min(len(x), len(y)) - head and x[-1 - tail] == y[-1 - tail]:
        tail += 1
    mx, my = x[head:len(x) - tail], y[head:len(y) - tail]
    exact = len(mx) * len(my) <= MAX_WORK
    if mx and my and exact:
        blocks = difflib.SequenceMatcher(None, mx, my, autojunk=False).get_opcodes()
    else:
        blocks = [('replace', 0, len(mx), 0, len(my))]
    out = [('same', x[:head])]
    for op, i, j, k, m in blocks:
        out += [('same', mx[i:j])] if op == 'equal' else [('removed', mx[i:j]), ('added', my[k:m])]
    out.append(('same', x[len(x) - tail:]))
    return [{'op': op, 'text': ' '.join(words)} for op, words in out if words], exact


def _signals(raw):
    """Signals as tokens; anything else in the column was not written by an import and is only counted."""
    try:
        values = json.loads(raw or '[]')
    except ValueError:
        values = [None]
    values = values if isinstance(values, list) else [None]
    good = {v for v in values if isinstance(v, str) and text.token(v)}
    return good, sum(1 for v in values if v not in good)


def _rules(raw):
    """How it was looked at. What the manifest of another kind declares is in the same field, and it is of the version and not of the rules."""
    try:
        values = json.loads(raw or '[]')
    except ValueError:
        return raw
    return [v for v in values if not str(v).startswith('declares:')] if isinstance(values, list) else values


def diff(library, first, second=None):
    """Compare two versions given by id, or the last change of a key, or the change that led to one id."""
    c = _open(library)
    try:
        key, versions, old, new = _choose(c, first, second)
    finally:
        c.close()
    u = text.Untrusted().text('original_key', key, 600)
    ref = {side: u.token('declared_ref_' + side, v['declared_ref'] or None) for side, v in (('from', old), ('to', new))}
    (sig_old, odd_old), (sig_new, odd_new) = _signals(old['risk']), _signals(new['risk'])
    changed = [label for label, field in (('content', 'package_sha256'), ('declared_ref', 'declared_ref'), ('license', 'license'),
                                          ('signals', 'risk'), ('name', 'name'), ('description', 'description')) if old[field] != new[field]]
    for field, limit in (('name', si.MAX_NAME), ('license', 200), ('description', si.MAX_SUMMARY)):
        u.text(field + '_from', old[field], limit).text(field + '_to', new[field], limit)
    untrusted = u.build()
    if 'description' in changed:
        untrusted['description_changes'], untrusted['description_changes_exact'] = word_changes(untrusted['description_from'],
                                                                                                 untrusted['description_to'])
    out = {side: {'id': v['id'], 'number': v['number'], 'imported_at': v['imported_at'], 'batch': v['batch']}
           for side, v in (('from', old), ('to', new))}
    out.update({'versions_known': len(versions), 'changed': changed,
                'content': {'package_sha256': {'from': old['package_sha256'], 'to': new['package_sha256']},
                            'skill_md_changed': old['skill_md_sha256'] != new['skill_md_sha256']},
                'declared_ref': ref,
                'signals': {'added': sorted(sig_new - sig_old), 'removed': sorted(sig_old - sig_new), 'kept': sorted(sig_old & sig_new)},
                'untrusted': untrusted, 'note': NOTE})
    if _rules(old['inspection']) != _rules(new['inspection']):  # scanned with other rules, or declared by an exchange
        out['signals']['rules_differ'] = True
    if odd_old or odd_new:
        out['signals']['not_readable'] = {'from': odd_old, 'to': odd_new}
    return out
