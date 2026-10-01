# 14: src 里的注释指向已经不存在的小节（清指向，不改行为）

**What to build:** 把 `src/**` 里那些"见 docs/build/qt-gui.md §NN"的注释清掉或改指**代码 / 测试 / ADR** —— 那些 §NN 在票 13 重写后已经不存在。

**Blocked by:** 13（已合）

**Status:** done（实测更正见 Comments：带 `§NN` 的是 **16 处**不是 11；另有 **8 处**不写文件名、同毛病的死指向（`docs §19.2` 之类）一并改了；**3 处**指向已死的指向落在输出文本里、字节冻结 ⇒ 留着并如实记账）

## 为什么

票 13 把 docs/build/qt-gui.md 从 980 行重写成 64 行的**构建速查**（ADR-0018：实现的标准是代码，历史住 .scratch，指导思想住 ADR）。
但 `src/**` 里还有 **30 处**注释写着这个文件名，其中 **11 处**引的 `§NN` 已经不存在 —— 注释指向一个不存在的节，比没有注释更坏：它让人以为"那里有说明"，而那里现在什么都没有。

## 分类处理（这是本票的核心判断）

1. **讲"怎么装 / 怎么编 / 怎么打包"的指向 ⇒ 保留**（那正是 docs 的本分）：例如"缺 Qt 6.11.2 的装法见 docs/build/qt-gui.md""打包步骤见 docs/build/portable.md"。
2. **引 `§NN` 的 ⇒ 改指**：指向**代码**（哪个函数 / 哪个常量 / 哪个 `app_actions()` 条目）或**测试**（哪条用例盯着这件事），或**ADR**（"为什么这么定"）。**不许**改指 .scratch（按 docs/agents/issue-tracker.md，它只追踪历史、不是决策依据）。
3. **纯历史味的注释**（"票 07 当时测到…"、"上一轮改成…"）⇒ 把**事实**留下（现在就成立的事实），把**历史**去掉；要留过程就去票面，不要在 src 里叙述。
4. **不许新增任何读 docs 文本的判据**（ADR-0018 决定第 5 条：两个方向都不许）—— 本票**不加用例**，除非你发现"注释里写死了会过期的数字"这类真缺陷（那就单独说清楚，别拿它当本票的判据）。

## 验收清单

- [ ] `grep -rn "qt-gui.md" src/` 的结果逐条分类写进票面（30 处 → 保留几处 / 改指几处 / 删几处），**逐条**给出改法。
- [ ] **行为一个字节不许变**：只改注释与文档字符串；`git diff --stat` 里不许出现非注释改动（票面里贴 `git diff -U0 src/ | grep "^[+-]" | grep -v "^[+-][+-]" | grep -v "^[+-]\s*//" | grep -v "^[+-]\s*\*"` 的结果，证明改动全在注释里）。
- [ ] 构建 + 全量 ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；计数账：用例数应当**一条不变**（本票不加用例）—— 若变了必须解释。
- [ ] 不许改 `docs/**` 与 `.scratch/` 的既有票面（票 14 自己的票面除外）；不许新增 skip。
- [ ] 票面写清：哪些指向留了、为什么（本分那一条）。

## 纪律

1. 注释不是契约：它只帮人**找到**事实；找不到事实的注释要删。
2. 一处事实一处来源（ADR-0018 决定第 2 条）。
3. 不要顺手"补一节文档" —— 那正是 ADR-0018 要停掉的动作。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-gui14`，分支 `impl/gui14-comments-point-at-code`，基线 **6cb1805**。票面写的 0365bdd 是票 13 的 docs 重写那一次；开工时 master 上已经多了一条**本票的票面**提交（6cb1805），所以分支从它起。主检出的 HEAD 一个字没动。
* 实现提交：**63780ac**（18 个文件，全在 `src/gui/`；41 行改 41 行，全是注释）。
* 票面提交：本提交（只动本文件）。

### 先更正票面的两个数（实测）

* `grep -rn "qt-gui.md" src/` 确实是 **30 处**（票面数得准）。
* 但引 `§NN` 的是 **16 处**（17 个 § 标记 —— `timeline_panel.h:58` 一句里两个），不是票面写的 11 处。
* 另有 **8 处**同毛病的死指向**不写文件名**（`见 docs §19.2`、`docs §18.6`、`见 §18`…），票面那条 grep 数不到。它们指的还是这份 docs 的小节 ⇒ 一并改了（见下）。
* 不在范围、一处没动的：`plan §17`、`票 14 §13.7`、`票 16 §16.6` 这类 **.scratch 的 plan / 票面小节号**（不是这份 docs 的小节号）。

### 30 处逐条分类（保留 **7** / 改指 **22** / 删 **1**）

| # | 位置 | 分类 | 改法 / 为什么这么改 |
|---|---|---|---|
| 1 | `src/gui/app_session.cpp:1137` | 改指 | 「理由写在 docs/build/qt-gui.md 的那一节」→ `见 ADR-0017 决定 4 与 gui/file_dialogs.h 的 ③`（"不弹模态消息框"是 ADR-0017 决定 4「控件与探针读同一份结论…文件对话框是薄壳」那条；机制落点 = `MainWindow::apply_outcome()`） |
| 2 | `src/gui/app_session.cpp:1371` | 改指 | 「原始输出与两条对账命令见票面 Comments 与 docs/…」→ `tests/test_63_export_baked_vmd.py`（与 CLI `mmdm bake` 逐字节对账的断言在那里）。过程与原始输出按纪律 3 不再在 src 里叙述 |
| 3 | `src/gui/app_session.cpp:2530` | **保留** | 在 `help_usage()` 的**用法文本**（`--help` 输出）里：「无头验收：mmdm_gui --window-probe --window-op trigger:<动作稳定名>（见 docs/build/qt-gui.md）」—— 讲的是**怎么跑 / 怎么验收**，那正是 docs 的本分（ADR-0018 决定 1）。且它在字符串里：改它 = 改用户可见输出字节 |
| 4 | `src/gui/CMakeLists.txt:85` | **保留** | 讲**打包**（发布包把 Qt6Core/Gui/Widgets 的 DLL 放到 exe 旁边）⇒ docs 的本分；且它在 `message(STATUS …)` 的字符串里（configure 输出） |
| 5 | `src/gui/editor_camera.h:13-14` | 改指 | 删「票面的决定；理由写在票面 Comments 与 docs/…」→ `唯一落点 = 本文件的 EditorCamera 与 gui/timeline.h 的 editor_camera()`。「不进撤销栈 / 不进工程文件 / 不跨会话」的**事实**留着 —— 理由就是它**不是编辑数据**，那句话本身就是理由 |
| 6 | `src/gui/edit_seam.h:51` | **删** | 「票 33 的四条，先红 -> 还原 + touch -> 绿；原始输出在票面与 docs/…」→ `源码级（四条，先红 -> 还原 + touch -> 绿）`：四条反证的**事实**留着（每条的判据在 tests/ 里），"原始输出 / 过程"那半句是历史叙述 ⇒ 删掉、不换一个新指向 |
| 7 | `src/gui/edit_seam.h:108-109` | 改指 | §19.2 → `下面的 carrier_not_reproducible_text()`（GUI 与 CLI 的差别只有那句话的尾巴）+ `eval/motion_edit_operator.cpp 的 motion_set_key`（CLI 侧的拒绝） |
| 8 | `src/gui/file_dialogs.h:23-24` | 改指 | 删「登记在票面 Comments」与 doc 指向 → `见 ADR-0017 决定 4 与 gui/shell.cpp 的 apply_outcome()`（失败面的唯一落点） |
| 9 | `src/gui/gizmo.h:127` | 改指 | §15.8 第 2 条 → `gui/viewport.h 里"手柄由 UI/脚本点名"那一格`（缺口原来登记在哪儿就指哪儿；把它填上的是本节的 `gizmo_hit_handle()`） |
| 10 | `src/gui/gizmo.h:148` | 改指 | §18 → `gui/gizmo.cpp 的 gizmo_hit_handle() 里那一份候选集`（"平面手柄不参与"的边界就在那份候选集里） |
| 11 | `src/gui/gizmo_session.cpp:1679-1680` | 改指 | 删「票 18 实测」「§18.6 的原始输出」→ 事实留着（直接拿 pose.translate 打键，センター 这种骨的 y 会跳 +8）+ 指向判据用例 `tests/test_18_keyframing_loop.py::test_keypose_keys_what_you_see_and_changes_nothing` |
| 12 | `src/gui/main.cpp:4` | **保留** | 「五条自证路径（命令见 docs/build/qt-gui.md）」= **怎么跑**；doc 的「跑 GUI 与自检」一节就是这几条命令 |
| 13 | `src/gui/main.cpp:29-30` | 改指 | §12 → `src/gui/screenshot.h`（留着）+ `ADR-0017 的「截图只给眼睛」`（"为什么截图不是验收"的唯一出处） |
| 14 | `src/gui/main.cpp:96` | **保留** | `--help` 文本里的 op 语法（动作稳定名 = `app_actions()` 里的那一个）。doc 的「跑 GUI 与自检」一节把 flag 的唯一来源写成 `--help` ⇒ 两条互为入口；字符串 ⇒ 字节冻结 |
| 15 | `src/gui/project_file.cpp:567` | **保留（指向已死）** | 报错文本里写着「这条适用域登记在 docs/build/qt-gui.md 的票 20 那一节」—— 那一节没了。它在**用户可见的报错字符串**里：改它 = 改输出字节 ⇒ 与本票"行为一个字节不许变 / 改动全在注释里"两条验收直接冲突。**本票不动，如实登记为残留**（要清它得开一条允许改输出文本、并把读这段文本的判据一起对账的票） |
| 16 | `src/gui/screenshot.h:27` | 改指 | 「写进 --help 与 docs/…」→ `唯一定义处；main.cpp 的用法文本取它`（数字的家在代码，别处只是副本） |
| 17 | `src/gui/screenshot.h:49` | 改指 | §12.2 → `tests/test_28_gui_screenshot.py 的 fontdir 那两条`（如实回显 / 没给就是 none） |
| 18 | `src/gui/shell.cpp:576` | 改指 | 「理由写在 docs/… 的「文件动作的真对话框（票 02）」那一节」→ `见 ADR-0017 决定 4 与 gui/file_dialogs.h 的 ③` |
| 19 | `src/gui/timeline.cpp:838` | **保留（指向已死）** | 与 #15 同一形状：**日志文本**里的 §19.2（字节冻结 ⇒ 不动） |
| 20 | `src/gui/timeline.cpp:900` | 改指 | §19.2 → `gui/edit_seam.h 的 carrier_not_reproducible_text()`（CLI 侧是拒绝） |
| 21 | `src/gui/timeline.cpp:929` | **保留（指向已死）** | 与 #15 同一形状：**日志文本**里的 §19.2（字节冻结 ⇒ 不动） |
| 22 | `src/gui/timeline.h:25-27` | 改指 | §14.7 + 「票 17 接上撤销栈之前这一列是常量」→ `撤销栈那四个数（undo_depth / undo_cursor / undo_record_calls / undo_dangling_deltas）在擦洗这条路上恒为 0`（字段名就是代码里那四个；历史那半句去掉） |
| 23 | `src/gui/timeline.h:289` | 改指 | §19.2 → `gui/edit_seam.h 的 carrier_not_reproducible_text()` |
| 24 | `src/gui/timeline.h:497` | 改指 | 「票面第 3 条的决定；理由见票面 Comments 与 docs/…」→ `它不是编辑数据：唯一落点 = 本类的 editor_camera()，没有第二条写路径` |
| 25 | `src/gui/timeline.h:581` | 改指 | §19.2 → `gui/edit_seam.h 的 carrier_not_reproducible_text()` |
| 26 | `src/gui/timeline_panel.h:57-58` | 改指 | §14.9/§19.3 + 「票 15 记录过的那条边界语义由这里取代」→ `它是 Scene::timeline.end 的唯一出口（sync_range_from_session()）`；装载记录仍然看得见（`load_end_frame()`，诊断用） |
| 27 | `src/gui/viewport.cpp:29` | 改指 | §13.7 → `Viewport::render() 里的 mat4_mul(projection, view)`（"唯一一处 P*V"在代码里指得出来） |
| 28 | `src/gui/viewport.h:111-113` | 改指 | §15.8 → `gui/gizmo.h 的 gizmo_hit_handle()`；同时把「没有做屏幕空间的手柄命中测试」改成**现状**：那件事后来在 gizmo.h 里做了，本控件仍然只喂像素（不参与、也不自己算） |
| 29 | `src/gui/viewport_rhi.h:37` | 改指 | 「票面要求的 D3D11…见 docs/… 抬头」→ 环境那半留在 docs（`见 docs/build/qt-gui.md 的版本 pin`），"为什么这么定"那半归 ADR（`后端在运行时选，见 ADR-0003`） |
| 30 | `src/gui/viewport_scene.h:110` | 改指 | §18 → `下面的 build_viewport_scene_from_session()`（这条口径的唯一实现） |

### 附带改的 8 处同类死指向（票面那条 grep 数不到）

| 位置 | 改法 |
|---|---|
| `src/gui/gizmo_session.cpp:1294` / `:1640` / `:1745`（三处同句） | `见 docs §19.2` → `gui/edit_seam.h 的 carrier_not_reproducible_text()` |
| `src/gui/edit_seam.cpp:272` | `docs §19.2` → CLI 侧的拒绝在 `eval/motion_edit_operator.cpp 的 motion_set_key` |
| `src/gui/gizmo_session.cpp:994` | `docs §18.6` → `tests/test_18_keyframing_loop.py` 的 keypose 那条 |
| `src/gui/gizmo_session.h:121` | `见 §18` → `gui/viewport_scene.h 的 build_viewport_scene_from_session()` |
| `src/gui/timeline.cpp:1372` | `docs §14.9/§19.3` → 越界判据跟的是活范围，装载记录只作诊断 |
| `src/gui/timeline.h:293` | `docs §19.3` → `活范围（live_end_frame / scene().timeline.end）` |

改完实测：`grep -rn "docs §|见 §1[2-9]" src/gui` ⇒ **0 处**；`grep -rn "qt-gui.md" src/` ⇒ **8 处**（= 下面保留的 6 处字符串 + 2 处注释）。

### 保留的 7 处里，哪 4 处是"本分"、哪 3 处是冻结的残留

* **本分**（怎么跑 / 怎么打包 —— ADR-0018 决定 1 说这就是 docs 该讲的）：#3、#4、#12、#14。
* **冻结的残留**（指向已死，但正文是输出文本）：#15 `project_file.cpp:567`（报错）、#19 `timeline.cpp:838`（日志）、#21 `timeline.cpp:929`（日志）。
  本票的两条硬验收是"行为一个字节不许变"与"`git diff` 过滤后不许出现非注释行"；改这三处**两条都会破**。要清只能另开一条允许改输出文本的票（并把它读的判据一起对账），本票不顺手做。

### 只改注释的证据（验收第 2 条）

```
$ git diff --stat
 src/gui/app_session.cpp   |  4 ++--
 src/gui/edit_seam.cpp     |  2 +-
 src/gui/edit_seam.h       |  6 +++---
 src/gui/editor_camera.h   |  4 ++--
 src/gui/file_dialogs.h    |  4 ++--
 src/gui/gizmo.h           |  4 ++--
 src/gui/gizmo_session.cpp | 12 ++++++------
 src/gui/gizmo_session.h   |  2 +-
 src/gui/main.cpp          |  4 ++--
 src/gui/screenshot.h      |  4 ++--
 src/gui/shell.cpp         |  2 +-
 src/gui/timeline.cpp      |  4 ++--
 src/gui/timeline.h        | 14 +++++++-------
 src/gui/timeline_panel.h  |  4 ++--
 src/gui/viewport.cpp      |  2 +-
 src/gui/viewport.h        |  6 +++---
 src/gui/viewport_rhi.h    |  2 +-
 src/gui/viewport_scene.h  |  2 +-
 18 files changed, 41 insertions(+), 41 deletions(-)

$ git diff -U0 src/ | grep "^[+-]" | grep -v "^[+-][+-]" | grep -v "^[+-]\s*//" | grep -v "^[+-]\s*\*"
（**空** —— 一条非注释改动都没有；上面这条管道的退出码 = 1）

$ 行尾逐文件实测（python，crlf vs lf）：src/gui/*.cpp|*.h 全部 crlf == lf
（CRLF 原样保持，一处都没变成裸 LF —— ADR-0016）
```

### 全量（原始输出）

`MMDM_QT_ROOT=D:\Koracan\...\.dsh\qt\6.11.2\msvc2022_64`，先包后测，两条命令：

```
$ MSYS_NO_PATHCONV=1 cmd /c "tools\pack.bat" --build-only
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-gui14\build\portable-build\mmdm.exe
[OK] portable build only

$ MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"
Ran 1532 tests in 1261.154s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1532 个用例全部通过
[OK] tests
```

### 计数账

* **用例数 1532 → 1532（一条不变）**：本票只改注释，没有加 / 删 / 改任何用例 —— 票面验收第 4 条（不许新增读 docs 文本的判据，两个方向都不许）⇒ 本票**不加用例**。基线 1532 与票 13 票面记的"1534 -> 1532"接得上。
* **skip：一条没加** ⇒ `[SKIP-CENSUS] 跳过 0 条`、`0 条：本机所有用例都真的跑了`。
* 改动面：18 个 `src/gui/**` 文件；**`docs/**` 一个字没动**、**`.scratch/` 的既有票面一个字没动**（本文件除外），`docs/adr/**` 一处没改。
* 行尾（ADR-0016）：18 个文件都保持 CRLF（逐文件 `crlf == lf`）。

### 没做成的事（如实记）

* 3 处指向已死的指向留在**输出文本**里（#15 / #19 / #21）—— 见上，本票的字节冻结挡着。
* `src/**` 里还有一批 `§NN` 指的是 **.scratch 的 plan / 票面小节**（`plan §17`、`票 14 §13.7`、`票 16 §16.6`…），不是这份 docs 的小节号 ⇒ **不在本票范围，一处没动**。
* 注释指向从今往后**没有判据盯着**（ADR-0018 决定 5：两个方向都不许）—— 下一次 docs 再重写，还得靠人把这 30 处再走一遍。这是**有意**的代价，不是本票的漏洞。

### 基线之后 master 又走了几步（如实记）

* 开工时 master = **6cb1805**（本分支的 base）。跑全量的那段时间里 master 又前进了：`c464ec5`（merge 票 11）→ `821c0d8`（票 15 票面）→ `03abeaa`（票 13 验收）→ `5ba04f4`（票 11 验收）。
* 本分支**没有**跟着动（base 一直是 6cb1805），主检出的工作区我一个字没碰。合并检查（只读，不改工作树）：`git merge-tree --write-tree master impl/gui14-comments-point-at-code` ⇒ **exit 0 = 无冲突**（票 11 改的是用法文本，我改的是文件头那条注释，不撞同一段）。合并后要不要在合并方的树上再跑一次全量，是合并那一步的事。


### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 6cb1805）。

**我核过"只改注释"这条**：自己跑了一遍它的 diff 过滤（`git diff -U0 6cb1805..<branch> -- src | grep "^[+-]" | grep -v "^[+-][+-]" | grep -v "^[+-][[:space:]]*//" | grep -v "^[+-][[:space:]]*\*"`）⇒ **零行输出**；18 个文件的 CRLF 逐文件保持（它自己逐文件数过 crlf==lf）；`docs/**` 与 `docs/adr/**` 的 diff 为空。

**计数账**：1532 → **1532，一条不变**（与票 13 记的 1534 → 1532 接得上）。

**我没有另跑一次全量**（如实记，这是有意的）：本票改动**全在注释**（上面那条过滤就是证据）、且它的全量在主检出上跑绿（`Ran 1532 / OK / 跳过 0 条`）；而票 12 正在同一台机器上跑真资产烘焙（分钟级），此时再压一次 25 分钟的全量只会拖慢它。**权威读数是交付前在冻结的最终 master 上那一次全量** —— 本票会被那一次覆盖。

**它给我的一条更正我也收下**：我派工里说"11 处引 §NN"是**我数错了** —— 实际是 **16 处**（17 个 § 标记），另有 **8 处同毛病但不写文件名**的死指向（`见 docs §19.2` 这种），一共 22+1 处被改指/删除。

★ **它按规矩停下的那 3 处，我没有放过，而是查清了根因（见票 16）**：`project_file.cpp:567`、`timeline.cpp:838/929` 三处的指向**写在输出文本里**（报错/日志的字句），改它=改输出字节 —— 与本票"行为一字节不变"直接冲突，所以它停在原地是**对的**。我顺着这条线查下去，发现同一类问题还有更硬的两处（用户可见字符串指向**根本不存在**的东西）—— 已立票 16。