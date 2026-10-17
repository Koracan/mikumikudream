# 09: 散文源的严格形态（三份一起）

**What to build:** 三份散文源今天各按各的来：控制端口那份有结构性的保证（散文里没有一条名字、没有一个数字、没有一行表格，名字与数字整段由出口注入），另外两份的散文里点着名、写着数。这一票把同一条纪律立到**三份**上：散文源里零名字、零数字、零表格行，需要点名或报数的地方整段（必要时**行内**）由出口注入。于是"渲染出来的文档里每一个名字与每一个数字都证明来自那个二进制"这句话在结构上成立，而不靠人记着。同时把那条与既有实践不一致的 ADR 补记一句说清新口径，并把两个词条落进词汇表。

**Blocked by:** 07

**Status:** landed（落地：main `f77ac1c0`，一笔 —— 分支 `docs/09-the-prose-sources-carry-no-names-and-no-numbers`；实施读数见文末 ## Comments。**三份随包文本的字节零变化**）。tech lead 复核——**退回一处并补做**：`docs/adr/0026` 新加那一节的标题前少了空行（与那一份里另外两个 `## ` 标题形状不一致），补上（`git diff` 逐字只有 1 insertion）。逐字节：我从 git 里取出**改动前那一份渲染器**（`44477565` 的 `tools/`），与改动后那一份对**同一份冻住的出口**各渲染一次 ⇒ doc/skill/port 三份 sha **全同**（`a4b08b61…`/`18164bbb…`、`a7a336d7…`/`8eec8817…`、`ee5f9ca9…`）；三份散文源的形态我自己量过（围栏与 marker 之外的数字 0、表格行 0、**反引号 token 与出口名字集合的交集 0**；204/77/228 行）。它那条最小忠实的偏离我认：名字那一类出口不报该键时**回填 + 判词点名**（不当场抛），因为那两条既有反证臂要从改过名的出口渲染，抛会把「红」变成「error」。集成：[RUN] tier=full jobs=8 elapsed=506.2s cases=3022 pass=3022 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125508Z-full-j8.txt`，`[STAGE] name=package ran=1 rc=0`）、[RUN] tier=self-test jobs=8 elapsed=95.5s cases=260 pass=260 fail=0 error=0 skip=0 unknown=0（`build/test-results/20261014T125745Z-self-test-j8.txt`）。

## 验收清单

- [x] 三份散文源里没有一个数字（marker 与围栏块之外）、没有一行表格、没有一条手写的名字；名字与数字都由出口注入
- [x] 行内注入这一新形状只开一处，并把它的边界写清（见 Comments 第一节）
- [x] 判据照控制端口那三条推广到三份：骨架对账、散文里不许有数字与表格行、名字必须来自出口（"名字"按散文源里写成**反引号**的 token 认，对照集合由出口构造）
- [x] 反证：往任一散文源的**散文行**里手写一个名字或一个数字 ⇒ 红并点名那一行与那个名字/数字；挪走一节 ⇒ 骨架红
- [x] 三份渲染出来的文档内容不因这次收严而改变：**逐字节不变**（比"语义不变"更强，见 Comments 读数）
- [x] 那条 ADR 的补记写清新口径（散文源住在渲染器旁边，条件是它不写名字与数字、或那些名字与出口对账），旧正文一字不改
- [x] 词汇表加词条把两个意思分开叫：**入口**（命令行子命令）与**模块入口**（模块里的可调入口）
- [x] SKILL 与那两份文档既有那几族判据全绿；产物字节零变化

## Comments

**2026-10-14 落地。** 改了三样：三份散文源（`tools/api_doc_prose.md` / `tools/skill_prose.md` / `tools/control_port_prose.md`）、三个渲染器（`tools/api_doc.py` / `tools/skill_doc.py` / `tools/control_port_doc.py`）、一个新模块 `tools/prose_forms.py`（那几条判据与那一处行内注入的**唯一**实现），外加判据（`tests/test_84_api_json_exit.py`）、ADR-0026 的补记、`CONTEXT.md` 的两个词条与本票面。控制端口那一份散文源**一个字节都没动**（它本来就是这一族的先例）；它换的是判据的住处。

### 一、名字 / 数字 / 围栏块 / 行内注入：这一票定下的边界

**名字怎么认、对照集合从哪来。** 名字按散文源里**一个反引号块里的那一个 token 整串**认（整串相等才算命中），对照集合由出口构造：算子名、模块名与模块入口名、异常名、参数名（带与不带那两个横线）、闭集取值名、控制端口那几个请求名、每一张字段表的字段名与那两条常量的名字。**不进**这个集合的：程序名（`mmdm.exe` / `MikuMikuDream.exe`）、包装程序名（`mmdm-mcp`）、路径（`./PYTHON-API.md`）、环境变量名（`PATH`）、标志拼法（`--help` / `--api-json`）—— 它们不是出口声明的名字；整串相等这条读法也让 `mmdm-mcp op state` 那样的一串命令不会被拆开去撞 `state`。

**数字在哪一行都不许有，除了两个地方。** 散文行一个数字都不许有；**marker 里**与**围栏代码块里**不数。围栏那条例外的理由写死在实现旁边：那四条模块入口的示例真的会被跑（判据把围栏块那几行**原样**喂给程序），往里面塞注入会改掉被判据真跑的那串字节。例外宽不出围栏块：散文行里手写一个数字照样红（反证②），围栏块没关上也算红（`*-prose-fence`，不然文件剩下的每一行都会被划进例外里）。

**行内注入只有一处、一类一个找法。** 整段注入照控制端口那一族（`{{名字}}` **独占一行**）；句子中间点名与报一个数走**行内**那一处 `{{类:键}}`（`prose_forms.expand_inline`）。类表是闭的：`module` / `module_entry` / `operator` / `parameter` / `value` / `op` / `exit_code`（退出码那一类的键是出口 `exit_codes` 里那一格的**结果名**，回填的是出口给那个结果的那个码 —— 出口没有别的把柄抓住一个码）。回填的**是出口自己的拼法**。两类形状不许混：不带分隔符的 marker 出现在一行中间 ⇒ 抛。

### 二、三份散文源各自改了什么

- `tools/skill_prose.md`：13 处行内 marker。`mmdm.invoke_operator('evidence')` / `('appearance')` 拆成 `{{module:mmdm}}` + `{{module_entry:invoke_operator}}` + `{{operator:…}}`（同一句话里的名字都点了名）；`widgets` / `phases` 走 `{{op:…}}`，`--preview` 走 `{{parameter:preview}}`（回填带横线的那一格），`export` 走 `{{value:export}}`，`set_preview` / `reset_physics` 走 `{{operator:…}}`。行边界一个字符都没动，所以渲染出来的字节同。
- `tools/api_doc_prose.md`：那一处数字（`exit code 3`）**选的是注入**，不是改成不以数字出现的说法。依据：那段话逐字跟着出口那张退出码表里的 `NoInvoke` 那一格（"this front end offers execute only for it"），`{{exit_code:NoInvoke}}` 回填的就是出口报的那个码 —— 于是散文源里一个数字都没有，而那句话**逐字节同**；改说法会动这份随包文本的字节，而 `tests/test_108*` / `test_118*` 那两族是按段按关键字判的，动措辞是另一笔账。
- `tools/control_port_prose.md`：不动。

### 三、判据：一个实现，三份共用

`tools/prose_forms.py` 装那五条：`skeleton_problems`（散文源的 `## ` 标题 == 渲染器钉住的那一份节表：`API_DOC_SECTIONS` / `SKILL_SECTIONS` / `DOC_SECTIONS`，顺序在内）、`prose_fence_problems`、`prose_number_problems`、`prose_table_problems`、`prose_name_problems`，外加 `inline_problems`（每一个行内 marker 的键都得在出口里找得到）与 `export_names`（对照集合）。三个渲染器的 `api_doc_problems` / `skill_doc_problems` / `control_port_doc_problems` 读这一份；`control_port_doc._skeleton_problems` / `prose_number_problems` / `_prose_table_problems` 变成薄壳（名字照旧，测试与打包脚本读的就是它们）。`skill_doc_problems` 与 `skill_doc_text` 各多一个 `prose=None` 的口子（与另外两份同形，反证不必去改磁盘上那份散文）。

### 四、读数（全部来自真跑）

```
$ mise run build; echo rc=$?
[INFO] configure D:\Koracan\source\cpp\mmdm-wt\pkgdocs -> D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build
[INFO] build
[OK] D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\mmdm.exe
rc=0

$ python .dsh/tmp/t09/accept09.py            # 形态读数 + 渲染两次 + 与两份冻住的出口对金标
the export this run reads: build/mmdm.exe --api-json (schema mmdm.api/4, 44 operators)
the set of names built out of that export: 284 names

== 1. three prose sources: headings / numbers / table rows / backticked names ==
api-doc (tools/api_doc_prose.md, 204 lines)
   headings (5): ['## The module', "## The window's module", '## Reading an answer', '## The two previews', '## Operators']
   number hits outside a marker and outside a fence: 0 []
   table-row hits: 0 []
   backticked tokens: 1; of them declared by the export: 0 []
   digits that live inside a fenced block (the one exception): 2
   inline markers: 1 ['{{exit_code:NoInvoke}}']; block markers: 10; markers the export does not report: 0 []
skill (tools/skill_prose.md, 77 lines)
   headings (2): ['## How to call it', '## Where the interfaces are written down']
   number hits outside a marker and outside a fence: 0 []
   table-row hits: 0 []
   backticked tokens: 18; of them declared by the export: 0 []
   digits that live inside a fenced block (the one exception): 0
   inline markers: 13 ['{{module:mmdm}}', '{{module_entry:invoke_operator}}', '{{operator:evidence}}']; block markers: 0; markers the export does not report: 0 []
control-port (tools/control_port_prose.md, 228 lines)
   headings (10): ['## What this is', '## One conversation', '## Writing a request', '## The requests', '## What a response looks like', '## Queueing and busy', '## Control-class requests', '## Exit codes', '## When a request is wrong', '## Three facts about this port']
   number hits outside a marker and outside a fence: 0 []
   table-row hits: 0 []
   backticked tokens: 0; of them declared by the export: 0 []
   digits that live inside a fenced block (the one exception): 0
   inline markers: 0 []; block markers: 13; markers the export does not report: 0 []

== 2. the three rendered texts: twice, byte for byte, LF only ==
PYTHON-API.md: 54469 bytes, run1 == run2: True, sha256 18164bbbbf1a69f400fc20fc62b78276e8e7e91b6f7ebe33dcaafc86d47a10d3, CR bytes 0
SKILL.md: 13562 bytes, run1 == run2: True, sha256 8eec8817643e760e99f7337cdeed2417075a232ecdff925af9e93d6664beccae, CR bytes 0
CONTROL-PORT.md: 24882 bytes, run1 == run2: True, sha256 ee5f9ca9dec9753b137a0e8169b7edf42d7baac380bec1a6e12b19c759eff595, CR bytes 0

== 3. the same three rendered from the two frozen exports (the goldens) ==
api-gui.json PYTHON-API.md sha256 a4b08b6195700bd32ac8e772107377b35f344ec0063448084823f44944ba966e
api-gui.json SKILL.md sha256 a7a336d7c8a4a99e4a8562f315f56101f469211c7489078b74d6455c096616e0 <= golden: True
api-gui.json CONTROL-PORT.md sha256 ee5f9ca9dec9753b137a0e8169b7edf42d7baac380bec1a6e12b19c759eff595
   problems: [] [] []
api-cli.json PYTHON-API.md sha256 18164bbbbf1a69f400fc20fc62b78276e8e7e91b6f7ebe33dcaafc86d47a10d3
api-cli.json SKILL.md sha256 8eec8817643e760e99f7337cdeed2417075a232ecdff925af9e93d6664beccae <= golden: True
api-cli.json CONTROL-PORT.md sha256 ee5f9ca9dec9753b137a0e8169b7edf42d7baac380bec1a6e12b19c759eff595
   problems: [] [] []
（搬源前那一份基线（同一对冻住的出口、改动之前的渲染器）逐字节相同：SKILL a7a336d7… / 8eec8817…、那份
 文档 a4b08b61… / 18164bbb…、控制端口 ee5f9ca9… —— 三份随包文本一个字节都没动。）

$ mise run test --no-build -j 4
[INFO] tier=fast jobs=4 pattern=test_*.py elapsed=427.6s perf=7
[RESULT] passed 2606, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 402 cases (run them with: mise run test --tier full); self-test tier 260 cases (…); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
[FILE] D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\test-results\20261014T123252Z-fast-j4.txt
[OK] tests
（结果文件第 17 行：
    [RUN] tier=fast jobs=4 elapsed=427.6s cases=2606 pass=2606 fail=0 error=0 skip=0 unknown=0
  这一次整跑**不需要**任何 MMDM_QT_ROOT 绕道（票 01 那条 test_28 夹具修正已经在这棵树里）。）

$ mise run test --no-build -j 4 --pattern test_84_api_json_exit   # 复核那处排版补过之后再跑一次（判据面一个都没动）
[RUN] tier=pattern jobs=1 elapsed=9.3s cases=117 pass=117 fail=0 error=0 skip=0 unknown=0
[FILE] D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\test-results\20261014T124001Z-pattern-j4.txt

$ mise run pack; echo rc=$?                 # 渲染器与三份散文源都动了，这一票必须跑它
[OK] the text shipped with the package and the deployment whitelist agree **both ways**: 9 entries -- 2 named one by one at the package root, 7 under docs/, i18n/, mcp/; not one of those directories holds a file the whitelist does not name
[OK] docs/PYTHON-API.md == that exit (byte for byte + both-way set check: 43 visible operators, 189 parameters, 2 module block(s) and not the deleted 'session' block)
[OK] docs/SKILL.md == that exit (byte for byte + the pointers both ways: 54 lines, one per section of docs/PYTHON-API.md, every range starting on that section's own heading)
[OK] docs/CONTROL-PORT.md == that exit (byte for byte + both-way set check: 6 requests, 2 of them control-class, 8 field tables, protocol mmdm.control/5)
[OK] the zip is built: D:\Koracan\source\cpp\mmdm-wt\pkgdocs\build\dist\MikuMikuDream-0.1.0-win64-portable.zip
[INFO]   71 entries, 29223981 bytes, sha256=29f5fc782d880c690f7c941e214feaae14d98c98712f3daaeb4497a2e5c902ae
rc=0
（zip 那一行的那格 sha 由包内 manifest.json 里记的 source.commit 决定 —— 它记的是**跑 pack 那一刻的 HEAD**，所以
 两次提交之间它必然跟着动；上面那三行判据与三份文本不随它变：两次 pack 的差只有这一行、临时目录名与端口号。）
```

### 五、反证（真跑真撤）

三条反证改的是**磁盘上**那三份散文源（`.dsh/tmp/t09/counterproof09.py`，scratch、不入库）：改完立刻跑判据，跑完立刻按备份还原，每条都打 sha256（改前 / 改中 / 还原后）。

```
$ python .dsh/tmp/t09/counterproof09.py
=== control arm (nothing on disk is touched) ===
  api-doc:
  problems: 0
  skill:
  problems: 0
  control-port:
  problems: 0
=== arm 1: a name the exit declares, written on a prose line (api_doc_prose.md) ===
  sha256 before: d9ab7aa1e9100d61bc5ef22b39ad3c0c1ad59ffdcc92ccdc644bf722978db47e
  sha256 while injected: ef19962530358eb041dfb01dba8978e785445516c8073f043b2c3714a1465939
  api_doc_prose.md
  problems: 1
   api-doc-prose-name: line 2 of the prose source names state in backticks; every name this document shows is rendered from the machine-readable export, so a name goes in as a marker ({{<name>}} or {{<kind>:<key>}}): "The operator `state` answers with the session's own state"
  restored; sha256 now: d9ab7aa1e9100d61bc5ef22b39ad3c0c1ad59ffdcc92ccdc644bf722978db47e  (clean: True)
=== arm 2: a number, written on a prose line (skill_prose.md) ===
  sha256 before: a40edc0d71a9bd382b4463b14578f62dc450584038fa4ab8acf348586e1612cc
  sha256 while injected: 1fc942d877ed969aad16c0cd8ffe0fac8044c8e6f17e2426ad9b66cd24595419
  skill_prose.md
  problems: 1
   skill-prose-number: line 2 of the prose source carries the number 5000; every number this document shows is rendered from the machine-readable export, not written in the prose: 'This front end gives that answer 5000 milliseconds.'
  restored; sha256 now: a40edc0d71a9bd382b4463b14578f62dc450584038fa4ab8acf348586e1612cc  (clean: True)
=== arm 3: two sections swapped (control_port_prose.md) ===
  sha256 before: c8cc8c551e7494d3b0ce91ae3aacb5e97c2a47ab42cc21d0de74cc52991988de
  sha256 while injected: 0eebe82960bda4e81c3a0cd595327fa529dfc8b86056dfafa20275fdef4f341e
  control_port_prose.md
  problems: 2
   control-port-skeleton: the prose source's sections are ['## What this is', '## One conversation', '## Writing a request', '## The requests', '## What a response looks like', '## Queueing and busy', '## Control-class requests', '## When a request is wrong', '## Three facts about this port', '## Exit codes'], they have to be the same 10 in the same order: ['## What this is', '## One conversation', '## Writing a request', '## The requests', '## What a response looks like', '## Queueing and busy', '## Control-class requests', '## Exit codes', '## When a request is wrong', '## Three facts about this port']
   control-port-skeleton: the document's sections are ['## What this is', …], this document has exactly 10 of them in this order: ['## What this is', …]
  restored; sha256 now: c8cc8c551e7494d3b0ce91ae3aacb5e97c2a47ab42cc21d0de74cc52991988de  (clean: True)
=== git status --porcelain ===
M CONTEXT.md
 M docs/adr/0026-one-machine-readable-source-for-the-docs.md
 M tests/test_84_api_json_exit.py
 M tools/api_doc.py
 M tools/api_doc_prose.md
 M tools/control_port_doc.py
 M tools/skill_doc.py
 M tools/skill_prose.md
?? tools/prose_forms.py
（`tools/control_port_prose.md` **不在**这一份清单里 —— 它改了又还原，逐字节回到 HEAD；另外两份是这一票本来
 就改了的。还原证明：三条的"sha256 now"与各自的"sha256 before"逐字符相同。）
```

这几条注入的**常驻**版本住在 `tests/test_84_api_json_exit.py` 的 `TheThreeProseSourcesCarryNoNamesAndNoNumbersTest`（18 条：三份散文源各自的形态读数、那条围栏例外的两个方向、行内注入的类与键、散文行那三条反证，以及三份散文源都不动时判据静默那条正控）—— 它们走的是**给定散文**那几个口子，不改磁盘上那份散文。

### 六、与票面不一致 / 需要点名的两处

1. **票面那句"渲染器在出口里找它（找不到 ⇒ 抛并点名它）"在**名字**那一类上收窄成"回填散文写的那个名字 + 判词点名"。** 依据是真跑出来的红：`tests/test_118_the_packaged_texts_say_which_copy.py` 的 `TheNamesComeFromTheOneDeclarationTest` 那两条**反证臂**（`test_a_name_the_export_renames_turns_that_criterion_red` / `test_a_switch_command_with_another_name_turns_that_criterion_red`）要的正是"出口改了名、而那份文本还写着旧名"这一态 —— 它们**从改过名的出口渲染**那三份文本（`rendered_texts(renamed)`）。渲染若当场抛，那两条臂就从"红"变成"错误"（第一版就是这样：快档 2 error）。那一族不在本票边界里，也不该为一个机制去改判据，所以取**最小忠实**的替代：名字那一类回填散文写的那一个、由 `inline_problems` 判红并点名那一行与那个键（红的出口从"抛"换成"判词"，判的还是同一件事）；**数**那一类（退出码）仍然抛 —— 散文里一个数字都不许有，它写不出那一个数，没有第二个拼法可回填。这条替代在两个渲染器与 `prose_forms` 的注释里都写明；读数：

   ```
   $ python .dsh/tmp/t09/renamed09.py
   the export now declares the operator 'set_preview_renamed'; the texts still carry:
     SKILL: declares it when the session is opened, the operator `set_preview` sets it (it sets the value
     SKILL: - `### set_preview_renamed` -> ./PYTHON-API.md:752-762, set which preview this session is in: set_preview(name)
   skill_doc_problems -> 1 line(s):
     skill-prose-marker: line 45 of the prose source writes the inline marker {{operator:set_preview}} and the machine-readable export reports no operator by that key; the sentence then shows the name the prose wrote, which this binary does not have: 'declares it when the session is opened, the operator `{{operator:set_preview}}` '
   ```

2. **规格 `.scratch/package-docs/spec.md` 的 Out of Scope 有一条"不改那两份既有散文源的措辞"**，而本票面要的就是把那两份里的名字与那个数字收严。两者不冲突：这一票没有改任何一句**措辞**（渲染出来的三份文本逐字节同），改的是"名字与数字怎么进到那几句话里"。这一条按票面执行（验收清单是权威），记在这里以免读者拿规格那一条来对不上账。

3. 规格 Further Notes 最后一行给的两条路（"改成不以数字出现的说法"或"让那一格从出口渲染"）里，这一票选的是**后一条**（依据见第二节）。

