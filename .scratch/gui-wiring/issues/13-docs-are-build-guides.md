# 13: docs 回本分：环境与构建；实现细节与历史**删掉**（不搬家）

**What to build:** 让 docs/build/** 回到本分（环境 + 构建 + 跑 + 校验 + 打包入口），把实现细节与逐票叙述**从 docs 里删掉**（代码是唯一标准、历史在 .scratch），并**拆掉那些逼着别人往 docs 里写实现细节的判据**。

**Blocked by:** 11、12（它们会动 docs —— 已通知它们**不许**再碰 docs）

**Status:** ready-for-agent（tech lead 已写 ADR-0018 定下口径；本票是它的执行）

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