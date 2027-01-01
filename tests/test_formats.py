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
    setUp = test_album.AlbumTest.setUp

    def run_cli(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), patch.object(sys, 'argv', ['album', str(self.root), 'EP1', *args]):
            album.main()
        return json.loads(buf.getvalue())

    def test_default_unchanged(self):
        self.assertNotIn('format', self.run_cli('--init')['context'])
        with self.assertRaises(SystemExit):
            self.run_cli('--format', 'situational')

    def test_route_not_from_data(self):
        with self.assertRaises(SystemExit):
            formats.route('../outside')

    @patch('formats.route', return_value=({'id':'situational','version':1}, album.Path('demo')))
    def test_resume(self, route):
        self.run_cli('--format','situational','--init')
        self.assertEqual(self.run_cli()['context']['format']['id'],'situational')
        with self.assertRaises(SystemExit):
            formats.evaluate({'id':'situational','version':1}, {})

    def test_pair_scope(self):
        pair = dict(guide='a', learner='b')
        (self.root/'固定搭档.json').write_text(json.dumps(dict(situational=pair)))
        self.assertIsNone(album.fixed_roles(self.root,None,{}))
        spec = dict(id='situational')
        self.assertEqual(album.fixed_roles(self.root,spec,dict(a={},b={})),pair)
        with self.assertRaises(SystemExit):
            album.fixed_roles(self.root,spec,dict(a={}))

    def test_motion_preview_scope(self):
        self.assertIsNone(formats.check_preview(None,None,[]))
        self.assertIsNone(formats.check_preview({'id':'other'},None,[]))
        for paths in ([],[album.Path('a.mp4'),album.Path('b.mp4')]):
            with self.assertRaisesRegex(SystemExit,'动作预演'):
                formats.check_preview({'id':'situational'},None,paths)

    def test_retake_keeps_failed_charge(self):
        from generate import execute
        from unittest.mock import Mock
        self.ep.mkdir(parents=True)
        cfg=self.ep/'task.json'
        cfg.write_text('{}')
        failed=dict(status='failed', id='old', part=1, signature='previous', cost=1, attempted=True)
        state=dict(version=4, format={'id':'situational'}, part=1,total=2,pending={},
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
