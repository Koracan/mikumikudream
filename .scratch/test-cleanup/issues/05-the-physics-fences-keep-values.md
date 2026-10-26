# 05: 物理栅栏判据只留状态、枚举、排序与数值

**What to build:** 按 `audit-03.md` §2.5 的第 2、3、4、6、7、8、10、11、12、14、15、18、19、20、23 条改 `tests/test_78_physics_fences.py`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc05`（branch `test-cleanup/05-physics-fences`）
**Files:** 只改 `tests/test_78_physics_fences.py`。
**Depends on:** 无

- 删警告/拒绝/解析器消息的散文 needle 与谓词自检（`type byte is unavailable`、形状成因、mass 两句、`cannot read model` / `nanoem rejected the file`、开关拒绝原话、profile 校验原话、七种 JSON 解析器原话）。
- 保留退出码、`status`、枚举 `NANOEM_STATUS_ERROR_MODEL_RIGID_BODY_CORRUPTED`、刚体名/条数、`mass`、`shape`、JSON 行/列值。
- 刚体名比较改成排序后的集合，不再要求顺序。
- `dump_bones` 的 `step_seconds=` 改成解析数值，与 `report["run"]["step_seconds"]` 同一个相对误差；删 `dt_text == "1/(60*2)"`。
- 删死常量 `UNREACHABLE_GUARDS`。
- `STAY_BELOW` / `MOVE_ABOVE` / `STIFF_ORDER_MARGIN` / `ANGX_ORDER_RATIO` 改成同一跑内的相对排序（该 STAY 的位移 < 该 MOVE 的位移），或从规范取边界；不要用实测出来的绝对值。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_78*' -j 2` 绿。
- [ ] 四条反证：刚体名重排 → 绿；少一个刚体 → 红；`step_seconds=0.008333333333` → 绿；`step_seconds` 错一个量级 → 红；位移整体放大但 STAY/MOVE 顺序不变 → 绿；顺序反转 → 红。
- [ ] 删掉的"成因是否点明"写清：产品没有具名 cause 读数之前判不了。
- [ ] 只改上述文件；没有新测试文件。
- [ ] 提交到分支，回报 branch + sha + 原始读数。
