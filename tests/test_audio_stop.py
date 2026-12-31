import unittest

from tools.audio.stop import check


def sample(guarded, pause):
    mapping = ('/data/local/tmp/stop.12345678' if guarded else '/system/lib64/platformsdk')
    mapping = 'mapped '+mapping+'/libaudio_stream_client.z.so\n'
    log = '11111111-1111-1111-1111-111111111111\n539 900\npid=123\n'+mapping
    for i in range(1,7):
        log += (f'callbacks={i*10} frames={i*48000} written={i*48000} position={i*48000} '
                f'timestamp={i*1000000000} underruns=0\n')
    log += ('paused\n' if pause else '') + mapping
    log += 'stopped '+('pause drops=0' if pause else 'direct drops=2')+'\nRELEASED\n539 900\n'
    events = ['[PauseAudioStream]Pause SUCCESS, sessionId 57'] if pause else []
    events.append('[StopAudioStream]Stop begin for sessionId 57 uid: 0')
    if not pause:
        events.extend(['[DrainAudioStreamInner]stopFlag:1',
                       '[DrainAudioStreamInner]Drain stream SUCCESS, sessionId: 57'])
    elif not guarded:
        events.append('[DrainAudioStreamInner]Drain failed. Illegal state:5')
    events.append('[StopAudioStream]Stop SUCCESS, sessionId: 57, uid: 0')
    return log+''.join('12-25 12:59:00.000 123 123 I Client: '+s+'\n' for s in events)


class StopTest(unittest.TestCase):
    def test_dispatch(self):
        for guarded in (True,False):
            for pause in (True,False):
                raw = sample(guarded,pause)
                self.assertEqual(check(raw,guarded,pause)[-1],0 if pause else 2)
                for bad in [sample(not guarded,pause),raw.replace('underruns=0','underruns=1',1),
                            raw.replace('123 123','123 124'),raw.replace('RELEASED','failed'),
                            raw.replace('539 900','539 901',1),raw.replace('Stop SUCCESS','Stop failed')]:
                    with self.assertRaises(ValueError):
                        check(bad,guarded,pause)

    def test_drain(self):
        for guarded in (True,False):
            raw = sample(guarded,False)
            with self.assertRaises(ValueError):
                check(raw.replace('Drain stream SUCCESS','Drain failed'),guarded,False)
            log = sample(not guarded,True)
            other = log[log.index('12-25'):]
            raw = sample(guarded,True)
            with self.assertRaises(ValueError):
                check(raw[:raw.index('12-25')]+other,guarded,True)

    def test_stop_trace(self):
        from tools.audio.stop import trace_offsets

        def event(us, pid, label):
            return f' 10.{us:06d}: tracing_mark_write: B|{pid}|H:{label}|I35\n'

        start = '# entries-in-buffer/entries-written: 200/200\nTRACE_DONE\n'
        start += event(1000, 123, 'RendererInClientInner::StopAudioStream 57')
        stop = event(240000, 539, 'HpaeRendererStreamImpl::Stop[57]')
        self.assertEqual(trace_offsets(sample(True, True)+start+stop, True), [])
        empty = '[57]HpaeSinkInputNode::DoProcess underflow'
        log = sample(False, False)+start+event(2000, 539, 'HpaeRendererStreamImpl::Drain[57]')
        log += event(238000, 539, empty)+stop+event(259000, 539, empty)
        self.assertEqual(trace_offsets(log, False), [-2000, 19000])
        for bad in [log.replace('200/200','199/200'), log.replace('TRACE_DONE',''),
                    log.replace('238000','001500'), log.replace('drops=2','drops=1'),
                    log.replace('[57]Hpae','[58]Hpae'), log.replace('B|539','B|901')]:
            with self.assertRaises(ValueError):
                trace_offsets(bad, False)

    def test_tail(self):
        from tools.audio.tail import account
        raw = sample(False, False) + 'final callbacks=301 frames=288960 written=288000\n'
        raw += '# entries-in-buffer/entries-written: 900/900\nTRACE_DONE\n'
        def mark(label):
            return 'tracing_mark_write: B|539|H:'+label+'|I35\n'
        read = mark('[57]RendererInServer OnWriteData cacheCount:1')
        empty = read+mark('[57]RendererInServer near underrun')+mark('[57]HpaeSinkInputNode::DoProcess underflow')
        raw += mark('HpaeRendererStreamImpl::Start[57]') + empty + read*299
        raw += mark('HpaeRendererStreamImpl::Drain[57]') + read + empty
        raw += mark('HpaeRendererStreamImpl::Stop[57]') + empty
        self.assertEqual(account(raw,960)[3:], (288000,300,0,960,1,2))
        for bad in (raw.replace('900/900','890/900'),raw.replace(read,'',1),
                    raw.replace('written=288000','written=287999'),raw.replace('[57]Renderer','[58]Renderer')):
            with self.assertRaises(ValueError):
                account(bad,960)
