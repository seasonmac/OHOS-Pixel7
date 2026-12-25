// The pinned system libraries export libc++ __h, not the SDK default __n1.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
