# DevProbe

用独立包 org.panther.devprobe 测试 ArkUI 开发流程。不请求权限，不依赖 OHBili。Mac 需配置 DevEco Studio、OpenHarmony SDK 23 和 hdc。以下命令在仓库根目录运行。

```bash
bash tools/devprobe/build.sh
# 将最后一行输出作为 UNSIGNED，SERIAL 取已确认的 Pixel 7 序列号
bash tools/devprobe/sign.sh "$SERIAL" "$UNSIGNED"
```

签名脚本限定 panther，使用本机 SDK 样例 CA，生成独立调试证书并按设备标识签名。仅供开发机使用。最后一行是 SIGNED 路径。临时目录内含密钥及设备标识，不上传或提交。

先执行 `hdc -t "$SERIAL" shell bm dump -a`。仅在列表成功返回且没有该包时执行安装。已有同名包时不要覆盖或卸载。操作前解锁设备。

```bash
hdc -t "$SERIAL" install "$SIGNED"
hdc -t "$SERIAL" shell aa start -a EntryAbility -b org.panther.devprobe
hdc -t "$SERIAL" shell pidof org.panther.devprobe
hdc -t "$SERIAL" shell hilog -x -T DevProbe
```

核对当前进程和时间，页面显示 Input test · 0。点按一次应变为 1，日志应有 page ready、load status=0 和 tap=1。用 DevEco Studio 打开本轮临时 app 工程，附加到该进程，在 Index.ets 的 this.taps++ 处打断点，第二次点击应命中，继续执行后计数变为 2。仅显示 PID 不能证明断点调试可用。

仅卸载本次新安装的测试包。执行 `hdc -t "$SERIAL" uninstall org.panther.devprobe` 后重新查询包列表并确认包已消失。保留当前启动 ID、安装返回值、应用自身日志和断点结果，不保存其他应用的日志。
