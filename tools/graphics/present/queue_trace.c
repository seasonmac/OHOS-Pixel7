// Stream HiTrace text through this filter on the device. Keep only the
// RenderService queue operations needed for a timing comparison.
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    uint64_t time, queue;
    unsigned seq;
    char op;
} Span;

typedef struct {
    int tid;
    unsigned depth;
    Span stack[256];
} Thread;

static Thread threads[256];
static unsigned count;

static Thread *find(int tid)
{
    for (unsigned i = 0; i < count; ++i)
        if (threads[i].tid == tid) return &threads[i];
    if (count == 256) exit(3);
    threads[count].tid = tid;
    return &threads[count++];
}

int main(int argc, char **argv)
{
    if (argc != 2 || atoi(argv[1]) <= 0) return 1;
    int rs = atoi(argv[1]);
    char *line = NULL;
    size_t capacity = 0;
    unsigned stored = 0, total = 0, closed = 0, pending = 0;
    while (getline(&line, &capacity, stdin) >= 0) {
        if (sscanf(line, "# entries-in-buffer/entries-written: %u/%u", &stored, &total) == 2) continue;
        char *mark = strstr(line, ": tracing_mark_write: ");
        char *dma = strstr(line, ": dma_fence_");
        if (!mark && dma) {
            *dma = 0;
            char *stamp = strrchr(line, ' ');
            uint64_t sec;
            unsigned micro, context, seqno;
            char driver[32], op[24];
            if (stamp && sscanf(stamp, " %" SCNu64 ".%6u", &sec, &micro) == 2 &&
                sscanf(dma + 2, "dma_fence_%23[a-z_]: driver=%31[a-zA-Z0-9_-] timeline=%*s context=%u seqno=%u",
                    op, driver, &context, &seqno) == 4 &&
                (!strcmp(op, "init") || !strcmp(op, "signaled") || !strcmp(op, "wait_start") ||
                 !strcmp(op, "wait_end"))) {
                printf("DMA %s %s %u %u %" PRIu64 "\n", op, driver, context, seqno, sec*1000000+micro);
            }
            continue;
        }
        if (!mark) continue;
        *mark = 0;
        char *time = strrchr(line, ' ');
        char *dash = strrchr(line, '-');
        // Older trace output has "(-------)" instead of a tgid.
        char *group = strrchr(line, '(');
        if (group) {
            *group = 0;
            dash = strrchr(line, '-');
        }
        uint64_t seconds;
        unsigned us;
        if (!dash || !time || sscanf(time, " %" SCNu64 ".%6u", &seconds, &us) != 2) continue;
        char *event = mark + strlen(": tracing_mark_write: ");
        int pid, offset = 0;
        char type;
        if (sscanf(event, "%c|%d%n", &type, &pid, &offset) != 2 || pid != rs ||
            (type != 'B' && type != 'E')) continue;
        int tid = atoi(dash+1);
        if (tid <= 0) return 4;
        Thread *thread = find(tid);
        uint64_t now = seconds*1000000+us;
        if (type == 'E') {
            if (!thread->depth) continue;
            Span span = thread->stack[--thread->depth];
            if (!span.op) continue;
            printf("Q %c %" PRIu64 " %u %" PRIu64 " %" PRIu64 " %d\n",
                span.op, span.queue, span.seq, span.time, now, tid);
            ++closed;
            continue;
        }
        if (thread->depth == 256) return 5;
        Span *span = &thread->stack[thread->depth++];
        *span = (Span){.time = now};
        char *name = event + offset;
        unsigned acquired;
        if (sscanf(name, "|H:acquire buffer sequence: %u", &acquired) == 1) {
            for (unsigned i = thread->depth - 1; i > 0; --i) {
                Span *parent = &thread->stack[i-1];
                if (parent->op == 'A') {
                    parent->seq = acquired;
                    break;
                }
            }
        }
        char *queue = strstr(name, " queueId: ");
        if (!queue || sscanf(queue, " queueId: %" SCNu64, &span->queue) != 1) continue;
#define PREFIX(x) (!strncmp(name, "|H:" x " name: ", sizeof("|H:" x " name: ")-1))
        if (PREFIX("RequestBuffer")) span->op = 'R';
        if (PREFIX("AcquireBuffer")) span->op = 'A';
        char *seq = strstr(queue, " seq: ");
        if (PREFIX("ReleaseBuffer") && seq && sscanf(seq, " seq: %u", &span->seq) == 1) span->op = 'L';
        if (PREFIX("DropBuffer") && seq && sscanf(seq, " seq: %u", &span->seq) == 1) span->op = 'D';
        seq = strstr(queue, " sequence: ");
        if (PREFIX("FlushBuffer") && seq && sscanf(seq, " sequence: %u", &span->seq) == 1) span->op = 'F';
    }
    free(line);
    for (unsigned i = 0; i < count; ++i)
        for (unsigned j = 0; j < threads[i].depth; ++j)
            pending += !!threads[i].stack[j].op;
    printf("QCOUNT %u %u %u %u\n", stored, total, closed, pending);
    return !closed || !total || stored != total || ferror(stdin);
}
