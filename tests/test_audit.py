import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from audit import verify_srt
from album import audit_files
from repair import captions
from speech_check import samples, subtract, discrepancies, matches, voice_warning, HZ
from stage import digest
from visual_check import compare, H, W


class Checks(unittest.TestCase):
    def setUp(self):
        self.cues=[(0,2,dict(en='Go!',zh='走！'),dict(line=1,sync='mouth')),
                   (2,4,dict(en='Yes!',zh='好！'),dict(line=2,sync='insert'))]

    def test_adjacent_subtitles(self):
        blocks=list(captions(self.cues,24,4))
        self.assertEqual(blocks[0][1],2)
        sub='\n'.join(b[2] for b in blocks)
        self.assertTrue(verify_srt(sub,self.cues,24,4))
        self.assertFalse(verify_srt(sub.replace('Go','No'),self.cues,24,4))
        self.assertFalse(verify_srt(sub.replace('083','084'),self.cues,24,4))

    def test_phrases(self):
        self.assertFalse(discrepancies('Is it blue?', 'is IT blue.'))
        for error in ['blue', 'is it blue blue', 'is it red']:
            self.assertTrue(discrepancies('Is it blue?',error))
        transcript=[dict(text='Up',start=1,end=1.2,confidence=.6),
                    dict(text='Up!',start=3,end=3.3,confidence=.9)]
        self.assertEqual(matches('up!',transcript)[0]['start'],3)
        self.assertFalse(matches('Up up',transcript))

    def test_sample_leak(self):
        rng=np.random.default_rng(5)
        ref=rng.normal(0,.15,size=2*HZ).astype('f')
        audio=np.r_[np.zeros(HZ),ref,np.zeros(HZ)]
        hits=samples(audio,ref)
        self.assertEqual(hits,[[1,3,0,2]])
        y=subtract(audio,{'s':ref},{'s':hits})
        self.assertLess(np.std(y),np.std(audio)*.15)
        self.assertEqual(samples(audio,np.zeros(HZ*2)),[])
        self.assertEqual(samples(audio,rng.normal(size=HZ*2)),[])

    def test_cast(self):
        scores={'a':.81,'b':.22}
        self.assertFalse(voice_warning(scores,'a'))
        self.assertTrue(voice_warning(scores,'b'))
        self.assertTrue(voice_warning({'a':.5,'b':.49},'a'))

    def test_visual(self):
        base=np.full((H,W),144,dtype=np.int16)
        dark=np.zeros_like(base)
        marked=base.copy()
        marked[190:200,100:200]=0
        report=compare([base]*3+[dark],[base,marked,marked,dark],24,4,self.cues,{'1':[50,50]*3+[8,4]})
        self.assertEqual(report['missing_caption'],[0,3])
        self.assertEqual(report['black'],[3])
        self.assertEqual(report['mouth_review'],['1'])
        self.assertEqual(compare([base]*25,[base]*25,24,25,[],{})['freeze_candidates'],[0])
        self.assertEqual(compare([base],[marked],24,1,[],{})['unexpected_caption'],[0])
        with self.assertRaises(SystemExit):
            compare([base],[],24,1,[],{})

    def test_moving_mouth(self):
        base=np.full((H,W),166,dtype=np.int16)
        opened=base.copy()
        opened[48:52,47:53]=0
        frames=[base,opened,base,base]
        report=compare(frames,frames,24,4,self.cues,{'1':[50,50]*3+[8,4]})
        self.assertEqual(report['mouth_review'],[])

    def test_report_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            files=[p/f for f in ['a.mp4','b.mp4','a.srt']]
            for file in files:
                file.write_text(file.name)
            keys=['video_sha256','clean_sha256','srt_sha256']
            report=dict(zip(keys,map(digest,files)),flags=[],lines=[{}])
            log=p/'成片检查.json'
            log.write_text(json.dumps(report))
            state={'phase':4}
            audit_files(files+[log],state)
            state={'phase':5,'history':[dict(phase=4,audited=state['audit_pending'])]}
            audit_files(files,state)
            files[0].write_text('changed')
            with self.assertRaises(SystemExit):
                audit_files(files,state)
            report['flags']=['bad']
            log.write_text(json.dumps(report))
            with self.assertRaises(SystemExit):
                audit_files(files+[log],{'phase':4})

    def test_standalone_phrase(self):
        transcript=[dict(text=w,start=i*.2,end=(i+1)*.2,confidence=.96)
                    for i,w in enumerate('Is it blue?'.split())]
        self.assertFalse(matches('It blue',transcript,standalone=True))
        self.assertFalse(matches('Is it',transcript,standalone=True))
        self.assertEqual(len(matches('Is it blue',transcript,standalone=True)),1)

    def test_wrong_burned_text(self):
        base=np.full((H,W),153,dtype=np.int16)
        marked=base.copy()
        marked[180:190,260:300]=0
        ink=np.zeros((H//4,W),dtype=bool)
        ink[20:30,20:50]=True
        report=compare([base]*4,[marked]*4,24,4,self.cues,{},{0:(ink,~ink)})
        self.assertEqual(report['caption_mismatch'],[0])

    def test_clock_and_short_clip(self):
        from repair import schedule
        line=dict(en='Go!',actor='a')
        cue=dict(line=1,actor='a',window=[0,1.5],sync='mouth')
        with self.assertRaises(SystemExit):
            schedule(dict(fps=24,cuts=[dict(source=[0,3],speech=[cue])]),dict(beats=[line]))
        self.assertFalse(samples(np.ones(100),np.ones(HZ)))

    def test_silent_alignment(self):
        from sync_check import align
        signal=np.zeros(HZ)
        _,score=align(signal,signal[:500],500,500)
        self.assertEqual(score,0)
