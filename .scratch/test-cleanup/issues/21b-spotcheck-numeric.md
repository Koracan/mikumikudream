# 21b: 抽读出来的实测带 / golden（B/C）

**What to build:** 按 `.scratch/test-cleanup/audit-03-spotcheck.md` §3、§4 的候选改下列模块；§7 抽读后留的不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc21b`（branch `test-cleanup/21b-spotcheck-b`）
**Files:** `tests/test_72_joint_limit_guard.py`、`tests/test_73_mode2_angular_guard.py`、`tests/test_79_physics_long_range.py`、`tests/test_10_whole_motion_fold.py`。其它文件禁止改。
**Depends on:** 无

- test_72 / test_73：实测带改成同一跑内相对关系或 Bullet / 资产盒子的规范界；不许保留"实测 × 倍数"。
- test_10：删两个实测常数与"最坏落在第 0 帧"；骨名 `左つま先` 是资产名，留；`pmx_ik_fold=off` 改成解析 `k=v`；"最坏"是否点名到骨若判不了，删并写清。
- test_79：删死常量 `VIOLATION_BUDGET` / `WORST_BUDGET_DEG` 与过期 docstring 第一句；删 `assertRaises(AssertionError)` 器械自检。
- 删除的行写清哪一面覆盖没了、重新立的条件。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_72*|test_73*|test_79*|test_10_whole_motion*' -j 2` 绿。
- [ ] 至少两条反证：整体放大但仍相对正确 → 绿；顺序/盒子反转 → 红；`pmx_ik_fold=on` → 红。
- [ ] 只改上述文件；`## Readings` 写清读数与判不了的面；提交并回报 branch + sha。
