"""S01 (R09): experience that can be reused (`recall`), an export that can be checked (`verify-export`) and a deletion that
checks itself, inside contract mcl-experience/0.1 (no change of schema or of export format). Opt-in as before: with
recording off nothing is written, and withdrawing consent stops a record that was already on its way.
"""
import json, os, sqlite3, subprocess, sys, threading, time, unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent)]  # `python -I` does not add the folder of the script
from s01_core_support import ROOT, Tmp, killed_before_commit, run_cli, sha, tree
from mcl_experience import __main__ as cli
from mcl_experience import store as mod
from mcl_experience.store import ExperienceError, Store

A, B = 'mcl:obs:local:L-aaaaaaaaaaaaaaaaaaaaaaaa', 'mcl:obs:local:L-bbbbbbbbbbbbbbbbbbbbbbbb'


class Base(Tmp):
    def setUp(self):
        super().setUp()
        self.f = self.tmp / 'exp con espacios#1.sqlite'
        self.s = Store(self.f)

    def cli(self, *args):
        return cli.run(['--store', str(self.f), *map(str, args)])

    def fill(self):
        s = self.s
        s.enable('uno'); s.enable('dos')
        s.record('uno', 'considered', B, actor='agent')
        s.record('uno', 'used', A, actor='agent', authorized_by_user=True, capability_version='1.0')
        s.record('uno', 'outcome', A, actor='agent', result='helped', evidence='test_passed', capability_version='1.0', note='NOTA-UNO-UNICA')
        s.record('uno', 'outcome', A, actor='user', result='helped', evidence='user_statement', capability_version='1.0')
        s.record('uno', 'outcome', A, actor='agent', result='not_helped', evidence='measured', capability_version='2.0')
        s.record('uno', 'error', A, actor='agent')
        s.record('dos', 'outcome', A, actor='agent', result='helped', evidence='agent_assessment', capability_version='2.0', note='NOTA-DOS-UNICA')


class Recall(Base):
    def test_what_is_known_per_capability_and_version_most_recent_first(self):
        self.fill()
        before = sha(self.f)
        code, out, err = run_cli('mcl_experience', '--store', self.f, 'recall', '--project', 'uno')
        self.assertEqual((code, err), (0, ''))
        self.assertEqual([(c['observation_id'], c['capability_version'], c['events']) for c in out['capabilities']],
                         [(A, None, 1), (A, '2.0', 1), (A, '1.0', 3), (B, None, 1)])
        one = out['capabilities'][2]
        self.assertEqual(one['kinds'], {'outcome': 2, 'used': 1})
        self.assertEqual(one['demonstrated'], {'helped': 1})                 # test_passed and measured only
        self.assertEqual(one['declared'], {'helped': 1})                     # statements and assessments, never added to the above
        self.assertEqual((out['total'], out['returned'], out['truncated']), (4, 4, False))
        self.assertIn('not a ranking', out['note'])
        self.assertNotIn('NOTA-', json.dumps(out))
        self.assertEqual(one['notes'], 1)
        self.assertEqual(sha(self.f), before)

    def test_the_version_at_hand_separates_what_applies_to_it(self):
        self.fill()
        out = self.cli('recall', '--obs', A, '--version', '1.0')
        self.assertEqual({c['capability_version']: c['applies'] for c in out['capabilities']},
                         {'1.0': 'same_version', '2.0': 'other_version', None: 'version_unknown'})
        self.assertNotIn('applies', self.cli('recall', '--obs', A)['capabilities'][0])
        self.assertEqual(self.cli('recall', '--version', '1.0')['error']['code'], 'REFUSED')   # a version of what?
        self.assertEqual(self.cli('recall', '--obs', A, '--version', 'dos palabras')['error']['code'], 'REFUSED')
        self.assertEqual(self.cli('recall', '--obs', 'nada')['error']['code'], 'REFUSED')

    def test_all_projects_together_and_bounded(self):
        self.fill()
        out = self.cli('recall', '--limit', 2)
        self.assertEqual((out['total'], out['returned'], out['truncated']), (4, 2, True))
        self.assertEqual((out['capabilities'][0]['capability_version'], out['capabilities'][0]['projects']), ('2.0', 2))

    def test_memory_off_answers_empty_and_creates_nothing(self):
        out = self.cli('recall')
        self.assertEqual((out['capabilities'], out['total']), ([], 0))
        self.assertEqual(os.listdir(self.tmp), [])


class VerifyExport(Base):
    def setUp(self):
        super().setUp()
        self.fill()
        self.x = self.tmp / 'x.json'
        self.s.export(self.x, project='uno')

    def bad(self, data, says):
        p = self.tmp / 'bad.json'; p.write_bytes(data)
        out = self.cli('verify-export', p)
        self.assertEqual(out.get('error', {}).get('code'), 'REFUSED', out)
        self.assertIn(says, out['error']['message'])
        self.assertNotIn('NOTA-', json.dumps(out))

    def test_a_complete_export_that_covers_the_store(self):
        before = tree(self.tmp)
        code, out, err = run_cli('mcl_experience', '--store', self.f, 'verify-export', self.x)
        self.assertEqual((code, err), (0, ''))
        self.assertEqual((out['valid'], out['events'], out['project'], out['sha256']), (True, 6, 'uno', sha(self.x)))
        self.assertEqual(out['store'], {'exists': True, 'same': 6, 'changed': 0, 'only_in_file': 0, 'only_in_store': 0})
        self.assertTrue(out['covers_store'])
        self.assertEqual(tree(self.tmp), before)

    def test_what_happened_after_the_export_is_visible(self):
        self.s.record('uno', 'considered', B, actor='user')
        out = self.cli('verify-export', self.x)
        self.assertEqual((out['store']['only_in_store'], out['covers_store']), (1, False))
        self.s.delete(project='uno')
        out = self.cli('verify-export', self.x)
        self.assertEqual((out['store']['only_in_file'], out['store']['only_in_store'], out['covers_store']), (6, 0, True))

    def test_an_event_edited_in_the_file_does_not_match(self):
        p = self.tmp / 'edited.json'
        p.write_bytes(self.x.read_bytes().replace(b'NOTA-UNO-UNICA', b'NOTA-OTRA-COSA'))
        out = self.cli('verify-export', p)
        self.assertEqual((out['valid'], out['store']['changed'], out['covers_store']), (True, 1, False))

    def test_empty_export_whole_store_and_absent_store(self):
        for i, project in enumerate((None, 'dos')):
            p = self.tmp / f'e{i}.json'; self.s.export(p, project=project)
            self.assertTrue(self.cli('verify-export', p)['covers_store'])
        nobody = Store(self.tmp / 'nobody.sqlite')
        p = self.tmp / 'none.json'; nobody.export(p)
        out = nobody.verify_export(p)
        self.assertEqual((out['valid'], out['events'], out['store'], out['covers_store']), (True, 0, {'exists': False}, None))
        self.assertFalse(nobody.path.exists())

    def test_cut_altered_or_foreign_files_are_refused(self):
        good = self.x.read_bytes()
        lines = good.split(b'\n')
        self.bad(good[:len(good) // 2], 'line')
        self.bad(b'\n'.join(lines[:2] + lines[3:]), 'count')                        # one event removed
        self.bad(good.replace(b'"count": 6', b'"count": 5'), 'count')
        self.bad(good + b'{}\n', 'after')
        self.bad(b'\n'.join([lines[0], lines[2], lines[1]] + lines[3:]), 'order')
        self.bad(good.replace(b'"kind": "used"', b'"kind": "loved"'), 'contract')
        self.bad(good.replace(b'"authorized_by_user": 1', b'"authorized_by_user": null'), 'contract')
        self.bad(good.replace(b'"actor": "user"', b'"actor": "user", "extra": 1'), 'contract')
        self.bad(good.replace(b'"actor": "user"', b'"actor": "user", "actor": "agent"'), 'line')
        self.bad(good.replace(b'"project": "uno", "kind"', b'"project": "dos", "kind"', 1), 'project')
        self.bad(good.replace(b'export/2', b'export/1'), 'format')
        for field, value in (('kind', b'[]'), ('actor', b'{}'), ('result', b'[]'), ('evidence', b'{}'), ('note', b'7'), ('at', b'null'),
                             ('observation_id', b'[]'), ('capability_version', b'{}'), ('project', b'[]'), ('id', b'true'), ('id', b'1.0')):
            with self.subTest(field=field, value=value):
                event = json.loads(lines[1][:-1])
                hostile = json.dumps({**event, field: 'HERE'}, ensure_ascii=False).encode().replace(b'"HERE"', value) + b','
                self.bad(b'\n'.join([lines[0], hostile, *lines[2:]]), 'line 2')
        self.bad(b'[' * 100_000, 'format')
        self.bad(b'', 'format')
        self.bad(b'\n'.join([lines[0], b'[' * 9000 + b',', *lines[1:]]), 'line')
        self.bad(b'\n'.join([lines[0], b'"' + b'x' * 200_000 + b'",', *lines[1:]]), 'line')
        for p in (self.tmp / 'absent.json', self.tmp):
            self.assertEqual(self.cli('verify-export', p)['error']['code'], 'REFUSED')


class DeleteChecksItself(Base):
    def test_the_refusal_without_yes_says_what_would_go(self):
        self.fill()
        before = sha(self.f)
        code, out, _ = run_cli('mcl_experience', '--store', self.f, 'delete', '--project', 'uno')
        self.assertEqual((code, out['error']['code']), (2, 'REFUSED'))
        self.assertIn('6 events', out['error']['message']); self.assertIn('--yes', out['error']['message'])
        self.assertIn('7 events', self.cli('delete', '--all')['error']['message'])
        self.assertEqual(sha(self.f), before)

    def test_the_result_is_checked_on_the_closed_file(self):
        self.fill()
        out = self.cli('delete', '--project', 'uno', '--yes')
        self.assertEqual((out['deleted_events'], out['verified']), (6, True))
        self.assertEqual(out['check'], {'events_left': 0, 'consent_left': 0, 'free_pages': 0, 'other_projects_unchanged': True})
        raw = self.f.read_bytes()
        self.assertNotIn(b'NOTA-UNO-UNICA', raw); self.assertIn(b'NOTA-DOS-UNICA', raw)
        self.assertEqual(os.listdir(self.tmp), [self.f.name])
        self.assertFalse(self.s.record('uno', 'considered', A, actor='user')['recorded'], 'consent went with the data')
        out = self.cli('delete', '--all', '--yes')
        self.assertEqual((out['deleted_events'], out['verified']), (1, True))
        self.assertNotIn(b'NOTA-DOS-UNICA', self.f.read_bytes())

    def test_a_project_that_does_not_exist_and_a_store_that_does_not_exist(self):
        self.assertEqual(self.cli('delete', '--all', '--yes')['deleted_events'], 0)
        self.assertEqual(os.listdir(self.tmp), [])
        self.fill()
        self.assertEqual(self.cli('delete', '--project', 'tres', '--yes')['deleted_events'], 0)
        self.assertEqual(self.s.status()['projects']['uno']['events'], 6)

    def test_if_compacting_fails_the_text_is_already_gone_and_the_user_is_told(self):
        """The rows were deleted and committed but VACUUM did not run: the text stayed readable in the file, and the
        command ended with a traceback."""
        self.fill()
        for i in range(300):
            self.s.record('uno', 'considered', A, actor='user', note=f'NOTA-UNO-UNICA {i} ' + 'x' * 300)
        real = sqlite3.connect

        class NoVacuum(sqlite3.Connection):
            def execute(self, sql, *a):
                if sql.strip().upper() == 'VACUUM':
                    raise sqlite3.OperationalError('synthetic: database or disk is full')
                return super().execute(sql, *a)
        with mock.patch.object(mod.sqlite3, 'connect', lambda *a, **k: real(*a, **{'factory': NoVacuum, **k})):
            out = self.cli('delete', '--project', 'uno', '--yes')
        self.assertEqual(out['error']['code'], 'REFUSED')
        self.assertIn('again', out['error']['message'])
        self.assertNotIn(b'NOTA-UNO-UNICA', self.f.read_bytes())
        again = self.cli('delete', '--project', 'uno', '--yes')
        self.assertEqual((again['deleted_events'], again['verified'], again['check']['free_pages']), (0, True, 0))


class ConsentHolds(Base):
    def test_an_empty_file_is_not_written_without_consent(self):
        """status, list, record and the rest created the whole schema in an empty file nobody had consented to."""
        self.f.write_bytes(b'')
        calls = {'status': lambda: self.s.status(), 'record': lambda: self.s.record('p', 'considered', A, actor='user'),
                 'list': lambda: self.s.events_page(), 'events': lambda: self.s.events(), 'summary': lambda: self.s.summary(A),
                 'recall': lambda: self.s.recall(), 'disable': lambda: self.s.disable('p'), 'delete': lambda: self.s.delete(everything=True)}
        for name, call in calls.items():
            with self.subTest(call=name):
                out = call()
                self.assertEqual(self.f.stat().st_size, 0, name)
                if name == 'record':
                    self.assertFalse(out['recorded'])
        self.assertTrue(self.s.enable('p')['recording'])

    def test_consent_cannot_be_withdrawn_between_its_check_and_the_record(self):
        """The check and the INSERT were two transactions: an event could be stored after `disable` had answered."""
        self.s.enable('p')
        outcome = []
        real = mod._now

        def now():
            other = sqlite3.connect(self.f, isolation_level=None, timeout=0)
            try:
                other.execute("UPDATE projects SET recording=0 WHERE label='p'"); outcome.append('withdrawn')
            except sqlite3.OperationalError:
                outcome.append('waits')
            finally:
                other.close()
            return real()
        with mock.patch.object(mod, '_now', now):
            r = self.s.record('p', 'considered', A, actor='user')
        self.assertEqual((outcome, r['recorded']), (['waits'], True))
        self.s.disable('p')
        before = sha(self.f)
        self.assertFalse(self.s.record('p', 'considered', A, actor='user')['recorded'])
        self.assertEqual(sha(self.f), before)

    def test_two_recorders_wait_for_each_other(self):
        """With a deferred transaction the second recorder could take the write lock between our check and our INSERT, which
        then failed at once (SQLite does not wait when both sides hold a read lock)."""
        self.s.enable('p')
        outcome, real, other = [], mod._now, sqlite3.connect(self.f, isolation_level=None, timeout=0)

        def now():
            try:
                other.execute('BEGIN IMMEDIATE'); outcome.append('went first')
            except sqlite3.OperationalError:
                outcome.append('waits')
            return real()
        try:
            with mock.patch.object(mod, '_now', now):
                r = self.s.record('p', 'considered', A, actor='user')
        finally:
            other.close()
        self.assertEqual((outcome, r['recorded']), (['waits'], True))

    def test_a_busy_store_is_an_error_of_the_cli_and_not_a_traceback(self):
        self.s.enable('p')
        w = sqlite3.connect(self.f, isolation_level=None); w.execute('BEGIN EXCLUSIVE')
        try:
            code, out, err = run_cli('mcl_experience', '--store', self.f, 'record', 'considered', A, '--project', 'p', '--actor', 'user')
        finally:
            w.execute('ROLLBACK'); w.close()
        self.assertEqual((code, err, out['error']['code']), (2, '', 'UNAVAILABLE'))
        self.assertNotIn(str(self.tmp), json.dumps(out))


class OnlyItsOwnStore(Base):
    """TRUST review: a database of somebody else with tables of the same names was taken for a store, and `delete --all`
    emptied them; a store of a later contract was read as this one."""

    def refused(self, says=''):
        before = self.f.read_bytes()
        for args in (('status',), ('list',), ('recall',), ('enable', '--project', 'p'), ('delete', '--all', '--yes'),
                     ('record', 'considered', A, '--project', 'p', '--actor', 'user')):
            with self.subTest(cmd=args[0]):
                out = self.cli(*args)
                self.assertEqual(out.get('error', {}).get('code'), 'REFUSED', out)
                self.assertIn(says, out['error']['message'])
                self.assertEqual(self.f.read_bytes(), before)

    def edit(self, sql):
        c = sqlite3.connect(self.f); c.executescript(sql); c.close()

    def test_a_foreign_database_with_tables_of_the_same_names(self):
        self.edit("CREATE TABLE events(id INTEGER PRIMARY KEY, project TEXT, t TEXT); CREATE TABLE projects(label TEXT);"
                  "CREATE TABLE meta(key TEXT, value TEXT); INSERT INTO meta VALUES('contract','mcl-experience/0.1');"
                  "INSERT INTO events VALUES(1,'x','agenda ajena'); INSERT INTO projects VALUES('x');")
        self.refused('not an MCL experience store')

    def test_a_later_contract_or_none(self):
        for sql in ("UPDATE meta SET value='mcl-experience/9.9 ZQX' WHERE key='contract'", "DELETE FROM meta WHERE key='contract'"):
            with self.subTest(sql=sql[:6]):
                self.f.unlink(missing_ok=True); self.fill(); self.edit(sql)
                self.refused('contract')
                self.assertNotIn('ZQX', json.dumps(self.cli('status')))

    def test_a_trigger_that_mcl_did_not_create(self):
        self.fill()
        self.edit("CREATE TRIGGER t AFTER DELETE ON events BEGIN INSERT INTO meta VALUES('kept' || OLD.id, OLD.note); END")
        self.refused('trigger')

    def test_a_database_without_tables_is_an_empty_file(self):
        self.edit('PRAGMA user_version=0; CREATE TABLE t(x); DROP TABLE t;')
        before = self.f.read_bytes(); self.assertTrue(before)
        self.assertFalse(self.s.status()['store_exists'])
        self.assertFalse(self.s.record('p', 'considered', A, actor='user')['recorded'])
        self.assertEqual(self.f.read_bytes(), before)
        with mock.patch.object(Store, '_identify', side_effect=[True, False]):     # it was a store at the first look only
            self.assertFalse(self.s.status()['store_exists'])
        self.assertEqual(self.f.read_bytes(), before)
        self.assertTrue(self.s.enable('p')['recording'])


class InterruptedWrite(Base):
    """TRUST review (E7): after a process died in the middle of a write, MCL never opened the store again. SQLite has to play
    back the -journal, and the first look at the file was read-only."""
    DELETE = "from mcl_experience.store import Store\nStore(sys.argv[2]).delete(project='uno')\n"
    journal = property(lambda self: Path(str(self.f) + '-journal'))

    def interrupted(self):
        self.fill()
        for i in range(120):
            self.s.record('uno', 'considered', A, actor='user', note=f'KEPT {i} ' + 'y ' * 200)
        killed_before_commit(self.DELETE, self.f)
        self.assertTrue(self.journal.stat().st_size, 'the case did not happen')

    def test_the_next_command_recovers_it_as_it_was_before_that_write(self):
        self.interrupted()
        pending = [self.f.read_bytes(), self.journal.read_bytes()]
        for args in (['status'], ['list', '--limit', 1], ['record', 'considered', A, '--project', 'uno', '--actor', 'user'],
                     ['delete', '--project', 'uno', '--yes'], ['enable', '--project', 'tres']):
            with self.subTest(first=args[0]):
                self.f.write_bytes(pending[0]); self.journal.write_bytes(pending[1])
                out = self.cli(*args)
                self.assertNotIn('error', out)
                self.assertFalse(self.journal.exists())
                if args[0] == 'delete':
                    self.assertEqual((out['deleted_events'], out['verified']), (126, True))
                else:
                    self.assertEqual(self.s.status()['projects']['uno']['events'], 126 + (args[0] == 'record'))

    def test_a_foreign_file_in_that_condition_is_left_as_it_is(self):
        self.interrupted()
        c = sqlite3.connect(self.f); c.execute("UPDATE meta SET value='mcl-experience/9.9' WHERE key='contract'"); c.commit(); c.close()
        c = sqlite3.connect(self.f, isolation_level=None)
        c.execute('PRAGMA cache_size=1'); c.execute('BEGIN IMMEDIATE'); c.execute('DELETE FROM events')
        pending = [self.f.read_bytes(), self.journal.read_bytes()]
        c.execute('ROLLBACK'); c.close()
        self.f.write_bytes(pending[0]); self.journal.write_bytes(pending[1])
        for args in (['status'], ['delete', '--all', '--yes'], ['enable', '--project', 'uno']):
            with self.subTest(cmd=args[0]):
                self.assertEqual(self.cli(*args)['error']['code'], 'REFUSED')
                self.assertEqual([self.f.read_bytes(), self.journal.read_bytes()], pending)

    def test_a_file_that_cannot_be_recognized_keeps_its_journal_and_the_user_is_told(self):
        self.interrupted()
        with mock.patch.object(Store, '_identify', side_effect=sqlite3.DatabaseError('synthetic: malformed')) as look:
            interrupted = sqlite3.OperationalError('synthetic'); interrupted.sqlite_errorcode = sqlite3.SQLITE_READONLY_ROLLBACK
            look.side_effect = [interrupted, sqlite3.DatabaseError('synthetic: malformed')]
            out = self.cli('status')
        self.assertEqual(out['error']['code'], 'REFUSED')
        self.assertIn('-journal', out['error']['message'])
        self.assertTrue(self.journal.exists())

    def test_a_first_enable_that_was_cut_short_can_be_repeated(self):
        killed_before_commit("from mcl_experience.store import Store\nStore(sys.argv[2]).enable('uno')\n", self.f)
        self.assertFalse(self.s.status()['store_exists'])
        self.assertTrue(self.s.enable('uno')['recording'])
        self.assertTrue(self.s.record('uno', 'considered', A, actor='user')['recorded'])

    def test_enable_waits_for_the_program_that_is_creating_the_store(self):
        other = sqlite3.connect(self.f, isolation_level=None)
        other.execute('BEGIN IMMEDIATE')
        for statement in mod.SCHEMA.split(';'):
            other.execute(statement)
        other.execute("INSERT INTO meta VALUES('contract',?)", (mod.CONTRACT,))
        self.assertEqual((self.f.stat().st_size, self.journal.exists()), (0, True))       # half created
        out = []
        t = threading.Thread(target=lambda: out.append(self.cli('enable', '--project', 'uno')))
        t.start(); time.sleep(0.5); other.execute('COMMIT'); other.close(); t.join(30)
        self.assertNotIn('error', out[0])
        self.assertEqual(list(self.s.status()['projects']), ['uno'])

    def test_several_programs_create_the_store_at_once(self):
        """A store that another process is creating is an empty file with a -journal: it is not a leftover."""
        code = ('import os, sys, time\nsys.path[:0] = [sys.argv[1]]\nfrom mcl_experience.store import Store\n'
                'while not os.path.exists(sys.argv[3]): time.sleep(0.001)\n'
                'Store(sys.argv[2]).enable(sys.argv[4])\n')
        for turn in range(4):
            f, go = self.tmp / f'{turn}.sqlite', self.tmp / f'{turn}.go'
            ps = [subprocess.Popen([sys.executable, '-I', '-B', '-c', code, str(ROOT), str(f), str(go), f'p{i}'],
                                   stderr=subprocess.PIPE) for i in range(6)]
            time.sleep(0.6); go.touch()
            errors = [p.communicate(timeout=60)[1].decode('utf-8', 'replace').strip().splitlines()[-1:] for p in ps]
            self.assertEqual([e for e in errors if e], [])
            self.assertEqual(sorted(Store(f).status()['projects']), [f'p{i}' for i in range(6)])


class NotesThatLookPrivate(Base):
    KEYS = ('AK' + 'IA' + 'Q3EXAMPLE7EXAMPL', 'sk' + '-ant-api03-' + 'Ab3' * 20, 'sk' + '-proj-' + 'Ab3' * 20,
            'github' + '_pat_' + 'Ab3' * 20, 'token ' + 'Ab3' * 14)                     # synthetic, with the public shape
    PATHS = ('D:/clientes/contrato.docx', 'see /srv/clients/one', 'in ../private/x', '\\\\server\\share')

    def test_they_are_refused_and_common_notes_are_not(self):
        self.s.enable('p')
        for note in self.KEYS + self.PATHS:
            with self.subTest(note=note[:12]), self.assertRaises(ExperienceError):
                self.s.record('p', 'considered', A, actor='user', note=note)
        for note in ('works with PDF and/or DOCX', 'took 3:45, ratio 1/2', 'https://example.invalid/a is slow', 'sin acentos no sirve: ñandú', 'x' * 400,
                     'probado con informe-trimestral-de-ventas-internacionales'):
            with self.subTest(note=note):
                self.assertTrue(self.s.record('p', 'considered', A, actor='user', note=note)['recorded'])

    def test_what_was_recorded_before_the_new_rules_can_still_be_read_checked_and_deleted(self):
        label = 'mi-proyecto-de-reportes-financieros-2026'          # an ordinary label, longer than many keys
        self.s.enable(label)
        with mock.patch.object(mod, '_looks_private', lambda text: False):
            self.s.record(label, 'considered', A, actor='user', note='commit ' + 'a1' * 20)
        self.assertEqual(self.cli('list', '--project', label)['total'], 1)
        x = self.tmp / 'x.json'; self.s.export(x, project=label)
        out = self.cli('verify-export', x)
        self.assertEqual((out.get('valid'), out.get('covers_store')), (True, True), out)
        self.assertEqual(self.cli('delete', '--project', label, '--yes')['deleted_events'], 1)


class NewFiles(Base):
    def test_stale_side_files_and_stream_names(self):
        for suffix in ('-journal', '-wal'):
            side = Path(str(self.f) + suffix); side.write_bytes(b'left by another life of this name')
            with self.assertRaises(ExperienceError):
                self.s.enable('p')
            self.assertEqual(os.listdir(self.tmp), [side.name])
            side.unlink()
        if os.name == 'nt':
            with self.assertRaises(ExperienceError):
                Store(self.tmp / 'x.sqlite:s').enable('p')
            with self.assertRaises(ExperienceError):
                self.s.export(self.tmp / 'x.json:s')
            self.assertEqual(os.listdir(self.tmp), [])


class Help(unittest.TestCase):
    def test_every_command_is_described(self):
        code, out, _ = run_cli('mcl_experience', '--help')
        self.assertEqual(code, 0)
        for cmd in ('status', 'enable', 'disable', 'record', 'list', 'summary', 'recall', 'export', 'verify-export', 'delete'):
            self.assertIn(f'--store FILE {cmd}', out)


if __name__ == '__main__':
    unittest.main(verbosity=1)
