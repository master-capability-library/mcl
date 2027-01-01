"""The install plan (contract mcl-install-plan/1). Not the import plan of mcl_library (mcl-plan/2).

A plan is immutable DATA that says exactly what would be copied where: the operation, the project and candidate,
the exact identity of the source package, every file (relative path, size, SHA-256 of its raw bytes), the
destination (root id, directory, identity of the root, key of the effective destination) and the conflict policy.
It is not a credential: knowing a plan or its hash proves no consent and authorizes nothing.

Canonical form: UTF-8 JSON, keys sorted, separators ',' and ':', no escapes for non-ASCII, files sorted by path
(code point order). Only strings, integers, lists and objects: no floats, booleans or nulls.
plan_sha256 = SHA-256(b"MCL-INSTALL-PLAN\\0mcl-install-plan/1\\0" + canonical bytes).

The package hash (which bytes) and the plan hash (which bytes, where, for whom) are different things; a plan is
refused unless its file list reproduces the package hash it names, with the formula of the library importer.
"""
import hashlib
import json
import re

from mcl_library import exchange as ex

from . import pathrules

CONTRACT = 'mcl-install-plan/1'
OPERATION = 'install_skill'
CONFLICT_POLICY = 'refuse_if_exists'
PACKAGE_METHOD = 'local-package-sha256-v1'
SKILL_FILE = 'SKILL.md'
_DOMAIN = b'MCL-INSTALL-PLAN\x00' + CONTRACT.encode('ascii') + b'\x00'

# Initial budgets of the fixture stage (ADR-AUTH-001 section 6.2). Raising one needs new evidence.
MAX_FILES = 200
MAX_FILE_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 16 * 1024 * 1024
MAX_PLAN_BYTES = 128 * 1024
MAX_PLAN_REVISIONS = 50
LIMITS = {'files': MAX_FILES, 'file_bytes': MAX_FILE_BYTES, 'total_bytes': MAX_TOTAL_BYTES, 'plan_bytes': MAX_PLAN_BYTES,
          'path_chars': pathrules.MAX_PATH_CHARS, 'component_chars': pathrules.MAX_COMPONENT,
          'file_depth': pathrules.MAX_FILE_DEPTH, 'dir_depth': pathrules.MAX_DIR_DEPTH,
          'absolute_path_chars': pathrules.MAX_ABS_PATH, 'plan_revisions': MAX_PLAN_REVISIONS}

_SHA = re.compile(r'[0-9a-f]{64}')
_PRJ = re.compile(r'prj_[0-9a-f]{24}')
_CAND = re.compile(r'cand_[0-9a-f]{24}')
_OBS = re.compile(r'mcl:obs:local:L-[0-9a-f]{24}')
DECLARED_REF = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,63}')
_DATASET = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:+/=@-]{0,199}')
_LABEL = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}')
_DECIMAL = re.compile(r'0|[1-9][0-9]{0,19}')
_KEYS = {
    'plan': ('candidate_id', 'conflict_policy', 'contract', 'destination', 'files', 'operation', 'project_id', 'source',
             'totals'),
    'source': ('content_root_id', 'dataset_token', 'declared_ref', 'observation_id', 'package_method', 'package_sha256',
               'skill_md_sha256'),
    'file': ('path', 'sha256', 'size'),
    'totals': ('bytes', 'files'),
    'destination': ('relative_dir', 'root_dev', 'root_id', 'root_ino', 'target_key'),
}
CODES = ('PLAN_NOT_JSON', 'PLAN_TOO_LARGE', 'PLAN_DUPLICATE_KEY', 'PLAN_INVALID_UNICODE', 'PLAN_SHAPE', 'PLAN_TYPE',
         'PLAN_VALUE', 'PLAN_TOO_MANY_FILES', 'PLAN_NO_FILES', 'PLAN_FILE_TOO_LARGE', 'PLAN_TOTAL_TOO_LARGE',
         'PLAN_FILES_NOT_SORTED', 'PLAN_TOTALS_MISMATCH', 'PLAN_SKILL_FILE_MISSING', 'PLAN_PACKAGE_HASH_MISMATCH',
         'PLAN_NOT_CANONICAL') + pathrules.CODES


class PlanInvalid(ValueError):
    """A plan refused by the contract. ``code`` is one of CODES, ``field`` names the place; no input text is kept."""

    def __init__(self, code, field=None):
        super().__init__(code)
        self.code = code
        self.field = field


def _obj(value, kind, field):
    if type(value) is not dict:
        raise PlanInvalid('PLAN_TYPE', field)
    if not all(type(k) is str for k in value) or tuple(sorted(value)) != _KEYS[kind]:
        raise PlanInvalid('PLAN_SHAPE', field)     # an unknown or missing field
    return value


def _text(value, rx, field):
    if type(value) is not str:
        raise PlanInvalid('PLAN_TYPE', field)
    if not rx.fullmatch(value):
        raise PlanInvalid('PLAN_VALUE', field)
    return value


def _int(value, field, low, high, code='PLAN_VALUE'):
    if type(value) is not int:          # bool is not int here, and a float is never accepted
        raise PlanInvalid('PLAN_TYPE', field)
    if not low <= value <= high:
        raise PlanInvalid(code, field)
    return value


def package_sha256(files):
    """The package hash of the library importer over [(path, size, sha256), ...] sorted by path."""
    rows = [[f['path'], f['size'], f['sha256']] for f in files]
    return hashlib.sha256(json.dumps(rows, separators=(',', ':')).encode()).hexdigest()


def validate(plan):
    """Raise PlanInvalid unless `plan` is exactly a well-formed plan within the limits. Returns it."""
    _obj(plan, 'plan', 'plan')
    if plan['contract'] != CONTRACT:
        raise PlanInvalid('PLAN_VALUE', 'contract')
    if plan['operation'] != OPERATION:
        raise PlanInvalid('PLAN_VALUE', 'operation')
    if plan['conflict_policy'] != CONFLICT_POLICY:
        raise PlanInvalid('PLAN_VALUE', 'conflict_policy')
    _text(plan['project_id'], _PRJ, 'project_id')
    _text(plan['candidate_id'], _CAND, 'candidate_id')
    src = _obj(plan['source'], 'source', 'source')
    _text(src['observation_id'], _OBS, 'source.observation_id')
    _text(src['dataset_token'], _DATASET, 'source.dataset_token')
    if src['package_method'] != PACKAGE_METHOD:
        raise PlanInvalid('PLAN_VALUE', 'source.package_method')
    _text(src['package_sha256'], _SHA, 'source.package_sha256')
    _text(src['skill_md_sha256'], _SHA, 'source.skill_md_sha256')
    _text(src['content_root_id'], _LABEL, 'source.content_root_id')
    if src['declared_ref'] != '':
        _text(src['declared_ref'], DECLARED_REF, 'source.declared_ref')
    files = plan['files']
    if type(files) is not list:
        raise PlanInvalid('PLAN_TYPE', 'files')
    if not files:
        raise PlanInvalid('PLAN_NO_FILES', 'files')
    if len(files) > MAX_FILES:
        raise PlanInvalid('PLAN_TOO_MANY_FILES', 'files')
    total, paths, skill = 0, [], None
    for f in files:
        _obj(f, 'file', 'files')
        if type(f['path']) is not str:
            raise PlanInvalid('PLAN_TYPE', 'files.path')
        _int(f['size'], 'files.size', 0, MAX_FILE_BYTES, 'PLAN_FILE_TOO_LARGE')
        _text(f['sha256'], _SHA, 'files.sha256')
        total += f['size']
        paths.append(f['path'])
        if f['path'] == SKILL_FILE:
            skill = f
    try:
        ordered = pathrules.check_file_set(paths)
    except pathrules.PathRefused as exc:
        raise PlanInvalid(exc.code, 'files.path') from None
    if ordered != paths:
        raise PlanInvalid('PLAN_FILES_NOT_SORTED', 'files')
    if total > MAX_TOTAL_BYTES:
        raise PlanInvalid('PLAN_TOTAL_TOO_LARGE', 'files')
    totals = _obj(plan['totals'], 'totals', 'totals')
    _int(totals['files'], 'totals.files', 1, MAX_FILES)
    _int(totals['bytes'], 'totals.bytes', 0, MAX_TOTAL_BYTES)
    if totals['files'] != len(files) or totals['bytes'] != total:
        raise PlanInvalid('PLAN_TOTALS_MISMATCH', 'totals')
    if skill is None or skill['sha256'] != src['skill_md_sha256']:
        raise PlanInvalid('PLAN_SKILL_FILE_MISSING', 'files')
    if package_sha256(files) != src['package_sha256']:
        raise PlanInvalid('PLAN_PACKAGE_HASH_MISMATCH', 'source.package_sha256')
    dst = _obj(plan['destination'], 'destination', 'destination')
    try:
        pathrules.check_root_id(dst['root_id'])
        pathrules.check_relative_dir(dst['relative_dir'])
    except pathrules.PathRefused as exc:
        raise PlanInvalid(exc.code, 'destination') from None
    _text(dst['root_dev'], _DECIMAL, 'destination.root_dev')
    _text(dst['root_ino'], _DECIMAL, 'destination.root_ino')
    _text(dst['target_key'], _SHA, 'destination.target_key')
    if len(_dump(plan)) > MAX_PLAN_BYTES:
        raise PlanInvalid('PLAN_TOO_LARGE', 'plan')
    return plan


def _dump(plan):
    return json.dumps(plan, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def build(project_id, candidate_id, source, files, destination):
    """Make a validated plan. `files` may come in any order; they are sorted here, so the order in which a
    directory was listed never changes the plan."""
    if type(files) is not list or not all(type(f) is dict for f in files):
        raise PlanInvalid('PLAN_TYPE', 'files')
    if len(files) > MAX_FILES:
        raise PlanInvalid('PLAN_TOO_MANY_FILES', 'files')
    try:
        ordered = sorted(files, key=lambda f: f['path'])
    except (KeyError, TypeError):
        raise PlanInvalid('PLAN_SHAPE', 'files') from None
    plan = {'contract': CONTRACT, 'operation': OPERATION, 'conflict_policy': CONFLICT_POLICY,
            'project_id': project_id, 'candidate_id': candidate_id, 'source': dict(source) if type(source) is dict else source,
            'files': [dict(f) for f in ordered],
            'totals': {'files': len(ordered), 'bytes': sum(f['size'] for f in ordered if type(f.get('size')) is int)},
            'destination': dict(destination) if type(destination) is dict else destination}
    return validate(plan)


def canonical(plan):
    """The canonical bytes of a validated plan."""
    return _dump(validate(plan))


def plan_sha256(plan):
    return hashlib.sha256(_DOMAIN + canonical(plan)).hexdigest()


def sha256_of_canonical(data):
    """Hash of bytes that parse() already accepted as canonical."""
    return hashlib.sha256(_DOMAIN + bytes(data)).hexdigest()


def parse(data):
    """Strictly read a stored or received plan (str or bytes). Accepts only the canonical form, so one plan has
    exactly one text and one hash. Returns the plan object."""
    raw = data.encode('utf-8', 'surrogatepass') if isinstance(data, str) else bytes(data) if isinstance(
        data, (bytes, bytearray)) else None
    if raw is None:
        raise PlanInvalid('PLAN_TYPE', 'plan')
    if len(raw) > MAX_PLAN_BYTES:
        raise PlanInvalid('PLAN_TOO_LARGE', 'plan')
    try:
        plan = ex.strict_loads(raw, max_depth=4)
    except ex.StrictJSONError as exc:
        raise PlanInvalid({'DUPLICATE_KEY': 'PLAN_DUPLICATE_KEY', 'INVALID_UNICODE': 'PLAN_INVALID_UNICODE',
                           'NON_FINITE_NUMBER': 'PLAN_TYPE', 'JSON_TOO_DEEP': 'PLAN_SHAPE'}.get(exc.code, 'PLAN_NOT_JSON'),
                          'plan') from None
    validate(plan)
    if _dump(plan) != raw:
        raise PlanInvalid('PLAN_NOT_CANONICAL', 'plan')
    return plan


def summary(plan):
    """The fields of a plan that MCL generated or validated against a closed grammar (no package file names)."""
    return {'contract': plan['contract'], 'operation': plan['operation'], 'conflict_policy': plan['conflict_policy'],
            'project_id': plan['project_id'], 'candidate_id': plan['candidate_id'],
            'source': {k: plan['source'][k] for k in ('observation_id', 'dataset_token', 'package_method', 'package_sha256',
                                                      'skill_md_sha256', 'content_root_id')},
            'totals': dict(plan['totals']),
            'destination': {'root_id': plan['destination']['root_id'], 'relative_dir': plan['destination']['relative_dir'],
                            'target_key': plan['destination']['target_key']}}
