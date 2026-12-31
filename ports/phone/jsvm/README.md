# panther JSVM 增量构建

本目录是增量打包入口。适配 OpenHarmony 7.0 的现有 panther 编译树，保留基线的相机、显示、音视频和内核改动。未改动 GN 全量产品清单。工作目录放在仓库根下的 out/jsvm01 或同级新目录，复制本目录文件到工作目录后执行。不要在源码目录直接生成产物。

1. 在 Linux 服务器空工作目录运行 `bash build.sh`。OHOS_ROOT 指向已构建的 panther 源码根，默认使用 OHOS-Pixel7-repro/.build/openharmony。CMake 使用 arkcompiler/jsvm 源码、js_engine_url 附带的 LLVM 19 和 ARM64 V8。llhttp 与 zlib 静态库使用同一套 LLVM 编译，避免读取原树 LLVM 15 的 LTO 对象。检查 SHA256SUMS，只包含两项。上游环境脚本在 gen2/build 记录环境，本地保留该目录，勿分发。
2. 在服务器工作目录运行 `python3 caps.py`，使用同一产品的 SystemCapability.json 和 syscap_tool 生成 pcid.sc。校验仅新增一位，并为 syscap.json 添加 jsvm 组件。
3. 将 libjsvm.so、libv8_shared.so、SHA256SUMS、pcid.sc 和 syscap.json 复制到 Mac 工作目录，执行 `shasum -a 256 -c SHA256SUMS`。rollback 下需有当前设备核验的 lp.bin 与 system、vendor、system_dlkm、vendor_dlkm 四个原始 img。使用 Python 3.12，确保 PATH 含 e2fsprogs 的 sbin，执行 `python3 image.py`。脚本还向 /system/etc/param/syscap.para 增加一行 const.SystemCapability.ArkCompiler.JSVM=true，供 init 的 HasSystemCapability 查询。此脚本绑定本次原始基线，生成 rollback/super.img 和 jsvm-final/super.img。已有输出请用新工作目录。刷写独立执行，先核对槽位、分区、回退镜像和设备身份。
4. Mac 在同一工作目录运行 `bash cc.sh`、`bash symbols.sh` 和 `bash hap.sh`。普通应用包 org.panther.jsvmprobe 使用 SDK 测试签名，无请求权限，仅携带 libpantherjs.so。安装后启动 EntryAbility，查看 PantherJSVM 标签，应见 cap=true 和 probe=0。每轮创建并销毁三个虚拟机，脚本调用原生函数，结果均为 42。shell 探针直接执行 probe 和 `./symbols < wanted.txt`，不设置 LD_LIBRARY_PATH。应见 3 次 42 与 100/100 项命中系统 JSVM。测试后卸载测试包并清理临时探针。

本次的镜像与实测证据见工作区 out/jsvm01。跨版本移植应重新确认依赖与能力清单，不能把近似符号名称视作 ABI 等价。
