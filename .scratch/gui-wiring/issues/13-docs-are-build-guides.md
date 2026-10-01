# 13: docs 回本分：环境与构建；实现细节与历史**删掉**（不搬家）

**What to build:** 让 docs/build/** 回到本分（环境 + 构建 + 跑 + 校验 + 打包入口），把实现细节与逐票叙述**从 docs 里删掉**（代码是唯一标准、历史在 .scratch），并**拆掉那些逼着别人往 docs 里写实现细节的判据**。

**Blocked by:** 11、12（它们会动 docs —— 已通知它们**不许**再碰 docs）

**Status:** done（★ 与下面验收清单的两处差异见 Comments 的「上游更正」：第 32/33 条与第 36 条按用户口径**撤销** —— 不写读 docs 文本的判据，两个方向都不写）

## 为什么（用户原话）

> 现在的 docs/build/qt-gui.md 完全名不副实，它本来应该简单地指导"怎么配置好qt的编译环境，怎么编译"，但是里面充满了 gui 的实现和使用细节。doc 里不应该记录这种东西，"实现长什么样"的唯一可靠标准是代码本身，写到 doc 里就立即变成债务。.scratch 是另一回事，它本身就是追踪历史的，而且 docs\agents\issue-tracker.md 也写明了不要把它当作决策依据；ADR 记录的是指导思想，也不是这些细节

现状量过了：docs/build/qt-gui.md **980 行**，按票分节（"窗口接线（票 01）"…"视口的鼠标导航（票 10）"），还有一份写死过 1018 → 1138 → 1469 → 1474 的用例数表（现已过期；我先把那一节改成"总数以实测为准"）。

★ **更要紧的发现**：判据在**逼**这份债长期存在 —— tests/test_62_viewport_timeline_binding.py 有一条 test_the_docs_have_a_section_for_the_binding，断言 docs 里**必须**出现「票 04」/ Viewport::uploads() / viewport=WxH；test_64 同一形状（「票 07」/ [PIXELS] / test_61 / 1280x800）；test_66、test_28 也各有 doc 文本断言。**只要还在按票加实现细节，就有判据盯着别人继续往里写。**

## 交付物

| 文件 | 作用 |
|---|---|
| docs/build/qt-gui.md | 重写成**速查**（只留：版本 pin / 装 Qt / 设 MMDM_QT_ROOT 编译 / 跑 GUI 与冒烟自检 / 校验脚本 / 打包入口指针）。目标是短文件（我估 100~150 行）。凡是"实现长什么样"、"某一票当时怎么做"、"某个 op 打印什么"的段落一律删 —— **不搬家**：代码与测试是标准，过程在票面 |
| docs/build/fk-ik-edit-pipeline.md、portable.md、vendor-refs.md、python-pin.md | 同样过一遍：只留"怎么配 / 怎么编 / 怎么打包 / 怎么校验"；packaging 的步骤属于本分，留着 |
| docs/mmd-oracle-refresh.md | 它是"怎么刷新 oracle"的**操作手册** ⇒ 步骤留下，实现叙述与历史删掉 |
| CONTEXT.md | 只留现状词条（这个领域现在管它叫什么、它是什么）；**不许**记"哪一票改成了这样" |
| docs/adr/** | ★ **只许修错字/死链**；既有的决定、证据、日期**一个字都不许动**（ADR-0018 说清了：ADR 是带日期的决定记录） |
| tests/test_62、test_64、test_66、test_28 | **删掉**要求"实现细节写在 docs 里"的断言（含 test_28 的"文档那一半"）；这些断言原来覆盖的**行为**判据一条都不许少 |
| tests/test_14/15/16/17/18/19/36 的 docstring | 里面写着"见 docs/build/qt-gui.md §NN" —— 那些 §NN 已不存在；改成指向**代码/测试**，文案要与事实相符 |
| 新判据（放哪由你定，例如 tests/test_69_docs_are_build_guides.py） | **反向**判据：docs 里出现实现/历史味道的内容 ⇒ **红** |

## 验收清单（要有牙）

- [ ] **反向判据**（会红的那条）：扫 docs/**（docs/adr/** 除外），命中以下任一 ⇒ 红并点名**文件与行**：① `Ran <数字> tests` 或任何写死的用例数 / 耗时；② "票 NN" 当叙述或当依据（`见票 04 的…` 一并禁掉 —— docs 里不许拿 .scratch 当依据）；③ 逐条 op / 字据清单（如 --window-op 的 op 表、[NAV] 的字段表）。界限写进票面，判据里实现同一个界限。
- [ ] **本分必须还在**（正面判据）：docs 里**确有**这几件事 —— 装 Qt（tools/fetch_qt.bat）、设 MMDM_QT_ROOT、tools/build.bat、tools/test.bat、tools/verify_qt.py、跑 --smoke-test / --self-test、打包入口（tools/pack.bat 与 docs/build/portable.md）。
- [ ] **没有判据再要求"实现细节写在 docs 里"**：全仓 grep 一遍 doc 文本断言（docs + assertIn），命中即红；四条已知的（test_62/64/66/28）必须消失，且它们覆盖的**行为**判据仍在（红绿要对得上）。
- [ ] **文件规模如实记账**：docs/build/qt-gui.md 的行数写进票面（目标 100~150 行；若你觉得该更短，说明理由即可）—— 这条不是判据，是账。
- [ ] **反证**（真做，至少两条，共用同一个判据函数）：A 往 docs/build/qt-gui.md 塞回一段实现细节 + 一行 `Ran 1474 tests` ⇒ 反向判据红并点名；B 把"设 MMDM_QT_ROOT"那一步删掉 ⇒ 正面判据红。
- [ ] **ADR 不许被动**：git diff docs/adr/ 为空（除非只改了错字/链接 —— 那也要逐条列出）。
- [ ] 不许改 src/；不许新增 skip；全量 ⇒ OK + [SKIP-CENSUS] 跳过 0 条；票面写计数账（用例数会**减少**几条 —— 那就是被拆掉的债，逐条列出）。

## 纪律

1. **删，不搬家**：docs 里删掉的实现细节**不许**搬进 docs/adr、CONTEXT.md 或别的 .md；代码与测试是可靠版本，.scratch 票面是过程版本。
2. **一处事实一处来源**：--help / 探针 op 清单的唯一权威是代码（票 11 正在做"用法文本与 --help 同源"）。
3. 判据的牙要长在**红得准**上：点名文件 + 行 + 命中哪个模式。
4. 用户口径与票面冲突时，以用户口径为准，并在票面里写清你按哪一条做了什么。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-gui13`，分支 `impl/gui13-docs-are-build-guides`，基线 **845551a**（= master 上 ADR-0018 + 本票）。
  master 之后又走了两步（`7798929` 修正 ADR-0018、`7b4fe6b` 改 AGENTS.md），**不在本分支的 base 里**；本分支一个字都没动 `docs/adr/**` 与 `AGENTS.md`，合并时不会互相覆盖。
* 实现提交：**1f5ad6e**（18 个文件：docs ×5 + tests ×13）。
* 票面提交：本提交（只动本文件）。

### 上游更正（用户口径优先 —— 记清按哪一条做了什么）

派工时验收清单的**第 32 条（反向判据）与第 33 条（正面判据）已撤销**，第 36 条的反证 A/B 随之作废。用户裁定：
"拿代码钉文本的做法弊大于利，不如直接删了；两个方向都不要"。所以本票**没有**写 `tests/test_69_*` 之类的 doc 文本判据，也**没有**补任何替代判据。本票实际按用户口径执行：

1. 删掉那三条读 docs 文本做断言的用例（第 34 条的前半）；
2. 用**行为**反证证明删掉的是债、不是牙（第 34 条的后半，原始输出见下）；
3. docs 只做**散文层面**的回本分：实现细节与逐票叙述删掉、不搬家（第 42 条的纪律照旧）。

派生口径（评审口径，**不是判据**）：docs 里不拿"票 NN"当叙述或依据、不写会过期的数字（用例数 / 耗时 / 某次实测的字节）、不抄逐条 op / 字据清单 —— 一处事实一处来源。
全仓普查（一次性脚本，不进 `tests/`）：`tests/` 里**已经没有**任何打开 docs 文本再断言内容的用例；剩下的 `docs/...` 出现处全是 docstring / 注释（指向 `docs/agents/**` 这些仍然有效的文档）或 path fixture。

### 行数账（实测：`git show 845551a:<file> | wc -l` 对比工作树）

| 文件 | 基线 | 现在 | 删了什么 / 留了什么 |
|---|---|---|---|
| docs/build/qt-gui.md | 980 | **64** | 重写为速查：版本 pin（Qt 6.11.2 / win64_msvc2022_64 / qtbase / aqtinstall commit + tarball sha256）、装 Qt（`tools/fetch_qt.bat`）、设 `MMDM_QT_ROOT` 编译（`tools/build.bat` / `tools/test.bat`）、跑与自检（`--version` / `--self-test` / `--smoke-test` + `QT_QPA_PLATFORM`）、校验构建（`tools/verify_qt.py`）、打包入口（`tools/pack.bat` → `docs/build/portable.md`）。按票分节的实现叙述、探针字据、像素口径、op 表、用例数表**全删**（不搬家） |
| docs/build/portable.md | 120 | 122 | 删票号叙述（★票 06★ / 票 09 / 票 10 的项数）与逐条用例账（清单交给脚本自己）；反证那节改成"每条自己造坏输入、真的跑一遍"。packaging 的步骤按票面要求**留着** |
| docs/build/fk-ik-edit-pipeline.md | 104 | 104 | 删实测 sha256 / 规模数字、`45/45`、"判什么（45 条）"的逐条清单（唯一来源是代码） |
| docs/build/vendor-refs.md | 55 | 55 | 删"四条反证"的计数与逐条清单 |
| docs/mmd-oracle-refresh.md | 308 | 289 | 步骤全留；删票号 / 日期 / `plan §NN` / 实测残差与"哪一票改了哪一句"；§8 从入库历史表改成指向 `assets/oracle/README.md` |
| CONTEXT.md | 195 | 195 | 已经是现状词条（无票号、无"哪一票改成这样"）⇒ **未改** |
| docs/build/python-pin.md | 26 | 26 | 本来就只有 pin 与三条链路的校验 ⇒ **未改** |

比票面估的 100~150 行更短（**64 行**）：写长只能靠把实现细节搬回去。速查该有的六件事一件不少（装 / 设 MMDM_QT_ROOT / 编 / 跑与自检 / 校验 / 打包入口），再删就少东西了。

### 删掉的用例（逐条 + 它们原来"看着"的行为在哪仍被盯着）

1. `tests/test_62_viewport_timeline_binding.py::test_the_docs_have_a_section_for_the_binding` —— 断言 docs 里**必须**出现「票 04」/ `Viewport::uploads()` / `viewport=WxH`。
   行为仍在：同文件的探针判据（真控件像素 / 真上传账本 / 帧变重传）+ `test_64` 的 `[PIXELS]` 逐字相同。
2. `tests/test_64_window_input_parity.py::test_the_docs_have_a_section_for_the_pixels` —— 「票 07」/ `[PIXELS]` / `test_61` / `1280x800`。
   行为仍在：同文件的 `assert_window_input_invariant`（widget == assembly == picking 逐字相同 + 在骨投影到的像素上拾取）。
3. `tests/test_66_viewport_navigation.py::test_the_docs_and_the_walkthrough_notes_name_the_navigation` —— 读 docs（「票 10」+ 键位表词）**并**读 `CONTEXT.md`（「编辑器相机」）。
   **保留**同一函数里判**代码**的那半条（`tools/portable_common.py` 的 `WALKTHROUGH_NOTES` 必须点名 `mmdm_action_view_align_camera`，否则打包红），函数改名 `test_the_walkthrough_notes_name_the_navigation`。
   导航那批**行为**判据没动：`GestureTest` / `OneCameraTest` / `LeftButtonIsNotNavigationTest`。

另外：`tests/test_28_gui_screenshot.py` **没有**活的 doc 断言（它的"文档那一半"早就搬到一个**已不存在**的 `docs/verify/`），只清了 docstring；`tests/test_60_file_actions.py` 的 `NOT_A_MODEL = "docs/build/qt-gui.md"` 是**路径夹具**，**没动**。

顺手清理失效指向（第 27 条的延伸）：`test_14/15/16/17/18/19/28/36` 里的 `docs/build/qt-gui.md §NN`（与 `docs §21*`）全部改成指向**代码/测试/票面**；另清掉 `test_02_dsh_root.py` 与 `test_11_cli_closure.py` 里那两个**已不存在**的 `docs/verify/test_doc_*.py` 指向。

### 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿）

弄坏的行为 = **票 10 那处"拾取回退到会话相机"的转发**：`src/gui/gizmo_session.cpp` 的 `camera_view()` 从 `timeline().camera_at(...)` 改回 `session_camera_only(...)`（装配仍用编辑器相机 ⇒ 两台相机）。**只看** `test_66`：

```
Ran 35 tests in 12.529s

FAILED (failures=14)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[FAIL] 35 个用例，14 个失败/出错
```

红里点名的是**头号判据**（装配 vs 拾取），不是措辞：

```
AssertionError: '0' != '1' : 装配用的相机（52b897e428b89b50…）与拾取用的相机（55aa5a845fef1559…）不是同一台（会话相机 55aa5a845fef1559…）
[NAV] window op 3 … gesture=orbit phase=drag button=middle … assembly=52b897e4… picking=55aa5a84… session=55aa5a84… cameras_matched=0 upload=52b897e4… widget_camera=52b897e4… handled=1 delivery_failures=0
```

**同时**把被删的那三条断言**原样**（探针脚本 `.dsh/probe/old_doc_assertions.py`，不进仓库、不是判据）指向**删除前那份 980 行文档**跑一遍 —— 仍然**绿**：

```
[GREEN] .dsh/probe/qt-gui-HEAD.md：三条被删的 doc 文本断言全部满足
```

⇒ 它对行为一无所知：行为坏了它照样绿（这正是"拿代码钉文本"的病）。还原之后：

```
Ran 35 tests in 14.054s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 35 个用例全部通过
```

顺带：同一探针指向**新**文档 ⇒ `[RED] docs/build/qt-gui.md：16 条不符` —— 那三条断言会**逼着**人把实现细节写回 docs，这就是它们必须消失的理由。

### 计数账

* 收集到的用例：基线 **1534**（本机用同一套发现器对 master 的 `tests/` 数出来的）→ 现在 **1532**。
  少的 2 条 = 上面第 1、2 条；第 3 条同名保留（只删了读文档那半），**不减少**用例数。
* 全量（带 Qt：`tools\pack.bat --build-only` 之后 `tools\test.bat`）：

```
Ran 1532 tests in 1240.251s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1532 个用例全部通过
[OK] tests
```

* **没有新增任何 skip**；`git diff 845551a -- src docs/adr` **为空**（src/ 与 ADR 都没动；ADR 的错字/死链一处都没改 —— 没有需要改的）。

### 没做成的事（如实记）

* `src/**` 里还有 **30 处**注释/用法串写着 `docs/build/qt-gui.md`，其中 **11 处**引的 `§NN` 在这次重写后**不存在**了（派工明令**不许改 src/**）。它们该改指代码、或删掉那半句 —— 那是另一票（同一形状：`docs §21.2`、`"docs/build/qt-gui.md 的那一节"`）。
* `docs/agents/**` 没动：它们不在本票交付物里，且本身就是给 agent 的纪律文档。
* 本分支 base 里的 ADR-0018 仍是"取而代之是一条反向判据"那一版；修正版在 master 的 `7798929`（不在本分支上，也不该由本票改）。

### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：0365bdd（no-ff；基线 845551a）。全量在**主检出**上自己跑了一遍（日志 build/logs/gui13-accept.log）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1532 tests in 1418.303s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1532 个用例全部通过
TEST_RC=0
```

**计数账**：1534（票 11 之前我实测的基线）− 2（被删掉的两条 doc 断言）= **1532 实测** ⇒ 与票面一致。第三条是**改名保留**（判代码的那半条：`tools/portable_common.py` 的 WALKTHROUGH_NOTES 必须点名 `mmdm_action_view_align_camera`），所以不减。

**我自己读了那份新文档（64 行，从头到尾）**：它现在只讲环境与构建 —— 版本 pin（每一行都写出**唯一来源**：fetch_qt.bat / verify_qt.py / cmake）、装 Qt、设 MMDM_QT_ROOT 编与测（含"未设 ⇒ 合法地跳过 GUI"与"指错 ⇒ configure 当场红"）、跑 GUI 与自检（`--version`/`--self-test`/`--smoke-test`/不带参数=产品窗口；**用法文本的唯一来源写成 `src/gui/main.cpp` 的 `--help`**）、校验这个构建（rc 与五组断言）、打包入口。开头那句把四个去处钉死：实现→`src/`、判据→`tests/`、过程与历史→`.scratch/`、指导思想→`docs/adr/`。**这是一份"照着做就能把 Qt 环境搭起来、把 GUI 编出来"的文件**，不再是一份实现说明书。

**我抽看了其余 docs 的 diff**：`mmd-oracle-refresh.md` 308→289（它是操作手册 ⇒ 步骤留、叙述删）、`portable.md` / `fk-ik-edit-pipeline.md` / `vendor-refs.md` 同尺子；`CONTEXT.md` 与 `python-bin.md`（以及 `docs/adr/**`）**未动**（`git diff 845551a..HEAD -- docs/adr` 为空，我核过）。

**它那条反证我认为是本轮最有说服力的一条**：把票 10 的相机转发真的弄坏 ⇒ 14 条**行为**判据红（`cameras_matched=0`）；而把**被删掉的**三条 doc 断言指向删除前那份 980 行文档 ⇒ **仍然全绿**（对行为一无所知）；指向**新**文档 ⇒ 16 条不符（即它们会逼着人把细节写回 docs）。三条断言"值多少钱"因此有了实测答案 —— 这就是"拿代码钉文本弊大于利"的证据。

★ **我自己的过程失误，记在这里**：我在这次验收**还在跑**的时候就把票 11 合进了主检出。这次没出事（日志是 1532 条、rc=0 —— 说明它量的是**枚举那一刻**的那棵树，若它看见了票 11 的树就该是 1561 条、或者被陈旧守卫以 rc=2 拒掉），但这**不该发生**：验收必须跑在**冻结的检出**上。规矩记下：**合并前先看有没有在跑的验收**；交付前那次在最终 master 上的全量才是权威读数。

**我接受的披露**：`src/**` 里还有 30 处注释指向这份文档、其中 11 处引的 `§NN` 已不存在（本票明令不许改 src/）⇒ 已立**票 14** 逐条分类处理。