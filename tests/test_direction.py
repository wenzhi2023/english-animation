from pathlib import Path
import sys
import unittest
import hashlib
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from direction import validate_direction, audit
from timeline import story
from soundstage import file_for


def draft():
    beats=[]
    for i in range(3):
        d=dict(goal='find',prepare='listen',camera='wide',focus=str(i),sound='fx',
               requires={'box':str(i)},sets={'box':str(i+1)})
        beats.append(dict(end=(i+1)*5,action='look',reaction='blink'+str(i),
                          change=str(i),emotion='happy',direct=d))
    beats[0].update(en='Which one?',zh='哪个？',actor='a')
    beats[0]['direct'].update(gag='try',escalation='small')
    beats[1]['direct'].update(wait='point',neutral=True)
    beats[2]['direct'].update(resolve='point',consequence='open',gag='try',escalation='large')
    return dict(direction=dict(initial={'box':'0'},interactive=True,comedy=True),beats=beats,
                title='test',actors=['a'],scene='s',type='t',idea='find it',notes='')


class Director(unittest.TestCase):
    def test_copy(self):
        ctx=dict(episode='EP001',age='4',level='L2',cast={'a':{'名字':'A'}},scenes=['s'],
                 types=['t'],frame='L1-36',sentence='Which one?',words=['one'])
        self.assertIn('关注点 0',story(ctx,draft()))

    def test_errors(self):
        for i,change in [(1,dict(requires={'box':'stale'})),(1,dict(neutral=False)),
                         (2,dict(resolve='other')),(2,dict(escalation='small')),
                         (0,dict(camera=''))]:
            data=draft()
            data['beats'][i]['direct'].update(change)
            with self.assertRaises(SystemExit):
                validate_direction(data)

    def test_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'f').write_bytes(b'x')
            c=dict(layer='action',file='f',page='https://mixkit.co/abc',title='test',
                   license='test',sha256=hashlib.sha256(b'x').hexdigest())
            self.assertEqual(file_for(root,c),root/'f')
            for delta in (dict(sha256='x'),dict(page='https://mixkit.co.invalid')):
                with self.assertRaises(SystemExit):
                    file_for(root,dict(c,**delta))

    @patch('direction.subprocess.check_output',return_value=b'15')
    def test_creative(self,_):
        with tempfile.TemporaryDirectory() as tmp:
            srt=Path(tmp)/'x.srt'
            srt.write_text('1\n00:00:00,000 --> 00:00:01,000\nWhich one?\n哪个？\n')
            obs={k:dict(at=1,ok=k!='hook',evidence='check') for k in
                 'hook acting comedy cause camera interaction sound ending'.split()}
            obs['beats']=draft()['beats']
            self.assertEqual(audit(draft(),obs,'x',srt)['creative_issues'][0][0],'hook')
