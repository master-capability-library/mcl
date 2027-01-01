"""CLI for the MCL Core Engine. JSON on stdout; exit 0 on success, 2 on contract errors.

  python -m mcl_core --db PATH info
  python -m mcl_core --db PATH stats
  python -m mcl_core --db PATH domains [--snapshot S ...]
  python -m mcl_core --db PATH search [QUERY] [--snapshot S] [--kind K] [--domain D] [--evidence E]
                                       [--has-location yes|no] [--version immutable|not_pinned|unknown]
                                       [--match all|any|auto] [--limit N] [--cursor C] [--no-total]
  python -m mcl_core --db PATH get ID          (observation id)
  python -m mcl_core --db PATH location ID     (location id)
  python -m mcl_core --db PATH versions ID     (observation or location id)

The database path may also come from the MCL_DB environment variable.
"""
import argparse, json, os, sys

from .engine import LIMIT_DEFAULT, Engine, error_response


def build_parser():
    ap = argparse.ArgumentParser(prog='mcl_core')
    ap.add_argument('--db', default=os.environ.get('MCL_DB'))
    ap.add_argument('--deadline-ms', type=int)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('info'); sub.add_parser('stats')
    d = sub.add_parser('domains'); d.add_argument('--snapshot', action='append')
    s = sub.add_parser('search')
    s.add_argument('query', nargs='?')
    s.add_argument('--snapshot', action='append'); s.add_argument('--kind', action='append')
    s.add_argument('--domain', action='append'); s.add_argument('--evidence', action='append')
    s.add_argument('--has-location', choices=['yes', 'no']); s.add_argument('--version')
    s.add_argument('--match', default='all'); s.add_argument('--limit', type=int, default=LIMIT_DEFAULT)
    s.add_argument('--cursor'); s.add_argument('--no-total', action='store_true')
    for name in ('get', 'location', 'versions'):
        sub.add_parser(name).add_argument('id')
    return ap


def run(argv=None):
    a = build_parser().parse_args(argv)
    if not a.db:
        return {'error': {'code': 'INVALID_ARGUMENT', 'message': 'database path required (--db or MCL_DB)'}}
    try:
        with Engine(a.db) as e:
            dl = a.deadline_ms
            if a.cmd == 'info':
                return e.info()
            if a.cmd == 'stats':
                return e.stats(deadline_ms=dl)
            if a.cmd == 'domains':
                return e.list_domains(snapshots=a.snapshot, deadline_ms=dl)
            if a.cmd == 'search':
                hl = None if a.has_location is None else a.has_location == 'yes'
                return e.search(a.query, snapshots=a.snapshot, kinds=a.kind, domains=a.domain, evidence=a.evidence,
                                has_location=hl, version=a.version, match=a.match, limit=a.limit, cursor=a.cursor,
                                include_total=not a.no_total, deadline_ms=dl)
            if a.cmd == 'get':
                return e.get_observation(a.id, deadline_ms=dl)
            if a.cmd == 'location':
                return e.get_location(a.id, deadline_ms=dl)
            return e.get_versions(a.id, deadline_ms=dl)
    except Exception as exc:  # contract errors are data; unexpected ones are reported without internals
        return error_response(exc)


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    out = run()
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 2 if 'error' in out else 0


if __name__ == '__main__':
    sys.exit(main())
