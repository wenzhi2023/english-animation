import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from pace import review
from timeline import performance


class PaceTests(unittest.TestCase):
    def test_pause_and_repeat(self):
        events = [dict(end=8, action='turn', change='found')]
        result = review(events, [(0,1,'Where?'),(6,7,'Where!')],8)
        self.assertEqual(review(events, [], 7.9999)["annotations"], 1)
        self.assertEqual(len(result['review']),3)
        with self.assertRaises(ValueError):
            review(events,[(1,3,'a'),(2,4,'b')],8)
        with self.assertRaises(ValueError):
            review(events,[],10)

    def test_performance(self):
        self.assertEqual(performance({}), '')
        self.assertIn('转身',performance(dict(emotion='惊',reaction='转身',change='落地')))
        with self.assertRaises(SystemExit):
            performance(dict(change='落地'))

    def test_sound(self):
        from effects import filters
        cue = dict(page='https://mixkit.co/free-sound-effects/bubbles/',at=1,length=.3,db=-15)
        self.assertIn('adelay=1000',filters([cue],3,[(0,.95)]))
        with self.assertRaises(ValueError):
            filters([cue],3,[(1.1,2)])
        with self.assertRaises(ValueError):
            filters([dict(cue,page='https://mixkit.co.invalid')],3,[])
