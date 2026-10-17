# 05: 手柄那一族成为算子，那一族判据换启动器

**What to build:** 与 04 同一形状，换手柄那一族：内部算子、名字与参数逐字沿用、无头那条路、产物一个字节不变、答案报身份。同时把这一族借了界面层车的判据换启动器（选取、拖拽与写回、键空间两条、抬手一条、关键帧循环、视口入口取预览那三条里的手柄那半、撤销模块的手柄那半），期望值一个字节不动。

**Blocked by:** 04

**Status:** landed（main `f7d62971`，一笔；rebase 到 main 时三处冲突由我解：`test_27` 两份实参都留、`test_32` 的 `want_internal` 取并集（五条）、`run_all_collect` 取本票那一侧并**重锚了 `test_34`**）。

**技术 lead 的独立复核**：
- **`--op` 可重复那套机制逐行看过**：`OperatorParam` 第七格带缺省值放在最后（现存声明一行未改）、`parse_params` 问声明决定可重复性并按给的顺序换行累积、不可重复的那句 `duplicate parameter` 一字未改、`--api-json` 形状未动。**口径与我给的一致**。
- **逐字节**：我跑它自己的 `verify_gizmo_dump.py`，13/13 组两个启动器同 rc 同产物（含 5 条拒绝、无模型、`--ik-graph-out` 没图、红那一跑照样落盘），无需抹任何行。
- **账面**：预算与理由 68 → **64** 键（删 17/19/38/40 四行），7 行数值变化与它报的逐条一致，两向仍对上。
- **期望值没漂**：11 个手柄族模块的改动行里**没有一处**含断言字样的行。
- **我重跑过两轮**：rebase 前那棵树 fast 2809/0（572 次）+ 自检 386/0；rebase 后（含 06 的视口半）fast `20261017T084444Z-fast-j8` = 2809/0、**550** 次 + 自检 386/0。
- **一处我改的**：`test_34_session_camera` 的预算由 **3 → 1**（06 搬走视口那半 2 次、05 搬走手柄那半 2 次，合并后实测 1），理由句跟着重写成"只剩 smoke 臂"，**类词 `[interface-entry]` → `[window-run]`**（原理由说的"viewport_dump 是界面层入口"已不成立；这条留给票 09 复核）。

- [x] `mmdm <那条读数>` 的产物与今天逐字相同；参数声明逐字沿用。 → 见「那条算子」与「逐字节不变怎么核的」：13 组请求（含 5 条具名拒绝）两个启动器同 rc、同产物字节。
- [x] 这一族登记在案的模块逐个点名换完，期望值逐字不动。 → 见「换启动器的清单」：整条换 3 个模块、半边换 6 个模块（外加 `test_33` 的两处直接起跑口）。
- [x] 原来那条入口仍留着；两条路同时可用、两档绿。 → `gui/entries.cpp` 与 `gui/gizmo_cli.cpp` 一个字没动。
- [x] 新算子被既有判据自动判到并绿。 → `test_84` 那一族、`test_122` / `test_132` / `test_83` 绿；两处声明账（`test_27` 的名字与逐入口实参、`test_32` 的 `want_internal`）跟着各加一行。
- [x] 冷启预算与理由表按实测改。 → 68 键 → **64 键**（4 行整条搬走 = 0 次窗口），其余 7 行按实测重锚（逐格见下表）。
- [x] 快档绿；全量档整跑由 lead 在 feature 结尾跑（本票没动只收全量档的模块）。

## 那条算子

**它是什么**：`gizmo_dump`（名字逐字沿用那条入口），`OperatorVisibility::Internal`，住
`src/session/gizmo_dump_operator.cpp`。住会话侧是**库图**的要求：`src/session/CMakeLists.txt` 让
`mmdm_session` 链 `mmdm_eval`，一个去调 `session/gizmo_session.h` 符号的工厂住 `src/eval` 就是库循环。
注册照 `beat_schedule` / `timeline_dump` 那个形状（工厂 `make_gizmo_dump_operator()` + 文件末尾一个
`add_operator`；TU 由 `src/session` 那个 GLOB 收进库，所以**构建图一个字没改** —— `test_32` 那份器械
已经在 `mmdm_session` 的链接行里，所以它看得见新算子，不是"另一份注册表"）。

**走无头那条路**：`parse_gizmo_op` / `run_gizmo_session` / `gizmo_run_json` 全住这个不链 Qt 的库，
自己开会话，**不**读宿主那份会话。写文件那一步走 `timeline_detail::write_binary_file`（这个库把字节放到
盘上的**那一条**路），写完再自己核一遍盘上那份的字节数；`--ik-graph-out` 那份同样走它。

**参数**：名字 / 必填 / 收不收值 / 顺序逐字沿用入口那一行（`gui/entries.cpp` 的 `gizmo_dump` +
`gui/param_groups.cpp` 那三层），14 个：`output`（必填）、`ik-graph-out`、`op`（必填、可重复）、
`frame`、`radius`、`preview`、`model`、`motion`、`start`、`profile`、`substeps`、`end`、
`ik-graph`、`viewport-size`。类型按取值那一格落：`frame` / `start` / `substeps` / `end` 是
`integer`、`radius` 是 `number`、其余 `text`（`viewport-size` 是 `1280x800` 那种拼法，不是
`Integers`）；闭集一个都没立（入口那一侧也没立）。说明文本另写，帮助句里的默认值仍从
`GizmoSessionRequest()` 取（不抄第二份字面量）。

**答案**：`answer_carries_data = false`（整份 dump 走文件），报出所写文件的**身份**
（`OperatorOutput{role="gizmo_dump", path, bytes, sha256}`，写成了约束图时再报一条
`role="ik_graph"`）；人读那一半是会话层自己那份渲染（`gizmo_run_summary` 的逐 op 行 + 会话日志）
加一行收尾 `[OK] gizmo dump: wrote '<path>' (<n> bytes, sha256 <hex>) | …preview=… world_start=…`。
逐 op 那一段渲染**只在文件里**（同一份对象只有一条被读的渲染路径）。

**具名拒绝**逐条照 `gizmo_request_from`（连顺序）：`--op` 的语法（印的那一段与入口参数表里是同一个
`gizmo_op_syntax_text()` 的产物）、`--radius` 必须 > 0、`--preview` 的两个名字、四个整数参数、
`--viewport-size` 的 WxH 形状与上界、负 `--start`。一条都不静默退回缺省。`--frame` 不点名时就是
`--start`（与入口同义）。`--ik-graph-out` 点名而没有图时**一个字节都不写**、rc=1（入口那一支就是
这个次序：JSON 先落盘，再判图，再判这一跑）；这一跑判定否时 JSON 照样落盘（那是它红在哪里的字据）。

## `--op` 可重复：本票唯一一处机制缺口（按 lead 拍的口径做的）

入口那边 `op` 是 `EntryParam::repeatable`（一条命令行按顺序跑一串 op），而算子参数表里没有这一格，
`src/cli/main.cpp` 的 `parse_params` 见到重复的 `--op` 会拒（"duplicate parameter"）。判据今天的命令行
就是 `gizmo_dump --op … --op …`，而票面要求"只换程序名"⇒ argv 必须逐字不变。做法：

1. `OperatorParam` 加一格 `bool repeatable = false;`（**放在最后、构造函数也带缺省值**）⇒ 全仓现存的
   声明一行都没改。
2. `parse_params` 里"这个名字可不可重复"**问算子的声明**（它已经在问 `takes_value` 了）：可重复的名字
   **按给的顺序**累积，多值在 `Params` 里用换行分隔（`Params` 仍是 `map<string,string>`，不清空、
   不加第二个存放处），算子自己按换行拆；不可重复的名字照旧拒（"duplicate parameter --<name>" 那句一字未改）。
3. **不**改 `--api-json` 的形状（给参数表加一格 = 动公开的版本号，那是另一张纸上的一件事）："它可重复"
   写在**这个参数自己的 help 文本**里（`gizmo_dump --help` 读得出来，见下）。
4. 端口 / py 那两个前端手里只有一个字符串 ⇒ 它们今天只能给**一条** op（能用；本条不为它们造数组）。
   本票没有一条判据需要从那些面给多 op。

## 两向比 --help gizmo_dump（命令行那个 vs 窗口那个）

`build/mmdm.exe --help gizmo_dump` 与 `build/mmdm_gui.exe --help gizmo_dump`（后者要
`gui_environment()` 那套环境）：**两边各 14 行参数行**，参数名集合、顺序、必填那一列、`<value>` 那一格
**逐格相同**，差集两侧都是空集。说明文本不同（入口那份随入口走，本票那份重写），这是票面允许的那一格。

## 逐字节不变怎么核的

同一份 argv、两个启动器各跑一次（`.dsh/verify_gizmo_dump.py`），比**退出码**与**产物 sha256**：

| 那一跑 | rc（gui / cli） | 产物 sha256（两个启动器相同） |
| --- | --- | --- |
| pick 家族（4 条 op） | 1 / 1 | `db806793…c4932c` |
| keypose 两条（append-keys 夹具） | 0 / 0 | `b91edd95…c929d8` |
| setkey + undo + redo + scrub（miku / lamb，`--viewport-size 960x600`） | 0 / 0 | `b5be8ba3…7a2edf` |
| `--preview real-time`（pick + hit） | 0 / 0 | `aed8bc84…22ec21` |
| `--profile none`（scrub + pick） | 0 / 0 | `675631bb…e0133eb` |
| 没有 `--model`（会话开不起来，JSON 照样落盘） | 1 / 1 | `05ab684f…6cac58` |
| `--ik-graph-out` 点名而没有图 | 1 / 1 | `4d4405d1…ce53ba9` |
| **拒**：坏 op / 坏 `--preview` / 负 `--start` / `--viewport-size 0x800` / `--radius 0` / 坏 handle | 2 / 2（6 组） | 两边都不写文件 |

**13/13 同 rc、同产物字节**。同一份请求由**同一条启动器**再跑一次也逐字节相同
（`pick-family` / `keypose-three` / `setkey-scrub-undo` 三组两跑两同，`.dsh/verify_gizmo_twice.py`）。

**抹掉了什么：什么也没抹。** 这份 dump 里没有一处实测耗时（`gizmo_run_json` 逐格都是帧号 / 摘要 /
计数 / 几何数；ADR-0043 不取时间这件事在这里本来就已经成立）—— 两个启动器的产物本来就逐字节相同。

## 换启动器的清单（期望值一个字节不动）

整条换（只起 `gizmo_dump`，换完 0 次窗口）：`test_17_undo`（gizmo 那半）、`test_19_ik_grab_key_space`、
`test_38_append_translation_key_space`、`test_40_ik_grab_gui`。
半边换：`test_16_selection`（拾取家族 / op 语法 / 三处拒绝 / 语法字节那一处，共 12 处起跑口）、
`test_18_keyframing_loop`（它自己的 `gizmo_dump()`）、`test_33_write_back`（`gizmo_dump()` +
坏语法那一臂，共 19 处）、`test_34_session_camera`（手柄那半；**视口那半是 06 的，本票一个字没动**）、
`test_36_session_honesty`（`gizmo_dump()`）、`test_113_the_viewport_entries_take_the_preview`
（两次视口脚本 + 那次点名拒绝；四次 `--help` 渲染留在窗口侧）、
`test_116_edits_read_the_pose_before_physics`（三台几何臂 + 两台手势臂；属性面板那两台留在窗口侧）。

**没有一处期望值变了**：改的都是"哪一行 argv 起哪个程序"、模块文件头那一句窗口声明、以及
`test_113` 里那一条**摘要行的前缀**（`[OK] gui gizmo dump:` → `[OK] gizmo dump:`：它读的是那一跑
自己的两格 `preview=` / `world_start=`，前缀是这条读数的**地址**，不是它的值）。判词、断言、夹具与
判定函数逐字未动。

**留下的那一格（点名）**：`test_16_selection` 的
`GizmoEntryHelpTest.test_op_is_the_repeatable_one_and_the_others_are_not` 与那三处 `--help` 渲染仍走
窗口那个程序 —— 它们判的是**三个入口的声明面**（其中 `gizmo_probe` / `gizmo_window` 本来就在窗口侧），
而那一条"给两次 `--radius` 必须点名拒绝"钉的是入口那句话（`got --radius twice`）。算式子面之后这句
措辞会换成命令行的 `duplicate parameter --radius`，那是**换判据的措辞**，不在本票（本票只换启动器）。

## 预算与理由表怎么变（按实测，不手抄）

| 模块 | 前 | 后 | 怎么变 |
| --- | --- | --- | --- |
| `test_16_selection` | 79 | **38** | 重锚（还剩活控件臂 / 三处 --help / 复参家族 / smoke） |
| `test_17_undo` | 20 | — | 一个窗口都不起了 ⇒ 行删掉 |
| `test_18_keyframing_loop` | 26 | **10** | 重锚（还剩 gizmo_window / viewport_dump 那一族与 smoke） |
| `test_19_ik_grab_key_space` | 3 | — | 同上，行删掉 |
| `test_33_write_back` | 22 | **1** | 重锚（只剩探针入口自己那条契约） |
| `test_34_session_camera` | 5 | **3** | 重锚（视口那半 + smoke） |
| `test_36_session_honesty` | 4 | **2** | 重锚（两条 timeline_probe 活面板） |
| `test_38_append_translation_key_space` | 4 | — | 行删掉 |
| `test_40_ik_grab_gui` | 23 | — | 行删掉 |
| `test_113_the_viewport_entries_take_the_preview` | 7 | **4** | 重锚（四次 --help） |
| `test_116_edits_read_the_pose_before_physics` | 7 | **2** | 重锚（属性面板那两台脚本入口） |

`WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 一起从 **68 键到 64 键**（两向仍逐键对上：
`host_distribution_problems()` 实测 `[]`；`declared_window_modules()` 与预算表也两向对上）。
删掉那四行的 `# WINDOW-MODULE:` 声明一起删（改成"本模块不起窗口"那一句）。留下来的 7 行理由按今天的
事实重写（点名还剩哪几跑、为什么它们离不开窗口）；**类词一个字没改**（瘦身是收尾票）。
`test_87` 理由里票 02 留的那句"谁删那三条 dump 入口谁回来重锚"没动（本票不删入口）。
同一个算子的**新启动器**（`mmdm.exe`）不进任何预算：预算只数窗口那个程序。

## 实测（本票这一跑）

| 场 | 数 |
| --- | --- |
| `mise run build` | 绿（`build/mmdm.exe`） |
| 快档 | **2809 / 2809 绿**（182 模块）—— `build/test-results/20261017T081407Z-fast-j8.txt` |
| 自检档 | **386 / 386 绿** —— `build/test-results/20261017T082230Z-self-test-j8.txt`（本票动了 `tests/` 与那两张表 ⇒ 必跑） |
| 那一族 `--pattern` 窄跑（16 个相关模块） | **302 / 302 绿** —— `build/test-results/20261017T074410Z-pattern-j8.txt` |
| 被计数的窗口冷启（快档整趟） | **572**；逐模块数与上面那张表逐格相同 |

**572 与"上一趟"怎么对得起来（基线口径写清，不硬凑）**：base `416becdd` 那一趟的快档读数
（`../mmdm-wt-read-04` 的 `20261017T070414Z-fast-j8`）记的是 **728**，但那一趟跑在**票 07 那两条模块
合并之前**（`test_87_gui_entries` 108 + `test_90_help_matches_the_binary` 39 = 147，合并之后是 131）——
两趟的模块形状不是同一个，所以那两个总数不能直接相减。逐模块对完：**728 − 140（本票那 11 行）
− 16（07 那两条并成一条）= 572**，一分不差；除这 11 行之外，两趟逐模块的窗口数一格不差。

## 没做的 / 判不了的 / 撞上的

1. **审计表里 `test_89_session_source_group` 那一格没搬**（"三条 dump 入口的那几行随 04–06 换算子面"）：
   它读的是**窗口那个程序的入口声明面**（`--help` 渲染 + 逐入口的行为臂 + 冲突臂），11 个入口挤在一个
   模块里，搬它要连同 `timeline_dump` / `viewport_dump` 两族一起改。票 04 也没动它，本票按同一条先例
   留着，留给删入口那张票（那时入口没了，这一格非改不可）。
2. **`--viewport-size` 的上界**（16384）在本算子与界面层那份尺寸校验里各有一份：那个头链 `QString`，
   这个不链 Qt 的库 include 不到。判据侧没人喂过这个大数（`test_88` 那一族喂的是 `viewport_dump` 的
   `0x800`），所以两处今天给的是同一句话的两份实现，删入口之后留下的就是算子这一份。
3. **`test_16` 那条复参家族臂**留在窗口侧（理由见上）。
4. **一次快档里 `test_141_the_command_line_declares_its_answers` 报红**：`--help open_motion` 回来
   0 字符（rc=0），同一模块单独重跑 32/32 绿 —— 就是台账里记着的那条"短读数"（ADR-0043 落 NotJudged
   那一条的同一个成因），不是本票的改动；重跑那一趟里它的两条 unknown 也一起绿了。
5. **全量档整跑没跑**（由 lead 在 feature 结尾跑一次）；本票没动只收全量档的模块。
