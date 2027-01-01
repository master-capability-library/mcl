"""Immutable data model of the project layer (contract mcl-projects/0.2). Enums are tuples of str.

F05-005 (ADR-AUTH-001) keeps eight things apart, each with its own record and states: proposal, declared
selection, immutable plan, declared review of one exact plan, grant, execution, observed installation and
revocation. None of them is derived from another. The authorizations of contract 0.1 survive only as
LEGACY_DECLARED_NON_EXECUTABLE records.
"""
import json
from dataclasses import dataclass, field, asdict

from mcl_core import text as core_text

PROJECT_STATES = ('active', 'archived')
REVIEW_STATES = ('proposed', 'under_review', 'selected', 'rejected', 'withdrawn')
ORIGINS = ('user', 'agent_declared')
ACTORS = ('user', 'agent')
HISTORY_ACTORS = ACTORS + ('system',)

# --- legacy authorizations (contract 0.1): readable, revocable, never executable ---------------------------
AUTH_SCOPES = ('install',)
AUTH_STATES = ('proposed', 'granted', 'revoked', 'expired')
AUTH_TRANSITIONS = {'proposed': ('revoked', 'expired'), 'granted': ('revoked', 'expired'), 'revoked': (), 'expired': ()}
LEGACY_CLASS = 'LEGACY_DECLARED_NON_EXECUTABLE'

# --- plans, grants, executions, observations (ADR-AUTH-001 section 5) ----------------------------------------
OPERATIONS = ('install_skill',)
PLAN_STATES = ('current', 'superseded', 'invalid')
REVIEW_BASIS = 'declared_not_authenticated'
GRANT_KINDS = ('fixture',)
GRANT_STATES = ('issued', 'consumed', 'revoked', 'expired')
GRANT_CLOSE_REASONS = ('consumed', 'explicit', 'expired', 'clock_invalid', 'claim_failed', 'candidate_state',
                       'candidate_removed', 'project_archived', 'project_deleted', 'plan_superseded', 'restore',
                       'authority_restart')
EXEC_STATES = ('prepared', 'staging', 'staged', 'publishing', 'verified', 'failed', 'recovery_required')
EXEC_PRE_COMMIT = ('prepared', 'staging', 'staged')          # cancellation still prevents publication
EXEC_OPEN = EXEC_PRE_COMMIT + ('publishing', 'recovery_required')   # these hold the destination
EXEC_TERMINAL = ('verified', 'failed')
EXEC_OUTCOMES = ('VERIFIED', 'RECONCILED_VERIFIED', 'CANCELLED', 'EXPIRED_BEFORE_PUBLISH', 'PRECONDITION_FAILED',
                 'SOURCE_CHANGED', 'DESTINATION_EXISTS', 'DESTINATION_UNSAFE', 'ROOT_CHANGED', 'STAGING_MISMATCH',
                 'IO_ERROR', 'PUBLISH_FAILED', 'POST_VERIFY_MISMATCH', 'INTERRUPTED', 'OWNERSHIP_UNCERTAIN',
                 'FOREIGN_CHANGE', 'RESTORED_STATE_UNTRUSTED', 'ACKNOWLEDGED')
CANCEL_REASONS = ('candidate_state', 'candidate_removed', 'project_archived', 'project_deleted', 'plan_superseded',
                  'grant_revoked', 'restore')
# dir_created (candidate 0.2, schema revision 2, F05-005-R1): one staging subdirectory `path` (relative to the
# staging, '/'-separated, a directory of the plan) was created by an exclusive mkdir that SUCCEEDED in this
# execution, and (dev, ino) is the identity observed right after it. It is the only proof of ownership of a
# subdirectory; stage_created and file_done never stand for one.
JOURNAL_EVENTS = ('intent', 'stage_intent', 'stage_created', 'dir_created', 'file_begin', 'file_done', 'staged_verified',
                  'publish_claimed', 'published', 'verified', 'rollback_begin', 'removed', 'kept', 'rollback_done',
                  'failed', 'recovery_required', 'reconciled', 'acknowledged')
OBS_RESULTS = ('DECLARED', 'VERIFIED', 'MISMATCH', 'NOT_ACCESSIBLE')   # DECLARED is reserved: nothing writes it yet
OBS_SOURCES = ('manual_verify', 'executor_verify')

HISTORY_ACTIONS = ('project_created', 'project_renamed', 'project_archived', 'project_unarchived', 'project_deleted',
                   'candidate_added', 'candidate_removed', 'review_state_changed',
                   'authorization_proposed', 'authorization_granted', 'authorization_revoked', 'authorization_expired',
                   'plan_created', 'plan_superseded', 'plan_invalidated', 'plan_reviewed',
                   'grant_revoked', 'grant_expired', 'install_observed',
                   'execution_started', 'execution_cancel_requested', 'execution_finished')
HISTORY_DETAILS = (('none',) + REVIEW_STATES + ('granted', 'revoked', 'expired', 'agent_declared', 'user')
                   + ('explicit', 'clock_invalid', 'claim_failed', 'candidate_state', 'candidate_removed',
                      'project_archived', 'project_deleted', 'plan_superseded', 'restore', 'authority_restart',
                      'grant_revoked', 'VERIFIED', 'MISMATCH', 'NOT_ACCESSIBLE', 'verified', 'failed',
                      'recovery_required'))

ACTIVATION = 'unavailable: no installer in this version'
SELECTION_NOTE = ('Selecting a candidate is not installing it and is not a security approval; '
                  'audit_status is the catalog value at the time it was added, never upgraded by MCL.')
AUTH_NOTE = ('A record of the retired declarative model (contract 0.1). It was never an authenticated permission, '
             'it is not executable and nothing reads it as authority. It can only be revoked or expired.')
REASON_TRUST = 'untrusted_declared_text'
REASON_MAX = 500


def untrusted_reason(reason, origin):
    """The free text given with a candidate, as data: cleaned, bounded, with its declared origin and heuristic
    signals. It is never returned outside this container (F-06). None when there is no text."""
    if reason is None:
        return None
    out = core_text.Untrusted().text('reason', reason, REASON_MAX).build()
    out['trust'] = REASON_TRUST
    out['declared_origin'] = origin
    return out


@dataclass(frozen=True)
class LegacyAuthorization:
    id: str
    candidate_id: str
    scope: str
    state: str            # stored state
    effective_state: str  # stored state with time-based expiry applied at read time
    expires_at: str = None
    decided_at: str = None
    created_at: str = None
    legacy_class: str = LEGACY_CLASS
    executable: bool = False
    activation: str = ACTIVATION

    def to_dict(self):
        d = asdict(self)
        d['note'] = AUTH_NOTE
        return d


@dataclass(frozen=True)
class Candidate:
    id: str
    project_id: str
    observation_id: str
    location_id: str = None
    declared_version: dict = field(default_factory=dict)
    dataset_token: str = None
    audit_status: str = 'NOT_CHECKED'
    review_state: str = 'proposed'
    origin: str = 'user'
    reason: str = None            # stored text; leaves only inside `untrusted`
    added_at: str = None
    updated_at: str = None
    legacy_authorizations: tuple = ()

    def to_dict(self):
        d = asdict(self)
        d.pop('reason')
        d['untrusted'] = untrusted_reason(self.reason, self.origin)
        d['legacy_authorizations'] = [a.to_dict() for a in self.legacy_authorizations]
        d['declared_version'] = dict(self.declared_version)
        d['note'] = SELECTION_NOTE
        return d


@dataclass(frozen=True)
class HistoryEntry:
    id: int
    at: str
    project_id: str
    action: str
    subject_id: str = None
    detail: str = 'none'
    actor: str = 'user'

    def to_dict(self):
        return asdict(self)


@dataclass(frozen=True)
class Project:
    id: str
    name: str
    state: str
    created_at: str
    updated_at: str
    archived_at: str = None
    revision: int = 1
    candidate_count: int = 0
    candidates: tuple = None  # None: not loaded (list view)

    def to_dict(self):
        d = asdict(self)
        if self.candidates is None:
            d.pop('candidates')
        else:
            d['candidates'] = [c.to_dict() for c in self.candidates]
        return d


def dumps_version(v):
    return json.dumps(v, sort_keys=True, separators=(',', ':'))
