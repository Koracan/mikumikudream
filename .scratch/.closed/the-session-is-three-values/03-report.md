# 票 03 报告：判据面清空

基线 `d1fbc057`（main 已并入票 02），分支 `stageii/03-the-tests-lose-their-subject`，独立 worktree `.dsh/wt/03`。

判据面：271 个 `test_*.py` 模块 / 2,021 个 case → 77 个模块 / 579 个 case。
删掉 194 个模块 / 1,442 个 case，其中 187 个是票面点名的九组、7 个是"留下的模块红了"。

## 一、删除清单逐组数量

按 `03-inventory.md` 的分组整批删，不改造：

| 组 | 组内模块 | 删掉 | 留下 | 删掉 case |
| --- | --- | --- | --- | --- |
| 命令行与端口 | 15 | 15 | 0 | 124 |
| 会话形状与声明面 | 23 | 23 | 0 | 144 |
| 答案与读数 | 23 | 23 | 0 | 87 |
| 闸门与拒绝 | 8 | 8 | 0 | 41 |
| 史与撤销 | 5 | 4 | 1（`test_431`） | 34 |
| 物理与烘焙 | 8 | 8 | 0 | 64 |
| 编辑与写门 | 22 | 21 | 1（`test_427_a_saved_project`） | 204 |
| 视图与帧键 | 73 | 72 | 1（`test_428`） | 585 |
| 宿主与运行方式 | 13 | 13 | 0 | 126 |
| 合计 | 190 | 187 | 3 | 1,409 |

九组的总数是 190，其中三个是留着的承诺（`test_427_a_saved_project_opens_on_its_own_identity`、
`test_431_the_checkpoint_writes_the_history`、`test_428_the_range_shrinks_and_the_cursor_stays`），
所以实际移走的文件是 187 个。

## 二、留下的模块里，有 7 个红在"它的前提已被删掉的那一侧"

票说"若有红，只许是红在已消失形状上的模块，删掉它并点名，不许修、不许改造"。留下的 84 个模块里
有 7 个在 import 时或第一臂就撞上已删的模块：它们**读的东西**是从被删模块里借来的，改它的字节就是
改造，所以按票的规矩删掉。每一个都记下它借的是谁：

| 模块 | 原组 | case | 它借的东西 |
| --- | --- | --- | --- |
| `test_108_the_packaged_texts_say_what_an_ordinary_answer_carries` | 环境与打包 | 2 | `from test_13_gui_shell import run_gui` |
| `test_118_the_packaged_texts_say_which_copy` | 环境与打包 | 1 | 同上（`run_gui`） |
| `test_170_the_standard_asset_through_both_renderers` | 外部参照与夹具 | 6 | `test_28_gui_screenshot.png_pixels`、`test_162_the_material_segments_of_an_instance.read_text / read_nullable_index` |
| `test_80_asset_policy` | 外部参照与夹具 | 3 | `PHYSICS_MODULES` / `LAMB_CONSUMERS` / `CONTROL_MODULE` 三张表点名的 `test_65_physics_in_the_window`、`test_63_export_baked_vmd`、`test_70_atomic_bake_products` |
| `test_141_the_counter_proofs_are_arithmetic` | 机器自检与工具链 | 2 | `test_102_command_phases` 的相位表（`PHASE_NAMES` / `CALLS_KEY` / `fold` / `the_window_half_names_money_problems` 等 7 个名字） |
| `test_141_the_sources_say_it` | 机器自检与工具链 | 4 | `test_82_i18n_catalog` 的文本目录（`CATALOG` / `CATALOG_RULES` / `read_catalog` 等 11 个名字） |
| `test_140_the_criteria_take_no_time` | 机器自检与工具链 | 15 | `EXEMPT_SITES` / `TEXT_TRAPS` / `DoctoredCopyTest.VICTIMS` 三处都只剩 `test_122_the_beat_clock_keeps_its_schedule`：删了它，那条判据的豁免面与文本陷阱面就是空的，反证那一半没有对象 |

结果是：环境与打包 15 → 13、外部参照与夹具 20 → 18、机器自检与工具链 46 → 43、三条承诺 3 → 3。

这里判的分界线：一条判据**自己的用例**（它读哪个 helper、哪张产品表）借了被删模块的东西 ⇒ 删；
跑测试的机器**登记表**点了一个不存在的文件 ⇒ 按票的第四条改登记（判法一个字不动，逐条见第六节）。

## 三、留下的清单与理由

- 三条承诺（一字未动，`git diff` 为空）：
  - `test_427_a_saved_project_opens_on_its_own_identity`（9 case）：同一份内容同一份字节，从算子调用口进。
  - `test_431_the_checkpoint_writes_the_history`（1 case）：一步一层作用域。
  - `test_428_the_range_shrinks_and_the_cursor_stays`（10 case）：撤销之后姿态与画面各自回到删之前那两枚 sha256。
- 环境与打包 13、外部参照与夹具 18：它们判的是随包产物、随包文本、oracle 与真 MMD 的样本，不判会话的形状。
- 机器自检与工具链 43：判的是跑测试的机器（runner 的块 / 档 / 读数 / 停滞 / 锁 / 子树）、读数机器、
  `mise` 三个入口、bench 那台机器与仓库自己的文本规则，不是产品面。
  这一档在今天这条分支上是 `mise run test --tier self-test` 的全部内容，删成 0 个就等于把这一档删掉。

## 四、前后读数

模块与 case（静态数，与跑出来的 `[RUN]` 逐格相同）：

| 口径 | 前 | 后 |
| --- | --- | --- |
| 收集到的 `test_*.py` | 271 | 77 |
| 收集到的 case | 2,021 | 579 |
| fast 档 | 212 个模块 / 1,484 case | 26 个模块 / 134 case |
| full 档 | 227 个模块 / 1,623 case | 34 个模块 / 196 case |
| self-test 档 | 44 个模块 / 398 case | 43 个模块 / 383 case |
| `tests/` 下的支撑模块 | 34 | 27（删 9、加 2） |
| 器械（`tests/*.cpp`、`tests/*.h`） | 21 + 1 | 1 + 0 |

跑出来的 `[RUN]` 行：

```
[RUN] tier=fast jobs=7 elapsed=10.8s cases=134 pass=134 fail=0 error=0 skip=0 unknown=0
[RUN] tier=full jobs=7 elapsed=237.8s cases=196 pass=196 fail=0 error=0 skip=0 unknown=0
[RUN] tier=self-test jobs=7 elapsed=145.5s cases=383 pass=383 fail=0 error=0 skip=0 unknown=0
```

三档读数文件：`build/test-results/20261112T124801Z-fast-j7.txt`、
`build/test-results/20261112T125730Z-full-j7.txt`、`build/test-results/20261112T124734Z-self-test-j7.txt`。

## 五、三条承诺今天由谁看

- 同一份内容同一份字节：`test_427_a_saved_project_opens_on_its_own_identity`，9 case，只走算子调用口。
- 一步一层作用域：`test_431_the_checkpoint_writes_the_history`，1 case，读产品自报的检查点读数。
- 撤销之后姿态与画面字节一致：`test_428_the_range_shrinks_and_the_cursor_stays`，10 case，它的第三臂。

三条都留着整块、没有改造，都从算子调用口进；这一轮没有新增任何判据。

## 六、票面没算到的连带

票把"删模块"写成一件文件级的事，实际它牵三条边，每一条都当场变红，所以一并处理：

1. 留下的模块 import 了被删的模块。`gui_environment()`（"窗口程序在哪、它要的 <Qt>/bin 在哪"）与
   "无窗口宿主怎么起 / 怎么读它印的那一行"这两件器械分别住在 `test_13_gui_shell`、`test_59_window_wiring`
   与 `test_133_the_first_windowless_host` 里，而三条承诺经 `control_port_support`、`windowless_host_support`
   一路用到它们。所以这两件器械搬进了新的支撑模块（`tests/gui_shell_support.py`、
   `tests/windowless_host_launcher.py`，原文照搬），两个支撑模块的 import 行跟着改。
   另有 4 个机器自检模块与 11 个 bench 待测项从被删模块借器械，import 行按新家改（见下）。
2. 器械有消费者不是被删的模块。`tests/test_12_motion_sampler_key_order.cpp` 被留下的 `test_12_key_order`
   执行，所以它和它在 `src/eval/CMakeLists.txt` 里的目标一起留着；其余 17 个器械目标从
   `src/*/CMakeLists.txt` 连根删掉，3 个 witness 与 `no_session_lender.h` 跟着删。
3. 登记表不止票里点的那两张。除了 `run_all_collect.py` 的三张表与 `window_ledger.py` 的四张表，
   还有三处会因"登记了但文件不存在"当场红：`test_85_link_determinism_flag` 的 `EXTRA_LINKED_EXES`、
   `tools/check_sha256_implementations.py` 的 `EXEMPTIONS`、`test_run_all_tiers` / `test_run_all_blocks` /
   `test_run_all_bench_machine_face` / `test_run_all_subtree` 里写死的模块名与 import。

改动逐条（非 .md 文件）：

- 登记表：`run_all_collect.py`（`FULL_TIER_ONLY` 15 → 8，删掉 7 条点名已删模块的；`SELF_TEST_ONLY` 44 → 43，
  删掉 `test_140`；`PACKAGE_STAGE_CONSUMERS` 7 条一条没动——它点名的 7 个都还在）。
- `window_ledger.py`：`WINDOW_COLD_START_BUDGETS` 107 → 1、`WINDOW_HOST_REASONS` 107 → 1（只剩 `test_428`）、
  `WINDOWLESS_HOST_MODULES` 10 → 0、`WINDOW_HOST_CLASSES` 2 → 1（`packaged-artifact` 没有一行用它了）。
- `test_85_link_determinism_flag.py`：`EXTRA_LINKED_EXES` 19 → 2（`mmdm_io_selftest.exe` 与
  `motion_sampler_key_order_test.exe` 还在）。
- `tools/check_sha256_implementations.py`：`EXEMPTIONS` 7 → 2（删掉的 5 条点的文件都不在了）。
- `test_run_all_tiers.py`：归一化那一臂的模块名 `test_84_api_json_exit` → `test_02_dsh_root`。
- `test_run_all_blocks.py`：`DECLARING_MODULE` `test_133_the_first_windowless_host` → `test_06_portable_package`；
  "整棵判据树"的地板 100 → 50（今天 77 个模块）。
- `test_run_all_bench_machine_face.py`：`EXE_ENV` / `QT_*` 从 `gui_shell_support` 取；`WINDOW_PARTS`
  `test_13_gui_shell.py` → `gui_shell_support.py`。
- `test_run_all_subtree.py`：`gui_environment` 从 `gui_shell_support` 取、`process_image_name` 从
  `windowless_host_launcher` 取。
- `control_port_support.py`（1 行 import）、`windowless_host_support.py`（1 行 import + 删掉一句已经假的断环注释）、
  `door_support.py`（新增 `call`，一条算子调用的实参拼法，原来那份住在 `test_62_timeline` 里）。
- 新支撑模块 `tests/gui_shell_support.py`、`tests/windowless_host_launcher.py`：从被删模块里原文搬出来的器械。
- 删掉的支撑模块 9 个：`account_declaration_support`、`api_json_support`、`bone_overlay_models`、
  `bone_overlay_pixels`、`instrument_self_report`、`png_reading_support`、`swap_support`、
  `switch_reset_support`、`toon_lighting_support`。
- `src/*/CMakeLists.txt`：删 17 个器械目标（cli 1、core 2、io 1、operators 2、registration 2、session 7；
  eval 那一个删了又原样放回，因为它的消费者还在）。产品代码一行没动。
- `benchmarks/`：11 个待测项的 import 行（窗口二进制、夹具位置、无窗口宿主的 exe、一条算子调用的拼法），
  它们原来借的是被删的判据模块。bench 的声明、读数与命令一个字没改。

## 七、没做的

- 没有新增判据，没有留兼容口，没有 TODO / 欠账注释。
- 没有改任何产品代码；`src/` 里只动了 6 个 `CMakeLists.txt` 的器械目标。
- 文档（`docs/**`、`assets/**/*.md`、`tools/` 里的注释）仍在提被删掉的模块名。那是副本，不是判据面；
  这一票的边界是判据面清空，薄记留给后面收。
- 全量档里凡红在已消失形状上的，按票的裁决由票 10 一并收；这一票没留红。
