// Inspect the AoC control device. No PCM open, capture, playback or mixer writes.
#include <fcntl.h>
#include <sound/asound.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#ifdef CHECK_SPEAKER
static int protection(const char *name)
{
    const char *keys[] = {"CSPL_ENABLE", "CSPL_ERRORNO", "BDLOG_OVER_TEMP_COUNT",
        "BDLOG_OVER_EXC_COUNT", "BDLOG_ABNORMAL_MUTE", "CAL_SET_STATUS"};
    if (!strncmp(name, "R ", 2)) name += 2;
    const char prefix[] = "DSP1 Protection cd ";
    if (strncmp(name, prefix, sizeof(prefix)-1)) return 0;
    for (size_t i = 0; i < sizeof(keys)/sizeof(*keys); ++i)
        if (!strcmp(name+sizeof(prefix)-1, keys[i])) return 1;
    return 0;
}
#endif

int main(void)
{
    int fd = open("/dev/snd/controlC0", O_RDONLY | O_CLOEXEC);
    struct snd_ctl_card_info card = {0};
    if (fd < 0 || ioctl(fd, SNDRV_CTL_IOCTL_CARD_INFO, &card) ||
        strcmp((char *)card.id, "googleaocsndcar")) return 1;
    struct snd_ctl_elem_list list = {0};
    if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_LIST, &list) || !list.count || list.count > 4096)
        return 2;
    list.space = list.count;
    list.pids = calloc(list.count, sizeof(*list.pids));
    if (!list.pids || ioctl(fd, SNDRV_CTL_IOCTL_ELEM_LIST, &list) || list.used != list.space)
        return 3;
    printf("card=%s controls=%u\n", card.id, list.used);
    for (unsigned i=0; i<list.used; i++) {
        struct snd_ctl_elem_id id = list.pids[i];
        struct snd_ctl_elem_info info = {.id=id};
        if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_INFO, &info)) continue;
#ifdef CHECK_SPEAKER
        if (info.type == SNDRV_CTL_ELEM_TYPE_BYTES && info.count == 4 &&
            protection((char *)id.name) && (info.access & SNDRV_CTL_ELEM_ACCESS_READ)) {
            struct snd_ctl_elem_value data = {.id=id};
            if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_READ, &data)) return 4;
            unsigned val = 0;
            for (int j = 0; j < 4; ++j) val = (val << 8) | data.value.bytes.data[j];
            printf("%u %s = %u\n", id.numid, id.name, val);
        }
#endif
        if (info.type != SNDRV_CTL_ELEM_TYPE_BOOLEAN && info.type != SNDRV_CTL_ELEM_TYPE_ENUMERATED &&
            info.type != SNDRV_CTL_ELEM_TYPE_INTEGER) continue;
        printf("%u %s", id.numid, id.name);
        struct snd_ctl_elem_value value = {.id=id};
        if ((info.access & SNDRV_CTL_ELEM_ACCESS_READ) &&
            !(info.access & SNDRV_CTL_ELEM_ACCESS_VOLATILE) &&
            !ioctl(fd, SNDRV_CTL_IOCTL_ELEM_READ, &value)) {
            if (info.type == SNDRV_CTL_ELEM_TYPE_ENUMERATED) {
                info.value.enumerated.item = value.value.enumerated.item[0];
                if (!ioctl(fd, SNDRV_CTL_IOCTL_ELEM_INFO, &info))
                    printf(" = %s", info.value.enumerated.name);
            } else printf(" = %ld", value.value.integer.value[0]);
        }
        putchar('\n');
    }
    free(list.pids);
    close(fd);
    return 0;
}
