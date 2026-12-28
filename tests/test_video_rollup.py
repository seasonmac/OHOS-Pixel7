from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import video_rollup as video


class RollupTest(unittest.TestCase):
    def test_wrong_lp_never_creates_output(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            lp = root/'lp.img'
            lp.write_bytes(bytes(405504))
            with self.assertRaises(ValueError):
                video.build(root, lp, root, root, root, root, root/'output')
            self.assertFalse((root/'output').exists())

    def test_unexpected_or_mismatched_payload_never_opens_image(self):
        with tempfile.TemporaryDirectory() as d, patch.object(video, 'snapshot') as read:
            root = Path(d)
            src = root/'lib.so'
            src.write_bytes(b'not the expected payload')
            files = {video.MIF: src}
            for pins in ({}, {video.MIF: '0'*64}):
                with self.assertRaises(ValueError):
                    video.overlay(root/'system.img', files, pins)
            read.assert_not_called()

    def test_no_replacement_of_existing_compat_library(self):
        with tempfile.TemporaryDirectory() as d, patch.object(video, 'debug') as write:
            root = Path(d)
            src = root/'lib.so'
            src.write_bytes(b'test')
            name = video.SOHU + '/libhttp.z.so'
            with patch.object(video, 'snapshot', return_value={name: ('file',)}):
                with self.assertRaisesRegex(ValueError, 'new files'):
                    video.overlay(root/'system.img', {name: src}, {name: video.digest(src)})
            write.assert_not_called()
