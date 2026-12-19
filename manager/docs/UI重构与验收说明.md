# 临时 Root 管理器 v1.0（内部迭代 v1.0）· UI 重构与验收说明

日期：2026-12-19  
设备：nubia NX701J（MyOS 14.5.20 / Android 14 / 内核 5.10.226，adb 序列号 `<SERIAL>`）  
应用包名：`org.temproot.manager`（应用名「临时Root管理器」）  
开源发布版本：`versionCode=1`、`versionName=1.0`（由开发期内部迭代整理并脱敏；文中其余版本号为内部记录号）

---

## 1. 本次目标与交付结论

用户要求：**优化管理器 UI，与 486 语音助手 UI 同一风格，并支持亮色/暗色模式。**

本次完成：

- 引入与 486 同源的亮/暗双主题设计系统（`Theme.java`）+ 单色线性图标库（`Icons.java`）；
- 重写管理器 5 个页面的界面与交互：首页、应用授权、模块、运行日志、设置；
- 重做底部导航、顶部状态栏、全部系统 AlertDialog 外观与自定义授权弹窗；
- Manifest 移除 `uiMode` 配置拦截，系统切换亮/暗模式时自动重建界面并保留当前页面；
- 保留 v2.6 全部 rootd 管理、白名单授权、模块管理、日志、导出诊断、电脑端提权指引功能；
- 清理 App 内多阶段提权的死代码与旧版 emoji / 旧配色；
- 修复审查过程中发现的 3 个隐藏问题（见 §4）。

最终交付 APK：

- 路径：`<MANAGER_WORK>\temproot-manager-v1.0.apk`
- 交付副本：`<WORKSPACE>\管理器UI重构_20261219\temproot-manager-v1.0.apk`
- 大小：160,358 B
- SHA-256：`92AB6DFD709F0182CF2D96F76104DA614290E2E7F469BCC938627235E6B04516`
- 签名证书 DN：`CN=temproot`
- 证书 SHA-256：`33fc190758a7734462fe8f0adb0d5da174315e25ee736a18f2e87fc60f92ed0b`（与 v2.6 同证书，`adb install -r` 覆盖安装成功，数据保留）

---

## 2. 源码与构建

源码根：`<MANAGER_WORK>\`

| 文件 | 大小 | 说明 |
|---|---:|---|
| `<MANAGER_WORK>\src\org\temproot\manager\MainActivity.java` | 88,414 B | 全部业务逻辑 + 5 页面/适配器/弹窗 |
| `<MANAGER_WORK>\src\org\temproot\manager\Theme.java` | 18,443 B | 新增：亮/暗色板、窗口样式、对话框样式、通用卡片/按钮/文字工具 |
| `<MANAGER_WORK>\src\org\temproot\manager\Icons.java` | 15,389 B | 新增：与 486 同源的 24×24 单色线性矢量图标库，共 39 个图标（ID 1–39，复用 486 图标并新增 HOME/APPS/MODULE/LOGS/MONITOR/WARNING/SEARCH） |
| `<MANAGER_WORK>\AndroidManifest.xml` | 1,044 B | versionCode 9 / versionName 2.7；主题改为 `Theme.DeviceDefault.NoActionBar`；configChanges 去掉 `uiMode` |
| `<MANAGER_WORK>\AndroidManifest.v25.release.xml` | 1,044 B | 已同步更新 |
| `<MANAGER_WORK>\build.ps1` | 1,941 B | 改为编译 `src\**\*.java` 全部源文件，输出 `v1.0` |
| `<MANAGER_WORK>\mkapk.py` | 750 B | 原打包脚本，未改 |
| `<MANAGER_WORK>\backup_v2.6\` | — | 重构前备份：`MainActivity.java`、`AndroidManifest.xml`、`AndroidManifest.v25.release.xml`、`build.ps1` |
| `<MANAGER_WORK>\temproot-manager-v2.6.apk` | 156,262 B | 上一版 APK，可用于回退（`adb install -r`） |

构建命令（PowerShell）：

```powershell
& '<MANAGER_WORK>\build.ps1'
```

构建链路：`javac`（JDK `<JDK17>\bin`）→ `d8`（build-tools `<BUILD_TOOLS_34.0.0>`）→ `aapt2 link` → `mkapk.py` 写入 classes.dex → `zipalign` → `apksigner`（keystore `<WORKSPACE>\manager\debug.keystore`，口令 `android`）。

---

## 3. 设计系统（与 486 语音助手一致）

### 3.1 色板

| 语义 | 深色 | 浅色 |
|---|---|---|
| 背景 BG0 | `#0B0C0F` | `#F3F4F7` |
| 卡片 SURFACE | `#14161B` | `#FFFFFF` |
| 次级表面 SURFACE2 | `#1A1D24` | `#F1F3F7` |
| 描边 BORDER | `#262A33` | `#D7DCE5` |
| 主文字 TXT | `#F2F4F7` | `#11151C` |
| 次文字 TXT_DIM | `#9AA2B1` | `#576170` |
| 弱文字 TXT_FAINT | `#687080` | `#8A94A4` |
| 强调 ACCENT | `#4C8DFF` | `#2563EB` |
| 成功/在线 ACCENT2 | `#34D399` | `#0E9F6E` |
| 警告 WARN | `#F59E0B` | `#B86A05` |
| 危险 DANGER | `#F87171` | `#D92D2D` |

- 背景顶部加极淡冷光渐变（`Theme.BackgroundView`，静态绘制不耗电）；状态栏颜色等于顶部渐变起始色 `GLOW_TOP`，导航栏颜色等于 `SURFACE`，浅色用深色状态栏图标。
- 圆角：普通卡片 12dp，首页状态主卡 14dp，按钮 10dp，标签 6dp，对话框 20dp。
- 字体：标题 `sans-serif-medium`；等宽/路径/日志用 `Typeface.MONOSPACE`；全部文字无 emoji。
- 交互：按钮 / 快捷卡片按下缩放 0.97；底部导航选中项为强调色药丸底（alpha 0.10 浅色 / 0.16 深色）+ 强调色图标与文字。

### 3.2 页面信息架构

统一底栏 5 项：`首页 / 应用 / 模块 / 日志 / 设置`；顶部固定标题区（当前页标题 20sp + 副标题 11.5sp + 右上「在线/异常/离线/检测中」状态胶囊）。

1. **首页**
   - 状态主卡：盾牌/警告图标 + 20sp 状态标题（`Root 已就绪` / `rootd 版本不兼容` / `未连接 rootd`）+ `rootd 5.0 · su TMPROOT:2.0` + `更新于 HH:mm:ss`；
   - `Root 已就绪` 时隐藏重复的绿色大按钮，仅保留提示「重启后 Root 会失效，请在电脑端重新执行一键提权」；离线时显示实心蓝色主按钮「电脑端一键提权」及 USB 提示（App 内提权已停用，点击为说明弹窗）；
   - 三格状态：已授权应用（蓝）、守护进程（运行中/未运行）、系统 su（已注入/未注入）；
   - 快捷操作 2×2：重新注入 su、重启 rootd、刷新状态、导出诊断；
   - 使用说明卡片（保留 v2.6 全部说明信息）。
2. **应用授权**
   - 搜索框（放大镜图标 + 清除按钮，名称/包名模糊搜索）；
   - 三段筛选：全部 / 已授权 / 未授权（圆角分段控件）；
   - 计数行：`已授权 N · 显示 X / 共 Y 个应用`；
   - 应用行卡片：首字母头像 + 应用名（已授权为绿色）+ `uid xxxx · 包名` + Material Switch（强调色）；整行点击可切换开关；开启授权前按设置弹确认框；
   - 过滤/搜索后列表回到顶部；切页/筛选自动收起键盘。
3. **模块**
   - 顶部计数「已安装 N 个模块 · 点击模块可管理」+「格式说明」「刷新」次级按钮；
   - 模块卡片：立方体图标 + 名称/版本 + 作者/ID + 描述（2 行截断）+ 启停开关；
   - 点击/长按模块弹出管理弹窗（查看信息、删除模块二次确认）；空状态为卡片提示。
4. **运行日志**
   - 三段筛选：授权请求 / 守护日志 / 注入日志；
   - 刷新、清空请求记录（红色文字）；
   - 等宽字体日志卡片，可滚动、可选中文本；授权请求按本地时间 + uid + 包名格式化。
5. **设置**
   - 常规：授权前弹窗确认开关、外观（跟随系统 · 当前浅色/深色 + 「跟随系统」标签）；
   - 状态信息：rootd 版本、su 版本、管理器 UID、配置文件、模块目录；
   - 维护：导出诊断信息、刷新全部状态；
   - 关于：版本/说明/架构要点/页脚版本签名。

### 3.3 弹窗

- 所有系统 AlertDialog 统一 `Theme.dialogTheme()` + `Theme.styleDialog()`：圆角 20dp、SURFACE 底、描边、标题 20sp medium、正文 13.5sp 行距 1.15、按钮强调色/灰；暗色 dim 0.62、亮色 0.36。
- 应用授权确认与 Root 请求弹窗使用自定义头部（应用名 16sp + 等宽 `uid · 包名`，包名插入零宽空格在「.」处自然换行；24dp 左右内边距与标题对齐）。
- 危险操作（删除模块）使用红色确认按钮；导出诊断、模块格式说明、电脑端提权说明等均走同一套样式。

---

## 4. 审查中修复的逻辑 / 交互问题

| # | 问题 | 处理 |
|---|---|---|
| 1 | 系统切换亮/暗模式时 `configChanges` 含 `uiMode`，Activity 不重建，界面停留在旧主题 | Manifest 去掉 `uiMode`；`onSaveInstanceState` 保存 `curTab`，重建后恢复原页面 |
| 2 | 重建/恢复到非首页时，顶栏状态胶囊停留在「检测中」且不更新 | `onResume()` 无条件 `refreshHome()`（原只在首页刷新） |
| 3 | `refreshHome` 中 `LIST` 失败会清空白名单缓存；`reloadAllowed` 失败也会清空 | `LIST` 失败时保留原 `allowed` 集合；`reloadAllowed` 失败直接返回 |
| 4 | 旧版 App 内一键提权大量死代码、emoji 字符串与旧配色混杂 | 移除未使用的 App 内提权链路（`startEscalation/preflight/runEscalation/...`）；仅保留 `escState` 中断提示与电脑端提权说明 |
| 5 | 旧版硬编码深色绿色主题、底部符号图标、正文 emoji | 全部替换为 Theme 双色板 + Icons 线性图标 |
| 6 | 旧版应用筛选使用 3 个 `Button` + `Space`，间距与样式不统一 | 改为 3 段等宽 TextView 分段控件 + 选中描边底 |
| 7 | 旧版开关未统一着色，对比度不足 | 统一 `styleSwitch`：开启 thumb 强调色、track 48% 强调色；关闭 thumb `SWITCH_OFF` |
| 8 | 旧版对话框沿用系统默认样式，亮色下可能壁纸取色/对比异常 | 所有对话框统一 SURFACE + BORDER 圆角背景与主题文字色 |
| 9 | 旧版应用搜索无法过滤/无清除入口 | 搜索实时过滤 + 清除按钮；过滤/搜索后重置列表顶部；切换页/筛选收起 IME |
| 10 | 旧版模块行只有长按才能进入管理，发现性差 | 行点击与长按都可打开模块管理弹窗；保留启停开关独立操作 |

---

## 5. 真机验收记录

设备当前状态：`rootd 5.0` 在线，`su` 版本 `TMPROOT:2.0`，管理器 UID `10441`，在线状态正常；系统已恢复浅色模式（`cmd uimode night no`）。

已实际验证：

- 覆盖安装：`adb -s <SERIAL> install -r` 成功；`dumpsys package org.temproot.manager` 显示 `versionCode=9 / versionName=2.7`。
- 浅色 / 深色五页面截图核对，版式、对比度、图标、底栏、状态胶囊正常（见 `§6` 截图）。
- 亮暗切换实测：在「设置」页执行 `cmd uimode night yes` → 自动重建后仍停留在「设置」，顶栏「在线」正常，外观行更新为「当前深色」；切回浅色同理。
- 应用页搜索 `486` → 显示 `显示 2 / 共 373 个应用`，仅出现「486」「486守护」；清除后恢复；「已授权」筛选显示 5 个应用。
- 授权确认弹窗（浅色）显示正常：标题「允许 Root 访问？」+ 应用名 + 两行包名/metadata + 说明；取消/返回均不改变授权。
- 模块页「格式说明」弹窗、模块管理弹窗、删除模块确认弹窗（深色）显示正常；均关闭取消，未执行删除。
- 设置页「导出诊断信息」：后台读取 rootd/VERSION、su、mount、watchdog/suinject 日志成功，Toast「诊断信息已复制到剪贴板」，弹窗内容完整。
- 模块页、日志页、设置页滚动与返回行为正常；`onBackPressed` 在非首页返回首页而不是直接退出。
- 深色 / 浅色弹窗标题、正文、按钮配色正常；导出弹窗长文本可滚动。
- 测试完成后系统亮暗模式已恢复为浅色；管理器数据与 rootd 白名单未被修改（未执行授权/撤销/删除/重启操作）。

未直接触发 / 未实测项（代码路径保留，风险评估低）：

- 新应用 Root 请求弹窗（`maybePrompt`）：测试机 shell UID 已被 rootd 直接放行（`timeout 2 /system/bin/su -c id` 返回 uid=0，不产生待审批请求），未通过真实第三方应用触发弹窗；弹窗自定义头部的间距/配色与已实测的授权确认弹窗共用同一套做法。
- 离线状态（rootd 停止）下的首页橙色/红色状态与「电脑端一键提权」主按钮：未主动停止 rootd 以免影响现场；逻辑沿用 v2.6，仅 UI 色/布局重写。
- 真实授权/撤销、模块启停/删除、重新注入 su、重启 rootd：涉及修改现场白名单/模块/守护进程，未在 UI 验收中执行；对应命令字符串与 v2.6 保持一致。

---

## 6. 交付文件与截图

交付目录：`<WORKSPACE>\管理器UI重构_20261219\`

| 文件 | 说明 |
|---|---|
| `temproot-manager-v1.0.apk` | 最终安装包（160,358 B，SHA-256 `92AB6DFD709F0182CF2D96F76104DA614290E2E7F469BCC938627235E6B04516`） |
| `v1.0_UI重构与验收说明.md` | 本文档 |
| `light_home.png` | 亮色首页 |
| `light_apps.png` | 亮色应用授权页 |
| `light_modules.png` | 亮色模块页 |
| `light_logs.png` | 亮色日志页 |
| `light_settings.png` | 亮色设置页 |
| `light_dialog_toggle_confirm.png` | 亮色应用授权确认弹窗 |
| `light_dialog_diag.png` | 亮色诊断信息弹窗（含剪贴板 Toast） |
| `dark_home.png` | 暗色首页 |
| `dark_apps.png` | 暗色应用授权页 |
| `dark_settings.png` | 暗色设置页（主题切换后保留页面） |
| `dark_dialog_help.png` | 暗色模块格式说明弹窗 |
| `dark_dialog_module_menu.png` | 暗色模块管理弹窗 |
| `dark_dialog_delete_confirm.png` | 暗色删除模块确认弹窗 |

调试期截图仍在 `<LOCAL_DUMP>\mgr_v27_*.png`（未清理）；管理器软件源码、旧版备份、历史截图仍在 `<MANAGER_WORK>\`。

---

## 7. 回退方法

```powershell
# 回退到 v2.6（保留数据）
& 'adb' -s <SERIAL> install -r '<MANAGER_WORK>\temproot-manager-v2.6.apk'

# 源码回退：用 <MANAGER_WORK>\backup_v2.6\ 下的 4 个文件覆盖；
# 并删除 src\org\temproot\manager\Theme.java、Icons.java，再把 build.ps1 恢复为仅编译 MainActivity.java。
```

---

## 8. 结论

管理器 v1.0 已完成亮/暗双主题 UI 重构，已覆盖安装到真机并通过页面、弹窗、主题切换、搜索筛选、导出诊断等实测；现有 rootd / su / 模块 / 授权通道保持兼容，无新增权限，无系统关键分区改动。