# 普通应用指纹可用性

从仓库根目录执行。使用 OpenHarmony SDK 23 测试签名和新目录。运行时检查 USB 序列号及 panther 标识，发现已安装的 org.panther.devprobe 时停止。只安装本次构建的测试包，退出时卸载。

```sh
d=out/trio2/iam-status
bash tools/fingerprint/availability/build.sh "$d"
WITH_USERIAM=1 bash tools/devprobe/sdk-sign.sh "$d/availability-unsigned.hap" >"$d/sign.log"
cp "$(tail -1 "$d/sign.log")" "$d/availability.hap"
bash tools/fingerprint/availability/run.sh "$serial" "$d/availability.hap" "$d/live"
```

仅声明 ACCESS_BIOMETRIC，通过 getAvailableStatus 检查 PIN 对照和指纹 ATL1 至 ATL4。PIN 不记录登记状态。未请求认证、录入或凭据。脚本成功表示收到完整的系统答复，能力结论以 live.log 中各等级的返回值为准。SDK 23 的 @ohos.userIAM.userAuth.d.ts 说明，12500005 表示不支持该认证类型，12500006 表示等级不足，12500010 表示未登记凭据。构建检查限定包名、权限、入口和模块内容，仍须使用已审阅的本地构建。
