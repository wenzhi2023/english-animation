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
