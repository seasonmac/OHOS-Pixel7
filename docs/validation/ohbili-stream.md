# OHBili 二次渲染版 HTTP 中断恢复

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162，bus01，启动 6ad134d8。测试工程为相邻 OHBili-SecondaryRender 0.1.1 的临时副本。沿用[横屏修复](ohbili-fit.md)，保留实际 PlayerView、IJK、MFC 及 GLES 二次渲染。测试包名 org.panther.devprobe，只声明 INTERNET。片源固定为手机 127.0.0.1 上的无声测试图，未使用用户账号或线上媒体。未替换已安装的两个 OHBili 应用。

## 故障和修复

服务端支持 HTTP Range，发送 2106646 字节、24 秒的 1080p30 AVC 文件。在已声明整个剩余长度后，分别于 655360、1310720 字节处提前断开 TCP 连接。原版只请求一次，在首个中断后报 ERROR，MFC-0 计数从 193、318 到 356 后不再增长。进度回调仍继续至 25818 ms，已超过片长。仅依据进度或仍能看到白边会误判。记录在 out/p2-stream/base/a/run.log。

[播放器补丁](../../tools/video/ohbili-reconnect.patch) 在 HTTP(S) 数据源上设置 reconnect 和 reconnect_delay_max，延迟上限 4 秒。没有启用正常 EOF 后重连，也未为不可定位的流强制重播。错误回调先停止进度定时器。网络持续不可用时仍然返回错误。应用侧没有实现跨网络重试队列。

## 复测

先核对没有同名 DevProbe、没有其他解码任务且设备息屏。使用[原工程与 SDK](ohbili-fit.md)构建临时包。两版保持片源一致。测试程序只监听手机回环地址 38137，仅发送指定的合成文件。首次运行需自行选择新的记录目录。

```bash
export IJK_ROOT="$PWD/../OHBili-SecondaryRender"
export VIDEO_CLIP="$PWD/out/p2-ijk/edge.mp4"
export IJK_LOOPBACK=1
# 原版 IJK_RETRY=0，候选版 IJK_RETRY=1
IJK_RETRY=1 bash tools/video/ohbili-build.sh
bash tools/devprobe/sign.sh "$serial" "$unsigned"
hdc -t "$serial" install "$signed"
bash tools/video/stream.sh "$serial" "$run" "$VIDEO_CLIP"
python3 tools/video/check_stream.py "$run/run.log"
bash tools/video/release.sh "$serial"
bash tools/video/stream.sh "$serial" "$run-offline" "$VIDEO_CLIP" --offline
python3 tools/video/check_offline.py "$run-offline/run.log"
bash tools/video/release.sh "$serial"
hdc -t "$serial" shell bm uninstall -n org.panther.devprobe
unset VIDEO_CLIP IJK_LOOPBACK
IJK_RETRY=1 bash tools/video/ohbili-build.sh
```

完整工程的未签名包保存在本机 out/p2-stream/OHBili-SecondaryRender-unsigned.hap，SHA-256 为 8de1b46104fbc969aad36b60abafbce71494118052f0ac81c1fe49192b5dd92b。原工程 HAR/HAP 校验通过。该完整包未安装。本轮不覆盖真实 AP 掉线、DHCP、远程 HTTPS/CDN、音视频同步、OHBili 主版或 SA30。

## 真机结果

最终版本使用 out/p2-stream/retry 下 e、f、g 三轮。每轮 2 次提前断流，6 次后续请求的起点均与上次结束字节偏移完全一致。每轮总计 3 次请求，最终传完 2106646 字节。播放状态按 INIT、PREPARED、PLAY、DONE 变化。日志中 DONE 重复出现，检查器允许重复终态，不允许出现 ERROR 或再次开始。测试退出后 MFC 实例归零。

| 记录 | MFC-0 首末计数 | OES 从 1 到 601 耗时 | 末次进度 | 画面阶段命中 |
|---|---|---:|---:|---:|
| e/run.log | 3348 → 3975 | 20.003 s | 23836 ms | 5/5 |
| f/run.log | 4076 → 4711 | 20.005 s | 23830 ms | 5/5 |
| g/run.log | 4807 → 5433 | 20.000 s | 23813 ms | 5/5 |

每轮约从第 6 秒起，每 4 秒采一次横屏扫描输出，在画面边缘内侧的固定色块对 800 点求各通道均值。五段依次为绿、蓝、黄、品红、青。前三字节与目标 RGB 绝对差各不超过 64，末字节为 255。四条白边及成对黑边同时要求每组 800 点全部命中。前期 a、b 的单色检查存在阈值和通道顺序误判，c 用于确定多色采样，d 在执行中修改了主机脚本导致收尾异常，均未计入。采样结果不能证明每一帧都显示或实际 Wi-Fi 断开时无卡顿。

持续离线负例见 retry/offline/run.log。发送首段 655360 字节后服务退出。最后一次进度为 6867 ms，随后 05:09:04.625 进入 ERROR，至采集结束无新进度，MFC-0 计数停于 5708。已卸载测试包，两版 OHBili 仍在，设备息屏、wlan0 up、MFC 实例数为零。构建脚本默认应用布局和断流补丁，IJK_RETRY=0 可单独关闭断流补丁，IJK_CONTROL=1 跳过两项补丁。

## Wi-Fi 重连期间的点播进度

同一台 bus01。手机和 Mac 之间测试端口不可达，媒体仍经手机回环传输。服务端在首段末暂停，等待 WLAN 真实关闭后断开 TCP。重新启用 WLAN 后须经 wlan0 成功 ping 默认网关，才允许下一段返回数据。独立监视器每 100 ms 加 IPC 耗时检查关联状态，要求重新关联原 AP，允许采样时间比首次成功 ping 晚至多 500 ms。保留 Wi-Fi 管理进程 PID 检查。此实验覆盖本机开关和网关恢复，未覆盖 AP 断电、漫游或真实公网视频。

日志根目录为 out/p2-wlan。base、base2 的网关恢复耗时分别为 4920、4850 ms，回调进度倒退 436、553 ms。buffer/a 开启 packet-buffering 仍回退 334 ms，未保留该选项。diag/a 用时 6980 ms，原始位置从 9832 回到 7419 ms。断流时缓存快照不变，无缓冲开始通知。fixed/a 主机脚本运行时被修改，日志截断，排除。fixed/b 和 v2/a 已能避免回退，仍会错误前进至约 9.8 秒，也未通过最终验收。

[进度补丁](../../tools/video/ohbili-progress.patch) 仅作用于已知正片长的 HTTP(S) 源。计算前显式转成数值，连续读到相同正缓存时长和包数时，将外推进度限制在上次快照位置加缓存时长。回调和时间标签共用同一进度，恢复时等待原始时钟追上。初播、重播及显式定位完成时清空基准。缓存快照只提供估计，无法证明音画同步或每帧呈现。底层时钟仍会回跳。

按照上文导出变量并签装独立包。IJK_PROGRESS 默认开启，设为 0 可单独禁用，IJK_CONTROL=1 跳过全部补丁。使用 --wlan 前指定 WIFI_SDK_DIR 并执行 bash tools/wifi/build.sh 生成 station 和 resolve。保持设备息屏，确认当前 Wi-Fi 能 ping 网关且可短暂中断。每轮换新目录。主动定位用另一份 IJK_SEEK=1 构建的独立包，配合 --seek 使用，禁用人为截断，允许再次请求文件。

```bash
bash tools/video/stream.sh "$serial" "$run" "$VIDEO_CLIP" --wlan
bash tools/video/release.sh "$serial"
python3 tools/video/check_wlan.py --fixed "$run/run.log"
# 仅在换装 IJK_SEEK=1 测试包后执行
bash tools/video/stream.sh "$serial" "$seekRun" "$VIDEO_CLIP" --seek
bash tools/video/release.sh "$serial"
python3 tools/video/check_seek.py "$seekRun/run.log"
```

| 日志 | 开启至网关可达 | 原始时钟最大回退 | 进度最大回退 | 触及缓存上限次数 | 最后进度 | MFC 中断增量 |
|---|---:|---:|---:|---:|---:|---:|
| v4/a/run.log | 7000 ms | 2434 ms | 0 ms | 3 | 23423 ms | 499 |
| v4/b/run.log | 4850 ms | 571 ms | 0 ms | 1 | 23257 ms | 499 |

两轮均回到原 AP，按两个精确偏移续传，后段黄、品红、青色扫描输出与边界通过，OES 达到第 601 帧，正常 DONE，退出后释放 MFC。完整未签名 HAP 通过 IJK SurfaceImage GLES 和 HAR/HAP 一致性检查，详见 full.log。没有将完整包安装到手机。

seek4/a/run.log 通过应用播放器接口在 11868 ms 主动跳至 2000 ms，收到 onSeekComplete，下一秒采样为 2865 ms，随后单调增至 23878 ms 并进入 DONE。此项覆盖方法调用，未模拟手指拖动。已卸载独立测试包，原有两个 OHBili 包均在，设备息屏，wlan0 up，MFC 实例为零。
