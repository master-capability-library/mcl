"""Projects, candidates and the capability manager from the command line. JSON on stdout; exit 0 ok, 2 refused/error.

  python -m mcl_services projects create NAME --store STORE
  python -m mcl_services projects list [--all] --store STORE
  python -m mcl_services projects show PROJECT --store STORE
  python -m mcl_services projects rename PROJECT NEW_NAME --store STORE
  python -m mcl_services projects archive|unarchive PROJECT --store STORE
  python -m mcl_services projects delete PROJECT --yes [--purge-history] --store STORE
  python -m mcl_services projects history PROJECT --store STORE
  python -m mcl_services candidates add PROJECT OBSERVATION_ID [--reason R] --store STORE --library LIBRARY
  python -m mcl_services candidates remove|list|review|compare ... --store STORE
  python -m mcl_services store status|migrate --store STORE
  python -m mcl_services store adopt-restored --yes --store STORE
  python -m mcl_services manager view PROJECT [--limit N] [--offset N] --store STORE
  python -m mcl_services plans list PROJECT [--candidate CANDIDATE] [--limit N] [--offset N] --store STORE
  python -m mcl_services plans show PROJECT PLAN --store STORE
  python -m mcl_services plans review PROJECT PLAN PLAN_SHA256 --store STORE
  python -m mcl_services installs status PROJECT CANDIDATE --store STORE
  python -m mcl_services installs history PROJECT [--plan PLAN] [--limit N] [--offset N] --store STORE
  python -m mcl_services grants list PROJECT --store STORE
  python -m mcl_services grants revoke PROJECT GRANT --store STORE
  python -m mcl_services authz revoke PROJECT AUTHORIZATION --store STORE      (legacy records of contract 0.1)

The CLI actor is the declared label 'user'. It is not an authenticated identity, so this CLI cannot grant, execute
or install anything: there is no command that issues a grant, none that copies files and none that takes a
destination or content path. `authz propose` and `authz grant` are retired and answer REFUSED. Building a plan and
verifying a destination need content and destination roots; they exist in the typed API (ManagerService) for a
host that provides those roots, and have no command here.
"""
import argparse
import json
import sys

from . import store_migration
from .catalog import CatalogService
from .errors import error_response, refused
from .manager import ManagerService
from .projects import ProjectService

NOTICE = 'MCL puede cometer errores. Verifica la información importante y revisa las capacidades antes de utilizarlas.'
ACTOR = 'user'


def _parser():
    ap = argparse.ArgumentParser(prog='mcl_services')
    top = ap.add_subparsers(dest='group', required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('--store', required=True)
    common.add_argument('--library')
    page = argparse.ArgumentParser(add_help=False)
    page.add_argument('--limit', type=int)
    page.add_argument('--offset', type=int)

    pr = top.add_parser('projects').add_subparsers(dest='cmd', required=True)
    p = pr.add_parser('create', parents=[common]); p.add_argument('name')
    p = pr.add_parser('list', parents=[common]); p.add_argument('--all', action='store_true')
    p = pr.add_parser('show', parents=[common]); p.add_argument('project')
    p = pr.add_parser('rename', parents=[common]); p.add_argument('project'); p.add_argument('new_name')
    p = pr.add_parser('archive', parents=[common]); p.add_argument('project')
    p = pr.add_parser('unarchive', parents=[common]); p.add_argument('project')
    p = pr.add_parser('delete', parents=[common]); p.add_argument('project'); p.add_argument('--yes', action='store_true')
    p.add_argument('--purge-history', action='store_true')
    p = pr.add_parser('history', parents=[common]); p.add_argument('project')

    ca = top.add_parser('candidates').add_subparsers(dest='cmd', required=True)
    p = ca.add_parser('add', parents=[common]); p.add_argument('project'); p.add_argument('observation')
    p.add_argument('--reason')
    p = ca.add_parser('remove', parents=[common]); p.add_argument('project'); p.add_argument('candidate')
    p = ca.add_parser('list', parents=[common]); p.add_argument('project')
    p = ca.add_parser('review', parents=[common]); p.add_argument('project'); p.add_argument('candidate'); p.add_argument('state')
    p = ca.add_parser('compare', parents=[common]); p.add_argument('project'); p.add_argument('candidates', nargs='+')

    so = top.add_parser('store').add_subparsers(dest='cmd', required=True)
    so.add_parser('status', parents=[common])
    so.add_parser('migrate', parents=[common])
    p = so.add_parser('adopt-restored', parents=[common]); p.add_argument('--yes', action='store_true')

    ma = top.add_parser('manager').add_subparsers(dest='cmd', required=True)
    p = ma.add_parser('view', parents=[common, page]); p.add_argument('project')

    pl = top.add_parser('plans').add_subparsers(dest='cmd', required=True)
    p = pl.add_parser('list', parents=[common, page]); p.add_argument('project'); p.add_argument('--candidate')
    p = pl.add_parser('show', parents=[common]); p.add_argument('project'); p.add_argument('plan')
    p = pl.add_parser('review', parents=[common]); p.add_argument('project'); p.add_argument('plan'); p.add_argument('plan_sha256')

    ins = top.add_parser('installs').add_subparsers(dest='cmd', required=True)
    p = ins.add_parser('status', parents=[common]); p.add_argument('project'); p.add_argument('candidate')
    p = ins.add_parser('history', parents=[common, page]); p.add_argument('project'); p.add_argument('--plan')

    gr = top.add_parser('grants').add_subparsers(dest='cmd', required=True)
    p = gr.add_parser('list', parents=[common, page]); p.add_argument('project')
    p = gr.add_parser('revoke', parents=[common]); p.add_argument('project'); p.add_argument('grant')

    az = top.add_parser('authz').add_subparsers(dest='cmd', required=True)
    p = az.add_parser('propose', parents=[common]); p.add_argument('project'); p.add_argument('candidate')
    p.add_argument('--expires')
    for name in ('grant', 'revoke'):
        p = az.add_parser(name, parents=[common]); p.add_argument('project'); p.add_argument('authorization')
    return ap


def _page(a):
    kw = {}
    if getattr(a, 'limit', None) is not None:
        kw['limit'] = a.limit
    if getattr(a, 'offset', None) is not None:
        kw['offset'] = a.offset
    return kw


def run(argv=None):
    a = _parser().parse_args(argv)
    catalog = CatalogService(a.library) if a.library else None
    try:
        g, c = a.group, a.cmd
        if g == 'store':
            if c == 'status':
                return store_migration.status(a.store)
            if c == 'migrate':
                return store_migration.migrate(a.store)
            if c == 'adopt-restored':
                if not a.yes:
                    raise refused('adopting a restored store needs --yes', 'confirm')
                return store_migration.adopt_restored(a.store)
        svc = ProjectService(a.store, catalog)
        if g == 'projects':
            if c == 'create':
                return svc.create_project(a.name, ACTOR)
            if c == 'list':
                return svc.list_projects(include_archived=a.all)
            if c == 'show':
                return svc.get_project(a.project)
            if c == 'rename':
                return svc.rename_project(a.project, a.new_name, ACTOR)
            if c == 'archive':
                return svc.archive_project(a.project, ACTOR)
            if c == 'unarchive':
                return svc.unarchive_project(a.project, ACTOR)
            if c == 'history':
                return svc.history(a.project)
            if c == 'delete':
                if not a.yes:
                    raise refused('deleting a project needs --yes', 'confirm')
                return svc.delete_project(a.project, ACTOR, confirm=True, purge_history=a.purge_history)
        if g == 'candidates':
            if c == 'add':
                return svc.add_candidate(a.project, a.observation, ACTOR, reason=a.reason)
            if c == 'remove':
                return svc.remove_candidate(a.project, a.candidate, ACTOR)
            if c == 'list':
                return svc.list_candidates(a.project)
            if c == 'review':
                return svc.set_review_state(a.project, a.candidate, a.state, ACTOR)
            if c == 'compare':
                return svc.compare_candidates(a.project, a.candidates)
        if g == 'authz':   # legacy records only: propose and grant always answer REFUSED
            if c == 'propose':
                return svc.propose_authorization(a.project, a.candidate, ACTOR, expires_at=a.expires)
            if c == 'grant':
                return svc.grant_authorization(a.project, a.authorization, ACTOR)
            if c == 'revoke':
                return svc.revoke_authorization(a.project, a.authorization, ACTOR)
        if g == 'grants' and c == 'revoke':
            return svc.revoke_grant(a.project, a.grant, ACTOR)
        # The manager is composed WITHOUT content roots and WITHOUT destination roots: from this CLI it can read
        # what the store holds and record a declared review; it cannot build a plan or look at any destination.
        mgr = ManagerService(a.store, catalog)
        if g == 'manager' and c == 'view':
            return mgr.view(a.project, **_page(a))
        if g == 'plans':
            if c == 'list':
                return mgr.list_plans(a.project, candidate_id=a.candidate, **_page(a))
            if c == 'show':
                return mgr.get_plan(a.project, a.plan)
            if c == 'review':
                return mgr.declare_plan_review(a.project, a.plan, a.plan_sha256, ACTOR)
        if g == 'installs':
            if c == 'status':
                return mgr.install_status(a.project, a.candidate)
            if c == 'history':
                return mgr.install_history(a.project, plan_id=a.plan, **_page(a))
        if g == 'grants' and c == 'list':
            return mgr.list_grants(a.project, **_page(a))
        raise refused('unknown command')
    except Exception as exc:
        return error_response(exc)
    finally:
        if catalog is not None:
            catalog.close()


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    out = run()
    out['notice'] = NOTICE
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 2 if 'error' in out else 0


if __name__ == '__main__':
    sys.exit(main())
