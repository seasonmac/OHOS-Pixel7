# CP3A 与 UserIAM 的可信接口核验

仓库根目录运行 `bash tools/fingerprint/contract/check.sh out/trio2`。检查依赖本机 SDK 23、已提取的 CP3A SHA-256 清单、目标版本的两套 HDI 生成头文件。只编译声明并读取动态导出表，不链接执行器、不加载 TA、不请求任何凭据。清单校验只保证文件和已固定的原厂提取物一致，不替代 Trusty 的签名验证或对执行器的信任判断。

## 已核对范围

- fp-iam03/live.log 中 UserAuth、PIN 通过真实代理分别返回 4.1、3.0，指纹 HDI 未列出。fp-hap03 和 fp-hap04 的 live.log 均为 core=true、pinControl=recognized、指纹 ATL1 至 ATL4 全部 12500005。SDK 23 将其定义为不支持该认证类型。不能据此推断是否登记过指纹。UserAuthService::GetAvailableStatusImpl 和 GetAvailableStatusInner 在检查权限、调用方用户和等级后才把查询交给 UserAuth HDI。
- CP3A 的 fingerprint-goodix.xml 声明 AIDL V3 IFingerprint/default。build.prop 选中 g7.app。核验了 AIDL 指纹库、Google 指纹扩展、Goodix HIDL 扩展和 libgf_hal.so 的导出声明。四者均未发现 OHOS 指纹执行器注册接口。闭源 TA 的内部能力和未提取的其他厂商组件不在这一结论范围内。
- 已验证的隔离 Bind、SENSOR_INFO、跨进程死亡通知和 HAL 初始化可以保留作分层回归。它们没有提供执行器身份。当前属性工厂对 GetExecutorInfo 返回 HDF_ERR_NOT_SUPPORT，不能直接作为全局认证服务部署。

## 接口逐项对照

| 环节 | OHOS 7.0 目标接口 | CP3A 已核对的能力和缺项 |
| --- | --- | --- |
| 注册身份 | IFingerprintAuthInterface::GetExecutorList 返回执行器。GetExecutorInfo 输出 sensorId、executorMatcher、角色、认证类型、安全等级、最大模板访问等级、公钥等。框架适配器将 16 位 sensorId 扩展为 32 位 executorSensorHint。 | BpFingerprint::createSession 接收两个 int 和回调并返回 Android 会话。设备类型、显示档位和光斑位置都不能提供受信任的执行器身份、公钥、匹配器或等级。 |
| 完成注册 | UserAuth 4.1 继承 4.0 的 AddExecutor，输入 ExecutorRegisterInfo，输出 index、框架公钥和模板标识列表。OnMessengerReady 在此版本中将模板列表、框架公钥和空 extraInfo 传给 OnRegisterFinish。成功后指纹服务才注册 SA 命令回调。 | 无匹配的原厂注册入口。GetSignedExecutorInfo 接受 authTypes、executorRole、remoteUdid，返回远端执行器信息，不能用来为本地驱动签发身份或签署调度结果。 |
| 录入 | BeginEnrollmentExt 输入合法 authToken 和 EnrollParamExt，产生 ScheduleInfo。指纹 Enroll 使用 scheduleId、extraInfo 和回调。UpdateEnrollmentResult 接受 userId 和 scheduleResult。 | generateChallenge / onChallengeGenerated 与 revokeChallenge 形成 Android 挑战周期。enroll 和 resetLockout 需要 HardwareAuthToken。原厂 onPreEnroll 只接收 ICalibrationCallback。没有证据表明 OHOS PIN 令牌可直接用作 HAT。 |
| 认证与结果 | BeginAuthenticationExt 使用 contextId 和 AuthParamExt，产生调度列表。Authenticate 要求 scheduleId、模板范围、首次失败策略、extraInfo 和回调。OnResult 返回 result 与 extraInfo。UpdateAuthenticationResult 用 contextId 和 scheduleResult 取得认证结果及登记状态。 | Android authenticate 接收操作标识，onAuthenticationSucceeded 返回 int 标识和 HAT。缺少经验证的用户、模板、调度关联及 UserIAM 可验证的结果签发接口。Goodix 的通用 sendCommand 只有字节数组声明，没有已核实的此类协议。 |

源码依据相对于本地 out/trio2/reference。base/useriam/fingerprint_auth/services/src/fingerprint_auth_all_in_one_executor_hdi.cpp 第 52–85、105–133、239–260 行和 base/useriam/user_auth_framework/frameworks/native/executors/src/framework/framework_executor_callback.cpp 第 142–157 行说明转换与注册顺序。base/useriam/user_auth_framework/services/ipc/src/user_auth_service.cpp 第 192–276 行说明能力检查。实际 HDI 声明以本目录 useriam.cpp 编译结果为准。可信端 CheckIdmOperationToken 和 CreateExecutorResultInfo 的已有源码核对见 [指纹验收记录](../../../docs/validation/fingerprint.md)。

## 具备供应商支持后的接入顺序

1. 先取得与这版 g7.app 兼容的厂商受信任执行器或公开支持的桥接服务。要求明确其身份签发、可信级别、框架公钥接收、重启后身份稳定性、用户隔离、撤销及锁定策略。仅提供 Android AIDL 或前台应用签名不足以完成此项。
2. 在现有隔离 HDI 链中接入供应商给出的只读身份查询。由框架校验身份，确认缺失或不受信任时明确失败。不能把配置常量填作执行器等级或将普通进程产生的公钥当成厂商可信身份。
3. 确认可信端能够在合法用户验证后处理本次 Android 挑战，且能验证原厂结果并生成绑定 OHOS 调度的结果。两项均获支持前保持全局服务未发布，不调用注册、录入、认证或模板接口。
4. 条件齐备后再由系统框架完成真实注册，验证断连撤销、重启恢复和应用可用性。版本查询、HAP 类型可用和认证成功分别验收，任何一项都不能替代下一项。

## CP3A 传感器初始化和身份的区别

现有 goodix-init 在 HalContextExt::init 成功、初始化线程 join 完成并校验 Goodix 与 Trusty 两个设备句柄后检查传感器对象，再调用原有面板选择器，最终通过原厂析构释放并核对句柄。以下地址和布局仅适用于 build-goodix-init.sh 固定散列的 CP3A libgf_hal.so。更换厂商版本后必须重审。

- 0x71028 将上下文偏移 56 交给 SensorDetector::detectSensor。0x5caf0 的 createSensor 只为该字段值 3 构造 CustomizedSensor。0x71204 将返回的传感器对象存入上下文偏移 16。检查此选择值和实际对象主虚表，二者都匹配才读取 UI 状态。数值 3 是该库选择实现的依据，不能当作 UserIAM sensorId、ESL 或 ATL。
- 0x6aae0 的 Thread::isRunning 只读取线程运行标志。0x6e710 的 Sensor::isSensorUIReady 只读取对象上的 UI 标志。此阶段未请求光斑，要求两个标志均为 0。UI 标志并不证明背光状态，外层脚本独立检查 local_hbm_mode 和设备引用数。
- mHalVersion 是该动态库导出的版本字符串，CP3A 固定为 V26.02.01.86。它只能说明用户态库版本，不能替代 getTaVersion、传感器固件版本或受信任身份。本次检查不读取序列号，不执行额外的设备或 TA 指令。

离线运行 `python3 -B -m unittest discover -s tests -p 'test_fingerprint_sensor.py'`，检查真实 ELF 的布局、查询函数及交叉链接导入。真机仍沿用原有 storage-live.sh 的 init 模式，需符合其全部存储、固件、TA 和授权条件。新增读取步骤不改变原有初始化与存储代理可能产生持久化写入的性质。
