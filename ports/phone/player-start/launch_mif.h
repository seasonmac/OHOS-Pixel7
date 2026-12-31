// Pixel 7 only. Runs serially on the appspawn parent event loop, never in a child.
#ifndef PANTHER_LAUNCH_MIF_H
#define PANTHER_LAUNCH_MIF_H

#ifndef MIF_DIR
#define MIF_DIR "/sys/class/devfreq/17000010.devfreq_mif/"
#define MIF_MARKER "/dev/.panther_launch_mif"
#endif

#define MIF_BASE 421000
#define MIF_LAUNCH 2288000
#define MIF_DURATION_MS 2500
#define MIF_DOUYIN_MS 5000

static bool g_launchMifActive;

static int LaunchMifRead(const char *path)
{
    char buffer[24] = {0};
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        return -1;
    }
    ssize_t n = read(fd, buffer, sizeof(buffer) - 1);
    close(fd);
    return n > 0 ? atoi(buffer) : -1;
}

static bool LaunchMifWrite(const char *value)
{
    int fd = open(MIF_DIR "min_freq", O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) {
        return false;
    }
    size_t len = strlen(value);
    ssize_t result = write(fd, value, len);
    close(fd);
    return result == (ssize_t)len;
}

// /dev is root-owned tmpfs. A restarted parent can recognize an interrupted vote.
// Never lower a different floor set by another client during the launch.
static void LaunchMifRecover(void)
{
    if (access(MIF_MARKER, F_OK) != 0) {
        return;
    }
    int current = LaunchMifRead(MIF_DIR "min_freq");
    if (current <= 0 || (current == MIF_LAUNCH && !LaunchMifWrite("421000\n"))) {
        APPSPAWN_LOGE("Panther launch MIF restore failed");
        return;
    }
    (void)unlink(MIF_MARKER);
    APPSPAWN_LOGI("Panther launch MIF release");
}

static void LaunchMifExpire(const TimerHandle timer, void *context)
{
    (void)timer;
    (void)context;
    g_launchMifActive = false;
    LaunchMifRecover();
}

static void LaunchMifTry(const char *bundle, const char *process)
{
    if (g_launchMifActive || bundle == NULL || process == NULL || strcmp(process, bundle) != 0) {
        return;
    }
    bool douyin = strcmp(bundle, "com.ss.hm.ugc.aweme") == 0;
    if (!douyin && strcmp(bundle, "com.qiyi.video.hmy") != 0 && strcmp(bundle, "com.youku.next") != 0) {
        return;
    }
    LaunchMifRecover();
    if (LaunchMifRead(MIF_DIR "min_freq") != MIF_BASE || LaunchMifRead(MIF_DIR "max_freq") < MIF_LAUNCH) {
        return;
    }
    LoopHandle loop = LE_GetDefaultLoop();
    TimerHandle timer = NULL;
    if (loop == NULL || LE_CreateTimer(loop, &timer, LaunchMifExpire, NULL) != 0) {
        return;
    }
    if (LE_StartTimer(loop, timer, douyin ? MIF_DOUYIN_MS : MIF_DURATION_MS, 1) != 0) {
        LE_StopTimer(loop, timer);
        return;
    }
    int fd = open(MIF_MARKER, O_WRONLY | O_CLOEXEC | O_CREAT | O_EXCL | O_NOFOLLOW, 0600);
    if (fd < 0) {
        LE_StopTimer(loop, timer);
        return;
    }
    close(fd);
    if (!LaunchMifWrite("2288000\n")) {
        LE_StopTimer(loop, timer);
        LaunchMifRecover();
        return;
    }
    g_launchMifActive = true;
    APPSPAWN_LOGI("Panther launch MIF start %{public}s", bundle);
}
#endif
