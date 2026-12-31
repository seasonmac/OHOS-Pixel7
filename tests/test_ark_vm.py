import unittest

from ports.phone.ark.check_vm import check_events, check_profile


class ArkVMTest(unittest.TestCase):
    def test_profile(self):
        def node(i,name,line,children):
            return dict(id=i,children=children,callFrame=dict(functionName=name,
                        lineNumber=line,url='ark/workload.js'))

        profile = dict(tid=42,startTime=100,endTime=800100,samples=[2]*800,timeDeltas=[1000]*800,
                       nodes=[node(1,'profileSlices',7,[2]),node(2,'profileBatch',2,[])])
        def reply(**changes):
            return dict(id=4,result=dict(profile=dict(profile,**changes)))

        self.assertEqual(check_profile(reply(),42),(800000,800,800))
        for bad in (reply(tid=43), reply(timeDeltas=[999]*800), reply(samples=[3]*800),
                    reply(nodes=[node(1,'profileSlices',7,[]),node(2,'profileBatch',2,[])])):
            with self.assertRaises(ValueError):
                check_profile(bad,42)

    def test_dispatch(self):
        def event(tid,text):
            return f'12-25 13:00:00.123 42 {tid} I Ark: {text}\n'
        requests = ''
        for method in ('enable','setSamplingInterval','start','stop'):
            requests += event(43,'WsServer OnMessage: {"method":"Profiler.'+method+'"}')
            if method in ('start','stop'):
                requests += event(42,'DFXJSNApi::'+method.title()+'CpuProfilerForInfo')
            requests += event(42,'ProtocolHandler::SendResponse: success')
        log = requests+event(42,'StopDebug end')
        check_events(log,'42','43',False)
        for bad in (log.replace('42 I Ark: DFX','43 I Ark: DFX'),
                    log.replace('42 I Ark: Protocol','43 I Ark: Protocol'),
                    log.replace('Profiler.stop','Profiler.start'),requests):
            with self.assertRaises(ValueError):
                check_events(bad,'42','43',False)
