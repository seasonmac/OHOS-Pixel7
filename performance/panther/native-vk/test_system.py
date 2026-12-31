import unittest
from verify_app import check as app
from verify_system import check as system

class Evidence(unittest.TestCase):
    def test_system(self):
        sample='''digest  /system/file
GL_VENDOR: ARM
GL_RENDERER: Mali-G710
device queue pass
verified OHOS swapchain 32x1080x2400
crw-rw---- 1 graphics shader_cache
frames=123 submitted=123 fallback=0 lost=0
'''+'verified 32 windows\nEGLImage verified\n'*2
        digest='digest  /system/file'
        self.assertEqual(system(sample,digest),123)
        for bad in ('digest','ARM','Mali-G710','device queue pass','EGLImage verified','shader_cache',
                    'submitted=123','fallback=0','lost=0','verified OHOS swapchain'):
            with self.assertRaises(ValueError):
                system(sample.replace(bad,'bad'),digest)

    def test_application(self):
        report='RESULT PASS_SHADER_32%20Mali-G710%20WebGL%202.0%20(OpenGL)'
        proc='pid=45\nom.ohos.browser\nUid: 20010040\nGroups: 1097 3099\nlibpanther_egl.so libpanther_mali.so -> /dev/mali0'
        self.assertTrue(app(report,proc))
        for bad in ('20010040','3099','libpanther_egl.so','/dev/mali0'):
            with self.assertRaises(ValueError):
                app(report,proc.replace(bad,'0'))
        with self.assertRaises(ValueError):
            app(report.replace('Mali-G710','softpipe'),proc)

class Runtime(unittest.TestCase):
    def test_counters(self):
        from verify_runtime import check, counters
        row, = counters('Panther RSUniRender screen frames=100 submitted=100 fallback=0 lost=0 '
                        'yuvTextures=50 dmaTextures=10 bitmapUploads=0 gpuCaptures=3 '
                        'captureFallback=0 captureFailed=0')
        check([row])
        for key in ('fallback', 'lost', 'bitmapUploads', 'captureFallback', 'captureFailed'):
            with self.assertRaises(ValueError):
                check([dict(row, **{key: 1})])
        with self.assertRaises(ValueError):
            check([row, dict(row, frames=99, submitted=99)])
        with self.assertRaises(ValueError):
            counters('Panther RSUniRender screen frames=10')

class Fences(unittest.TestCase):
    def test_failed_export(self):
        from verify_fences import check
        for vulkan, sample in [
            (True, "Mali-G710 vendor=13b5\nrelease rc=0 fd=21 waits=1\n"
                   "verified OHOS swapchain 1x1080x2400\ndevice queue pass\nrc=0"),
            (False, "renderer=Mali-G710\nEGLImage verified\ndamage extension 1, pitch 4352\n"
                    "egl release fd=21\nverified 1 windows\nrc=0")]:
            check(sample, vulkan, 1)
            for bad in [sample.replace('fd=21', 'fd=-1'),sample.replace('verified','failed'),
                        sample.replace('rc=0','rc=1')]:
                with self.assertRaises(ValueError):
                    check(bad, vulkan, 1)

class Video(unittest.TestCase):
    def test_direct(self):
        from verify_video import check_playback
        def sample(n):
            return f'yuvTextures={n} videoImports={n} videoUploads=0'
        self.assertEqual(check_playback(sample(8),sample(13),sample(17)),9)
        for bad in ('',sample(8),sample(13).replace('Uploads=0','Uploads=1'),
                    sample(13).replace('Imports=13','Imports=12')):
            with self.assertRaises(ValueError):
                check_playback(sample(8),bad,sample(17))

class Presentation(unittest.TestCase):
    def test_fence_delivery(self):
        from verify_async import trace_check,screen_check,display_check
        from test_verify import FRAME
        trace=FRAME+'PantherVK handoff fd=75 rc=0'
        self.assertEqual(trace_check(trace),1)
        for bad in [FRAME,trace.replace('75','-1'),trace.replace('fd=75 rc=0','fd=75 rc=2')]:
            with self.assertRaises(ValueError):
                trace_check(bad)
        row='Panther RSUniRender screen frames=3 submitted=3 fenced=3 syncSubmit=0 presentFailed=0 lost=0 fallback=0'
        self.assertEqual(screen_check(row),3)
        for key in ['fenced=3','syncSubmit=0','presentFailed=0']:
            with self.assertRaises(ValueError):
                screen_check(row.replace(key,key[:-1]+'1'))
        stats='rs=123 fds=21\nunderrun_cnt 0\necc_cnt 0\nidma_err_cnt 0\nframe_done_count '
        data=stats+'12\n'+stats+'18\n'
        self.assertEqual(display_check(data),6)
        for bad in [data.replace('18','12'),data.replace('ecc_cnt 0','ecc_cnt 1')]:
            with self.assertRaises(ValueError):
                display_check(bad)

class Waits(unittest.TestCase):
    def test_wait_order(self):
        from verify_waits import match
        trace='\n'.join(f'( {pid}) [001] .....  10.{t}: dma_fence_{event}: driver=mali '
                        'timeline=0-1072_2-24-kcpu context=24 seqno=1655'
                        for pid,t,event in [(899,1,'wait_start'),(300,2,'signaled'),(899,3,'wait_end')])
        self.assertEqual(match(trace,1072,899)[:2],(1,1))
        for bad in [trace.replace('10.2','10.4'),trace.replace('wait_end','x'),trace.replace('1072','1')]:
            with self.assertRaises(ValueError):
                match(bad,1072,899)

class Capture(unittest.TestCase):
    def test_distinct_threads(self):
        from verify_capture import verify_threads, verify_counters
        from trace_stats import SPANS
        trace='\n'.join(f' thread-{tid}  ( 100) [001] .....  1.1: tracing_mark_write: B|100|H:{SPANS[key]}'
            for tid, keys in [(123,('capture','allocation','capture_submit')),
                              (456,('completion','fence_wait','readback'))] for key in keys)
        self.assertEqual(verify_threads(trace),1)
        for bad in [trace.replace('456','123'),trace.replace('readback','missing')]:
            with self.assertRaises(ValueError):
                verify_threads(bad)
        row='asyncCaptures=4 gpuCaptures=4 captureFallback=0 fenced=8 captureFailed=0'
        self.assertEqual(verify_counters(row),4)
        with self.assertRaises(ValueError):
            verify_counters(row.replace('asyncCaptures=4','asyncCaptures=3'))
