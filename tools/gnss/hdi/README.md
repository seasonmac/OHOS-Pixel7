# GNSS HDI 2.0 服务探针

在仓库根目录执行。构建和解析测试均可离线运行。

```sh
bash tools/gnss/hdi/build.sh out/trio2/hdi-check
python3 -B tools/gnss/hdi/test_hdi.py
```

构建依赖本机 SDK 23、debugfs、匹配的 system.img、OHOS 生成的 IGnssInterface 头文件和 location_vendor_lib.h。可通过 OHOS_NATIVE_HOME、DEBUGFS、SYSTEM_IMG、GNSS_OHOS_HEADERS、GNSS_VENDOR_HEADER 指定。system.sha256 固定链接时和真机使用的库版本，系统 libc++ 命名空间为 __h。

获准临时运行探针后，将 serial 设为 USB 设备序列号。脚本会先重新构建、核对版本和摘要，仅传输可执行文件及候选适配库。退出时清理临时目录。

```sh
bash tools/gnss/hdi/run.sh "$serial" out/trio2/hdi-check
```

两个进程的验证范围不同。

- remote 在系统默认环境下使用 IServiceManager 查询服务列表和接口描述符，通过 IGnssInterface::Get 查找 gnss_interface_service。只有实际取得远端代理并通过描述符和 GetVersion 2.0 验证才算成功。默认不向远端发送配置。追加 `--config` 后，脚本先核对已安装的适配库摘要，再调用远端 SetGnssConfigPara 选择独立模式，不请求位置。
- local 从真实厂商 DSO 调用 GnssInterfaceImplGetInstance，验证本地接口描述符和版本。校验相同 DSO 的厂商加载器返回临时适配库的同一张 96 字节表后，才调用本地 SetGnssConfigPara 检查独立模式配置通路。当前 OHOS 实现传递 gnssMode，未复制 minInterval，无法据此证明任意采样间隔可配置。

脚本不注册服务或回调，不调用启停、缓存、位置或测量接口，也不启动 Bionic 子进程。若远端和本地均通过，返回 0。若列表查询成功且未列出目标、接口描述符未找到目标、代理为空而本地通过，返回 11。其余失败看 hdi.log 中的返回码，不能以私有实例替代远端服务结论。

## 刷写前真机记录

`out/trio2/hdi-check/hdi.log` 中两种列表查询均成功，listed 和 described 都为 0，远端返回 11。本地接口报告 2.0，96 字节适配表一致，local_config_rc 为 0。后续仍需将 GNSS 驱动服务纳入 HDF 宿主和服务注册，复测时以真实远端接口版本通过为准。

## 离线生成 location_host 注册配置

基于 fth-pps01 镜像和同一源码树的 `drivers/interface/tools/hc-gen`。下列命令只离线编译主机工具、读取镜像并输出配置，不修改镜像、不重启设备。最后一个目录应为空或尚未建立。

```sh
mkdir -p out/trio2/gnss-hdi
bash tools/gnss/hdi/build-hc-gen.sh out/trio2/reference/drivers/interface/tools/hc-gen out/trio2/gnss-hdi/hc-gen
python3 -B tools/gnss/hdi/configure.py out/trio2/gnss-hdi/hc-gen out/cp2a/fth-pps01/vendor.img out/trio2/gnss-config
```

macOS 的 libc++ 对普通文件调用 readsome 可能直接返回 0。构建脚本在临时目录将词法分析器的此处读取替换成 read 和 gcount，保留原始工具源码。生成器核对 HCB、init 配置、GNSS HDI driver、stub 和接口库摘要。要求原始 HCB 经反编译、重编译后逐字节一致。追加后校验除三处容器长度外的旧记录未改动，并通过 hc-gen -s 核实全部主机命令行。

新宿主使用镜像已有的 location_host 账号和组（1022），不添加能力或设备权限。宿主 ID 为 10，只注册 gnss_interface_service。参考 tablet_core_system 的 GNSS 节点，将 preload 从 2 改为 0，目的在于启动后能直接查询已注册服务。现有驱动的 Bind 只创建 HDI 对象和 stub，Init 返回成功，不触发定位。这里没有注册辅助定位或地理围栏。

| 配置目标 | SHA-256 |
| --- | --- |
| /vendor/etc/hdfconfig/hdf_default.hcb | 0ea4c5c955f364edfd28bf7c5ae622cbdb81fbd50a902ffb4d8214f74f6c2a99 |
| /vendor/etc/init/hdf_devhost.cfg | 64c4b13623bb2eb83b1f227fcaf704b59e20c3fa6ff32d8ec0a97962aae98814 |

镜像集成时另需将 build.sh 的正式 vendorGnssAdapter.so 放入 /vendor/lib64。上述两份配置仅解决 HDF 宿主和服务发现。未部署 gps-client、lhd、gpsd 及其依赖时，不能把接口版本查询通过视为接收机可用。

## 基于 rcp01 的三文件增量镜像

当前设备基线已包含 JSVM 与 RCP。原始 `../out/rcp01/image.log` 最后一行记录对应 super 和 system 摘要。工具固定此基线及 LP 元数据，保留源文件，要求输出目录不存在。未包含刷写操作。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 -B tools/gnss/hdi/test_image.py
python3 -B tools/gnss/hdi/image.py ../out/rcp01/candidate ../out/jsvm01/rollback/lp.bin \
    out/trio2/hdi-check/vendorGnssAdapter.so out/trio2/gnss-config out/trio2/gnss01
```

输入适配库必须为当前 build.sh 构建的正式版本。只添加 /vendor/lib64/vendorGnssAdapter.so 并替换上述两份配置。工具核对 vendor 文件树的路径、类型、文件摘要、符号链接、权限、属主和安全标签，执行 e2fsck，并回读稀疏 super 的四个逻辑分区。输出目录包含 SHA256SUMS 和 gnss.json。ext4 文件写入时间等元数据可能导致不同批次镜像摘要变化，使用本次产物自己的清单核对。
