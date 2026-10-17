# 04: 时间轴那条读数成为算子，那一族判据换启动器

**What to build:** 时间轴那条读数成为算子层的**一等读数**：内部算子、名字与参数**逐字沿用**今天那条入口、走**无头那条路**（自己开会话）、写出的 JSON **一个字节不变**、答案里报出所写文件的**身份**（路径、字节数、sha256）。**不做**「读宿主那份会话」那条路。

同时把这一族借了界面层车的判据换启动器（一例一次命令行进程），**期望值一个字节不动**：那条读数自己的模块，以及"按它的出口读"的那几条（工程文件、撤销、回绕与那一层、单步输入只有一处、**世界推进那条免费搬的**、会话自报的一半、世界起点/两套策略/收敛暂态那几条的 timeline 那半）。

**Blocked by:** 03

**两处按票 03 的实测定正（以事实为准）**：

1. **世界推进不是「免费搬」**：`tests/test_77_world_advance.py` 那 2 次窗口冷启来自 `TheStateQueryIsReadOnlyTest` —— 它读 `window_probe` 逐 op 的 `[PHYSICS]` 行**加上「关于」框自己那句结论文本**（`trigger:mmdm_action_help_about`）。`timeline_dump` 的 `physics_advanced` 那一格确实有，但它答的是「这一帧推进过没有」，而这条判据判的是「只读的状态查询没动世界 + 「关于」说的是同一件事」。⇒ 它**留在窗口侧**，理由归票 09 写；本票**不**搬它。
2. **本票的搬迁清单以票 03 的审计表为准**（`搬` 那 8 行里属时间轴族的是：`test_17_undo`（与 05 合搬）、`test_20_project_file`、`test_29_silent_flags`、`test_77_rewind_and_the_layer`、`test_77_step_inputs_one_source`），别再按上面那句散文里的名单去凑。

**Status:** landed（main `416becdd`，一笔；rebase 到 main 时唯一冲突是本票自己的票面（我在 main 上写的两段定正 vs 它的报告），两者都留）。

**技术 lead 的独立复核**：
- **参数真的一样**：`mmdm --help timeline_dump` 与 `mmdm_gui --help timeline_dump` 渲染出来的参数名 **17 对 17、差集为空**；必填集合两边都是 `['--output']`。
- **账面**：预算 73 → **69** 键，与理由表仍逐键对上；数值变化逐条与它报的一致。
- **期望值没漂**：11 个换启动器的模块里，改动行中含断言形状字样的**只有一处** `if entry == "gui-timeline"` → `"timeline_dump"`（启动器选择）。
- **算子本身**照 03/04 的形状：Internal、工厂住 `src/session/`、`answer_carries_data = false`、身份走 `outputs`（role/path/bytes/sha256）、拒绝在动工之前、红的跑也照样落盘而没请求时不写。
- **我自己在它那棵树里重跑**：快档 `20261017T071745Z-fast-j8` = 2809/0 green、**728** 次窗口启动（`test_15` 24 / `test_20` 0 / `test_29` 0 / `test_17` 20）、自检档 386/0 green。
- **机制改动逐行看过**：`--no-frame-cache` 是算子侧第一个开关型参数，`parse_params` 改问声明那一格、不吞下一个 token、规范文本取 `core/switch.h`，**没有加自己的 return**（退出码那条判据没放宽）；全仓核过：入口层 `no-frame-cache` 是此前**唯一**一处 `takes_value=false`，别人的解析行为没被改。

- [x] `mmdm <那条读数>` 跑得出与今天**逐字相同**的产物；参数的名字 / 必填 / 取值闭集 / 类型与今天入口那份逐字相同。 → 见「那条算子」与「逐字节不变怎么核的」。
- [x] 这一族登记在案的模块**逐个点名**换完，期望值逐字不动。 → 见「换启动器的清单」。
- [x] 原来那条入口**仍留着**（删它在收尾票里）⇒ 两条路同时可用、两档绿。 → 入口与算子都还在，20 组请求逐组对过。
- [x] 新算子被既有判据自动判到并绿：可见集与帮助两向对账、逐算子参数两向对账、可见性那条反证。 → `test_84` / `test_122` / `test_132` 绿；两处声明账（`test_27` 的名字与逐入口实参、`test_32` 的 `want_internal`）跟着加了一行。
- [x] 冷启预算与理由表按实测改（搬走的那些按 0 重锚）。 → 73 键 → **69 键**（4 行整条搬走 = 0 次窗口），其余 8 行按实测重锚。
- [x] 快档 + 自检档绿（全量档整跑由 lead 在 feature 结尾跑；本票没动只收全量档的模块）。

## 那条算子

**它是什么**：`timeline_dump`（名字逐字沿用那条入口），`OperatorVisibility::Internal`，住
`src/session/timeline_dump_operator.cpp`。住会话侧是**库图**的要求：`src/session/CMakeLists.txt` 让
`mmdm_session` 链 `mmdm_eval`，一个去调 `session/timeline.h` 符号的工厂住 `src/eval` 就是库循环。
注册照 `camera_dump` / 票 03 的 `beat_schedule` 那个形状（工厂 `make_timeline_dump_operator()` + 文件末尾
一个 `add_operator`；TU 由 `src/session` 那个 GLOB 收进库，所以构建图一个字没改）。

**走无头那条路**：`run_timeline(request)` + `timeline_run_json(run)` —— 自己开会话，**不**读宿主那份会话。
写文件那一步走 `timeline_detail::write_binary_file`（这个库把字节放到盘上的**那一条**路），写完再自己核一遍
盘上那份的字节数。

**参数**：名字 / 必填 / 收不收值 / 顺序逐字沿用今天那条入口那一行（`gui/entries.cpp` 的
`timeline_dump` + `gui/param_groups.cpp` 那六层）：`output`（必填）、`model`、`motion`、`start`、
`profile`、`substeps`、`end`、`ik-graph`、`project-load`、`preview`、`no-frame-cache`（开关型）、
`camera-aspect`、`scrub`、`play`、`project-save`、`project-write-motion`、`project-write-graph`。
类型按取值那一格落（入口那份没有类型这一列）：三格整数 `integer`、宽高比 `number`、
`no-frame-cache` `switch`、其余 `text`；取值闭集一个都没立（入口那一侧也没有立）。说明文本另写，
帮助句里的默认值仍从 `TimelineRequest()` 取（不抄第二份字面量）。

**答案**：`answer_carries_data = false`（整份 dump 走文件），报出所写文件的**身份**
（`OperatorOutput{role="timeline_dump", path, bytes, sha256}`）；人读那一半是会话层自己那几行 log
（注入的 `[WARN]`、具名检查的 `[FAIL]`、记账的 `[OK]`/`[INFO]`）加一行收尾
`[OK] timeline dump: wrote '<path>' (<n> bytes, sha256 <hex>) | ...`。逐请求那一段渲染**只在文件里**
（同一份对象只有一条被读的渲染路径）。

**具名拒绝**逐条照 `timeline_args_from_entry`（连顺序）：`--preview` 的两个名字、`--start/--end/--substeps`
的整数字与 `[1, 1024]`、负帧、`--camera-aspect > 0`、`--scrub` 与 `--play` 两串、三个注入环境变量、
`--project-load` 与其余会话来源参数互斥、`--substeps` 配 `--profile none`、以及"既没有 `--model` 也没有
`--project-load` ⇒ 没有数据"。一条都不静默退回缺省。

**撞上的（产品侧一处，点名）**：`--no-frame-cache` 是这条入口第一个**开关型**参数，而命令行的 argv 解析
（`src/cli/main.cpp` 的 `parse_params`）一律按 `--key value` 读 ⇒ `mmdm timeline_dump --no-frame-cache`
本来读不出来（用户故事 2「只换程序名」在那个参数上不成立）。于是 `parse_params` 现在问**声明**那一格
（`takes_value = false` ⇒ 不吞下一个 token；值取 `core/switch.h` 的规范文本 "on"，"关"写
`--no-frame-cache=off`）。这条前端里没有第二份"开关型名字"的名单；退出码那条判据
（`test_84` 的 `test_every_exit_path_of_the_cli_asks_the_registry`）也没有放宽 —— 新逻辑里没有一个自己的
`return`。`test_27` 那条"每个渲染出来的参数 + 一个不存在的名字都要被拒绝"因此改成按声明那一格配实参
（开关型不给值）：判的那条性质一个字没动。

## 换启动器的清单（期望值一个字节不动）

整条换的 5 行（它们只起 `timeline_dump`）：`test_17_undo`（timeline 那半；gizmo 那半随 05）、
`test_20_project_file`、`test_29_silent_flags`、`test_77_rewind_and_the_layer`、
`test_77_step_inputs_one_source`。
半边换的 7 行：`test_15_timeline`（它自己的 dump 臂）、`test_34_session_camera`、`test_36_session_honesty`、
`test_103_world_start_points`、`test_111_one_world_machinery_two_policies`、`test_115_seed_transient`
（经由 `tests/switch_reset_support.py` 那一条臂）、`test_121_the_digest_operator`（那一帧的 64 位摘要只有
这份 dump 印）。共用起跑口的两处：`tests/physics_invariants_support.py` 的 `timeline_dump()`（77 那一族）
与 `tests/switch_reset_support.py` 的 `run_timeline_dump()`。

**没有一处期望值变了**：改的都是"哪一行 argv 起哪个程序"，以及模块文件头那一句窗口声明/说明。判词、断言、
夹具与判定函数逐字未动（`git diff` 里这些文件只有启动器那几行与注释）。

## 逐字节不变怎么核的

同一份请求、两个启动器各跑一次（`--model` 与 `--motion` 是仓里的 `single-joint-pendulum`，`--scrub 0,1,2`），
两份产物**同字节数（13246）**、去掉 `log` 里那两行**实测耗时**（`parsed in X ms` / `read X ms`）之后
**sha256 逐字节相同**：

| 跑法 | 原始 sha256 | 抹掉实测耗时后 |
| --- | --- | --- |
| `build/mmdm.exe timeline_dump …` | `4dfd73d2…90b60` | `40fb701d…95db81` |
| `build/mmdm_gui.exe timeline_dump …`（今天那条入口） | `8a81b334…e048e` | `40fb701d…95db81` |
| 同一条命令行再跑一次 | `da35aa42…0b60` | `40fb701d…95db81` |

那两行耗时是**同一条启动器两跑之间也不相同**的东西（不取时间、不给时长型读数设上界 —— ADR-0043），
所以它是这三份唯一的差异；抹掉它之后三份是同一份文档。

另外逐组对了 20 组请求（`rc` 与产物一起对，拒绝那几组两边都不写文件）：`--scrub` / `--play` /
`--profile none` / `--no-frame-cache` / `--preview real-time` / `--camera-aspect 0.75` / `--start 3` /
`--substeps 2` / `$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one`（两边 rc=1）/ `$MMDM_TIMELINE_WRITE_EDIT=2`（rc=1）/
`$MMDM_TIMELINE_TIME_BASE=float-fps` / 七条具名拒绝（`--camera-aspect 0`、`--preview realtime`、
`--start -1`、`--scrub abc`、`--play 5-2`、`--substeps` 配 `none`、`--substeps 0`、没有模型）/ 越权
`--substeps 3`（两边 rc=1）。**20/20 同 rc、同产物**。

## 预算与理由表怎么变（按实测，不手抄）

| 模块 | 前 | 后 | 怎么变 |
| --- | --- | --- | --- |
| `test_15_timeline` | 71 | **24** | 重锚（还剩探针/真窗口那半） |
| `test_17_undo` | 28 | **20** | 重锚（还剩 gizmo 那半，05 接手） |
| `test_20_project_file` | 62 | — | 一个窗口都不起了 ⇒ 行删掉 |
| `test_29_silent_flags` | 6 | — | 同上 |
| `test_34_session_camera` | 17 | **5** | 重锚 |
| `test_36_session_honesty` | 11 | **4** | 重锚 |
| `test_77_rewind_and_the_layer` | 3 | — | 行删掉 |
| `test_77_step_inputs_one_source` | 2 | — | 行删掉 |
| `test_103_world_start_points` | 13 | **3** | 重锚（还剩三条脚本入口臂） |
| `test_111_one_world_machinery_two_policies` | 12 | **4** | 同上 |
| `test_115_seed_transient` | 4 | **2** | 同上 |
| `test_121_the_digest_operator` | 3 | **2** | 同上 |

`WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 一起从 **73 键到 69 键**（两向仍逐键对上，实测）。
删掉那四行的`# WINDOW-MODULE:` 声明按老写法改成"不写窗口声明"那一句（`declared_window_modules()` 因此
仍与预算表两向对上：带标记却没有预算的那一侧仍然是空的）。留下来的行里，理由被这次改动说薄了的 7 行按
今天的事实重写（`test_15_timeline` / `test_17_undo` / `test_34_session_camera` / `test_103` /
`test_111` / `test_115_seed_transient` / `test_121`）；**类词一个字没改**（瘦身是票 09）。
`test_87` 理由里票 02 留的那句"谁删那三条 dump 入口谁回来重锚"没动（本票不删入口）。

## 实测（本票这一跑）

| 场 | 数 |
| --- | --- |
| `mise run build` | 绿（`build/mmdm.exe`，`exe-sha256=350c7ee7…f247a3`） |
| 快档（`--no-build`） | **2809 / 2809 绿**（376.3s）—— `build/test-results/20261017T070414Z-fast-j8.txt`；被计数的窗口冷启 **728**（本票之前 896 ⇒ −168），逐模块数与上面那张表逐格相同 |
| 自检档 | **386 / 386 绿**（166.2s）—— `build/test-results/20261017T070850Z-self-test-j8.txt` |
| 那一族 `--pattern` 窄跑 | 13 模块 / 175 例绿（逐模块窗口冷启数与上面那张表逐格相同） |

**撞上的（测试机器一处，不是本票的改动）**：第一次整趟快档里 `test_141_a_run_keeps_no_window` 的
`TheKillVerbIsOneCommandOnTheWireTest` 那 9 例报 `NotADirectoryError: [WinError 267]`（并行那一趟的临时
目录），单独跑那一模块 44/44 绿，同一改动再整趟快档也 2809/2809 绿 —— 记作这一趟的环境抖，不是判据改了。
另有一处**真的**跟着新算子变的：`test_132` 的 `SWITCH_PROBE_FILLERS` 要为新开关参数登记一份实参
（`timeline_dump` 的必填 `--output`），否则那条"每一条开关参数都收那八个拼法"的判据无处读；
判的那条性质一个字没动。

