// Only for the numbered IJK test. No buffer contents, addresses or inode
// numbers leave the process. Each namespace gets opaque per-run ordinals.
#include <pthread.h>
#include <string.h>
#include <sys/stat.h>

static int token(unsigned long long *keys, unsigned long long value) {
    if (!value) return 0;
    for (int i = 0; i < 64; ++i) {
        if (!keys[i]) keys[i] = value;
        if (keys[i] == value) return i+1;
    }
    return 0;
}

static int buffer_slot(int fd) {
    static unsigned long long keys[64];
    struct stat st;
    return fstat(fd, &st) ? 0 : token(keys, st.st_ino);
}

static void *panel_events(void *unused) {
    (void)unused;
    unsigned long long keys[64] = {0};
    long long start = now(), last = start;
    for (int i=0; i<80; ++i) {
        usleep(300000);
        FILE *file = fopen("/sys/kernel/debug/dri/0/crtc-0/event", "r");
        if (!file) return NULL;
        char line[512];
        long long through = last;
        while (fgets(line, sizeof(line), file)) {
            long long seconds;
            int us, off = 0, slot = 0;
            char kind[40];
            if (sscanf(line,"< %lld.%d> %39s%n",&seconds,&us,kind,&off)!=3) continue;
            long long t = seconds*1000000LL+us;
            if (t <= last) continue;
            if (!strcmp(kind,"PREPARE_FB")) {
                unsigned long long key;
                if (sscanf(line+off," CH0: %llx",&key)!=1) continue;
                slot = token(keys,key);
            } else if (strcmp(kind,"ATOMIC_COMMIT") && strcmp(kind,"DECON_FRAMESTART") &&
                       strcmp(kind,"DECON_FRAMEDONE") && strcmp(kind,"TE_INTERRUPT")) continue;
            if (t > through) through = t;
            printf("dpu %lld %s %d\n", t, kind, slot);
        }
        fclose(file);
        last = through;
        if (now()-start >= 16700000) {
            printf("panel_end %lld %lld\n", start, now());
            return NULL;
        }
    }
    return NULL;
}
