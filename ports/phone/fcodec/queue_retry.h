#pragma once

namespace VideoPool {
// Queue Full is returned before BufferQueue::AttachBufferToQueueLocked inserts
// the allocation. Any other error may have reached the consumer.
template<class Error, class Submit, class Wait>
Error RetryFull(Error full, bool replay, Submit submit, Wait wait)
{
    Error result = submit();
    for (unsigned i = 0; replay && result == full && i < 2; ++i) {
        if (!wait()) break;
        result = submit();
    }
    return result;
}
}
