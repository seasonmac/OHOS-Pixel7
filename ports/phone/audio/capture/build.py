"""Build a separate Panther ALSA capture HDI with the configured OHOS toolchain."""
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f'unexpected source: {before}')
    return text.replace(before, after)


def prepare(src, work):
    wrapper = (src/'alsa_lib_capture.c').read_text()
    wrapper = once(wrapper, """    captureIns->Close(captureIns);

    AUDIO_FUNC_LOGI("Capture close success.");
    return HDF_SUCCESS;""", "    return captureIns->Close(captureIns);")
    # Read, Start and Stop already use this mutex. Protect lookup and free
    # as well so a concurrent Close cannot invalidate the active capture.
    for name in ('Open', 'Close', 'Prepare'):
        call = f'            ret = AudioOutputCapture{name}(handle, cmdId, handleData);'
        wrapper = once(wrapper, call, '            pthread_mutex_lock(&g_mutex);\n' + call +
                       '\n            pthread_mutex_unlock(&g_mutex);')
    (work/'alsa_lib_capture.c').write_text(wrapper)
    card = (src/'alsa_soundcard.c').read_text()
    entry = '            struct AlsaDevInfo *devInfo = &g_alsaCardsDevList.alsaDevIns[g_alsaCardsDevList.num];'
    card = once(card, entry, '''            if (card != 0 || pcmDev != 8 || stream != SND_PCM_STREAM_CAPTURE ||
                strcmp(snd_ctl_card_info_get_id(info), "googleaocsndcar") ||
                strcmp(snd_pcm_info_get_id(pcminfo), "EP1 capture (*)")) {
                if (snd_ctl_pcm_next_device(handle, &pcmDev) < 0) return HDF_FAILURE;
                continue;
            }
            if (g_alsaCardsDevList.num >= MAX_CARD_NUM) return HDF_FAILURE;
''' + entry)
    card = once(card, 'ret = snd_ctl_open(&handle, deviceName, 0);', '''if (card != 0) break;
        snd_config_t *cfg = NULL;
        const char spec[] = "ctl.panther { type hw card 0 }";
        if (snd_config_load_string(&cfg, spec, sizeof(spec)-1) < 0) return HDF_FAILURE;
        ret = snd_ctl_open_lconf(&handle, "panther", 0, cfg);
        snd_config_delete(cfg);''')
    (work/'alsa_soundcard.c').write_text(card)
    capture = (src/'alsa_snd_capture.c').read_text()
    anchor = 'static struct AlsaCapture *g_alsaCaptureList'
    capture = once(capture, anchor, (HERE/'route.h').read_text() + '\n' + anchor)
    capture = once(capture, '    RegisterCaptureImpl(captureIns);',
                   '    if (SndisBusy(&captureIns->soundCard)) return NULL;\n    RegisterCaptureImpl(captureIns);')
    capture = once(capture, '    CaptureOverrideFunc(captureIns);',
                   '    if (CaptureOverrideFunc(captureIns) != HDF_SUCCESS) return NULL;')
    capture = once(capture, '''snd_pcm_open(&captureIns->soundCard.pcmHandle, captureIns->soundCard.devName,
        SND_PCM_STREAM_CAPTURE, SND_PCM_NONBLOCK)''', 'PantherCaptureOpen(&captureIns->soundCard.pcmHandle)')
    capture = once(capture, '        SndCloseHandle(&captureIns->soundCard);\n        return HDF_ERR_DEVICE_BUSY;',
                   '        return HDF_ERR_DEVICE_BUSY;')
    start = capture.index('    ret = SndOpenMixer(')
    end = capture.index('    return HDF_SUCCESS;', start)
    capture = capture[:start] + capture[end:]
    capture = once(capture, 'snd_pcm_wait(capturePcmHandle, -1); /* -1 for timeout, Waiting forever */',
                   'snd_pcm_wait(capturePcmHandle, 500);')
    for name, body in {
        'Init': 'return captureIns && captureIns->soundCard.pcmHandle ? HDF_SUCCESS : HDF_FAILURE;',
        'Start': '''if (!captureIns || !captureIns->soundCard.pcmHandle) return HDF_FAILURE;
    return PantherMicRoute(captureIns, true);''',
        'SetMute': 'atomic_store(&g_pantherMuted, muteFlag); return HDF_SUCCESS;',
        'GetMute': 'return atomic_load(&g_pantherMuted);',
        'Stop': '''if (!captureIns || !captureIns->soundCard.pcmHandle) return HDF_FAILURE;
    return PantherMicRoute(captureIns, false);''',
    }.items():
        start = capture.index('{', capture.index('Capture'+name+'Impl('))
        end = capture.index('\n}', start)
        capture = capture[:start] + '{\n    ' + body + capture[end:]
    capture = once(capture, '    SndCloseHandle(&captureIns->soundCard);\n    CaptureFreeMemory();\n    return HDF_SUCCESS;',
                   '    int rc = PantherMicClose(captureIns);\n    SndCloseHandle(&captureIns->soundCard);\n    CaptureFreeMemory();\n    return rc;')
    anchor = '    ret = CaptureDataCopy(handleData, buffer, frames);'
    capture = once(capture, anchor, """    if (atomic_load(&g_pantherMuted)) {
        memset(buffer, 0, ALSA_CAP_BUFFER_SIZE);
    }
""" + anchor)
    capture = once(capture, '    ret = CapturePcmReadi(cardIns->pcmHandle, &frames, buffer, periodSize);',
                   """    long size = snd_pcm_frames_to_bytes(cardIns->pcmHandle, periodSize);
    if (size <= 0 || size > ALSA_CAP_BUFFER_SIZE) {
        AudioMemFree((void **)&buffer);
        return HDF_FAILURE;
    }
    ret = CapturePcmReadi(cardIns->pcmHandle, &frames, buffer, periodSize);""")
    (work/'alsa_snd_capture.c').write_text(capture)


def build(root):
    root = root.resolve()
    os.chdir(root/'out/panther')
    work = HERE.relative_to(Path.cwd())
    src = Path('../../drivers/peripheral/audio/supportlibs/alsa_adapter/src')
    prepare(src, work)
    base = Path('obj/drivers/peripheral/audio/hdi_service/supportlibs/audio_capture_adapter.ninja').read_text()
    rules = Path('toolchain.ninja').read_text()
    spec = f'builddir = {work}\n'
    for rule in ['cc', 'solink']:
        section = rules.split('rule '+rule+'\n',1)[1].split('\nrule ',1)[0]
        spec += 'rule '+rule+'\n' + re.sub(r'  pool = .*\n', '', section+'\n').replace('/usr/bin/ccache ', '')
    spec += base.split('build obj/')[0].replace('adm_adapter/include','alsa_adapter/include').replace(
        'include_dirs = ', 'include_dirs = -I../../third_party/alsa-lib/include -I../../third_party/cJSON ')
    files = [Path('../../drivers/peripheral/audio/hdi_service/primary_impl/src/audio_common.c'),
             work/'alsa_lib_capture.c', work/'alsa_soundcard.c', work/'alsa_snd_capture.c']
    objects = []
    for path in files:
        obj = work/(path.stem+'.o')
        spec += f'build {obj}: cc {path}\n'
        objects.append(str(obj))
    lib = 'libaudio_capture_adapter.z.so'
    after = base.split(': solink ',1)[1]
    deps, flags = after.split('\n',1)
    deps = [p for p in deps.split(' |')[0].split() if not p.endswith('audio_common.o') and 'adm_adapter/' not in p]
    deps.extend(['thirdparty/alsa-lib/libasound.so', 'thirdparty/cJSON/libcjson.z.so'])
    spec += f'build {work}/{lib}: solink ' + ' '.join(objects+deps) + '\n'
    spec += flags.replace('output_dir = hdf/drivers_peripheral_audio','output_dir = '+str(work)).replace(
        '-Wl,--thinlto-cache-dir=thinlto-cache', '-Wl,--thinlto-cache-dir='+str(work/'cache'))
    spec = spec.replace('root_out_dir = .', 'root_out_dir = '+str(work))
    (work/'lib.unstripped'/work).mkdir(parents=True, exist_ok=True)
    (work/'capture.ninja').write_text(spec)
    os.environ['PATH'] = str(root/'prebuilts/python/linux-x86/current/bin')+':'+os.environ['PATH']
    subprocess.run([root/'prebuilts/build-tools/linux-x86/bin/ninja', '-f', work/'capture.ninja',
                    work/lib], check=True)


if __name__ == '__main__':
    build(Path(sys.argv[1]))
