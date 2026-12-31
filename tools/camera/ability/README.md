# Pixel 7 相机静态能力转换探针

这个独立进程验证 OHOS VDI 的 `GetCameraAbility(const std::string &, std::vector<uint8_t> &)` 所用的相机元数据格式。输入来自 CP2A HWL 的真实前后摄静态能力记录。探针不接管服务、不打开摄像头、不配置流，也不采集图像。

## 复测

在仓库根目录执行。两份私有记录分别来自一次只查询静态能力的运行和一次还创建、释放空闲会话的运行。缺少记录时测试会跳过相应项。可用 `HWL_LOG` 和 `HWL_SESSION_LOG` 指定同一机型和版本的对应记录。

```sh
python3 -B tools/camera/ability/test_extract.py
bash tools/camera/ability/build.sh out/trio2/jan13.log out/trio2/ability
```

构建需要 OHOS SDK 23、e2fsprogs 的 debugfs 和匹配的本地 system.img。默认路径见 `build.sh`，可用 `OHOS_NATIVE_HOME`、`DEBUGFS`、`SYSTEM_IMG` 覆盖。构建脚本只临时提取并校验链接所需的系统库，生成 `ability-probe` 和 `ability.txt`。后者只保留整数形式的静态能力字段。

已连接且允许执行临时探针的 Pixel 7 可用下列命令重新构建并验证。将 `serial` 设为 HDC 的 USB 设备序列号。

```sh
bash tools/camera/ability/run.sh "$serial" out/trio2/jan16.log out/trio2/ability-session
```

脚本校验机型、内核及两份系统库的 SHA-256。在手机私有临时目录运行 `./ability-probe ability.txt`，核对启动 ID 后清理临时文件。结果保存在本机工作目录的 `ability.log`。

## ABI 和输入边界

- `extract.py` 复用 `tools/camera/hwl.py` 的 `check_metadata`，要求一轮成功的 HWL 枚举、ID 0 和 1 的完整静态记录、不同朝向、唯一输出配置、设备释放及进程成功退出。只要出现会话记录，两颗摄像头都必须完成会话创建和释放。
- OHOS `drivers/interface/camera/metadata` 在这版系统中对应 `/system/lib64/chipset-sdk/libmetadata.z.so`。其 C++ 运行库为 `/system/lib64/chipset-sdk-sp/libc++.so`，ABI 命名空间为 `__h`。SDK 23 默认使用 `__n1`，因此只对这个可执行文件选择系统 ABI 并直接链接锁定版本的库。
- 参照 `metadata_utils.cpp`，用三个 uint32_t 表示零条目、条目容量和数据容量，通过 `ConvertVecToMetadata` 让系统库创建并拥有对象。按标签名核对编号后调用 `AddCameraMetadataItem`，再由 `ConvertMetadataToVec` 生成 VDI 返回向量。解码后用 `FindCameraMetadataItem` 逐项比较标签、类型、长度和数据，重新编码后要求字节完全相同。

| OHOS 能力 | 输入与转换 |
| --- | --- |
| cameraPosition | 前置 0、后置 1 |
| sensorOrientation | 传感器方向角原值 |
| activeArraySize | Android 左、上、宽、高转换为左、上、右、下 |
| streamAvailableConfigurations | 仅保留有直接对应关系的输出，按格式、宽、高组成三元组 |
| streamAvailableFormats | 对映射后的格式按首次出现顺序去重 |

当前转换 PRIVATE 34 → IMPLEMENTATION_DEFINED 4096、YUV_420_888 35 → YCBCR_420_888 2、YCBCR_P010 54 → YCBCR_P010 6。跳过 RAW、BLOB 和其他未映射格式。静态记录无法确认 DNG、JPEG 编码能力或 NV21 的实际内存布局。

## 真机结果

`out/trio2/ability/ability.log` 对应 `jan13.log`。两份输入 `jan13.log` 和 `jan16.log` 经解析后的静态字段一致。

| ID | 方向 | 有效阵列 | HWL 输出配置 | 保留配置 | 向量长度 |
| --- | --- | --- | ---: | ---: | ---: |
| 0 后置 | 90° | 4080 × 3072 | 134 | 96 | 1277 字节 |
| 1 前置 | 270° | 3440 × 2448 | 110 | 81 | 1097 字节 |

两颗摄像头各有 5 项标签、3 种格式。验收要求 `ABILITY_ROUNDTRIP_OK cameras=2` 和 `EXIT_OK`。本次验证只覆盖静态能力的转换与往返一致性。VDI 注册、实际开流、帧交付及应用预览仍需独立验证。
