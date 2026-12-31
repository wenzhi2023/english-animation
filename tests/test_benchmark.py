import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from inspect_video import loudness, subtitle_windows
from rehearse import preview
from review import report, WEIGHTS


def case():
    scores = dict.fromkeys(WEIGHTS)
    scores['开场'] = 8
    return (dict(name='A', sha256='a', scores=scores, evidence=[[1,['开场'],'跳起']],
                 issues=[], next='保留'), dict(sha256='a', duration=2, lufs=None, lra=None))


class Benchmark(unittest.TestCase):
    def test_common(self):
        self.assertEqual(sum(WEIGHTS.values()), 100)
        a, b = case(), case()
        a[0]['scores']['声音'] = 0
        a[0]['evidence'].append([0,['声音'],'削波'])
        self.assertIn('8/100', report([a,b]))
        self.assertIn('80.0', report([a,b]))

    def test_invalid(self):
        for key, value in [('sha256','b'), ('evidence',[]), ('evidence',[[2,['开场'],'晚']])]:
            d, m = case()
            d[key] = value
            with self.assertRaises(ValueError):
                report([(d,m)])
        d, m = case()
        d['scores']['开场'] = 11
        with self.assertRaises(ValueError):
            report([(d,m)])

    def test_rehearsal(self):
        beat = dict(action='</script>',end=1)
        self.assertEqual(preview([beat], Path('.'), None).count('</script>'), 1)
        with self.assertRaises(ValueError):
            preview([beat,beat], Path('.'), None)

    def test_audio(self):
        self.assertEqual(loudness('I: -19 LUFS Summary: I: -16.2 LUFS LRA: 5.1 LU'),
                         dict(lufs=-16.2,lra=5.1))
        self.assertIsNone(loudness('no audio')['lufs'])

    def test_subtitles(self):
        cue = '1\n00:00:01,500 --> 00:00:02,500\nRun!\n跑！'
        self.assertEqual(subtitle_windows(cue, 3)[0]['sample'], [1.5, 2.0, 2.42])
        with self.assertRaises(ValueError):
            subtitle_windows(cue, 2)
