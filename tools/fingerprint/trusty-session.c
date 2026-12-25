// Panther only. No direct RPMB commands. All filesystem mounts are private.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <limits.h>
#include <linux/fs.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#include "init_isolation.h"

#define PERSIST "/dev/block/by-name/persist"
#define MNT "/mnt/vendor/persist"
#define SS "/data/vendor/ss"
static void fail(const char *msg)
{
    perror(msg);
    exit(2);
}
static void require(int ok, const char *msg)
{
    if (!ok) {
        fprintf(stderr, "mismatch: %s\n", msg);
        exit(3);
    }
}
static void check_fs(void)
{
    char path[PATH_MAX];
    uint64_t length = 0;
    uint16_t fields[2];
    uint32_t incompat;
    require(realpath(PERSIST, path) && !strcmp(path, "/dev/block/sda1"), "persist path");
    int fd = open(PERSIST, O_RDONLY | O_CLOEXEC);
    if (fd < 0 || ioctl(fd, BLKGETSIZE64, &length) ||
        pread(fd, fields, sizeof(fields), 1080) != sizeof(fields) ||
        pread(fd, &incompat, sizeof(incompat), 1120) != sizeof(incompat)) fail("persist metadata");
    close(fd);
    require(length == 67108864 && fields[0] == 0xef53 && fields[1] == 1 &&
            incompat == 0xc2, "clean panther ext4");
    if (unshare(CLONE_NEWNS | CLONE_NEWNET) || mount(NULL, "/", NULL, MS_REC|MS_PRIVATE, NULL) ||
        mount("tmpfs", "/mnt", "tmpfs", MS_NOSUID|MS_NODEV|MS_NOEXEC, "mode=0755,size=1m") ||
        mkdir("/mnt/vendor",0755) || mkdir(MNT,0755) ||
        mount(PERSIST,MNT,"ext4",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,"noload")) fail("private mount");
    struct stat st;
    if (lstat(MNT "/ss", &st)) fail("persist/ss");
    require(S_ISDIR(st.st_mode) && st.st_uid == 0 && st.st_gid == 1000 && (st.st_mode & 07777) == 0770, "persist ss directory");
    printf("persist=clean ss_uid=%u ss_gid=%u mode=%o\n", st.st_uid, st.st_gid, st.st_mode & 0777);
    if (umount(MNT)) fail("persist unmount");
}
#include "storage_wake.h"
#include <pthread.h>

static void *wake_server(void *opaque)
{
    int fd = *(int *)opaque, held = 0, err = 0;
    unsigned char req;
    ssize_t n;
    while ((n = recv(fd, &req, 1, MSG_TRUNC)) > 0) {
        if (n != 1 || req > 1 || kernel_wake(req)) {
            err = 1;
            break;
        }
        held = req;
        if (send(fd, &req, 1, MSG_NOSIGNAL) != 1) {
            err = 1;
            break;
        }
    }
    if (held) kernel_wake(0);
    close(fd);
    return (err || held || n < 0) ? opaque : NULL;
}

// Refuse ambiguous userdata, bind mounts and disabled F2FS checkpoints.
static int userdata_ok(void)
{
    struct stat dev, dir;
    if (stat("/dev/block/by-name/userdata",&dev) || !S_ISBLK(dev.st_mode) ||
        stat("/data",&dir) || dir.st_dev != dev.st_rdev) return 0;
    const char *paths[] = {"/proc/mounts","/proc/self/mountinfo"};
    for (int i=0; i<2; ++i) {
        FILE *fp = fopen(paths[i],"re");
        if (!fp) return 0;
        char *line = NULL;
        size_t len = 0;
        int count = 0, valid = 1;
        while (getline(&line,&len,fp) > 0) {
            if (!strstr(line," /data ")) continue;
            count++;
            if (strstr(line,"checkpoint=")) valid = 0;
            if (i) {
                if (!strstr(line," / /data rw,") ||
                    !strstr(line," - f2fs /dev/block/by-name/userdata rw,")) valid = 0;
            } else if (strstr(line,"/dev/block/by-name/userdata /data f2fs rw,") != line)
                valid = 0;
        }
        free(line);
        valid = valid && feof(fp) && !ferror(fp);
        fclose(fp);
        if (!valid || count != 1) return 0;
    }
    return 1;
}

static void prepare_storage(void)
{
    struct stat st;
    char link[PATH_MAX] = {0};
    if (mount(PERSIST,MNT,"ext4",MS_NOSUID|MS_NODEV|MS_NOEXEC|MS_NOATIME,NULL))
        fail("mount persist");
    if (!mkdir(SS,0700)) {
        if (chown(SS,0,1000) || chmod(SS,0770)) fail("ss permissions");
    } else if (errno != EEXIST) fail("ss");
    require(!lstat(SS,&st) && S_ISDIR(st.st_mode) && st.st_uid == 0 &&
        st.st_gid == 1000 && (st.st_mode & 07777) == 0770, "ss permissions");
    if (symlink(MNT "/ss", SS "/persist") && errno != EEXIST) fail("ss link");
    require(readlink(SS "/persist",link,sizeof(link)-1) == sizeof(MNT "/ss")-1 &&
            !strcmp(link,MNT "/ss"),"ss link");
}

static char version_path[PATH_MAX], loader_path[PATH_MAX], proxy_path[PATH_MAX], app_path[PATH_MAX], bridge_path[PATH_MAX];

static void run_child(int events, int wake)
{
    if (prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid() == 1) _exit(100);
    if (events < 0) {
        gid_t extra[] = {0,1000};
        if (setgroups(2,extra) || setgid(events == -2 ? 1000 : 2000) || setuid(1000) ||
            prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid() == 1) _exit(105);
        if (events == -2) {
            alarm(12);
            execl("./linker64","linker64",version_path,(char *)NULL);
            _exit(106);
        }
        execl("./linker64","linker64",loader_path,app_path,(char *)NULL);
        _exit(101);
    }
    struct stat sg;
    if (stat("/dev/sg1",&sg) || !S_ISCHR(sg.st_mode)) _exit(102);
    gid_t groups[] = {0,sg.st_gid};
    if (setgroups(2,groups) || setgid(1000) || setuid(1000) ||
        prctl(PR_SET_PDEATHSIG,SIGTERM) || getppid() == 1 ||
        dup2(events,198)<0 || dup2(wake,197)<0 ||
        setenv("LD_PRELOAD",bridge_path,1)) _exit(103);
    execl("./linker64","linker64",proxy_path,"-d","/dev/trusty-ipc-dev0",
        "-r","/dev/sg1","-p",SS,"-t","ufs",(char *)NULL);
    _exit(104);
}

static int ready(int fd)
{
    struct pollfd p = {fd,POLLIN,0};
    unsigned bits = 0;
    for (int i=0; i<2; i++) {
        char msg[80] = {0};
        if (poll(&p,1,12000) != 1 || recv(fd,msg,sizeof(msg)-1,0)<=0) break;
        if (!strcmp(msg,"ro.vendor.trusty.storage.fs_ready=1")) bits |= 1;
        if (!strcmp(msg,"ro.vendor.trusty.storage.fs_ready_rw=1")) bits |= 2;
        printf("ready_mask=%u\n",bits);
    }
    return bits == 3;
}

int main(int argc, char **argv)
{
    setbuf(stdout,NULL);
    check_fs();
    if (argc == 1) {
        puts("PERSIST_READONLY_OK");
        return 0;
    }
    int init = !strcmp(argv[1],"init");
    int version = !strcmp(argv[1],"version");
    int app = !strcmp(argv[1],"app");
    require(argc == 2 && (init || version || app || !strcmp(argv[1],"storage")),"mode");
    int ev[2], wk[2], status = -1;
    if (socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0,ev) ||
        socketpair(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0,wk)) fail("socketpair");
    char cwd[PATH_MAX];
    if (!getcwd(cwd,sizeof(cwd)) || clearenv() || setenv("LD_LIBRARY_PATH",cwd,1))
        fail("library path");
    require(realpath("trusty_apploader",loader_path) && realpath("storageproxyd",proxy_path)
        && realpath("storage-bridge.so",bridge_path) && (!app || realpath("g7.app",app_path)), "inputs");
    require(!init || (!access("goodix-init",X_OK) && !access("absent-binder.so",R_OK)), "init probe");
    require(!version || realpath("goodix-version",version_path), "version probe");
    require(userdata_ok(),"userdata checkpoint state");
    prepare_storage();
    pid_t proxy = fork();
    if (proxy < 0) fail("proxy");
    if (!proxy) run_child(ev[1],wk[1]);
    close(ev[1]);
    close(wk[1]);
    pthread_t thread;
    if (pthread_create(&thread,NULL,wake_server,&wk[0])) fail("broker");
    int ok = ready(ev[0]);
    sleep(1);
    if (waitpid(proxy,&status,WNOHANG) == 0) {
        ok = ok && userdata_ok();
        if (ok && app) {
            pid_t loader = fork();
            if (!loader) run_child(-1,-1);
            ok = loader > 0 && waitpid(loader,&status,0) == loader &&
                WIFEXITED(status) && WEXITSTATUS(status) == 0;
            printf("loader_ok=%d\n",ok);
        }
        if (ok && version && userdata_ok()) {
            pid_t client = fork();
            if (!client) run_child(-2,-1);
            ok = client > 0 && waitpid(client,&status,0) == client &&
                WIFEXITED(status) && WEXITSTATUS(status) == 0;
            printf("version_status=%d\n",status);
        } else if (version) ok = 0;
        if (ok && init && userdata_ok()) {
            pid_t client = fork();
            if (!client) run_isolated_init();
            ok = client > 0 && waitpid(client,&status,0) == client &&
                WIFEXITED(status) && WEXITSTATUS(status) == 0;
            printf("init_status=%d\n",status);
        } else if (init) ok = 0;
        sleep(2);
        int stopped = !kill(proxy,SIGTERM) && waitpid(proxy,&status,0) == proxy;
        // CP3A logs this exact message only on the SIGTERM path. Its
        // interrupted read returns -1, mapped to _exit(1) at 0xe394.
        char token[48] = {0};
        ssize_t n = recv(ev[0],token,sizeof(token)-1,MSG_DONTWAIT);
        int interrupted = n == sizeof("loop_status=-1")-1 && !strcmp(token,"loop_status=-1");
        printf("shutdown_interrupted=%d\n",interrupted);
        ok = ok && stopped && WIFEXITED(status) &&
            (WEXITSTATUS(status) == 0 || (WEXITSTATUS(status) == 1 && interrupted));
    } else ok = 0;
    printf("proxy_status=%d\n",status);
    close(ev[0]);
    void *err;
    if (pthread_join(thread,&err) || err) ok = 0;
    sync();
    if (umount(MNT)) fail("unmount persist");
    if (!ok) return 4;
    puts(init ? "HAL_INIT_OK" : version ? "VERSION_QUERY_OK" : app ? "APP_OK" : "STORAGE_OK");
    return 0;
}
