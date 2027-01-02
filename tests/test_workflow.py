import json
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from stage import step, digest, resolve
from preflight import check_plan


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ep = Path(tmp.name).resolve() / '原创动画/EP01'
        self.ep.mkdir(parents=True)
        self.state = self.ep / '项目进度.json'
        self.txt = self.ep / 'shot.txt'
        self.txt.write_text('图1 小兔。音频1“Look!”')
        self.img = self.ep / 'start.png'
        self.img.write_bytes(b'color')
        self.audio = self.ep / 'voice.wav'
        self.audio.write_bytes(b'voice')
        self.board = self.ep / '九宫格.png'
        self.board.write_bytes(b'board')
        self.plan = self.ep / 'shot.json'
        self.data = dict(module='video', task_type='reference_to_video',
                         prompt_file='shot.txt', reference_images=['start.png'],
                         reference_audios=['voice.wav'],
                         local_only=dict(part=1, sha256={p.name:digest(p) for p in [self.img,self.audio]}))
        self.write()
        self.set_stage(7)
        for method in ('album.verify','creative.review','creative.ready'):
            self.enterContext(patch(method,return_value=None))

    def set_stage(self, stage, part=1):
        self.state.write_text(json.dumps(dict(version=4,creative=2,phase=2 if stage==7 else 3,mode='manual',authorization={'limit':2},album={},stage=stage, part=part, total=2, pending={},
            history=[dict(phase=2, files={'九宫格.png':digest(self.board)})])))

    def write(self):
        self.plan.write_text(json.dumps(self.data))

    def test_reject_versionless(self):
        self.state.write_text('{"stage":5}')
        with self.assertRaises(SystemExit):
            step(self.ep,'review',self.board)
        with self.assertRaises(SystemExit):
            step(self.ep,'init')

    def test_clean_plan_and_review(self):
        step(self.ep,'review',self.plan,self.txt,self.board)
        step(self.ep,'approve','test')
        self.assertEqual(check_plan(self.ep,self.plan,True),2)
        self.img.write_bytes(b'changed')
        with self.assertRaises(SystemExit):
            check_plan(self.ep,self.plan,True)

    def test_copied_board(self):
        shutil.copyfile(self.board,self.img)
        self.data['local_only']['sha256'][self.img.name] = digest(self.img)
        self.write()
        with self.assertRaisesRegex(SystemExit,'副本'):
            step(self.ep,'review',self.plan,self.txt,self.board)

    def test_prompts(self):
        for bad in ['图1 九宫格','图2','图1 HEAVY','图1 “It’s big!”']:
            self.txt.write_text(bad+' 音频1')
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                check_plan(self.ep,self.plan)

    def test_tail_placeholder(self):
        self.data['local_only'].update(part=2,previous_tail='tail.png')
        self.data['reference_images'].append('tail.png')
        self.txt.write_text('图1 首帧。图2 末帧。音频1“Look!”')
        self.write()
        self.assertEqual(check_plan(self.ep,self.plan),3)
        self.set_stage(8,2)
        with self.assertRaises(SystemExit):
            check_plan(self.ep,self.plan,True)

    def test_final(self):
        self.set_stage(9)
        f=self.ep.parents[1]/'成品/EP01/story.srt'
        f.parent.mkdir(parents=True)
        f.write_text('Look!')
        with self.assertRaises(SystemExit):
            resolve(self.ep,f)
        self.assertEqual(resolve(self.ep,f,True),f)
        with self.assertRaises(SystemExit):
            resolve(self.ep.parent/'EP02',f,True)
