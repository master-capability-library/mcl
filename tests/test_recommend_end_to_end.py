"""The whole path of R07 with the synthetic demo library and one command: propose, an agent writes its own, check accepts it,
and another with false statements is rejected saying which ones."""
import json, os, shutil, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import mcl_records as R  # noqa: E402
from mcl_recommend import __main__ as cli  # noqa: E402


class OneCommand(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.d, True)

    def test_the_whole_path(self):
        out = cli.run(['demo', str(self.d / 'demo')])
        self.assertTrue(out['ok'], out)
        self.assertEqual([(s['step'], s['got']) for s in out['steps']],
                         [('propose', 'SUGGEST'), ('check what MCL wrote', 'HOLDS'), ('an agent writes its own with true citations', 'HOLDS'),
                          ('an agent makes three false statements', 'DOES_NOT_HOLD'), ('a need that the library does not cover', 'ABSTAIN'),
                          ('a need with evidence that nobody has', 'ABSTAIN'), ('a file changed after it was sealed', 'DOES_NOT_HOLD')])
        self.assertEqual([(f['code'], f['where']) for f in out['steps'][3]['found']],
                         [('VALUE_DIFFERS', 'candidates[0].reasons[0]'), ('DIFFERS', 'candidates[0].audit_status'), ('CLAIMS_SECURITY', 'conclusion.untrusted.text')])
        folder = self.d / 'demo'
        self.assertEqual(sorted(n for n in os.listdir(folder) if n.endswith('.json')), ['1-mcl.json', '2-agent.json', '3-agent-false.json', '4-altered.json'])
        for name, code in (('1-mcl.json', 0), ('2-agent.json', 0), ('3-agent-false.json', 1), ('4-altered.json', 1)):      # and anybody can repeat it by hand
            a = cli.run(['check', str(folder / name), str(folder / 'library.sqlite')])
            self.assertEqual(int(not a['ok']), code, name)
        agent = R.read(folder / '2-agent.json')
        self.assertEqual(agent['author'], 'agent'); self.assertIn('text', agent['conclusion']['untrusted'])

    def test_it_never_writes_over_a_folder(self):
        (self.d / 'mine').mkdir(); (self.d / 'mine' / 'x').write_text('mine')
        out = cli.run(['demo', str(self.d / 'mine')])
        self.assertIn('error', out); self.assertEqual(os.listdir(self.d / 'mine'), ['x']); self.assertNotIn(str(self.d), json.dumps(out))


if __name__ == '__main__':
    unittest.main(verbosity=1)
