// Isolated SDK 23 executable. Bind to the image's system libc++ ABI, not __n1.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <vector>
#include <algorithm>

// drivers/interface/camera/metadata headers. The real DSO owns CameraMetadata
// and its Parcelable base. Never guess the object's size or constructor ABI.
struct common_metadata_header;
struct camera_metadata_item {
    uint32_t index, item, data_type, count;
    union { uint8_t *u8; int32_t *i32; } data;
};
namespace OHOS::Camera {
class CameraMetadata;
using Ptr = std::shared_ptr<CameraMetadata>;
using Bytes = std::vector<uint8_t>;
namespace MetadataUtils {
void ConvertVecToMetadata(const Bytes &, Ptr &);
bool ConvertMetadataToVec(const Ptr &, Bytes &);
}
int AddCameraMetadataItem(common_metadata_header *, uint32_t, const void *, size_t);
int FindCameraMetadataItem(const common_metadata_header *, uint32_t, camera_metadata_item *);
uint32_t GetCameraMetadataItemCount(const common_metadata_header *);
const char *GetCameraMetadataItemName(uint32_t);
}
using namespace OHOS::Camera;
extern "C" common_metadata_header *header(CameraMetadata *)
    asm("_ZN4OHOS6Camera14CameraMetadata3getEv");
static_assert(sizeof(camera_metadata_item)==24 && sizeof(Ptr)==16 && sizeof(Bytes)==24);

struct Entry {
    uint32_t tag;
    const char *name;
    const void *data;
    size_t count;
    uint32_t type;
};

static bool check(const Ptr &metadata, const Entry (&items)[5])
{
    if (!metadata || !header(metadata.get())) return false;
    auto *raw = header(metadata.get());
    if (GetCameraMetadataItemCount(raw) != 5) return false;
    for (const auto &want : items) {
        camera_metadata_item got {};
        if (FindCameraMetadataItem(raw, want.tag, &got) || got.item != want.tag ||
            got.data_type != want.type || got.count != want.count) return false;
        const void *data = got.data_type ? static_cast<void *>(got.data.i32) : got.data.u8;
        if (!data || memcmp(data, want.data, want.count * (want.type ? 4 : 1))) return false;
    }
    return true;
}

// No RAW -> DNG, BLOB -> JPEG, or flexible YUV -> NV21 guesses.
// Android 34 = PRIVATE, 35 = YUV_420_888, 54 = YCBCR_P010.
static int mapFormat(int format)
{
    switch (format) {
        case 34: return 0x1000; // OHOS_CAMERA_FORMAT_IMPLEMENTATION_DEFINED
        case 35: return 2;      // OHOS_CAMERA_FORMAT_YCBCR_420_888
        case 54: return 6;      // OHOS_CAMERA_FORMAT_YCBCR_P010
        default: return 0;
    }
}

static bool convert(FILE *in, int expectedId, unsigned &facingMask)
{
    int id, facing, count;
    int32_t angle, area[4];
    if (fscanf(in, "%d%d%d%d%d%d%d%d", &id, &facing, &angle, area, area+1, area+2, area+3, &count) != 8 ||
        id != expectedId || (facing != 0 && facing != 1) || angle < 0 || angle > 270 || angle%90 ||
        count <= 0 || count > 4096 || area[0] < 0 || area[1] < 0 || area[2] <= 0 || area[3] <= 0 ||
        int64_t(area[0])+area[2] > 65535 || int64_t(area[1])+area[3] > 65535) return false;
    // Android active array is x,y,width,height. OHOS takes left,top,right,bottom.
    area[2] += area[0];
    area[3] += area[1];
    uint8_t position = facing; // Both define front=0 and back=1.
    facingMask |= 1u << facing;
    std::vector<int32_t> configs, formats;
    for (int i=0; i<count; ++i) {
        int format, w, h;
        if (fscanf(in, "%d%d%d", &format, &w, &h) != 3 || w<=0 || h<=0 || w>65535 || h>65535)
            return false;
        int mapped = mapFormat(format);
        if (!mapped) continue;
        if (std::find(formats.begin(), formats.end(), mapped)==formats.end()) formats.push_back(mapped);
        configs.insert(configs.end(), {mapped,w,h});
    }
    if (configs.empty()) return false;
    const Entry items[] = {
        {0, "cameraPosition", &position, 1, 0},
        {0x20002, "sensorOrientation", &angle, 1, 1},
        {0x30000, "activeArraySize", area, 4, 1},
        {0x30000000, "streamAvailableConfigurations", configs.data(), configs.size(), 1},
        {0x30000001, "streamAvailableFormats", formats.data(), formats.size(), 1},
    };
    // MetadataUtils accepts a 12-byte header with no entries. This asks the
    // real implementation to allocate a correctly owned shared_ptr.
    uint32_t empty[] = {0, 5, static_cast<uint32_t>(configs.size()*4 + 128)};
    Bytes seed(sizeof(empty));
    memcpy(seed.data(), empty, sizeof(empty));
    Ptr original, decoded;
    MetadataUtils::ConvertVecToMetadata(seed, original);
    if (!original || !header(original.get())) return false;
    for (const auto &item : items) {
        const char *name = GetCameraMetadataItemName(item.tag);
        if (!name || strcmp(item.name, name) ||
            AddCameraMetadataItem(header(original.get()), item.tag, item.data, item.count)) {
            printf("ability_item_error tag=%u\n", item.tag);
            return false;
        }
    }
    Bytes ability, second;
    if (!check(original, items) || !MetadataUtils::ConvertMetadataToVec(original, ability) ||
        ability.size() < 12) return false;
    MetadataUtils::ConvertVecToMetadata(ability, decoded);
    if (!check(decoded, items) || !MetadataUtils::ConvertMetadataToVec(decoded, second) ||
        second != ability) return false;
    printf("ability id=%d facing=%d orientation=%d input=%d mapped=%zu formats=%zu tags=5 bytes=%zu\n",
        id, facing, angle, count, configs.size()/3, formats.size(), ability.size());
    return true;
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    FILE *in = fopen(argv[1], "r");
    if (!in) return 3;
    unsigned mask = 0;
    char extra;
    bool ok = convert(in, 0, mask) && convert(in, 1, mask) && mask == 3 &&
              fscanf(in, " %c", &extra)==EOF && !ferror(in);
    fclose(in);
    if (!ok) return 4;
    puts("ABILITY_ROUNDTRIP_OK cameras=2");
}
