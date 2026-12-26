#pragma once
#include <atomic>
#include <pthread.h>

// Only the synthetic peer supplies a reference pattern. Real frames stay in Surface.
static bool consumeFrame(panther::PreviewLoopback &loop, const std::string &id,
                         unsigned n, bool synthetic, bool nv21, uint64_t ns)
{
    if (synthetic) {
        static uint8_t expected[panther::nv12queue::Bytes];
        memset(expected, 90 + (id == "1") + n, sizeof(expected));
        for (size_t j = 640 * 480; j < sizeof(expected); ++j) {
            const bool u = (j % 2) == (nv21 ? 1 : 0);
            expected[j] = u ? 41 + n : 187 - n;
        }
        if (!loop.AcquireAndRelease(expected, sizeof(expected), nv21)) return false;
    } else if (!loop.AcquireAndRelease(nullptr, 0, nv21)) return false;
    if (loop.Timestamp() <= 0 || static_cast<uint64_t>(loop.Timestamp()) != ns) return false;
    printf("bridge queued=%s count=1 timestamp_ns=%llu returned=1\n", id.c_str(),
           static_cast<unsigned long long>(ns));
    return true;
}

// The probe owns op and loop until the terminal callback. Keep the callback
// non-owning so the stream operator and client cannot form a reference cycle.
struct RepeatEvents final : StreamEvents {
    panther::PreviewLoopback loop;
    Preview::IStreamOperatorVdi *op = nullptr;
    pthread_t caller {};
    std::string camera;
    bool synthetic = false, useShutter = true;
    int total = 0, current = 0, target = 0;
    std::atomic<int> terminal {0};

    int32_t OnCaptureStarted(int32_t c, const std::vector<int32_t> &ids) override
    {
        if (pthread_equal(caller, pthread_self()) ||
            op->CancelCapture(c + 100) != Preview::INVALID_ARGUMENT ||
            op->DetachBufferQueue(1) != Preview::CAMERA_BUSY ||
            op->ReleaseStreams({1}) != Preview::CAMERA_BUSY) return -1;
        return StreamEvents::OnCaptureStarted(c, ids);
    }
    int32_t OnFrameShutter(int32_t c, const std::vector<int32_t> &ids, uint64_t ns) override
    {
        if (!useShutter || stage != 1 || c != expected || ids != std::vector<int32_t>{1} ||
            ns <= shutter || current >= target ||
            !consumeFrame(loop, camera, total, synthetic, true, ns)) return -1;
        shutter = ns;
        ++current;
        ++total;
        if (current == target && total < int(panther::previewLimit)) {
            if (op->CancelCapture(c) || op->CancelCapture(c) != Preview::INVALID_ARGUMENT) return -1;
            printf("repeat_cancel=%s capture=%d after=%d\n", camera.c_str(), c, current);
        }
        return 0;
    }
    int32_t OnCaptureEnded(int32_t c, const std::vector<Preview::VdiCaptureEndedInfo> &items) override
    {
        bool ok = stage == 1 && (!useShutter || current == target) && c == expected && items.size() == 1 &&
            items[0].streamId_ == 1 && items[0].frameCount_ == target;
        if (ok) printf("repeat_ended=%s capture=%d count=%d\n", camera.c_str(), c, target);
        terminal.store(ok ? 1 : -1);
        return ok ? 0 : -1;
    }
    int32_t OnCaptureError(int32_t, const std::vector<Preview::VdiCaptureErrorInfo> &) override
    {
        terminal.store(-1);
        return 0;
    }
    bool Run(int capture, int count, const Preview::VdiCaptureInfo &request)
    {
        caller = pthread_self();
        stage = current = 0;
        expected = capture;
        target = count;
        useShutter = request.enableShutterCallback_;
        terminal.store(0);
        if (op->Capture(capture, request, true)) return false;
        // CameraKit preview disables shutter callbacks. Drain the actual
        // Surface from the requesting thread, using availability events.
        if (!useShutter) {
            for (int n = 0; n < count; ++n) {
                for (int i = 0; i < 5000 && loop.AvailableEvents() <= unsigned(n) && !terminal.load(); ++i)
                    usleep(1000);
                if (loop.AvailableEvents() <= unsigned(n) ||
                    !consumeFrame(loop, camera, total, true, true, 1000000000ULL + 8 + n)) _exit(79);
                ++total;
            }
            printf("surface_events=%u shutter=off\n", loop.AvailableEvents());
        }
        for (int i = 0; i < 3000 && !terminal.load(); ++i) usleep(10000);
        if (!terminal.load()) _exit(78); // avoid unloading a still-active callback
        if (terminal.load() != 1) return false;
        if (!useShutter && op->CancelCapture(capture) != Preview::NO_ERROR) return false;
        return op->CancelCapture(capture) == Preview::INVALID_ARGUMENT;
    }
};
