# 临时 Root 全面优化 + 语音助手替换计划

> 状态：计划稿（云电脑整理，未动设备）。分两条线：**主线 A＝Root 体验全面优化 + 管理器 UI 对标主流**；**支线 B＝扬掉原生语音助手，换成自己的 API 助手 + 手机操作 Agent**。
> 约束不变：不写分区、不改 AVB/boot，所有改动内存态可回滚，**绝不能变砖**。

---

## 一、主线 A：Root 用户交互与操作体验全面优化

### A.1 现状缺口（已定位）

| # | 缺口 | 说明 |
|---|---|---|
| 1 | App 找不到 su | 只有 `/data/local/tmp/su`，不在 PATH；MT/mio 从没连过 rootd |
| 2 | su 不像真 su | 多打 `__DONE__ rc`、退出码恒 0、不认 `-v/-h/-s`、`id` 显示 gid≠0、context=kernel |
| 3 | 授权流程原始 | 只能先去管理器手动勾；没有“App 请求 → 弹窗允许”的正规流程 |
| 4 | 管理器 UI 粗糙 | 原生 ListView 一列到底，没搜索/图标/状态/日志/模块 |
| 5 | 没有模块能力 | 用户要“能刷模块” |
| 6 | 重启后失 root 无引导 | 需要提示与“一键重拿”的路径 |

### A.2 目标（对标 Magisk / KernelSU 的验收标准）

- 任意 App 在 PATH 里能找到 `su`，`su -c id` 输出标准 `uid=0(root) gid=0(root) groups=0(root)`，退出码 = 命令真实退出码，stdout 干净。
- 未授权 App 调 su → 管理器弹窗（通知 + 对话框）→ 允许后**同一请求**立即放行，无需重试。
- 管理器五大页齐活：首页状态 / 应用 / 模块 / 日志 / 设置，Material 3 风格，搜索、图标、开关、空态、加载态齐全。
- 模块 zip 可装、可开关、可卸载，`system/` 文件 overlay 生效，脚本可跑。
- 全程零分区写入，重启即恢复原状。

### A.3 技术底座（4 个组件）

**① suinject（让 su 进 PATH）**
- overlayfs 叠加 `/system/bin`：`lowerdir=/system/bin, upperdir=/data/local/tmp/.suroot/up/<nsid>, workdir=.../wk/<nsid>`，upper 里只放一个 `su`(755, 0:0)。
- 遍历 `/proc/[0-9]*/ns/mnt` 按 inode 去重 → fork → `setns(fd, CLONE_NEWNS)` → mount；先 zygote，再所有在跑进程。
- 每个 namespace 独立 upper/work（overlay 不允许同一 upper 挂两次）。
- rootd 内置补扫（低频扫新 pid 的 ns inode）＋管理器“重新注入”按钮兜底。
- 上线前检查：`/proc/filesystems` 有无 `overlay`；`/data` 有无 `noexec`。
- 兜底：若 overlayfs 不可用 → 准备 `/data/.xbin`，逐个 bind 挂原文件 + 放 su，再 bind 到 `/system/bin`（O(文件数)×ns，重但可行）。

**② su2（标准兼容的 su 客户端）**
- 参数：`-c cmd`、交互、`-v/--version`、`-h/--help`、`-s shell`、`-p/-l/-/-m/--mount-master`、首参 uid（`su 0 cmd`）。
- 帧协议：`EXEC` 模式下 stdout/stderr/exitcode 分帧回传，su2 原样写出并返回真实退出码（不再有 `__DONE__`）。
- 交互模式：`SHELL` 模式把 socket 直接接到 `/system/bin/sh` 的 stdio。
- 未授权输出 `Permission denied`，exit 1（不暴露内部话术）。

**③ rootd v4（守护进程升级）**
- 凭据规范化：子进程 `setgroups(0)`、`setgid(0)`、`setresuid(0,0,0)`、`chdir("/")`、标准 PATH/HOME。
- 授权等待：未授权请求 → 回 `WAIT` 并挂起（最长 ~15s），同时写入待授权队列；管理器允许 → 继续执行原命令；拒绝/超时 → `Permission denied`。
- 管理协议：`LIST / GRANT / REVOKE / REQUESTS / LOGS / STATS / INJECT / SHUTDOWN`（v3 的已有项保留）。
- 日志：授权/拒绝事件（时间、uid、包名、命令摘要）写入 `rootd.log`。
- 兼容保留：白名单文件格式 `<uid> <pkg>` 不变，admin uid 10441 不变。

**④ 注入守护 & 诊断**
- rootd 启动后自动执行 suinject；常驻线程每 1–2s 扫新 namespace 补注入（低开销）。
- 诊断项（首页/设置页可见）：rootd 状态、su 路径可执行、已注入 ns 数、SELinux、内核、uptime、rootd 版本。

### A.4 管理器 UI v2（对标主流）

**参考**：Magisk（超管 / 模块 / 首页 / 日志 / 设置 底部五栏）、KernelSU（Material 3、状态卡 + 列表 + 开关）。

**视觉规范**：Material 3 风格自绘（不引 androidx，继续 aapt2+javac+d8 手工构建）：
- 配色：浅色 `#F7F8FA` 底 / 白卡片；深色 `#111318`；主色 root 绿 `#3DDC84`，错误红 `#E53935`。
- 圆角 16dp 卡片、8dp 网格、系统无衬线字体；标题 20sp / 正文 14sp / 次要 12sp 灰。
- 组件：自绘 TabBar、SearchBar、Switch、Chip、Card、SettingsRow、BottomSheet、Snackbar、空态插画（矢量 XML）。

**信息架构（底部 5 栏）**：

| 栏 | 内容 |
|---|---|
| 首页 | ① Hero 状态卡：大号状态点 + “Root 在线/离线” + “本次开机内有效 · uptime xx” + chips（已授权 N / 待处理 N / 模块 N）② 快捷操作：重新注入 su、刷新、停止临时 Root（红色，二次确认）③ 设备信息卡：机型、内核、SELinux、已注入命名空间数、su 路径、rootd 版本 |
| 应用 | 顶部搜索框 + 筛选 Chips（全部 / 已授权 / 待处理 / 已拒绝）。列表行：应用图标（48dp）+ 名称 + 包名·uid + 开关。点行进 BottomSheet：应用信息、授权开关、“仅本次开机”、最近请求时间、拒绝/允许历史。靠 `QUERY_ALL_PACKAGES` 用 PackageManager 原生拿图标与名称（解决之前只能列 1 个的问题；仍保留 packages.list 兜底） |
| 模块 | 顶部“从 ZIP 安装模块”卡；模块卡片：名称/版本/作者/描述 + 启用开关 + 删除 + 状态胶囊（已生效 / 待生效）。详情页：文件数、脚本名、来源 zip。安装时弹“模块脚本将以 root 执行”警告 |
| 日志 | 时间轴列表：时间 · 应用图标/名 · 允许/拒绝/待处理 · 命令摘要；顶部筛选（全部/允许/拒绝） |
| 设置 | su 注入开关、默认授权行为（询问/直接拒绝）、深色模式（跟随系统/开/关）、诊断页入口、关于、数据导出 |

**授权交互流（核心体验）**：
1. 未授权 App 调 `su` → rootd 挂起 + 队列。
2. 管理器前台服务/轮询发现新请求 → 弹**通知**（“MT 管理器 请求超级用户权限”）+ 若管理器在前台则直接弹 Magisk 式对话框（应用图标 + 名 + 记住选择 checkbox + 拒绝/允许，15 秒倒计时默认拒绝）。
3. 点允许 → rootd 放行挂起的请求 → App 这次调用立即成功。
4. 结果写日志，应用列表开关同步。

**启动体验**：冷启动先显示缓存状态骨架屏，后台异步加载 500+ 应用（Executor + 图标内存缓存），不卡主线程。首次安装有 3 步 onboarding（检查 rootd → 检查 su 注入 → 完成）。

### A.5 模块系统（用户态“刷模块”）

- 兼容 Magisk/KernelSU 模块结构：`module.prop`（id/name/version/author/description）+ `system/` + `post-fs-data.sh` + `service.sh`。
- 安装：管理器选 zip → 解压到 `/data/local/tmp/modules/<id>/` → 校验 module.prop → 生成 overlay upper。
- 挂载：对 `/system` 做 overlay（`lower=/system, upper=合并所有启用模块`, 按 ns 注入）——与 suinject 同一套 ns 遍历逻辑，需实测 lowerdir=/system 可行性。
- 脚本：`post-fs-data.sh` 挂载后立即跑、`service.sh` 后台跑（rootd sh，带超时）。
- 状态：启用列表存 `/data/local/tmp/modules/state`；**重启后 root 消失则模块同时失效**，下次拿到 root 后 rootd 自动重新应用（“待生效”状态胶囊）。
- 开关/卸载：改 state → 重新生成 upper + 重注入；卸载删目录。

### A.6 里程碑 A0–A6（含验收）

| 阶段 | 内容 | 验收标准 |
|---|---|---|
| A0（云电脑，可先做） | 写 su2.c / suinject.c / rootd v4 设计稿与源码；管理器 v2 页面草图 | 代码可编译（待 <PC> 环境验证） |
| A1 侦察 | 确认 overlayfs 存在、/data 是否 noexec、/system 挂载详情 | 得出可行/兜底结论 |
| A2 底座打通 | suinject --self → su2 部署 → rootd v4 | shell 内 `/system/bin/su -v` 正常；`runas 10222 env -i PATH=… su -c id` → uid=0 gid=0；**真开 MT 管理器认 root** |
| A3 全量注入 | suinject --all + 守护补扫 + 诊断 | 新起 App 自动可用；首页诊断项全绿 |
| A4 管理器 v2 | 5 栏 UI + 请求弹窗 + 通知 | 未授权 App 请求 → 弹窗 → 允许 → 本次即成功；UI 达 A.4 验收 |
| A5 模块 | zip 导入 + overlay /system + 脚本 | 装一个测试模块（1 个 system 文件 + service.sh）生效；开关/卸载正确 |
| A6 打磨 | 空态/错误/深色/性能/soak | 连续操作不崩；重启回原状；无残留挂载 |

### A.7 风险与回滚（主线）

- 全是 ns 内内存挂载，不写分区 → 不变砖；重启全清。
- 挂错 overlay 只影响被注入的 ns，重启恢复；**先 shell ns 验证再全量**。
- `/data` noexec → upper 换 tmpfs；overlay 不支持 → 逐文件 bind 兜底。
- rootd 出新版本先备份旧版（`rootd3` 留作回退）；白名单格式兼容。

---

## 二、支线 B：复用原生“嗓子耳朵”，只换“大脑”+ 加“手”（修订：复用优先）

> **修订说明**：不再一上来就扬掉原助手。用户指出 STT / 语音唤醒能用就该复用——同意。正确姿势不是改原助手 APK（系统签名只读、无源码；重签会废掉系统 UID 和 signature 权限；hook 不稳且重启即失），而是在它外面套一层自己的 App：**耳朵嗓子用它，脑子和手用我们的**。

### B.0 复用矩阵

| 能力 | 复用方式 | 说明 |
|---|---|---|
| STT | 标准 `SpeechRecognizer` API → 系统默认 `RecognitionService`（大概率就是 nubia 引擎） | 回来用 `cmd package query-services -a android.speech.RecognitionService` 侦察确认；不可用时才走云端 ASR 兜底 |
| TTS | 系统 `TextToSpeech` 引擎（可查/选引擎） | 同一套嗓子，不重造 |
| 唤醒词 | 先侦察：nubia 唤醒是“系统级唤醒服务 → 发给默认助手”还是“焊死在原助手 App 里”。前者→我把 App 设为默认助手（ROLE_ASSISTANT）后原唤醒词直接拉起我们；后者→① App 内嵌轻量端侧唤醒（sherpa-onnx KWS / Porcupine，几十 MB，本地离线）；② 或保留原助手，用长按电源/手势/耳机键拉起 | 侦察结果决定走哪条 |
| 意图理解/原助手能力 | 不用 | 全部换成自家 OpenAI 兼容 API + 工具调用 |

### B.0.1 原助手怎么处理

- 先**不冻结**。侦察期它还得当 STT/TTS 引擎备选。
- 若唤醒可脱离它、STT 也可经 SpeechRecognizer 复用 → 可以冻结（`pm disable-user --user 0`，可逆）；否则就不冻结，或只停它的云端对话入口。
- 反正绝不删 /system 文件。


### B.0.2 定案：全自研、不依赖原生（用户确认路线）

结论：**“完全不依赖原生”反而更简单、更可控**——省掉"侦察 OEM 引擎归属、敢不敢冻原助手、唤醒词归谁"这一堆不确定性；原助手**先留着不冻也不用**，哪天想扬直接 `pm disable-user`，跟助手无关。

| 组件 | 选型 | 说明 |
|---|---|---|
| 本地 STT | sherpa-onnx 离线中文模型（zipformer / paraformer int8，流式，几十~百来 MB） | Android/arm64 原生支持；SM8450 跑得动、断网可用；系统 SpeechRecognizer 仅作可选 fallback |
| 语音唤醒 | sherpa-onnx KWS（zipformer zh-en 3M 模型，支持自定义关键词，无需训练） | 常驻前台的本地唤醒；可设"仅亮屏/充电/耳机时"省电开关 |
| LLM | DeepSeek API（OpenAI 兼容 `/chat/completions`，支持 function calling、流式、strict 模式可选） | base_url=`https://api.deepseek.com`；key 存加密配置；模型名可配 |
| TTS | 系统 TextToSpeech 为主（引擎一般独立于原助手）；sherpa-onnx TTS（VITS/Kokoro）可选 | 想彻底自研可全走 sherpa-onnx |
| 电源键唤醒 | ① 若系统有"长按电源键→助手"→ 设默认助手角色（ROLE_ASSISTANT）自动通；② 没有→root 监听 `/dev/input/event*` 的 KEY_POWER 长按（如 0.6s）→ 拉起助手（**不 EVIOCGRAB**，不影响正常电源菜单）；或 Android 14 无障碍 `onKeyEvent` 观察 | 先试①，不行走② |
| 触发入口 | 语音唤醒 + 电源键长按 + 悬浮球 + 通知栏磁贴 + 耳机键（可选） | 设置页可开关 |

**完整助手设置页清单**：
- `模型/API`：base_url、api_key（加密存）、model、thinking 开关、temperature、max tokens、连接测试
- `语音`：唤醒词（自定义，如"小助手"）、唤醒灵敏度、唤醒总开关、唤醒场景（仅亮屏/充电时/始终）、STT 引擎（本地/云）、TTS 引擎（系统/本地）、音色、语速、音量、打断开关
- `触发`：电源键长按开关 + 时长、悬浮球、耳机键、快捷磁贴
- `助手`：系统提示词、记忆长度、历史会话管理、清空记忆
- `权限与安全`：scope 开关（对应 C.1）、审计日志查看、Kill switch、重置全部权限
- `关于/诊断`：模型加载状态、唤醒引擎状态、版本、日志导出

**代价**：APK 体积 +~100–200MB（模型可首启下载）；常驻唤醒有少量耗电（可开关/限场景）。换来的是：不依赖 OEM、不被系统更新搞挂、可离线用。

### B.0.3 原助手取证复核（上一轮留存，待本机亲自验证）

> 来源：12-13～12-15 取证的上下文复核；**标注了实测/推断，晚上连机后逐条自验**（当前只有<CLOUD_HOST>在线，<PC> 和手机连不上）。

| 环节 | 结论 | 关键依据 | 可信度 | 对本方案的影响 |
|---|---|---|---|---|
| 语音唤醒 | **本地**，独立包 `com.zte.voiceassist.wakeup`（内含高通 Snapdragon SVA SDK：KeyphraseModel / IWakeupSession / WakeupService / AIDL 训练接口）→ LaunchAppReceiver → 拉起 `com.zte.halo.app` | 拆包 + 当时进程 pid 6436 在跑；高通 `com.quicinc.voice.activation` 被禁用 | 实测(拆包/进程)＋推断(SVA 跑 DSP 常听) | 唤醒不是 Halo 的，是独立系统包；第三方 App 调不了 SVA SDK → 自研 sherpa-onnx KWS 仍是对的路；仅多一个“能否借原生唤醒”的待查点 |
| Halo 内唤醒模型 | assets 里 WakeUp*.bin 只有 ~1KB（阈值/配置），另有 libbdSpilWakeup.so + libBaiduSpeechSDK.so，设置里还有“低功耗语音唤醒调试设置” | 拆包 | 实测文件；走 SVA 还是百度、是否按场景分工 **未证实** | 不依赖它 → 不影响 |
| STT | **云端**：`https://halo-v3.ztems.com/zte/asr-stream/api/v1/ask`（流式，无鉴权返回 status 3020 要 Authorization）；本地只有 DNN VAD（libvad.dnn.so + mvad_16k.jet）和 1636 行固定语法 LocalNLP.bnf（打电话/手电筒类） | 12-15 23:07 录屏（“今天天气怎么样”识别成功）＋ uid 10208 流量 上行 2.0MB/下行 349KB 对得上；APK 带百度语音库 | 实测 | **“本地 STT 本来就有”不成立**：本地只有 VAD + 固定语法，通用识别在云端 → 必须自带 sherpa-onnx 本地 STT（决定有效） |
| TTS | 固定提示音本地 mp3（tts_wakeup_*.mp3 等）；Halo 注册了 `android.intent.action.TTS_SERVICE`（com.zte.halo.HaloSpeechSeveiceTts），包里带 Azure Speech SDK + 百度 SDK；另有 `com.zte.tts` 包没拆 | 拆包＋manifest；合成走端侧还是云 **未验证** | 混合 | 冰冻 Halo 前先看系统 TTS 引擎列表是否还有 com.zte.tts；或直接用 sherpa-onnx TTS 兜底 |
| 星云对话 [出错了] | 挂在星云大模型聊天通道（文心/方舟档位），与唤醒、ASR 不是一条链路 | 时间段实测 ASR 仍可用 | 实测 | 原助手的“大脑”本来就坏了，不指望 → 更坚定自研大脑 |

**晚上连机要补的验证（做成实验清单）**：
1. 飞行模式下说唤醒词 → 是否还能唤醒（验证“完全离线本地唤醒”）。
2. `logcat -b all` 抓 `keyphrase_recognized` / voiceassist 回调，确认到底走 SVA 还是百度、回调来自哪个包。
3. 抓 TTS 合成时的网络请求（或看 `dumpsys` / tcpdump），确认 Halo TTS 端侧还是云。
4. 反编译 `com.zte.voiceassist.wakeup` 看 `LaunchAppReceiver` 是**显式**拉起 Halo 还是走隐式 intent/默认助手解析 → 若是后者，我们占 `ROLE_ASSISTANT` 或许能白嫖原生唤醒。
5. `cmd package query-services -a android.speech.RecognitionService`：确认 Halo 没给第三方暴露识别服务（大概率没有 → 坐实自带 STT）。
6. `settings get secure tts_default_synth` / `pm list packages | grep tts`：看冻结 Halo 后还有没有 TTS 引擎。
7. `dumpsys` 看 SVA 是否熄屏低功耗常听（置信度：未证实）。

### B.1 可行性结论

**可行，且天然适合“临时 root 体系”**：助手 App 本身是普通 App（无障碍、通知监听、悬浮窗、默认助手角色都是普通能力，不依赖 root 存活）；root 只负责两件事：① 停用原生助手（可逆）；② 给 Agent 提供文件/命令类高权限工具。重启后 root 丢了，助手核心功能照常。

### B.2 第一步：设备侦察（不碰任何东西）

- `adb shell pm list packages | grep -Ei "voice|assist|ai|nubia|zte"` 找原生语音助手包名（nubia 小牛语音类）。
- `cmd role get-role-holders android.app.role.ASSISTANT`
- `settings get secure voice_interaction_service` / `settings get secure assistant`
- 触发方式实测：长按电源 / 手势上滑 / 专属按键 / 耳机长按 → 看拉起哪个 Activity。
- 记录依赖包（语音引擎 TTS/ASR 是否同包）。

### B.3 安全停用原生助手（可逆，不变砖）

1. 先只做 `pm disable-user --user 0 <pkg>`（冻结，不删）。
2. 重启测：解锁、桌面、下拉、相机、通话、锁屏助手入口都正常；长按触发不再弹原助手。
3. 有异常立刻 `pm enable <pkg>` 回滚。
4. 一切正常后再决定是否 `pm uninstall --user 0`（同样可 `cmd package install-existing` 恢复）；**绝不删 /system 文件**。
5. 全程 adb（shell uid 2000）操作，不依赖 root 存活。

### B.4 新助手 App（独立包，如 `com.a41.agent`）

**触发入口**：
- 申请默认助手角色 `RoleManager.ROLE_ASSISTANT`（一次系统确认弹窗）；manifest 声明 `android.intent.action.ASSIST` + DEFAULT 分类 → 系统长按/手势自动拉起。
- 补充入口：悬浮球（SYSTEM_ALERT_WINDOW）、下拉快捷磁贴、耳机长按。唤醒词（常驻麦克风）留作后期选配。

**语音链路**：
- 输入：`AudioRecord` 16k 16bit 单声道 PCM + VAD 断句 → ASR。方案① 云端 ASR（用户自己的 OpenAI 兼容 `/audio/transcriptions`，或 Whisper 类流式端点）；方案② 系统 `SpeechRecognizer`（原生引擎若被冻结会失效，作 fallback）。支持文字输入兜底。
- 输出：流式文本 → 分句 TTS（云端 `/audio/speech` 或系统 TextToSpeech）→ AudioTrack 播放；支持打断。
- 对话：OpenAI 兼容 `chat/completions` + function calling（SSE 流式）；设置页可配 base_url / api_key（加密存储）/ model / system prompt / 温度。**回来需你确认手上 API 的协议与 key**。

### B.5 Agent 能力与工具清单

| 域 | 工具 | 实现 | 权限/风险 |
|---|---|---|---|
| 屏幕感知 | `ui_dump` `get_screen_text` `screenshot` | AccessibilityService 节点树；截图 MediaProjection 或 rootd `screencap`→文件 | 无障碍（用户手开）；低 |
| 屏幕操作 | `tap/swipe/scroll/type_text/click_text/back/home/recents/wait_for_text` | Accessibility `dispatchGesture` + 节点 action | 中（L2） |
| 应用 | `open_app` `list_apps` `app_info` `force_stop` `clear_data` `uninstall` | PackageManager（QUERY_ALL_PACKAGES）；后三者走 rootd/确认 | 低；高危需确认 |
| 系统开关 | 音量/亮度/旋转/手电筒/勿扰/省电；WiFi/蓝牙/飞行模式 | AudioManager、Settings.System、CameraManager；WiFi/蓝牙用系统面板 Intent；飞行模式走 rootd 或设置页 | 部分需 adb 授权 |
| 通信 | `open_url` `dial/call` `send_sms` `contacts_lookup` | Intent、SmsManager、ContactsContract | 发短信/打电话需确认（L3） |
| 时间 | `set_alarm` `set_timer` `add_calendar_event` | AlarmClock Intent、CalendarContract | 低 |
| 媒体 | `media_control`（播放/暂停/切歌）`open_music` | MediaSessionManager / 通知监听；Intent | 低 |
| 通知 | `list_notifications` `notification_summary` | NotificationListenerService | 用户授权 |
| 网络 | `web_search` `fetch_url` | 可配搜索 API + HTTP 抓取 | 低 |
| 文件/Shell | `read_file` `write_file` `ls` `exec_shell` | rootd su（临时 root 在线时） | 高（L4，必须确认） |
| 其他 | 剪贴板读写、设备/电量/网络信息、本地记忆（偏好/日程） | Android API + SharedPreferences/SQLite | 低 |

**Agent 执行框架**：
- 循环：用户消息 → LLM（带工具 schema）→ 若 tool_calls 则顺序执行 → 工具结果回填 → 直到最终答复或步数上限（~12 步）→ TTS。
- 感知压缩：`ui_dump` 只回可点节点的 text/desc/id + 屏幕尺寸，控制 token。
- 安全分级：L1 只读自动；L2 常规操作自动但状态条可见（“正在打开设置…”）；L3 有后果操作（发短信/电话/删除/卸载/支付）→ 先弹确认；L4 shell/系统级 → 必须确认。
- 兜底：悬浮“停止”按钮随时中断；失败重规划；每步写审计日志（可选回放）。

### B.6 权限与适配清单

- 清单：INTERNET、RECORD_AUDIO、QUERY_ALL_PACKAGES、SYSTEM_ALERT_WINDOW、无障碍服务、通知监听服务、前台服务（麦克风类型）、POST_NOTIFICATIONS、READ_CONTACTS、SEND_SMS/CALL_PHONE（可选）、CALENDAR、电池优化白名单。
- 需 adb 授权：`WRITE_SECURE_SETTINGS`、`READ_LOGS`（可选）、`PACKAGE_USAGE_STATS`（可选）。
- MyOS 适配：自启动/后台限制把助手加白；无障碍保活提示。

### B.7 里程碑 B1–B5

| 阶段 | 内容 | 验收 |
|---|---|---|
| B1 | 侦察：原助手包名/角色/触发方式；**查 RecognitionService 是谁、唤醒词归谁**；决定 STT 复用路径与唤醒路径 | 输出一页侦察结论：STT 可复用？唤醒归系统还是归原 App？ |
| B2 | 助手 App v1：默认助手角色 + 文字对话 + LLM API 设置页（STT/TTS 先用 SpeechRecognizer/TextToSpeech 系统 API 接） | 长按触发 → 打开 App → 能收发消息；STT/TTS 用系统引擎跑通 |
| B3 | 语音链路打通：系统 SpeechRecognizer + TextToSpeech 优先，云端兜底；唤醒路径落地（复用或端侧）；打断 | 喊唤醒词/按键 → 说话 → 语音答一句 |
| B4 | 工具层：无障碍自动化 + 应用/系统/闹钟/媒体/通知 + 确认机制 | 语音完成：“打开设置把亮度调到 50%”“设 7 点闹钟”“总结最近通知” |
| B5 | Agent loop + 记忆 + 审计日志 + 打磨 | 多步任务：“打开 MT 管理器看有没有 root”“给张三发条短信说我晚点到” |

### B.8 风险（支线）

- 不冻结就不会有“冻结导致锁屏/手势入口塌了”的问题；真要冻结 → 可逆，`pm enable` 秒回。
- 原生语音引擎若同包 → 冻结后 SpeechRecognizer 失效 → 用云端 ASR 兜底（所以先侦察再决定冻不冻）。
- 唤醒词若焊死在原 App → 走端侧唤醒或按键触发，不强求同一唤醒词。
- 助手依赖无障碍，被 MyOS 杀后台 → 电池白名单 + 前台服务 + 引导。
- API key 存手机有泄露风险 → 加密存储 + 仅本机；费用/延迟自行承担。
- root 工具仅 root 在线时可用 → 明确提示“需先重新拿 root”。

---

## 三、Root 之下 Agent 的权限管理与硬限制（对标 DSH 权限模型）

> 用户要求：“Root 之下能用就行了呗，给它装上一套完善的权限管理和硬限制”。设计原则：**软限制在助手里（体验层），硬限制在 rootd 里（不可绕过）**；Agent 拿到的是“受限 root”，不是完整 root。

### C.0 对标 DSH（DeepSeek Harness）权限模型

**DSH 是什么**：DeepSeek 开源的 AI Agent 运行时框架（MIT，CLI 名 `dsh`，2026-08 随 V4-Pro 预览版发布），基于 Cordis、一切皆插件 —— 模型/工具/沙箱/审批/会话/循环全是插件。它是桌面/服务器端 Node 运行时，不是 Android 框架；我们**借它的权限设计模型，不直接搬它的代码**。

**DSH 的权限主干（我们照抄的 6 条）**：

1. **单一管线**：每个 tool call 都必须流过同一条管道：`策略链(allow/ask/deny) → 审批 resolution → 单调守卫(monotonic guards，只能否决不能放宽) → 执行 → 结果固化`。
2. **三档权限预设**（沙箱模式 + 审批策略打包）：`read-only`（默认，fail-safe）/ `workspace-write`（只能写工作区，越界要审批）/ `danger-full-access`（无限制、不询问）。
3. **审批策略 `ask` / `never`**：`never` 是**拒绝审批请求**（不是自动同意）；`ask` 在没有审批处理器时也会被自己拒掉（fail closed）。
4. **审批结果集合封闭**：只有 `allowed-once` 能放行；rejected / cancelled / unavailable 都算拒绝；缺审批人、报错、词表外的返回值一律当拒绝。
5. **规则化/插件**：`dsh-permission-rules`（YAML 规则：match tools / agents / params / paths / when / network → allow / deny / ask；**未知字段加载即失败，绝不静默忽略**）；`dsh-perm-gate`（deny 关键词黑名单先于白名单/授权/LLM 生效；deletion/credential/remote/system/bulk 等硬类别强制人审）；`dsh-sandbox`（逐调用文件策略，执行不了就 `SANDBOX_UNAVAILABLE` 失败关闭）；`dsh-workspace-scope`（按工作区缩小能力视图）。
6. **清醒的局限**：arXiv 对 DSH 的间接 prompt injection 评估显示最强攻击成功率仍有 17–25.5% → 光有权限模型不够；且第三方 ACP 插件文档自承“deny 目前只告知 agent、未真正拦截” → **我们的硬限制必须在 rootd 层真拦截，不能只做前端插件**。

**DSH → 手机 Agent 映射**：

| DSH 概念 | 我们的落地 |
|---|---|
| 单一 permission pipeline | 每个 tool_call 必过 `ToolGate`：规则链 → 审批 → rootd 硬守卫 → 执行 → 结果固化 |
| `read-only` | 「观察模式」：只能看（ui_dump/screenshot/查状态），不能点、不能写 |
| `workspace-write` | 「日常模式」：白名单目录 + 白名单工具；越界/敏感升级需审批 |
| `danger-full-access` | 「调试全开」：手动临时开、限时 5 分钟自动收回，不常开 |
| `ask` / `never` | `ask`＝弹窗人审；`never`＝本会话禁止审批（直接拒绝） |
| `allowed-once` | 审批词表封闭：只有 `allow-once` 放行；超时/取消/不可用/错返回一律 deny |
| fail closed | 锁屏/熄屏/管理器不在/15s 超时 → 自动拒绝；策略加载失败 → 拒跑 |
| monotonic guards | rootd 的 L4 硬禁清单 + cap 降级 + 配额：只能否决，批准/模型/用户都放不宽 |
| dsh-permission-rules | `agent.policy`（YAML 子集/JSON）：match tool/params/paths → allow/ask/deny，未知字段加载报错 |
| deny 关键词黑名单 | 先于白名单生效：`rm -rf` / `mkfs` / `dd` / `mount` / 改 policy … 大小写不敏感 substring 否决 |
| `SANDBOX_UNAVAILABLE` | rootd 判定隔离做不出/策略加载失败 → 拒绝执行，绝不裸跑 |
| `dsh-workspace-scope` | 每任务一份「能力视图」：只暴露该任务真正需要的 tools |
| 「记住本次授权」 | 等价于把结论**预写进规则文件**，下次按规则直接 allow；不改变“单次审批只放一次”的语义 |

### C.1 权限模型（软）

- **身份绑定**：按 uid（助手 App）。rootd 用 SO_PEERCRED 认人，不认自称。
- **能力组（scope）**，按组授权，状态存 `/data/local/tmp/agent.perm`（由管理器/rootd 维护，agent 不可写）：

| scope | 覆盖工具 | 默认策略 |
|---|---|---|
| `screen.read` | ui_dump / screenshot | 首次授权后允许 |
| `screen.input` | tap / swipe / type_text / back 等 | 首次授权后允许 |
| `app.control` | open_app / list_apps / force_stop | 允许（force_stop 需确认） |
| `system.toggle` | 亮度 / 音量 / wifi / 蓝牙 / 勿扰 / 手电筒 | 首次询问，可选“记住” |
| `comm.read` | 联系人 / 通知读取 | 询问 |
| `comm.send` | 发短信 / 打电话 | **每次询问** |
| `time.task` | 闹钟 / 定时器 / 日历 | 允许 |
| `file.read` / `file.write` | 仅白名单目录 | 询问 |
| `shell.exec` | 受限 shell（白名单命令 + 参数校验） | **每次询问** |
| `root.admin` | 改白名单 / 策略 / 停止 rootd / 看全部日志 | **只给管理器 uid 10441，助手永远没有** |

- **授权粒度**：仅一次 / 本次开机 / 永久（记住）。
- **默认拒绝**：无授权请求 15 秒无人理 → 自动拒绝（照 Magisk 弹窗倒计时）。
- **撤销**：管理器“应用 → 助手”里一键全撤；或一键“停止助手”。

### C.2 硬限制（rootd 强制，Agent 自身绕不过）

1. **受限 profile 分流**：rootd 按 uid 分三种 —— `admin`（管理器 uid 10441，全权）；`agent`（助手 uid，受限）；`app`（MT 等普通已授权 App，正常 su，但同样碰不了 rootd 自身文件/策略）。
2. **不给裸 root shell**：agent profile 的 EXEC 只接受**结构化命令白名单**（枚举程序 + 参数模式），直接 `execv` 参数数组、不经 `sh -c`，防 shell 注入。
3. **硬禁清单（L4，谁确认都不行，rootd 直接拒并记日志）**：
   - 写 `/system` `/vendor` `/boot` `/dev/block` `/data/system` `/data/adb`；
   - `dd / mkfs / mount / umount / insmod` 等；
   - 改 `rootd.allow`、`rootd.admin`、`agent.policy`、`agent.perm`、审计日志；
   - `kill rootd`、停服务、改 SELinux、改 AVB、卸载系统包；
   - 支付/转账类、改锁屏密码、恢复出厂。
4. **文件系统白名单**：file 工具只能碰 `/sdcard/Download`、`/sdcard/Documents`、`/data/local/tmp/agent/` 等；**先 realpath 解析再校验**（防 `/sdcard/x -> /system` 符号链接穿越）；写文件限大小。
5. **能力降级**：rootd fork 的 agent 子进程 `capset` 丢掉 CAP_SYS_ADMIN / CAP_SYS_MODULE / CAP_SYS_PTRACE / CAP_SYS_BOOT 等；`PR_SET_NO_NEW_PRIVS`；`rlimit` 限 CPU/文件大小/进程数；单命令超时 30s 超时即 kill。
6. **速率 / 配额硬上限（rootd 计数）**：
   - `shell.exec` ≤ 30 次/分、500 次/天；
   - 短信 ≤ 5 条/天、电话 ≤ 10 次/天（且每次都还要用户确认）；
   - 全局工具调用 ≤ 60 次/分；tap/输入 ≤ 5 次/秒（Accessibility 层限速）；
   - Agent 循环 ≤ 12 步/任务、≤ 120s/任务；token 预算可配，超了暂停。
7. **高危双重闸门**：L3 必须用户**手动**在弹窗确认（默认拒绝倒计时，语音不能替确认）；L4 rootd 硬拒。
8. **防 prompt injection**：屏幕文本/网页内容一律当数据不当指令；tool_call 必须通过 schema 校验；不在 schema 里的调用直接丢；不允许把 LLM 给的字符串直接拼 shell。
9. **Kill switch + 审计**：通知栏/管理器“停止助手”一键 → 杀 App + rootd 拒绝该 uid 所有 pending；审计日志 `/data/local/tmp/agent.audit`（rootd append-only 写：时间 / 工具 / 参数摘要 / 结果），管理器日志页可查，agent 不可写。
10. **策略不可被下克上**：`/data/local/tmp/agent.policy` 由管理器写、rootd 读进内存；agent uid 发起的任何写策略/写权限请求 → 拒绝。

### C.3 风险分级表

| 级别 | 例子 | 默认行为 |
|---|---|---|
| L0 只读 | ui_dump / screenshot、查电量、列通知 | 自动 |
| L1 常规 | open_app、tap、设闹钟 | 自动 + 状态条可见 |
| L2 敏感 | wifi/蓝牙/亮度、写文件、发通知 | 首次弹窗，可选记住 |
| L3 有后果 | 发短信、打电话、删文件、卸载 App、shell | **每次**弹窗确认（默认拒） |
| L4 硬禁 | 动 root 框架 / 分区 / 系统关键设置 / 支付 | rootd 拒绝，日志留痕 |

### C.4 实施落点

- 并入 **A3 rootd v4**：加按 uid 的 profile 分流 + 受限 EXEC + 审计日志 + 配额计数器。
- **B4 工具层**：助手不直接 exec su，而是调 rootd 的受限 RPC / 结构化工具。
- **B5**：助手/管理器加“权限与安全”设置页（scope 开关、审计查看、Kill switch）。

## 四、先后顺序与现在的云电脑准备

1. **先 A 后 B**（B1 侦察可在 A2 打通后顺手做）。A4（管理器 v2）完成即满足“全面优化交互、UI 对标主流”。
2. 现在（云电脑，无手机）能先做：A0 —— 写 `su2.c`、`suinject.c`、rootd v4 改动、管理器 v2 页面/源码骨架；B2 助手 App 骨架也可先起。
3. 设备回来后：A1 侦察（10 分钟）→ A2 → A3 → A4 → A5 → B1 → …

## 五、回来需要你确认的

1. 助手用的 API：协议（OpenAI 兼容？）、base_url、key、模型名（key 可回来再填，不写进文档）。
2. 是否确认“冻结原助手”而不是删除；助手 App 叫什么名字。
3. 模块是优先做，还是先 A4 UI 完成再说（计划默认 A5 之后）。
