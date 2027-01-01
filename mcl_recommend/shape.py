"""The shape of a recommendation, whoever wrote it. Strict: an unknown key, a missing one or a free text outside
`untrusted` is a problem. Problems name a place made of known keys and positions, never text of the record."""
import re

import mcl_records as R
from mcl_core import ids, text
from mcl_core.errors import InvalidArgument

from . import FORMAT, build as b, evidence as ev

AUTHORS = ('agent', 'tool', 'user')
AUTHOR_TEXT_MAX = 1000
_CODE, _HEX64, _TOKEN16 = re.compile('[A-Z][A-Z0-9_]{0,63}'), re.compile('[0-9a-f]{64}'), re.compile('[0-9a-f]{16}')
CONSTRAINTS = ('TEXT_SIGNALS', 'LICENSE_DECLARED', 'VERSION_IDENTIFIED', 'NO_RISK_SIGNALS', 'KINDS', 'DOMAINS', 'SNAPSHOTS') + \
    tuple('REQUIRES_' + k.upper() for k in b.REQUIRE)
BECAUSE = ('NOTHING_FOUND', 'ALL_LEFT_OUT', 'ONLY_EVIDENCE_AGAINST', 'AUTHOR_DECISION', 'SEVERAL_TIED', 'NOT_ALL_THE_WORDS',
           *b.EVIDENCE_SAYS.values())
RESULTS = ('helped', 'partial', 'not_helped', 'unknown')
FIELDS = (*b.LIBRARY_FIELDS, 'place.newer_versions', 'untrusted.injection_signals', 'kinds', 'domains', 'snapshots', *b.REQUIRE,
          'exact_name', 'terms_matched', 'words_in_name', *ev.EXPERIMENT_FIELDS, 'as_baseline.verdict', 'as_baseline.data', 'as_baseline.origin', *(f'points.{p}.state' for p in ev.POINTS),
          *(f'{part}.{r}' for part in ('demonstrated', 'declared') for r in RESULTS))       # closed: the name of a field is not a place to write


def _is(kind):
    return lambda v: isinstance(v, kind) and not (kind is int and isinstance(v, bool))


def _whole(low, high=10**9):
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high


def _among(*values):
    return lambda v: isinstance(v, str) and v in values


def _like(rx):
    return lambda v: isinstance(v, str) and rx.fullmatch(v) is not None


def _maybe(f):
    return lambda v: v is None or f(v)


def _free(most):
    """Text that is shown to somebody: already clean, so that nothing invisible travels in it."""
    return lambda v: isinstance(v, str) and len(v) <= most and text.visible(v) == v


def _observation(v):
    try:
        return isinstance(v, str) and ids.parse(v)[0] == 'obs'
    except InvalidArgument:
        return False


def _value(v):
    """The value of a citation: a number, a truth value, nothing, a hash or a code. A sentence does not fit here."""
    if isinstance(v, list):
        return len(v) <= 20 and all(_among(*b.SIGNALS)(x) for x in v)
    return v is None or isinstance(v, bool) or _whole(0)(v) or isinstance(v, str) and (text.token(v) is not None or _observation(v))


class Many(list):
    """[shape of each element, most elements]"""


_SOURCE = {'library': {'kind': _is(str), 'row_sha256': _like(_HEX64)}, 'search': {'kind': _is(str), 'query': _whole(0, 9)},
           'record': {'kind': _is(str), 'format': _among(*ev.KINDS), 'digest': _like(_HEX64)},
           'experience': {'kind': _is(str), 'digest': _like(_HEX64)}, 'evidence_given': {'kind': _is(str)}}


def _source(v):
    s = _SOURCE.get(v.get('kind')) if isinstance(v, dict) and isinstance(v.get('kind'), str) else None
    return s is not None and set(v) == set(s) and all(f(v[k]) for k, f in s.items())


_COUNTS = {'demonstrated': lambda v: _tally(v), 'declared': lambda v: _tally(v), 'other_version_events': _whole(0), 'version_unknown_events': _whole(0)}


def _tally(v):
    return isinstance(v, dict) and all(k in RESULTS and _whole(1)(n) for k, n in v.items())


_CITE = {'source': _source, 'field': _among(*FIELDS), 'value': _value}
_SIGNALS = Many([_among(*b.SIGNALS), 20])
_NOT_COUNTED = Many([{'format': _among(*ev.KINDS), 'digest': _like(_HEX64), 'why': _among(*ev.WHY_NOT.values())}, ev.MAX_RECORDS])
_CATALOG_TEXT = {'trust': _among(text.TRUST), 'truncated': Many([_among('name', 'summary'), 2]), '?name': _free(b.NAME_MAX)}
_STATE = {'contract': _like(text.TOKEN), 'dataset_token': _like(_TOKEN16), 'schema_version': _whole(1)}
_WORDS = Many([_free(b.QUERY_MAX_CHARS), 16])
SHAPE = {
    'format': _among(FORMAT), 'author': _among(*AUTHORS),
    'made_at': _maybe(b.is_time), 'library': _STATE,
    'need': {'searched': _is(bool), 'signals': _SIGNALS, 'untrusted': {'text': _free(b.NEED_MAX)}},
    'constraints': lambda v: _constraints(v),
    'other_conditions': {'count': _whole(0, b.CONDITIONS_MAX), 'untrusted': {'texts': Many([_free(200), b.CONDITIONS_MAX])}},
    'searches': Many([{'from': _among('need', 'reformulation'), 'words': _whole(1, 16), 'total': _whole(0), 'total_is_lower_bound': _is(bool),
                       'looked_at': _whole(0, 50), 'untrusted': {'text': _free(b.NEED_MAX), 'words': _WORDS, 'ignored': _WORDS,
                                                                 'in_no_capability': _WORDS, 'suggestion': _maybe(_free(b.QUERY_MAX_CHARS))}},
                      1 + b.REFORMULATIONS_MAX]),
    'order': lambda v: v in ({'by': 'rule', 'rule': b.ORDER, 'steps': list(b.ORDER_STEPS)}, {'by': 'author', 'rule': None, 'steps': []}),
    'counts': {'looked_at': _whole(0), 'candidates': _whole(0), 'left_out': _whole(0)},
    'candidates': Many([{'group': _maybe(_whole(1)), 'subject': ev.is_subject, 'evidence': _among('SUPPORTED', 'MIXED', 'NONE', 'AGAINST'),
                         'reasons': Many([_CITE, 200]), 'cautions': Many([_CITE, 200]), 'noted': Many([_CITE, 500]), 'unknowns': Many([_like(_CODE), 50]),
                         'not_counted': _NOT_COUNTED, 'experience': _maybe(lambda v: isinstance(v, dict) and set(v) == set(_COUNTS) and
                                                                           all(f(v[k]) for k, f in _COUNTS.items())),
                         'audit_status': _like(_CODE), 'text_signals': _SIGNALS,
                         'untrusted': {**_CATALOG_TEXT, '?summary': _free(b.SUMMARY_MAX), '?text': _free(AUTHOR_TEXT_MAX)}}, b.SHOWN_MAX]),
    'left_out': Many([{'subject': ev.is_subject, 'because': Many([{'constraint': _among(*CONSTRAINTS), **_CITE}, 20]), 'not_counted': _NOT_COUNTED,
                       'audit_status': _like(_CODE), 'text_signals': _SIGNALS, 'untrusted': _CATALOG_TEXT}, b.SHOWN_MAX]),
    'evidence_given': Many([{'format': _among(*ev.KINDS), 'digest': _like(_HEX64), 'declared_by': _among('user', 'agent', 'UNKNOWN'),
                             'subject': ev.is_subject, 'untrusted': {'?metric': _free(100)}}, ev.MAX_RECORDS]),
    'experience_consulted': _is(bool),
    'conclusion': {'decision': _among('SUGGEST', 'ABSTAIN'), 'because': Many([_among(*BECAUSE), 8]), 'first': Many([_observation, b.SHOWN_MAX]),
                   'tied': _whole(0), '?untrusted': {'text': _free(AUTHOR_TEXT_MAX)}},
    'notices': lambda v: v == list(b.NOTICES), 'digest': _like(_HEX64)}


def _constraints(v):
    try:
        return isinstance(v, dict) and set(v) == set(b.DEFAULTS) and b.constraints_of(v) == v and \
            all(_like(re.compile(r'[A-Za-z0-9][A-Za-z0-9._:+#/@-]{0,63}'))(x) for k in ('kinds', 'domains', 'snapshots') for x in v[k] or ())
    except R.RecordError:
        return False


def problems(value, shape=None, where=''):
    """[(code, place)] of everything that is not as SHAPE says; empty when the record has the shape of the contract."""
    shape = SHAPE if shape is None else shape
    if isinstance(shape, Many):
        each, most = shape
        if not isinstance(value, list) or len(value) > most:
            return [('BAD_VALUE', where)]
        return [p for n, v in enumerate(value) for p in problems(v, each, f'{where}[{n}]')]
    if isinstance(shape, dict):
        if not isinstance(value, dict):
            return [('BAD_VALUE', where or 'record')]
        known, out = {k.lstrip('?') for k in shape}, []
        if set(value) - known:
            out.append(('UNKNOWN_KEY', where or 'record'))
        for k, s in shape.items():
            name = k.lstrip('?')
            place = f'{where}.{name}' if where else name
            if name in value:
                out += problems(value[name], s, place)
            elif name == k:
                out.append(('MISSING', place))
        return out
    return [] if shape(value) else [('BAD_VALUE', where)]
