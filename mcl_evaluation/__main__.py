"""Experiments CLI (candidate contract mcl-experiment/0.1). JSON on stdout; exit 0 ok, 2 refused.

  python -m mcl_evaluation examples [NAME]                 the plans that come with MCL; with a name, that one, to copy and edit
  python -m mcl_evaluation plan DIR (--spec FILE | --example NAME) [--commit SHA]     seal the plan in a new folder
  python -m mcl_evaluation run DIR                         measure what is pending (evaluators of MCL)
  python -m mcl_evaluation pending DIR                     what is missing, in the form that `add` reads (results from outside)
  python -m mcl_evaluation add DIR FILE                    record results that somebody measured elsewhere
  python -m mcl_evaluation analyze DIR [--save]            the verdict by the rule of the plan; --save keeps it in result.json
  python -m mcl_evaluation reproduce DIR                   measure every recorded run again and compare; writes nothing
  python -m mcl_evaluation compare DIR DIR                 two experiments, or what keeps them from being compared
  python -m mcl_evaluation list ROOT                       every experiment of a folder, also the negative, null and broken ones
  python -m mcl_evaluation subject --db LIBRARY ID         the version of a capability, as a plan names it (read-only)
"""
import argparse, json, sys

import mcl_records as R
from mcl_core.errors import CoreError

from . import analysis, evaluators, examples, plans, runs


def _spec(a):
    spec = R.read(a.spec) if a.spec else _example(a.example)
    return {**spec, 'commit': a.commit} if a.commit else spec


def _example(name):
    if name not in examples.SPECS:
        raise R.RecordError('UNKNOWN_EXAMPLE', 'the names are: ' + ', '.join(examples.SPECS))
    return examples.SPECS[name]


def _subject(a):
    from mcl_core import Engine
    with Engine(a.db) as e:
        return R.subject(e.get_observation(a.id)['item'])


def run(argv=None):
    ap = argparse.ArgumentParser(prog='mcl_evaluation', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('examples').add_argument('name', nargs='?')
    p = sub.add_parser('plan'); p.add_argument('dir'); g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--spec'); g.add_argument('--example'); p.add_argument('--commit')
    for n in ('run', 'pending', 'reproduce'):
        sub.add_parser(n).add_argument('dir')
    p = sub.add_parser('add'); p.add_argument('dir'); p.add_argument('file')
    p = sub.add_parser('analyze'); p.add_argument('dir'); p.add_argument('--save', action='store_true')
    p = sub.add_parser('compare'); p.add_argument('first'); p.add_argument('second')
    sub.add_parser('list').add_argument('root')
    p = sub.add_parser('subject'); p.add_argument('--db', required=True); p.add_argument('id')
    a = ap.parse_args(argv)
    try:
        return {'examples': lambda: _example(a.name) if a.name else
                {'examples': {k: v['hypothesis'] for k, v in examples.SPECS.items()}, 'evaluators': {k: v.about for k, v in evaluators.LOCAL.items()}},
                'plan': lambda: runs.create(a.dir, plans.make(_spec(a))), 'run': lambda: runs.run(a.dir), 'pending': lambda: runs.pending(a.dir),
                'reproduce': lambda: runs.reproduce(a.dir), 'add': lambda: runs.add(a.dir, R.read(a.file)),
                'analyze': lambda: (analysis.save if a.save else analysis.analyze)(a.dir), 'compare': lambda: analysis.compare(a.first, a.second),
                'list': lambda: analysis.listing(a.root), 'subject': lambda: _subject(a)}[a.cmd]()
    except R.RecordError as e:
        return {'error': {'code': e.code, 'message': str(e).split(': ', 1)[1]}}
    except CoreError as e:
        return {'error': {'code': e.code, 'message': str(e)}}
    except Exception as e:                     # unexpected: typed, without internals or paths
        return {'error': {'code': 'INTERNAL', 'message': type(e).__name__}}


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    out = run(argv)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 2 if 'error' in out else 0


if __name__ == '__main__':
    sys.exit(main())
