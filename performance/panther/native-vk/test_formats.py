import unittest
from test_window import report
from verify_formats import verify_formats


def matrix():
    groups = []
    for name in ('RGBA','RGBX','BGRA','BGRX'):
        view = 'ffff0000 ff00ff00' if name[3]=='X' else '55ff0000 aa00ff00'
        groups.append('format='+name+'\n'+report().replace('EGLImage verified',
            f'layout={name} pitch=4352\nview={view}\nEGLImage verified'))
    return '\n'.join(groups)


class FormatTest(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(verify_formats(matrix()), 640)

    def test_bad_layout_alpha_or_swap(self):
        for old,new in [('format=BGRX','format=BGRA'),('layout=BGRA','layout=RGBA'),
                        ('pitch=4352','pitch=4320'),('ffff0000','55ff0000'),
                        ('55ff0000','550000ff'),('blits=0','blits=32'),('rc=0','rc=1')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                verify_formats(matrix().replace(old,new,1))
