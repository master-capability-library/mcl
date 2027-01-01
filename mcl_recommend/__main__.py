"""Explainable recommendations. JSON on stdout (show and --text: plain text in Spanish).
Exit 0 ok, 1 the record does not hold or could not be checked whole, 2 refused.

  python -m mcl_recommend propose LIBRARY "need" [conditions] [--also "key words"]... [--evidence FILE]... [--experience STORE]
                          [--at TIME] [--out NEW_FILE] [--text]
                                              which capabilities could serve, why, what is unknown, or that MCL abstains
  python -m mcl_recommend seal    DRAFT NEW_FILE
                                              the digest for a record that an agent or a person wrote; it checks only the form
  python -m mcl_recommend check   RECORD LIBRARY [--evidence FILE]... [--experience STORE]
                                              is every citation true here, and is nothing hidden? Point by point
  python -m mcl_recommend show    RECORD [--library LIBRARY]
                                              the record for a person; with the library, also where each copy came from
  python -m mcl_recommend demo    NEW_FOLDER  the whole path with synthetic data: propose, an agent, check
  python -m mcl_recommend demo    NEW_FOLDER --versions [--text]
                                              three capabilities with one name, and evidence for only one version

Conditions MCL can check: --kind, --domain, --snapshot, --license-declared, --version-identified, --no-risk-signals,
--require review|experiment|experience (evidence for that exact version), --accept-signal NAME (text with that injection
signal is left out otherwise). --condition "text" keeps one that MCL cannot check, and says so.

Nothing is installed, sent or stored. The need is written only in the file you name with --out.
"""
import argparse, json, sqlite3, sys

import mcl_records as R
from mcl_core.errors import CoreError
from mcl_experience.store import ExperienceError, Store
from mcl_library.__main__ import NOTICE
from mcl_library.exchange import ExchangeError

from . import FORMAT, build as b, check as ck, shape, show

SAVED = 'El archivo contiene tu necesidad tal como la escribiste, tus condiciones y, si la usaste, la cuenta de tu experiencia local. ' \
        'Está solo donde lo pediste; revísalo antes de compartirlo.'


def _store(path):
    if path is None:
        return None
    s = Store(path)
    s.status()                                              # refuses here a file that is not a store
    if not s.path.is_file():
        raise ExperienceError('there is no experience store with that name')
    return s


def _formed(path):
    """A record that is whole and has the shape of the contract, or RecordError."""
    r = R.read(path)
    if r.get('format') != FORMAT or shape.problems(r):
        raise R.RecordError('BAD_RECORD', f'the file is not a recommendation of format {FORMAT}; "check" says where')
    if not R.intact(r):
        raise R.RecordError('NOT_INTACT', 'the recommendation changed after it was sealed; it is not shown')
    return r


def _propose(a):
    c = {'kinds': a.kind, 'domains': a.domain, 'snapshots': a.snapshot, 'license_declared': a.license_declared, 'version_identified': a.version_identified,
         'no_risk_signals': a.no_risk_signals, 'accept_text_signals': a.accept_signal or [], 'require': a.require or [], 'limit': a.limit}
    r = b.build(a.library, a.need, constraints=c, reformulations=a.also or (), conditions=a.condition or (), evidence=[R.read(f) for f in a.evidence or ()],
                store=_store(a.experience), made_at=a.at)
    saved = None
    if a.out:
        saved = {'file_sha256': R.write_new(a.out, R.dumps(r), 'recommendation'), 'warning': SAVED}
    if a.text:
        return show.render(r) + (SAVED + '\n' if saved else '')
    return {'operation': 'propose', 'recommendation': r, 'saved': saved}


def _seal(a):
    draft = R.read(a.draft)
    draft.pop('digest', None)                               # the one of the record it was copied from
    r = R.seal(draft)
    bad = shape.problems(r)
    if bad:
        return {'error': {'code': 'BAD_RECORD', 'message': 'the draft does not have the shape of the contract', 'problems': [{'code': c, 'where': w} for c, w in bad[:50]]}}
    return {'operation': 'seal', 'digest': r['digest'], 'file_sha256': R.write_new(a.out, R.dumps(r), 'recommendation'), 'warning': SAVED,
            'next': 'python -m mcl_recommend check says whether it holds; a seal does not'}


def _run(a):
    if a.cmd == 'propose':
        return _propose(a)
    if a.cmd == 'seal':
        return _seal(a)
    if a.cmd == 'show':
        r = _formed(a.record)
        return show.render(r, show.origins(a.library, r) if a.library else None)
    if a.cmd == 'demo':
        if a.text and not a.versions:
            raise R.RecordError('OPTIONS', '--text goes with --versions')
        if a.versions:
            from . import demo_versions
            return demo_versions.run(a.folder, a.text)
        from . import demo
        return demo.run(a.folder)
    return ck.check(R.read(a.record), a.library, evidence=[R.read(f) for f in a.evidence or ()], store=_store(a.experience))


def run(argv=None):
    ap = argparse.ArgumentParser(prog='mcl_recommend', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('propose'); p.add_argument('library'); p.add_argument('need')
    for name in ('--also', '--condition', '--kind', '--domain', '--snapshot', '--accept-signal', '--evidence'):
        p.add_argument(name, action='append')
    p.add_argument('--require', action='append', choices=b.REQUIRE)
    for name in ('--license-declared', '--version-identified', '--no-risk-signals', '--text'):
        p.add_argument(name, action='store_true')
    p.add_argument('--limit', type=int, default=b.DEFAULTS['limit']); p.add_argument('--experience'); p.add_argument('--at'); p.add_argument('--out')
    s = sub.add_parser('seal'); s.add_argument('draft'); s.add_argument('out', metavar='new_file')
    c = sub.add_parser('check'); c.add_argument('record'); c.add_argument('library'); c.add_argument('--evidence', action='append'); c.add_argument('--experience')
    w = sub.add_parser('show'); w.add_argument('record'); w.add_argument('--library')
    d = sub.add_parser('demo'); d.add_argument('folder', metavar='new_folder'); d.add_argument('--versions', action='store_true'); d.add_argument('--text', action='store_true')
    a = ap.parse_args(argv)
    try:
        return _run(a)
    except (R.RecordError, CoreError) as exc:
        return {'error': {'code': exc.code, 'message': str(exc)}}
    except (ExperienceError, ExchangeError) as exc:
        return {'error': {'code': 'REFUSED', 'message': str(exc)}}
    except sqlite3.Error:
        return {'error': {'code': 'UNAVAILABLE', 'message': 'the library or the store is in use or cannot be read; repeat later'}}
    except Exception as exc:  # unexpected: typed, without internals or paths
        return {'error': {'code': 'INTERNAL', 'message': type(exc).__name__}}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    out = run()
    if isinstance(out, str):
        sys.stdout.write(out)
        return 0
    out['notice'] = NOTICE
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 2 if 'error' in out else 1 if out.get('ok') is False else 0


if __name__ == '__main__':
    sys.exit(main())
