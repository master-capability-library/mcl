"""Voluntary contributions. JSON on stdout; exit 0 ok, 1 the preview is blocked, 2 refused or error. MCL never sends the file.

  python -m mcl_community prepare LIBRARY ID [ID ...] [--record FILE.json ...] [--author NAME]
                                                             preview, writes nothing: every field that would leave, what stays
                                                             and why, warnings, and plan_sha256
  python -m mcl_community export  LIBRARY ID [ID ...] [--record ...] [--author NAME] --plan-sha SHA --out NEW.zip
                                                             writes the package that was reviewed, or nothing (never overwrites)
  python -m mcl_community verify  PACKAGE.zip                 for whoever receives it: extracts nothing
  python -m mcl_community receive PACKAGE.zip LIBRARY         preview of what would enter: new, already present, conflict
  python -m mcl_community unpack  PACKAGE.zip NEW_FOLDER      writes the files of a verified package in a new folder, so that
                                                             "python -m mcl_library import-exchange NEW_FOLDER/exchange" reads it

ID is one capability you imported (mcl:obs:local:...). There is no option for "everything". --record takes one sealed
mcl-review/0.1 or mcl-experiment/0.1. Names that must not leave go in MCL_COMMUNITY_PRIVATE_NAMES, separated by ';': they are
searched, never stored and never repeated.
"""
import argparse, json, sys

from . import NOTICE, CommunityError, flow


def run(argv=None):
    ap = argparse.ArgumentParser(prog='mcl_community', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('prepare', 'export'):
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument('library'); p.add_argument('id', nargs='+')
        p.add_argument('--record', action='append', default=[], metavar='FILE.json')
        p.add_argument('--author', help='written in the package as you give it; without it the package says that nobody signed it')
        if name == 'export':
            p.add_argument('--plan-sha', action='append'); p.add_argument('--out', required=True, metavar='NEW.zip')
    sub.add_parser('verify').add_argument('package')
    r = sub.add_parser('receive'); r.add_argument('package'); r.add_argument('library')
    u = sub.add_parser('unpack'); u.add_argument('package'); u.add_argument('folder')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'prepare':
            return flow.prepare(a.library, a.id, a.record, a.author)
        if a.cmd == 'export':
            return flow.export(a.library, a.id, a.out, a.plan_sha, a.record, a.author)
        if a.cmd == 'verify':
            return flow.verify(a.package)
        if a.cmd == 'receive':
            return flow.receive(a.package, a.library)
        return flow.unpack(a.package, a.folder)
    except CommunityError as e:
        return {'error': {'code': 'REFUSED', 'reason': e.code, 'message': str(e)}}
    except Exception as e:                   # unexpected: typed, without internals or paths
        return {'error': {'code': 'INTERNAL', 'message': type(e).__name__}}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    out = run()
    out['notice'] = NOTICE
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 2 if 'error' in out else 1 if out.get('status') == 'BLOCKED' else 0


if __name__ == '__main__':
    sys.exit(main())
