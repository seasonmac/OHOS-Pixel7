// Sample only the RenderService render thread, without stacks or kernel addresses.
#define _GNU_SOURCE
#include <inttypes.h>
#include <asm/perf_regs.h>
#include <linux/perf_event.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

typedef struct {
    uint64_t lo, hi, off;
    char name[128];
} Library;
static Library libs[1024];
static unsigned count;

static void location(uint64_t ip)
{
    for (unsigned i = 0; i < count; ++i) {
        Library *lib = &libs[i];
        if (lib->lo <= ip && ip < lib->hi) {
            printf(" %s %" PRIx64, lib->name, ip-lib->lo+lib->off);
            return;
        }
    }
    printf(" unknown 0");
}

int main(int argc, char **argv)
{
    if (argc != 3) return 1;
    int pid = atoi(argv[1]), tid = atoi(argv[2]);
    char path[256], line[1024];
    snprintf(path, sizeof(path), "/proc/%d/task/%d/comm", pid, tid);
    FILE *f = fopen(path, "r");
    if (!f || !fgets(line, sizeof(line), f) || strcmp(line, "RSUniRenderThre\n")) return 2;
    fclose(f);
    snprintf(path, sizeof(path), "/proc/%d/maps", pid);
    f = fopen(path, "r");
    if (!f) return 3;
    while (fgets(line, sizeof(line), f)) {
        if (count == 1024) return 4;
        Library *l = &libs[count];
        if (sscanf(line, "%" SCNx64 "-%" SCNx64 " r-xp %" SCNx64, &l->lo, &l->hi, &l->off) != 3)
            continue;
        char *base = strrchr(line, '/');
        if (!base || sscanf(base+1, "%127[A-Za-z0-9_.+-]", l->name) != 1) continue;
        ++count;
    }
    fclose(f);
    struct perf_event_attr attr = {
        .size = sizeof(attr), .type = PERF_TYPE_SOFTWARE, .config = PERF_COUNT_SW_TASK_CLOCK,
        .sample_period = 1000000, .sample_type = PERF_SAMPLE_IP | PERF_SAMPLE_TIME | PERF_SAMPLE_REGS_USER,
        .sample_regs_user = 1ULL << PERF_REG_ARM64_LR,
        .disabled = 1, .exclude_kernel = 1, .exclude_hv = 1,
        .use_clockid = 1, .clockid = CLOCK_MONOTONIC
    };
    int fd = syscall(SYS_perf_event_open, &attr, tid, -1, -1, PERF_FLAG_FD_CLOEXEC);
    if (fd < 0) { perror("render sampler"); return 5; }
    size_t page = sysconf(_SC_PAGESIZE), capacity = 128 * page;
    struct perf_event_mmap_page *meta = mmap(NULL, capacity+page, PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0);
    if (meta == MAP_FAILED || meta->data_offset != page || meta->data_size != capacity) return 6;
    if (ioctl(fd, PERF_EVENT_IOC_ENABLE, 0)) return 7;
    if (sleep(9) || ioctl(fd, PERF_EVENT_IOC_DISABLE, 0)) return 8;
    uint64_t head = __atomic_load_n(&meta->data_head, __ATOMIC_ACQUIRE);
    if (!head || head > capacity) return 9;
    printf("RPROFILE %d %d\n", pid, tid);
    for (uint64_t at = 0; at < head;) {
        struct Record { struct perf_event_header h; uint64_t ip, ns, abi, lr; };
        struct Record *r = (void *)((char *)meta + page + at);
        if (head-at < sizeof(*r) || r->h.type != PERF_RECORD_SAMPLE || r->h.size != sizeof(*r) ||
            (r->h.misc & PERF_RECORD_MISC_CPUMODE_MASK) != PERF_RECORD_MISC_USER) return 10;
        if (r->abi != PERF_SAMPLE_REGS_ABI_64) return 11;
        printf("RPC %" PRIu64, r->ns / 1000);
        location(r->ip);
        location(r->lr);
        putchar('\n');
        at += r->h.size;
    }
    munmap(meta, capacity+page);
    close(fd);
    puts("RPROFILE_END");
    return 0;
}
