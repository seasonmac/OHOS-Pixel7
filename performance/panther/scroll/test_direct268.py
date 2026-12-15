from unittest import TestCase
from direct268 import measure
class Direct(TestCase):
    def test_boundary(self):
        a,b,c=(1,2,3),(3,2,1),(1,2,1)
        obs=measure([0,10,20,30,40,50,60],[a,b,None,a,b,c,c])
        self.assertEqual(obs['changes'],2)
        self.assertEqual(obs['unknown'],2)
        self.assertEqual(obs['same'],1)
        self.assertEqual(obs['one'],1)
        self.assertEqual(obs['spans'],[30])
        self.assertEqual(obs['trailing'],20)
        self.assertEqual(obs['leading'],10)
    def test_no_signal(self):
        self.assertEqual(measure([1,2,4],[None,None,None])['trailing'],3)
    def test_order(self):
        with self.assertRaises(ValueError):measure([1,1],[None,None])
