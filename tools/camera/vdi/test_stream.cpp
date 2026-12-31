// c++ -std=c++17 -pthread tools/camera/vdi/test_stream.cpp -o /tmp/test-camera-stream && /tmp/test-camera-stream
#include "session.h"
#include <atomic>
#include <cassert>
#include <memory>
#include <thread>
#include <vector>

using panther::Preview;
using panther::Result;

struct Info {
    int streamId_ = 7, width_ = 640, height_ = 480, format_ = 2;
    int dataspace_ = 0, intent_ = 0, minFrameDuration_ = 0, encodeType_ = 0;
    bool tunneledMode_ = false, bufferQueue_ = false;
};

static unsigned calls;
static bool Configure(unsigned camera, uint32_t &count)
{
    assert(camera == 1);
    ++calls;
    count = 6;
    return true;
}

int main()
{
    assert(Preview::Supports(Info{}));
    for (auto member : {&Info::streamId_, &Info::width_, &Info::height_, &Info::format_,
        &Info::dataspace_, &Info::intent_, &Info::minFrameDuration_, &Info::encodeType_}) {
        Info info;
        info.*member = -1;
        assert(!Preview::Supports(info));
    }
    Info info;
    info.bufferQueue_ = true;
    assert(!Preview::Supports(info));
    info.bufferQueue_ = false;
    info.tunneledMode_ = true;
    assert(!Preview::Supports(info));

    assert(!Preview::Supports(info, true));
    info.bufferQueue_ = true;
    assert(!Preview::Supports(info));
    assert(Preview::Supports(info, true));
    info.tunneledMode_ = false;
    assert(!Preview::Supports(info, true));

    for (int format : {24, 25}) {
        Info cameraKit;
        cameraKit.format_ = format;
        cameraKit.tunneledMode_ = true;
        cameraKit.dataspace_ = 0x230201; // CameraKit NORMAL, CM_SRGB_FULL
        assert(!Preview::Supports(cameraKit));
        assert(Preview::Supports(cameraKit, true)); // deferred producer
        cameraKit.bufferQueue_ = true;
        assert(Preview::Supports(cameraKit, true));
        cameraKit.tunneledMode_ = false;
        assert(!Preview::Supports(cameraKit, true));
        cameraKit.tunneledMode_ = true;
        for (int space : {0x430201, 0x410101, -1}) {
            cameraKit.dataspace_ = space;
            assert(!Preview::Supports(cameraKit, true));
        }
        cameraKit.dataspace_ = 0;
        assert(Preview::Supports(cameraKit, true));
        cameraKit.intent_ = 1;
        assert(!Preview::Supports(cameraKit, true));
    }

    using Callback = std::shared_ptr<int>;
    panther::Session<Callback> session([](unsigned, unsigned) { return true; });
    auto cb = std::make_shared<int>(1);
    auto stream = std::make_shared<int>(2);
    std::weak_ptr<int> weak = stream;
    uint64_t token = 0;
    assert(session.Open(1, cb, token) == Result::Ok);
    assert(session.Bind(token, nullptr) == Result::Invalid);
    assert(session.Bind(token, stream) == Result::Ok);
    assert(session.Bind(token, stream) == Result::Busy);
    stream.reset();
    assert(!weak.expired());
    auto commit = [](Preview &p, unsigned camera) { return p.Commit(camera, Configure); };
    assert(session.WithPreview(token, commit) == Result::Invalid);
    assert(session.WithPreview(token, [](Preview &p, unsigned) {
        assert(p.Create(7) == Result::Ok);
        assert(p.Create(8) == Result::Busy);
        assert(p.Release(8) == Result::Invalid);
        assert(p.Release(7) == Result::Ok);
        return p.Create(9);
    }) == Result::Ok);
    std::atomic<unsigned> succeeded{0};
    std::vector<std::thread> threads;
    for (int i = 0; i < 8; ++i) {
        threads.emplace_back([&] {
            auto rc = session.WithPreview(token, commit);
            if (rc == Result::Ok) ++succeeded;
            else assert(rc == Result::Busy);
        });
    }
    for (auto &thread : threads) thread.join();
    assert(succeeded == 1 && calls == 1);
    assert(session.WithPreview(token, [](Preview &p, unsigned) {
        int32_t id, count;
        assert(p.Attributes(id, count) == Result::Ok && id == 9 && count == 6);
        assert(p.Release(9) == Result::Ok);
        assert(p.Attributes(id, count) == Result::Invalid);
        return p.Create(7);
    }) == Result::Busy);
    assert(session.WithPreview(token, commit) == Result::Invalid && calls == 1);
    assert(session.CloseAll() == Result::Ok && weak.expired());
    assert(session.WithPreview(token, commit) == Result::Closed);

    uint64_t next = 0;
    assert(session.Open(1, cb, next) == Result::Ok);
    assert(session.Bind(next, cb) == Result::Ok);
    assert(session.WithPreview(token, commit) == Result::Closed);
    assert(session.WithPreview(next, [](Preview &p, unsigned camera) {
        assert(p.Create(0) == Result::Ok);
        return p.Commit(camera, [](unsigned, uint32_t &count) { count = 8; return false; });
    }) == Result::Failed);
    assert(session.WithPreview(next, commit) == Result::Busy && calls == 1);
    assert(session.Close(next) == Result::Ok);

    Preview invalid;
    assert(invalid.Create(0) == Result::Ok);
    assert(invalid.Commit(0, [](unsigned, uint32_t &) { return true; }) == Result::Failed);
}
