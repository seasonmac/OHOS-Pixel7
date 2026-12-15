# OHOS-Pixel7

Google Pixel 7（panther）的 OpenHarmony 7.0 移植仓库。当前开发分支为 `develop`，启动、存储和 USB 调试仍在修复中。仓库提供源码补丁、板级配置、构建和封装工具。尚未验证新克隆能产出整套可刷写镜像。请勿直接刷入日用设备。

## 准备工作区

在 Linux x86_64 上准备 Git、Bash 4+、Python 3、rsync、flock、GNU coreutils 和 OpenHarmony 标准系统构建依赖。使用 repo 同步 OpenHarmony-7.0-Release，完成预编译工具下载。构建会严格比对 [锁定清单](baselines/openharmony.xml)，分支最新提交可能与清单不同。保留完整的 .repo 目录，使用独立、干净的源码树，避免外部工作树链接。工作路径请勿包含空格。

```text
workspace/
├── openharmony-7.0/       # 包含 .repo/ 和 build.sh
└── OHOS-Pixel7/
    ├── device/board/      # Google panther 板级 GN 和启动配置
    ├── overlay/           # vendor 产品定义和 products_ext 白名单
    ├── patches/           # series 每行给出目标项目和补丁文件
    ├── baselines/         # 源码版本与模块校验清单
    ├── scripts/           # 构建、封装、校验和采集
    ├── docs/              # 移植记录与分区说明
    ├── probe/             # 早期启动诊断
    ├── performance/       # 独立性能实验，默认不应用
    ├── tests/
    └── build.sh
```

在 workspace 下执行

```bash
git clone -b develop https://github.com/seasonmac/OHOS-Pixel7.git
cd OHOS-Pixel7
./build.sh --help
```

## 编译 panther

目前仅下载两个源码仓库还缺少以下本地输入。请自行从有权使用的构建产物、设备固件和 Linux 软件包中准备，仓库不分发这些二进制文件。

- `PANTHER_MODULES` 指向平铺的 24 个启动模块所在目录。文件名及 SHA-256 见 [modules.sha256](baselines/modules.sha256)。其中 vh_sched、pixel_metrics 和 sched_tp 来自 pantah-stock-03 内核构建，其余 21 个来自原移植工作区的配套模块。不能用整个 dist 直接替代。当前尚无从原厂包自动提取全部匹配模块的脚本。
- `LIBTINFO5` 指向 x86_64 的 libtinfo.so.5 实体文件。也可分别放在仓库内的 `.build/inputs/modules/` 和 `.build/inputs/libtinfo.so.5`。

```bash
export PANTHER_MODULES=/absolute/path/to/modules
export LIBTINFO5=/absolute/path/to/libtinfo.so.5
./build.sh --gn-only --build-id gn-001
./build.sh --build-id images-001
```

首次执行用 rsync 将同级源码复制到 `.build/openharmony/`，跳过顶层 out，请预留一份源码和构建输出的空间。可用 `--source DIR` 指定源目录。补丁和设备配置只写入副本。后续复用副本，不自动同步源目录变化。更新源码或补丁后，先移走旧副本再构建。每次使用新构建号，省略时自动生成。

日志和镜像列表位于 `out/<构建号>/openharmony/`，列表内路径相对隔离副本。GN 检查只生成构建配置。完整构建调用上游 images 目标，常见产物目录为 `.build/openharmony/out/panther/packages/phone/images/`。

## 内核和封装

内核需单独准备与 [pantah-kernel.xml](baselines/pantah-kernel.xml) 对应的干净源码和 Kleaf 环境，放在 `.build/pantah-stock/`。

```bash
scripts/build-kernel.sh --source .build/pantah-stock --mode stock --build-id kernel-001
```

封装需额外准备同一版本的内核 dist、工具、校验记录和分区布局。按 [布局说明](docs/layout-panther.md) 检查输入，使用 scripts/pack-images.sh、scripts/assemble-super.sh 和 scripts/check-bundle.py。历史布局含特定构建号和槽位，需重新核实。根入口不会执行封装或刷机。历史文档中的实机记录和恢复包仅适用于当时的设备，操作前阅读 [刷机前检查](docs/flash-gate.md) 和 [恢复说明](docs/restore-stock.md)，提前备份数据。

## 离线测试

```bash
set -e
for t in tests/test-{entry,workspace,build-kernel,build-ohos,stage-ohos,collect-boot}.sh; do bash "$t"; done
python3 -m unittest discover -s tests
bash tests/collect-boot/run-mock-tests.sh
```

工作区测试使用小型模拟源码。test_pack_bundle.sh 另需历史镜像快照，test-boot-probe.sh 另需编译好的 ARM64 探针。模拟测试无法证明真机启动成功。
