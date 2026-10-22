# 11: 收尾：决定记录、版本号、基线对照

**What to build:** 补记写进既有的「算子是唯一执行单元」那一条；版本号的结论落纸；把改之前那次快档的读数与收尾读数对照，逐条说明「这次改红的」都去了哪儿。

**Blocked by:** 01–10 与 12（全部）

**Status:** done

- [x] 补记点名四样：门的形状与被否决的两个替代（每个动作一个虚函数的类型化接口、只删外界胶水）、截图与窗口读数的归属、「算子不是位置」、以及一条新的明确 no（「界面层零 include 会话」不做）
- [x] 版本号：写明这次为什么不涨；若最终涨了，写清涨哪几个号与合并后的理由
- [x] 基线对照：每一条改动前红的 / 改后红的都有归属（改写、删除、或变成新事实），没有一条无主
- [x] 「不做什么」那八条与仓库现状一致 —— 没有一条被顺手做掉却没人说

## Comments

### 一、补记（第 1 条勾）

写在 `docs/adr/0041-the-operator-layer-is-the-only-execution-unit.md` 的**末尾**（Consequences 那一段的最后一条
`补记`，与它前面四条同形：一条以「补记（…）：`mmdm.api` `/x` → `/y`」开头的条目，正文分小节点名那四样）。
写的是**现在的形状与理由**，不是流水账：每条都说清"为什么是这样而不是别样"。

1. **门的形状**：一行 = 声明 + 实现。声明表（`src/session/session_decls.h`）每行的最后一格是那一对类型化
   函数指针（跑什么 / 会不会被拒，装在**没有默认构造**的 `SessionDeclImpl` 里 ⇒ 少写一格编不过）；实现住
   `src/session/session_rows.cpp`，`run` 的第一句就是 `refusal`。唯一够得到会话操作的是
   `friend struct SessionLibraryDoor`（`src/session/app_session.h` 里唯一一处 `friend`），它的定义住带守卫的
   内部头 `src/session/session_action_door_internal.h`。**被否决的两个替代**都写了，以及各自为什么不如这一条：
   「每个动作一个虚函数的类型化接口」（把"一条会话动作有两处实现"永远留着可以长回来，且要求算子 API 那一层
   认识会话上有什么）、「只删外界胶水、留着那条字符串门」（只是把第二个执行面藏起来，名字分派与第二套拒绝还在）。
2. **截图与窗口读数的归属**：界面层。声明与实现都在 `src/gui/interface_layer_operators.cpp`，由**链接期**那份清单
   （`src/operators/interface_layer_operators.h` 的两份定义）合成进注册表；**没有窗口的那一版根本没有这两个名字**
   （不是"有但拒绝"）。
3. **算子不是位置**：哪一层都可以注册算子，某一版程序里有没有它由**链接**决定。
4. **一条新的明确 no**：「界面层零 include 会话」**不做** —— 界面层要读会话的只读快照与借条（那是宿主面定义的
   一部分），切割线是"会话操作不可见"，不是"会话对象不可见"。

`docs/adr/summary.md` 里 0041 那一行同时更新：一句话点出「补记：一行 = 声明 + 实现；界面层自己注册算子」，
并带上那一条新 no 与 `mmdm.api` 涨到 `/8`。

### 二、版本号（第 2 条勾）：涨一次，`mmdm.api/7` → `/8`

**合并后的理由**（两条一起出，所以只涨一次）：

- 参数对象少了一格（票 12）：那条逐参数的 `takes_value` 删掉了 —— 值能不能省由参数**类型**答（开关型光给名字
  就是它的 on）。读 `/7` 的人手里有这一格，少报一格就是另一种承诺。
- 算子面多了一个名字（票 04）：`pick` 成为算子（两格数值参数）。加法本身不算换号的理由，但它与上面那一格一起出。
- **这次重构的其余部分不改对外形状**：删字符串门、界面层注册算子、会话操作私有化 —— 改的是"谁够得到"与
  "这一版有哪几层"，而"界面层那一半在没有窗口的前端里整个缺席"已经有先例（ADR-0041 早先那条补记），
  缺席不是版本语义。所以不另涨。

**写点一个不漏**（`git diff --stat` 的五行都是这个号，另加一行形状注释）：

| 文件 | 改的是什么 |
| --- | --- |
| `src/cli/api_json.cpp` | `kApiJsonSchema` 的串；并在文件头那段换号史上加一条 `/7 → /8`（与前面几条同形） |
| `src/cli/api_json.h` | 形状注释里那一行 `"schema": "mmdm.api/8"` |
| `tests/api_json_support.py` | `API_SCHEMA`（判据侧**唯一**期望值） |
| `tests/test_84_api_json_exit.py` | 那一族文件头的 shape 说明、`assertEqual(API_SCHEMA, "mmdm.api/8")` 那枚钉、以及"旧号在整份字节里一个都不许出现"那条反证（`mmdm.api/6` → `mmdm.api/7`） |
| `docs/adr/0041-…md` + `docs/adr/summary.md` | 上面第一节那条补记与它的一行摘要 |

`tools/` 与渲染器里**没有**这个号可改：`tools/portable_common.py` 里那个常量是 `mmdm.control/6`（见下），三份随包
文本是**运行期**从 `--api-json` 渲染的，不存号。`.scratch/.closed/` 下的历史票一个字没动。

**grep 读数**（活的地方 = `src tests tools docs mcp i18n scripts profiles benchmarks README.md CONTEXT.md`）：

```
$ grep -rn 'mmdm\.api/7' src tests tools docs mcp i18n scripts profiles benchmarks README.md CONTEXT.md
tests/test_84_api_json_exit.py:239:      * schema 是 `mmdm.api/8`，而旧号 `mmdm.api/7` 在整份字节里一个都不许出现…
tests/test_84_api_json_exit.py:266:        self.assertNotIn("mmdm.api/7", self.proc.stdout,
$ grep -rn 'mmdm\.api/8' src tests tools docs
src/cli/api_json.cpp:43  src/cli/api_json.h:13  tests/api_json_support.py:63
tests/test_84_api_json_exit.py:239  tests/test_84_api_json_exit.py:261
```

`/7` 在**断言"这一版是什么"**的地方 0 处 —— 剩下那两处正是**点名它是旧号**的那两处（那条反证要它们）。

**`mmdm.control/6` 不动**（结论写在这里，也在补记里）：这一轮控制端口的**对外形状没变**。证据是三份：

1. 协议串自己：`src/control/control_port_declaration.cpp` 那句 `return "mmdm.control/6"` 一个字节没动，而整份
   声明表在整条 feature 里也没动（`git diff --stat 847d4b2c..HEAD -- src/control` 只列出
   `control_port.h` / `control_port_dispatch.cpp` / `control_port_internal.h` / `host.h` /
   `host_session_access.{h,cpp}` 这几份**管道**，声明表那一份不在里面）。
2. `--api-json` 里那一块与改动前**逐字节相同**：`mmdm.exe` 的 `control_port`（14283 字符）与
   `control_port_interface` 两份对象，与 `4c7bdbd7` 那一版 exe 的同一块`json.dumps(sort_keys=True)` 相等；
   `mmdm_gui.exe` 那一份还多比了 `control_port_interface` / `exit_codes` / `python_module` /
   `python_module_gui`，四块全 `identical=True`。
3. 旧新两份出口整份只差**一个字符**：都是 95936 字节，第 24 个字符 `7` → `8`（其余算子面、参数面、
   那一把请求表与限额逐格相同）。

### 三、基线对照（第 3 条勾）

**三份读数**（身份行照抄，读的是读数自己的头，不是票面的转记）：

| 角色 | 读数 | 身份行 |
| --- | --- | --- |
| A 改动前 | `…/build/test-results/20261018T054104Z-fast-j8.jsonl` | `@847d4b2c` dirty=yes branch=main exe-sha256=ab8b3945…；**cases=2846 passed=2846 failed=0 errored=0 skipped=0 unknown=0 => green** |
| B 收尾（技术负责人那一趟） | `…/build/test-results/20261018T115935Z-fast-j12.jsonl` | `@4c7bdbd7` dirty=no branch=main exe-sha256=0627a5fc…；**2950 / 2950 passed => green** |
| C 我这一票改完号之后的整档 | `build/test-results/20261018T121350Z-fast-j12.jsonl` | `t11@4c7bdbd7` dirty=yes branch=ticket/11-wrap-up exe-sha256=af546e2c…；**2950 / 2950 passed => green** |

`mise run readings -- compare A B` 的判决：`value: different`，**2836 条同名用例两边都在且都绿**，10 条只在 A，
114 条只在 B（10 + 114 与 2846 → 2950 的 +104 对得上）。`compare B C` 的判决：`value: equivalent`
（2950 identical / 0 only in a / 0 only in b）—— 涨号那一处**没有动任何一条用例的名册**，钉 schema 的那三条
原地改期望值。

**A 有、B 没有的 10 条**（按模块归并，一条不剩）：

| 模块 / 类 | 条数 | 归属 |
| --- | --- | --- |
| `test_135_the_windowless_host_edits.TheNamedRefusalTest` | 5 | **改写** → 同模块 `TheTwoSentencesTest` 7 条（票 02）：`SessionDeclContext::Window` 与"这一行要不要宿主能力"那一列删掉之后，"按名拒绝"分成两档判（有界面层没真窗口 vs 根本没有界面层），两档的句子不许互相冒充 |
| `test_137_the_interface_layer_is_absent.TheSameRequestOnEveryFrontEndTest` | 2 | **改写** → 同类 3 条（票 02）：判法从"那两行需要宿主能力 ⇒ 按名拒"改成"没有界面层那台宿主与命令行的脚本面同码同句（没有这条算子）" |
| `test_141_the_sources_say_it.TheRequirementColumnTest` | 2 | **变成新事实**：它判的那一列（"要不要宿主能力"）整个消失（票 02），同一件事由 `TheTableKnowsNoWindowTest` 4 条接替（那张表不再认识窗口 / 写回一行 `window` 必须红） |
| `test_130_quit_with_save_prompt.TheCounterProofTest.test_the_second_entrance_turns_that_criterion_red_and_names_both_names` | 1 | **删除**，理由：那条反证要在界面层里故意直调一次会话保存（`$MMDM_QUIT_SAVE_ENTRANCE=operator`），而会话操作不在公共面上之后**那一句根本写不出来**（票 07）。同一个坏形的覆盖由 `test_148` 的两臂见证接替（影子头把 `set_frame` 挪回公共面 ⇒ 编得过 ⇒ 红），不是漏掉 |

**B 有、A 没有的 114 条**（<按模块归并）：

| 模块 / 类 | 条数 | 归属 |
| --- | --- | --- |
| `test_124_session_actions_are_operators.TheInterfaceLayerRegistersItsOwnOperatorsTest` | 5 | 票 02 新增判据（两个前端相差的正好是界面层那几条 + 共有行逐格相同 + 三条反证） |
| `test_126_the_account_and_the_front_end_record.TheAccountThroughTheControlPortTest.test_the_front_label_check_goes_red_when_the_line_names_the_front` | 1 | 票 03：账行正文里找前端前缀那条断言删掉，换成集合判据，这条是它的反证 |
| `test_126_…TheHostFaceIsNamedAndStaysOffTheSessionAccountTest` | 12 | 票 06 新增判据（视图状态六条 / 记账九条各自恰好一行、落在**前端记录**；两族的名字集合两向） |
| `test_135_…TheTwoSentencesTest` | 7 | 票 02（第一节那一组 5 条的改写落点） |
| `test_137_…TheSameRequestOnEveryFrontEndTest` | 3 | 票 02（第一节那一组 2 条的改写落点） |
| `test_138_run_script_really_runs_on_a_windowless_host.TheOneCapabilityIsRefusedByNameTest.test_a_sentence_from_the_other_band_is_red_too` | 1 | 票 02：拒绝分两档之后，反证也要能认出"另一档的句子" |
| `test_141_the_command_line_declares_its_answers`（`TheDeclarationCarriesATypeTest` 4 + `TheDeclarationIsTheOnlyPlaceTest` 2 + `TheHelpRendersTheTypeTheExitDeclaresTest` 1） | 7 | 票 12：参数对象只剩那六格、类型格非空、开关型参数那一行仍写 ` <value>` |
| `test_141_the_sources_say_it.TheDeclarationSourceHasOneReaderTest` | 4 | 票 01：声明表那几列只剩**一份读法** |
| `test_141_the_sources_say_it.TheTableKnowsNoWindowTest` | 4 | 票 02（上面"变成新事实"那一组的落点） |
| `test_144_the_internal_headers_are_guarded`（三族） | 12 | 票 08 新判据（每一个内部头都是一扇门；白名单头必须编得过；宏只在库里定义） |
| `test_144_the_cursor_parks_on_the_old_frame_or_the_named_one`（三族） | 11 | 票 10 新判据（欠账钉子：只读的名字跑完之后游标只许停在两处之一） |
| `test_145_one_row_is_a_declaration_and_its_implementation`（三族） | 14 | 票 03 新判据（每行两个实施格 / 字符串门那族符号一个不剩 / 窗口杂务只在一处） |
| `test_146_the_window_paths_are_whitelisted`（两族） | 13 | 票 05 新判据（界面层直调会话的调用点落在一张具名白名单里；窗口 op 方言的新家） |
| `test_147_the_capability_list_names_operators` | 7 | 票 09 新判据（能力清单：窗口里能做的每一件改动对到一条算子名） |
| `test_148_the_session_actions_are_the_library_private`（两族） | 12 | 票 07 新判据（那十八行不在公共面上、都还在私有那侧；库外调会话操作由编译器拒） |
| `test_27_invalid_params_exit_code.HelpSurfaceTest.test_every_parameter_row_of_the_operator_help_takes_a_value` | 1 | 票 12（帮助里每条参数行都写 ` <value>`：那一格删掉之后值不受影响） |

合计 5+1+12+7+3+1+7+4+4+12+11+14+13+7+12+1 = **114**，与 compare 的 `only in b` 逐条对得上；**没有一条无主**。

### 四、「不做什么」八条与仓库现状（第 4 条勾）：一条都没人顺手做掉

| # | 今天它在仓库里长什么样 | 有没有人做掉 |
| --- | --- | --- |
| 1 手势那条路 | `AppSession::mouse_op` 仍在公共面上（`src/session/app_session.h:468`），界面层两处直调（`src/gui/shell.cpp:779` 的 `WindowOpKind::Mouse`、同文件里那条 `navigate_view`），`test_146` 的白名单把它们归在 `gesture` 那一类并写着理由（"手势是输入，产物已经是算子"）。**读数：白名单 30 处 / 4 类 = 手势 2、构造 6、宿主面 12、记账 10** | 没做（它仍是切割线的具名例外） |
| 2 时间轴面板与视口控件直连活对象 | 仍然直连：`TimelinePanel::attach_session(TimelineSession*, …)`（`src/gui/timeline_panel.h:30`）与 `Viewport::set_gizmo_session(GizmoSession*)`（`src/gui/viewport.h:63`）各持一份活指针，`src/gui/outliner.cpp:44`、`src/gui/window_probe.cpp:488` 也直接问 `session.timeline_session()` | 没做（实时预览的骨架） |
| 3 前端记录搬家 | 仍是会话对象上**一列**：`AppSession::front_end_record()`（`src/session/app_session.h:546`），窗口与端口读的是同一份（`src/gui/window_probe.cpp:1141`、`src/gui/session_executor.cpp:219`）。没有新对象，也没有"各持一份" | 没做（票 06 只做了改名与归类） |
| 4 入口参数组与声明表的名字重叠 | 仍然重叠：`src/gui/param_groups.cpp`（入口参数组）与 `src/session/session_decls.cpp`（声明表）共用 **7 个名字** —— `end` / `model` / `motion` / `preview` / `profile` / `start` / `substeps`（两处各写一份，谁也不读谁） | 没做 |
| 5 `pixel_of` 挪游标的修 | 缺陷原样在：`AppSession::note_bone_pixel`（`src/session/app_session_view.cpp:534`）仍经 `gizmo_.project_bone_pixel(bone)` 求值，那一求值会挪游标。**只钉了判据**：票 10 的 `test_144_the_cursor_parks_on_the_old_frame_or_the_named_one` 判的是"游标只许停在两处之一"（今天成立、修好之后仍然成立的不变式），它明写"这一程不修" | 没做（判据在，实现没动） |
| 6 公共头视图（include 根收窄） | 仍然是**一个** `src` 根：每个库的 `target_include_directories(… PUBLIC "${CMAKE_SOURCE_DIR}/src")`（`src/*/CMakeLists.txt` 十三处逐字相同，界面层与 CLI 那两个目标继承这份根、自己不另声明），没有按层收窄 | 没做（随"算子不是位置"失去意义） |
| 7 「编辑后收尾」两个施行者 | 仍是两个实现、两套口径：`AppSession::refresh_after_edit()`（`src/session/app_session_edit.cpp:102`，包一次 `session_->refresh_after_edit()` 再在活帧上重新求值）与 `TimelineSession::refresh_after_edit()`（`src/session/timeline_edit.cpp:213`，返 `MotionRange` 那本账）；`src/session/gizmo_session.cpp:746` 直接调后者。控制端口那处直调（`src/control/control_port_dispatch.cpp:455`）**仍在**，spec D 说它不能删 | 没做（票 03 只让它们不进算子面） |
| 8 `open_request` 的结构化参数 | 仍不是算子（`src/session/app_session.h:456`，`AppOutcome open_request(const TimelineRequest&, const std::string&)`），而 `TimelineRequest::steps` 是 `std::vector<TimelineRequestStep>`（`src/session/timeline.h:209/234`）—— 一个结构体列表，表达不进 `ParamType`（text / integer / number / switch / integers / numbers） | 没做（票 05 只把它留在构造那一侧） |

### 五、验收读数

- 构建：`CMAKE_BUILD_PARALLEL_LEVEL=12 mise run build` ⇒ `[OK] build/mmdm.exe`（`build/mmdm_gui.exe` 与四个 C++ 器械同时重建）。
- **整档（改完号之后那一趟）**：`mise run test --no-build -j 12` ⇒
  `passed 2950, failed 0, errored 0, skipped 0, unknown 0`、`tier=fast jobs=12 pattern=test_*.py elapsed=155.5s perf=1`、
  `counts: cases=2950 passed=2950 … => green`
  （读数：`build/test-results/20261018T121350Z-fast-j12.txt` / `.jsonl`；`perf=1` 是 hint，不参与判决）。
  没跑 `--tier full`（按纪律与票面）。
- `build/mmdm.exe --api-json` ⇒ `schema = mmdm.api/8`、47 条算子 / 241 条参数，整份字节里 `mmdm.api/7` **0 次**。
- `build/mmdm_gui.exe --api-json` ⇒ `schema = mmdm.api/8`、49 条算子 / 242 条参数（多的是界面层那两条），
  `mmdm.api/7` **0 次**。跑法记一笔：这一条要用 `QT_QPA_PLATFORM=offscreen` 且 Qt 的 `bin` 在 `PATH` 上，
  从 git-bash 里按路径直接起会以 127 退出（缺平台插件），走 `subprocess` 与 `tests/test_13_gui_shell.py` 的
  `run_gui` 同一个环境即可。

### 六、复核时要看的三处（含两处不一致）

1. **票面写的基线 A 是 `f7a9e40a`，读数自己的身份行写的是 `@847d4b2c`（dirty=yes）**。我按读数自己的身份行
   记（第三节那张表），票面那个 sha 我不认得（那棵树当时是 dirty 的），所以不改读数、只把这个差记在这里。
2. **两个模块共用编号 144**：`tests/test_144_the_internal_headers_are_guarded.py`（票 08）与
   `tests/test_144_the_cursor_parks_on_the_old_frame_or_the_named_one.py`（票 10）。编号只是前缀，所以
   `--pattern "test_144*.py"` 会同时选中两个（票 10 的窄跑正是这么写的，不影响判据），但"一个编号一条判据"的
   身份撞了。**要不要给其中一条改号，留给下一轮决定**（改号会让票 08 / 票 10 与 .closed 里的引述对不上）。
3. **票 12 的第 6 个复选框**（"票 11 的版本号一节写清 `/7 → /8`"）一直空着，正文写着"归票 11"：这一票把它收掉了，
   我在那一行旁边记了一句（票 12 那一份文件只动这一格）。
