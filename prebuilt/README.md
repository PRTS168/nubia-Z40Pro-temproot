# prebuilt/ 说明

这里放的是由本仓库 `rootkit/` 源码编译得到的 payload（或对应版本的成品），用于 `scripts/pc_root.ps1` 直接推送。

## 缺少的 `lspriv_test`（重要）

触发 CVE-2026-43499 的 `lspriv_test` 是第三方项目 **LSPrivilege** 的 `liblsprivilege.so` 改名而来，
**不随本仓库分发**。请从 LSPrivilege 原作者处获取，并核对：

| 项目 | 值 |
|---|---|
| 文件名 | `liblsprivilege.so` → 改名为 `lspriv_test` |
| 大小 | 244,088 字节 |
| MD5 | `bcef5ced145698cbd660f7e4b13bb36a` |
| SHA-256 | `ce56457656833d4cba6e72e3b2249f5aa7c67310957a9b31d5a10ba0550830bf` |

放到 `payload_5.10.226/lspriv_test`（或 `payload_5.10.198/lspriv_test`）后即可被 `pc_root.ps1` 的 MD5 表认可。
</br>旧版 5.10.198 的 payload 同样需要该文件。若版本不一致导致 MD5 不同，需同步修改 `scripts/pc_root.ps1` 的 `$expected` 表或使用自己的校验。

## payload_5.10.226/

| 文件 | 说明 |
|---|---|
| `rootd4` / `su2` | 自研 root 守护进程 / su 客户端（由 `rootkit/rootd4.c`、`su2.c` 编译） |
| `libhookfd.so` | LD_PRELOAD 钩子（由 `rootkit/libhookfd.c` 编译） |
| `ksud` | 自研 shell 交接脚本（快速拉起 rootd4/suinject/watchdog/modules；**不是** KernelSU 的 ksud） |
| `suinject.sh` / `watchdog.sh` / `restart_rootd.sh` / `modules.sh` | 设备端 shell 脚本 |
| `profile.bin` | 5.10.226 成品 profile（与 `profiles/5.10.226/profile.bin` 相同） |

## payload_5.10.198/

| 文件 | 说明 |
|---|---|
| `rootd` / `su` | 早期版本守护进程 / su 客户端（由 `rootkit/legacy/rootd.c`、`su.c` 编译） |
| `libhookfd.so` | 早期 LD_PRELOAD 钩子（`rootkit/legacy/libhookfd_198.c`） |
| `ksud` | 早期交接脚本（`rootkit/legacy/ksud_198`） |
| `profile.bin` | 5.10.198 成品 profile |