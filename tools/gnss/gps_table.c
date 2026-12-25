// CP2A Bionic helper. Inspect the private implementation table only.
// The public proxy registers message handlers and must NOT be called here.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    size_t size;
    uintptr_t slots[13];
} Table;
_Static_assert(sizeof(Table) == 112, "requires a 64-bit caller");

// Only valid for the exact CP2A library pinned by gps-table.sh.
static int inspect(const Table *table, uintptr_t base)
{
    static const uintptr_t offsets[] = {
        0x28ccc, 0x28d54, 0x28d94, 0x29088, 0x29284, 0x29528, 0x297d8,
        0x29ac8, 0x29ae8, 0x29c90, 0x29f2c, 0x2a254, 0x2a4b8
    };
    if (!table || table->size != sizeof(Table)) return 14;
    for (size_t i = 0; i < 13; i++) {
        if (table->slots[i] != base + offsets[i]) {
            fprintf(stderr, "unexpected_slot=%zu\n", i);
            return 15;
        }
    }
    puts("gps_table_bytes=112 slots=13 init_called=0 start_called=0");
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 2 || argv[1][0] != '/') return 2;
    void *lib = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!lib) {
        fprintf(stderr, "gps_dlopen=%s\n", dlerror());
        return 10;
    }
    void *getter = dlsym(lib, "gps_get_hardware_interface");
    Dl_info info;
    if (!getter || !dladdr(getter, &info)) return 11;
    uintptr_t base = (uintptr_t)info.dli_fbase;
    if ((uintptr_t)getter != base + 0x289e8 ||
        (uintptr_t)dlsym(lib, "HMI") != base + 0x40010 ||
        (uintptr_t)dlsym(lib, "gps_proxy_get_gps_interface") != base + 0x20c40) return 12;
    const Table *table = ((const Table *(*)(void))getter)();
    if ((uintptr_t)table != base + 0x3cca8) return 13;
    return inspect(table, base);
}
