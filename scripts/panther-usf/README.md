# Panther 的 USF 传感器接入

补丁 0051 在工程版本的 SensorService 中使用独立进程加载 Pixel 7 的 Android USF 客户端。传感器进程通过私有 SOCK_SEQPACKET 通道接收样本，使用硬件时间戳。0052 将两个 USF 字符设备分配给 sensor 组，其他用户没有读写权限。仅适用于本项目校验过的 panther 固件。此适配使用原厂私有 C++ ABI，更新固件后必须重新核对结构、接口和单位。

## 构建输入

历史 USF 单独构建在 .build/inputs/usf 下读取私有文件，也可用 PANTHER_USF_INPUT 指向绝对路径。按 baselines/panther-usf.sha256 准备已授权的设备和原厂文件。仓库不包含这些二进制文件。

- bin/panther_usf/linker64 来自匹配的 Android 运行时。panther_usf/ 下放置 libusf.so、libaoc.so、libevent.so 和所需的全部运行时依赖，目录结构见清单。
- firmware/aoc.bin 为已核对的 AoC 固件。panther_usf/registry 保留原厂 vendor/etc/sensors/registry 的目录结构和板型筛选规则。
- 使用 Android NDK 30.0.16248370，将工具链 bin 目录加入 PATH。设置 PANTHER_USF_INPUT 后在仓库根目录执行 bash scripts/panther-usf/compile.sh，生成 bridge 和 ready.reg，并比对所有输入哈希。
- 完整构建使用 [6.1.162 真机基线](../../docs/phone162.md)，从 vendor 读取已部署的 USF 文件。模块和原厂文件放在独立的构建目录，禁止提交。打包校验器从 vendor.img 回读每个文件，并检查 system.img 中的设备规则。

## 验证

开机后确认两个 /dev/acd-com.google.usf 节点（含 .non_wake_up）属于 root:sensor，权限为 0660。用 hidumper -s SensorService -a "-l" 核对枚举。用 OpenHarmony SDK 的 clang++ 和 base/sensors/sensor/interfaces/inner_api 头文件编译 verify-sensors.cpp，链接 libdl。通过已授权的测试环境运行，将输出保存到本机。HDC 直接运行可能返回 201。在工程机上可使用 verify-sensors --native-test 为专用测试进程 PantherSensorValidation 申请加速度和陀螺仪权限。测试工具不打包进镜像。测试时先静置手机。运行 python3 scripts/panther-usf/score.py 采样日志，检查样本数量、有限值、时间戳、启停返回码和静置加速度模长。单独验证运动响应和坐标方向。test.cpp 是 Android 侧的独立桥接通道测试，不能替代上述系统级验收。

禁止将构建结果直接当作已验证的真机固件。磁场读数受环境和原厂校准影响，当前没有校准精度验收。

## 反复订阅与停采恢复

已装版本的桥接进程在调用 StopSampling 前把上报周期设为零。调用失败时上层仍保留订阅，桥接进程却停止发送。候选补丁在停采期间仍阻断回调，失败后恢复原周期和句柄，以便继续接收并重试。能否继续收到物理样本取决于厂商库失败后的状态，需要真机复测。

在 Mac 上执行 `bash scripts/panther-usf/build-candidate.sh`。脚本先在主机注入一次停采失败并验证重试，再用 NDK 30.0.16248370 构建对照版本并与固定哈希核对，最后在独立临时目录应用补丁并交叉编译。首行是产物目录，control 和 bridge 分别为原版和候选版。脚本不修改已锁定的输入或真机。常规 compile.sh 继续复现原版。

score.py 仅接受一次 verify-sensors.cpp 的完整输出。保留 sensor、activate、sample、stop 四类行，不能只筛选成功记录或将多轮相连。它检查四类传感器枚举、每次返回值、时间戳单调性、数值变化和静置重力范围，报告样本间隔中位数与最大值。各轮分别保存并比较，额外检查息屏唤醒、前后台切换及重新订阅后的样本连续性。主机注入失败仅验证状态恢复逻辑。

## HDC 下使用公开 SDK

在仓库根执行下列命令。将产物通过 hdc file send 放入目标机独立临时目录，核对 SHA-256 后 chmod 700 并运行，完成后清理本次文件。

```bash
sdk="$HOME/Library/OpenHarmony/Sdk/23/native"
mkdir -p out
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -Wall -Wextra -Werror -O2 scripts/panther-usf/sdk-sample.c -lohsensor -o out/sensor-sample
```

本程序使用 OH_Sensor_Subscribe 和 OH_Sensor_Unsubscribe。日志为单次 unsubscribe 状态，不适用于只接受旧接口双返回值的 score.py。某通道无法订阅时其余通道仍采集，最终返回非零。当前 shell 无陀螺仪权限，返回 201。可在 [DevProbe](../../tools/devprobe/README.md) 中以正常应用权限测试陀螺仪。

## 环境光与距离

[optical02 构建与真机记录](../../docs/validation/optical01.md)列出了增量镜像的依赖与命令。使用 `bash build-candidate.sh optical` 时在原版和停采恢复版之外额外构建 optical-bridge。服务端和桥接端必须配套。

在仓库根目录运行 `sh scripts/panther-usf/optical.sh "$serial"` 可绕过 OHOS 服务独立检查 USF 22、9、3、48，当前 9 使用连续模式。先确保系统重力通道已开启并加载注册表。此诊断不代表应用订阅正常。

运行 `bash scripts/panther-usf/check-optical.sh "$serial" out/p1-als/new-test` 检查公共 SDK。三次独立订阅，每轮 6 秒要求至少 20 个有效照度样本、至少一个距离状态、时间戳严格递增、启停和进程均成功。没有光照变化和遮挡动作时只验数据通路。
