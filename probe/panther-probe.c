// SPDX-License-Identifier: GPL-2.0
/*
 * panther-probe: freestanding PID-1 probe for Pixel 7 (panther) bring-up.
 * Lane B / T2-probe. No libc: raw aarch64 syscalls so it runs as /init in a
 * minimal GKI ramdisk with no dynamic linker or libraries.
 *
 * Logs a build marker plus kernel/module evidence to /dev/kmsg (captured by
 * console-ramoops for post-reboot collection), then reboots to bootloader.
 */

typedef unsigned long u64;
typedef long i64;
typedef unsigned int u32;
typedef int i32;

#define AT_FDCWD (-100)
#define O_RDONLY 0
#define O_WRONLY 1
#define O_RDWR 2
#define O_CLOEXEC 02000000

static inline i64 sys6(i64 n, i64 a, i64 b, i64 c, i64 d, i64 e, i64 f) {
    register i64 x8 __asm__("x8") = n;
    register i64 x0 __asm__("x0") = a;
    register i64 x1 __asm__("x1") = b;
    register i64 x2 __asm__("x2") = c;
    register i64 x3 __asm__("x3") = d;
    register i64 x4 __asm__("x4") = e;
    register i64 x5 __asm__("x5") = f;
    __asm__ volatile("svc #0"
                     : "+r"(x0)
                     : "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5), "r"(x8)
                     : "memory");
    return x0;
}
#define SYS_write 64
#define SYS_openat 56
#define SYS_close 57
#define SYS_read 63
#define SYS_ioctl 29
#define SYS_mount 40
#define SYS_reboot 142
#define SYS_finit_module 273
#define SYS_mknodat 33
#define SYS_uname 160
#define SYS_exit 93
#define SYS_getpid 172
#define SYS_nanosleep 101
#define SYS_execve 221

static i64 openat(const char *p, i64 flags) { return sys6(SYS_openat, AT_FDCWD, (i64)p, flags, 0, 0, 0); }
static i64 readf(i64 fd, void *b, u64 n) { return sys6(SYS_read, fd, (i64)b, n, 0, 0, 0); }
static void closef(i64 fd) { sys6(SYS_close, fd, 0, 0, 0, 0, 0); }
static i64 writef(i64 fd, const void *b, u64 n) { return sys6(SYS_write, fd, (i64)b, n, 0, 0, 0); }

static u64 slen(const char *s) { u64 n = 0; while (s[n]) n++; return n; }
static void scat(char *d, const char *s) { while (*s) *d++ = *s++; *d = 0; }
static void udec(char *out, u64 v) {
    char t[24]; int i = 0;
    if (!v) { out[0] = '0'; out[1] = 0; return; }
    while (v) { t[i++] = '0' + (v % 10); v /= 10; }
    int j = 0; while (i) out[j++] = t[--i]; out[j] = 0;
}
static void idec(char *out, i64 v) {
    if (v < 0) { *out++ = '-'; v = -v; }
    udec(out, (u64)v);
}

static i64 kmsg = -1;
static i64 pmsg = -1;
static void log(const char *s) {
    u64 n = slen(s);
    if (kmsg >= 0) writef(kmsg, s, n);
    if (pmsg >= 0) writef(pmsg, s, n);
    writef(1, s, n);
}
static void log2(const char *a, const char *b) {
    char buf[4608]; buf[0] = 0; scat(buf, a); scat(buf, b); scat(buf, "\n"); log(buf);
}

static void mknod(const char *p, u32 mode, u64 dev) {
    sys6(SYS_mknodat, AT_FDCWD, (i64)p, mode, dev, 0, 0);
}
static void mountfs(const char *src, const char *tgt, const char *fs) {
    i64 r = sys6(SYS_mount, (i64)src, (i64)tgt, (i64)fs, 0, 0, 0);
    char n[16]; idec(n, r);
    log2("ohos7-probe: mount ", tgt);
    if (r < 0) log2("ohos7-probe: mount errno ", n);
}

static void dump_file(const char *path, const char *tag, u64 max) {
    char buf[4096];
    i64 fd = openat(path, O_RDONLY);
    if (fd < 0) { log2("ohos7-probe: cannot open ", path); return; }
    i64 n = readf(fd, buf, max < sizeof(buf) - 1 ? max : sizeof(buf) - 1);
    closef(fd);
    if (n <= 0) { log2("ohos7-probe: empty ", path); return; }
    buf[n] = 0;
    /* strip trailing newline for tidy log lines */
    while (n > 0 && (buf[n - 1] == '\n' || buf[n - 1] == ' ')) buf[--n] = 0;
    log2(tag, buf);
}

struct utsname_k { char sysname[65], nodename[65], release[65], version[65], machine[65], domainname[65]; };

#define LINUX_REBOOT_MAGIC1 0xfee1dead
#define LINUX_REBOOT_MAGIC2 672274793
#define LINUX_REBOOT_CMD_RESTART 0x1234567
#define LINUX_REBOOT_CMD_RESTART2 0xa1b2c3d4

/* Module loading is handled by stock init after handoff (see probe_main). */

#ifndef PROBE_BUILD_ID
#define PROBE_BUILD_ID "dev"
#endif
#ifndef PROBE_KERNEL_GROUP
#define PROBE_KERNEL_GROUP "unknown"
#endif

void probe_main(void) {
    /* minimal device nodes: kmsg (1:11), console (5:1), null (1:3) */
    mknod("/dev", 0040755, 0);
    mknod("/dev/kmsg", 0020600, (1 << 8) | 11);
    mknod("/dev/console", 0020600, (5 << 8) | 1);
    mknod("/dev/null", 0020666, (1 << 8) | 3);
    kmsg = openat("/dev/kmsg", O_WRONLY);

    log("ohos7-probe: === PANTHER PROBE START ===\n");
    log2("ohos7-probe: build-id ", PROBE_BUILD_ID);
    log2("ohos7-probe: kernel-group ", PROBE_KERNEL_GROUP);
    log("ohos7-probe: role pid1-freestanding\n");

    mountfs("proc", "/proc", "proc");
    mountfs("sysfs", "/sys", "sysfs");
    mountfs("devtmpfs", "/dev", "devtmpfs");
    /* re-open kmsg after devtmpfs mount; pmsg0 appears via devtmpfs */
    if (kmsg >= 0) closef(kmsg);
    kmsg = openat("/dev/kmsg", O_WRONLY);
    pmsg = openat("/dev/pmsg0", O_WRONLY);
    if (pmsg >= 0) log("ohos7-probe: pmsg0 opened\n");

    struct utsname_k u;
    if (sys6(SYS_uname, (i64)&u, 0, 0, 0, 0, 0) == 0) {
        log2("ohos7-probe: uname-release ", u.release);
        log2("ohos7-probe: uname-version ", u.version);
        log2("ohos7-probe: uname-machine ", u.machine);
    }
    dump_file("/proc/cmdline", "ohos7-probe: cmdline ", 2048);
    dump_file("/proc/bootconfig", "ohos7-probe: bootconfig ", 2048);

    /* Module loading is left to stock init (modprobe) to avoid conflicts;
     * module-load evidence is collected via lsmod after Android is up. */
    dump_file("/proc/modules", "ohos7-probe: proc-modules-head ", 1500);

    /* marker file readable from a later userspace if any */
    i64 mfd = openat("/ohos7-probe-marker", O_WRONLY | 0100 /*O_CREAT*/);
    if (mfd >= 0) {
        const char *m = "ohos7-probe build=" PROBE_BUILD_ID " group=" PROBE_KERNEL_GROUP "\n";
        writef(mfd, m, slen(m));
        closef(mfd);
    }

    log("ohos7-probe: === PANTHER PROBE COMPLETE ===\n");
    log2("ohos7-probe: final-build-id ", PROBE_BUILD_ID);

    /* Hand off to the real (stock) init so Android continues booting on the
     * source-built kernel; the probe marker stays in the kernel ring buffer
     * and is collected via adb/bugreport once userspace is up. */
    struct { long sec, nsec; } ts = { 1, 0 };
    sys6(SYS_nanosleep, (i64)&ts, 0, 0, 0, 0, 0);
    log("ohos7-probe: execve /stock-init (handoff to stock init)\n");
    const char *argv[] = { "/stock-init", 0 };
    const char *envp[] = { "PATH=/sbin:/system/sbin:/system/bin:/system/xbin", 0 };
    i64 er = sys6(SYS_execve, (i64)"/stock-init", (i64)argv, (i64)envp, 0, 0, 0);
    char en[16]; idec(en, er);
    log2("ohos7-probe: execve-failed errno ", en);
    /* fallback: try /init then crash via pid1 exit */
    const char *argv2[] = { "/init", 0 };
    sys6(SYS_execve, (i64)"/init", (i64)argv2, (i64)envp, 0, 0, 0);
    sys6(SYS_exit, 0, 0, 0, 0, 0, 0);
    for (;;) sys6(SYS_exit, 0, 0, 0, 0, 0, 0);
}

__asm__(
    ".section .text._start,\"ax\"\n"
    ".global _start\n"
    "_start:\n"
    "    mov x0, sp\n"
    "    bl probe_main\n"
    "    mov x8, #93\n"
    "    mov x0, #0\n"
    "    svc #0\n"
);