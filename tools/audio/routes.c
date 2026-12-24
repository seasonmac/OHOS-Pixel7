// Inspect the AoC control device. No PCM open, capture, playback or mixer writes.
#include <fcntl.h>
#include <sound/asound.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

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
