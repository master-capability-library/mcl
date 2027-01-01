"""Experience memory CLI. JSON on stdout; exit 0 ok, 2 refused. The store path is always explicit (--store or MCL_EXPERIENCE).

  python -m mcl_experience --store FILE status [--project P]
  python -m mcl_experience --store FILE enable  --project P      (consent: starts recording for P)
  python -m mcl_experience --store FILE disable --project P      (stops recording; keeps data)
  python -m mcl_experience --store FILE record KIND OBS_ID --project P --actor user|agent
        [--version V] [--dataset-token T] [--authorized] [--result R --evidence E] [--note TEXT]
  python -m mcl_experience --store FILE list [--project P] [--obs ID] [--limit N] [--before-id ID]
        (newest first, at most 500 per page; says total, truncated and next_before_id to continue)
  python -m mcl_experience --store FILE summary OBS_ID [--project P]      (counts over every event)
  python -m mcl_experience --store FILE recall [--project P] [--obs ID [--version V]] [--limit N]
        (what was recorded before about each capability and version, most recent first; with --version, whether it is
        about the version at hand)
  python -m mcl_experience --store FILE export DEST [--project P]         (every event, to a new file)
  python -m mcl_experience --store FILE verify-export EXPORT
        (is the file complete, and does it hold everything the store has now? Run it before deleting)
  python -m mcl_experience --store FILE delete (--project P | --all) --yes
        (without --yes it says how much would go; the result is checked on the closed file)
"""
import argparse, json, os, sqlite3, sys

from .store import ExperienceError, Store


def run(argv=None):
    ap = argparse.ArgumentParser(prog='mcl_experience', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--store', default=os.environ.get('MCL_EXPERIENCE'))
    sub = ap.add_subparsers(dest='cmd', required=True)
    for n in ('status', 'enable', 'disable'):
        sub.add_parser(n).add_argument('--project', required=n != 'status')
    r = sub.add_parser('record'); r.add_argument('kind'); r.add_argument('obs'); r.add_argument('--project', required=True)
    r.add_argument('--actor', required=True); r.add_argument('--version'); r.add_argument('--dataset-token')
    r.add_argument('--authorized', action='store_true'); r.add_argument('--result'); r.add_argument('--evidence'); r.add_argument('--note')
    ls = sub.add_parser('list'); ls.add_argument('--project'); ls.add_argument('--obs'); ls.add_argument('--limit', type=int, default=50)
    ls.add_argument('--before-id', type=int, help='cursor: the next_before_id of the previous page')
    sm = sub.add_parser('summary'); sm.add_argument('obs'); sm.add_argument('--project')
    rc = sub.add_parser('recall'); rc.add_argument('--project'); rc.add_argument('--obs'); rc.add_argument('--version')
    rc.add_argument('--limit', type=int, default=50)
    ve = sub.add_parser('verify-export'); ve.add_argument('file')
    ex = sub.add_parser('export'); ex.add_argument('dest'); ex.add_argument('--project')
    de = sub.add_parser('delete'); de.add_argument('--project'); de.add_argument('--all', action='store_true'); de.add_argument('--yes', action='store_true')
    a = ap.parse_args(argv)
    if not a.store:
        return {'error': {'code': 'REFUSED', 'message': 'store path required (--store or MCL_EXPERIENCE); memory is off by default'}}
    s = Store(a.store)
    try:
        if a.cmd == 'status':
            return s.status(a.project)
        if a.cmd == 'enable':
            return s.enable(a.project)
        if a.cmd == 'disable':
            return s.disable(a.project)
        if a.cmd == 'record':
            return s.record(a.project, a.kind, a.obs, actor=a.actor, capability_version=a.version, dataset_token=a.dataset_token,
                            authorized_by_user=True if a.authorized else None, result=a.result, evidence=a.evidence, note=a.note)
        if a.cmd == 'list':
            return s.events_page(project=a.project, observation_id=a.obs, limit=a.limit, before_id=a.before_id)
        if a.cmd == 'summary':
            return s.summary(a.obs, project=a.project)
        if a.cmd == 'recall':
            return s.recall(project=a.project, observation_id=a.obs, version=a.version, limit=a.limit)
        if a.cmd == 'verify-export':
            return s.verify_export(a.file)
        if a.cmd == 'export':
            return s.export(a.dest, project=a.project)
        if a.cmd == 'delete':
            return s.delete(project=a.project, everything=a.all, confirm=a.yes)
    except ExperienceError as exc:
        return {'error': {'code': 'REFUSED', 'message': str(exc)}}
    except sqlite3.Error:  # locked, damaged, no space: typed, without paths
        return {'error': {'code': 'UNAVAILABLE', 'message': 'the experience store is in use or cannot be read or written; repeat later'}}
    except Exception as exc:  # unexpected: typed, without internals or paths
        return {'error': {'code': 'INTERNAL', 'message': type(exc).__name__}}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    out = run()
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 2 if isinstance(out, dict) and 'error' in out else 0


if __name__ == '__main__':
    sys.exit(main())
