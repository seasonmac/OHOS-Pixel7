import unittest
from match268 import align,assign,changes
class Match(unittest.TestCase):
    def test_uncertain(self):
        reads=[(201,230,1,'x'),(420,500,2,'y')]
        self.assertEqual(assign(reads,200,300,10),None)
        self.assertEqual(assign(reads,400,500,10),None)
        self.assertEqual(assign(reads,400,520,10),reads[1])
        self.assertEqual(assign(reads*2,400,520,10),None)
    def test_clock(self):
        self.assertEqual(align([100,500],[300,701]),(200,201))
        with self.assertRaises(ValueError):align([100,500],[300,901])
        with self.assertRaises(ValueError):align([100],[300,400])
    def test_missing(self):
        self.assertEqual(changes([(1,2,3),(1,2,4),None,(1,2,3),(2,3,4)]),['base','stable','unknown','unknown','change'])
