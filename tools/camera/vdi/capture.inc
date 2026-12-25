// Bounded sequence of non-repeating preview requests. No camera bytes leave the local queue.
    int32_t AttachBufferQueue(int32_t id, const sptr<BufferProducerSequenceable> &producer) override
    {
        return Status(session.WithPreview(token_, [&](Preview &preview, unsigned) {
            int32_t stream, count;
            if (!producer || preview.Attributes(stream, count) != Result::Ok || id != stream)
                return Result::Invalid;
            if (queue_.Attached()) return Result::Busy;
            return queue_.Attach(producer) ? Result::Ok : Result::Failed;
        }));
    }
    int32_t DetachBufferQueue(int32_t id) override
    {
        return Status(session.WithPreview(token_, [&](Preview &preview, unsigned) {
            int32_t stream, count;
            if (preview.Attributes(stream, count) != Result::Ok || id != stream || !queue_.Attached())
                return Result::Invalid;
            queue_.Detach();
            return Result::Ok;
        }));
    }
    int32_t Capture(int32_t capture, const VdiCaptureInfo &info, bool repeat) override
    {
        if (repeat || !info.captureSetting_.empty()) return METHOD_NOT_SUPPORTED;
        if (capture < 0 || info.streamIds_.size() != 1) return INVALID_ARGUMENT;
        const int32_t id = info.streamIds_[0];
        uint64_t shutter = 0;
        sptr<IStreamOperatorVdiCallback> callback;
        auto rc = session.WithCapture(token_, [&](Preview &preview, unsigned camera,
                                                 const sptr<IStreamOperatorVdiCallback> &cb) {
            int32_t stream, count;
            if (preview.Attributes(stream, count) != Result::Ok || id != stream ||
                !queue_.Attached()) return Result::Invalid;
            if (captured_ >= panther::previewLimit) return Result::Busy;
            ++captured_;
            callback = cb;
            bool ready = panther::requestPreview(camera, [&](const uint8_t *data, size_t size, uint64_t ns) {
                if (ns <= previous_) return false;
                shutter = ns;
                return queue_.Push(data, size, ns, nv21_);
            });
            if (!ready) {
                captured_ = panther::previewLimit;
                return Result::Failed;
            }
            previous_ = shutter;
            return Result::Ok;
        });
        // No external notification under the session mutex.
        if (!callback) return Status(rc);
        if (rc != Result::Ok) {
            callback->OnCaptureError(capture, {{id, BUFFER_LOST}});
            return Status(rc);
        }
        int32_t first = callback->OnCaptureStarted(capture, info.streamIds_);
        int32_t stamp = info.enableShutterCallback_ ? callback->OnFrameShutter(capture, info.streamIds_, shutter) : 0;
        int32_t last = callback->OnCaptureEnded(capture, {{id, 1}});
        return first || stamp || last ? DEVICE_ERROR : NO_ERROR;
    }
private:
    panther::PreviewQueue queue_;
    unsigned captured_ = 0;
    uint64_t previous_ = 0;
public:
