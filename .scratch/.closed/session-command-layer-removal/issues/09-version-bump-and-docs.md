# 09: 涨号与文档重渲染

**What to build:** 机读出口与线上协议各涨一号；SKILL、PYTHON-API、帮助按新面重渲染；包验收与四类前端全绿。

**Blocked by:** 08.

**Status:** landed（落地：main `bc1682d8`，一笔）。tech lead 复核（独立于它的自测，在它那棵树上、重放过之后跑的）——
**快档** `passed 2556, failed 0, errored 0, skipped 0, unknown 0`；**全量档** `[RUN] tier=full jobs=8 elapsed=480.9s cases=2956 pass=2956 fail=0 error=0 skip=0 unknown=0`（**0 unknown** —— 票 08 之前那个被作废的模块已经清干净）；
`mise run pack` rc=0，且我读到包内三份文本是按**窗口那个程序**那份出口重渲染的（`schema mmdm.api/3, 44 operators, 2 module block(s)`），三条逐字节 + 双向集合判据全 `[OK]`（PYTHON-API：43 visible operators / 189 parameters / 2 module block(s) and **not the deleted 'session' block**；SKILL：50 lines 逐节且每段起在自己的标题上；CONTROL-PORT：6 requests / 2 control-class / 8 field tables / **protocol mmdm.control/5**），zip 也建出来了。
两个决定我读过并认：① 涨号的两条理由**各自独立**（旧面那一块整个消失 / 那一格的意思从「命令日志的新行」变成「会话账的新行」）——「名字的消失是承诺的消失」；② 渲染源换成**窗口那份出口**（超集，六键逐个相等、只多 `python_module_gui`），并列了另两条路的代价；这一条修掉的是「随包三份文档会把包里同时发出去的界面层模块整个漏掉」这个**真缺陷**。
那 4 条红转绿：`git diff -- tests/test_108_… tests/test_118_…` **为空**（判据一字未碰），那句话落回存活的 `## The two previews` 一节。
接手未做（我在收尾那一趟一起收）：`docs/build/portable.md:38,44-46` 与 `tests/run_all_collect.py:253` 那类「从刚构建出来的那个 `mmdm.exe --api-json` 渲染」的措辞**已不再成立**；`benchmarks/*.py` 与若干 tests 注释里仍叫「session command」的那批。

- [x] 机读出口的版本号涨了，且它报的是这一版实际有的东西（旧的会话命令那一块不再出现）。
- [x] 线上协议号涨了，理由写在决定里：run 答案里那一格的意思变了（会话账，不再是命令日志）。
- [x] 随包的 SKILL 与 PYTHON-API 由机读出口重渲染，包验收全绿。
- [x] 净化环境里"解压即点"的那条路仍然全绿。

## Comments

- tech lead 记（票 07 落地时查实，**本票必须收**）：随包三份文档今天是**由命令行那一份出口渲染的** —— `tools/pack_portable.py` 读的是刚构建出来的那个二进制（`mmdm.exe`），
  `tools/api_doc.py:219` 那句散文写的就是 "the packager renders it from the --api-json output of the mmdm.exe"，`tools/check_portable.py` 的三处比对
  （Python API 文档 / SKILL / 控制端口文档）比的也是包里 `mmdm.exe` 的那一份。票 07 之后，命令行那一份**只有算子层那一块**（`python_module`），
  界面层那一块（`python_module_gui`）只在窗口那一份里 ⇒ 今天这条渲染链会把**包里同时发出去的 `mmdm_gui.exe` 真有的那个模块**悄悄漏掉：
  PYTHON-API 只写算子层，而"这一版有什么"这句话在命令行那一份上答不出界面层。这违反 spec 第 33 条那个用户故事，也是本票"由机读出口重渲染"这条判据要判的东西。
  两条路（本票选一条并把理由写进决定里）：① 渲染源换成**窗口那一份**（超集，形状不变；代价是打包那一步要能加载那个 exe —— 它的动态库要能找到，
  而票 07 的纯读判据已经钉着它不需要窗口 / 显示 / 解释器）；② 两份都读、按"这一版有哪一层"合并（多一次读与一处判断）。
  为什么不能不管：那三份文档是**随包发出去的承诺**，它们说的"有什么"必须与包里真有的东西一致。

- tech lead 记（票 08 那一侧交回时查实，**本票必须收**）：`tools/control_port_prose.md:107-108` 与 `tools/skill_prose.md:32-33` 的散文里**今天还写着旧面的名字**
  （`mmdm.session.evidence()` / `mmdm.session.appearance()`），而包内 SKILL.md 就是从后者渲染的 ⇒ 随包的 SKILL 今天仍在**教一套已经不存在的名字**；
  `control_port_prose.md` 里那句「旁边那份 Python API 文档列出的会话命令」也随着那一节被删而**不再成立**。
  本票重渲染时把这几句按**算子面**改写（不是删掉了事：用户故事要的是「能照着做」），并把「渲染源选哪一条」的理由一并写进决定。
  （票 08 那一侧只判**负面**主张：包里不再有那一节、不再出现旧面的名字；**正面**的新措辞与重渲染是本票的。）
- 实现者记（票 09 收账，`sclr: 票 09 …` 这一趟；分支 `sclr/09`，从 main `cbd03a77` 切出）：

  **一、涨号（6 处活字面量：两处产品侧 + 四处工具/判据侧）**
  * `src/cli/api_json.cpp` 的 `kApiJsonSchema`：`"mmdm.api/2"` → `"mmdm.api/3"`；
    `src/cli/api_json.h` 的形状示例那一行跟着改。理由（写进 ADR-0041 的 Consequences）：
    **旧面那一块整个消失**（出口顶层 `session` 那一块、它的渲染、面向用户的 `session.` 判词、
    mcp 的 `session` / `shot` 动词）—— 名字的消失就是承诺的消失。
  * `src/control/control_port_declaration.cpp` 的 `control_port_protocol()`：`"mmdm.control/4"`
    → `"mmdm.control/5"`，并照 /3、/4 那两段的写法补一段 `/5 动的那一处`：
    run / run_script 答案里那一格的意思从"命令日志的新行"变成"**会话账的新行**"（前端那一本账搬到另一处），
    同一格里的文本因此换了来源 —— 旧号的意思不许被悄悄改写。
  * 判据/工具侧跟着改：`tools/portable_common.py` 的 `PORT_PROTOCOL`（注释补 /5 那一句）、
    `tests/test_92_control_port.py` 的 `PROTOCOL`（同上）、`tests/test_84_api_json_exit.py` 的 `API_SCHEMA`。
    读数：git grep -n -E 'mmdm\.(api|control)/' 的**活字面量**改前 6 处、改后 6 处全在新号上；
    `test_97/98/99` 里那三个 `mmdm.control/999` 是 decoy（包装程序不认版本），一个没动。
  * `--help` 不需要动：它一个号都不带（./build/mmdm.exe --help | grep -E 'api/|control/' ⇒ 0 行），
    而它按新面渲染的那一半票 08 已经收了。

  **二、渲染源：选①「换成窗口那一份（超集）」，理由写进 ADR-0041 的**决定**与 Considered Options**
  * 实测两份出口逐键比（build/mmdm.exe --api-json vs build/mmdm_gui.exe --api-json）：
    `control_port` / `exit_codes` / `operators` / `python_module` / `schema` / `version`
    六把键**逐个相等**，窗口那一份只多 `python_module_gui`（`mmdm_gui`：ask_choice / ask_path +
    同一个 ContextRefusedError）⇒ 它是**超集**，形状不变。
  * 改前 → 改后：`tools/pack_portable.py` 把 `exes[common.CLI_PACKAGE_NAME]` 交给 `place_text_files`
    → 交 `exes[common.GUI_PACKAGE_NAME]`，并给一份 pin 的 Qt 的 bin 目录（新加的 `qt_bin(qt_root)`：
    构建目录里没有那些动态库，包内那一份才有；判据那一侧起同一个程序时给的也是这一份）；
    `tools/check_portable.py` 的 `packaged_api_exit` 读包里那个 `mmdm.exe` → 读包里那个
    `MikuMikuDream.exe`。三份文档的渲染源与判据的对账对象因此是同一份出口。
  * **不选②（两份都读、按"这一版有哪一层"合并）**：那要两处读 + 一处合并规则，同一个事实多一个来源；
    ① 是"一份出口、一份形状、一处判断"。为什么不能不管：那三份是**随包发出去的承诺**，拿命令行那一份渲染会把
    包里真有的 `mmdm_gui` **悄悄漏掉**。
  * `tools/api_doc.py` 因此多了三节：`## The window's module`（界面层那一块**只在出口真的报它时**渲染：
    命令行那一份渲染出来就没有这一节）、`## Reading an answer`、`## The two previews`（后两节见第四条）；
    `api_doc_problems` 多一条**双向**判词 `_gui_module_problems`（出口报了而文档没写 / 文档写了而出口没报，
    都点名），`tools/skill_doc.py` 的 `FIXED_SECTION_SUMMARIES` 跟着补那三条一句摘要（否则打包先红在那儿）。

  **三、散文按算子面改写（**不是删掉了事**）**
  * `tools/control_port_prose.md`：`mmdm.session.evidence()` / `mmdm.session.appearance()`
    → `mmdm.invoke_operator('evidence')` / `mmdm.invoke_operator('appearance')`；
    "the session commands the Python API document … lists" → "the operators the Python API document … lists"；
    `set_preview` 前那个 "session command" → "operator"；文件头那句 "the machine-readable export that the
    mmdm.exe … prints" → "…the window program … prints"（渲染源换了，这句跟着换）。
  * `tools/skill_prose.md`：上面那两对名字同样换成算子面；`set_preview` 前那个 "session command" → "operator"；
    **另有两处同族的陈旧话我一并收了**："mmdm-mcp session state, an ordinary session command" →
    "mmdm-mcp op state"（那条动词随票 08 没了，今天跑它是 rc=3；包装程序自己那份 usage 也这么说）、
    以及"the module entries, the exit codes, the refusals, the session commands"里那一格 → 今天真有的那几节。
  * 读数：git grep -n -E 'mmdm\.session|session command' -- tools/skill_prose.md tools/control_port_prose.md
    **改前 8 行**（skill_prose 24/32/33/45/69 + control_port_prose 107/108/122），**改后 0 行**。

  **四、那 4 条红转绿（判据一字未碰）**
  * `git diff -- tests/test_108_… tests/test_118_…` 是**空的**：搬的是那句话**本身**（它原来住在被删掉的
    `## Session commands` 那一节的导语里），落点 = api_doc 里两个**存活的**新组。
  * 读数（快档 build/test-results/20261013T180215Z-fast-j8.txt）：
    `[CASE] …test_108….TheThreeTextsSayWhatAnOrdinaryAnswerCarriesTest.test_every_claim_is_said_in_every_one_of_the_three_texts status=pass`、
    `…test_taking_the_sentence_out_turns_that_criterion_red_and_names_the_claim status=pass`、
    `…test_118….TheThreeTextsSayWhichCopyTest.test_every_claim_is_said_in_every_one_of_the_three_texts status=pass`、
    `…test_taking_the_sentence_out_turns_that_criterion_red_and_names_the_claim status=pass`。
  * 那一跑自己印的行：`[T108] docs/PYTHON-API.md: 760 line(s), 238 paragraph(s)` 之后 13 条 claim **全部 `ok`**，
    承载"那句话"的段落是 "Editing means the same thing in both previews: the same edit writes the same bytes,
    bit for bit, so the real-time preview cannot reach the product …"（就在 `## The two previews` 那一段里）。

  **五、命令与读数**
  * `mise run build` ⇒ rc=0（[OK] .../build/mmdm.exe）。
  * `mise run test --tier fast --no-build` ⇒
    `[RESULT] passed 2556, failed 0, errored 0, skipped 0, unknown 0`
    （build/test-results/20261013T180215Z-fast-j8.txt，elapsed=221.8s）。
  * `mise run portable-build` ⇒ rc=0（[OK] .../build/portable-build/mmdm.exe）。
  * `mise run pack` ⇒ rc=0；
    `[OK] the machine-readable exit of the window program: mmdm_gui.exe --api-json (schema mmdm.api/3, 44 operators, 2 module block(s))`；
    `[OK] docs/PYTHON-API.md == that exit (byte for byte + both-way set check: 43 visible operators, 189 parameters, 2 module block(s) and not the deleted 'session' block)`；
    `[OK] docs/SKILL.md == that exit (byte for byte + the pointers both ways: 50 lines, one per section of docs/PYTHON-API.md, …)`；
    `[OK] docs/CONTROL-PORT.md == that exit (… protocol mmdm.control/5)`；
    zip 71 entries / 29206313 bytes（build/dist/MikuMikuDream-0.1.0-win64-portable.zip）。
  * `mise run test --tier full --no-build` ⇒
    `[RUN] tier=full jobs=8 elapsed=479.5s cases=2956 pass=2956 fail=0 error=0 skip=0 unknown=0`
    （build/test-results/20261013T181544Z-full-j8.txt），包验收那一行 `[STAGE] name=package ran=1 rc=0 elapsed=47.8s`
    （里面三条文档判据都是 [OK]，就是上面那三行）。受影响那几支的读数：
    `test_15_packaged_acceptance_extended cases=37`、`test_84_api_json_exit cases=89`、
    `test_84b_packaged_api_doc cases=54`、
    `test_92_control_port cases=154 window_cold_starts=22 window_cold_start_budget=22`、
    `test_108… cases=8`、`test_118… cases=13`。**本票之后没有"有意留着"的红**。
  * `MMDM_TEST_LOAD="…" mise run bench --no-build` ⇒
    `[INFO] 8 item(s), 8 measured, 0 void, 0 invalid, elapsed 93.341s`，读数在
    build/bench-results/20261013T181746Z-bench.txt（头部 load = one bench run alone in the ticket-09 worktree:
    no build, no test tier and no other bench lane ran beside it …）。协议号出现在答案里 ⇒ 它守护的那条契约改了，
    按纪律跑了一次：经端口那几条 item 都是 status=measured、rc=0（read_only_appearance duration_ms=30、
    read_only_evidence duration_ms=23、command_phase_magnitude duration_ms=658 / control_arm=pass）。

  **六、顺手那一条平台坑**：`docs/agents/windows-pitfalls.md` 新增第 6 条（msys/Git-bash 把参数里成对的反斜杠
  并成一个：`py <代码>` 那条 argv 通道会把源码级坏掉的一段送进去；带 Windows 路径的代码走 `py --` 的
  stdin），原第 6 条顺位成第 7 条。

  **七、发现但没做（超出本票允许我动的范围，点给技术负责那一侧）**：docs/build/portable.md:38,44-46 今天还写着
  那三份随包文档是"从**刚构建出来的那个** mmdm.exe --api-json 渲染"的 —— 渲染源换成窗口那一份之后这句话不再准确。
  本票只允许我动 docs/agents/windows-pitfalls.md 与涨号那条 ADR，所以那三行我没碰；改准它们只要把"那个 exe"
  改成"窗口那个程序"，以及 :44 那个 mmdm.exe --api-json 换成 MikuMikuDream.exe --api-json。

- 实现者记（**最终树**重跑，接在上面那条之后；上面那些读数之后我只动了两处纯文本整理：`tools/control_port_prose.md`
  那一段重新折行、`tools/portable_common.py` 的 `PACKAGE_TEXT_FILES` 里那条 `why` 补一个空格 —— 两处都落在随包文本
  与包内清单的字节上，所以包验收与两档都重跑了一遍）：
  * `mise run pack` ⇒ rc=0，zip 71 entries / **29206315** bytes，
    sha256=`c2fe57afe0dd23bedab245659d15609c8a725c33fa0af8c0082825d4a8a9d0f3`；三条文档判据那三行与上面逐字相同。
  * `mise run test --tier full --no-build` ⇒
    `[RUN] tier=full jobs=8 elapsed=480.0s cases=2956 pass=2956 fail=0 error=0 skip=0 unknown=0`
    （build/test-results/20261013T183041Z-full-j8.txt），`[STAGE] name=package ran=1 rc=0 elapsed=43.4s`。
  * `mise run test --tier fast --no-build` ⇒
    `[RUN] tier=fast jobs=8 elapsed=220.7s cases=2556 pass=2556 fail=0 error=0 skip=0 unknown=0`
    （build/test-results/20261013T183435Z-fast-j8.txt）。
  * bench 没重跑：那两处整理一个字节都碰不到 `build/mmdm.exe`，而 bench 与 `benchmarks/*.py` 也不读这两个文件
    （`grep -rn 'portable_common|PORT_PROTOCOL|api_doc|skill_doc|control_port_doc|control_port_prose|skill_prose' benchmarks/*.py` ⇒ 0 行），
    所以上面那条 bench 读数（8 item(s), 8 measured, 0 void, 0 invalid；build/bench-results/20261013T181746Z-bench.txt）仍然有效。
