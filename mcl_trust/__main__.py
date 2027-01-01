"""Review sheets, one version at a time. JSON on stdout; exit 0 ok, 1 the review does not hold for what the library has, 2 refused.

  python -m mcl_trust points                                          the points of a review and the states they can have
  python -m mcl_trust sheet    LIBRARY ID [--review FILE ...] [--text]
                                                                      what is known, declared and not checked of a version
  python -m mcl_trust template LIBRARY ID --out ANSWERS               a file to fill in, with every point NOT_CHECKED
  python -m mcl_trust record   LIBRARY ID --from ANSWERS --out REVIEW a sealed review; never overwrites a file
  python -m mcl_trust verify   REVIEW LIBRARY                         is it whole, and is it about what the library has now

A review is what a person or an agent declares. Nothing here approves, installs or runs a capability.
"""
import argparse, json, sqlite3, sys

import mcl_records as R
from mcl_core import Engine
from mcl_core.errors import CoreError, NotFound
from mcl_library.exchange import ExchangeError

from . import review as rv, sheet as sh, view


def _item(library, observation_id):
    with Engine(library) as e:
        return e.get_observation(observation_id)['item']


def _verify(a):
    try:
        record = rv.check(R.read(a.review))
    except R.RecordError as exc:
        if exc.code in ('UNREADABLE', 'TOO_LARGE'):
            raise
        return {'applies': False, 'problems': [exc.code], 'message': str(exc)}       # nothing it says is repeated
    i = record['subject']['observation_id']
    try:
        item = _item(a.library, i)
    except NotFound:
        item = None
    return sh.verify(record, item, sh.place(a.library, i) if item else None)


def _run(a):
    if a.cmd == 'points':
        return {'points': rv.POINTS, 'states': list(rv.STATES), 'notes': list(sh.NOTES)}
    if a.cmd == 'verify':
        return _verify(a)
    item = _item(a.library, a.id)
    if a.cmd == 'sheet':
        s = sh.build(item, [R.read(f) for f in a.review or ()], sh.place(a.library, a.id))
        return view.text(s) if a.text else s
    if a.cmd == 'template':
        R.write_new(a.out, R.dumps(rv.template(R.subject(item))), 'answers')
        return {'written': True, 'next': 'fill in the points you looked at, leave the rest as NOT_CHECKED, and run "python -m mcl_trust record"'}
    record = rv.build(R.subject(item), R.read(a.answers))
    file_sha = R.write_new(a.out, R.dumps(record), 'review')
    return {'digest': record['digest'], 'file_sha256': file_sha, 'subject': record['subject'], 'summary': rv.by_state(record)}


def run(argv=None):
    ap = argparse.ArgumentParser(prog='mcl_trust', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('points')
    for name in ('sheet', 'template', 'record'):
        p = sub.add_parser(name); p.add_argument('library'); p.add_argument('id')
        if name == 'sheet':
            p.add_argument('--review', action='append', metavar='FILE'); p.add_argument('--text', action='store_true')
        else:
            p.add_argument('--out', required=True)
        if name == 'record':
            p.add_argument('--from', dest='answers', required=True, metavar='ANSWERS')
    v = sub.add_parser('verify'); v.add_argument('review'); v.add_argument('library')
    try:
        return _run(ap.parse_args(argv))
    except (R.RecordError, CoreError) as exc:
        return {'error': {'code': exc.code, 'message': str(exc)}}
    except ExchangeError as exc:
        return {'error': {'code': 'REFUSED', 'message': str(exc)}}
    except sqlite3.Error:
        return {'error': {'code': 'UNAVAILABLE', 'message': 'the library is in use or cannot be read; repeat later'}}
    except Exception as exc:  # unexpected: typed, without internals or paths
        return {'error': {'code': 'INTERNAL', 'message': type(exc).__name__}}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    out = run()
    if isinstance(out, str):
        sys.stdout.write(out)
        return 0
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 2 if 'error' in out else 1 if out.get('applies') is False else 0


if __name__ == '__main__':
    sys.exit(main())
