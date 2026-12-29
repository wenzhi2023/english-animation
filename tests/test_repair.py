import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from repair import clock, schedule
from sync_check import align
from redub import pickup


class Repair(unittest.TestCase):
    def setUp(self):
        self.story=dict(beats=[dict(en='One!',actor='a'),dict(en='Two!',actor='b')])
        self.cues=[dict(line=i+1,actor=name,window=[i*12,i*12+11],sync='mouth')
                   for i,name in enumerate('ab')]
        self.plan=dict(fps=24,cuts=[dict(source=[0,20],frames=24,speech=self.cues)])

    def test_clock(self):
        self.assertEqual(clock(964,24),'00:00:40,167')
        self.assertEqual(schedule(self.plan,self.story)[1],24)

    def test_overlap(self):
        self.cues[1]['window']=[9,20]
        with self.assertRaises(SystemExit):
            schedule(self.plan,self.story)

    def test_cast(self):
        self.cues[0]['actor']='b'
        with self.assertRaises(SystemExit):
            schedule(self.plan,self.story)

    def test_missing(self):
        self.cues.pop()
        with self.assertRaises(SystemExit):
            schedule(self.plan,self.story)

    def test_offset(self):
        ref=np.random.default_rng(7).normal(size=9000)
        for offset in (-3000,0,1700):
            signal=np.pad(ref,(4000+offset,4000-offset))
            lag,score=align(signal,ref,4000,3500)
            self.assertEqual(lag,offset)
            self.assertGreater(score,.999)

    def test_voice_task(self):
        req=dict(voice_task_id='v',text='One!',reference_text='Hello')
        def stub(op,*args,body=None):
            if op=='voices':
                return dict(voices=[dict(id='v',status='completed',sample_text='Hello')])
            if op=='uuid':
                return dict(request_id='r')
            return dict(payload=dict(**req,request_id='r',deployment_id='d'),id='job',
                        deployment_id='d',status='reserved')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for action in ('reserve','submit'):
                pickup(root,'临时素材/test',1,req,action,stub)
            with self.assertRaises(SystemExit):
                pickup(root,'临时素材/test',1,req,'submit',stub)
