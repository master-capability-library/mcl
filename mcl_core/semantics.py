"""Interpretation of stored fields into explicit states. Nothing here upgrades a claim:
every state says what was *declared* by a source, never what MCL verified.
"""
import json, re

LEVELS = ('E0', 'E1', 'E2', 'E3', 'E4')
EVIDENCE_FILTER_VALUES = LEVELS + ('UNKNOWN',)
CLAUDE = 'claude-I+II'
LOCAL = 'local'
_HEX40 = re.compile(r'[0-9a-f]{40}')
_UNSET_REF = {'', 'UNKNOWN', 'null', '""'}
_LICENSE_STATES = {'NOT_CHECKED': 'NOT_CHECKED', 'UNKNOWN': 'UNKNOWN', 'NOASSERTION': 'NOASSERTION', '': 'UNKNOWN', 'null': 'UNKNOWN'}

EVIDENCE_NOTE = ('Evidence levels follow each source scheme; claude-normalized and gpt-declared levels '
                 'are not calibrated against each other and must not be compared as equivalent. Local imports carry no '
               'evidence level (scheme local-unassessed): MCL did not assess them.')


def _loads(raw):
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return raw


_DECLARED_STANDARD = re.compile(r'(E[0-4])(;E[0-4])*|UNKNOWN')
_TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:+#/@-]{0,63}')


def declared_is_standard(declared):
    return declared in (None, '') or bool(_DECLARED_STANDARD.fullmatch(declared))


def evidence(snapshot, declared, normalized):
    """Structured evidence. Raw declared text is never returned here: when it is not of the
    form E0..E4 joined by ';' (or UNKNOWN), declared_status is NONSTANDARD and the engine puts
    the cleaned raw value in the untrusted container."""
    standard = declared_is_standard(declared)
    declared_levels = [p for p in (declared or '').split(';') if p in LEVELS] if standard else []
    if snapshot == CLAUDE:
        scheme, level = 'claude-normalized', normalized if normalized in LEVELS else 'UNKNOWN'
    elif snapshot == LOCAL:
        scheme, level = 'local-unassessed', 'UNKNOWN'
    else:
        scheme, level = 'gpt-declared', declared if declared in LEVELS else 'UNKNOWN'
    return {'scheme': scheme, 'level': level, 'declared_levels': declared_levels,
            'declared_status': 'STANDARD' if standard and declared else 'NONSTANDARD' if not standard else 'NOT_DECLARED',
            'normalized': normalized if normalized is None or normalized in LEVELS else 'NONSTANDARD'}


def version(commit_sha, declared_ref):
    """status is computed from the raw ref (same rule as the version filter); the structured
    declared_ref is returned only when it is a token, else None (raw goes to untrusted)."""
    ref = declared_ref if declared_ref not in _UNSET_REF else None
    if commit_sha and _HEX40.fullmatch(commit_sha):
        status = 'IMMUTABLE_COMMIT_DECLARED'
    elif ref:
        status = 'REF_DECLARED_NOT_PINNED'
    else:
        status = 'UNKNOWN'
    return {'status': status, 'commit_sha': commit_sha if commit_sha and _HEX40.fullmatch(commit_sha) else None,
            'declared_ref': ref if ref and _TOKEN.fullmatch(ref) else None, 'verified': False}


def license_(raw):
    """Status only; the declared license text (free text in the catalogs) goes to untrusted."""
    return {'status': _LICENSE_STATES.get(raw or '', 'DECLARED')}


def path_exists(raw):
    v = _loads(raw)
    return {'status': 'DECLARED_TRUE' if v is True else 'DECLARED_FALSE' if v is False else 'NOT_DECLARED'}


def risk_signals(raw):
    v = _loads(raw)
    if isinstance(v, list):
        return [str(x) for x in v if str(x).strip()]
    if isinstance(v, str) and v.strip():
        return [v.strip()]
    return []


def inspection(raw):
    v = _loads(raw)
    return v if isinstance(v, list) else ([v] if v else [])


def domain(value):
    if value is not None and not _TOKEN.fullmatch(value):
        return {'value': 'NONSTANDARD', 'status': 'NONSTANDARD'}
    return {'value': value, 'status': 'CLASSIFIED' if value and re.fullmatch(r'D\d{2}', value) else 'UNCLASSIFIED'}


def uncertainty(snapshot, row):
    """row: mapping with domain, evidence_declared, evidence_source_normalized, location_id,
    commit_sha, declared_ref, license, path_exists, risk_json."""
    flags = []
    if domain(row['domain'])['status'] == 'UNCLASSIFIED':
        flags.append('DOMAIN_UNCLASSIFIED')
    ev = evidence(snapshot, row['evidence_declared'], row['evidence_source_normalized'])
    if ev['level'] == 'UNKNOWN':
        flags.append('EVIDENCE_LEVEL_UNKNOWN')
    if snapshot == CLAUDE and row['evidence_declared'] == 'UNKNOWN':
        flags.append('EVIDENCE_DECLARED_UNKNOWN')
    if ev['declared_status'] == 'NONSTANDARD':
        flags.append('EVIDENCE_DECLARED_NONSTANDARD')
    if len(ev['declared_levels']) > 1:
        flags.append('EVIDENCE_DECLARED_MULTIPLE')
    if row['location_id'] is None:
        flags.append('NO_LOCATION_UNDER_RULE')
    vs = version(row['commit_sha'], row['declared_ref'])['status']
    if vs != 'IMMUTABLE_COMMIT_DECLARED':
        flags.append('VERSION_NOT_PINNED' if vs == 'REF_DECLARED_NOT_PINNED' else 'VERSION_UNKNOWN')
    ls = license_(row['license'])['status']
    if ls != 'DECLARED':
        flags.append('LICENSE_' + ls)
    if path_exists(row['path_exists'])['status'] != 'DECLARED_TRUE':
        flags.append('PATH_EXISTENCE_NOT_CONFIRMED')
    if risk_signals(row['risk_json']):
        flags.append('DECLARED_RISK_SIGNALS')
    return flags
