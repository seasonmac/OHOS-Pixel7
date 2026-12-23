# Panther 显示及内核接口适配

本目录用于复现 OpenHarmony 7.0.0.39、panther-ohos61 6.1.162 和 H144 显示库组合的增量构建。它需要已有的 Linux ARM64 交叉编译输出、生成的 Ninja 规则、未改动的上游项目源文件、codex-r54 依赖及 codex-h144 源码和 Ninja 文件。不能在刚克隆的移植仓库里独立运行。

## 构建

从隔离 OHOS 树的 out/panther 目录执行。PORT 指向含有 patches/series 的移植仓库。原 H144 的 libdisplay_composer_vendor.z.so SHA-256 应为 fdcb32e37301e5c6284ab2a608f596ed9d72728bd4639222455c58ff333d5cfd。

```sh
work=$(mktemp -d "$PWD/panther-hilog.XXXXXXXX")
python3 "$PORT/scripts/hilog-fix/build.py" "$work"
sha256sum "$work"/bin/* "$work"/libdisplay_composer_vendor.z.so
```

系统组件通过 patches/series 的 0008–0013 注册。H144 是独立的显示实现，h144.patch 只应用到其副本。通用 build.sh 不会自动生成 H144 库。构建脚本保留原来的依赖对象，仅重编相关源文件并重新链接。部署前需核对已安装库的实际路径、依赖和导出符号。libhicollie.z.so 的 platformsdk 入口为符号链接，实际文件位于 chipset-sdk-sp。板级 init 配置给 composer_host 组授予 panel0-backlight/brightness 写权限，已有系统只合并 boot 阶段的两条命令。

## 行为与限制

- 明确收到关屏请求且 DPMS 操作成功后，晚到的锁屏帧不再提交给 DRM。将生产者同步栅栏复制为释放栅栏，避免复用之前扫描输出的栅栏。Exynos 自刷新报告的初始 OFF 不能据此推断为主动关屏。
- 显示 HDI 1.5 将服务注册查询循环限制为约 4 秒。单次 IPC 本身阻塞、服务注册失败的原因以及上层恢复行为需另外验证。
- 仅在缺少特定内核节点时跳过可选调用。保留 Linux hung_task 检测、用户态 Watchdog 的其他任务和其他错误。QoS 控制器不可用时返回失败并保留默认调度。没有增加内核的用户态喂狗、调度控制或 kbox 快照实现。

## 回归

在同一台已授权的真机上执行。第一个终端先启动采集，第二个终端运行三档临时亮度和三轮亮灭屏，之后让手机自然熄屏，等待跨过锁屏整分钟刷新。环境变量 TARGET 为 USB 设备序列号。

```sh
hdc -t "$TARGET" shell 'timeout 330 hilog' > capture.log
```

```sh
hdc -t "$TARGET" shell "$(cat cycles.sh)" > cycles.txt
```

采集完成后运行以下检查。hilog 包含缓冲区回放，跨版本时需按启动 ID 分开。检查脚本只验证采集到的错误、亮度和电源状态，仍需核对实际采集时间、开机状态、故障目录、休眠期间是否出现跳帧标记和唤醒后的刷新情况。

```sh
python3 verify.py cycles.txt capture.log
grep 'Panther skipped scanout while panel off' capture.log
```
