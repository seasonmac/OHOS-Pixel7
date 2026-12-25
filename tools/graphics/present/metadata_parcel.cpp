// Link with the product's SurfaceBufferImpl object under test, in an isolated executable.
#include "surface_buffer_impl.h"
#include <message_parcel.h>
#include <cstdio>
#include <algorithm>
using namespace OHOS;
#define CHECK(x) do { if (!(x)) { printf("failed line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main()
{
    for (int fmt : {12, 34}) {
        sptr<SurfaceBufferImpl> owner = new SurfaceBufferImpl();
        BufferRequestConfig config {};
        config.width = 1080;
        config.height = 2292;
        config.strideAlignment = 8;
        config.format = fmt;
        config.usage = 0x308;
        CHECK(owner->Alloc(config) == GSERROR_OK);
        auto h = owner->GetBufferHandle();
        CHECK(h && h->format == fmt);
        for (uint32_t k = 1; k <= 5; ++k) {
            CHECK(owner->SetMetadata(k, {static_cast<uint8_t>(k)}) == GSERROR_OK);
        }
        sptr<SurfaceBufferImpl> reader = new SurfaceBufferImpl();
        {
            MessageParcel parcel;
            CHECK(owner->WriteToMessageParcel(parcel) == GSERROR_OK);
            CHECK(reader->ReadFromMessageParcel(parcel) == GSERROR_OK);
        }
        std::vector<uint8_t> data;
        auto rc = reader->GetMetadata(3, data);
        printf("format=%d reserve=%u/%u read=%d\n", fmt, h->reserveFds, h->reserveInts, rc);
        if (fmt == 12 || !EXPECT_SHARED) {
            CHECK(rc == GSERROR_NO_ENTRY && !h->reserveFds && !h->reserveInts);
            CHECK(owner->GetMetadata(3, data) == GSERROR_OK && data.size() == 1 && data[0] == 3);
            continue;
        }
        for (uint32_t k = 1; k <= 5; ++k) {
            CHECK(reader->GetMetadata(k, data) == GSERROR_OK && data.size() == 1 && data[0] == k);
        }
        CHECK(h->reserveFds == 1 && h->reserveInts == 1);
        CHECK(reader->EraseMetadataKey(3) == GSERROR_OK);
        CHECK(owner->GetMetadata(3, data) == GSERROR_NO_ENTRY);
        CHECK(owner->SetMetadata(3, {3}) == GSERROR_OK);
        CHECK(reader->GetMetadata(3, data) == GSERROR_OK && data[0] == 3);
        CHECK(reader->SetMetadata(7, {7}) == GSERROR_OK);
        std::vector<uint32_t> keys;
        CHECK(reader->ListMetadataKeys(keys) == GSERROR_OK);
        std::sort(keys.begin(), keys.end());
        CHECK(keys == std::vector<uint32_t>({1,2,3,4,5,7}));
        owner = nullptr;
        CHECK(reader->GetMetadata(4, data) == GSERROR_OK && data[0] == 4);
        puts("parcel keys=5 mixed-list=ok erase=ok rewrite=ok owner-released=ok");
    }
    return 0;
}
