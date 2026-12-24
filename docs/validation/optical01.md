# optical01 与 optical02 环境光与距离

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39，6.1.162。以 rotation01 为回退镜像。私有日志和二进制仅放在本机 out/p1-als 下。

## 底层采样

在 rotation01 运行 `sh scripts/panther-usf/optical.sh "$serial"`，息屏与唤醒后分别保存 sleep.log 和 awake.log。使用已加载的 USF 注册表。每次采样 6 秒，两次 USF 3 和 9 都各收到一个 15 浮点数的初始事件，首值分别为 5 和 0.81266 / 19.80885。USF 48 首值分别为 0.91408 / 19.85442，仅作对照。屏幕自身发光可能影响读数。

首版按变化上报，USF 9 对应 OHOS 5，照度取第一个值，色温及红外两个位置填零，表示未实现。USF 3 对应 OHOS 12，只返回一个浮点数，正数表示远。没有把其余原始通道解释为校准量。保留原有四个向量通道。包含停采失败时恢复周期的修复，未在真机注入停采失败。

## optical01 真机失败记录

A 槽启动后 readback.log 中 system、vendor、init_boot、LP 和两个 DLKM 摘要全部匹配。sdk1 三轮退订均成功，但第二轮环境光没有回调。第一轮 19.98 lux，第三轮从 14.06 降至 3.10 lux，三轮距离均为 5。连续模式 USF 9 六秒取得 43 个样本，见 continuous.log。故 optical02 改为仅在订阅期间连续采集环境光，距离仍按变化上报。下列构建命令使用修订后的源码。首版 super 摘要为 `925bc2520ba8ceef85b6e15a7a6ac24a963daef00f6f29aad5dce73fce17f496`，刷写记录见 flash.log。

## optical02 增量构建和验证

1. 在 Mac 运行 `bash scripts/panther-usf/build-candidate.sh optical`，将输出目录的 optical-bridge 复制为 out/p1-als/bridge。
2. 在已有 0051 补丁的服务器 OHOS 树 out/panther 下新建独立子目录，复制 scripts/panther-usf/build-optical.py 到该目录并执行 `python3 build-optical.py ../../..`。仅重新编译 HDI 实现并链接已有对象，取回 libsensor_service.z.so 至 out/p1-als。增量脚本校验原始源码和两份新旧二进制摘要。
3. 将 e2fsprogs 的 sbin 加入 PATH，执行 `python3 scripts/optical_incremental.py out/p2-rotate/rotation01 out/p1-rs/stock/lp.bin out/p1-kernel/link02 out/p1-als out/p1-als/optical02`。刷写前核对 A 槽成功标志、当前各分区及 LP。
4. 运行 `bash scripts/panther-usf/check-optical.sh "$serial" out/p1-als/sdk2`，每轮启动独立 SDK 客户端，订阅 6 秒并退订。对照前后 `hidumper -s SensorService -a "-o"`。

## optical02 真机结果

super SHA-256 为 `ddb460935155872f7ae2b28539efa01cdb571e7fe8ec8774fd1928b49af06ad8`。仅写 super，7 段成功。A 槽启动 ea7ca21c，HDC、Launcher、RenderService 正常。system、vendor、两个 DLKM、init_boot、LP 以及两份替换文件回读摘要均匹配。见 flash2.log、readback2.log。

| SDK 23 轮次 | 6 秒照度样本 | 范围（lux） | 距离初值 | 启停 |
|---|---:|---:|---:|---|
| sdk2/1.log | 43 | 19.97–20.11 | 5 | 成功 |
| sdk2/2.log | 43 | 19.99–20.12 | 5 | 成功 |
| sdk2/3.log | 43 | 3.14–20.04 | 5 | 成功 |

退订后仅余系统重力订阅。显示电源服务报告支持环境光，自动调节保持关闭。近距离、遮挡恢复、照度标定、应用层 HAP 权限和自动亮度曲线均待测。下一步在固定屏幕亮度下用不透光物靠近再移开，检查距离正值到零再恢复、照度下降和回升，然后单独验证自动调节并恢复原设置。

### P2 回归

同次启动执行 `sh tools/graphics/build.sh` 和 `sh tools/graphics/run.sh "$serial"`，见 gpu2.log。Mali-G710 上 EGL 1.5 / GLES 3.2 离屏 32 × 256 × 256 RGBA8 校验通过，RGB565、RGB10_A2、RGBA16F 各 4 × 64 × 64 回读通过，Vulkan 计算 8 × 1080 × 2400 个结果一致。仅验证正确性，未测交换链、HDR 上屏、帧时间或启动性能变化。

### 不重新刷写的重启复测

经 bootloader 重启，确认 A 槽 successful。启动 81ef725f 的 sdk3/1.log 至 3.log 每轮均为 43 个有效照度样本，范围依次为 19.94–20.14、20.04–20.32、3.22–20.14 lux。距离每轮一个初值 5。六次订阅共取得 258 个照度样本，启停全部成功。after.log 确认版本及退订后只剩重力通道。

## 自动亮度与唤醒

2026-12-25，optical02，启动 81ef725f。真机 Settings.hap 的 screenAndBrightness 页面显示手动亮度与屏幕分辨率，未见自动开关。服务器 applications/standard/settings 的 BrightnessComponent 与该 HAP 页面不同。以下直接使用系统 DisplayPowerMgrClient，设置应用入口仍待适配。

在已构建 power-shell 的服务器 OHOS 树执行以下操作。只生成独立工具。

```sh
d=$(mktemp -d out/panther/auto.XXXXXXXX)
# 将本仓 tools/power 下 auto.cpp 和 build_auto.py 复制进上述目录
python3 "$d/build_auto.py"
sha256sum "$d/auto-test"
```

将工具取回 Mac 的 out/p1-als/auto-test，核对两端摘要。本次为 3709cacf8004cfcd97f10ddfb4f49bc5c182a8d98cae43b30f3f52c92dc90b10。初始条件为自动关闭、正常亮屏后设备亮度与配置相同、无其他环境光订阅。运行期间保持设备空闲。工具会唤醒屏幕，试验时临时启用自动调节 12 秒并由设备端恢复手动值。若自动本来开启则拒绝试验。意外中断需复查设置。

```bash
set -o pipefail
bash tools/power/run_auto.sh "$serial" out/p1-als/auto-test --trial | tee out/p1-als/trial.log
bash tools/power/run_auto.sh "$serial" out/p1-als/auto-test --cycle | tee out/p1-als/cycle.log
```

下表每项为设置值 / 设备值 / 面板 actual_brightness，日志位于 out/p1-als。三轮初始和结束均为 179 / 179 / 2521，自动模式关闭，退订后只余重力。

| 日志 | 第 1 秒 | 第 12 秒 | 环境光订阅 |
|---|---|---|---|
| auto1.log | 30 / 30 / 418 | 30 / 30 / 418 | 亮屏开启，结束释放 |
| auto2.log | 29 / 28 / 401 | 7 / 7 / 96 | 亮屏开启、息屏释放、唤醒重建、结束释放 |
| auto3.log | 29 / 28 / 401 | 7 / 7 / 96 | 同上，完整脚本复测通过 |

两轮唤醒后的亮度均显著低于首次启用，需在固定外部照度下同步采集 lux 和背光，排查屏幕自发光、滤波和唤醒首样本影响。当前仅确认系统自动调节及订阅生命周期，未验亮度曲线、物理屏幕亮度或深睡。测试结束另行确认设置为手动 179，恢复原息屏状态。

## 显示内容对照度的影响

2026-12-25，启动 81ef725f，仍为 optical02。复查显示电源日志，01:46:02.418 的首样本为 19.910160 lux，目标从 179 调为 29。01:46:07.917 唤醒首样本为 1.218328 lux，目标从 29 调为 7，两次均为 isFirst=1、duration=0。系统按不同的初始输入计算目标。以下两组测试隔离屏幕亮度和画面内容，未使用独立照度计。

1. 手动 179、自动关闭、静止桌面，执行 `bash tools/power/sweep.sh "$serial" out/p1-als/sweep-new`。每档 3 秒，只取从首样本开始至少 1.8 秒后且 actual_brightness 与目标一致的值。原始记录 out/p1-als/sweep1/sample.log。亮度依次 179、30、7、179、7、30、179，照度中位数依次 19.991、5.962、2.723、20.027、2.696、5.899、20.032 lux。
2. 按 [DevProbe](../../tools/devprobe/README.md) 构建、调试签名，确认无同名应用后安装。对 179、30、7 各运行一次 `bash tools/power/content.sh "$serial" "$level" "out/p1-als/new-$level.log"`。该命令会重启测试应用，临时覆盖背光。测试页面依次显示黑、白、黑、白背景，底部保留小字。各段 4 秒，每段只取后 2 秒的照度中位数，面板每段读取一次。测试后卸载本次安装的应用。原始记录可用 `python3 tools/power/check_feedback.py out/p1-als/{hap179,hap30,hap7,sweep1/sample}.log` 重算。

| 日志 | 面板四次读数 | 黑 1 | 白 1 | 黑 2 | 白 2 |
|---|---:|---:|---:|---:|---:|
| hap179.log | 2521 | 1.328 | 90.477 | 1.293 | 90.443 |
| hap30.log | 418 | 0.955 | 21.210 | 0.868 | 21.209 |
| hap7.log | 96 | 0.897 | 6.997 | 0.885 | 7.024 |

普通调试 HAP 未新增权限，三轮各收到 115 个照度回调和一个距离初值 5。完成及另一次中途 Home 后都只剩系统重力订阅。默认入口复测 load status=0、page ready，卸载后包名计数 0，手动亮度恢复 179，自动关闭并息屏。

**判断**　同一背光下，黑白背景导致读数反复变化，差异随背光增大。屏幕自发光对光感存在明显干扰。尚不能用这组数据标定实际环境照度，也不能认定唤醒亮度 7 一定偏低。暂不修改曲线或增加固定偏移。下一步核对 USF 的显示状态、亮度和刷新率事件传递，验证有无屏下光感补偿，再以固定外部光源复测不同颜色及亮度。设置入口和物理近距离响应仍待验证。

## USF 显示信息路径核对

同一 optical02 启动下，系统桥接进程加载 libusf.so，未运行原厂 sensors.usf.so 的 DisplayInfoService。原厂库存在 DisplayStateMonitor、SendInfoReq、ReadHistogramConfig 和 RequestHistogram 接口，依赖 Pixel Display AIDL。真机 /vendor/panther_usf/registry 未找到 histo_ 或 leakage 参数。面板 backlight/state 在亮屏报告 On: 1080x2400@90，te2_state 报告 changeable-te2@90，原厂库引用的 /sys/class/drm/card0/device/primary-panel/te2_rate_hz 不存在。软件状态与实际 TE 频率需分开记录。尚未确认 AoC 收到哪些显示事件，也未证明仅补齐状态就能校正漏光。未写入面板寄存器或替换校准参数。

## bus01 自动亮度与页面切换

Pixel 7，OpenHarmony 7.0.0.39，6.1.162，启动 6ad134d8。测试从手动 179、面板 2521、自动关闭、息屏开始。使用与前述黑白页面一致的 DevProbe 调试包及 auto-test。两个程序分别取得前台 HAP 的光感事件和 DisplayPowerMgr 实际调节结果，使用设备时间将每秒的设备亮度与最近的光感日志配对，最多允许 200 ms 间隔。屏幕每 4 秒变换一次背景。页面阶段以 ArkTS 回调为准，接近切换边界时，显示和传感器响应可能仍属上一阶段。

按上文准备 auto-test 并确认无同名包后临时安装 DevProbe。在仓库根目录执行，每种背景至少两轮。测试期间保持设备空闲、光源和位置不变。运行前核实 auto-test 摘要与上文一致。测试结束仅卸载本轮安装的包，核实亮度、息屏及退订状态。

```bash
d=out/p1-als/bus01
mkdir -p "$d"
bash tools/power/auto_content.sh "$serial" out/p1-als/auto-test 1 "$d/new-black.log"
bash tools/power/auto_content.sh "$serial" out/p1-als/auto-test 5 "$d/new-white.log"
python3 -m tools.power.auto_content "$d/new-black.log" "$d/new-white.log"
```

本机日志均在 out/p1-als/bus01。black1 缺少逐秒配对时间。white1、white2 的工具退出时已回到 179，但在后续核对时发现自动调暗覆盖值 10，三轮均排除。缩短唤醒后等待，并在白底实验中取消页面已经结束后的额外等待。未延长系统屏幕超时。black3 采集完成后主机脚本末尾有引号错误，已修正并对原始日志重新执行配对校验。

| 有效日志 | 启用背景 | 第 2、5、9 秒 HAP 照度 lux | 第 2、7、11 秒设备亮度 | 对应面板值 |
|---|---|---|---|---|
| black2 | 黑 | 0.888 / 7.683 / 0.876 | 8 / 19 / 7 | 112 / 273 / 96 |
| black3 | 黑 | 0.860 / 7.623 / 0.904 | 8 / 19 / 7 | 112 / 273 / 96 |
| white3 | 白 | 25.025 / 0.892 / 7.020 | 36 / 7 / 18 | 514 / 96 / 257 |
| white4 | 白 | 25.111 / 1.031 / 6.982 | 36 / 7 / 18 | 514 / 96 / 257 |

**自动亮度稳定性未通过。** 例如 white3 第 2 至 5 秒设备亮度都为 36、面板值 514，背景由白转黑后照度从 25.025 降至 0.892 lux，随后第 7 秒设备亮度降至 7。与手动固定亮度对照一致，背景影响已传到系统调节结果。未使用独立照度计，不能量化真实环境照度或直接确定校准系数。应在固定外部光源下验证显示内容补偿，同时保留对环境变化的响应。开发机继续使用原手动配置。

最终启动 ID 不变，设备息屏，手动设置和设备值均 179，面板值 2521，自动关闭，传感器仅余重力，wlan0 up，测试包和临时目录计数均为零。

## bus01 同步比对 USF 9 和 48

同一启动 6ad134d8，固定背光，沿用前述黑白交替的普通 DevProbe。独立进程使用系统现有的 USF 注册表连续订阅 9 和 48，记录完整向量，不改传感器服务。对每段后 2 秒的 HAP 光感事件，逐一查找同传感器时间戳的 USF 9 数据并要求首值差不超过 0.001 lux。USF 48 的上报较稀疏，取每段上述时间范围内的数据，不借用其他阶段的读数。

在仓库根目录预先安装本次临时 DevProbe，原始条件同上。确认无其他同名应用，设备息屏、手动 179 且无亮度覆盖。完成后卸载测试包。以下命令分别创建新的目录。

```bash
for b in 7 30 179; do
  bash tools/power/dual_light.sh "$serial" "$b" "out/p1-als/bus01/new-$b" || break
done
python3 -m tools.power.dual_light out/p1-als/bus01/new-*/run.log
```

一次预试验 dual179 调用 display -r 后立即息屏，下次前置检查发现亮度为 197，未启动下一轮。重新唤醒并恢复 179，面板 2521。单独复测恢复时，DisplayBrightness 日志显示设置经过 182、181、179 等中间值。推测提前息屏可能打断渐变，未证明 197 的确切来源。现等待 2 秒再核对设置，息屏后再次检查。只有恢复通过的三组纳入统计。

| 目录 | 面板值 | HAP 与 USF 9 首值中位数，lux | USF 48 首值中位数 | USF 48 各段样本数 |
|---|---:|---|---|---|
| dual7 | 96 | 0.855 / 6.967 / 0.882 / 7.007 | 1.033 / 4.104 / 1.066 / 4.122 | 2 / 1 / 1 / 2 |
| dual30b | 418 | 0.891 / 21.058 / 0.931 / 21.063 | 1.049 / 12.043 / 1.092 / 11.635 | 2 / 1 / 3 / 2 |
| dual179b | 2521 | 1.206 / 90.295 / 1.236 / 90.319 | 1.226 / 79.107 / 1.499 / 79.327 | 2 / 3 / 4 / 3 |

各列顺序为黑、白、黑、白。三组共 173 个稳定时段 HAP 事件全部匹配。屏幕影响已存在于底层 USF 9 输出。USF 48 首值同样随背景明显变化，不能直接用它替代 USF 9 来消除干扰。USF 48 其余字段的物理含义未经确认，未用于校准。下一步需引入独立环境光参考与显示内容信息。系统光感路径保持原样。

原始记录为 out/p1-als/bus01 下各目录的 run.log。最终 HDC 在线，设备息屏，自动关闭、设置与设备亮度均 179、面板 2521，传感器仅余重力，wlan0 up，临时目录与测试包均已清除。

## bus01 屏幕局部内容与光感

Pixel 7，OpenHarmony 7.0.0.39，内核 6.1.162。使用普通 DevProbe 的 Optical 页面，竖屏，保持亮度 179、自动关闭。先按 [DevProbe 说明](../../tools/devprobe/README.md) 构建并签装独立包，确认手机息屏、默认超时 30 秒且无亮度覆盖。采集临时覆盖超时为 90 秒，退出时停止测试包、恢复超时并息屏。完成后卸载测试包。

```bash
dir=out/p1-als/strips
mkdir -p "$dir"
for mode in mask strips; do
    bash tools/power/strips.sh "$serial" "$dir/$mode.log" "$mode" || break
done
python3 -m tools.power.strips "$dir"/{mask,strips}.log
```

每轮 20 段，每段 2.5 秒，取 1.2 秒后至少五个光感事件的中位数。头两段全黑、全白，末两段全白、全黑。每个阶段检查面板背光，拒绝亮度变化、采样不全、参考值漂移超过黑白差 10% 的记录。坐标相对于应用内容区，未经物理像素标定。

- strips 在黑底上从左到右扫八条等宽白带，再从上到下扫八条等高白带。
- mask 在白底顶部 12.5% 高度内显示黑块，中心位于横向 49% 或左边缘起始。每对面积相同，依次缩小宽度，重复两遍。
- 预试 a.log 在第 11 段停止，背光降到 145，排除。恢复唤醒后核对 179。预试 b.log 延长超时后完成，未带模式标记，以下仅计正式包。

同一启动 6ad134d8，out/p1-als/strips/mask.log 的起止全黑分别为 0.777、0.768 lux，全白为 90.138、90.466 lux。下表为同位置两次读数，单位 lux。

|黑块宽度占比|顶部中央|左上角|
|---|---|---|
|25%|1.378、1.384|90.621、90.907|
|12.5%|4.375、4.388|90.469、90.511|
|6.25%|17.591、17.618|90.387、90.414|
|3.125%|44.015、44.069|90.291、90.385|

相同黑白面积因位置不同出现约 89 lux 的差异。仅依靠全屏平均灰度与背光值，无法区分这两种页面。该结论适用于本机当前朝向和测试条件。黑块只用于测量，未在用户界面遮挡内容，也未调整系统光感读数。

out/p1-als/strips/strips.log 起止全黑为 0.741、0.722 lux，全白为 90.455、90.312 lux。从左数第 4、5 条竖带分别为 82.070、15.795 lux，其他六条均低于 0.9 lux。最上方横带为 96.545 lux，其余七条低于 1 lux。顶部白带读数高于全白，不能直接按面积线性相加。两份正式日志各 362 个光感事件，面板采样共 40 次均为 2521。收尾时 HDC 在线、wlan0 up，手动 179、设备 179、面板 2521，超时 30000 ms，息屏，仅余重力订阅，临时应用已卸载。

后续应在合成阶段按物理朝向统计该局部区域的颜色和亮度，结合独立参考光源及多个背光档位检验补偿。当前测试只定位干扰区域，自动亮度稳定性仍未通过。

## bus01 局部光感补偿实验

OpenHarmony 7.0.0.39、6.1.162，Pixel 7，竖屏手动 179，面板 2521。只在独立 DevProbe 内计算。用 edges 模式在黑底上逐渐扩大白色矩形，在内容区顶部 12.5% 扫横向边界，再以全宽扫纵向边界。out/p1-als/edges/edges.log 头尾全黑 0.763、0.722 lux，全白 90.110、90.448 lux。以下为各段稳定读数中位数。

|方向|边界位置，占内容区百分比|光感 lux|
|---|---|---|
|从左往右|42、45、47、48、49、50、52、55|2.409、8.610、29.523、46.332、65.460、80.120、90.577、94.361|
|从上往下|1、2、3、4、5、6、7、8|1.014、2.183、7.649、29.883、68.634、88.840、94.435、95.539|

[LightBias.ets](../../tools/devprobe/app/entry/src/main/ets/pages/LightBias.ets) 将上述曲线减去 0.74 lux 黑底值并归一化，对矩形边界线性插值，两轴覆盖比例相乘。局部白色贡献按 96 lux 估计，随全局白色面积增加线性降到 89.5 lux。这是依据顶部白带及全白读数提出的近似。使用已知测试图形的几何信息，没有读取其他应用画面。

按上节安装最新独立包，先运行 edges，再单独运行两轮 bias。每轮完整退出后重新唤醒。

```bash
mkdir -p out/p1-als/{edges,bias}
bash tools/power/strips.sh "$serial" out/p1-als/edges/edges.log edges
python3 -m tools.power.strips out/p1-als/edges/edges.log
for i in a b; do
    bash tools/power/strips.sh "$serial" "out/p1-als/bias/$i.log" bias || break
done
python3 -m tools.power.light_bias out/p1-als/bias/{a,b}.log
```

bias 组使用八个未参加校准的矩形和对应反色。每次收到传感器回调时计算预测干扰并保留有符号差值。按同一 PID 和传感器时间戳逐条核对原始、预测和补偿值。每段舍弃前 1.2 秒的瞬态，取剩余事件的中位数。将两次全黑读数的平均作为本轮参考，四个全黑全白阶段均不纳入误差统计。每个图案权重相同。负值列为补偿后中位数低于零的图案数。

|日志 out/p1-als/bias|黑底参考 lux|原始平均绝对误差 lux|补偿后平均绝对误差 lux|最大绝对误差 lux|误差下降|负值|
|---|---:|---:|---:|---:|---:|---:|
|a.log|0.750|44.978|3.065|7.551|15/16|8/16|
|b.log|0.772|44.990|3.083|7.608|15/16|8/16|

两轮各 362 个光感事件。误差最大的都是反色组第 2 个矩形，中心附近的 4% × 3% 黑块在白底下产生约 7.6 lux 的过度扣除。未将负值截为零。黑底参考不是独立光照测量，不能证明真实环境光精度。当前模型只覆盖这一背光下的静态黑白矩形。后续需要检验两轴独立假设、实际混色、不同背光和环境照明变化，确认可用后再考虑系统合成及传感器路径接入。

三轮均为启动 6ad134d8，退出后临时包已卸载，手机休眠，超时 30000 ms，手动和设备值均 179，面板 2521。仅余重力订阅，HDC 在线，wlan0 up。

## bus01 不同背光下的彩色页面

Pixel 7，OpenHarmony 7.0.0.39，内核 6.1.162，启动 6ad134d8。独立 DevProbe 竖屏显示纯色，外部照明未经仪表校准。目标是量化同一环境切换颜色时光感的变化。依次在手动 179、30、7 上采样。自动调节关闭，30 和 7 只临时覆盖亮度。要求每轮 20 个面板采样值全部符合该档，恢复到 179、休眠，超时恢复 30 秒。

先用 rgb 模式分别以 64、128、192、255 驱动单色通道。取开头和结尾的全黑均值为参考，逐段减去该值，近零噪声造成的下降按前一档处理。在相邻测点之间分段线性插值。最终乘以全白增量与三原色满幅增量之和的比值。下表为满幅相对全黑的增量，单位 lux。

|手动值|面板值|红|绿|蓝|白|校正系数|
|---|---|---:|---:|---:|---:|---:|
|179|2521|18.672|73.216|5.856|89.211|0.913|
|30|418|4.185|15.072|1.355|20.274|0.984|
|7|96|1.033|4.212|0.179|5.827|1.075|

校准原始日志在 out/p1-als/rgb 下。每档 362 个光感事件。7.log 采样过程中修改了主机脚本，导致结束时主机解析报错。设备端已记下 opt stop 20、恢复亮度和超时。另以 HDC 核实超时 30000 ms、手动及设备亮度 179、面板值 2521，并重新检查完整日志。后续 mix 模式使用修正后的完整脚本。

[ColorBias.ets](../../tools/devprobe/app/entry/src/main/ets/pages/ColorBias.ets) 使用以上三组参数，仅在 mix 测试页接收光感事件时估算已知纯色的干扰并扣除。用 16 种未参与定参的纯色验证，保留负值。四个黑白参考段不纳入误差统计。主机另用校准日志重算各颜色的预期结果，与真机事件逐项核对。未校正一列仅对同一批事件回算单色通道之和。

|手动值|黑底参考 lux|原始 MAE|通道相加未校正 MAE|全白校正后 MAE|最大绝对误差 lux|误差下降|负值|
|---|---:|---:|---:|---:|---:|---:|---:|
|179|0.786|34.178|3.076|1.242|5.875|16/16|2/16|
|30|0.482|7.959|0.365|0.257|0.535|15/16|2/16|
|7|0.588|2.377|0.206|0.110|0.281|16/16|0/16|

MAE 为每个图案稳态中位数相对同轮黑底参考的平均绝对误差，单位 lux。out/p1-als/mix 下每档各 362 个事件。亮度 179 时最大误差发生在黄色 #FFFF00，30 时为浅灰 #E0E0E0，7 时为红色 #DC3545。三档均优于直接相加，但仍有 4 个负值。原有黑白矩形与本轮纯色场景不同，不能据此推断局部图案的过度补偿已经解决。未测试真实应用混合画面、独立外部光变化和连续背光调节。未修改系统光感服务或开启自动亮度。

按前述条件安装独立 DevProbe。复测时使用新目录。当前 HAP 带本机固定参数，重新校准时先执行 rgb 组，用 --table 的输出更新 ColorBias.ets 的三行 LEVEL 常量，重新构建并签装独立包，再运行 mix 组。无需改动系统或用户应用。

```bash
dir=out/p1-als/recheck
mkdir -p "$dir"/{rgb,mix}
for b in 179 30 7; do
    bash tools/power/strips.sh "$serial" "$dir/rgb/$b.log" rgb "$b" || break
done
python3 -m tools.power.rgb --table "$dir"/rgb/{179,30,7}.log
# 重新标定时在此更新常量并换装测试包
for b in 179 30 7; do
    bash tools/power/strips.sh "$serial" "$dir/mix/$b.log" mix "$b" || break
    python3 -m tools.power.rgb --compare "$dir/rgb/$b.log" "$dir/mix/$b.log" || break
done
```

收尾确认 HDC 在线，wlan0 up，息屏，30 秒超时，手动与设备亮度 179，面板 2521，仅余重力订阅，测试包已卸载。
