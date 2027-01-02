import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
import test_album
import album
import formats


class Router(unittest.TestCase):
    def setUp(self):
        test_album.AlbumTest.setUp(self)
        self.skill = self.root/'english-animation-demo'
        (self.skill/'scripts').mkdir(parents=True)
        (self.skill/'SKILL.md').touch()
        self.spec = dict(id='demo',version=1)
        (self.skill/'v4.json').write_text(json.dumps(dict(format=self.spec,production=dict(max_attempts=2))))
        (self.skill/'scripts/validate.py').write_text("print('{}')")
        patcher = patch.object(formats,'ROOT',self.root.resolve())
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), patch.object(sys, 'argv', ['album', str(self.root), 'EP1', *args]):
            album.main()
        return json.loads(buf.getvalue())

    def test_default_unchanged(self):
        self.assertNotIn('format', self.run_cli('--init')['context'])
        with self.assertRaises(SystemExit):
            self.run_cli('--format', 'demo')

    def test_route_not_from_data(self):
        with self.assertRaises(SystemExit):
            formats.route('../outside')

    def test_resume(self):
        self.run_cli('--format','demo','--init')
        self.assertEqual(self.run_cli()['context']['format']['id'],'demo')
        with self.assertRaises(SystemExit):
            formats.evaluate({'id':'demo','version':1}, {})

    def test_unregistered_type(self):
        self.assertEqual(formats.evaluate(self.spec,dict(format=self.spec)),{})
        self.assertIsNone(formats.fixed_roles(self.root,self.spec,{}))
        self.assertEqual(formats.review_files(self.spec,1,[]),[])
        with self.assertRaises(SystemExit):
            formats.adapter(dict(id='demo',version=2))
        with self.assertRaises(SystemExit):
            formats.route('missing')

    def test_independent_workflow(self):
        import workflow
        import stage
        def run(action,*args):
            return workflow.step(self.ep,self.spec,['text','art'],action,*args,
                                 validate=lambda name,paths: self.assertEqual(len(paths),1))
        run('init')
        with self.assertRaises(SystemExit):
            stage.step(self.ep,'review','file')
        file = self.ep/'text.md'
        file.write_text('one')
        run('review',file)
        file.write_text('two')
        with self.assertRaises(SystemExit):
            run('approve','yes')
        run('review',file)
        self.assertEqual(run('approve','yes')['stage'],'art')
        run('review',file)
        self.assertEqual(run('approve','done')['stage'],10)

    def test_retake_keeps_failed_charge(self):
        from generate import execute
        from unittest.mock import Mock
        self.ep.mkdir(parents=True)
        cfg=self.ep/'task.json'
        cfg.write_text('{}')
        failed=dict(status='failed', id='old', part=1, signature='previous', cost=1, attempted=True)
        state=dict(version=4, format=self.spec, part=1,total=2,pending={},
                   jobs=[failed], authorization=dict(limit=4,budget=4))
        self.progress.write_text(json.dumps(state))
        call=Mock(side_effect=[dict(id='old',status='failed'),dict(request_id='new'),
                               dict(id='newid',status='reserved',payload=dict(request_id='new',module='video'))])
        with patch('generate.check_plan'), patch('generate.payload',return_value={'module':'video'}):
            with self.assertRaises(SystemExit):
                execute(self.ep,'task.json',{},'reserve',1,call)
            self.assertFalse(call.called)
            execute(self.ep,'task.json',{},'retake',1,call)
            jobs=json.loads(self.progress.read_text())['jobs']
            self.assertEqual(jobs[0],failed)
            self.assertEqual(sum(j['cost'] for j in jobs),2)
            self.assertEqual(jobs[1]['id'],'newid')
            with self.assertRaises(SystemExit):
                execute(self.ep,'task.json',{},'retake',1,call)

    def test_explicit_voice_restart(self):
        from stage import step
        self.run_cli('--init')
        state=json.loads(self.progress.read_text())
        state.update(stage=8,phase=3,authorization=dict(limit=2),jobs=[dict(status='queued')])
        self.progress.write_text(json.dumps(state))
        with self.assertRaises(SystemExit):
            step(self.ep,'restart-voices','restart')
        cast=self.root/'角色库/角色.json'
        cast.write_text(cast.read_text()+'\n')
        with self.assertRaises(SystemExit):
            step(self.ep,'restart-voices','restart')
        state['jobs'][0]['status']='completed'
        self.progress.write_text(json.dumps(state))
        step(self.ep,'restart-voices','restart')
        fresh=json.loads(self.progress.read_text())
        self.assertEqual(fresh['phase'],2)
        self.assertNotIn('jobs',fresh)
        self.assertNotIn('authorization',fresh)
        self.assertEqual(fresh['history'][-1]['retired_jobs'],state['jobs'])
        album.verify(self.ep,fresh)
