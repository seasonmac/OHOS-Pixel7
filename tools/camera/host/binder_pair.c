// The launcher is libc-only. Never initialize Binder before creating the
// private binderfs instance and checking that the device numbers differ.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <sys/types.h>
#include <linux/android/binderfs.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <unistd.h>

static int cp2a;
static int staged;

static pid_t start(int fd, int client)
{
    pid_t parent = getpid(), child = fork();
    if (child) return child;
    if (prctl(PR_SET_PDEATHSIG, SIGKILL) || getppid() != parent || dup2(fd, 0) != 0) _exit(62);
    alarm(cp2a ? 130 : 16);
    char *const env[] = {"PATH=/system/bin:/bin",
        "LD_LIBRARY_PATH=/vendor/lib64:/system/lib64/chipset-sdk-sp:/system/lib64/chipset-sdk:/system/lib64/platformsdk", NULL};
    char *const args[] = {staged ? "../probe" : "./probe",
        cp2a ? (client ? "binder-cp2a-client" : "binder-cp2a-host") :
               (client ? "binder-client" : "binder-host"), NULL};
    execve(args[0], args, env);
    _exit(63);
}

static int wait_exit(pid_t pid)
{
    int status;
    pid_t rc;
    do {
        rc = waitpid(pid, &status, 0);
    } while (rc < 0 && errno == EINTR);
    if (rc == pid && WIFSIGNALED(status)) printf("camera_pid=%d signal=%d\n", pid, WTERMSIG(status));
    return rc == pid && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}

int main(int argc, char **argv)
{
    setbuf(stdout, NULL);
    if (argc != 2 || geteuid() || getenv("LD_LIBRARY_PATH") ||
        getenv("LD_PRELOAD")) return 2;
    cp2a = !strcmp(argv[1], "cp2a-repeat");
    staged = cp2a || !strcmp(argv[1], "pair-stage");
    if (!staged && strcmp(argv[1], "pair")) return 2;
    struct stat orig, node, active;
    // The worker chroots into work/ and needs execute permission after
    // dropping uid. The parent of work/ must remain private to root.
    if (staged && (stat("..", &node) || node.st_uid || (node.st_mode & 07777) != 0700)) return 64;
    const char *target = "/dev/binderfs/binder";
    const char *name = "/mnt/panther-camera";
    if (stat(".", &node) || node.st_uid || node.st_gid != 0 ||
        (node.st_mode & 07777) != (staged ? 0755 : 0700) ||
        stat(target, &orig) || !S_ISCHR(orig.st_mode) || stat("/dev/binder", &active) ||
        active.st_rdev != orig.st_rdev || unshare(CLONE_NEWNS) ||
        mount(NULL, "/", NULL, MS_PRIVATE | MS_REC, NULL) ||
        mount("binder", "/mnt", "binder", MS_NOSUID | MS_NOEXEC, NULL)) return 64;
    struct binderfs_device device = {.name = "panther-camera"};
    int fd = open("/mnt/binder-control", O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0 || ioctl(fd, BINDER_CTL_ADD, &device) || close(fd) ||
        lstat(name, &node) || !S_ISCHR(node.st_mode) || node.st_rdev == orig.st_rdev ||
        node.st_rdev != makedev(device.major, device.minor) || chown(name, 3028, 1000) ||
        chmod(name, 0660) || mount(name, target, NULL, MS_BIND, NULL) ||
        stat("/dev/binder", &active) || active.st_rdev != node.st_rdev) return 65;
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0, pair)) return 66;
    puts("camera_private_binder=1");
    pid_t host = start(pair[0], 0);
    if (host < 0) return 67;
    close(pair[0]);
    pid_t client = start(pair[1], 1);
    close(pair[1]);
    if (client < 0) { kill(host, SIGKILL); wait_exit(host); return 68; }
    int h = wait_exit(host), c = wait_exit(client);
    printf("camera_host_exit=%d camera_client_exit=%d\n", h, c);
    if (umount2(target, MNT_DETACH) || umount2("/mnt", MNT_DETACH) ||
        stat("/dev/binder", &active) || active.st_rdev != orig.st_rdev) return 69;
    puts("camera_binder_restored=1");
    if (h || c) return 70;
    puts("CAMERA_BINDER_PAIR_OK");
    return 0;
}
