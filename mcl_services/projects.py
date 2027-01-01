"""Project and candidate use cases (contract mcl-projects/0.2).

Policy lives here, SQL in projects_store. The service never installs anything, never approves security and never
touches the catalog, the library, sources or experience memory: it only records the user's own working state.

Actor policy (service level; MCP stays read-only): actor 'agent' may add a candidate (origin agent_declared,
review_state proposed) and read. Every other operation requires actor 'user'. `actor` is a DECLARED label, not an
authenticated identity: any process of the same account can pass 'user'. That is why nothing here grants
anything (ADR-AUTH-001):

- propose_authorization and grant_authorization are retired and answer REFUSED. The records they wrote under
  contract 0.1 are kept as LEGACY_DECLARED_NON_EXECUTABLE; they can only be revoked or expired.
- Every operation that withdraws a precondition removes, in the same transaction, the authority that depended on
  it: live grant rows are revoked, executions that have not reached their commit point are asked to stop, and
  the current plan of a rejected or withdrawn candidate becomes invalid. Nothing here ever restores authority:
  selecting again, unarchiving or moving the clock leaves terminal states terminal.
- Reducing authority works on archived projects too.
"""
import json
import secrets
import sqlite3
from datetime import datetime, timezone

from mcl_core.errors import CoreError

from . import model
from . import projects_store as st
from . import validation as V
from .errors import ServiceError, conflict, from_core, invalid, not_found, refused, unavailable

CONTRACT = st.CONTRACT
_DELETE_NOTE = ('Deleting removes the project and its candidate, plan, review, grant, observation and legacy '
                'authorization rows from the projects store only, and leaves a tombstone so the id is never reused. '
                'Execution records are kept. Files copied to a destination are NOT removed: deleting is not '
                'uninstalling. The library, sources, catalog, experience memory and other projects are untouched. '
                'SQLite is run with secure_delete and journal_mode=DELETE; copies made outside MCL (backups, the OS, '
                'SSD wear levelling) are not under its control.')
_LEGACY_REFUSAL = ('declarative authorizations were retired: a declared actor is not an authenticated identity, so '
                   'this version grants nothing. Existing records are kept as LEGACY_DECLARED_NON_EXECUTABLE and '
                   'can only be revoked or expired')
def _no_effect(**kw):
    out = {'grants_revoked': [], 'executions_cancel_requested': [], 'executions_past_commit_point': [],
           'plans_invalidated': [], 'legacy_authorizations_revoked': []}
    out.update(kw)
    return out


def _guard(fn):
    def wrapper(*a, **kw):
        try:
            return fn(*a, **kw)
        except ServiceError:
            raise
        except CoreError as exc:
            raise from_core(exc) from None
        except sqlite3.IntegrityError:
            raise conflict('the operation conflicts with existing data') from None
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            if 'locked' in msg or 'busy' in msg:
                raise unavailable('the projects store is busy; retry later') from None
            raise ServiceError('INTERNAL', 'internal error') from None
        except Exception:
            raise ServiceError('INTERNAL', 'internal error') from None
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


def _out(op, **kw):
    return {'operation': op, 'contract': CONTRACT, **kw}


def _new_id(prefix):
    return prefix + '_' + secrets.token_hex(12)


class ProjectService:
    def __init__(self, store_path, catalog=None, now=None, on_invalidate=None):
        """store_path: the projects file (created on the first write). catalog: a CatalogService (needed by
        add_candidate only). now: optional callable returning an aware UTC datetime (tests). on_invalidate: optional
        callable told, after the commit, which grant ids lost their authority (the live authority of a host that has
        one). The persistent state is the precondition; the callback is a courtesy and its failure is reported."""
        self._store = st.ProjectsStore(store_path)
        self._catalog = catalog
        self._now_fn = now or (lambda: datetime.now(timezone.utc))
        self._on_invalidate = on_invalidate

    def _now(self):
        return self._now_fn().astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

    # row -> model --------------------------------------------------------------------------------------------
    @staticmethod
    def _auth(r, now):
        eff = r['state']
        if eff in ('proposed', 'granted') and r['expires_at'] and r['expires_at'] <= now:
            eff = 'expired'
        return model.LegacyAuthorization(id=r['id'], candidate_id=r['candidate_id'], scope=r['scope'], state=r['state'],
                                         effective_state=eff, expires_at=r['expires_at'], decided_at=r['decided_at'],
                                         created_at=r['created_at'])

    @staticmethod
    def _cand(r, auths=()):
        return model.Candidate(id=r['id'], project_id=r['project_id'], observation_id=r['observation_id'],
                               location_id=r['location_id'], declared_version=json.loads(r['declared_version']),
                               dataset_token=r['dataset_token'], audit_status=r['audit_status'],
                               review_state=r['review_state'], origin=r['origin'], reason=r['reason'],
                               added_at=r['added_at'], updated_at=r['updated_at'], legacy_authorizations=tuple(auths))

    def _cand_with_auths(self, c, pid, r):
        """One candidate with its legacy authorizations (an output never reports an empty list it does not have)."""
        now = self._now()
        return self._cand(r, [self._auth(a, now) for a in st.list_authorizations(c, pid) if a['candidate_id'] == r['id']])

    @staticmethod
    def _proj(r, candidates=None):
        return model.Project(id=r['id'], name=r['name'], state=r['state'], created_at=r['created_at'],
                             updated_at=r['updated_at'], archived_at=r['archived_at'], revision=r['revision'],
                             candidate_count=r['candidate_count'], candidates=candidates)

    def _full_project(self, c, pid):
        r = st.get_project(c, pid)
        if r is None:
            raise not_found('project not found')
        now = self._now()
        by = {}
        for a in st.list_authorizations(c, pid):
            by.setdefault(a['candidate_id'], []).append(self._auth(a, now))
        cands = tuple(self._cand(k, by.get(k['id'], ())) for k in st.list_candidates(c, pid))
        return self._proj(r, cands)

    @staticmethod
    def _open_project(c, pid, expected_revision, require_active=True):
        r = st.get_project(c, pid)
        if r is None:
            raise not_found('project not found')
        if expected_revision is not None and r['revision'] != expected_revision:
            raise conflict('the project changed since it was read (revision mismatch)', 'expected_revision')
        if require_active and r['state'] != 'active':
            raise refused('the project is archived and read-only')
        return r

    @staticmethod
    def _history(c, at, pid, action, subject, detail, actor):
        st.insert_history(c, at, pid, action, subject, detail, actor)

    # invalidation (always inside the caller's transaction) ------------------------------------------------------
    def _invalidate(self, c, at, actor, reason, pid, cid=None, plan_state=None, legacy=False):
        """Remove the authority that depended on a candidate (cid) or on the whole project. Returns what changed."""
        grants = st.close_live_grants(c, at, 'revoked', reason, pid=pid, cid=cid)
        for gid, _ in grants:
            self._history(c, at, pid, 'grant_revoked', gid, reason, actor)
        cancelled, late = st.request_cancel(c, at, reason, pid=pid, cid=cid)
        for eid in cancelled:
            self._history(c, at, pid, 'execution_cancel_requested', eid, reason, actor)
        plans = st.close_current_plans(c, at, plan_state, pid, cid) if plan_state else []
        for plan_id in plans:
            self._history(c, at, pid, 'plan_invalidated', plan_id, reason, actor)
        old = st.revoke_open_legacy(c, at, pid, cid) if legacy else []
        for aid in old:
            self._history(c, at, pid, 'authorization_revoked', aid, 'revoked', actor)
        return {'grants_revoked': [g for g, _ in grants], 'executions_cancel_requested': cancelled,
                'executions_past_commit_point': late, 'plans_invalidated': plans,
                'legacy_authorizations_revoked': old}

    def _notify(self, effect, reason):
        """After the commit: tell the live authority, if the host has one. None: nothing to tell or nobody to tell."""
        if self._on_invalidate is None or not effect['grants_revoked']:
            return None
        try:
            self._on_invalidate({'reason': reason, 'grant_ids': list(effect['grants_revoked'])})
            return True
        except Exception:
            return False   # the rows are already revoked; a claim re-checks them, so this cannot restore authority

    # projects ------------------------------------------------------------------------------------------------
    @_guard
    def create_project(self, name, actor):
        V.require_user(actor)
        clean = V.name(name)
        key = V.name_key(clean)
        at = self._now()
        pid = _new_id('prj')
        with self._store.write() as c:
            if st.count_projects(c) >= V.MAX_PROJECTS:
                raise refused('the store already holds the maximum of %d projects' % V.MAX_PROJECTS)
            if c.execute('SELECT 1 FROM projects WHERE name_key=?', (key,)).fetchone():
                raise conflict('a project with this name already exists (names ignore case)', 'name')
            st.insert_project(c, pid, clean, key, at)
            self._history(c, at, pid, 'project_created', pid, 'none', actor)
            proj = self._full_project(c, pid)
        return _out('create_project', project=proj.to_dict())

    @_guard
    def list_projects(self, include_archived=False):
        if not isinstance(include_archived, bool):
            raise invalid('must be a boolean', 'include_archived')
        with self._store.read() as c:
            if c is None:
                return _out('list_projects', projects=[], store_exists=False)
            rows = st.list_projects(c, include_archived)
        return _out('list_projects', projects=[self._proj(r).to_dict() for r in rows], store_exists=True)

    @_guard
    def get_project(self, project_id):
        V.opaque_id('prj', project_id, 'project_id')
        with self._store.read() as c:
            if c is None:
                raise not_found('project not found')
            proj = self._full_project(c, project_id)
        return _out('get_project', project=proj.to_dict(), activation=model.ACTIVATION, note=model.SELECTION_NOTE)

    @_guard
    def rename_project(self, project_id, new_name, actor, expected_revision=None):
        V.require_user(actor)
        V.opaque_id('prj', project_id, 'project_id')
        clean = V.name(new_name)
        key = V.name_key(clean)
        rev = V.expected_revision(expected_revision)
        at = self._now()
        with self._store.write(create=False) as c:
            self._open_project(c, project_id, rev)
            other = c.execute('SELECT id FROM projects WHERE name_key=?', (key,)).fetchone()
            if other and other['id'] != project_id:
                raise conflict('a project with this name already exists (names ignore case)', 'name')
            st.set_name(c, project_id, clean, key, at)
            self._history(c, at, project_id, 'project_renamed', project_id, 'none', actor)
            proj = self._full_project(c, project_id)
        return _out('rename_project', project=proj.to_dict())

    def _set_state(self, op, project_id, actor, target, expected_revision):
        V.require_user(actor)
        V.opaque_id('prj', project_id, 'project_id')
        rev = V.expected_revision(expected_revision)
        at = self._now()
        effect = _no_effect()
        with self._store.write(create=False) as c:
            r = self._open_project(c, project_id, rev, require_active=False)
            if r['state'] == target:
                raise refused('the project is already ' + target)
            if target == 'archived':   # same transaction: no live grant survives on an archived project
                effect = self._invalidate(c, at, actor, 'project_archived', project_id)
            st.set_state(c, project_id, target, at)
            self._history(c, at, project_id, 'project_archived' if target == 'archived' else 'project_unarchived',
                          project_id, 'none', actor)
            proj = self._full_project(c, project_id)
        out = _out(op, project=proj.to_dict(), invalidated=effect,
                   authority_notified=self._notify(effect, 'project_archived'))
        if target == 'archived':
            out['note'] = ('Archiving is not uninstalling: files already copied to a destination stay there. '
                           'Unarchiving restores no grant.')
        return out

    @_guard
    def archive_project(self, project_id, actor, expected_revision=None):
        return self._set_state('archive_project', project_id, actor, 'archived', expected_revision)

    @_guard
    def unarchive_project(self, project_id, actor, expected_revision=None):
        return self._set_state('unarchive_project', project_id, actor, 'active', expected_revision)

    @_guard
    def delete_project(self, project_id, actor, confirm=False, purge_history=False, expected_revision=None):
        V.require_user(actor)
        V.opaque_id('prj', project_id, 'project_id')
        V.confirm(confirm)
        if not isinstance(purge_history, bool):
            raise invalid('must be a boolean', 'purge_history')
        rev = V.expected_revision(expected_revision)
        at = self._now()
        with self._store.write(create=False) as c:
            self._open_project(c, project_id, rev, require_active=False)
            removed = {'candidates': st.count_candidates(c, project_id),
                       'legacy_authorizations': len(st.list_authorizations(c, project_id)),
                       'plans': st.count_plans(c, project_id), 'grant_rows': st.count_grants(c, project_id),
                       'install_observations': st.count_observations(c, project_id)}
            kept = c.execute('SELECT count(*) FROM executions WHERE project_id=?', (project_id,)).fetchone()[0]
            effect = self._invalidate(c, at, actor, 'project_deleted', project_id)
            st.delete_project(c, project_id, at)  # rows that hang from it go with it (ON DELETE CASCADE)
            if purge_history:
                st.purge_history(c, project_id)
            else:
                self._history(c, at, project_id, 'project_deleted', project_id, 'none', actor)
        notified = self._notify(effect, 'project_deleted')
        # The deletion is committed at this point. VACUUM only compacts the file (secure_delete already overwrote the
        # freed rows), so its failure is reported in the result instead of turning a done deletion into an error.
        vacuumed = None
        if purge_history:
            try:
                self._store.vacuum()
                vacuumed = True
            except ServiceError:
                vacuumed = False
        return _out('delete_project', deleted=True, project_id=project_id, removed=removed,
                    kept={'execution_records': kept, 'tombstone': True}, invalidated=effect,
                    authority_notified=notified, history_purged=purge_history,
                    history_kept=not purge_history, vacuumed=vacuumed,
                    untouched=['library', 'sources', 'catalog', 'experience_memory', 'other_projects',
                               'files_at_destinations'], note=_DELETE_NOTE)

    # candidates ----------------------------------------------------------------------------------------------
    @_guard
    def add_candidate(self, project_id, observation_id, actor, reason=None, expected_revision=None):
        V.actor(actor)
        V.opaque_id('prj', project_id, 'project_id')
        V.observation_id(observation_id)
        why = V.reason(reason)
        rev = V.expected_revision(expected_revision)
        # 1) read-only pre-checks: project state and idempotency (no catalog needed for an existing candidate)
        with self._store.read() as c:
            if c is None:
                raise not_found('project not found')
            self._open_project(c, project_id, rev)
            existing = st.find_candidate_by_observation(c, project_id, observation_id)
            if existing is not None:
                return self._added(self._cand_with_auths(c, project_id, existing), False)
            if st.count_candidates(c, project_id) >= V.MAX_CANDIDATES:
                raise refused('the project already holds the maximum of %d candidates' % V.MAX_CANDIDATES)
        # 2) exact reference from the catalog, outside any write: unavailable catalog means nothing is written
        if self._catalog is None:
            raise unavailable('no catalog is configured', retryable=False)
        ref = self._catalog.resolve_reference(observation_id)
        origin = 'agent_declared' if actor == 'agent' else 'user'
        at = self._now()
        cid = _new_id('cand')
        with self._store.write(create=False) as c:
            self._open_project(c, project_id, rev)
            existing = st.find_candidate_by_observation(c, project_id, observation_id)  # lost a race: idempotent
            if existing is not None:
                return self._added(self._cand_with_auths(c, project_id, existing), False)
            if st.count_candidates(c, project_id) >= V.MAX_CANDIDATES:
                raise refused('the project already holds the maximum of %d candidates' % V.MAX_CANDIDATES)
            st.insert_candidate(c, cid, project_id, ref, model.dumps_version(ref['version']), 'proposed', origin, why, at)
            st.touch(c, project_id, at)
            self._history(c, at, project_id, 'candidate_added', cid, origin, actor)
            cand = self._cand(st.get_candidate(c, project_id, cid))
        return self._added(cand, True)

    @staticmethod
    def _added(cand, created):
        return _out('add_candidate', created=created, candidate=cand.to_dict(), note=model.SELECTION_NOTE)

    @_guard
    def remove_candidate(self, project_id, candidate_id, actor, expected_revision=None):
        V.require_user(actor)
        V.opaque_id('prj', project_id, 'project_id')
        V.opaque_id('cand', candidate_id, 'candidate_id')
        rev = V.expected_revision(expected_revision)
        at = self._now()
        with self._store.write(create=False) as c:
            self._open_project(c, project_id, rev)
            if st.get_candidate(c, project_id, candidate_id) is None:
                raise not_found('candidate not found')
            effect = self._invalidate(c, at, actor, 'candidate_removed', project_id, candidate_id)
            st.delete_candidate(c, candidate_id)   # its plans, reviews, grant rows and observations go with it
            st.touch(c, project_id, at)
            self._history(c, at, project_id, 'candidate_removed', candidate_id, 'none', actor)
        return _out('remove_candidate', removed=True, candidate_id=candidate_id, invalidated=effect,
                    authority_notified=self._notify(effect, 'candidate_removed'),
                    note='Removing a candidate is not uninstalling: files already copied to a destination stay there.')

    @_guard
    def set_review_state(self, project_id, candidate_id, state, actor, expected_revision=None):
        V.require_user(actor)
        V.opaque_id('prj', project_id, 'project_id')
        V.opaque_id('cand', candidate_id, 'candidate_id')
        V.choice(state, model.REVIEW_STATES, 'state')
        rev = V.expected_revision(expected_revision)
        at = self._now()
        effect = _no_effect()
        with self._store.write(create=False) as c:
            self._open_project(c, project_id, rev)
            r = st.get_candidate(c, project_id, candidate_id)
            if r is None:
                raise not_found('candidate not found')
            if r['review_state'] != state:
                if state in ('rejected', 'withdrawn'):
                    # the candidate is out: its grants, its current plan and its open legacy records go with it
                    effect = self._invalidate(c, at, actor, 'candidate_state', project_id, candidate_id,
                                              plan_state='invalid', legacy=True)
                elif r['review_state'] == 'selected':
                    # no longer selected: a grant needs a selected candidate (the plan itself stays current)
                    effect = self._invalidate(c, at, actor, 'candidate_state', project_id, candidate_id)
                st.set_review_state(c, candidate_id, state, at)
                st.touch(c, project_id, at)
                self._history(c, at, project_id, 'review_state_changed', candidate_id, state, actor)
            cand = self._cand_with_auths(c, project_id, st.get_candidate(c, project_id, candidate_id))
        return _out('set_review_state', candidate=cand.to_dict(), invalidated=effect,
                    authority_notified=self._notify(effect, 'candidate_state'), note=model.SELECTION_NOTE)

    @_guard
    def list_candidates(self, project_id):
        V.opaque_id('prj', project_id, 'project_id')
        with self._store.read() as c:
            if c is None:
                raise not_found('project not found')
            proj = self._full_project(c, project_id)
        return _out('list_candidates', project_id=project_id, candidates=[k.to_dict() for k in proj.candidates],
                    note=model.SELECTION_NOTE)

    @_guard
    def compare_candidates(self, project_id, candidate_ids):
        V.opaque_id('prj', project_id, 'project_id')
        if not isinstance(candidate_ids, (list, tuple)) or not 2 <= len(candidate_ids) <= V.COMPARE_MAX:
            raise invalid('give between 2 and %d candidate ids' % V.COMPARE_MAX, 'candidate_ids')
        ids = [V.opaque_id('cand', i, 'candidate_ids') for i in candidate_ids]
        if len(set(ids)) != len(ids):
            raise invalid('candidate ids must be distinct', 'candidate_ids')
        with self._store.read() as c:
            if c is None:
                raise not_found('candidate not found')
            proj = self._full_project(c, project_id)
        by = {k.id: k for k in proj.candidates}
        if any(i not in by for i in ids):
            raise not_found('candidate not found')
        items = [by[i] for i in ids]
        groups = {}
        for k in items:
            if k.location_id:
                groups.setdefault(k.location_id, []).append(k.id)
        differing = [f for f in ('declared_version', 'dataset_token', 'audit_status', 'review_state', 'origin')
                     if len({repr(getattr(k, f)) for k in items}) > 1]
        return _out('compare_candidates', project_id=project_id, candidates=[k.to_dict() for k in items], merged=False,
                    same_location=[{'location_id': loc, 'candidate_ids': g} for loc, g in sorted(groups.items()) if len(g) > 1],
                    differing_fields=differing,
                    notes=['Candidates are shown side by side and never merged: two observations of one location stay two.',
                           model.SELECTION_NOTE])

    # legacy authorizations (contract 0.1 records: not executable; only revoke and expire remain) ----------------
    @_guard
    def propose_authorization(self, project_id=None, candidate_id=None, actor=None, expires_at=None,
                              expected_revision=None):
        """Retired (ADR-AUTH-001). Always REFUSED, whatever the actor: nothing is written."""
        raise refused(_LEGACY_REFUSAL, reason='LEGACY_AUTHORIZATION_API_RETIRED')

    @_guard
    def grant_authorization(self, project_id=None, authorization_id=None, actor=None, expected_revision=None):
        """Retired (ADR-AUTH-001). Always REFUSED, whatever the actor: nothing is written."""
        raise refused(_LEGACY_REFUSAL, reason='LEGACY_AUTHORIZATION_API_RETIRED')

    def _transition(self, op, project_id, authorization_id, actor, target, expected_revision):
        V.require_user(actor)
        V.opaque_id('prj', project_id, 'project_id')
        V.opaque_id('auth', authorization_id, 'authorization_id')
        rev = V.expected_revision(expected_revision)
        at = self._now()
        with self._store.write(create=False) as c:
            self._open_project(c, project_id, rev, require_active=False)   # reducing works when archived too
            r = st.get_authorization(c, project_id, authorization_id)  # foreign project -> NOT_FOUND
            if r is None:
                raise not_found('authorization not found')
            # expiring is an explicit act on the stored state; revoking obeys the effective (time-aware) state
            current = r['state'] if target == 'expired' else self._auth(r, at).effective_state
            if target not in model.AUTH_TRANSITIONS[current]:
                raise refused('invalid authorization transition from %s to %s' % (current, target), 'state')
            st.set_authorization_state(c, authorization_id, target, at)
            st.touch(c, project_id, at)
            self._history(c, at, project_id, 'authorization_' + target, authorization_id, target, actor)
            auth = self._auth(st.get_authorization(c, project_id, authorization_id), at)
        return _out(op, authorization=auth.to_dict(), activation=model.ACTIVATION, installed=False, note=model.AUTH_NOTE)

    @_guard
    def revoke_authorization(self, project_id, authorization_id, actor, expected_revision=None):
        return self._transition('revoke_authorization', project_id, authorization_id, actor, 'revoked', expected_revision)

    @_guard
    def expire_authorization(self, project_id, authorization_id, actor, expected_revision=None):
        return self._transition('expire_authorization', project_id, authorization_id, actor, 'expired', expected_revision)

    # grants: only reduction exists here (there is no operation that issues one) ----------------------------------
    @_guard
    def revoke_grant(self, project_id, grant_id, actor, expected_revision=None):
        """Remove a grant's authority. Works on archived projects. Idempotent: a terminal grant stays as it is.
        If the grant was already consumed, its execution is asked to stop when it has not reached the commit point;
        after that point it is too late and nothing is uninstalled."""
        V.require_user(actor)
        V.opaque_id('prj', project_id, 'project_id')
        V.opaque_id('grant', grant_id, 'grant_id')
        rev = V.expected_revision(expected_revision)
        at = self._now()
        effect = _no_effect()
        with self._store.write(create=False) as c:
            self._open_project(c, project_id, rev, require_active=False)
            g = st.get_grant(c, project_id, grant_id)   # foreign project -> NOT_FOUND
            if g is None:
                raise not_found('grant not found')
            if g['state'] == 'issued':
                closed = st.close_live_grants(c, at, 'revoked', 'explicit', pid=project_id, gid=grant_id)
                effect = _no_effect(grants_revoked=[x for x, _ in closed])
                self._history(c, at, project_id, 'grant_revoked', grant_id, 'explicit', actor)
                result = 'revoked'
            elif g['state'] == 'consumed':
                cancelled, late = st.request_cancel(c, at, 'grant_revoked', gid=grant_id)
                for eid in cancelled:
                    self._history(c, at, project_id, 'execution_cancel_requested', eid, 'grant_revoked', actor)
                effect = _no_effect(executions_cancel_requested=cancelled, executions_past_commit_point=late)
                result = 'execution_cancel_requested' if cancelled else ('too_late' if late else 'already_terminal')
            else:
                result = 'already_terminal'
            if result != 'already_terminal':
                st.touch(c, project_id, at)
            state = st.get_grant(c, project_id, grant_id)['state']
        return _out('revoke_grant', grant_id=grant_id, result=result, state=state, invalidated=effect,
                    authority_notified=self._notify(effect, 'explicit'),
                    note='Revoking removes authority only: it does not change files already copied to a destination.')

    # history -------------------------------------------------------------------------------------------------
    @_guard
    def history(self, project_id):
        V.opaque_id('prj', project_id, 'project_id')
        with self._store.read() as c:
            if c is None:
                raise not_found('project not found')
            rows = st.list_history(c, project_id)
            exists = st.get_project(c, project_id) is not None
        if not rows and not exists:
            raise not_found('project not found')
        entries = [model.HistoryEntry(id=r['id'], at=r['at'], project_id=r['project_id'], action=r['action'],
                                      subject_id=r['subject_id'], detail=r['detail'], actor=r['actor']).to_dict()
                   for r in rows]
        return _out('history', project_id=project_id, project_exists=exists, entries=entries,
                    note='History holds enums and opaque ids only: never names, reasons or queries. It records '
                         'declared acts, not verified identities.')
