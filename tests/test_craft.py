import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import craft
from narrative import inspect
from review import WEIGHTS
from stage import digest
from storyboard import validate
from writing import render


class Craft(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.story=dict(actors=['a'],development=dict(author='A',references=[
            dict(name=k,at=2,end=4) for k in 'xy']),direction=dict(comedy=True),
            beats=[dict(end=4,action='推门',actor='a',en='Where?',zh='哪',flow=dict(
                question='discover',unknown='door'))])

    def test_no_answers_in_blind_copy(self):
        src=self.root/'story.json'
        src.write_text(json.dumps(self.story))
        key=craft.prepare(src,self.root/'blind')
        self.assertEqual(key,craft.action_hash(self.story))
        self.assertEqual((self.root/'blind/actions.txt').read_text(),'1. 推门\n')
        read=dict(goal='进屋',obstacle='门关',result='推开',reviewer='B',sha256=key,unclear=[])
        for change in (dict(reviewer=' a '),dict(unclear=['没看清']),dict(sha256='old')):
            with self.assertRaises(SystemExit):
                craft.independent(dict(read,**change),self.story,key)

    def test_unchanged_acting(self):
        row=dict(eyes='门边',landing='脚下',response='缩脚')
        shot=dict(camera=['全景','全景'],acting=[row,row])
        data=dict(beats=[dict(end=2),dict(end=4)])
        with self.assertRaisesRegex(SystemExit,'新表演'):
            craft.performance(data,[shot])
        shot['acting'][1]=dict(row,response='躲开')
        craft.performance(data,[shot])
        self.assertIn('躲开',craft.acting_text(shot,1))

    def test_visible_after_contact(self):
        proof=dict(before=1,hit=2,after=3,cause='风',contact='门开',consequence='帽子飞走',
                   reaction='捂头',clear=True)
        def check(**changes):
            craft.visible(dict(events=[dict(kind='payoff',end=4,visible=dict(proof,**changes))]))
        check()
        for bad in (dict(after=2),dict(clear=False),dict(hit=4),dict(consequence='门开')):
            with self.assertRaises(SystemExit):
                check(**bad)

    def test_known_answer(self):
        events=[dict(kind='setup',end=1,action='推',want='开',world=dict(door='open'),
                     notice=dict(a=dict(cue='看见',learn=dict(door='open')))),
                dict(kind='ask',end=4,action='找',question='discover',speaker='a',unknown='door')]
        self.assertIn('提问者已知答案/door',[i['code'] for i in inspect(events,4,True)['issues']])
        srt=self.root/'line.srt'
        srt.write_text('1\n00:00:01,000 --> 00:00:02,000\nWhere?\n哪\n')
        with patch('craft.quiet_intervals',return_value=[(2,4)]):
            record=dict(events=events)
            with self.assertRaisesRegex(SystemExit,'低电平'):
                craft.check_track(None,srt,self.story,record,4)
            record['quiet']=[dict(at=3,purpose='有意停顿')]
            with self.assertRaisesRegex(SystemExit,'实拍提问者已知'):
                craft.check_track(None,srt,self.story,record,4)
            events[0]['notice']={}
            craft.check_track(None,srt,self.story,record,4)

    def test_no_compensation(self):
        scores=dict.fromkeys(WEIGHTS,10)
        record=dict(sha256='film',editorial=dict(sha256='film',scores=scores,
                    issues=[],next='ok',evidence=[[1,list(WEIGHTS),'动作']]))
        craft.editorial(self.story,record,4)
        scores['喜剧']=5
        with self.assertRaisesRegex(SystemExit,'喜剧'):
            craft.editorial(self.story,record,4)

    def test_reference_decisions(self):
        rows=[dict(name=k,at=1,refAt=3,observed='落地',decision='近景',gap='小',cost='空间',
                   status='fixed',recheck='看见落点') for k in 'xy']
        craft.compare(self.story,dict(benchmarks=rows),4)
        for bad in (dict(name='x'),dict(at=4),dict(status='open'),dict(refAt=4),dict(recheck='')):
            with self.assertRaises(SystemExit):
                craft.compare(self.story,dict(benchmarks=[rows[0],dict(rows[1],**bad)]),4)

    def test_natural_end(self):
        self.assertEqual([craft.segment_length(t) for t in (3,5,5.1,8,10,11,15)],[5,5,10,10,10,15,15])
        self.assertIn('0–4',render(self.story,[],'Where?'))
        shot=dict(end=4,beats=[1],camera='中',focus='门',action='推',sound='响',risk='A',
                  fallback='—',keys=['伸手'],moves={},speech=[[1,1,2]])
        board=dict(brief='开门',space='室内',strategy='正面',initial={},duration=4,shots=[shot])
        self.assertEqual(validate(self.story,board)[0][0]['end'],4)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'needs ffmpeg')
    def test_real_media(self):
        source=self.root/'sample.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=s=64x64:d=2',
                        '-f','lavfi','-i','anullsrc=d=2','-c:v','mpeg4',source],check=True)
        self.assertEqual(craft.prepare(source,self.root/'blind'),digest(source))
        streams=subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type',
                                        '-of','csv=p=0',self.root/'blind/silent.mp4'])
        self.assertEqual(streams.strip(),b'video')
        self.assertEqual(craft.quiet_intervals(source)[0][0],0)
