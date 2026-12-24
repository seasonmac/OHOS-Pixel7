// Read driver identity and enable state only. Never issue power or I2C commands.
#include <stdbool.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "lwis_commands.h"

static int inspect(const char *name, int type)
{
    char path[128];
    snprintf(path, sizeof(path), "/dev/lwis-%s", name);
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) {
        perror(path);
        return 1;
    }
    struct lwis_cmd_device_info info = { .header = {
        .cmd_id = LWIS_CMD_ID_GET_DEVICE_INFO, .ret_code = -1 } };
    struct lwis_cmd_get_device_enable_state state = { .header = {
        .cmd_id = LWIS_CMD_ID_GET_DEVICE_ENABLE_STATE, .ret_code = -1 },
        .state = DEVICE_ENABLE_STATE_INVALID };
    int a = ioctl(fd, LWIS_CMD_PACKET, &info);
    int b = ioctl(fd, LWIS_CMD_PACKET, &state);
    int c = close(fd);
    printf("%s rc=%d/%d state_rc=%d/%d type=%d state=%d\n", name, a, info.header.ret_code,
           b, state.header.ret_code, info.info.type, state.state);
    return a || b || c || info.header.ret_code || state.header.ret_code ||
        info.info.type != type || strncmp(info.info.name, name, sizeof(info.info.name)) ||
        state.state != DEVICE_ENABLE_STATE_DISABLE;
}

int main(void)
{
    int failed = inspect("top", DEVICE_TYPE_TOP);
    failed |= inspect("csi", DEVICE_TYPE_IOREG);
    failed |= inspect("sensor-nagual", DEVICE_TYPE_I2C);
    failed |= inspect("sensor-dokkaebi", DEVICE_TYPE_I2C);
    failed |= inspect("sensor-sandworm", DEVICE_TYPE_I2C);
    return failed;
}
