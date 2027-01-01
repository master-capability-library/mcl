"""The digest of a package covers every file of it, or the package is not imported.

The importer did not enter folders more than ten levels below the package and said nothing in what it stored: two packages with
a different script down there had one package_sha256, so a review of the first counted for the second (community review of S02).
"""
import sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
from s01_core_support import Tmp, demo_library, import_dir, write_skill  # noqa: E402
from mcl_library import skills_import as si  # noqa: E402


class Depth(Tmp):
    def package(self, mark, levels, script, first='a'):
        root = self.tmp / mark
        write_skill(root / 'tool')
        deep = (root / 'tool').joinpath(first, *['a'] * (levels - 1))
        deep.mkdir(parents=True)
        (deep / 'run.sh').write_text(script, encoding='utf-8')
        return root

    def test_a_file_at_the_limit_is_part_of_the_digest(self):
        one, two = (si.scan(self.package(m, si.MAX_DEPTH, s))['accepted'][0] for m, s in (('one', 'echo 1'), ('two', 'echo 2')))
        self.assertEqual((one['package_files'], two['package_files']), (2, 2))
        self.assertNotEqual(one['package_sha256'], two['package_sha256'])

    def test_a_package_deeper_than_the_limit_is_refused(self):
        for i, first in enumerate(('a', 'node_modules', '.git', '__pycache__')):  # the walk leaves the last three out, so nothing was said of them
            with self.subTest(first=first):
                report = si.scan(self.package(f'p{i}', si.MAX_DEPTH + 1, 'echo 1', first))
                self.assertEqual(report['accepted'], [])
                self.assertEqual([(r['locator'], r['reason']) for r in report['rejected']], [(f'p{i}/tool/SKILL.md', 'PACKAGE_TOO_DEEP')])

    def test_the_others_of_the_same_folder_are_imported(self):
        root = self.package('mixed', si.MAX_DEPTH + 1, 'echo 1')
        write_skill(root / 'other', 'other')
        db = self.tmp / 'l.sqlite'
        demo_library(db)
        import_dir(db, root)
        self.assertEqual([a['name'] for a in si.scan(root)['accepted']], ['other'])


if __name__ == '__main__':
    unittest.main(verbosity=1)
