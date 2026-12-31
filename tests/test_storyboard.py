import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import storyboard as sb


class BoardTests(unittest.TestCase):
    def setUp(self):
        self.story=dict(actors=['a'], beats=[dict(actor='a',en='Hi!',zh='嗨',end=15)])
        shot=dict(end=15, beats=[1], speech=[[1,1,2]],camera='中景',focus='球',
                  action='接球',sound='轻响',risk='C',keys=['抛','接'],fallback='匹配切',
                  tracks={'球':[[0,30,40],[5,70,40]]},moves={'球':['地面','手里']})
        self.board=dict(brief='接球',space='两侧',strategy='固定',initial={'球':'地面'},
                        shots=[shot],duration=15)

    def test_continuity(self):
        rows,notes=sb.validate(self.story,self.board)
        self.assertEqual(rows[0]['after']['球'],'手里')
        self.assertEqual(self.board['initial']['球'],'地面')
        self.assertEqual(notes,[])

    def test_bad_shots(self):
        shot=self.board['shots'][0]
        for key,value in [('speech',[]),('speech',[[1,14,16]]),('speech',[[1,1,2],[1,3,4]]),
                          ('moves',{'球':['手里','空中']}),('keys',['抛']),('beats',[2]),
                          ('end',16),('tracks',{'球':[[0,0,0],[16,50,40]]})]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                sb.validate(self.story,dict(self.board,shots=[dict(shot,**{key:value})]))

    def test_limits(self):
        self.board['limits']=[dict(name='高',min=55,max=62,value=63)]
        with self.assertRaises(ValueError):
            sb.validate(self.story,self.board)

    def test_score(self):
        self.assertEqual(sb.score(sb.WEIGHTS),100)
        with self.assertRaises(ValueError):
            sb.score(dict(sb.WEIGHTS,物理=13))

    def test_build(self):
        with tempfile.TemporaryDirectory() as x:
            story,plan,out=[Path(x)/k for k in ('s','p','out')]
            story.write_text(json.dumps(self.story))
            self.board.update(source=hashlib.sha256(story.read_bytes()).hexdigest())
            plan.write_text(json.dumps(self.board))
            sb.build(story,plan,out)
            self.assertEqual(sb.read(out/'units.json')[0]['beats'],[[1]])
            self.assertIn('Hi!',(out/'index.html').read_text())
            with self.assertRaises(FileExistsError):
                sb.build(story,plan,out)
            story.write_text('{}')
            with self.assertRaises(ValueError):
                sb.build(story,plan,out)
