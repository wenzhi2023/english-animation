import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import generate
import workflow
from stage import digest
from takes import authorization, check_capacity, review_source


class Takes(unittest.TestCase):
    @patch('album.verify')
    def test_edition_requires_new_design_and_preserves_previous(self, verify):
        from stage import step
        old = dict(phase=2, files={'v1/01.txt':'abc'})
        story = dict(phase=1, action='approve', reply='新版重新计次')
        design = dict(phase=2, action='qc', files={'v2/01.txt':'abc'})
        self.state.update(mode='semi', phase=3,stage=8,history=[old,story,design])
        self.state.pop('authorization')
        self.progress.write_text(json.dumps(self.state))
        with self.assertRaises(SystemExit):
            step(self.root,'new-edition',story['reply'])
        design['files']['v2/01.txt']='def'
        self.progress.write_text(json.dumps(self.state))
        with self.assertRaises(SystemExit):
            step(self.root,'new-edition','unconfirmed')
        step(self.root,'new-edition',story['reply'])
        result=json.loads(self.progress.read_text())
        self.assertEqual(result['history'][-1]['previous_edition_jobs'],[self.job])
        self.assertEqual(result['authorization']['limit'],4)
        with self.assertRaises(SystemExit):
            step(self.root,'new-edition',story['reply'])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.progress = self.root/'项目进度.json'
        self.cfg = self.root/'shot.json'
        self.cfg.write_text('{}')
        self.raw = self.root/'first.mp4'
        self.raw.write_bytes(b'first')
        self.job = dict(part=1,id='a',attempted=True,status='completed',file=self.raw.name,
                        sha256=digest(self.raw),cost=3)
        self.state = dict(version=4, total=2,part=1,jobs=[self.job],pending={},
                          authorization=authorization(2,12,'test'))
        self.call = Mock()

    def retry(self, reason='镜头截断'):
        self.progress.write_text(json.dumps(self.state))
        with patch('generate.check_plan'),patch('generate.payload',return_value={'module':'video'}):
            return generate.run(self.root,self.cfg,{},'retake',3,self.call,reason=reason)

    def test_no_network_for_invalid_retake(self):
        with self.assertRaises(SystemExit):
            self.retry(' ')
        self.job['status']='running'
        with self.assertRaises(SystemExit):
            self.retry()
        self.job['status']='completed'
        self.raw.write_bytes(b'changed')
        with self.assertRaises(SystemExit):
            self.retry()
        self.call.assert_not_called()

    def test_budget_and_retired_takes(self):
        self.state['authorization']['budget']=5
        with self.assertRaises(SystemExit):
            self.retry()
        self.state['authorization']['budget']=12
        self.state['history']=[dict(retired_jobs=[dict(part=1)])]
        with self.assertRaisesRegex(SystemExit,'两次'):
            self.retry()
        check_capacity(self.state,2,adding=True)
        self.call.assert_not_called()

    def test_remote_mismatch(self):
        self.call.return_value=dict(id='a',status='running')
        with self.assertRaises(SystemExit):
            self.retry()
        self.call.assert_called_once_with('inspect','--task','a')
        self.assertEqual(json.loads(self.progress.read_text()),self.state)

    def test_plain_v4(self):
        self.call.side_effect=[dict(id='a',status='completed'),dict(request_id='second'),
            dict(id='b',status='reserved',payload=dict(module='video',request_id='second'))]
        job=self.retry()
        self.assertEqual(job['retake_of']['sha256'],digest(self.raw))
        self.assertEqual(job['retake_of']['reason'],'镜头截断')
        with self.assertRaises(SystemExit):
            review_source(self.root,json.loads(self.progress.read_text()))

    def test_custom_workflow_same_settings_two_successes(self):
        def step(action,*args):
            return workflow.step(self.root,dict(id='new',version=1),['design','film'],
                                 action,*args,validate=lambda *_:None)
        prompt=self.root/'prompt.txt'
        prompt.write_text('图1 伸手。')
        img=self.root/'key.png'
        img.write_bytes(b'test')
        self.cfg.write_text(json.dumps(dict(module='video',task_type='reference_to_video',
            duration=5,aspect_ratio='16:9',prompt_file=prompt.name,reference_images=[img.name],
            local_only=dict(part=1,sha256={img.name:digest(img)}))))
        step('init')
        step('review',self.cfg,prompt)
        step('approve','test')
        step('authorize',2,12,'test')
        tasks={}
        def remote(op,*args,body=None):
            if op=='uuid':
                return dict(request_id=str(len(tasks)+1))
            if op=='reserve':
                key=body['request_id']
                tasks[key]=dict(id=key,status='reserved',payload=body)
                return tasks[key]
            task=tasks[args[1]]
            if op=='submit':
                task['status']='completed'
            if op=='download':
                Path(args[-1]).write_text(task['id'])
            return task
        def act(action):
            return generate.run(self.root,self.cfg,{digest(img):'image'},action,3,remote,reason='动作错位')
        for op in ('reserve','submit','download','retake','submit','download'):
            act(op)
        state=step('status')
        self.assertEqual(sum(j['cost'] for j in state['jobs']),6)
        self.assertEqual(review_source(self.root,state).read_text(),'2')
        self.assertEqual((self.root/state['jobs'][0]['file']).read_text(),'1')
        with self.assertRaisesRegex(SystemExit,'两次'):
            act('retake')
        self.assertEqual(len(tasks),2)
