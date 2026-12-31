// Standby identification only. No streaming, EEPROM or register writes.
#include <stdbool.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "lwis_commands.h"

static int command(int fd, struct lwis_cmd_pkt *packet)
{
    packet->ret_code = -1;
    int rc = ioctl(fd, LWIS_CMD_PACKET, packet);
    if (rc || packet->ret_code) {
        if (rc < 0) perror("LWIS");
        fprintf(stderr, "cmd=%u rc=%d/%d\n", packet->cmd_id, rc, packet->ret_code);
        return 1;
    }
    return 0;
}

static int check(int fd, int expected)
{
    struct lwis_cmd_get_device_enable_state state = {
        .header.cmd_id = LWIS_CMD_ID_GET_DEVICE_ENABLE_STATE,
        .state = DEVICE_ENABLE_STATE_INVALID };
    if (command(fd, &state.header)) return 1;
    if (state.state == expected) return 0;
    fprintf(stderr, "state=%d expected=%d\n", state.state, expected);
    return 1;
}

static int sample(const char *name, bool split, uint16_t expected)
{
    char path[128];
    snprintf(path, sizeof(path), "/dev/lwis-%s", name);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        perror(path);
        return 1;
    }
    printf("%s\n", name);
    int failed = 1;
    struct lwis_cmd_device_info info = { .header.cmd_id = LWIS_CMD_ID_GET_DEVICE_INFO };
    struct lwis_cmd_pkt on = { .cmd_id = LWIS_CMD_ID_DEVICE_ENABLE };
    struct lwis_cmd_pkt off = { .cmd_id = LWIS_CMD_ID_DEVICE_DISABLE };
    struct lwis_io_entry entries[] = {
        { .type = LWIS_IO_ENTRY_READ, .rw.offset = split ? 0x16 : 0 },
        { .type = LWIS_IO_ENTRY_READ, .rw.offset = 0x17 }
    };
    struct lwis_cmd_io_entries read_id = {
        .header.cmd_id = LWIS_CMD_ID_REG_IO,
        .io = { .num_io_entries = split ? 2 : 1, .io_entries = entries } };
    if (command(fd, &info.header) || info.info.type != DEVICE_TYPE_I2C ||
        strncmp(info.info.name, name, sizeof(info.info.name)) ||
        check(fd, DEVICE_ENABLE_STATE_DISABLE)) goto done;
    if (!command(fd, &on) && !check(fd, DEVICE_ENABLE_STATE_ENABLE)) {
        usleep(20000);
        if (!command(fd, &read_id.header)) {
            uint64_t id = entries[0].rw.val;
            if (split) id = (id << 8) | entries[1].rw.val;
            printf("word=0x%04llx\n", (unsigned long long)id);
            failed = id != expected;
        }
    }
    failed |= command(fd, &off);
    failed |= check(fd, DEVICE_ENABLE_STATE_DISABLE);
done:
    return close(fd) || failed;
}

int main(void)
{
    setbuf(stdout, NULL);
    return sample("sensor-nagual", false, 0x08e1) ||
        sample("sensor-dokkaebi", false, 0x30a1) || sample("sensor-sandworm", true, 0x0386);
}
