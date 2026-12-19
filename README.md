<div align="center">
  <img src="assets/banner.png" alt="nx701j-temproot" width="100%">
</div>

<h1 align="center">NX701J 临时 Root 套件</h1>

<p align="center"><b>CVE-2026-43499 · 内核 5.10.198 / 5.10.226 · 重启即消失的 root。</b></p>

<p align="center">
适用于努比亚 Z40 Pro（NX701J）：用 CVE-2026-43499（GhostLock）拿临时 root，<code>su</code> 进 PATH，<br>
所有应用走统一授权；配套的授权管理器也在这个仓库里。重启后 root 丢失，再次执行电脑端脚本即可。
</p>

<p align="center">
  <img src="https://img.shields.io/badge/RELEASE-v1.0-16a34a?style=for-the-badge&labelColor=1f2937" alt="release">
  <img src="https://img.shields.io/badge/LICENSE-MIT-2563eb?style=for-the-badge&labelColor=1f2937" alt="license">
  <img src="https://img.shields.io/badge/CVE-CVE--2026--43499-dc2626?style=for-the-badge&labelColor=1f2937" alt="cve">
  <img src="https://img.shields.io/badge/KERNEL-5.10.198%20%7C%205.10.226-7c3aed?style=for-the-badge&labelColor=1f2937" alt="kernel">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/PLATFORM-Android%2014%20%7C%20arm64-e11d48?style=for-the-badge&labelColor=1f2937" alt="platform">
  <img src="https://img.shields.io/badge/SU-TMPROOT%3A2.0-0d9488?style=for-the-badge&labelColor=1f2937" alt="su">
  <img src="https://img.shields.io/badge/MANAGER-org.temproot.manager-0ea5e9?style=for-the-badge&labelColor=1f2937" alt="manager">
  <img src="https://img.shields.io/badge/ROOT-Temporary-f59e0b?style=for-the-badge&labelColor=1f2937" alt="root">
</p>

<p align="center">
  <a href="#为什么做这个">为什么做这个</a> ·
  <a href="#利用链">利用链</a> ·
  <a href="#截图">截图</a> ·
  <a href="#目录">目录</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#管理器">管理器</a> ·
  <a href="#已知限制">已知限制</a> ·
  <a href="#许可">许可</a>
</p>

---

这台努比亚 Z40 Pro（NX701J，SM8450 / MyOS 14.5.20 / Android 14）的 bootloader 锁着，AVB 也是 green。我不打算解锁，也不希望动系统分区，所以接受一个现实：**root 只在本次开机内有效，重启就恢复原状**。这个仓库就是把 5.10.198 和 5.10.226 两个内核的偏移、profile、payload、提权脚本和授权管理器放在一起，方便复现和继续维护。

## 为什么做这个

- **需要 root，但不想改系统。** 解锁 bootloader 会清数据，也会让部分系统功能变味；临时 root 只依赖内核漏洞和运行时 overlay，重启后 `su` 注入和挂载都会消失。
- **两个内核都要能用。** 机器从 5.10.198 升到 5.10.226 后，内核符号偏移变了。两个版本各有一份 1910 字节的 `profile.bin`，差别只在跟内核相关的偏移上；四个 PI 链偏移两版相同：`pi_lock=0x86c`、`pi_waiters=0x880`、`pi_top_task=0x890`、`pi_blocked_on=0x898`。
- **5.10 的 `pi_waiters` 有个坑。** 它是 `struct rb_root_cached`（16 字节），静态初始化就是 16 个 `0x00`，不能用“自环”判据去校验是否初始化正确；`init_task+0x858` 到 `0x9a0` 全零也会让正确偏移被误判成失败。
- **授权要统一。** 管理器维护 rootd 白名单，任何应用调用 `su` 都走同一个通道；未授权请求直接拒绝，不需要逐个应用做适配。

## 利用链

```
LSPrivilege --load-prebuilt-profile ./profile.bin     # 第三方载荷（本仓库不分发），按 profile 触发 CVE-2026-43499
  + LD_PRELOAD libhookfd.so                           # 把 victim pipe 的 fd 挪到 320 以上，避开 pselect 的 dup2/close
  + ksud（自研 shell 交接脚本，名字沿用 ksud，不是 KernelSU 的 ksud）
  + rootd4（守护进程，unix socket /data/local/tmp/rootd.sock）
  + su2（su 客户端，支持 --framed 与标准兼容参数）
  + suinject.sh（overlayfs 把 su 注入 /system/bin）
  + watchdog.sh（保活/修复）+ restart_rootd.sh + modules.sh
```

完整的符号偏移、校验记录和重建过程在 `docs/` 与 `analysis/` 里。5.10.226 的 profile 可以用 `analysis/kernel_5.10.226/gen_profile.py` 从 5.10.198 基线回环生成，结果应当与 `profiles/5.10.226/profile.bin` 逐字节一致。

## 截图

努比亚 Z40 Pro（NX701J）实机 adb 截图；已裁掉状态栏和顶部版本信息，画面里没有应用列表或账号信息。

<p align="center">
  <img src="assets/screenshots/01-manager-home.png" alt="临时 Root 管理器首页" width="44%">
</p>
<p align="center"><sub>临时 Root 管理器首页：rootd、su 注入与守护进程状态</sub></p>

## 目录

```
nx701j-temproot/
├─ profiles/           5.10.198 / 5.10.226 成品 profile.bin（含 5.10.198 实验版）
├─ rootkit/            rootd4.c / su2.c / libhookfd.c / 注入与保活脚本
│  └─ legacy/          5.10.198 时期的旧版实现
├─ prebuilt/           可直接推送的 payload（不含第三方 lspriv_test）
├─ scripts/            pc_root.ps1 / pc_root.bat（PC 一键提权）
│  └─ legacy_5.10.198/ 5.10.198 旧脚本
├─ analysis/           偏移推导、profile 重建、测量历史脚本
├─ docs/               偏移核验、root 复盘、重建报告、设计与交接文档
├─ manager/            临时 Root 管理器 App 源码、构建脚本与 v1.0 说明
├─ assets/             顶部横幅与实机截图
└─ README.md / LICENSE / DISCLAIMER.md
```

## 快速开始

环境：Windows + PowerShell 7（或 Windows PowerShell 5.1）；Android platform-tools（`adb` 在 PATH 中）；已授权 USB 调试。手机电量 ≥ 25%，开机稳定 ≥ 60 秒；内核需为 `5.10.226-android12-9-00047-g4968e29b7f92-ab12786767`（脚本会校验 `uname -r`）。

**先自备第三方 `lspriv_test`。** 触发漏洞的载体是 LSPrivilege 的 `liblsprivilege.so`，因为授权原因不随仓库分发。请从 LSPrivilege 官方渠道获取，确认 MD5 为 `bcef5ced145698cbd660f7e4b13bb36a`（SHA-256 `ce56457656833d4cba6e72e3b2249f5aa7c67310957a9b31d5a10ba0550830bf`，244,088 字节），放到 `prebuilt/payload_5.10.226/lspriv_test`（5.10.198 则放到对应目录）。`pc_root.ps1` 会校验这个 MD5，不一致会拒绝推送。

```powershell
# 在仓库根目录执行
pwsh -File .\scripts\pc_root.ps1 -Serial <设备序列号>
# 或双击 scripts\pc_root.bat（参数透传）
```

- 默认**只尝试一次**（`-MaxTries 1`）。一次没成功或手机自动重启：等开机稳定后手动再跑一次；不要在还没稳定的内核上连续重试。
- 成功后 `su -c 'id -u'` 返回 `0`，`/system/bin/su` 由 overlay 注入，日志输出在 `logs/`。
- 想恢复原状：重启手机即可。overlay 挂载随重启消失；`/metadata/.suroot` 下可能留有 upper 残留，可以手动删掉。

## 管理器

`manager/` 里是配套的 Android 授权管理 App，包名 `org.temproot.manager`，v1.0（`versionCode=1`、`versionName=1.0`）。纯 Java + 系统控件，无第三方依赖；亮/暗双主题，包含首页状态、应用授权、模块、日志和设置五个页面。

```powershell
# 在仓库根目录执行；PayloadDir 默认就是 prebuilt/payload_5.10.226
pwsh -File .\manager\build.ps1 -PayloadDir .\prebuilt\payload_5.10.226 -Keystore .\my.keystore -Ver 1.0
# 产物：manager\temproot-manager-v1.0.apk
```

更多说明见 [manager/README.md](manager/README.md)。`profile.bin` 必须与设备内核版本匹配；`lspriv_test` 需要自备并遵守其原许可。

## 已知限制

- 只在努比亚 Z40 Pro（NX701J）的两个内核 5.10.198 / 5.10.226 上验证过，其他机型或内核版本不保证。
- 重启后 root 一定会丢失，这是设计取舍，不是 bug；需要时重新在电脑端执行提权脚本。
- 利用内核漏洞存在导致 kernel panic、重启、卡死或数据损坏的风险。只在自己的设备上使用，先读 [DISCLAIMER.md](DISCLAIMER.md)。
- 仓库不包含第三方 LSPrivilege 二进制、厂商固件/分区镜像、厂商 APK、`temproot_hide` 模块、keystore 或签名私钥。
- `docs/` 和 `manager/docs/` 中的 `v2.x` 等字样是开发期内部迭代号，公开版本统一为 v1.0；部分 `analysis/` 脚本依赖未分发的内核镜像或反汇编中间文件，不是开箱即用的。

## 许可

代码与文档采用 MIT License，见 [LICENSE](LICENSE)。与 ZTE / nubia 无关；文中提到的 Linux、Android、LSPrivilege、KernelSU 等名称归各自所有者。

配套的 486 语音助手另行发布。