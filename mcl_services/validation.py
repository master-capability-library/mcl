"""Input validation for the service layer. Every failure is a ServiceError with a static message."""
import re
import unicodedata
from datetime import datetime, timezone

from mcl_core import ids as core_ids
from mcl_core.errors import InvalidArgument

from . import model
from .errors import invalid, refused

NAME_MAX = 80
REASON_MAX = 500
ID_MAX = 64
MAX_PROJECTS = 1000
MAX_CANDIDATES = 500
COMPARE_MAX = 20

_PREFIXED = {'prj': re.compile(r'prj_[0-9a-f]{24}'), 'cand': re.compile(r'cand_[0-9a-f]{24}'),
             'auth': re.compile(r'auth_[0-9a-f]{24}'), 'plan': re.compile(r'plan_[0-9a-f]{24}'),
             'rev': re.compile(r'rev_[0-9a-f]{24}'), 'grant': re.compile(r'grant_[0-9a-f]{24}'),
             'exec': re.compile(r'exec_[0-9a-f]{24}')}
_EMAIL = re.compile(r'[^\s@]+@[^\s@]+\.[^\s@]+')
_DRIVE = re.compile(r'(?:^|[\s"\'(])[A-Za-z]:[\\/]')
_UNC = re.compile(r'\\\\')
_UNIX_PATH = re.compile(r'(?:^|\s)(?:~/|\.\./|\./|/[A-Za-z0-9_.-]+/)')
_SECRET = re.compile(r'(?i)(-----BEGIN|\b(?:sk|pk|ghp|gho|xox[abp]|AKIA)[-_][A-Za-z0-9]{8,}|'
                     r'\bA[KS]IA[A-Z0-9]{16}\b|'      # the id of an AWS access key: no separator, 20 characters
                     r'\b(?:api[_-]?key|password|passwd|secret|token)\s*[:=]|\b[A-Za-z0-9+/_-]{32,}\b)')
_BAD_CATEGORIES = {'Cc', 'Cf', 'Cs', 'Co', 'Cn', 'Zl', 'Zp'}
# Invisible or blank-rendering code points outside those categories (Unicode Default_Ignorable_Code_Point that are
# Lo/Mn, plus the Braille blank): a name made of them would look empty or hide a difference between two names.
_INVISIBLE = frozenset([0x034F, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x2800, 0x3164, 0xFFA0]
                       + list(range(0x180B, 0x1810)) + list(range(0xFE00, 0xFE10)) + list(range(0xE0100, 0xE01F0)))


def _text_hazard(s):
    """Return a short reason code if s looks like a path, e-mail or secret, else None."""
    if _EMAIL.search(s):
        return 'email'
    if _DRIVE.search(s) or _UNC.search(s) or _UNIX_PATH.search(s):
        return 'path'
    if _SECRET.search(s):
        return 'secret'
    return None


def _clean(s, field):
    if not isinstance(s, str):
        raise invalid('must be a string', field)
    s = unicodedata.normalize('NFKC', s)
    for ch in s:  # checked before strip(): a trailing newline is a line break, not whitespace to forgive
        if unicodedata.category(ch) in _BAD_CATEGORIES or ord(ch) in _INVISIBLE:
            raise invalid('contains control, line-break, bidirectional or invisible characters', field)
    return s.strip()


def name(value):
    """Validated project name (NFKC, stripped, 1-80 chars)."""
    if isinstance(value, str) and len(value) > 4 * NAME_MAX:
        raise invalid('must be 1-%d characters' % NAME_MAX, 'name')  # cheap bound before normalisation
    s = _clean(value, 'name')
    if not 1 <= len(s) <= NAME_MAX:
        raise invalid('must be 1-%d characters' % NAME_MAX, 'name')
    if s[0] in '/\\~' or re.match(r'[A-Za-z]:', s):
        raise invalid('must not look like a path', 'name')
    if _text_hazard(s):
        raise invalid('must not contain paths, e-mail addresses or secret-like text', 'name')
    return s


def name_key(clean_name):
    return unicodedata.normalize('NFKC', clean_name).casefold()


def reason(value):
    if value is None:
        return None
    if isinstance(value, str) and len(value) > 4 * REASON_MAX:
        raise invalid('must be at most %d characters' % REASON_MAX, 'reason')
    s = _clean(value, 'reason')
    if len(s) > REASON_MAX:
        raise invalid('must be at most %d characters' % REASON_MAX, 'reason')
    if _text_hazard(s):
        raise invalid('must not contain paths, e-mail addresses or secret-like text', 'reason')
    return s or None


def opaque_id(kind, value, field):
    if not isinstance(value, str) or len(value) > ID_MAX or not _PREFIXED[kind].fullmatch(value):
        raise invalid('malformed identifier', field)
    return value


def observation_id(value):
    """Syntactic check with the core's own parser (not re-implemented)."""
    try:
        p = core_ids.parse(value)
    except InvalidArgument:
        raise invalid('malformed observation id', 'observation_id') from None
    if p[0] != 'obs':
        raise invalid('expected an observation id (mcl:obs:...)', 'observation_id')
    return value


def actor(value):
    if value not in model.ACTORS:
        raise invalid("actor must be 'user' or 'agent'", 'actor')
    return value


def require_user(value):
    """Service policy: only the user may modify anything except add_candidate."""
    if actor(value) != 'user':
        raise refused('this operation is not allowed for actor agent', 'actor')
    return value


def choice(value, allowed, field):
    if not isinstance(value, str) or value not in allowed:
        raise invalid('not one of the allowed values', field)
    return value


def expected_revision(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise invalid('must be a positive integer', 'expected_revision')
    return value


def confirm(value):
    if value is not True:
        raise refused('this destructive operation needs confirm=True', 'confirm')


def utc_iso(value, field):
    """Parse an ISO-8601 timestamp (naive means UTC) and return it normalised as YYYY-MM-DDTHH:MM:SSZ."""
    if not isinstance(value, str) or len(value) > 40:
        raise invalid('must be an ISO-8601 timestamp', field)
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except (ValueError, OverflowError):  # OverflowError: an offset that moves year 1 or 9999 out of range
        raise invalid('must be an ISO-8601 timestamp', field) from None
