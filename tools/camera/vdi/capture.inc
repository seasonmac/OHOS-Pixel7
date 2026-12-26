// Synchronous one-shot and bounded asynchronous repeating preview. No camera bytes leave the local queue.
    int32_t AttachBufferQueue(int32_t id, const sptr<BufferProducerSequenceable> &producer) override
    {
        return Status(session.WithPreview(token_, [&](Preview &preview, unsigned) {
            int32_t stream, count;
            if (!producer || preview.Attributes(stream, count) != Result::Ok || id != stream)
                return Result::Invalid;
            if (repeater.Active(token_) || queue_.Attached()) return Result::Busy;
            return queue_.Attach(producer) ? Result::Ok : Result::Failed;
        }));
    }
    int32_t DetachBufferQueue(int32_t id) override
    {
        return Status(session.WithPreview(token_, [&](Preview &preview, unsigned) {
            int32_t stream, count;
            if (preview.Attributes(stream, count) != Result::Ok || id != stream || !queue_.Attached())
                return Result::Invalid;
            if (repeater.Active(token_)) return Result::Busy;
            queue_.Detach();
            return Result::Ok;
        }));
    }
    int32_t Capture(int32_t capture, const VdiCaptureInfo &info, bool repeat) override
    {
        if (!repeat && !info.captureSetting_.empty()) return METHOD_NOT_SUPPORTED;
        if (capture < 0 || info.streamIds_.size() != 1) return INVALID_ARGUMENT;
        const int32_t id = info.streamIds_[0];
        uint64_t shutter = 0;
        sptr<IStreamOperatorVdiCallback> callback;
        auto rc = session.WithCapture(token_, [&](Preview &preview, unsigned camera,
                                                 const sptr<IStreamOperatorVdiCallback> &cb) {
            if (repeater.Active(token_)) return Result::Busy;
            if (!DefaultPreviewSetting(camera, info.captureSetting_)) return Result::Invalid;
            int32_t stream, count;
            if (preview.Attributes(stream, count) != Result::Ok || id != stream ||
                !queue_.Attached()) return Result::Invalid;
            if (captured_ >= panther::previewLimit) return Result::Busy;
            if (repeat) {
                // Keep both the operator and the VDI callback alive until the
                // final notification, including when the client drops them.
                return repeater.Start(token_, capture, [self = sptr<Stream>(this), capture, info, cb,
                    remaining = panther::previewLimit - captured_] {
                    self->RunRepeat(capture, info, cb, remaining);
                });
            }
            callback = cb;
            return Shot(camera, shutter);
        });
        if (!callback) return Status(rc);
        if (rc != Result::Ok) {
            callback->OnCaptureError(capture, {{id, BUFFER_LOST}});
            return Status(rc);
        }
        int32_t first = callback->OnCaptureStarted(capture, info.streamIds_);
        int32_t stamp = info.enableShutterCallback_ ? callback->OnFrameShutter(capture, info.streamIds_, shutter) : 0;
        if (!NotifyTimestamp(token_, shutter)) {
            callback->OnCaptureError(capture, {{id, UNKNOWN_ERROR}});
            return DEVICE_ERROR;
        }
        int32_t last = callback->OnCaptureEnded(capture, {{id, 1}});
        return first || stamp || last ? DEVICE_ERROR : NO_ERROR;
    }

    int32_t CancelCapture(int32_t capture) override
    {
        // Cancellation must not wait for the HAL transaction or callback.
        return Status(repeater.Cancel(token_, capture));
    }

private:
    Result Shot(unsigned camera, uint64_t &shutter)
    {
        ++captured_;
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
    }

    void RunRepeat(int32_t capture, const VdiCaptureInfo &info,
        const sptr<IStreamOperatorVdiCallback> &callback, unsigned remaining)
    {
        const int32_t id = info.streamIds_[0];
        int32_t frames = 0;
        bool failed = false;
        for (unsigned i = 0; i < remaining && !repeater.Cancelled(); ++i) {
            uint64_t shutter = 0;
            auto result = session.WithPreview(token_, [&](Preview &, unsigned camera) {
                if (repeater.Cancelled()) return Result::Closed;
                return Shot(camera, shutter);
            });
            if (result == Result::Closed && repeater.Cancelled()) break;
            if (result != Result::Ok) {
                failed = true;
                break;
            }
            // Never call the client with a session or repeater lock held.
            ++frames;
            if ((frames == 1 && callback->OnCaptureStarted(capture, info.streamIds_)) ||
                (info.enableShutterCallback_ && callback->OnFrameShutter(capture, info.streamIds_, shutter)) ||
                !NotifyTimestamp(token_, shutter)) {
                failed = true;
                break;
            }
        }
        repeater.Finished(!failed && !info.enableShutterCallback_ && static_cast<unsigned>(frames) == remaining);
        if (failed) callback->OnCaptureError(capture, {{id, BUFFER_LOST}});
        else callback->OnCaptureEnded(capture, {{id, frames}});
    }

    panther::PreviewQueue queue_;
    unsigned captured_ = 0;
    uint64_t previous_ = 0;
public:
