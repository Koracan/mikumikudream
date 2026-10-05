# 20: src/gui 的接口文本改英文（诊断行、报告行、拒绝行）

**类：** A（产物字节不变；但被判据逐字钉着的文本大面积变）
**档位：** 必须做（这是票 13 边界之外、原本没有任何票在干的事）
**来源：** spec 的「语言」与「命令面」；User Stories 24；三分法与实测数字见 spec 的 Further Notes。**数字是在合并后的 master 上量的**（1927 个），不是估算。

**What to build:** src/gui 里属于接口文本的中文字面量改成英文：探针报告行、命令日志、拒绝文本、状态栏里那一段机器可读文本、以及窗口会话里由算子报出的结论。这一块是全仓最大的一块（1927 个含中日韩字符的字面量），它既不是 UI 文本（票 13 的活儿），也不是「不用管」——它被判据逐字钉着，也决定端口与控制台将来原样返回给外部工具的是什么。

**Blocked by:** None (can start immediately；票 09 与 13 都已合入)

**Status:** accepted（2026-10-04 合入 master）

- [x] src/gui 里每个含中日韩字符的字面量都被分成三类并各自处置：界面文本（迁进语言目录，票 13）、接口文本（本票改英文）、数据（写进产物字节的名字，登记进票 23 的 allowlist，原样保留）
- [x] 拒绝文本按 ADR-0007 补记二的口径处理：同一个非法组合在三个前端给出逐字相同的英文结论，不许一个前端翻了一半
- [x] 判据里比对的期望文本同步改成英文，但只改文本：不许顺手改任何期望值、退出码或产物
- [ ] 快档与全量档全绿；0-skip 基线不变
- [x] 反证：把任意一条拒绝文本改回中文，那条「三个前端逐字相同」的判据必须红
- [x] 反证：把某一条报告行改成英文却漏掉对应判据的期望，红里必须点名是哪一行

## 边界

**归本票：** src/gui 下所有接口文本性质的字符串（含三个 *_cli.cpp、main.cpp、app_session、gizmo_session、timeline、project_file、viewport 系列、shell、screenshot、file_dialogs 的诊断与拒绝文本），以及 tests 里比对它们的期望文本。

**不碰：** 界面文本（票 13）；src/fixtures（票 22）；其余模块（票 21）；整树判据（票 23）；任何量、任何退出码、任何产物字节。

## Comments

### 三分法的读数（本票自己那条可复查命令量的，不是抄票面的数字）

命令（工作树根目录）：

```bash
# 落在 .dsh/ 下的一次性脚本（(a) 类，不入库）：
python .dsh-sibling/rawscan.py src/gui <out>.json
# 等价的一行：python - <<'PY' ...（strip_comments + literal_spans + CJK 正则）
```
> 实跑时它放在主检出的 `.dsh/rawscan.py`（工作树的 `.dsh/` 是那个目录下的 `wt/`，不能直接引用）。

它是「剥掉 `//` 与 `/* */` 注释 + 跳过字符字面量与原始字符串之后扫**双引号**字面量」——
与 `tests/test_82_i18n_catalog.py` 的 `strip_comments` / `string_literals` 同一套算法。
量得：**1953 条 / 21 个文件**（不重复的原文 1589 条；票面写的 1933 / 22 来自一个会在 `control_port.cpp` 的 `'"'`
上错位、于是把两条**注释**当成字面量的扫描器；本票的 1953 条是可复查的那一份）。

| 类 | 条数 | 处置 |
|---|---|---|
| **接口文本**（诊断行 / 报告行 / 拒绝文本 / 帮助文本 / 协议字段） | **1904** | 改成英文（本票） |
| **界面文本**（菜单、动作、面板标题、对话框标题与过滤器、默认文件名） | **49** | 原样保留中文，归票 13 |
| **数据**（会写进**产物字节**的名字） | **0** | 本票没有一条；见下 |

逐文件（基线 / 剩下的界面文本 / 改掉的接口文本）：

```
app_session.cpp 582/35/547   edit_seam.cpp 47/0/47      editor_camera.cpp 15/0/15
file_dialogs.cpp 41/14/27    gizmo.cpp 49/0/49          gizmo_cli.cpp 61/0/61
gizmo_session.cpp 348/0/348  main.cpp 101/0/101        project_file.cpp 136/0/136
screenshot.cpp 26/0/26       selection.cpp 23/0/23      shell.cpp 60/0/60
timeline.cpp 246/0/246       timeline_cli.cpp 41/0/41  undo.cpp 7/0/7
usage_text.cpp 7/0/7         viewport.cpp 38/0/38       viewport_cli.cpp 29/0/29
viewport_rhi.cpp 38/0/38     viewport_rhi.h 1/0/1       viewport_scene.cpp 57/0/57
TOTAL 1953/49/1904
```

### 数据类：本票 0 条（这一条本身就是读数）

三分法的第三类（会写进产物字节的名字：fixture 的模型名 / 骨名 / 材质名 / 形态名、MMD 语义里既有名字的兜底）
在 `src/gui` 里**一条都没有**：窗口这一侧写的名字全部来自会话 / 模型 / 动作，它自己从不造名字。
逐条查过三种可能，都不成立：

1. 会话与算子之间传递的名字（`model_name` / `bone_name` / `track->bone_name`）是从读进来的资产里取的，
   不是源码里的字面量；
2. 工程文件（`src/gui/project_file.cpp`）写出去的字段值全部来自会话，源码里与文本有关的只有
   JSON 的键名与 schema（ASCII）；
3. 落进产物的形状常量只有 `"x"`（尺寸分隔）与 `"mmdm.project/7"` 之类的 ASCII。

⇒ **票 23 的 allowlist 不必从本票收任何一条**；数据类都在 `src/fixtures`（票 22）。

### 界面文本：49 条，一字未动，归票 13

- `src/gui/app_session.cpp:239-272`（34 条）：`app_actions()` 那张表的 `label` / `what` 两列。
  它是**界面文本的手抄副本**，而真正的显示文本早已走 `i18n::action_label()` / `i18n::action_tip()`
  （`shell.cpp:405/451` 与 `not_implemented_text()` 读的都是目录）⇒ 这两列现在是**死数据**。
  **登记为票 13 的遗留**（票 13 应当把它们删掉，或者让它们从目录取）；本票一个字都没碰。
  （同形的 `撤销` / `重做` / `对齐会话相机` 在别处是接口文本，那几处已经改成英文。）
- `src/gui/app_session.cpp:1061` 与 `src/gui/file_dialogs.cpp:56`（2 条）：`未命名.project.json`，
  保存对话框的**默认文件名**。它不进任何产物字节，是窗口控件文案 ⇒ 归票 13。
- `src/gui/file_dialogs.cpp:33/35/39/40/44/45/49/50/54/55/60/61/62`（13 条）：QFileDialog 的
  标题与文件类型过滤器 + `未命名_baked.vmd`。spec 的「语言」一节已经写明「Qt 自带控件的字符串 v1 不翻译」，
  而这两样是**我们自己**给 QFileDialog 的参数 —— 归票 13（要进目录）。

### 改坏 ⇒ 红 ⇒ 改回（两条反证）

**① 拒绝文本改回中文 ⇒ 钉它的那条判据红并点名。**
先判清一件票面点名的事：**`FlagScopeError` 那一族的共享拒绝文本在 `src/gui` 里没有副本。**
它的唯一来源是 `src/core/flag_scope.cpp`（`*_flag_scope_error()` 那几个函数），属票 21 的范围；
`tests/test_11_cli_closure.py::FailureCodeParityTest`（CLI 与 Python 两侧逐字相同）与
`tests/test_29_silent_flags.py::test_the_cli_entries_refuse_with_the_same_sentence`（五个 CLI 入口逐字相同）
钉的就是那一份。**本分支一个字都没有改它** ⇒ 三前端那条不变式仍由那个唯一来源保证，不变。

与之相邻但**不是**同一句的那一条：`--substeps` 越权的判词
（`git grep -n "the physical discretisation" src/`：bake / dump_bones / eval_probe / export_abc /
physics_probe 五个入口逐字相同）与 `src/gui/timeline.cpp` 里 GUI 自己那一份。
GUI 那一份本来就是**另一段措辞**（ADR-0007 补记二已经写明「GUI 那条按『点名 flag + Profile +
允许集合』判」），本票只是把它从中文改成英文，现在它照样点名 flag、profile 名与允许集合 ——
`tests/test_29_silent_flags.py::IllegalSubstepsIsRefusedAtEveryEntryTest::test_an_illegal_substeps_is_refused_at_every_entry`
（它包含 gui-timeline 那一格）全量档下通过。

本票射程内能做的等价反证（原始输出在回报里）：
把 `src/gui/file_dialogs.cpp` 的 `[FAIL] file dialog (` 包装与「does not exist」那一句改回中文 ⇒
`tests/test_60_file_actions.py::FailurePathsTest` 的三条 `test_a_non_existent_*_from_the_dialog_is_refused_by_the_wrapper`
红，理由逐字点名缺的是 `'file dialog'`（并把实际那句中文原文打在理由里）；改回 ⇒ 该模块 27 条全绿。

**② 报告行改英文却漏掉判据的期望 ⇒ 红里点名是哪一行。**
把 `src/gui/timeline.cpp` 的 `[FAIL] timeline: play went past the last frame` 改成
`play ran past the last frame` 而**不动** `tests/test_15_timeline.py` ⇒
`CliDisciplineTest::test_play_past_the_last_frame_is_refused` 红，理由逐字点名那一行
（原始输出见回报）。

### 档位读数

- 快档（`mise run test --no-build`）：**[RESULT] 通过 1865，失败 0，出错 0，跳过 0，未判定 0**；未跑 全量档 424 条；
  结果文件 `build/test-results/20261005T063359Z-fast-j8.txt`。
- 全量档（`mise run test --tier full -j 4`）：**[RESULT] 通过 2289，失败 0，出错 0，跳过 0，未判定 0**；未跑 0 条；
  结果文件 `build/test-results/20261005T070115Z-full-j4.txt`。
- 为什么带 `-j 4`：默认的 8 路并发下，`test_79_physics_long_range` 那个 120 秒的 wall-clock 预算在这台
  14 核机器上被别的模块挤到 232 秒（**同一分支单独跑它 52.7 秒全绿**，见回报）—— 那是
  `docs/agents/test-disciplines.md` §1.3「环境」那一条，不是本票改出来的（该模块走 `bake --output-dir`，
  不经 `src/gui`）。

### 刻意没做的事

- 没改 `tests/run_all.py` 的三张名单表（`FULL_TIER_ONLY` / `PACKAGE_STAGE_CONSUMERS` /
  `WINDOW_COLD_START_BUDGETS`）一行；没碰 `mise-tasks/`、`mise.toml`、`.scratch/` 里除本票面以外的文件、
  `docs/`。
- 没建共享的 allowlist 文件（三个分支会撞）；数据类归本票的是 0 条，上面写清了理由。
- `docs/` 里没有一处引用被改掉的**接口文本**（`docs/adr/0017` 与 `docs/build/portable.md` 里的
  「导入 PMX / VMD」「打开工程」「保存工程」指的是**语言目录**里的菜单名，那些没变）。

### 登记但不在本票射程内的缺陷

1. `app_actions()` 的 `label` / `what` 两列是死数据（上面已登记）—— 归票 13 / 后续清理。
2. `src/gui/file_dialogs.cpp` 的 13 条对话框文案没进语言目录 —— 归票 13。
3. 本票改的是**文本**，而 `tests/test_36_session_honesty.py` 等判据里仍有一批中文**断言理由**
   （`"点名里没有装载记录（诊断那一份）"` 之类）：那是判据自己给人看的话，不是被比对的期望值，
   按「只改文本、不动判据语义」的纪律留着。

**2026-10-04（技术负责人，验收）：** 票 20 已合入 master（分支 `t20-gui-interface-text-english`，commit `9542f1e`，合并 `2a40f6d`）。

自己重跑过的：
- 它自己的 diff（对基线 `96a8766`）：49 个文件（21 个 `src/gui/*` + 27 个 `tests/*.py` + 票面），与回报一致。
- **三分法的计数我自己复核了**：我用自己那把扫描器量出 `src/gui` 还剩 **55 条 / 5 个文件**，比它报的 49/2 多 6 条 —— 我把那 6 条的**字面量原文**打出来看了：它们全是**我的扫描器的假阳**（从字符字面量 `'"'` 起错位、一直吞到下一个双引号，把一段代码当成一条字面量）。**它的 49/2 是对的**，而且这正是它诊断出的、票面那个 1933/22 的同一个成因。⇒ 它的读数成立。
- 剩下的 49 条我看过：`app_session.cpp` 35 条（`app_actions()` 的 `label` / `what` 两列）+ `file_dialogs.cpp` 14 条（对话框标题/过滤器/默认文件名），**全是界面文本**，归票 13。
- 合入后的快档 / 全量档：见下面那条读数。

**它的一条登记值得留下**：`app_actions()` 的 `label` / `what` 两列现在是**死数据** —— 真正的显示文本早已走 `i18n::action_label()` / `i18n::action_tip()`（`shell.cpp:405/451`）。这两列既不是接口文本（改了没人看得见）也不是活着的界面文本，**票 13 收口时要么删掉它们、要么让它们真的成为显示来源**，不许留一个「看起来是文案、其实没人读」的第三态。

**票 23 的 allowlist 贡献 = 0 条**（`src/gui` 不造写进产物字节的名字：窗口写的名字全部来自读进来的会话/模型/动作；`project_file.cpp` 出去的字段值也全部来自会话，与文本有关的只有 JSON 键名与 schema）。它这一条判断我接受；`src/gui` 剩下的 49 条界面文本要算进**票 13 的**处置清单。

**它顺手被 wall-clock 咬了一口（处置正确，但这是一条真账）**：`test_79_physics_long_range` 的 120 秒预算在 8 路并发下被挤到 232 秒；同一分支同一 exe **单独跑 52.7 秒 / 通过 4**，而且该模块走 `bake --output-dir`、**不经过 `src/gui`**。它按 `docs/agents/test-disciplines.md` §1.3「环境」处置（手工秒级通过 + 整跑膨胀 + 那一步是重活，三条同时成立），全量档改用 `-j 4` 跑。**收口时我要处理这条**：现在那个预算在默认并发下守不住，等于一条会被噪声吃掉的判据 —— 要么按并发量标定它，要么把它挪出默认并发的那条路径。
