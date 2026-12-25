#!/bin/bash
set -euo pipefail
source "$(dirname "$0")/build-bind.sh"
ohos=${FP_OHOS_HEADERS:-out/p1-preset/live/ohos}
ipc="$ohos/foundation/communication/ipc/interfaces/innerkits/ipc_core/include"
test "$(shasum -a256 "$gen/v2_0/fingerprint_auth_interface_proxy.h" |cut -d' ' -f1)" = a7c1092dcf22647f0f19de96b9655e4a4a8f5a4ad6d14a63b5e1a95056978a8a
"${cxx[@]}" -DPANTHER_UID_HOST -DPANTHER_PAIR -isystem "$ipc" "$src/private_service.cpp" \
    "$work/link/libipc_single.z.so" "${base[@]}" \
    -Wl,-soname,libfingerprint_auth_interface_service_2.0.z.so -o "$work/panther-pair-host.so"
"${cxx[@]}" -DPANTHER_PAIR -isystem "$ipc" "$src/private_dispatch.cpp" "${libs[@]}" "${base[@]}" \
    -ldl -o "$work/panther-pair-dispatch.so"
"$sdk/llvm/bin/clang" "${common[@]}" "$src/binder_pair.c" -o "$work/fp-pair"
"$sdk/llvm/bin/clang++" "${common[@]}" "${flags[@]}" -std=c++17 -fno-rtti -fno-exceptions \
    -nostdlib++ -DOHOS_PLATFORM -D__OHOS_USER__ -D__OHOS_STANDARD_SYS__ -D__MUSL__ \
    -DHITRACE_LOG_ENABLED -isystem "$ipc" -isystem "$ohos/drivers/hdf_core/adapter/uhdf2/ipc/include" \
    "$src/pair_client.cpp" "$work/link/libfingerprint_auth_proxy_2.0.z.so" \
    "$work/link/libipc_single.z.so" "$work/link/libhdi.z.so" "${base[@]}" -o "$work/fp-client"
shasum -a256 "$work"/panther-pair*.so "$work/fp-pair" "$work/fp-client"
