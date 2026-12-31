import unittest

from tools.video.check_gpu_sync import blocks


class GpuSyncTest(unittest.TestCase):
    def test_actual_fences_and_complete_windows(self):
        log = 'pid=32\nfd_count=70 sync_files=1\n'
        for end in range(120, 601, 120):
            log += f'date time 32 43 I tag: GPUBlock end={end} exports=120 sync95=100 submit95=300\n'
        log += 'fd_count=69 sync_files=0\n'
        self.assertEqual(blocks(log, 'fence')[0], [(100, 300)] * 5)
        self.assertEqual(blocks(log.replace('exports=120', 'exports=0'), 'finish')[1], (70, 1))
        for bad in [log.replace('exports=120', 'exports=119', 1),
                    log.replace('end=600', 'end=480'),
                    log.replace('32 43', '42 43', 1),
                    log.replace('fd_count=69', 'fd_count=500'),
                    log + 'date time 32 43 I tag: release failed 4\n']:
            with self.assertRaises(ValueError):
                blocks(bad, 'fence')
