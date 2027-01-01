"""The sealed record of a declared review (candidate contract mcl-review/0.1). No file, database or process is opened here.

A review says, point by point, what a person or an agent DECLARES to have seen in one exact version. Four states exist and
none of them is an approval:
  FINDING               something was found; scope, evidence and date say what and where
  NO_FINDING_IN_SCOPE   nothing was found in the scope that is written next to it, and only there
  UNKNOWN               it was looked at and could not be known; the scope says what was tried
  NOT_CHECKED           nobody looked. Every point that is not answered is written like this, never left out
The digest proves that the record did not change since it was sealed; it does not say who made it nor that it is true, so
check() also refuses a sealed record that hides a point, adds a field or brings a state of its own.
"""
import re, unicodedata
from datetime import date, timedelta
from urllib.parse import unquote

from mcl_core import ids, text
from mcl_core.errors import InvalidArgument
from mcl_experience.store import _SENSITIVE, _looks_private  # the one definition of what a note may not hold
from mcl_records import RecordError, SAME, intact, now as _now, same_version, seal

FORMAT, ANSWERS_FORMAT = 'mcl-review/0.1', 'mcl-review-answers/0.1'
STATES = ('FINDING', 'NO_FINDING_IN_SCOPE', 'UNKNOWN', 'NOT_CHECKED')
ACTORS = ('user', 'agent')
TRUST = 'untrusted_review_text'
TEXT_MAX, EVIDENCE_MAX = 300, 10
POINTS = {      # the list of the vault page "Auditorias"; the order is the one of the sheet
    'maintainer': 'who maintains it, and how that was established',
    'license': 'the licence texts of the package, not only the declared field',
    'instructions': 'what SKILL.md and the other texts ask an agent to do',
    'scripts': 'every script of the package',
    'binaries': 'executables, libraries and archives',
    'references': 'files and addresses the package points to',
    'dependencies': 'what it needs installed, and from where',
    'network': 'what it connects to and what it would send',
    'secrets': 'keys and passwords it asks for, reads or holds',
    'file_access': 'what it reads, writes or deletes outside its folder',
    'permissions': 'tools, hooks and settings it asks for',
    'destructive_operations': 'commands that delete, overwrite or cannot be undone',
    'prompt_injection': 'text that tries to steer the agent that reads it',
}
_SUBJECT = ('observation_id', 'package_sha256', 'skill_md_sha256', 'commit_sha')
_HEX64, _HEX40 = re.compile('[0-9a-f]{64}'), re.compile('[0-9a-f]{40}')
_TS = re.compile(r'(\d{4}-\d{2}-\d{2})T([01]\d|2[0-3]):[0-5]\d:[0-5]\dZ')

# --- free text --------------------------------------------------------------------------------------------------------------
# On top of the rules of the experience store: a drive, a file: address or a rooted path after any sign, not only a space
_ROOTED = re.compile(r'(?i)(?<![a-z0-9])[a-z]:[\\/]|\bfile:/|(?<![\w/.:*<])/{1,2}[\w.-]+/')
_ALSO = re.compile(
    r'(?i)\b(?:contraseña|passphrase|passwd)\s{0,4}[:=]\s{0,4}\S|\bclave\s{0,4}[:=]\s{0,4}(?=\S{0,200}\d)\S{6}'   # passwords, in the words of a note
    r'|\bbearer\s{1,4}(?=\S{0,200}\d)[\w.~+/-]{16}|\beyJ[\w-]{8,500}\.[\w-]{8}'                                  # tokens
    r'|(?<![\w+])\+\d{1,3}(?:[ ().-]{0,2}\d){7,12}(?!\d)'                                                         # a telephone
    r'|(?<![\d.])(?:192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d|//10\.\d'                                  # a private network
    r'|\bhttps?://[^\s/]{1,200}\.(?:local|lan|corp|internal|intranet|home)\b')
_NAMED_HASH = re.compile(r'\b(?:sha256:[0-9a-f]{64}|commit:[0-9a-f]{40})\b')
_RUN = re.compile(r'[A-Za-z0-9+/_-]{32,}')


def _place_in_package(m):
    """A long run is a relative path or an address, not a key, if no part of it mixes capitals and digits or is long."""
    parts = m[0].split('/')
    plain = len(parts) > 2 and parts[0] and '+' not in m[0] and all(
        len(p) < 32 and not (re.search('[A-Z]', p) and re.search('[0-9]', p)) for p in parts)
    return 'path' if plain else m[0]


def looks_private(raw):
    """A local path, an e-mail address, a telephone or a key, also behind invisible or full-width characters or %5C. A file
    hash or a commit is accepted when it says what it is: sha256:<64 hex>, commit:<40 hex>. False negatives exist."""
    plain = unquote(unquote(raw))                                      # %5C, and also %255C
    for s in {f for r in (raw, plain) for f in (r, text.visible(r), text.visible(unicodedata.normalize('NFKC', r)))}:
        s = _NAMED_HASH.sub('hash', s)
        if _SENSITIVE.search(s) or _ROOTED.search(s) or _ALSO.search(s) or _looks_private(_RUN.sub(_place_in_package, s)):
            return True
    return False


def _readable(shown):
    """At least two letters or digits: a dot or a blank of braille is a text and tells nobody what was looked at."""
    return sum(ch.isalnum() for ch in shown) >= 2


def _bad(message):
    return RecordError('BAD_ANSWERS', message)


def _text(point, field, raw):
    if not isinstance(raw, str) or len(raw) > 4 * TEXT_MAX or not 1 <= len(text.visible(raw)) <= TEXT_MAX:
        raise _bad(f'{point}: {field} is a text of 1 to {TEXT_MAX} characters')
    if not _readable(text.visible(raw)):
        raise _bad(f'{point}: {field} says nothing that can be read; write what was looked at')
    try:
        raw.encode('utf-8')
    except UnicodeEncodeError:
        raise _bad(f'{point}: {field} is not valid Unicode') from None
    if looks_private(raw):
        raise RecordError('PRIVATE_TEXT', f'{point}: {field} looks like a local path, an e-mail address or a key; write it without that. '
                                          'A hash is written sha256:<64 hex> and a commit commit:<40 hex>')
    return text.visible(raw)


# --- shape ------------------------------------------------------------------------------------------------------------------

def _day(value, latest):
    """True for a real day that is not after ``latest`` (one day of margin: the clocks of two places)."""
    try:
        return isinstance(value, str) and len(value) == 10 and date.fromisoformat(value) <= date.fromisoformat(latest) + timedelta(days=1)
    except ValueError:
        return False


def _subject_ok(s):
    if not isinstance(s, dict) or set(s) != set(_SUBJECT) or not isinstance(s['observation_id'], str):
        return False
    try:
        if ids.parse(s['observation_id'])[0] != 'obs':
            return False
    except InvalidArgument:
        return False
    return all(v is None or isinstance(v, str) and rx.fullmatch(v) for v, rx in
               ((s['package_sha256'], _HEX64), (s['skill_md_sha256'], _HEX64), (s['commit_sha'], _HEX40)))


def _bound(s):
    return bool(s['package_sha256'] or s['commit_sha'])


def _answer(point, a, today):
    """One answer of the answers file as a point of the record."""
    if not isinstance(a, dict) or not set(a) <= {'state', 'checked_on', 'scope', 'evidence'}:
        raise _bad(f'{point}: only state, checked_on, scope and evidence are known')
    state, evidence = a.get('state'), a.get('evidence')
    if not isinstance(state, str) or state not in STATES:
        raise _bad(f'{point}: state is one of {", ".join(STATES)}. There is no state for "approved" or "safe"')
    if state == 'NOT_CHECKED':
        if a.get('checked_on') or a.get('scope') or evidence:
            raise _bad(f'{point}: NOT_CHECKED means that nobody looked, so it has no date, scope or evidence')
        return {'state': state, 'checked_on': None}
    if not _day(a.get('checked_on'), today):
        raise _bad(f'{point}: checked_on is the day of the check, YYYY-MM-DD, not in the future')
    if not isinstance(evidence or [], list) or len(evidence or []) > EVIDENCE_MAX or not evidence and state != 'UNKNOWN':
        raise _bad(f'{point}: {state} needs a list of 1 to {EVIDENCE_MAX} pieces of evidence')
    raw = [a.get('scope'), *(evidence or [])]
    clean = [_text(point, 'evidence' if n else 'scope', t) for n, t in enumerate(raw)]
    return {'state': state, 'checked_on': a['checked_on'],
            'untrusted': {'trust': TRUST, 'scope': clean[0], 'evidence': clean[1:],
                          'injection_signals': sorted({s for t in raw for s in text.signals(t)})}}


def template(subject):
    """An answers file to fill in: this version, and every point still NOT_CHECKED."""
    return {'format': ANSWERS_FORMAT, 'subject': subject, 'actor': 'user',
            'points': {p: {'state': 'NOT_CHECKED', 'checked_on': None, 'scope': None, 'evidence': []} for p in POINTS}}


def build(subject, answers, now=None):
    """The sealed review of ``subject`` (mcl_records.subject of the observation) with these answers, or RecordError."""
    now = now or _now()
    if not _subject_ok(subject):
        raise RecordError('BAD_RECORD', 'the capability does not have a valid id or hashes')
    if not _bound(subject):
        raise RecordError('VERSION_UNKNOWN', 'the library knows neither the hash of the package nor a commit, so a review could not say '
                                             'which version it speaks of; import the package to a library first')
    if not isinstance(answers, dict) or answers.get('format') != ANSWERS_FORMAT or \
            not set(answers) <= {'format', 'subject', 'actor', 'points'}:
        raise _bad(f'the file has format {ANSWERS_FORMAT}, actor, points and, optionally, subject; nothing else')
    if 'subject' in answers and not (_subject_ok(answers['subject']) and same_version(answers['subject'], subject) == SAME):
        raise RecordError('OTHER_VERSION', 'the answers were written for another version; look at this one and answer again')
    if answers.get('actor') not in ACTORS:
        raise _bad(f'actor is one of {", ".join(ACTORS)}; it is declared, MCL does not authenticate it')
    points = answers.get('points')
    if not isinstance(points, dict) or not set(points) <= set(POINTS):
        raise _bad('points holds only the points of the list; see "python -m mcl_trust points"')
    return seal({'format': FORMAT, 'subject': dict(subject), 'recorded_at': now, 'declared_by': answers['actor'],
                 'points': {p: _answer(p, points.get(p, {'state': 'NOT_CHECKED'}), now[:10]) for p in POINTS}})


def _point_ok(p, today):
    if not isinstance(p, dict) or not isinstance(p.get('state'), str) or p['state'] not in STATES:
        return False
    if p['state'] == 'NOT_CHECKED':
        return p == {'state': 'NOT_CHECKED', 'checked_on': None}
    u = p.get('untrusted')
    if set(p) != {'state', 'checked_on', 'untrusted'} or not _day(p['checked_on'], today) or not isinstance(u, dict) or \
            set(u) != {'trust', 'scope', 'evidence', 'injection_signals'} or u['trust'] != TRUST:
        return False
    evidence, signals = u['evidence'], u['injection_signals']
    if not isinstance(evidence, list) or not isinstance(signals, list) or len(evidence) > EVIDENCE_MAX or \
            not evidence and p['state'] != 'UNKNOWN' or not all(isinstance(s, str) and re.fullmatch('[a-z_]{1,64}', s) for s in signals):
        return False
    return all(isinstance(t, str) and len(t) <= TEXT_MAX and text.visible(t) == t and _readable(t) for t in (u['scope'], *evidence))


def check(record, today=None):
    """The record itself, if it is a whole review of this format; RecordError otherwise. Its text stays untrusted."""
    if not isinstance(record, dict) or record.get('format') != FORMAT:
        raise RecordError('OTHER_FORMAT', f'the file is not a review of format {FORMAT}')
    if not intact(record):
        raise RecordError('NOT_INTACT', 'the review changed after it was sealed, or it was never sealed; it is not used')
    when = record.get('recorded_at')
    m = _TS.fullmatch(when) if isinstance(when, str) else None
    points, subject = record.get('points'), record.get('subject')
    if set(record) != {'format', 'subject', 'recorded_at', 'declared_by', 'points', 'digest'} or not m or not _day(m[1], m[1]) or \
            record['declared_by'] not in ACTORS or not _subject_ok(subject) or not _bound(subject) or \
            not isinstance(points, dict) or set(points) != set(POINTS) or not all(_point_ok(p, m[1]) for p in points.values()):
        raise RecordError('BAD_RECORD', 'the review does not have the shape of its format: a point is missing, or a value is not one of the known ones')
    if not _day(m[1], today or _now()[:10]):
        raise RecordError('BAD_RECORD', 'the review says it was recorded in the future; the date or the clock of this computer is wrong')
    return record


def by_state(record):
    """{state: points}, with every state and every point: this is where NOT_CHECKED must not get lost."""
    return {s: [p for p in POINTS if record['points'][p]['state'] == s] for s in STATES}


def shown_text(point):
    """The text of one point of a checked review for a screen or an agent: signals are computed here again, and what looks
    private is withheld and counted (record() never lets it in, but a review may come from anywhere)."""
    u = point['untrusted']
    evidence = [t for t in u['evidence'] if not looks_private(t)]
    scope = None if looks_private(u['scope']) else u['scope']
    return {'trust': TRUST, 'scope': scope, 'evidence': evidence, 'withheld': len(u['evidence']) - len(evidence) + (scope is None),
            'injection_signals': sorted({s for t in (u['scope'], *u['evidence']) for s in text.signals(t)} | set(u['injection_signals']))}
