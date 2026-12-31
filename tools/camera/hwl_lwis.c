// CP2A HWL diagnostic, current panther kernel only. No power or stream commands.
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <unistd.h>
#include "lwis_commands.h"

static const char *const names[] = {
    "top", "csi", "pdp", "ipp", "gtnr-align", "gtnr-merge", "g3aa", "itp",
    "mcsc", "scsc", "gdc0", "gdc1", "votf", "sensor-nagual", "sensor-dokkaebi",
    "sensor-sandworm", "eeprom-gargoyle", "eeprom-smaug-dokkaebi",
    "eeprom-smaug-sandworm", "act-slenderman", "ois-gargoyle", "flash-lm3644",
    "slc", "dpm"
};

static int verify(const char *path, int index)
{
    struct stat st;
    if (lstat(path, &st) || !S_ISCHR(st.st_mode) || (st.st_mode & 07777) != 0660 ||
        st.st_uid || st.st_gid || st.st_rdev != makedev(494, index)) return -1;
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return -1;
    struct lwis_cmd_device_info info = {.header = {
        .cmd_id = LWIS_CMD_ID_GET_DEVICE_INFO, .ret_code = -1 }};
    struct lwis_cmd_get_device_enable_state state = {.header = {
        .cmd_id = LWIS_CMD_ID_GET_DEVICE_ENABLE_STATE, .ret_code = -1 },
        .state = DEVICE_ENABLE_STATE_INVALID};
    int failed = ioctl(fd, LWIS_CMD_PACKET, &info) || info.header.ret_code ||
        info.info.id != index || strncmp(info.info.name, names[index], sizeof(info.info.name)) ||
        ioctl(fd, LWIS_CMD_PACKET, &state) || state.header.ret_code ||
        state.state != DEVICE_ENABLE_STATE_DISABLE;
    if (failed) fprintf(stderr, "hwl check %s id=%d info_rc=%d state_rc=%d state=%d\n",
        path, info.info.id, info.header.ret_code, state.header.ret_code, state.state);
    return close(fd) || failed;
}

int lwis_check(int bind_nodes)
{
    if (bind_nodes && (unshare(CLONE_NEWNS | CLONE_NEWNET) ||
        mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) || mkdir("dev", 0755) ||
        mount("tmpfs", "dev", "tmpfs", MS_NOSUID | MS_NOEXEC, "mode=0755,size=1m"))) {
        perror("private namespace");
        return 1;
    }
    for (unsigned i = 0; i < sizeof(names)/sizeof(names[0]); ++i) {
        char path[96];
        snprintf(path, sizeof(path), "/dev/lwis-%s", names[i]);
        if (verify(path, i)) {
            perror(path);
            return 1;
        }
        if (!bind_nodes) continue;
        const char *target = path + 1;
        int fd = open(target, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
        if (fd < 0 || close(fd) || mount(path, target, NULL, MS_BIND, NULL) || verify(target, i)) {
            perror(target);
            return 1;
        }
    }
    fprintf(stderr, "hwl lwis idle=24 bound=%d\n", bind_nodes ? 24 : 0);
    return 0;
}

// Called only after lwis_check(1) created the private mount namespace and /dev.
// Create a new context, then expose the single new node without binder-control.
#include <linux/android/binderfs.h>

static dev_t fresh_binder;

int private_binder(void)
{
    const char *dir = "dev/.binderfs";
    const char *node = "dev/.binderfs/hwl-private";
    if (mkdir(dir, 0700) || mount("binder", dir, "binder", MS_NOSUID | MS_NOEXEC, NULL)) return -1;
    int control = open("dev/.binderfs/binder-control", O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    struct binderfs_device device = {.name = "hwl-private"};
    if (control < 0 || ioctl(control, BINDER_CTL_ADD, &device) || close(control)) return -1;
    fresh_binder = makedev(device.major, device.minor);
    struct stat st;
    if (lstat(node, &st) || !S_ISCHR(st.st_mode) || st.st_rdev != fresh_binder) return -1;
    const char *host[] = {"/dev/binder", "/dev/vndbinder", "/dev/hwbinder"};
    for (unsigned i = 0; i < sizeof(host)/sizeof(host[0]); i++) {
        if (!stat(host[i], &st) && st.st_rdev == fresh_binder) return -1;
    }
    int fd = open("dev/binder", O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (fd < 0 || close(fd) || chmod(node, 0660) ||
        mount(node, "dev/binder", NULL, MS_BIND, NULL) ||
        umount2(dir, MNT_DETACH) || rmdir(dir)) return -1;
    return 0;
}

int check_binder(void)
{
    int fd = open("/dev/binder", O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    struct binder_version version = {0};
    struct stat st;
    if (fd < 0 || fstat(fd, &st) || st.st_rdev != fresh_binder ||
        ioctl(fd, BINDER_VERSION, &version) || close(fd) ||
        version.protocol_version != BINDER_CURRENT_PROTOCOL_VERSION) return -1;
    fprintf(stderr, "hwl binderfs private=1 protocol=%d manager=absent\n", version.protocol_version);
    return 0;
}

// Run only inside the already-private LWIS namespace. Preserve host permissions.
int private_mali(gid_t *group)
{
    struct stat st, bound;
    FILE *dev = fopen("/sys/class/misc/mali0/dev", "re");
    if (!dev) return -1;
    unsigned number = 0;
    int count = fscanf(dev, "10:%u", &number);
    fclose(dev);
    if (count != 1 || number >= (1U << 20) ||
        lstat("/dev/mali0", &st) || !S_ISCHR(st.st_mode) || st.st_rdev != makedev(10, number) ||
        (st.st_mode & 07777) != 0660 || st.st_gid == 0) return -1;
    int fd = open("dev/mali0", O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (fd < 0 || close(fd) || mount("/dev/mali0", "dev/mali0", NULL, MS_BIND, NULL) ||
        lstat("dev/mali0", &bound) || st.st_rdev != bound.st_rdev ||
        st.st_ino != bound.st_ino || st.st_gid != bound.st_gid) return -1;
    *group = st.st_gid;
    return 0;
}

// Bind only the ordinary interface already created by this platform driver.
// OHOS may lack Android's ueventd alias, so derive the device number from
// the registered class entry. The node exists only on our private tmpfs.
static int accelerator_node(const char *class_dir, const char *platform, const char *target)
{
    struct stat device, parent, node;
    char path[128];
    snprintf(path, sizeof(path), "%s/device", class_dir);
    if (stat(path, &device) || stat(platform, &parent) ||
        device.st_ino != parent.st_ino || device.st_dev != parent.st_dev) return -1;
    unsigned maj, min;
    snprintf(path, sizeof(path), "%s/dev", class_dir);
    FILE *f = fopen(path, "r");
    if (!f) return -1;
    int count = fscanf(f, "%u:%u", &maj, &min);
    if (fclose(f) || count != 2 || !maj) return -1;
    dev_t number = makedev(maj, min);
    if (mknod(target, S_IFCHR | 0660, number) ||
        chmod(target, 0660) || lstat(target, &node) ||
        !S_ISCHR(node.st_mode) || node.st_rdev != number) return -1;
    fprintf(stderr, "hwl %s class=%s private=1 dev=%u:%u\n", target + 4,
            strrchr(class_dir, '/') + 1, maj, min);
    return 0;
}

int private_janeiro(void)
{
    if (accelerator_node("/sys/class/edgetpu/janeiro", "/sys/bus/platform/devices/1ce00000.janeiro",
                         "dev/edgetpu")) return -1;
    if (!access("../gxp-device.sh", F_OK))
        return accelerator_node("/sys/class/gxp/gxp", "/sys/bus/platform/devices/25c00000.gxp", "dev/gxp");
    return 0;
}

// The pipeline uses libc++ random_device inside the private root.
static int private_char(const char *path, dev_t device, unsigned long flags)
{
    struct stat src, dst;
    const char *target = path + 1;
    if (lstat(path, &src) || !S_ISCHR(src.st_mode) ||
        src.st_uid || src.st_rdev != device) return -1;
    int fd = open(target, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    if (fd < 0 || close(fd) || mount(path, target, NULL, MS_BIND, NULL) ||
        mount(NULL, target, NULL, MS_BIND | MS_REMOUNT | flags | MS_NOSUID | MS_NOEXEC, NULL) ||
        lstat(target, &dst) || dst.st_dev != src.st_dev || dst.st_ino != src.st_ino ||
        dst.st_rdev != src.st_rdev) return -1;
    return 0;
}

// DarwiNN uses system and Aion may use system-uncached. Mount only those
// two ordinary character devices, never the host heap directory.
int private_heaps(gid_t *group)
{
    const char *paths[] = {"/dev/dma_heap/system", "/dev/dma_heap/system-uncached"};
    if (private_char("/dev/urandom", makedev(1, 9), MS_RDONLY)) return -1;
    if (mkdir("dev/dma_heap", 0755)) return -1;
    for (unsigned i = 0; i < 2; ++i) {
        struct stat st, bound;
        const char *path = paths[i], *target = path + 1;
        if (lstat(path, &st) || !S_ISCHR(st.st_mode) || st.st_rdev != makedev(248, 9+i) ||
            st.st_uid || (st.st_mode & 07777) != 0660 || (!i && st.st_gid)) return -1;
        int fd = open(target, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
        if (fd < 0 || close(fd) || mount(path, target, NULL, MS_BIND, NULL) ||
            lstat(target, &bound) || st.st_rdev != bound.st_rdev || st.st_ino != bound.st_ino ||
            st.st_gid != bound.st_gid) return -1;
        if (i) *group = st.st_gid;
    }
    return 0;
}
