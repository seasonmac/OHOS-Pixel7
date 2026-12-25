// Private init namespace only: there is no Android service manager. Do not
// return a dummy object, successful transaction, or invented service state.
#include <errno.h>
#include <stdbool.h>
#include <unistd.h>

static void absent(void)
{
    if (!access("/dev/binder", F_OK) || errno != ENOENT ||
        !access("/dev/vndbinder", F_OK) || errno != ENOENT) _exit(120);
    errno = ENODEV;
}

void *AServiceManager_getService(const char *name)
{
    (void)name;
    absent();
    return NULL;
}
void *AServiceManager_waitForService(const char *name)
{
    return AServiceManager_getService(name);
}
bool AServiceManager_isDeclared(const char *name)
{
    (void)name;
    absent();
    return false;
}
