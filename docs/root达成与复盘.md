# 拿到 root 了 —— 复盘与使用说明

**设备**：努比亚 Z40 Pro（NX701J / P898A11），MyOS14.0.11，Android 14，内核 `5.10.198-android12-9-00016-g26d1d5093064-ab11282459`，BL 锁死、无完整刷机包。
**结果**：`uid=0`、`CapEff=000001ffffffffff`（全能力集）、SELinux permissive，root 守护进程常驻可达（**仅本次开机有效**）。

---

## 1. 真正的失败原因：不是写原语不行，是管道被路由关掉了

翻出 LSPrivilege 的源码后，链路是这样的：

1. `w2()` 先 `spawn_victim()` 起一个受害者子进程（comm 设为 `ghostleaf_0123456789`），子进程用 perf 采样泄漏出自己的 `task_struct`，通过管道发给父进程；
2. 父进程对 `child_task + 0x780`（cred）执行写原语；
3. 然后 `verify_w2_stage()` **往命令管道写 1 字节 `'C'`**，子进程收到后回 4 字节 uid，父进程据此判断是否 root。

而 `route/select_stack_route.cpp` 的 pselect 路由为了布置 fake 栈，会：

```c
for (int32_t fd = 0; fd < PSELECT_ROUTE_NFDS /* 320 */; fd++)
    if (FD_ISSET(fd, in) || FD_ISSET(fd, out) || FD_ISSET(fd, ex))
        dup2(high_read, fd);        // 覆盖低号 fd
...
/* destroy() 里 */
for (int32_t fd = 3; fd < 320; fd++)
    if (owned_*.test(fd)) close(fd);   // 再把这些 fd 关掉
```

我们在 `adb shell` 里跑，进程刚起来只有 0/1/2 三个 fd，受害者管道正好落在 4/5/6 —— **第一次 `attack_write` 就把它们 dup2 覆盖、随后 close 掉**。

于是 `verify_w2_stage()` 第一句 `if (write(cmd_write, "C", 1) != 1) return 0;` 直接失败并**静默返回**，既不打 "child uid" 也不打 "超时"。这解释了所有历史日志里那一幕：

```
uid=0     timeout=0     （全部 37 个日志，无一例外）
```

**写原语、偏移、profile 全都是对的，卡住的是握手。** 之前所有 panic 也是同一原因的下游效应：写在继续、验证永远失败，于是一轮轮重复写，直到把内核写坏。

## 2. 修法：把管道挪到 320 以上

一个 6 KB 的 `LD_PRELOAD` 库就够（`root_tools/libhookfd.c`）：拦截 `pipe()/pipe2()`，用 `fcntl(F_DUPFD, 330)` 把两端复制到高号位再交回去。

```c
int pipe(int fds[2]) {
    r = real_pipe(fds);
    if (r == 0 && (fds[0] < 330 || fds[1] < 330)) relocate(fds);  // F_DUPFD 330
    return r;
}
```

加上它之后，第一次运行就是：

```
[*] child_pid=8496 child_task=0xffffff88b3c22500
[*] === W2: cred === target=0xffffff88b3c22c80 mode=2 leaf=0
[*] child uid = 0
[+] child is root!
```

`pselect` 路由的 `CMP_REQUEUE_PI ret=-1 errno=35` 是正常现象（靠 consumer 线程完成），不影响写入。

## 3. 接管：把 root 变成一个可用的通道

工具拿到 root 后会执行 `/data/local/tmp/.lsprivilege_root.sh`（root 身份），该脚本会去找 `ksud` 做 KernelSU late-load。我们没有 KernelSU，所以把 **`/data/local/tmp/ksud` 换成自己的脚本**——它会被以 root 执行，从而启动守护进程 `rootd`：

- `rootd` 监听 `127.0.0.1:2323`，每条连接执行一条 shell 命令，输出以 `__DONE__ <rc>` 结尾；
- 双 fork + setsid 脱离会话，父进程退出后仍存活；
- PC 侧 `adb forward tcp:2323 tcp:2323` 后即可发命令。

实测：

```
$ id -u                → 0
$ getenforce           → Permissive
$ grep CapEff          → 000001ffffffffff
$ ls -ld /data/adb     → drwx------ root root（可读）
$ echo TEST > /data/system/_rt → WRITE_OK
```

## 4. 怎么用

```powershell
powershell -ExecutionPolicy Bypass -File .\get_root.ps1
```

脚本做的事：推 5 个文件并逐个校验 md5 → 后台跑 exploit → 轮询 `exploit complete` → 校验 `root_evidence.txt` 里 `uid=0` → 确认 rootd 在监听 → 建好 2323 转发。

掉线会自动等重启重试（默认 5 次）。

## 5. 稳定性与风险（必须知道）

| 项 | 情况 |
|---|---|
| 单次成功率 | 约 2/3。约 1/3 会在 PI 路由阶段内核 panic，手机自动重启，脚本重试即可 |
| 掉线后文件损坏 | 异常关机后 `/data/local/tmp` 里的文件可能变成**同样大小但全 0**，脚本每次都会重推并校验 md5 |
| 持久性 | 仅本次开机。重启即失效，需重跑（约 1–2 分钟） |
| SELinux | 被改成 permissive 并加载了一份修好的 policy，重启恢复 enforcing |
| 变砖风险 | 未改分区、未动 boot/verity，panic 只是重启，不会 brick |
| 副作用 | 每次成功会留下一个 `park` 住的 root 进程（oom_score_adj -1000），重启清理 |

## 6. 还没做的

- **持久化**：BL 锁死 + AVB，不能改 boot/分区；KernelSU/APatch 的 late-load 需要内核模块签名放行，本机不满足。所以目前只能"每次开机跑一次"。
- **当初的正题**：替换 Halo 的模型 / 让助手真正能操作系统。现在有 root 了，这条路才刚打开（改系统 App、授予 ASSISTANT role、装 priv-app 等）。这些都会改动系统状态，等你醒来确认方向再动。

## 7. 文件

- `get_root.ps1` — 一键脚本
- `root_tools/libhookfd.c` / `.so` — fd 重定位（关键修复）
- `root_tools/rootd.c` / `rootd` — root 守护进程
- `root_tools/ksud` — 被 root 脚本调用的载荷
- `root_tools/profile.bin` — 本机 PRIV1 profile（cred=0x780 / real_cred=0x778 / usage=0x40000000）
- `root_tools/lspriv_test` — LSPrivilege 的 `liblsprivilege.so`（244,088 B，可直接当可执行文件跑）