"""F05-004-R1, block E (finding F-12, T-11): experience export is complete, summary counts every event, and the
listing says its total and how to continue.

Synthetic stores in temporary folders. Events are inserted directly (consent enabled first, the SQL contract applies)
with one repeated timestamp, so only the id orders them. No notes are stored: fixtures carry no private text.
"""
import contextlib, io, json, os, shutil, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_experience import ExperienceError, Store  # noqa: E402
from mcl_experience import store as store_mod  # noqa: E402
from mcl_experience import __main__ as cli  # noqa: E402

OBS = 'mcl:obs:local:L-0123456789abcdef01234567'
AT = '2026-12-11T00:00:00Z'
COLS = ('id', 'at', 'project', 'kind', 'observation_id', 'capability_version', 'dataset_token', 'actor',
        'authorized_by_user', 'result', 'evidence', 'note')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)

    def store(self, name='exp'):
        d = self.tmp / name; d.mkdir()
        s = Store(d / 'exp.sqlite'); s.enable('p'); s.enable('q')
        return s

    def fill(self, s, n, project='p', kind='selected', **cols):
        if n == 0:
            return
        names = ['at', 'project', 'kind', 'observation_id', 'actor'] + list(cols)
        row = [AT, project, kind, OBS, 'user'] + list(cols.values())
        c = sqlite3.connect(s.path)
        c.executemany(f"INSERT INTO events({','.join(names)}) VALUES({','.join('?' * len(names))})", [row] * n)
        c.commit(); c.close()

    def rows(self, s, project=None):
        c = sqlite3.connect(s.path)
        try:
            q = 'SELECT ' + ','.join(COLS) + ' FROM events' + (' WHERE project=?' if project else '') + ' ORDER BY id'
            return [dict(zip(COLS, r)) for r in c.execute(q, (project,) if project else ())]
        finally:
            c.close()


class Export(Base):
    def test_every_event_is_exported_at_the_boundaries(self):
        for n in (0, 1, 499, 500, 501, 520):
            with self.subTest(n=n):
                s = self.store(f's{n}')
                self.fill(s, n); self.fill(s, 3, project='q')
                r = s.export(s.path.parent / 'p.json', project='p')
                doc = json.loads((s.path.parent / 'p.json').read_text(encoding='utf-8'))
                self.assertEqual(len(doc['events']), n, 'events lost in the export')
                self.assertEqual(doc['events'], self.rows(s, 'p'), 'the file does not read back as the store')
                self.assertEqual(r['exported'], n)
                self.assertEqual((r['total'], r['complete'], doc['count'], doc['complete']), (n, True, n, True))
                ids = [e['id'] for e in doc['events']]
                self.assertEqual(ids, sorted(set(ids)))
                self.assertEqual(s.export(s.path.parent / 'all.json')['exported'], n + 3)

    def test_file_format_is_versioned(self):
        s = self.store(); self.fill(s, 2)
        s.export(s.path.parent / 'e.json')
        doc = json.loads((s.path.parent / 'e.json').read_text(encoding='utf-8'))
        self.assertEqual(doc['export_format'], 'mcl-experience-export/2')
        self.assertEqual(set(doc), {'contract', 'export_format', 'exported_at', 'project', 'order', 'events', 'count', 'complete'})

    def test_one_snapshot_concurrent_writer_waits(self):
        s = self.store(); self.fill(s, 520)
        attempts = []
        real = store_mod._dump_event

        def dump_and_try_to_write(f, event, first):
            if first:
                w = sqlite3.connect(s.path, timeout=0.05)
                try:
                    w.execute("INSERT INTO events(at,project,kind,observation_id,actor) VALUES(?, 'p', 'selected', ?, 'user')", (AT, OBS))
                    w.commit(); attempts.append('written')
                except sqlite3.OperationalError as e:
                    attempts.append(str(e))
                finally:
                    w.close()
            return real(f, event, first)
        with mock.patch.object(store_mod, '_PAGE', 7), mock.patch.object(store_mod, '_dump_event', side_effect=dump_and_try_to_write):
            r = s.export(s.path.parent / 'e.json')
        self.assertEqual(attempts, ['database is locked'])
        self.assertEqual((r['exported'], r['total']), (520, 520))
        self.fill(s, 1)  # after the export the store accepts writes again
        self.assertEqual(len(self.rows(s)), 521)

    def test_export_deletes_nothing_and_never_overwrites(self):
        s = self.store(); self.fill(s, 30)
        before = self.rows(s)
        dest = s.path.parent / 'e.json'
        s.export(dest)
        self.assertEqual(self.rows(s), before)
        kept = dest.read_bytes()
        with self.assertRaises(ExperienceError):
            s.export(dest)
        self.assertEqual(dest.read_bytes(), kept)

    def test_export_never_writes_through_a_dangling_link(self):
        s = self.store(); self.fill(s, 3)
        link, target = s.path.parent / 'link.json', s.path.parent / 'target.json'
        try:
            os.symlink(target, link)
        except OSError as e:  # no symlink privilege on this machine: say so instead of passing silently
            self.skipTest(f'symlinks unavailable here: {type(e).__name__}')
        with self.assertRaises(ExperienceError):
            s.export(link)
        self.assertFalse(target.exists(), 'the export wrote through the link')

    def test_failure_midway_leaves_no_file(self):
        s = self.store(); self.fill(s, 520)
        calls = []
        real = store_mod._dump_event

        def fail_late(f, event, first):
            calls.append(1)
            if len(calls) == 300:
                raise OSError('injected write failure')
            return real(f, event, first)
        dest = s.path.parent / 'e.json'
        with mock.patch.object(store_mod, '_dump_event', side_effect=fail_late), self.assertRaises(OSError):
            s.export(dest)
        self.assertFalse(dest.exists())
        self.assertEqual(len(self.rows(s)), 520)


class Summary(Base):
    def test_summary_counts_every_event(self):
        s = self.store()
        self.fill(s, 520, kind='outcome', result='helped', evidence='measured', capability_version='1.0')
        self.fill(s, 5)
        self.fill(s, 4, project='q', kind='outcome', result='partial', evidence='test_passed')
        sm = s.summary(OBS)
        self.assertEqual(sm['events'], 529)
        self.assertEqual(sm['by_kind'], {'outcome': 524, 'selected': 5})
        self.assertEqual(sm['outcomes'], {'helped/measured/1.0': 520, 'partial/test_passed/version-unknown': 4})
        self.assertEqual(s.summary(OBS, project='p')['events'], 525)


class Listing(Base):
    def all_pages(self, s, limit):
        ids, cursor, pages = [], None, 0
        while True:
            page = s.events_page(limit=limit, before_id=cursor)
            pages += 1
            ids += [e['id'] for e in page['events']]
            if not page['truncated']:
                self.assertIsNone(page['next_before_id'])
                return ids, pages, page
            cursor = page['next_before_id']

    def test_pages_resume_without_loss_or_repetition(self):
        s = self.store(); self.fill(s, 520)
        first = s.events_page(limit=500)
        self.assertEqual((first['returned'], first['total'], first['truncated']), (500, 520, True))
        second = s.events_page(limit=500, before_id=first['next_before_id'])
        self.assertEqual((second['returned'], second['truncated'], second['next_before_id']), (20, False, None))
        every = [r['id'] for r in self.rows(s)]
        got = [e['id'] for e in first['events'] + second['events']]
        self.assertEqual(got, sorted(every, reverse=True))
        ids, pages, _ = self.all_pages(s, 7)
        self.assertEqual((ids, pages), (sorted(every, reverse=True), 75))

    def test_last_page_and_empty_store(self):
        s = self.store(); self.fill(s, 500)
        page = s.events_page(limit=500)
        self.assertEqual((page['returned'], page['truncated'], page['next_before_id']), (500, False, None))
        empty = self.store('empty').events_page(limit=500)
        self.assertEqual((empty['total'], empty['returned'], empty['truncated']), (0, 0, False))

    def test_events_recorded_between_pages_are_not_mixed_in(self):
        s = self.store(); self.fill(s, 30)
        first = s.events_page(limit=10)
        self.fill(s, 5)  # newer ids: not part of a listing that started before them
        rest_ids, cursor = [], first['next_before_id']
        while cursor is not None:
            page = s.events_page(limit=10, before_id=cursor)
            rest_ids += [e['id'] for e in page['events']]; cursor = page['next_before_id']
        original = sorted((r['id'] for r in self.rows(s)), reverse=True)[5:]
        self.assertEqual([e['id'] for e in first['events']] + rest_ids, original)

    def test_cli_list_is_bounded_and_says_how_to_continue(self):
        s = self.store(); self.fill(s, 520)
        out = cli.run(['--store', str(s.path), 'list', '--limit', '100000'])
        self.assertEqual((len(out['events']), out['total'], out['truncated']), (500, 520, True))
        self.assertLess(len(json.dumps(out)), 500 * 400)
        rest = cli.run(['--store', str(s.path), 'list', '--limit', '500', '--before-id', str(out['next_before_id'])])
        self.assertEqual((len(rest['events']), rest['truncated']), (20, False))
        exp = cli.run(['--store', str(s.path), 'export', str(s.path.parent / 'cli.json')])
        self.assertEqual((exp['exported'], exp['complete']), (520, True))
        self.assertNotIn('events', exp)


class NoTelemetry(unittest.TestCase):
    def test_experience_package_has_no_network_code(self):
        for f in (ROOT / 'mcl_experience').glob('*.py'):
            text = f.read_text(encoding='utf-8')
            for word in ('import socket', 'urllib', 'http.client', 'requests', 'smtplib'):
                self.assertNotIn(word, text, f.name)


if __name__ == '__main__':
    unittest.main(verbosity=1)
