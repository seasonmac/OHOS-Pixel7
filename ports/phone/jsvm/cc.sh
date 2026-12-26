N=/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/native
"$N/llvm/bin/clang++" --target=aarch64-linux-ohos --sysroot="$N/sysroot" -std=c++17 -static-libstdc++ -O2 probe.cpp -ljsvm -o probe
