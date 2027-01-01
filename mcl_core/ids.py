"""Public identifiers. They are semantic and stable across rebuilds from the same
originals; internal SQLite rowids/file ids are never exposed.

Observation: mcl:obs:<snapshot>:<source_id>        e.g. mcl:obs:claude-I+II:MC-EXAMPLE
Location:    mcl:loc:<rule>:<owner/repo>:<path>     e.g. mcl:loc:github-exact-v1:owner/repo:skills/x/SKILL.md
"""
import re

from .errors import InvalidArgument

SNAPSHOTS = ('claude-I+II', 'gpt-I', 'gpt-II', 'local')  # 'local': user imports (contract 0.4)
RULES = ('github-exact-v1',)
_SOURCE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
_REPO = re.compile(r'[a-z0-9_.-]+/[a-z0-9_.-]+')
MAX_ID_LEN = 1200


def obs_id(snapshot, source_id):
    return f'mcl:obs:{snapshot}:{source_id}'


def loc_id(rule, repo, path):
    return f'mcl:loc:{rule}:{repo}:{path}'


def parse(public_id):
    """Return ('obs', snapshot, source_id) or ('loc', rule, repo, path)."""
    if not isinstance(public_id, str) or not public_id or len(public_id) > MAX_ID_LEN:
        raise InvalidArgument('id must be a non-empty string of at most %d characters' % MAX_ID_LEN, field='id')
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in public_id):
        raise InvalidArgument('id contains control characters', field='id')
    if public_id.startswith('mcl:obs:'):
        rest = public_id[8:]
        for snap in SNAPSHOTS:
            if rest.startswith(snap + ':'):
                sid = rest[len(snap) + 1:]
                if _SOURCE_ID.fullmatch(sid):
                    return ('obs', snap, sid)
                break
        raise InvalidArgument('malformed observation id', field='id')
    if public_id.startswith('mcl:loc:'):
        parts = public_id[8:].split(':', 2)
        if len(parts) == 3 and parts[0] in RULES and _REPO.fullmatch(parts[1]) and parts[2]:
            path = parts[2]
            segs = path.split('/')
            if segs[-1] == 'SKILL.md' and all(s not in ('', '.', '..') for s in segs) and '\\' not in path:
                return ('loc', parts[0], parts[1], path)
        raise InvalidArgument('malformed location id', field='id')
    raise InvalidArgument('unknown id type (expected mcl:obs: or mcl:loc:)', field='id')
