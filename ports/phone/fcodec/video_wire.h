#pragma once
#include "lease_ledger.h"
#include "video_pool.h"
#include "message_parcel.h"
#include "surface_buffer.h"
#include "sync_fence.h"
#include "buffer_extra_data_impl.h"
#include <sys/stat.h>

namespace VideoPool {
struct Graphic {
    OHOS::sptr<OHOS::SurfaceBuffer> buffer;
    OHOS::sptr<OHOS::SyncFence> fence;
    int64_t desired = -1;
};

inline bool Header(OHOS::MessageParcel &p, Key &k)
{
    return p.ReadInt32(k.pid) && p.ReadInt32(k.codecId) && p.ReadUint64(k.sid) &&
        p.ReadUint64(k.session) && p.ReadUint64(k.epoch);
}

inline bool WriteFence(OHOS::MessageParcel &p, const OHOS::sptr<OHOS::SyncFence> &f)
{
    return f && p.WriteBool(f->IsValid()) && f->WriteToMessageParcel(p);
}

inline bool ReadFence(OHOS::MessageParcel &p, OHOS::sptr<OHOS::SyncFence> &f)
{
    bool valid;
    if (!p.ReadBool(valid) || p.GetReadableBytes() < sizeof(int32_t)) {
        return false;
    }
    f = OHOS::SyncFence::ReadFromMessageParcel(p);
    return f && valid == f->IsValid();
}

inline uint64_t Inode(const OHOS::sptr<OHOS::SurfaceBuffer> &b)
{
    struct stat st {};
    return b && fstat(b->GetFileDescriptor(), &st) == 0 ? st.st_ino : 0;
}

// AllProperties preserves sequence, crop and transform. Request config and extra data are separate.
inline bool WriteGraphic(OHOS::MessageParcel &p, const Graphic &g)
{
    auto b = g.buffer;
    if (!b || (b->GetUsage() & OHOS::BUFFER_USAGE_PROTECTED) || !Inode(b)) {
        return false;
    }
    auto extra = b->GetExtraData();
    if (!extra) {
        extra = new OHOS::BufferExtraDataImpl();
    }
    return p.WriteInt64(g.desired) && p.WriteUint64(Inode(b)) &&
        b->WriteAllPropertiesToMessageParcel(p) == OHOS::GSERROR_OK &&
        b->WriteBufferRequestConfig(p) == OHOS::GSERROR_OK &&
        extra->WriteToParcel(p) == OHOS::GSERROR_OK && WriteFence(p, g.fence);
}

inline bool ReadGraphic(OHOS::MessageParcel &p, Graphic &g)
{
    uint64_t inode;
    auto b = OHOS::SurfaceBuffer::Create();
    OHOS::sptr<OHOS::BufferExtraData> extra = new OHOS::BufferExtraDataImpl();
    if (!b || !p.ReadInt64(g.desired) || !p.ReadUint64(inode) || !inode ||
        b->ReadAllPropertiesFromMessageParcel(p) != OHOS::GSERROR_OK || !b->GetBufferHandle() ||
        b->ReadBufferRequestConfig(p) != OHOS::GSERROR_OK || extra->ReadFromParcel(p) != OHOS::GSERROR_OK ||
        !ReadFence(p, g.fence) || p.GetReadableBytes() != 0 || Inode(b) != inode ||
        (b->GetUsage() & OHOS::BUFFER_USAGE_PROTECTED) || b->GetWidth() <= 0 || b->GetHeight() <= 0 ||
        b->GetWidth() > 4096 || b->GetHeight() > 4096 || !b->GetSize() || b->GetSize() > (32U << 20)) {
        return false;
    }
    b->SetExtraData(extra);
    g.buffer = b;
    return true;
}
}
