import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import album
from stage import step, digest
from preflight import check_plan


class AlbumTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()/'Demo'
        self.ep = self.root/'原创动画/EP001'
        for name in ['../课程大纲/L1.md','../专辑类型/故事动画型.md','角色库/a.png',
                     '角色库/a.wav','世界观/场景库/a.png','世界观/地点.tsv','世界观/世界观.md']:
            path = self.root/name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(name)
        (self.root/'专辑设定.md').write_text('3–4 岁 · L1 · [故事动画型](../专辑类型/故事动画型.md)')
        (self.root/'角色库/角色.json').write_text(json.dumps([dict(
            id='a',名字='小安',形象状态='已确认',声音状态='已确认',四视图='a.png',标准音频='a.wav')]))
        self.plan = self.root/'剧集规划.tsv'
        self.plan.write_text('集数\t核心词汇\t核心句型\nEP001\tone, two, three\tCount with me!\n')
        self.progress = self.ep/'项目进度.json'

    def init(self, mode):
        with patch.object(sys, 'argv', ['album',str(self.root),'EP1','--init','--mode',mode]):
            album.main()
        # Exercise stage transitions independently of the full production fixture.
        self.choice = dict(words=['one','two','three'],frame='L1-36',sentence='Count with me!')
        self.enterContext(patch('creative.review', return_value=self.choice))
        self.enterContext(patch('creative.ready'))
        self.enterContext(patch('album.resources',return_value=dict(words=self.choice['words'],frames={'L1-36':[]})))

    def state(self):
        return json.loads(self.progress.read_text())

    def test_alias_and_existing(self):
        old = self.ep.with_name('EP01')
        old.mkdir(parents=True)
        self.assertEqual(album.read_album(self.root,'EP001')['project'],'原创动画/EP01')
        with self.assertRaises(SystemExit):
            self.init('semi')
        self.assertFalse(self.ep.exists())

    def test_story_first(self):
        context = album.read_album(self.root, 'EP1')
        self.assertNotIn('words', context)
        self.plan.unlink()
        self.assertEqual(context, album.read_album(self.root, 'EP1'))
        self.assertNotIn('sentence', album.read_album(self.root, 'EP100'))
        with patch.object(sys, 'argv', ['album',str(self.root),'EP1','--init']):
            album.main()
        state = self.state()
        choice = dict(words=['one'], frame='L1-36', sentence='Count with me!')
        with patch.object(album, 'resources', return_value=dict(words=['one'], frames={'L1-36':[]})):
            for bad in [None, dict(choice, words=[]), dict(choice, words=['two']),
                        dict(choice, frame='L2-01'), dict(choice, words=['one','ONE'])]:
                with self.assertRaises(SystemExit):
                    album.story_context(self.ep,state,dict(language=bad))
            self.assertEqual(album.story_context(self.ep,state,dict(language=choice))['words'], ['one'])

    def test_changes(self):
        self.init('semi')
        script = self.ep/'story.md'
        script.write_text('one two three Count with me!')
        step(self.ep,'review',script)
        script.write_text('changed')
        with self.assertRaises(SystemExit):
            step(self.ep,'approve','test')
        (self.root/'专辑设定.md').write_text('changed')
        with self.assertRaises(SystemExit):
            step(self.ep,'review',script)

    def run_flow(self, mode):
        self.init(mode)
        def submit(*files):
            step(self.ep,'review',*files)
            state = self.state()
            human = mode=='manual' or state['phase']==5 or (mode=='semi' and state['phase']==1)
            with self.assertRaises(SystemExit):
                step(self.ep,'qc' if human else 'approve','test')
            step(self.ep,'approve' if human else 'qc','test')
            self.assertEqual('reply' in self.state()['history'][-1], human)

        script = self.ep/'story.md'
        script.write_text('one two three Count with me!')
        submit(script)
        img = self.ep/'a.png'
        img.write_text('test')
        prompt = self.ep/'prompt.txt'
        prompt.write_text('图1“Count with me!”')
        plan = self.ep/'shot.json'
        plan.write_text(json.dumps(dict(module='video', task_type='reference_to_video',
            prompt_file=prompt.name, reference_images=[img.name],
            local_only=dict(part=1,sha256={img.name:digest(img)}))))
        extras = []
        if mode=='manual':
            with self.assertRaises(SystemExit):
                step(self.ep,'review',prompt,plan)
            board = self.ep/'九宫格.png'
            board.write_text('board')
            extras.append(board)
        submit(prompt,plan,*extras)
        with self.assertRaises(SystemExit):
            check_plan(self.ep,plan,True)
        step(self.ep,'authorize','auto','10','test')
        self.assertEqual(self.state()['authorization']['limit'],2)
        check_plan(self.ep,plan,True)
        prompt.write_text('图1“Changed!”')
        with self.assertRaises(SystemExit):
            check_plan(self.ep,plan,True)
        prompt.write_text('图1“Count with me!”')
        video = self.ep/'demo.mp4'
        subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i',
                        'color=white:s=160x90:d=0.4',str(video)],check=True)
        submit(video)
        submit(video)
        subtitle = self.ep/'demo.srt'
        subtitle.write_text('Count with me!')
        submit(video,subtitle)
        self.assertEqual(self.state()['stage'],10)
        step(self.ep,'rewind','2')
        self.assertNotIn('authorization', self.state())
        self.assertEqual(self.state()['phase'],2)

    def test_auto(self):
        self.run_flow('auto')

    def test_semi(self):
        self.run_flow('semi')

    def test_manual(self):
        self.run_flow('manual')

    def test_segment(self):
        from timeline import build
        from generate import run
        self.init('semi')
        for method in ('creative.develop','creative.design_check','craft.performance'):
            self.enterContext(patch(method))
        for method in ('timeline.shot_line','craft.acting_text'):
            self.enterContext(patch(method,return_value=''))
        src=self.ep/'story.json'
        data=dict(language=self.choice,title='Demo',actors=['a'],scene='世界观/场景库/a.png',type='故事动画型',
                  idea='demo',notes='demo',beats=[
                      dict(action='数一数',end=5,actor='a',en='Count with me!',zh='一起数'),
                      dict(action='伸手',end=15,actor='a',en='One, two, three!',zh='一二三'),
                      dict(action='停顿',end=30)])
        src.write_text(json.dumps(data))
        build(self.ep,src,'draft')
        step(self.ep,'review',src,self.ep/'draft/创作方案.md')
        step(self.ep,'approve','test')
        frame=self.ep/'key.png'
        frame.write_text('key')
        design=self.ep/'design.json'
        design.write_text(json.dumps([dict(frames=['key.png'],camera=['近景','中景']),
                                      dict(frames=['key.png'],camera=['全景'])]))
        build(self.ep,src,'shoot',design)
        step(self.ep,'review',*(self.ep/'shoot').iterdir())
        step(self.ep,'qc','test')
        step(self.ep,'authorize','2','20','test')
        plan=self.ep/'shoot/01.json'
        ids={k:'id'+str(i) for i,k in enumerate(json.loads(plan.read_text())['local_only']['sha256'].values())}
        calls=[]
        remote={}
        def stub(op,*args,body=None):
            calls.append(op)
            if op=='uuid':
                return dict(request_id='example')
            if op=='reserve':
                if not remote:
                    remote.update(id='abc',status='reserved',deployment_id='d',payload=dict(body,deployment_id='d'))
                    raise TimeoutError()
                self.assertEqual(remote['payload'],dict(body,deployment_id='d'))
            if op=='submit':
                remote.update(status='running')
            return remote
        def act(op,cost=10):
            return run(self.ep,plan,ids,op,cost,stub)
        self.assertEqual(len(act('preview')['image_ids']),3)
        with self.assertRaises(SystemExit):
            act('reserve',21)
        self.assertEqual(calls,[])
        with self.assertRaises(TimeoutError):
            act('reserve')
        act('reserve')
        self.assertEqual(calls.count('uuid'),1)
        act('submit')
        with self.assertRaises(SystemExit):
            act('submit')
        self.assertEqual(calls.count('submit'),1)
        self.assertEqual(act('status')['id'],'abc')
