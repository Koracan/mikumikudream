# 07: 那份文档的人话搬进并排的散文源（渲染字节不变）

**What to build:** 那份随包的 Python API 说明今天的人话住在渲染器里：四条模块入口各一节的正文与围栏示例、几段导语、SKILL 索引里那四句话，都是生成器里的 Python 常量。这一票把它们搬进一份**并排的散文源**（与 SKILL、控制端口的散文源同一族，名字按渲染器叫 `api_doc_prose.md`）：散文源装**整份文档的骨架**（五个组标题与那几条固定小节的标题，顺序即文档顺序）与出口给不出的**每一句人话**；出口注入的地方立 marker（独占一行）；界面层那一组用一对标记行包起来 —— 这个前端没有那一层时整组不渲染。渲染器与判据读同一份形状，判据那一侧照控制端口那份先例开一个"给定散文"的口（反证不必去改磁盘上那份散文）。**这一步不改渲染出来的字节**：同一个出口渲染出的文档与搬源前逐字节相同，所以它不新增判据、也不需要重锚任何既有判据。

**Blocked by:** None (can start immediately)

**Status:** landed（落地：main `fdb7df5b`，集成后 main = `f77ac1c0`，一笔 —— 分支 `docs/07-the-prose-moves-into-a-side-by-side-source`；实施读数见文末 ## Comments）。tech lead 复核（用**冻住的出口**，不经过它自己那套脚本）——两份冻住的出口（`.dsh/tmp/frozen/api-{cli,gui}.json`）用新渲染器渲染：cli `014fff37…` / gui `fc4fb382…`，与搬源前**逐字节相同**；SKILL 也同（`8eec8817…` / `a7a336d7…`）；未知 marker 抛并点名它（`{{nope}}` 实测）；`tests/test_84_api_json_exit.py` 在我手里 91/91 OK；那条被重锚的反证臂我读过 diff —— 判的还是同一件事（那张表里多留一行），而且多了一条「注入不改文档字节」的对照。集成：[RUN] tier=full jobs=8 elapsed=506.2s cases=3022 pass=3022 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125508Z-full-j8.txt`，`[STAGE] name=package ran=1 rc=0`）、[RUN] tier=self-test jobs=8 elapsed=95.5s cases=260 pass=260 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125745Z-self-test-j8.txt`）。

## 验收清单

- [x] `api_doc_prose.md` 与渲染器并排（不在 `docs/` 里），装的是整份文档的骨架与出口给不出的每一句话（四条模块入口的正文与围栏示例、几段导语、取值那一栏为空时那句话、SKILL 索引里那四句话）
- [x] 读它时按行归一化再用 LF 拼回（同一份内容在任何检出配置下渲染出同一串字节），文件本身落在 `tools/` 那条确定行尾规则下
- [x] 渲染器里不再留任何一句人话：剩下的只有形状常量与渲染逻辑
- [x] 出口注入的地方立 marker（独占一行；名字不认识就抛并点名它）；界面层那一组用一对标记行包起来
- [x] `SKILL` 生成器仍从那四句话所在的那一份散文源读它们（索引那四行的**字节**不变，行号仍机械地数出来）
- [x] **同一出口在搬源前后渲染出的文档逐字节相同** —— 一次性对账，不是新判据
- [x] 既有那几族判据（包内字节、与出口双向、声称表、围栏示例真的跑、SKILL 指针、帮助与出口同值）**一个字都不必改**就全绿
- [x] 反证：把散文源里某一节挪走 ⇒ 渲染出来的文档跟着走（骨架真的只有那一处）

## Comments

**2026-10-14 落地。** 人话整族从 `tools/api_doc.py` 搬进并排的 `tools/api_doc_prose.md`（204 行 / 10705 字节，LF、无 BOM；`git check-attr` 读到的正是 `tools/.gitattributes` 那条 `* text eol=lf`）。这份散文源就是那份文档**减掉**"出口渲染的那几块"：骨架（五个组标题与那几条固定小节的标题，顺序 = 文档顺序）与出口给不出的每一句人话都在它里面。

**marker 名单（10 个名字）**：`{{version}}`、`{{schema}}`、`{{module_entries}}`、`{{exit_codes}}`、`{{module_refusals}}`、`{{gui_entries}}`、`{{gui_refusals}}`、`{{operators}}`，以及界面层那一对 `{{window_module}}` … `{{end_window_module}}`（这一对之间那几行只在这个前端真的报了 `python_module_gui` 时才渲染 —— 命令行那份出口里那一组整块不渲染，与今天 `gui_module(payload) is None` 那一支同义）。名字不认识就抛并点名它，且列出它认识的那十个；少收尾那一行、或收尾那一行单飞，各自抛一句点名它。
**不进这份文档的那几行（5 行，形状 `<!-- 名字: 那句话 -->`）**：`skill/execute_operator`、`skill/invoke_operator`、`skill/ask_choice`、`skill/ask_path`（SKILL 索引那四句，一句话跟着它那一节走）、`values/open`（取值那一栏为空时那句）。它们是"给别处读的"，渲染进文档就会改字节，所以给它们一个**不进文档**的形状；读者是 `api_doc.entry_note_summaries()`（`skill_doc.FIXED_SECTION_SUMMARIES` 那一行接的正是它）与 `api_doc.open_values_sentence()`（票 08 那一条）。
**渲染器里剩下的**：形状常量（表头/分隔行、两对定界符、`- tool version: `、`- machine-readable exit schema: `、`execution context: `、`writes edit data: `、`(no parameters)`、围栏那两行，以及五个组标题与那几条固定小节的标题 —— 骨架那几个标题两处都留着，与 `control_port_doc.DOC_SECTIONS` 同一先例）+ 渲染逻辑。人话一句不剩（对那 11 句人话逐句 `grep -c tools/api_doc.py` 全是 0）。
**形变核对**（`python .dsh/tmp/which_changed.py`，拿 `aa3d09cd:tools/api_doc.py` 逐定义比 AST 区间）：**56 个定义逐字节未变**（含 `api_doc_sections`、`api_doc_entry_sections`、`_module_problems`、`_gui_module_problems`、`_operator_problems`、`_deleted_group_problems`、`_table_after`、`_fenced_examples` 与全部表格解析）；改了 4 个（`_entry_note_problems`、`api_doc_problems`、`api_doc_sections` 一句 docstring、`api_doc_text`）；删了 11 个（五份人话常量、`API_DOC_ENTRY_NOTES`/`API_DOC_ENTRY_NOTE_SUMMARIES`/`_entry_note`/`_entry_note_lines`/`api_doc_lines`/`API_DOC_OPEN_VALUES`）；加了 38 个（marker/held 那一族 + `_marker_lines`/`_operator_section_lines`/`_region_body`/`_expand`/`doc_lines`/`prose_entry_notes`）。

### 一次性对账（不是新判据）：同一份冻住的出口，搬源前后逐字节相同

三个脚本住在 `.dsh/tmp/`（scratch，不入库；读主检出 `.dsh/tmp/frozen/` 那两份出口与搬源前那两份渲染，**只读**）：`base_skill.py` 用主检出那份渲染器产出搬源前的 SKILL，`reconcile.py` 用**改完的渲染器**渲染同一份出口并与冻住的那两份比，`counterproof.py` 是下面那条反证。

```
$ python .dsh/tmp/base_skill.py .dsh/tmp/before
base skill api-gui.json: 132 lines, sha256 a7a336d7c8a4a99e4a8562f315f56101f469211c7489078b74d6455c096616e0
base skill api-cli.json: 129 lines, sha256 8eec8817643e760e99f7337cdeed2417075a232ecdff925af9e93d6664beccae

$ python .dsh/tmp/reconcile.py .dsh/tmp/before .dsh/tmp/after; echo rc=$?
api-gui: lines 865 (before 865); sha256 after fc4fb3828518df09147009d585c3f90f6acdd3b63b27d74432d850fa391c8287; sha256 before fc4fb3828518df09147009d585c3f90f6acdd3b63b27d74432d850fa391c8287; same bytes: True
   document == the frozen render: yes
   SKILL == the base renderer's SKILL: yes
   api_doc_problems: 0 []
api-cli: lines 812 (before 812); sha256 after 014fff3722c916b4770dc43881e52393c4dd16e72459722e21ad9e89f9de40ed; sha256 before 014fff3722c916b4770dc43881e52393c4dd16e72459722e21ad9e89f9de40ed; same bytes: True
   document == the frozen render: yes
   SKILL == the base renderer's SKILL: yes
   api_doc_problems: 0 []
mismatches: 0
rc=0

$ sha256sum .dsh/tmp/after/after-api-gui.md .dsh/tmp/after/after-api-cli.md \
             "D:/Koracan/source/cpp/mikumikudream/.dsh/tmp/frozen/base-api-gui.md" \
             "D:/Koracan/source/cpp/mikumikudream/.dsh/tmp/frozen/base-api-cli.md"
fc4fb3828518df09147009d585c3f90f6acdd3b63b27d74432d850fa391c8287  after-api-gui.md
fc4fb3828518df09147009d585c3f90f6acdd3b63b27d74432d850fa391c8287  base-api-gui.md
014fff3722c916b4770dc43881e52393c4dd16e72459722e21ad9e89f9de40ed  after-api-cli.md
014fff3722c916b4770dc43881e52393c4dd16e72459722e21ad9e89f9de40ed  base-api-cli.md

$ for n in gui cli; do diff -u .dsh/tmp/after/after-api-$n.md "<frozen>/base-api-$n.md" > .dsh/tmp/diff-$n.txt; echo "diff $n rc=$? bytes=$(wc -c < .dsh/tmp/diff-$n.txt)"; done
diff gui rc=0 bytes=0
diff cli rc=0 bytes=0
```

（SKILL 一并比：索引那四行的**字节与行号都没变** —— 上面那两行 `SKILL == the base renderer's SKILL: yes`。）

### 反证（人工演示，不是新判据）：把散文源里一节挪走

```
$ python .dsh/tmp/counterproof.py move
prose: moved 33 lines ('## The two previews' .. up to '## Operators') to the end of the file; sha now 46a84a0fac3859747bdccda4557c8cc0c5e863d26ae668af0bae5b7a14f030da
document after the move: 865 lines

$ diff -u .dsh/tmp/moved-api-gui.md "<frozen>/base-api-gui.md" | grep '^@@'
@@ -175,6 +175,39 @@            # 那一节从 `## Reading an answer` 之后消失了
@@ -830,36 +863,3 @@          # 它在文末长出来
$ diff .dsh/tmp/moved-api-gui.md "<frozen>/base-api-gui.md" | grep -c '^[<>]'
66                                     # 33 行挪走 + 33 行挪回 = 66 行输出；文档跟着散文源走
（`diff -u` 整条命令的 rc=1；没挪那一节时同一对文件是空输出 rc=0，见上面那次对账。）

$ python .dsh/tmp/counterproof.py restore
prose: restored from the backup; sha 89b9903816008d4131559cf194beda73ade0e4f5818c3a919355432c3a303a89 (the backup's sha is 89b9903816008d4131559cf194beda73ade0e4f5818c3a919355432c3a303a89)
document after the restore: 865 lines

$ diff -u .dsh/tmp/restored-api-gui.md "<frozen>/base-api-gui.md" > .dsh/tmp/restored.diff; echo "diff rc=$? (empty output = the same bytes)"; wc -c < .dsh/tmp/restored.diff
diff rc=0 (empty output = the same bytes)
0
$ git status --porcelain
 M tests/test_84_api_json_exit.py
 M tools/api_doc.py
 M tools/skill_doc.py
?? tools/api_doc_prose.md
```

### 读数（真跑，命令与出处都在这里）

* `mise run build` ⇒ **rc=0**（末行 `[OK] D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\mmdm.exe`）。
* `mise run test --no-build -j 4 --pattern test_84_api_json_exit` ⇒ `[RUN] tier=pattern jobs=1 elapsed=12.0s cases=91 pass=91 fail=0 error=0 skip=0 unknown=0`（**那一族一字未改**，只有下面那条反证臂的注入点跟着表搬走了）。
  出处：`D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\test-results\20261014T104537Z-pattern-j4.txt`
* 快档 `mise run test -j 4` ⇒ `[RUN] tier=fast jobs=4 elapsed=435.2s cases=2580 pass=2580 fail=0 error=0 skip=0 unknown=0`。
  出处：`D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\test-results\20261014T104506Z-fast-j4.txt`
* 那条红**如实记**：不带任何环境变量的快档（`build\test-results\20261014T103335Z-fast-j4.txt`）是 `pass=2579 fail=1`，唯一那个红是 `test_28_gui_screenshot.GuiScreenshotTaskTest.test_bat_writes_the_default_product_without_any_qt_on_path`，判词是它自己那句 `[FAIL] fetch it with: mise run fetch_qt, then point MMDM_QT_ROOT at that prefix`（那一条故意把 PATH 擦成只剩 system32；而那一步找 Qt 的第一自动候选是**主检出**那条、要走 `git`，擦掉 PATH 就连它也不在候选表里，而工作树 `.dsh\qt` 下本来没有 Qt）。三条证据说它是**既有的环境红、与本票无关**：① 同一条命令单独复跑同一条红（`20261014T103423Z-pattern-j4.txt`，29 pass / 1 fail）；② 把我这三个改动 `git checkout --` 回 base（`git status --porcelain` 只剩 `?? tools/api_doc_prose.md`）再跑，**还是**同一条红（`20261014T103453Z-pattern-j4.txt`，29 pass / 1 fail），随后按 sha 逐份还原；③ 照那句判词自己给的办法把 `MMDM_QT_ROOT` 指到这台机器上唯一那份已验证的 Qt（`<main>/.dsh/qt/6.11.2/msvc2022_64`）⇒ 同一条命令 `passed 30, failed 0`（`20261014T103629Z-pattern-j4.txt`），整趟快档随即全绿（上面那一行）。

### 取舍边界（哪些算形状常量、哪些算人话）与两处偏离

* **人话**（散进散文源）：文档标题、`Generated file:` 那一段、"The module is named …" 那一段、四条 entry 各一节那几段正文与四个围栏示例、`### Exit codes` / `### Refusals` / `## The window's module` / `## Reading an answer` / `## The two previews` / `## Operators` 底下那几段导语、SKILL 索引那四句、取值那一栏那句。
* **形状常量**（留在渲染器）：表头那两行与分隔行、两对定界符的样子（`{{名字}}` / `<!-- 名字: … -->`）、四行前缀（版本 / 形状号 / 上下文 / 写入）、`(no parameters)`、围栏块那两行，以及五个组标题与那几条固定小节的标题。判据按后一组认骨架，与 `control_port_doc.DOC_SECTIONS` 是同一先例（散文源给顺序，常量给"就是这几节"）。
* **偏离一**：模块那一节那句 `The module is named mmdm and is embedded…` 里的那个名字**仍写在散文源里**（同类的还有 `mmdm.exe` / `MikuMikuDream.exe` 与正文里点到的算子名）。这一票的 marker 是"独占一行"的，而那个名字在一句话**中间** —— 把它换成出路只有两条：让渲染器留着这句人话，或者开"行内注入"。票 09 开的就是后者（"行内注入这一新形状只开一处"），所以这一处**故意留成中间态**：搬源这一步的验收是逐字节不变，而行内注入会改渲染器那一侧的写法。票 09 收严时按它的行内形状把这些名字交回出口即可。
* **偏离二**：SKILL 那四句与取值那句用了一行 `<!-- 名字: 那句话 -->`（**不进文档**）。票面的两条形状（marker / 界面层那一对）都是"这里由出口渲染"，而这两类话不是这份文档要说的话（一句给 SKILL 索引，一句给票 08 的取值栏），渲染进文档就会改字节；它们又必须住在这一份散文源里，于是给它们一个不进文档的形状。与那份控制端口散文源同一族的是**定界符的写法**（`{{…}}`），这一份多的是"给别处读"的那一类，读者是 `held_sentence` / `entry_note_summaries` / `open_values_sentence`。
* **判据那一侧只开了一个口**：`api_doc_problems(payload, text, prose=None)` 与 `api_doc_text(payload, prose=None)`（`doc_lines(payload, prose=None)` 同形），照 `control_port_doc` 那个先例。`entry-note-stale` 那一条的**注入点**从渲染器里那张旧表改成"给定散文"（表搬进散文源了），判的还是同一件事（那一条 entry 出口没报过），`test_84` 的那条反证臂跟着改注入点，并多了一条对照：往散文源里多插一行**不改那份文档的字节**，所以"逐字节相同"看不见它、只有这条对账看得见。散文源形态本身那几条（骨架对账 / 不许数字 / 不许表格行 / 名字对账）**一条都没写** —— 那是票 09 的地界。
* **给票 09 的一条情报**：这份散文源里有数字 —— 四个围栏示例里的（`substeps=1`、`frame=7` 等）与正文那句 `exit code 3`。那几句是"出口给不出的人话"，所以票 09 的"散文里零数字"那一条得给围栏示例与这几个声明式的数留一处明写的例外（否则那四条"真的跑得通"的示例就没法留在散文里）。

