// Preload only into storageproxyd. No constructors, Android property writes or storage access.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#define EXPORT __attribute__((visibility("default")))
#define CONTROL_FD 198
#define READY "ro.vendor.trusty.storage.fs_ready"
#define READY_RW READY "_rw"

static int fail(int error)
{
    errno = error;
    return -1;
}

static int check_parent(int fd)
{
    int type;
    socklen_t len = sizeof(type);
    if (getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &len) < 0)
        return -1;
    if (type != SOCK_SEQPACKET)
        return fail(EPROTOTYPE);
    struct sockaddr_storage addr;
    len = sizeof(addr);
    if (getpeername(fd, (struct sockaddr *)&addr, &len) < 0)
        return -1;
    if (addr.ss_family != AF_UNIX)
        return fail(EAFNOSUPPORT);
#ifdef __linux__
    struct ucred peer;
    len = sizeof(peer);
    if (getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &len) < 0)
        return -1;
    if (len != sizeof(peer) || peer.pid <= 1 || peer.pid != getppid())
        return fail(EPERM);
#endif
    return 0;
}

static int notify(int fd, const char *key, const char *value)
{
    if (!key || !value || strcmp(value, "1"))
        return fail(EINVAL);
    const char *msg;
    if (!strcmp(key, READY))
        msg = READY "=1";
    else if (!strcmp(key, READY_RW))
        msg = READY_RW "=1";
    else
        return fail(EPERM);
    if (check_parent(fd))
        return -1;
    const size_t size = strlen(msg);
    ssize_t n;
    do {
        n = send(fd, msg, size, MSG_NOSIGNAL | MSG_DONTWAIT);
    } while (n < 0 && errno == EINTR);
    if (n < 0)
        return -1;
    return (size_t)n == size ? 0 : fail(EIO);
}

EXPORT int property_set(const char *key, const char *value)
{
    return notify(CONTROL_FD, key, value);
}

static int wake(int acquire, const char *id)
{
    if (!id || strcmp(id, "ufs_seq_wakelock"))
        return fail(EINVAL);
    const int fd = 197;
    unsigned char request = acquire, reply;
    if (check_parent(fd)) return -1;
    if (send(fd, &request, 1, MSG_NOSIGNAL) != 1 ||
        recv(fd, &reply, 1, MSG_TRUNC) != 1 || reply != request)
        return fail(EIO);
    return 0;
}

EXPORT int acquire_wake_lock(int lock, const char *id)
{
    return lock == 1 ? wake(1, id) : fail(EINVAL);
}

EXPORT int release_wake_lock(const char *id)
{
    return wake(0, id);
}

// OHOS has no Android vold. Let storageproxyd use its own /proc/mounts
// checkpoint detection. No IVold object, listener or service is synthesized.
static void require_vold(const char *name)
{
    if (!name || strcmp(name, "android.system.vold.IVold/default")) _exit(112);
}
EXPORT void *AServiceManager_waitForService(const char *name)
{
    require_vold(name);
    return NULL;
}
EXPORT _Bool AServiceManager_isDeclared(const char *name)
{
    require_vold(name);
    return 0;
}

#ifdef __ANDROID__
#include <android/log.h>
// Export only the numerical loop status, never vendor messages or payloads.
static void loop_status(const struct __android_log_message *m)
{
    int rc;
    if (m && m->message && sscanf(m->message,"proxy loop terminated with status (%d)",&rc)==1) {
        char token[48];
        int n = snprintf(token,sizeof(token),"loop_status=%d",rc);
        if (n>0 && n<(int)sizeof(token)) send(CONTROL_FD,token,n,MSG_NOSIGNAL|MSG_DONTWAIT);
    }
}
__attribute__((constructor)) static void log_setup(void)
{
    __android_log_set_logger(loop_status);
    __android_log_set_minimum_priority(ANDROID_LOG_INFO);
}
#endif
