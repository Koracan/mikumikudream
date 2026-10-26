# 21b: 抽读出来的实测带 / golden（B/C）

**What to build:** 按 `.scratch/test-cleanup/audit-03-spotcheck.md` §3、§4 的候选改下列模块；§7 抽读后留的不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc21b`（branch `test-cleanup/21b-spotcheck-b`）
**Files:** `tests/test_72_joint_limit_guard.py`、`tests/test_73_mode2_angular_guard.py`、`tests/test_79_physics_long_range.py`、`tests/test_10_whole_motion_fold.py`、`benchmarks/long_range_bake_magnitude.py`（验收时补进来：只改它的文字，判据与常量不动）。其它文件禁止改。
**Depends on:** 无

- test_72 / test_73：实测带改成同一跑内相对关系或 Bullet / 资产盒子的规范界；不许保留"实测 × 倍数"。
- test_10：删两个实测常数与"最坏落在第 0 帧"；骨名 `左つま先` 是资产名，留；`pmx_ik_fold=off` 改成解析 `k=v`；"最坏"是否点名到骨若判不了，删并写清。
- test_79：删死常量 `VIOLATION_BUDGET` / `WORST_BUDGET_DEG` 与过期 docstring 第一句；删 `assertRaises(AssertionError)` 器械自检。
- 删除的行写清哪一面覆盖没了、重新立的条件。

## Readings

### 改了什么（按 audit-03-spotcheck §3 / §4 的行号）

- test_72（§3 第 1 行）：删 `ALLOWANCE_UNITS = 1.0` 与 `POSED_FIXTURE_ALLOWANCE = 6.0`，余量改成 `EXCESS_RATIO = 2.0 × D`，D 是 `pmx_limits.scale_diagonal(model)`（PMX 字节独立读出的骨架静置包围盒对角线，与 test_65 的上界同一个形状）。四个臂共用同一个上界；控制臂那条 `0.6 × allowance` 仍相对这个上界，所以它判的是"离上界还有多远"，不再是"离实测值还有多远"。`measure()` 不再收 allowance 参数，上界与 D 一起进读数。
- test_73（§3 第 2 行）：删 `ANGLE_ALLOWANCE_DEG = 15.0`、`REST_BUDGET_SAMPLES = 130`、`REST_BUDGET_WORST_DEG = 25.0`、`STEADY_SLACK_SAMPLES = 8`。越界定义改成"相对转角离开资产声明的盒子"（`excess > 0`，零容差）；判据只剩三种形状：同一跑内两臂相对（暂态的越界样本数：默认预滚臂严格少于关掉预滚臂）、稳态的"预滚不许让它变多"（去掉 8 条松弛）、以及规范硬界 `HALF_TURN_DEGREES = 180.0`（角限位域 [-π, π]，每个窗口的最坏值都要在它之内）。`test_the_same_window_is_red_with_the_preroll_switched_off` 并进暂态那条（它判的就是那条的另一臂）；`assert_control_arm`（死代码，最后一个读者是 130/25 那份预算）一并删。
- test_79（§3 第 3 行 + §8.4）：删死常量 `VIOLATION_BUDGET` / `WORST_BUDGET_DEG`、docstring 第一句预算读数、`assertRaises(AssertionError)` 那条自检；`worst_deg > ANGLE_ALLOWANCE_DEG` 换成规范半转硬界；用例名改成 `test_the_reading_sees_the_known_bad_seeding`（"turns red" 是相对 15 度阈值说的，阈值没了）。
- test_10（§4 第 7、8 行）：删 `LEGACY_DRIFT_UNITS` / `LEGACY_DRIFT_DEGREES` / `LEGACY_DRIFT_FRAME` 三个常数与"最坏落在第 0 帧""量级恰是那三个数"的三条断言；`assertIn("pmx_ik_fold=off", ...)` 改成解析 `collapse.output:` 那行的 `k=v` 再判 `pmx_ik_fold == "off"`；比姿势时跳过被接手的那一帧，于是这条判据判的正是它名字说的"未接手的帧"。骨名 `左つま先` 留。

### 删了哪一面覆盖、重新立的条件

1. test_72 的 1.0 单位余量能拦"越界 1.1 单位"这一级；换成 2 D 之后只在"越界到了模型自身尺度"那一级才红。判不了的面：没有产品自报的关节残差读数之前，多大算越界只能是量出来的带。重新立的条件：`bake` 的 `[PHYSICS]` 行或 manifest 出现具名的 joint residual 格。
2. test_73 静置臂那条预算（130 样本 / 25 度）是个 ratchet：它压的是"尾巴被世界地面托住"这个已知残差（今天 0..120 的 4235 个样本里 710 条越界、最坏 22.838 度），不是产品承诺。判不了的面：这份残差多大算可接受，产品没有声明。重新立的条件：产品报一份具名的残差预算，或那个残差被另一张票修掉（此后可改回零容差的"盒子之内"）。
3. test_73 的"最坏值"不再参与相对判据：跨子步 1 时预滚臂的最坏（56.540 度）反而高于关掉那一臂（51.014 度），这不是产品坏，是"最坏落在哪一根骨"随解算顺序换人。留下的相对关系只数样本，量级由上一条的规范半转硬界兜。
4. test_79 的"越界超过 15 度"那半在阈值删掉后由"越界样本非空"蕴含（`excess > 0` 即越界），故删；换上的是半转硬界——它不是自证，能被资产副本打红（见反证 6）。
5. test_10 的"最坏正好落在 左つま先"留着：它是夹具 `single-leg-ik.pmx` 腿链末端那颗骨的名字，折叠开关两臂分别跑时最坏都落在它上面（反证 11 的 `on` 臂也落在它上面），所以它是资产 + 结构的读数，不是这一跑的量级。删掉的是"最坏落在第 0 帧"与两个量级常数——合法的解算顺序 / 子步变化会让那一格挪帧（`on` 臂就落在第 12 / 19 / 25 帧）。

### 读数

- 改前（树 `75a5fd83`，exe sha256 `9f62c62a7332b663d72454a406225d0a0ad7eaecfffee44331b8da27e18b69ff`）：`mise run build` 后 `mise run test --no-build --pattern 'test_72*|test_73*|test_79*|test_10_whole_motion*' -j 2` → `cases=28 passed=28 failed=0 errored=0 skipped=0 unknown=0 => green`，读数 `build/test-results/20261026T151242Z-pattern-j2.txt`。
- 改后同一条命令跑了三趟，全绿：`20261026T152304Z`、`20261026T152917Z`、`20261026T153114Z`，每趟 `cases=27 passed=27 failed=0 errored=0 skipped=0 unknown=0 => green`。27 = test_10 8 条 + test_72 6 条 + test_73 5 条 + test_73_vmd_physics_byte 6 条（被同一条 pattern 选中，没动）+ test_79 2 条；比改前少的那一条是并进暂态的 test_73 反证用例。
额外一趟在提交之后（树 `e0cd7aa0`，dirty=no）跑同一条命令：`20261026T153410Z-pattern-j2` -> green 27/27。
顺带窄跑了一遍 `test_80_asset_policy`（它点名 test_72 / test_73 的两个类，并判它们在缺资产时要红）：3/3 绿，读数 `build/test-results/20261026T153540Z-pattern-j2.txt`。
- test_72 四臂最坏越界（单位 / 占 D，同一对 `--profile stable --substeps 2`）：真资产 posed 0.263 / 0.010 D、真资产 rest 0.182 / 0.008 D、样机 posed 盒 1.846 / 0.512 D（分离量 4.218 / 1.170 D）、样机 rest 0.113 / 0.031 D。上界 2.0 D = 真资产 51.105 单位、样机 7.211 单位；第一帧那条前提（起始姿态本身不是越界）真资产 0.181–0.197 单位、样机 1.270 单位。
- test_73 越界样本（`--profile stable --substeps 2`）：暂态 0..8 预滚 69/315（最坏 14.309 度）对关掉 152/315（最坏 38.081 度）；稳态 9..120 818/3920 对 1554/3920；静置臂 0..120 710/4235（最坏 22.838 度）。
- test_73 跨子步（同样两条臂、同样窗口）：子步 1 暂态 81/174、稳态 990/1885；子步 4 暂态 62/159、稳态 661/1324。样本数比 0.39–0.53，三种子步都过。
- test_79 已知坏那臂（0..120 + `--preroll 0,0`）：越界 65/175、最坏 24.933 度（半转硬界内）。
- test_10 反证臂（`--pmx_ik_fold off`，只接手第 12 帧，比姿势时跳过第 12 帧）：`左つま先` 漂 0.564432408 单位、`左ひざ` 转 94.6731237 度（这两条数只是现场记录，判据里没有它们）。

### 反证（改捕获读数 / 资产副本，产品源码与 tests/ 都不动）

方法：`build/scratch-t21b/` 下的一次性脚本把已经跑出来的 `--ground-truth` 读数读进来，或把 bake 换一个同样合法的 CLI 参数再跑（`--substeps 1|4`），然后把这些读数喂回模块自己的判定函数（`t72.measure` / `t72.assert_criterion` / `t72.assert_control_arm` / `t73.measure` / `t73.assert_out_of_box_less` / `t73.report` / `t10.self_report_fields` / `t10.compare_poses`）。器械是一次性的，已删，不入库。

| # | 场景 | 怎么改坏 | 判据 | 结果 |
|---|---|---|---|---|
| 1 | test_72 整体放大但仍相对正确 | 真资产两臂每根骨的平移读数 ×5（0.010 D → 0.051 D） | `test_the_real_asset_tail_leaves_its_boxes` / `..._rest_start...` | 绿（上界 2 D 之内） |
| 2 | test_72 盒子反转 | 每个关节的 B 侧宿主骨平移 +3 D（两只刚体被撕开三个模型尺度） | 同上 | 红：`76.321 not less than 51.105 : posed detached: the first frame is already 76.321 units out of range`；样机那臂 `10.710 not less than 7.211` |
| 3 | test_72 换一种同样正确的实现 | 两条臂都用 `--substeps 1` 重跑（产品已声明的开关） | 同上 | 绿 |
| 4 | test_73 顺序反转 | 把关掉预滚那一臂的读数喂给"更好"那一侧 | `test_the_start_transient_leaves_its_boxes_less_with_the_preroll_than_without_it` | 红：`152 not less than 69 : the better arm has 152 samples out of their boxes and the worse arm 69` |
| 5 | test_73 换一种同样正确的实现 | 两条臂各用 `--substeps 1` / `--substeps 4` 重跑 | 暂态那条 + 稳态那条 | 绿（81 对 174、62 对 159；稳态 990 对 1885、661 对 1324） |
| 6 | test_73 盒子反转（规范硬界） | 资产副本里每个关节的角盒整体挪 200 度，读数不动 | `report()` 的半转硬界（静置臂那条也走它） | 红：`214.309 not less than 180.0 : the worst sample is 214.309 degrees out of its box, past the half turn` |
| 7 | test_79 读数空转 | 把已知坏那臂的旋转读数摊平成单位矩阵 | `test_the_reading_sees_the_known_bad_seeding` | 红：`0 not greater than 0 : ... has not one out-of-range sample => the reading is vacuous` |
| 8 | test_79 盒子反转 | 资产副本的角盒挪 200 度 | 同上（半转硬界） | 红：`228.546 not less than 180.0 : the worst value 228.546 degrees is past the half turn` |
| 9 | test_79 换一种同样正确的实现 | 已知坏那臂用 `--substeps 4` 重跑 | 同上 | 绿 |
| 10 | test_10 折叠关掉（本条自己的正控） | 照常 `--pmx_ik_fold off` | `test_without_the_fold_the_untouched_frames_drift` | 绿；`collapse.output` 那行 `pmx_ik_fold=off`，未接手帧最坏 `左つま先` 0.564432408 单位 / 94.6731237 度 |
| 11 | test_10 `pmx_ik_fold=on` | 同一条流水线改 `--pmx_ik_fold on` | 同上 | 红两处：`'on' != 'off'`（k=v 那一格）；`2.329e-07 not greater than 0.5`（未接手帧不再漂）与 `4.766e-05 not greater than 90.0` |

### 补一刀：benchmark 头注释（验收时加进来的那个文件）

- 原因：`benchmarks/long_range_bake_magnitude.py` 的头注释仍说 test_79「继续判越界样本数、最坏值、以及它自己那一段仪器自证」——这三样在本票之后都不在了（前两句说的是 130 / 400 那批预算，仪器自证是本票删的）。
- 改了什么（只有文字：docstring、注释、消息字符串、`bench_item` 的声明文字；判断与常量一条没动）：头注释那句改成 test_79 今天真正判的两样（这一跑的输入与跨度、以及仪器在一份已知更坏的播种上读到越界，量级由规范半转硬界兜），并写明那份预算读数与死常量已随本票从那个模块删掉；`TIME_BUDGET_SECONDS` 的来历、反证臂喂的那个形状、控制臂与反证臂的 `what` 文字、以及三条判词里「围栏自己的原话 / 围栏自己的预算」这类已经无处可指的说法，一起改成「当初那条围栏点名要抓的形状」「本项接过来的预算」。
- 没有改的：两条臂怎么量、`magnitude_problems` 怎么算、`TIME_BUDGET_SECONDS = 120.0`、`bench_item` 的四个参数结构、逐字命令行那一格与真命令的对账。
- 验证：`python -m py_compile benchmarks/long_range_bake_magnitude.py` 通过；这个模块没有 `--help`（给它 `--help` 会直接跑那一项），所以按它的正规入口跑了一遍：`python benchmarks/run_bench.py --_item long_range_bake_magnitude:long_range_bake_magnitude` → rc=0。读数里 `control_arm` 绿（长臂 8908.5 ms，是 120000 ms 预算的 7.4%；两条臂之差 −679.3 ms），`counter_proof_arm` 照旧红（喂成十分钟 ⇒ 590412.2 ms 越预算），`item_argv` 仍按声明拼出。登记表标记与 `BENCH_ITEMS` 那一项的对账（收集器读 AST）也照旧成立——那是这次唯一碰过字面量的地方。

### 未决

1. test_10 的 `0.5` 单位 / `90` 度两个地板仍在（审计 §4 第 7 行裁为"同一跑内的相对量级"）：今天读数 0.564432408 / 94.6731237，只剩 1.13× / 1.05× 余量。本票按裁不动；要统一的话可以换成"远超同一条比较的容差（1e-4 / 1e-3）"的噪声地板。
2. （已了）`benchmarks/long_range_bake_magnitude.py` 的头注释曾仍说 test_79"继续判越界样本数、最坏值"；验收时把那个文件加进 Files，只改文字、判据与常量没动，见上一节。
3. test_72 的 2 D 上界是一条"崩坏才开始红"的射线（真资产 51 单位）。想更紧只差一份产品自报的关节残差读数（见"删了哪一面覆盖"第 1 条），但那需要产品面新读数，不在本票射程。
4. test_73 静置臂那份残差（710/4235、最坏 22.838 度）现在只由半转硬界兜着，等于放掉了 ratchet；它属于"稳态残差是另一张票的缺陷"那一族，本票只记录不修。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_72*|test_73*|test_79*|test_10_whole_motion*' -j 2` 绿。
- [x] 至少两条反证：整体放大但仍相对正确 → 绿；顺序/盒子反转 → 红；`pmx_ik_fold=on` → 红。
- [x] 只改上述文件；`## Readings` 写清读数与判不了的面；提交并回报 branch + sha。
