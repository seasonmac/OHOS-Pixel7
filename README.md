# OHOS-Pixel7

Google Pixel 7（panther）的 OpenHarmony 7.0 移植仓库。本分支提供可离线校验的开发镜像构建流程。完整封装使用 Pantah 6.1.124。当前真机使用 6.1.162、定制早期启动环境和额外系统服务。**不要把本分支的开发镜像直接刷到手机。** 两套内核的使用范围和已验证项目见 [复现记录](docs/reproduction.md)。

## 准备工作区

在 Linux x86_64 上安装 OpenHarmony 7.0 标准系统构建依赖、Git、Git LFS、repo、Bash 4.4+、Python 3.11+、GNU coreutils、rsync、flock、curl、dpkg-deb、lz4、patch、e2fsprogs、JDK 和内核编译依赖。目录路径不要包含空格。请为完整源码、隔离副本、内核和镜像预留数百 GB 空间。网络需要能访问 GitCode、Gitee、GitHub、Google Android 源码站和 Ubuntu 镜像站。

```text
workspace/
├── openharmony-7.0/       # repo 源码和预编译工具
└── OHOS-Pixel7/
    ├── device/board/      # panther 板级 GN 和启动配置
    ├── overlay/           # vendor 产品定义和产品白名单
    ├── patches/           # series 按顺序记录目标项目和补丁
    ├── baselines/         # 版本和模块哈希
    ├── kernel/            # 真机 6.1.162 的配置和适配
    ├── layouts/           # 分区布局模板
    ├── scripts/           # 同步、构建、封装、校验和采集
    ├── docs/              # 移植记录和分区说明
    ├── probe/             # 早期启动诊断
    ├── performance/       # 性能实验，默认不应用
    ├── tests/
    └── build.sh
```

```bash
git clone -b codex/reproducible-build https://github.com/seasonmac/OHOS-Pixel7.git
cd OHOS-Pixel7
# 仅在同级目录还没有源码时执行
./scripts/sync-ohos.sh
```

同步脚本会下载大量源码和预编译工具。已有源码需与 [固定清单](baselines/openharmony.xml) 相符并完成 LFS 和预编译工具下载。请使用干净源码。脚本不会自动回退已有项目。更新上游版本后移走旧的 .build/openharmony 再构建。

## 构建开发镜像

完整镜像还需要准备 [Panther USF 私有运行时和传感器配置](scripts/panther-usf/README.md)，包括匹配的 AoC 固件和本地编译的桥接程序。

还需一份有权使用的 Pixel 7 原厂输入。请按 [设备基线](docs/device-baseline.md) 获取 panther CP3A.261005.002.A1 原厂 ZIP，或从中提取 vendor_kernel_boot.img。不要混用其他机型或固件版本。仓库不分发 Google 固件。

```bash
export PANTHER_BOOT_INPUT=/absolute/path/to/vendor_kernel_boot.img
./build.sh --all --build-id dev001
# 无参数 ./build.sh 也会运行完整流程并生成构建号
```

1. scripts/fetch-deps.sh 根据 [内核清单](baselines/pantah-kernel.xml) 同步独立 Kleaf 工程，校验编译所需的 Ubuntu 软件包并在本地解包。另下载校验 Taihe 的三个 Python 包，供 uv 在编译时离线使用。已有 x86_64 libtinfo.so.5 可设置 LIBTINFO5 指向文件。
2. 编译 GS201 6.1.124 内核和驱动。由原厂输入和此次 dist 合并提取 [24 个启动模块](baselines/modules.sha256)。也可设置 PANTHER_MODULES 指向包含已校验模块的目录。
3. 首次将同级源码复制到 .build/openharmony，跳过顶层 out。补丁、产品和设备配置只写入隔离副本。后续复用该副本，不会自动同步外部修改。
4. 构建 OHOS images，重新计算系统和内核产物哈希。用 lpmake 生成 super.img，读取实际分区位置写入 boot 启动参数。
5. 校验哈希、分区容量、模块、板级文件、hdcd 和 super 四个逻辑分区。通过后发布到 `out/dev001/images/`。脚本不执行刷机。

```bash
# 复用已成功的同一版内核，OHOS 使用新构建号
./build.sh --all --build-id dev002 --kernel-id dev001
# 仅检查 GN 或构建 OHOS，需要先准备好模块及宿主库
./build.sh --gn-only --build-id gn001
./build.sh --build-id ohos001
# 对最近一次 OHOS 输出重新封装，镜像变化会触发哈希校验失败
scripts/package-panther.sh ohos001 dev001
```

构建日志在 out/构建号/openharmony/build.log。开发镜像启用了 root HDC，使用未签名的调试 vbmeta，不适合作为生产固件。历史文档中的恢复包仅适用于当时的设备，参见 [刷机前检查](docs/flash-gate.md) 和 [恢复说明](docs/restore-stock.md)。

## 离线测试

```bash
set -e
for t in tests/test-{all,entry,workspace,build-kernel,build-ohos,stage-ohos,collect-boot}.sh; do bash "$t"; done
python3 -m unittest discover -s tests
bash tests/collect-boot/run-mock-tests.sh
```

工作区测试使用小型模拟源码。test_pack_bundle.sh 另需历史镜像快照，test-boot-probe.sh 另需编译好的 ARM64 探针。模拟测试无法证明真机启动成功。
