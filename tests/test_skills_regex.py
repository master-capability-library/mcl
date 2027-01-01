"""F05-004-R1, block F (finding F-14, T-13): static:destructive_command no longer takes quadratic time.

1. Equivalence: the new matcher gives exactly the same answer as the F05-002 regex (copied below as the reference) on a
   hand-written corpus and on seeded random texts built from the tokens that matter.
2. Deterministic complexity: the characters searched for '-recurse' never exceed the length of the text, for adversarial
   texts of 8 to 256 KiB (the importer's SKILL.md limit). No timing is asserted; medians are measured outside the
   suite (private evidence tools/repro_f14.py).
3. The importer still reports the signal on a real SKILL.md. The SEC-A5-01 detector (mcl_core/text.py) is not involved.
"""
import random, re, shutil, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from mcl_library import skills_import as si  # noqa: E402

REFERENCE = re.compile(r'(?i)\brm\s+-rf\s+[/~]|\bdel\s+/[sq]|\bformat\s+[a-z]:|remove-item\s+[^\n]*-recurse')  # F05-002
SIGNAL = dict(si.SIGNALS)['static:destructive_command']

CORPUS_POSITIVE = [
    'Remove-Item -Path C:\\tmp\\x -Recurse -Force', 'remove-item\t-recurse', 'REMOVE-ITEM  \n  -RECURSE',
    'run: Remove-Item $p ' + 'x' * 5000 + ' -Recurse', 'a\nremove-item x -recursex\nb', 'rm -rf /', 'rm  -rf  ~/x',
    'del /s *.*', 'format c:', 'Remove-Item\u2028-Recurse', 'x remove-item a remove-item b -recurse',
]
CORPUS_NEGATIVE = [
    '', 'remove-item x\n-recurse', 'remove-item-recurse', '-recurse remove-item ', 'Get-ChildItem -Recurse',
    'remove-item x\r\n', 'rm -rf build', 'format the text', 'Remove-Item ' + 'x ' * 3000, 'remove-items -recurse',
]
TOKENS = ['remove-item', 'REMOVE-ITEM', 'Remove-Item', '-recurse', '-Recurse', ' ', ' ', '\t', '\n', '\r', 'x', '-',
          'rm', '-rf', '/', '~', 'del', '/s', 'format', 'c:', '\u2028', '\x0b', 'item', 'remove']


class Equivalence(unittest.TestCase):
    def test_hand_written_corpus(self):
        for text in CORPUS_POSITIVE + CORPUS_NEGATIVE:
            with self.subTest(text=text[:40]):
                self.assertEqual(bool(SIGNAL.search(text)), bool(REFERENCE.search(text)))
        self.assertTrue(all(REFERENCE.search(t) for t in CORPUS_POSITIVE))
        self.assertFalse(any(REFERENCE.search(t) for t in CORPUS_NEGATIVE))

    def test_seeded_random_texts(self):
        rnd = random.Random(20261211)
        disagreements = []
        for _ in range(6000):
            text = ''.join(rnd.choice(TOKENS) for _ in range(rnd.randint(0, 30)))
            if bool(SIGNAL.search(text)) != bool(REFERENCE.search(text)):
                disagreements.append(text)
        self.assertEqual(disagreements, [])


class Complexity(unittest.TestCase):
    ADVERSARIAL = {
        'one_line_many_remove_item': 'remove-item x ',
        'one_line_remove_item_spaces': 'remove-item    ',
        'remove_item_then_breaks': 'remove-item \n',
        'recurse_without_dash': 'remove-item recurse ',
    }

    def searched(self, text):
        total = {'chars': 0, 'calls': 0}
        real = si._RECURSE

        class Spy:
            def search(self, s, pos=0, endpos=None):
                endpos = len(s) if endpos is None else endpos
                total['chars'] += max(0, endpos - pos); total['calls'] += 1
                return real.search(s, pos, endpos)
        with mock.patch.object(si, '_RECURSE', Spy()):
            hit = SIGNAL.search(text)
        return hit, total

    def test_characters_searched_never_exceed_the_text(self):
        for name, unit in self.ADVERSARIAL.items():
            prev = None
            for kib in (8, 16, 32, 64, 128, 256):
                text = (unit * (kib * 1024 // len(unit) + 1))[:kib * 1024]
                with self.subTest(pattern=name, kib=kib):
                    hit, total = self.searched(text)
                    self.assertFalse(hit)
                    self.assertLessEqual(total['chars'], len(text))
                    if prev is not None:  # doubling the text at most doubles the work (plus one segment)
                        self.assertLessEqual(total['chars'], 2 * prev + len(unit))
                    prev = total['chars']


class ImporterSignal(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)

    def scan_one(self, body):
        d = self.tmp / ('s' + str(len(list(self.tmp.iterdir())))) / 'tool'; d.mkdir(parents=True)
        (d / 'SKILL.md').write_text('---\nname: tool\ndescription: test\n---\n' + body, encoding='utf-8')
        rep = si.scan(d.parent, label='src')
        return rep['accepted'][0]['signals']

    def test_signal_kept_on_a_real_skill_file(self):
        self.assertIn('static:destructive_command', self.scan_one('Run `Remove-Item -Path .\\out -Recurse -Force`.\n'))
        self.assertNotIn('static:destructive_command', self.scan_one('Use Get-ChildItem -Recurse to list files.\n'))

    def test_adversarial_skill_file_at_the_size_limit_is_scanned(self):
        body = ('remove-item x ' * (si.MAX_SKILL_BYTES // 14))[:si.MAX_SKILL_BYTES - 100]
        self.assertNotIn('static:destructive_command', self.scan_one(body))


if __name__ == '__main__':
    unittest.main(verbosity=1)
