# OHOS-Pixel7

[开发机验证矩阵](docs/development-device.md) · [当前真机状态与移植待办](docs/port-status.md) · [P0 源码构建与整包检查](docs/p0-source.md)

Google Pixel 7（panther）的 OpenHarmony 7.0 移植仓库。默认完整构建使用真机对应的 6.1.162 内核和经过校验的本地系统基线。整包仅供开发验证，未通过整机启动验收。以本页为准，[旧复现记录](docs/reproduction.md) 中的 Kleaf 开发包流程已停用。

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

默认执行 `./build.sh` 或 `./build.sh --all`。需要 Python 3.11+、OpenSSL、lz4、e2fsprogs，以及符合 [哈希清单](baselines/phone162.sha256) 的私有输入。默认输入目录为 `.build/inputs/phone162`。仅在准备好源码、工具链和隔离树的 Linux 构建机上编译内核。Mac 可以复用同一次编译导出的 artifacts 目录，签名私钥始终留在服务器。

```bash
# Linux 编译 6.1.162 内核、签名模块并打包
JOBS=24 ./build.sh --all --build-id phone001 --inputs /private/path/inputs
# 分机操作时，先在 Linux 单独执行 JOBS=24 scripts/build-panther-kernel.sh
# 再在有私有输入的机器上指定该次输出目录
./build.sh --all --build-id phone002 --inputs /private/path/inputs --kernel-artifacts /private/path/artifacts
```

[完整构建说明](docs/phone162.md) 列出了输入、校验范围和限制。独立 OHOS 编译仍可用 `./build.sh --build-id ohos001` 或 `./build.sh --gn-only --build-id gn001`。独立编译不改变已验收的私有基线。

独立 OHOS 构建日志在 out/构建号/openharmony/build.log。开发镜像启用了 root HDC，使用未签名的调试 vbmeta，不适合作为生产固件。历史文档中的恢复包仅适用于当时的设备，参见 [刷机前检查](docs/flash-gate.md) 和 [恢复说明](docs/restore-stock.md)。

## 离线测试

```bash
set -e
for t in tests/test-{all,entry,workspace,build-kernel,build-ohos,stage-ohos,collect-boot}.sh; do bash "$t"; done
python3 -m unittest discover -s tests
bash tests/collect-boot/run-mock-tests.sh
```

工作区测试使用小型模拟源码。test_pack_bundle.sh 另需历史镜像快照，test-boot-probe.sh 另需编译好的 ARM64 探针。模拟测试无法证明真机启动成功。
