# 临时 Root 管理器（manager/）

配合仓库根目录的 CVE-2026-43499 临时 Root 套件使用的 Android 授权管理 App，包名 `org.temproot.manager`。
开源版本 **v1.0**（`versionCode=1`、`versionName=1.0`），由开发期内部迭代整理并脱敏而来。

- 纯 Java + Android 系统控件，无第三方依赖；minSdk 31 / targetSdk 34，仅 arm64-v8a。
- 首页显示 rootd / su 注入 / 守护进程状态，支持重新注入 su、重启 rootd、刷新状态、导出诊断。
- 应用页列出已安装应用并按白名单开关即时授权；未授权应用调用 `su` 会被拒绝。
- 支持 `/data/adb/modules` 下的 KernelSU 风格模块管理、日志查看与亮/暗主题。

## 构建

需要 JDK 17、Android build-tools 34.0.0、android-34、Python 3，以及包含 `lspriv_test`、`libhookfd.so`、`profile.bin` 的 payload 目录（默认 `../prebuilt/payload_5.10.226`）。`lspriv_test` 为第三方 LSPrivilege，需自备，说明见 [../prebuilt/README.md](../prebuilt/README.md)。

```powershell
# 在仓库根目录
pwsh -File .\manager\build.ps1 -PayloadDir .\prebuilt\payload_5.10.226 -Keystore .\my.keystore -Ver 1.0
# 产物：manager\temproot-manager-v1.0.apk
```

`-Keystore` 也可以不传，通过环境变量 `TEMPROOT_KEYSTORE` 指定路径。

## 文档

`docs/UI重构与验收说明.md` 保留了开发期的 UI 重构与验收记录；其中 `v2.x` 为内部迭代号，公开版本统一为 v1.0。

## 许可

代码与文档采用 MIT License；仅用于授权设备的安全研究，详见仓库根目录 [DISCLAIMER.md](../DISCLAIMER.md)。