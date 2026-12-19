# 临时 Root：授权层 + 成功率报告（2026-12-16 夜间）

## 一页结论

| 项目 | 结果 |
|---|---|
| KernelSU LKM 路线 | **判死**：本机内核只导出 GKI 白名单里的 9801 个符号，KernelSU v3.3.2 的 LKM 需要 237 个外部符号，其中 **88 个本机根本没有**（commit_creds / prepare_creds / override_creds / selinux 内部函数等）。vermagic 没有被拦，但符号解析失败，insmod 报 No such file or directory。不可修复（缺的是内核导出，不是参数问题）。 |
| “可授权” | **已做出来**：`rootd v3` 白名单授权（按调用方 uid，SO_PEERCRED）+ 手机上的管理器 App「临时Root管理器」（org.temproot.manager）。528 个应用列表，点一行 = 授权/取消授权。未授权 uid 调 su 会被拒并记录请求。 |
| 一次成功率 | **≈50–62%**：等机器稳定（uptime≥180s 且 loadavg<3 连两次）后再动手：基线 4/8（50%），`kernelsnitch_collisions` 4→8 后 5/8（62.5%）。最终采用 collisions=8 的 profile。 |
| 失败模式 | 只有一种：`heap spray done` 之后进入 PI route 阶段时 panic → 自动重启（**可恢复，不变砖**）。重试即可，平均 2 次内成功。 |
| 现在的状态 | 手机此刻 **已有 root 在线**（trial 16 成功，rootd v3 在跑，su 可用，管理员绑定完好）。 |

---

## 交付物（本目录）

| 文件 | 说明 |
|---|---|
| `temproot-manager.apk` | 管理器 App（12685 B，已装到手机，uid 10441） |
| `root226/rootd` | rootd v3（14440 B，md5 6030CBD9E13E01D24D01C56DFD4E756E）：白名单授权版 |
| `root226/rootd3.c` | rootd v3 源码 |
| `root226/profile.bin` | 5.10.226 profile，已把 kernelsnitch_collisions 改为 8（md5 D3C6CE562788DF207982202EA466FB29） |
| `loop_run.ps1` | 电脑端：等稳定 + 推送 + 提权 + 验证，串行重试直到成功 |
| `measure.ps1` | 单次成功率测量脚本（重启→单次尝试→记录） |
| `管理器界面截图.png` | 管理器列表界面（528 应用） |
| `patch_profile.py` | 原地改 profile 数值的小工具 |

## 怎么用（睡觉后回来）

1. **重启后 root 会消失**（临时 root 本来就如此）。重新拿：电脑上跑 `loop_run.ps1`（会自动等 uptime≥180s 且 load<3，最多试 N 次，成功自动停）。
2. 拿到 root 后，打开手机上的 **「临时Root管理器」**：
   - 顶部显示 `rootd 在线 · 已授权 N 项 · 共 528 个应用`
   - **点一行 = 授权**（变绿 ✔，弹出提示「已授权: xxx」）；再点 = 取消授权
   - 名单保存在 `/data/local/tmp/rootd.allow`（重启不丢）
3. App 取 root 的方式：`/data/local/tmp/su -c "命令"`（未授权会被拒：`rootd: uid X is not authorised - grant it in the manager app`，`__DONE__ 126`，同时记一条请求到 `rootd.requests`）
4. 管理员的 uid 写在 `/data/local/tmp/rootd.admin`（当前 10441）。若管理器被卸载重装导致 uid 变化，需用 root 重写这个文件。

## rootd v3 设计要点

- 只监听 unix socket `/data/local/tmp/rootd.sock`（0666）；**原来的 TCP 127.0.0.1:2323 已删除**（否则任何 App 连 2323 就能绕过白名单）。
- `SO_PEERCRED` 取调用方 uid。放行条件：uid 0 / uid 2000(shell) / uid == rootd.admin / uid 在 rootd.allow 中；否则拒绝。
- 管理协议（只有管理员可调）：`ADMIN LIST` / `ADMIN GRANT <uid> <pkg>` / `ADMIN REVOKE <uid>` / `ADMIN REQUESTS` / `ADMIN CLEARREQUESTS` / `ADMIN WHOAMI`。
- 每个连接 fork 一个子进程处理（修掉了单线程 accept 时“su 里再调 su”的嵌套死锁；这个死锁今晚真的踩到过一次）。
- 数据文件：`rootd.allow`（uid pkg 行）、`rootd.admin`（管理员 uid）、`rootd.requests`（被拒记录）。

### 实测记录（白名单链路）

```
uid 10123 未授权 → "rootd: uid 10123 is not authorised ... __DONE__ 126"
ADMIN GRANT 10123 com.test → granted 10123 com.test
再试 uid 10123 → id -u = 0, __DONE__ 0
ADMIN LIST → 10123 com.test ; ADMIN REQUESTS → 10123 <ts> ; ADMIN REVOKE 10123 → revoked
管理器 uid 10441 → ADMIN WHOAMI → "uid 10441 admin 1" ✓
App 界面点击第 1 行 → 白名单写入 10006 ... → 该行变绿 ✔、顶部「已授权 1 项」；再点还原 ✓
```

## 成功率实验（今晚 16 次正式测量）

前置条件：reboot → `loop_run.ps1 -MaxTries 1`（内置 settle：uptime≥180s 且 loadavg<3 连两次 10s 才启动）→ 看是否一次成功。

| # | 开始 | profile | boot_ms | 结果 | 失败点 |
|---|---|---|---|---|---|
| 1 | 02:13 | coll=4 | 209047 | ✗ | W1 heap spray done 之后 panic |
| 2 | 02:17 | coll=4 | 235752 | ✓ | |
| 3 | 02:22 | coll=4 | 290974 | ✗ | W2 heap spray done 之后 panic（W1 已过） |
| 4 | 02:28 | coll=4 | 204906 | ✓ | |
| 5 | 02:32 | coll=4 | 219497 | ✓ | |
| 6 | 02:37 | coll=4 | 260142 | ✗ | W1 heap spray done 之后 panic |
| 7 | 02:42 | coll=4 | 286220 | ✗ | W1（内部重试 3 次后 ok）→ 仍 panic |
| 8 | 02:48 | coll=4 | 225080 | ✓ | |
| 9 | 02:54 | coll=8 | 321344 | ✗ | W1 heap spray done 之后 panic |
| 10 | 03:01 | coll=8 | 255699 | ✗ | W1 heap spray done 之后 panic |
| 11 | 03:06 | coll=8 | 255577 | ✓ | |
| 12 | 03:11 | coll=8 | 229355 | ✓ | |
| 13 | 03:16 | coll=8 | 341611 | ✗ | W2 heap spray done 之后 panic（W1 已过） |
| 14 | 03:23 | coll=8 | 215159 | ✓ | |
| 15 | 03:27 | coll=8 | 250012 | ✓ | |
| 16 | 03:32 | coll=8 | 229325 | ✓ | |

- 基线 coll=4：**4/8 = 50%**；coll=8：**5/8 = 62.5%**。样本太小，差距不显著；但 coll=8 没有变差，且理论上碰撞校验更严，故保留 coll=8。
- 另外今天夜更早的 3 次（00:13 / 01:43 / 02:05，coll=4）都是第一次就成功。
- boot_ms 与成败无明显相关（成功最早 204906，失败也有 209047）。
- 失败全部出现在 `heap spray done` 之后的 PI route 阶段：泄漏到的 mm_struct 不可靠 → 路由写错 → panic 重启。**没有变砖风险**（重启后设备正常，重试即可）。
- 加上 settle 门槛后成功率比早前（1/5~1/4）明显提高——早前失败多在机器刚启动负载高时动手。

## 注意 / 遗留

1. **没有在手机上一键 re-root 的入口**：仍需电脑 adb + `loop_run.ps1`。（LSPrivilege 那个 App 是带自己 profile 的；它按 release 精确匹配，里面没有 5.10.226 的条目，所以一打开就 panic——这是之前“开 lsp 就崩”的根因，未动它。）
2. 管理器只覆盖“授权”这一层；**不兼容**那种自己硬编码去找 `/system/bin/su` 的 root 管理类 App（本机 `/system` 不可写、AVB green，不能放 su 进去）。
3. `kernelsnitch_collisions=8` 的 profile 只做了 8 次测量，建议后续继续累积数据；若不满意可回退：`<WORKSPACE>\profile_bin_coll4.bak`（coll=4）→ 拷贝到 `root226\profile.bin` 即可。
4. 之前那个 DirtyFrag (df.root) App：它的 last_run.log 显示 EXPLOIT FAILED，没有动它。若之后想清掉它的残留，可再评估。
5. 设备当前: rootd v3 运行中、`/data/local/tmp/rootd.allow` 空、`rootd.admin`=10441、管理器已安装。