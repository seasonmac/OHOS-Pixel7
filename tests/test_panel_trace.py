import unittest

from tools.graphics.panel_trace import switch


def block(period):
    events = []
    commands = ['f0 5a 5a','60 08','f7 0f','f0 a5 a5']
    for i,cmd in enumerate(commands):
        events.append(f'TX 3.0000{i}0 {int(i==3)} {cmd}')
        events.append(f'FIFO 3.0000{i}5 {i+1} 4')
    events.append('DSIRQ 3.000060 345')
    events.extend(f'TE 3.{i*period:06d} 420' for i in range(1,26))
    header = f'# entries-in-buffer/entries-written: {len(events)}/{len(events)}'
    return '\n'.join([header]+events+[f'DSIM 3.0000{i}3 {cmd[:2]}' for i,cmd in enumerate(commands)])


class PanelTraceTest(unittest.TestCase):
    def test_command_accepted_by_controller_is_not_enough(self):
        self.assertFalse(switch(block(16600),90,'420')['matched'])
        self.assertTrue(switch(block(11111),90,'420')['matched'])

    def test_incomplete_and_stale(self):
        for old,new in [('60 08','60 00'),('1 f0 a5','0 f0 a5'),('34/34','34/35'),
                        ('DSIM 3.000003','DSIM 2.000003'),('035 4 4','035 3 4'),
                        ('420','421'),('DSIRQ 3.000060','DSIRQ 3.000001')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                switch(block(11111).replace(old,new,1),90,'420')
