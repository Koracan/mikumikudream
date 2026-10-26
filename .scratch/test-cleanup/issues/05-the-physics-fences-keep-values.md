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

## Readings

### 改了什么（按 audit-03 §2.5 的条号）

- 第 2、3 条：`JointFallbackTest.test_the_reverse_proof_puts_the_byte_back_in_range` 删 `type byte is unavailable` 的 needle 与"把另一句 needle 喂回 `any_warning` 要求它红"的谓词自检；留 `type_byte == 0` 与 `mapping` 不以 `btGeneric6DofSpringConstraint (fallback)` 起头。`any_warning` 没有读者，删。
- 第 4、6 条：`test_bad_shapes_are_skipped_by_name`（原名 `..._with_the_consequence`）刚体名改成排序后比较（顺序不是产品目标）；警告只判"恰好一条点名该刚体"，删 `sphere radius must be > 0` / `box half extents must not be negative` / `capsule radius must be > 0 and height >= 0` / `the rigid body is skipped` 与两句后果。
- 第 7 条：`test_a_non_positive_mass_is_reported_as_immovable` 留 `built["mass"] == value` 与"恰好一条点名该刚体"的警告；删 `Bullet treats mass 0 as an immovable body (inverseMass = 0)` 与 `gravity and contacts will not move it`。
- 第 8b 条：`ReaderRefusalTest` 删 `cannot read model` 与 `nanoem rejected the file`；留 rc=1、拒绝时无报告、`NANOEM_STATUS_ERROR_MODEL_RIGID_BODY_CORRUPTED`。
- 第 10、11、12 条：`test_a_profile_frame_rate_is_the_single_source_of_the_step_seconds` 里 `dump_bones` 的 `step_seconds=` 改成取数值（`%.10g` 打印成什么形状都收），与 `report["run"]["step_seconds"]` 用同一个 1e-8 相对误差；删 `dt_text == "1/(60*2)"` 与 `the evaluator asked for step_seconds` 那一行的扫描。
- 第 14 条：删死常量 `UNREACHABLE_GUARDS` 与它上面那行理由。
- 第 15 条：`test_the_two_switches_refuse_impossible_values_by_name` 留退出码与被拒的开关名（`--sample_every` / `--bones` / `--frames` 这个标识符），删五条拒绝原话。
- 第 18 条：`test_each_validation_branch_fails_by_name` 留"点亮的条目数 == 期望条数"（第 17 条），每条改成点名它自己的 JSON 字段路径：`substeps.allowed` / `substeps.default` / `additional_damping.factor` / `additional_damping.linear_threshold_sqr` / `additional_damping.angular_threshold_sqr`；删整句。
- 第 19、20 条：`test_malformed_json_is_refused_with_the_line_and_column` 删七条解析器原话，留 rc=1；行列正则只取 `line (\d+) column (\d+)`，不再把后面的句子和进匹配。
- 第 23 条：`STAY_BELOW` / `MOVE_ABOVE` / `classify` 删掉，改成一个用例：同一变体内"该 STAY 的最大位移 < 该 MOVE 的最小位移"。`STIFF_ORDER_MARGIN` / `ANGX_ORDER_RATIO` 与 `rod_move` 返回的 pivot 距离在第四刀之后没有读者，一并删。

### 删了哪一面覆盖、重新立的条件

1. "跳过/拒绝的成因是否点明"判不了。形状跳过、mass 0、读侧拒绝、开关拒绝、profile 校验、JSON 解析器的理由今天只活在 `warnings` 与 `[FAIL]` 的句子里（`src/physics/bullet_physics_stepper_internal.h:246` 是 `vector<std::string>`，physics 报告没有 cause 格；h1 的 `why_skipped` 也只进 notes 的散文）。产品没有具名 cause / code 读数之前，判据只能判"点名了哪个刚体 / 哪个开关 / 哪个 JSON 字段"。重新立的条件：物理报告出现 `cause=` 或 `skipped[].cause` 这类具名格。
2. 四个入口的 dt 对账只剩两处。原来 bake / dump_bones / eval_probe / physics_probe 靠 `the evaluator asked for step_seconds` 那一句日志对账 dt；删掉之后 bake 与 eval_probe 没有 dt 数值可读，只留 rc=0 等于"这一跑没崩"，所以这两跑从该用例里删除。重新立的条件：bake / eval_probe 的答案里出现 `step_seconds` 数值。
3. 采样阈值（STAY < 0.05 / MOVE > 0.15、stiff 的 0.15 间距、angX 的 1.5 倍）不再作为判据：位移量随积分与阻尼合法变化。今天判的是顺序，不再判量级。
4. 拒绝与成因的措辞：任何一处换一句同义话都不再红（这是删掉的那一面）。

### 读数

- 改前（同一棵树 `7392e4b7`，exe sha256 `54f66d9ce089e5f9b9a6402eba9f25a6ea97562eaabb0e60386d7c9a0750531b`）：`mise run test --no-build --pattern 'test_78*' -j 2` → `cases=13 passed=13 failed=0 errored=0 skipped=0 unknown=0 => green`，读数 `build/test-results/20261026T133622Z-pattern-j2.txt`。
- 改后同一条命令跑了四趟，全绿：`20261026T133842Z-pattern-j2`、`20261026T134130Z-pattern-j2`、`20261026T134149Z-pattern-j2`、`20261026T134205Z-pattern-j2`，每趟 `cases=14 passed=14 failed=0 errored=0 => green`（13 条 + 新的位移排序用例）。
- 位移读数（同一跑 `--frames 150 --sample_every 10`，标号来自 `EXPECTED_CLASS`）：

```
zero   STAY max 0.0361192 < MOVE min 0.48827   {0: 0.0361, 1: 0.0361, 2: 0.4883, 3: 0.0322, 4: 0.0, 5: 0.0}
linY   STAY max 0.0321581 < MOVE min 0.448187  {0: 0.4482, 1: 0.4482, 2: 0.4883, 3: 0.0322, 4: 0.0, 5: 0.0}
stiff  STAY max 0.0321581 < MOVE min 0.201784  {0: 0.2018, 1: 0.4482, 2: 0.4883, 3: 0.0322, 4: 0.0, 5: 0.0}
tilt   STAY max 0.0321581 < MOVE min 0.422918  {0: 0.4906, 1: 0.4906, 2: 0.4883, 3: 0.0322, 4: 0.4229, 5: 0.0}
angX   STAY max 0.0361192 < MOVE min 0.211673  {0: 0.0361, 1: 0.0361, 2: 0.4883, 3: 0.4883, 4: 0.0, 5: 0.2117}
```

这五个数不是判据，只是"顺序成立"的现场记录；判据里没有任何绝对值。

### 反证（把一份捕获的读数改坏，产品源码与 `tests/` 都不动）

方法：把每个 `physics_probe` 的答案 JSON 与 `dump_bones` 的 stdout 各存一份，改坏后回放给同一个用例（器械是一次性的，不留在树里）。原始读数在改坏前自己先跑一遍：绿。

| 场景 | 怎么改坏 | 判据 | 结果 |
|---|---|---|---|
| 刚体名重排 | 把每份报告的 `rigid_bodies` 反序 | `test_bad_shapes_are_skipped_by_name` | 绿（四条形状各一条 `[T78] bad shape ...: one warning names 棒`） |
| 少一个刚体 | 从 `fence-sphere` 的报告里去掉一个非 `棒` 的刚体 | 同上 | 红：`Lists differ: ['支点'] != [] : sphere: the set of rigid bodies in the report is wrong (only 棒 should be missing)` |
| `step_seconds` 换写法 | 把 `dump_bones` 的 `step_seconds=` 改写成 `0.008333333333` | `test_a_profile_frame_rate_is_the_single_source_of_the_step_seconds` | 绿（`[T78] single source of dt: dump_bones and physics_probe both report 0.0083333333333333332`） |
| `step_seconds` 错一个量级 | 改写成 `0.0008333333333` | 同上 | 红：`0.900000000004 not less than 1e-08 : dump_bones recorded step_seconds=0.0008333333333, which is not 1/(60*2)` |
| 位移整体放大 | 把每份 `map-*` 报告里杆的位移绕第 0 帧放大 3 倍 | `test_the_type_byte_decides_whether_the_joint_moves` | 绿（顺序未变） |
| 顺序反转 | 把位移读数换成 `1000 - 位移` | 同上 | 红：`1000.0 not less than 999.511730448462 : zero: a joint that should hold still travelled 1000.0 while one that should move travelled only 999.511730448462` |

未决：`--bones 2` 的拒绝今天由 `src/operators/registry.cpp:180` 的开关校验给出（不是 physics_probe 自己），判据只认 `--bones` 这个标识符在答案里；要判"是注册表的校验拒的"还需要一个具名 code 格。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_78*' -j 2` 绿。
- [x] 四条反证：刚体名重排 → 绿；少一个刚体 → 红；`step_seconds=0.008333333333` → 绿；`step_seconds` 错一个量级 → 红；位移整体放大但 STAY/MOVE 顺序不变 → 绿；顺序反转 → 红。
- [x] 删掉的"成因是否点明"写清：产品没有具名 cause 读数之前判不了。
- [x] 只改上述文件；没有新测试文件。
- [x] 提交到分支，回报 branch + sha + 原始读数。
