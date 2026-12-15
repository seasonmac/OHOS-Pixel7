import subprocess
import unittest
from gesture import generate


class GestureTest(unittest.TestCase):
    def test_variants(self):
        for split in (True, False):
            for back in (True, False):
                script = generate(10, 11, 12, 13, 14, split, back)
                subprocess.run(['sh', '-n'], input=script, text=True, check=True)
                self.assertIn('seq 1 15', script)
                self.assertIn('540 620 540 1890' if back else '540 1890 540 620', script)
                self.assertIn('if [ "' + str(int(split)) + '" = 1 ];then', script)
                self.assertIn('taskset -p ff 12', script)
                for token in ('RSID', 'THREAD', 'COMPID', 'HOSTID', 'WORKID', 'COMMAND', 'ARM280', 'STREAM280'):
                    self.assertNotIn(token, script)

    def test_identity(self):
        with self.assertRaises(ValueError):
            generate(3, 3, 4, 5, 6)
