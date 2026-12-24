"""Rebuild the pinned SecondaryRender HAR locally with IJK's native swresample path."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

def run(*args):
    subprocess.run(args, check=True)


def check(file, expected):
    if hashlib.sha256(Path(file).read_bytes()).hexdigest() != expected:
        raise ValueError('unexpected input: '+str(file))


def audio_swr(source):
    # Keep the public FFPlayer layout, the video pipeline and all seek logic.
    a = source.index('static int audio_thread(void *arg)\n{')
    b = source.index('static int decoder_start(', a)
    c = source.index('    case AVMEDIA_TYPE_AUDIO:\n#if CONFIG_AVFILTER\n        {\n            AVFilterContext *sink;', b)
    d = source.index('        /* prepare audio output */', c)
    if (source[a:b].count('#if CONFIG_AVFILTER') != 4 or
            source[c:d].count('#if CONFIG_AVFILTER') != 1 or
            'swr_convert(is->swr_ctx' not in source[b:c]):
        raise ValueError('unexpected IJK audio conversion code')
    def direct(block):
        return block.replace('#if CONFIG_AVFILTER', '#if 0 /* No aresample filter in the pinned FFmpeg build. */')
    return source[:a]+direct(source[a:b])+source[b:c]+direct(source[c:d])+source[d:]


def frame_trace(source, native, pace):
    def apply(path, changes):
        text = path.read_text()
        for before, after in changes:
            if text.count(before) != 1:
                raise ValueError('unexpected frame trace anchor: ' + before)
            text = text.replace(before, after)
        include = '#include "frame_trace.h"\n'
        path.write_text(text if text.startswith(include) else include + text)

    shutil.copy(Path(__file__).with_name('frame_trace.h'), native)
    apply(source, [
        ('unsigned rendered = 0;', 'unsigned rendered = 0; PantherFrameTrace trace;'),
        ('bool consumed = false;', 'long long pts, ready; bool consumed = false;'),
        ('new Ticket{generation, slot.index}', 'new Ticket{generation, slot.index, attr.pts, PantherFrameTrace::now()}'),
        ('int result = display ?', 'const auto begin = PantherFrameTrace::now(); int result = display ?'),
        ('if (result || (display &&', 'if (!result && display) generation->trace.record("codec",pts,ready,begin);\n        if (result || (display &&'),
    ])
    if pace:
        # Diagnostic control for the pinned 30 fps clip. Never pace other media.
        apply(native/'secondary.cpp', [
            ('if (error || !eglSwapBuffers(display,surface))', '''if (!error) {
            const auto remaining = 10000 - (PantherFrameTrace::now() - ready);
            if (remaining > 0 && remaining <= 10000)
                std::this_thread::sleep_for(std::chrono::microseconds(remaining));
        }
        if (error || !eglSwapBuffers(display,surface))'''),
        ])
    apply(native/'secondary.cpp', [
        ('unsigned frames = 0;', 'unsigned frames = 0; PantherFrameTrace trace;'),
        ('Lease lease{image};', 'const auto ready = PantherFrameTrace::now(); Lease lease{image};'),
        ('glDrawArrays(GL_TRIANGLE_STRIP,0,4);', 'const auto drawStart = PantherFrameTrace::now(); glDrawArrays(GL_TRIANGLE_STRIP,0,4);'),
        ('if (frames++ % 120', 'trace.record("swap",0,ready,drawStart);\n        if (frames++ % 120'),
    ])


def build():
    src = Path(os.environ['IJK_ROOT']).resolve()/'native'
    cache = Path(os.environ['IJK_CACHE']).resolve()
    sdk = Path(os.environ.get('OHOS_NATIVE_HOME', Path.home()/'Library/OpenHarmony/Sdk/23/native')).resolve()
    original = src/'original/ijkplayer.har'
    check(original,'855442e96eebe20d358cc5c6d5c0f074cf441f53a55580ba24256ec74664853e')
    check(cache/'ijk.har','e584cf01a901dc500a632b51578ec935996a3ac1b9f19ddb3c475fb1668a9942')
    check(cache/'ff.tgz','bcedd7683e00c45b94262c25b4d28d76870843f5f6a5c6dfee89141a0217d9b1')
    check(cache/'sound.tgz','a8850dd7e1465681b55b2ab12fe86d593b6a9198e77b08bb99b6ec58d5f64a44')
    dest = Path(sys.argv[1]).resolve()
    work = Path(tempfile.mkdtemp(prefix='ijk-swr.',dir=dest.parent))
    print(work,flush=True)
    os.chdir(work)
    run('git','clone','-q','--local','--no-hardlinks','--no-checkout',cache/'upstream','upstream')
    run('git','-C','upstream','checkout','-q','--detach','1f421ee4a3fd5807998363a2de3b7055293ab495')
    run('git','-C','upstream','apply','--unidiff-zero',src/'ijkplayer-2.0.5.patch')
    cpp=Path('upstream/ijkplayer/src/main/cpp')
    core=cpp/'ijkplayer'
    shutil.copy(src/'hardware_video.cpp',core/'ohos/ffpipenode_ohos_mediacodec_vdec.cpp')
    play=core/'ff_ffplay.c'
    play.write_text(audio_swr(play.read_text()))
    trace = os.getenv('IJK_PCM_TRACE') == '1'
    block = os.getenv('IJK_PCM_BLOCK_MS', '0')
    if block not in ('0', '40'):
        raise ValueError('unsupported PCM block')
    stages = os.getenv('IJK_FRAME_TRACE') == '1'
    if stages and not trace:
        raise ValueError('frame tracing requires the isolated PCM trace build')
    gpu = os.getenv('IJK_GPU_SYNC', '')
    pace = os.getenv('IJK_PACE_TEST') == '1'
    if pace and (not stages or gpu != 'finish'):
        raise ValueError('pacing control requires frame tracing and glFinish')
    if gpu not in ('', 'finish', 'fence'):
        raise ValueError('unsupported GPU sync mode')
    if gpu or trace or block != '0':
        if trace and (os.getenv('IJK_CLOCK') != '1' or not os.getenv('VIDEO_CLIP')):
            raise ValueError('renderer diagnostics require the isolated clock HAP')
        temporary = work/'trace-native'
        temporary.mkdir()
        for name in ('CMakeLists.txt', 'secondary.cpp', 'surface.h'):
            shutil.copy(src/name, temporary)
        if gpu:
            patch = Path(__file__).resolve().with_name('ohbili-fence.patch')
            run('patch', '-s', '-F0', '-d', temporary, '-p1', '-i', patch)
            with (temporary/'CMakeLists.txt').open('a') as cm:
                if trace:
                    cm.write('\ntarget_compile_definitions(ijkplayer PRIVATE PANTHER_GPU_TRACE)\n')
                if gpu == 'fence':
                    cm.write('\ntarget_compile_definitions(ijkplayer PRIVATE PANTHER_GPU_FENCE)\n')
        if stages:
            frame_trace(core/'ohos/ffpipenode_ohos_mediacodec_vdec.cpp', temporary, pace)
        src = temporary
    if trace or block != '0':
        audio = cpp/'ijksdl/audio/ijksdl_aout_android_opensles.c'
        # The ordinary build imports the factory from prebuilt libijksdl.
        # Rename the local factory so the pipeline cannot pick up the prebuilt one.
        with (src/'CMakeLists.txt').open('a') as cm:
            cm.write("""
target_sources(ijkplayer PRIVATE "${WORK}/upstream/ijkplayer/src/main/cpp/ijksdl/audio/ijksdl_aout_android_opensles.c")
target_compile_definitions(ijkplayer PRIVATE SDLAoutCreateForOpenSLES=PantherClockCreate
    SDL_AoutAndroid_IsObjectOfOpenSLES=PantherClockIsObject)
target_link_libraries(ijkplayer PRIVATE ohaudio)
""")
        text = audio.read_text()
        if block == '40':
            start = '    OH_AudioStreamBuilder_GenerateRenderer('
            if text.count(start) != 1:
                raise ValueError('renderer generation changed')
            text = text.replace(start, """    // Request a 40 ms callback. A rejected hint keeps the system default.
    OH_AudioStreamBuilder_SetFrameSizeInCallback(opaque->rendererBuilder, desired->freq / 25);
""" + start)
        if os.getenv('IJK_EARLY_CLOCK') == '1':
            gate = 'nowTime - opaque->lastCalcTime < MIN_CALC_INTERVAL_TIME'
            if block != '40' or text.count(gate) != 1:
                raise ValueError('early calibration requires pinned 40 ms renderer')
            text = text.replace(gate, """opaque->framesWrittenNeedTime == 0
        ? opaque->writtenLen * US_TO_S <
            240000LL * opaque->formatPcm.samplesRate * opaque->bytes_per_frame
        : nowTime - opaque->lastCalcTime < MIN_CALC_INTERVAL_TIME""")
        audio.write_text(text)
    if trace and os.getenv('IJK_SEEK') == '1':
        anchor = '        set_clock_at(&is->audclk, is->audio_clock -'
        written = '    opaque->writtenLen += bufferLen;'
        code = play.read_text()
        if code.count(anchor) != 1 or text.count(written) != 1:
            raise ValueError('missing audio mapping anchor')
        play.write_text('__thread long long pantherMediaEnd;\n' + code.replace(anchor, """
        pantherMediaEnd = (long long)((is->audio_clock -
            (double)is->audio_write_buf_size / is->audio_tgt.bytes_per_sec) * 1000000);
""" + anchor))
        text = 'extern __thread long long pantherMediaEnd;\n' + text.replace(written, written + """
    if (opaque->writtenLen % (bufferLen * 10) == 0)
        OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "IJKClock",
            "map end=%{public}lld us=%{public}lld now=%{public}lld", pantherMediaEnd,
            (long long)(opaque->writtenLen * US_TO_S /
                (opaque->formatPcm.samplesRate * opaque->bytes_per_frame)),
            (long long)av_gettime_relative());""")
    if trace:
        marker = '    opaque->lastCalcTime = nowTime;'
        if text.count(marker) != 1:
            raise ValueError('renderer timestamp calculation changed')
        audio.write_text(text.replace(marker, marker + """
    OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "IJKClock",
        "sink pos=%{public}lld ns=%{public}lld hz=%{public}d now=%{public}lld "
        "written=%{public}lld latency=%{public}lld",
        (long long)framePosition, (long long)timestamp, (int)opaque->formatPcm.samplesRate,
        (long long)nowTime, (long long)writtenTime, (long long)opaque->framesWrittenNeedTime);"""))
    for dep in ('ff','sound'):
        folder=dep+'-src'
        Path(folder).mkdir()
        run('tar','xf',cache/(dep+'.tgz'),'-C',folder,'--strip-components=1')
    run('tar','xf',cache/'ijk.har','--exclude=package/libs/x86_64')
    libs=Path('package/libs/arm64-v8a')
    ff=libs/'libijkffmpeg.z.so'
    ff.write_bytes(subprocess.check_output(['tar','xOf',original,ff.as_posix()]))
    for name in ('CMakeLists.txt','soundtouch_config.h'):
        shutil.copy(Path('upstream/doc/soundtouch-ijk')/name,'sound-src' if name.endswith('txt') else 'sound-src/include')
    Path('core').mkdir()
    shutil.copy(cpp/'third_party/ffmpeg/config.h','core')
    Path('ff-src/libavutil/avconfig.h').write_text('#define AV_HAVE_BIGENDIAN 0\n#define AV_HAVE_FAST_UNALIGNED 0\n')
    tools=sdk/'build-tools/cmake/bin'
    cmake=tools/'cmake'
    # macOS CMake may contract /private/tmp to its /tmp alias.
    alias = str(work).removeprefix('/private') if str(work).startswith('/private/tmp/') else str(work)
    Path('paths.cmake').write_text(
        'add_compile_options("-ffile-prefix-map=${WORK}=ijk" '
        f'"-ffile-prefix-map={alias}=ijk" '
        '"-ffile-prefix-map=${CMAKE_SOURCE_DIR}=native")\n')
    run(cmake,'-S',src,'-B','build','-G','Ninja',f'-DWORK={work}',f'-DCMAKE_MAKE_PROGRAM={tools}/ninja',
        '-DCMAKE_SKIP_RPATH=ON',f'-DCMAKE_PROJECT_INCLUDE={work}/paths.cmake',
        f'-DCMAKE_TOOLCHAIN_FILE={sdk}/build/cmake/ohos.toolchain.cmake','-DOHOS_ARCH=arm64-v8a','-DCMAKE_BUILD_TYPE=Release')
    run(cmake,'--build','build','--target','ijkplayer','-j8')
    binary = Path('build/libijkplayer.so').read_bytes()
    if gpu and ((b'eglDupNativeFenceFDANDROID' in binary) != (gpu == 'fence') or
                (b'GPUBlock end=' in binary) != trace):
        raise ValueError('unexpected GPU sync configuration')
    if trace or block != '0':
        if (b'PantherClockCreate' not in binary or b'SDLAoutCreateForOpenSLES' in binary or
                (b'sink pos=' in binary) != trace or
                (b'OH_AudioStreamBuilder_SetFrameSizeInCallback' in binary) != (block == '40')):
            raise ValueError('unexpected renderer in player library')
    shutil.copy('build/libijkplayer.so',libs)
    run('tar','czf',dest,'package')


if __name__ == '__main__':
    build()
