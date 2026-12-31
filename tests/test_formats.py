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
