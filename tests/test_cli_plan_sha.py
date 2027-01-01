"""F05-004-R1, block D (finding F-11, T-10): `--apply` needs `--plan-sha` in both CLI imports, and the plan covers every
field that would be written, so an apply only writes exactly what the preview showed.

Synthetic SKILL.md packages and exchanges (from the DEMO library) in temporary folders. Refusals are checked by their
typed reason and by the library being unchanged (row counts of every table an import writes).
"""
import contextlib, gzip, hashlib, io, json, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_library import exchange as ex, library as L, skills_import as si  # noqa: E402
from mcl_library import __main__ as cli  # noqa: E402

KINDS = ('import', 'import-exchange')
TABLES = ('observations', 'source_files', 'hashes', 'import_errors', 'search_fts')


def skill(root, rel, name, desc, ver='1.0', lic='MIT'):
    d = Path(root) / rel; d.mkdir(parents=True, exist_ok=True)
    (d / 'SKILL.md').write_text(f'---\nname: {name}\ndescription: {desc}\nversion: {ver}\nlicense: {lic}\n---\nBody of {name}.\n',
                                encoding='utf-8')
    return d


def state(lib):
    c = sqlite3.connect(Path(lib).resolve().as_uri() + '?mode=ro', uri=True)
    try:
        return {t: c.execute(f'SELECT count(*) FROM {t}').fetchone()[0] for t in TABLES}
    finally:
        c.close()


def reforge(d, edit):
    """Edit the records of an exchange and recompute its manifest hashes: the result is internally consistent."""
    gz = Path(d) / 'records.jsonl.gz'
    recs = [json.loads(x) for x in gzip.decompress(gz.read_bytes()).decode('utf-8').splitlines()]
    recs = edit(recs)
    raw = ''.join(json.dumps(r, ensure_ascii=False, sort_keys=True) + '\n' for r in recs).encode('utf-8')
    gz.write_bytes(gzip.compress(raw))
    man = json.loads((Path(d) / 'manifest.json').read_text(encoding='utf-8'))
    man.update(records=len(recs), records_sha256=hashlib.sha256(raw).hexdigest(),
               gz_sha256=hashlib.sha256(gz.read_bytes()).hexdigest())
    (Path(d) / 'manifest.json').write_text(json.dumps(man, indent=1), encoding='utf-8')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.lib = self.tmp / 'lib.sqlite'; L.create(self.lib)
        self.src = self.tmp / 'src'
        skill(self.src, 'alpha', 'alpha', 'first tool'); skill(self.src, 'beta', 'beta', 'second tool')
        demo = self.tmp / 'demo.sqlite'
        with contextlib.redirect_stdout(io.StringIO()):
            cli.run(['demo', str(demo)])
        self.x = self.tmp / 'x'; ex.export(demo, self.x)

    def target(self, kind):
        return self.src if kind == 'import' else self.x

    def run_cli(self, *argv):
        return cli.run([str(a) for a in argv])

    def preview(self, kind, target=None):
        r = self.run_cli(kind, target or self.target(kind), '--library', self.lib)
        self.assertNotIn('error', r, r)
        return r

    def apply(self, kind, *plan_args, target=None):
        return self.run_cli(kind, target or self.target(kind), '--library', self.lib, '--apply', *plan_args)

    def refused(self, kind, reason, *plan_args, target=None):
        before = state(self.lib)
        r = self.apply(kind, *plan_args, target=target)
        self.assertEqual(r.get('error', {}).get('code'), 'REFUSED', r)
        self.assertEqual(state(self.lib), before, 'the library changed although the apply was refused')
        if reason is not None:
            self.assertEqual(r['error'].get('reason'), reason, r['error'])
        return r


class PlanShaArgument(Base):
    def test_apply_without_plan_sha_is_refused(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.refused(kind, 'PLAN_SHA_REQUIRED')
                self.refused(kind, 'PLAN_SHA_REQUIRED', '--plan-sha', '')

    def test_malformed_plan_sha_is_refused(self):
        for kind in KINDS:
            plan = self.preview(kind)['plan_sha256']
            bad = ['abc', 'g' * 64, plan[:-1], plan + '0', ' ' + plan, plan + '\n']
            if plan.upper() != plan:
                bad.append(plan.upper())
            for value in bad:
                with self.subTest(kind=kind, value=repr(value[:8]), n=len(value)):
                    self.refused(kind, 'PLAN_SHA_FORMAT', '--plan-sha', value)

    def test_plan_of_another_preview_is_refused(self):
        other = self.tmp / 'other'; skill(other, 'gamma', 'gamma', 'third tool')
        other_plan = self.preview('import', target=other)['plan_sha256']
        for kind in KINDS:
            with self.subTest(kind=kind):
                self.refused(kind, 'PLAN_SHA_MISMATCH', '--plan-sha', other_plan)

    def test_repeated_plan_sha_is_refused_even_if_equal(self):
        for kind in KINDS:
            plan = self.preview(kind)['plan_sha256']
            with self.subTest(kind=kind):
                self.refused(kind, 'PLAN_SHA_DUPLICATE', '--plan-sha', plan, '--plan-sha', plan)
                self.refused(kind, 'PLAN_SHA_DUPLICATE', '--plan-sha', '0' * 64, '--plan-sha', plan)


class ChangedSincePreview(Base):
    def test_package_added_removed_or_changed(self):
        plan = self.preview('import')['plan_sha256']
        skill(self.src, 'gamma', 'gamma', 'added after the preview')
        self.refused('import', 'PLAN_SHA_MISMATCH', '--plan-sha', plan)
        shutil.rmtree(self.src / 'gamma')
        (self.src / 'beta').rename(self.tmp / 'beta_away')
        self.refused('import', 'PLAN_SHA_MISMATCH', '--plan-sha', plan)
        (self.tmp / 'beta_away').rename(self.src / 'beta')
        skill(self.src, 'alpha', 'alpha', 'description edited after the preview')
        self.refused('import', 'PLAN_SHA_MISMATCH', '--plan-sha', plan)
        skill(self.src, 'alpha', 'alpha', 'first tool')
        (self.src / 'alpha' / 'extra.txt').write_text('a file added to the package', encoding='utf-8')
        self.refused('import', 'PLAN_SHA_MISMATCH', '--plan-sha', plan)
        (self.src / 'alpha' / 'extra.txt').unlink()
        r = self.apply('import', '--plan-sha', plan)  # back to the previewed content: the same plan applies
        self.assertEqual(r.get('inserted'), 2, r)

    def test_exchange_edited_with_consistent_hashes_is_refused(self):
        """The defect: the old plan covered only (source_id, package_sha256), so edited names, summaries, licenses,
        signals or paths of an internally consistent exchange still matched the preview and were written."""
        plan = self.preview('import-exchange')['plan_sha256']
        edits = {'name': 'Renamed after the preview', 'summary': 'another summary', 'license': 'GPL-3.0',
                 'declared_ref': '9.9', 'signals': ['static:network_url'], 'path': 'elsewhere/SKILL.md'}
        for field, value in edits.items():
            with self.subTest(field=field):
                d = self.tmp / f'x_{field}'; shutil.copytree(self.x, d)
                reforge(d, lambda recs: [dict(recs[0], **{field: value})] + recs[1:])
                self.assertNotEqual(self.preview('import-exchange', target=d)['plan_sha256'], plan)
                self.refused('import-exchange', 'PLAN_SHA_MISMATCH', '--plan-sha', plan, target=d)

    def test_altered_manifest_is_refused(self):
        plan = self.preview('import-exchange')['plan_sha256']
        for key, value in (('records', 99), ('records_sha256', '0' * 64), ('gz_sha256', '0' * 64)):
            with self.subTest(key=key):
                d = self.tmp / f'm_{key}'; shutil.copytree(self.x, d)
                man = json.loads((d / 'manifest.json').read_text(encoding='utf-8')); man[key] = value
                (d / 'manifest.json').write_text(json.dumps(man), encoding='utf-8')
                self.refused('import-exchange', None, '--plan-sha', plan, target=d)


class ApplyBehaviour(Base):
    def test_positive_control_both_commands(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                pre = self.preview(kind)
                r = self.apply(kind, '--plan-sha', pre['plan_sha256'])
                self.assertNotIn('error', r, r)
                self.assertEqual(r['inserted'], pre['counts']['accepted'])
        c = sqlite3.connect(self.lib)
        try:
            names = {n for (n,) in c.execute("SELECT name FROM observations WHERE snapshot='local'")}
        finally:
            c.close()
        self.assertTrue({'alpha', 'beta'} <= names)

    def test_idempotent_repeat(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                plan = self.preview(kind)['plan_sha256']
                first = self.apply(kind, '--plan-sha', plan)
                self.assertGreater(first['inserted'], 0)
                after_first = state(self.lib)
                again = self.apply(kind, '--plan-sha', plan)
                self.assertEqual((again['inserted'], len(again['already_present'])), (0, first['inserted']))
                self.assertEqual(state(self.lib), after_first)

    def test_duplicates_in_the_source(self):
        d = self.tmp / 'x_dup'; shutil.copytree(self.x, d)
        reforge(d, lambda recs: recs + [recs[0]])
        pre = self.preview('import-exchange', target=d)
        self.assertEqual([r['reason'] for r in pre['rejected']], ['DUPLICATE_IN_EXCHANGE'])
        r = self.apply('import-exchange', '--plan-sha', pre['plan_sha256'], target=d)
        self.assertEqual((r['inserted'], r['rejected']), (pre['counts']['accepted'], 1))
        same = self.tmp / 'same'
        skill(same, 'one', 'tool', 'identical package'); skill(same, 'two', 'tool', 'identical package')
        pre2 = self.preview('import', target=same)
        self.assertEqual(pre2['counts']['accepted'], 2)
        self.assertTrue(all('same_content_as' in a for a in pre2['accepted']))
        self.assertEqual(self.apply('import', '--plan-sha', pre2['plan_sha256'], target=same)['inserted'], 2)

    def test_failure_midway_leaves_no_partial_rows(self):
        """The failure used to come from a trigger; since S01 a library with one is refused before anything is written."""
        real, inserted = sqlite3.connect, []

        class FailsAtTheSecondRow(sqlite3.Connection):
            def execute(self, sql, *a):
                if sql.startswith('INSERT INTO observations'):
                    if inserted:
                        inserted.append('failed')
                        raise sqlite3.IntegrityError('injected')
                    inserted.append('written')
                return super().execute(sql, *a)
        for kind in KINDS:
            with self.subTest(kind=kind):
                plan = self.preview(kind)['plan_sha256']
                before = state(self.lib); inserted.clear()
                with mock.patch.object(L.sqlite3, 'connect', lambda *a, **k: real(*a, **{'factory': FailsAtTheSecondRow, **k})):
                    r = self.apply(kind, '--plan-sha', plan)
                self.assertIn('error', r)
                self.assertEqual(inserted, ['written', 'failed'])
                self.assertEqual(state(self.lib), before, 'rows of a failed apply were left behind')
        r = self.apply('import', '--plan-sha', self.preview('import')['plan_sha256'])
        self.assertEqual(r.get('inserted'), 2, r)

    def test_validation_and_consumption_use_the_same_report(self):
        """apply(plan_sha=...) recomputes the plan from the report it writes: a report changed after the check is refused."""
        report = si.scan(self.src, label='src')
        plan = report['plan_sha256']
        report['accepted'][0]['name'] = 'changed between the check and the write'
        before = state(self.lib)
        c = L.open_for_write(self.lib)
        try:
            with self.assertRaises(si.PlanShaError) as cm:
                si.apply(c, report, plan_sha=plan)
        finally:
            c.close()
        self.assertEqual(cm.exception.reason, 'PLAN_SHA_MISMATCH')
        self.assertEqual(state(self.lib), before)

    def test_help_says_plan_sha_is_required(self):
        self.assertEqual(cli.__doc__.count('[--apply --plan-sha SHA]'), 2)
        for kind in KINDS:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                cli.run([kind, '--help'])
            self.assertIn('required with --apply', out.getvalue())


if __name__ == '__main__':
    unittest.main(verbosity=1)
