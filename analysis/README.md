# analysis/ 说明

本目录是 5.10.198 → 5.10.226 两个内核偏移/profile 推导使用过的研究与辅助脚本。全部来自当时的实测目录，
已**把本机绝对路径替换为相对路径（`.`）或占位符**、删除个人序列号与主机名；脚本保留原样逻辑以便复现思路。

## ghostlock_5.10.198/

5.10.198 阶段（2026-12-13 ～ 12-15）的全部辅助脚本（约 45 个 `.py`）+ 配置文件 + `src/`。

- `src/`：Rust 版 profile 推导工具（`analysis.rs`、`derive.rs`）、`PROFILE_SCHEMA.md`（PRIV1 格式说明）与 `kernel-5.x.template.conf`。
- 关键脚本：
  - `pi_verify.py` — 在反汇编/内核镜像里核对 PI 链四个偏移（`pi_lock`/`pi_waiters`/`pi_top_task`/`pi_blocked_on`），并做符号解析
  - `check_offsets.py` — 从 `boot_b_current.img` 解出内核并生成/校对 `Image.bin` 与各符号偏移
  - `make_profile.py` / `finalize.py` — 生成 5.10.198 的 PRIV1 profile（`device_5.10.198.conf`、`profile_raw.conf`）
  - `offsets.json` — 5.10.198 符号偏移快照（`init_task`、`init_cred`、`root_task_group`、`security_hook_heads`、`selinux_enforcing` 等）
  - 其余 `find_*`、`probe*`、`scan*`、`xref*`、`dump*`、`dis*` 为定位结构体/符号时的探查小脚本
- 运行前提（**未随仓库提供**，需自行从对应机型固件/第三方提取）：
  - `Image.bin`：从 5.10.198 `boot_b_current.img` 解出的 raw 内核镜像
  - `boot_b_current.img`：对应机型的 boot 分区镜像
  - `lspriv/liblsprivilege.so`：第三方 LSPrivilege 的库（`apk_x/` 目录已脱敏为 `./lspriv/`）
  - `dis_full.txt` 等反汇编中间文本
- 运行方式：`cd analysis/ghostlock_5.10.198` 后 `python <script>.py`（脚本里的 `.` 相对当前目录）。

## kernel_5.10.226/

5.10.226 阶段（2026-12-15 ～ 12-19）重建 profile 与核验用的脚本。

- `verify226.py` — 在 5.10.226 内核镜像/符号中逐项核对偏移
- `map_offsets.py`、`geom_diff.py`、`func_diff.py`、`stream_diff.py`、`cred_layout.py` — 定位/比对两版内核函数几何、cred 布局、符号差异
- `gen_profile.py` — **生成 5.10.226 profile**：用 5.10.198 的基线值做字节回环校验（必须 `IDENTICAL`），再替换 10 项符号偏移、3 个 cred 引用镜像地址、`task_struct.seccomp`（0x790 → 0x848）与 `kernelsnitch_collisions`（4 → 8），写出 `profile_226.bin`
- `parse_profile.py` / `patch_profile.py` — 解析 PRIV1 profile 全部字段 / 原位修改单个 u64 字段
- 其余 `scan_*`、`sync_*`、`xref_addr.py`、`find*`、`dump*`、`ptrfind.py`、`parse_scan.py`、`scan_trig_actions.py` 为辅助探查脚本

### 重新生成 5.10.226 profile

```powershell
cd analysis\kernel_5.10.226
python gen_profile.py       # 读取 ../../profiles/5.10.198/profile.bin，回环校验后写出 profile_226.bin（1910 B）
python parse_profile.py ..\..\profiles\5.10.226\profile.bin   # 对照成品逐字段查看
```

生成结果的 MD5 应为 `c87f6e1581a59eab74a771679657e6f7`；5.10.226 的 10 项偏移与 cred 引用镜像见 `gen_profile.py` 的 `new_offset` / `new_ref` 字典，
也完整写在 `docs/CVE-2026-43499_5.10.226_重建与提权报告.md`。

## measurement_history/

成功率测量/循环重试的历史 PowerShell 脚本（`loop_run.ps1`、`run226.ps1`、`verify_run.ps1`、`measure.ps1`）。
它们早于最终主流程 `scripts/pc_root.ps1`，路径已脱敏为占位符，仅作研究记录参考，不保证直接运行。

## 安全提醒

这些脚本大多只读（解析镜像/反汇编/打印偏移），`patch_profile.py` 会写文件；`measure*.ps1` 会重启设备。
请在授权设备与隔离环境中使用。