// Sample only this probe's factory thread. Do not expose absolute addresses.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <ucontext.h>
#include <unistd.h>

static pthread_t factory;
static uintptr_t lower, upper;
#ifdef HWL_CONFIGURE
static int crash_channel[2];
static pid_t owner;

static void *crash_report(void *unused)
{
    (void)unused;
    uintptr_t pc[48];
    if (read(crash_channel[0], pc, sizeof(pc)) == sizeof(pc)) {
        for (unsigned i = 0; i < 48; ++i) {
            uintptr_t addr = pc[i] & UINT64_C(0x0000ffffffffffff);
            Dl_info entry;
            if (!addr || !dladdr((void *)addr, &entry) || !entry.dli_fname) continue;
            const char *name = strrchr(entry.dli_fname, '/');
            dprintf(STDERR_FILENO, "hwl crash #%u %.96s+0x%lx\n", i,
                    name ? name + 1 : entry.dli_fname,
                    (unsigned long)(addr - (uintptr_t)entry.dli_fbase));
        }
    }
    _exit(139);
}
#endif
static int channel[2];

static void snapshot(int sig, siginfo_t *info, void *context)
{
    (void)sig;
    (void)info;
    int saved = errno;
    const mcontext_t *regs = &((ucontext_t *)context)->uc_mcontext;
    uintptr_t pc[48] = {regs->pc, regs->regs[30]};
    size_t n = 2;
    uintptr_t fp = regs->regs[29], low = regs->sp;
    // Only follow increasing frame records in this thread's own stack.
#ifdef HWL_CONFIGURE
    if (sig == SIGSEGV && gettid() != owner) fp = 0;
#endif
    while (fp >= lower && fp >= low && fp <= upper - 16 && !(fp & 15) && n < 48) {
        const uintptr_t *frame = (const uintptr_t *)fp;
        pc[n++] = frame[1];
        low = fp + 16;
        fp = frame[0];
    }
#ifdef HWL_CONFIGURE
    if (sig == SIGSEGV) {
        alarm(3);
        if (write(crash_channel[1], pc, sizeof(pc)) != sizeof(pc)) _exit(139);
        for (;;) pause();
    }
#endif
    (void)write(channel[1], pc, sizeof(pc));
    errno = saved;
}

static void *sample(void *unused)
{
    (void)unused;
    for (int round = 1; round <= 3; ++round) {
        sleep(round == 1 ? 2 : 5);
        uintptr_t pc[48];
        if (pthread_kill(factory, SIGURG) ||
            read(channel[0], pc, sizeof(pc)) != sizeof(pc)) break;
        for (unsigned i = 0; i < 48; i++) {
            // AArch64 return PCs may have PAC in their top bits.
            uintptr_t addr = pc[i] & UINT64_C(0x0000ffffffffffff);
            Dl_info entry;
            if (!addr || !dladdr((void *)addr, &entry) || !entry.dli_fname) continue;
            const char *name = strrchr(entry.dli_fname, '/');
            fprintf(stderr, "hwl stack %d #%u %s+0x%lx %.130s\n", round, i,
                    name ? name + 1 : entry.dli_fname,
                    (unsigned long)(addr - (uintptr_t)entry.dli_fbase),
                    entry.dli_sname ? entry.dli_sname : "");
        }
    }
    return NULL;
}

int collect_factory_stack(void)
{
    pthread_attr_t attr;
    factory = pthread_self();
    void *base;
    size_t size;
    if (pthread_getattr_np(factory, &attr) || pthread_attr_getstack(&attr, &base, &size)) return -1;
    pthread_attr_destroy(&attr);
    lower = (uintptr_t)base;
    upper = lower + size;
    return 0;
}

int start_factory_sampler(void)
{
    struct sigaction action = {.sa_sigaction = snapshot, .sa_flags = SA_SIGINFO | SA_RESTART};
    sigemptyset(&action.sa_mask);
    pthread_t worker;
#ifdef HWL_CONFIGURE
    owner = gettid();
    if (pipe(crash_channel) || pthread_create(&worker, NULL, crash_report, NULL) ||
        pthread_detach(worker) || sigaction(SIGSEGV, &action, NULL)) return -1;
#endif
    return pipe(channel) || sigaction(SIGURG, &action, NULL) ||
        pthread_create(&worker, NULL, sample, NULL) || pthread_detach(worker);
}
