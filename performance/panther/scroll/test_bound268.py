import unittest
from bound268 import extend,bounds
class Bound(unittest.TestCase):
    def test_strict(self):
        rows={i:(i,100*i-10,100*i-9,100*i,100*i+40,str(i%2)) for i in range(1,9)}
        reads=[(100*i+3,100*i+15,i%2+1,(i,i,i)) for i in range(1,7)]
        reads.extend([(710,750,2,(7,7,7)),(810,855,1,(8,8,8))])
        values=extend(rows,list(rows),reads,0,0,1)
        self.assertEqual(values[7][-1],(7,7,7))
        self.assertIsNone(values[8])
        reads.append((765,775,2,(2,2,2)))
        self.assertIsNone(extend(rows,list(rows),reads,0,0,1)[7])
    def test_conflict(self):
        rows={i:(i,i*100-10,i*100-9,i*100,i*100+40,'x') for i in range(1,6)}
        vals=extend(rows,list(rows),[(i*100+4,i*100+6,i,(1,2,3)) for i in rows],0,0,1)
        self.assertFalse(any(vals.values()))
    def test_bounds(self):
        self.assertEqual(bounds([(1,2,3),None,(3,4,5),(3,4,5),None]),(1,3))
