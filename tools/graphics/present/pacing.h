// One render thread per surface. Serialize callbacks with teardown, so a late
// notification cannot post to the next surface's semaphore.
static pthread_mutex_t callbackLock = PTHREAD_MUTEX_INITIALIZER;
static uintptr_t generation;
static bool armed;
enum PaceMode { NORMAL, NEXT_TICK, ACQUIRE_FIRST };
static enum PaceMode pacing;
static struct Timing {
  uint64_t begin, ticked, acquired, submitted, returned, acquireUs;
} timings[480];

static void paceSignal(long long stamp, void *data) {
  (void)stamp;
  pthread_mutex_lock(&callbackLock);
  if (armed && (uintptr_t)data == generation) {
    armed = false;
    sem_post(&tick);
  }
  pthread_mutex_unlock(&callbackLock);
}

static int requestTick(OH_NativeVSync *vs) {
  pthread_mutex_lock(&callbackLock);
  uintptr_t id = ++generation;
  armed = true;
  pthread_mutex_unlock(&callbackLock);
  return OH_NativeVSync_RequestFrame(vs, paceSignal, (void *)id);
}

static void retireTick(void) {
  pthread_mutex_lock(&callbackLock);
  armed = false;
  pthread_mutex_unlock(&callbackLock);
}

static void reportTiming(void) {
  OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevPace", "window=%{public}llu,%{public}llu",
               (unsigned long long)timings[120].returned, (unsigned long long)timings[359].returned);
  // Only emit after the run. For each paced interval, include the previous
  // frame's post-present fence wait and loop bookkeeping as the first stage.
  for (unsigned j = 120; j < 360; j += 10) {
    char line[640];
    size_t offset = 0;
    for (unsigned k = j; k < j + 10; ++k) {
      struct Timing t = timings[k];
      int n = snprintf(line + offset, sizeof(line) - offset, " %llu,%llu,%llu,%llu,%llu",
          (unsigned long long)(t.begin - timings[k-1].returned),
          (unsigned long long)(t.acquired - t.begin - t.acquireUs),
          (unsigned long long)(t.acquireUs),
          (unsigned long long)(t.submitted - t.acquired),
          (unsigned long long)(t.returned - t.submitted));
      if (n < 0 || (size_t)n >= sizeof(line) - offset)
        return;
      offset += n;
    }
    OH_LOG_Print(LOG_APP, LOG_INFO, 0x1200, "DevPace", "early=%{public}d start=%{public}u%{public}s",
                 (int)pacing, j, line);
  }
}
