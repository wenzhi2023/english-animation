import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import writing as w


class Writing(unittest.TestCase):
    def test_anonymity(self):
        with tempfile.TemporaryDirectory() as d:
            paths = [Path(d)/f'author{i}' for i in range(2)]
            for i,p in enumerate(paths):
                p.write_text(w.json.dumps(dict(title='private',actors=['a'],
                    beats=[dict(end=15,action=str(i),actor='a',en='Run!',zh='跑')],development={'author':'private'})))
            out = Path(d)/'out'
            brief = dict(words=['run'],sentence='Run!',audience='4',cast='a')
            w.pack(paths,out,brief)
            self.assertEqual(len(w.read(out/'key.json')),2)
            for f in (out/'blind').iterdir():
                self.assertNotIn('private',f.read_text())
                self.assertNotIn('author',f.read_text())
            with self.assertRaises(FileExistsError):
                w.pack(paths,out,brief)
            with self.assertRaises(ValueError):
                w.pack(paths*2,out,brief)
            with self.assertRaises(ValueError):
                w.render(w.read(paths[0]),['runner'],'Run!')

    def test_numbers(self):
        self.assertEqual(w.total(w.WEIGHTS),100)
        with self.assertRaises(ValueError):
            w.total(dict(w.WEIGHTS, 开头=6))
        with self.assertRaises(ValueError):
            w.tally([{'S1':w.WEIGHTS}],['S1','S2'])
