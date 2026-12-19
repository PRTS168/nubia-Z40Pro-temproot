# 临时 Root 通用化：问题定位与方案推导（云电脑整理）

> 手机不在身边，本文只做推导和设计，不碰设备。回来后再按第 8 节清单执行。

## 0. 现象与已确认的事实

| 事实 | 数据 |
|---|---|
| 管理器勾选已落盘 | `rootd.allow`：`10222 bin.mt.plus`、`10359 com.a41probe.monitor`（你说的 mio 如果包名不是这个，回来对一下） |
| 白名单本身生效 | 用 uid 10222 的身份跑 `/data/local/tmp/su -c "id -u"` → 输出 `0` |
| App 从没连过 rootd | `rootd.requests` 里没有 10222 / 10359 的记录（只有之前的 10123） |
| 设备 PATH（init 的 environ） | `/product/bin:/apex/com.android.runtime/bin:/apex/com.android.art/bin:/system_ext/bin:/system/bin:/system/xbin:/odm/bin:/vendor/bin:/vendor/xbin` —— **没有 /data/local/tmp** |
| 各 PATH 目录 | `/system/xbin`、`/odm/bin` 不存在；`/system_ext/bin`、`/system/bin`、`/vendor/bin`、`/product/bin` 存在，都在只读分区（dm-verity、ro） |
| /system 挂载 | `mount | grep -w /system` 无输出 → `/system` 不是单独挂载点（system-as-root，在 `/` 上） |
| root 的权限 | CapEff=0x1ffffffffff（全部 capability，包括 CAP_SYS_ADMIN）→ 能 mount() |
| 现在的 su 不像“真 su” | ① stdout 会多打一行 `__DONE__ <rc>`；② 退出码恒 0；③ 只认 `-c cmd` / 单个参数，不认 `-v`、`-h`、`-s`、`--version`、`uid` 参数；④ `id` 输出 `uid=0(root) gid=580014464(u5800_a4464) groups=... context=u:r:kernel:s0`（gid/groups 不是 0，context 是 kernel） |

**结论：不是“授权不认”，是 App 根本找不到 su。**
App 请求 root 的通用做法：在 PATH 里找 `su`（或者硬编码检查 `/system/bin/su`、`/system/xbin/su`…）。我们只有 `/data/local/tmp/su`，不在 PATH 里，所以 App 直接判“无 root”，连我们的 socket 都不会连。
另外就算它找到了，我们那个 su 的 CLI 语义（打 `__DONE__`、退出码 0、不认 `-v`）也会被很多管理器/工具判成“不是正常 root”。

## 1. 正常管理器（Magisk / KernelSU）是怎么做到的

- **Magisk**：magiskd 常驻，用挂载（magic mount，v26 起用 overlayfs）把 `su` 等注入到 PATH 里的目录，所以 `su` 在世界里“存在”。
- **KernelSU**：内核里按 uid 授权 + 内核侧 overlayfs 合并模块；它甚至可以让未授权 App 看不到 su（ENOENT）。
- 共同点：**有一个系统级的挂载，让 PATH 目录里出现 `su`**。我们此前只是把文件放在 `/data/local/tmp`。

## 2. 为什么不能直接 mount：Android 的 mount namespace

- Android 10+ 用 Linux **mount namespace** 把 App 容器化：每个 App 进程有自己的 mount namespace（从 zygote 的 namespace 拷贝出来）。
- 只在 shell 里 mount，只有自己这个 namespace 看得到，App 看不到。
- 标准做法（Android 14 系统证书注入就是这么干的）：
  1. `nsenter --mount=/proc/<zygote>/ns/mnt -- mount ...` 改 zygote 的 namespace → 之后新 fork 的 App 继承；
  2. 再**对每个已在运行的 App 进程**逐个 `nsenter /proc/<pid>/ns/mnt` 注入，已运行的也能立刻看到。
- 推导：我们要写一个 `suinject` 小工具：
  - 遍历 `/proc/[0-9]*/ns/mnt`，`readlink` 按 inode 去重；
  - 每个 namespace：fork → `setns(fd, CLONE_NEWNS)` → 在里面 mount；
  - 先注入 zygote（zygote64/zygote），再注入所有现有进程；rootd 启动时跑一次，之后可周期补扫。
  - root 有 CAP_SYS_ADMIN，SELinux 目前是 permissive → 可行。

## 3. 让 su 出现在 PATH：overlayfs 叠加 /system/bin（首选）

不能写 /system（ro + AVB green，动不得）。用**用户态 overlayfs “magic mount”**：

```
mount -t overlay overlay \
  -o lowerdir=/system/bin,upperdir=/data/local/tmp/.suroot/up/<nsid>,workdir=/data/local/tmp/.suroot/wk/<nsid> \
  /system/bin
```

- upper 里只放一个 `su` 文件（我们编译的新 su，chmod 755，chown 0:0）。
- 挂完以后 /system/bin 的视图 = 原本所有文件 + su。原文件全在，什么也不删。
- 为什么选 /system/bin：App 硬编码检查 `/system/bin/su` 的最多，且它在 PATH 里（第 5 位）；/system_ext/bin 也可做备选。
- **每个 namespace 要用独立的 upper/work**（overlayfs 不允许同一个 upper 同时挂两次）；每份 upper 里就是那份 7KB 的 su 副本。
- 上线前要确认的事：
  1. `/proc/filesystems` 里有没有 `overlay`（GKI 5.10 一般有）；
  2. `/data` 挂载有没有 `noexec`（如果有，从 /data 的 upper 里 exec 会被拒 —— 那就得把 upper 放 tmpfs）；
  3. verify：`ls -l /system/bin/su`、从 App uid 跑 `env -i PATH=... su -c id`。
- 风险：全是内存态挂载，不写分区 → 不变砖；重启即消失。先只在自己的 ns 验证，再全量注入。

## 4. su 客户端要“像真的 su”（兼容清单）

必须重写（su2）：
1. **stdout 不打 `__DONE__` 标记**；**退出码 = 子命令真实退出码**（rootd 把 rc 传回）。
2. 参数兼容（App 常用）：
   - `su -c "cmd"`（和 `-c cmd`）✔
   - `su` 交互（stdin 逐行）
   - `su -v` / `--version` → 打版本串（如 `TMPROOT:1.0`）
   - `su -h` / `--help`
   - 接受并忽略：`-p`、`-l`、`-`、`-m`、`--mount-master`、`-s <shell>`、首参 uid（`su 0 cmd` / `su 2000 -c ...`）
3. **凭据规范化**：rootd 的 shell 子进程在 exec 前 `setgid(0)`、`setgroups(0)`、`setresuid(0,0,0)`，让 `id` 输出 `uid=0(root) gid=0(root) groups=0(root)`。（可选：setcon 到 `u:r:su:s0`，permissive 下试；失败就算）。
4. 未授权时的输出别露内部话术：给 `Permission denied`、exit 1（现在是英文 "rootd: uid ... not authorised"）。
5. 交互/管道：`-c` 模式尽量透传 stdin。

## 5. 管理器 UI 升级（对标正经管理器）

现在：LinearLayout + ListView，确实粗糙。目标：
- 顶部状态卡：root 状态 / SELinux / 已授权数
- 底部 tab：**应用 / 超级用户 / 模块 / 日志**
- 应用页：搜索框、每行 App 图标 + 名称 + 包名 + uid + Switch 开关
- 超级用户页：待授权请求（rootd.requests 已有 uid+时间戳，可补包名）+ 已授权列表
- 日志页：rootd 的操作记录
- 仍纯 Java 自绘（平台 Theme.Material），不加 gradle/androidx，工作量可控。
- 注意：PackageManager 列应用在 App 里被限制（上次只有 1 个）→ 仍用 rootd 读 `/data/system/packages.list`；图标用 try/catch 取，取不到给默认图标。

## 6. 模块（刷模块）能力推导

目标：能吃 KernelSU/Magisk 那一类模块 zip（`module.prop` + `system/` + `post-fs-data.sh` + `service.sh`）。
临时 root 没有内核态，但用户态也能模拟：

1. 管理器导入 zip → 解到 `/data/local/tmp/modules/<id>/`，读 `module.prop`（id/name/version/description）。
2. **挂载合并**：对 `/system` 做 overlay（lowerdir=/system，upperdir 里放模块的 system/ 文件），同样要按 namespace 注入；
   或者把模块文件塞进第 3 节那个 /system/bin 的 upper 思路，扩到整个 /system 的 upper。
   - overlayfs lowerdir 是目录（/system 在 `/` 的 rootfs 上），理论可行，回来实测。
3. **跑脚本**：`post-fs-data.sh`（挂载后立即）、`service.sh`（后台）用 rootd 的 sh 执行。
4. **状态保存**：重启后 root 没了模块自然也失效；把“已安装模块”留在 /data 里，下次 root 后 rootd 自动重新应用。
5. 安全提示：模块脚本是 root 跑，管理器要弹警告。

## 7. 边界与注意

- 所有挂载都是内存态，不改分区 → 不变砖；重启全清。
- 若 overlay upper 或 mount 写错，最坏是某个 namespace 的 /system/bin 视图异常 → 重启即恢复；先在 shell ns 验证再全量。
- 现有 rootd v3 白名单逻辑保持不动（它是对的）；改的是：加 suinject、换 su2、rootd 输出 rc 规范化。
- 授权流程语义不变：App → PATH 里的 su → 连 rootd.sock → 查 uid 是否在 rootd.allow → 放行/拒绝。

## 8. 回来后的执行清单（需要连手机）

1. 先确认 overlay 与 noexec：
   `adb shell "/data/local/tmp/su -c 'cat /proc/filesystems | grep overlay; mount | grep -E « /data | / »'"`（引号按实际写）
2. 写 `su2.c`（兼容 CLI、退出码、去标记）+ 改 rootd 子进程 setgid(0)/setgroups(0) + 写 `suinject.c`（遍历 ns + overlay）。
3. 先在自己 ns 试：`suinject --self` → `ls -l /system/bin/su` → `su -v` → `su -c id`。
4. 全量注入：`suinject --all` → `runas 10222 env -i PATH=... sh -c "su -c id -u"` → 看 MT 是否认 root。
5. 管理器 UI v2 → 模块系统。
