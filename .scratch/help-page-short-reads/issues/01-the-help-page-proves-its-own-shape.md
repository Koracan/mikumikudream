# 01: 帮助页读完先问它成形了没有（剩下的那些读帮助的站点）

**What to build:** 「帮助页短读」这一族的收口。一条判据去读一页帮助（`mmdm --help <算子>`、`mmdm --help`、
`mmdm_gui --help <入口>`、`mmdm_gui --help`），**在让这份读数决定任何事之前**先判这一页**自己**成形：
rc、非空、以换行结尾、这是那个名字的那一页、该有的那两段都在、这一段里以 `--` 开头却读不懂的行、
**同一页两处渲染的参数集合一致**（usage 行列出的 flags vs `params:` 段的行）、`params:` 段既没有行也没有
`(none)`、声明了参数而这一页一行参数都没有。不成形 ⇒ 落 `ShortReading`（一条 `NotJudged`：那条用例记
`unknown` 并带整句理由、整跑落 no verdict），判词第一句固定是
`the help page this run read back came back short` —— **一个字都不说产品**。成形而内容不符的产品缺陷照旧红。

**Why:** 一页帮助偶发**短了一截甚至 0 字符而 rc=0**，判据却把「没读到」当成「产品没渲染」，于是同一份字节的
exe 在机器忙时判红。同一天三次现场：

* `20261016T173554Z-fast-j8.txt`：`mmdm --help ik_takeover_probe -> rc=0 (stdout 0 characters in all)`；
* `20261016T174502Z-fast-j8.txt`：`the help of collapse does not render the parameter pmx_ik_fold at all`
  （该例 0.003 s ⇒ 读数在 `setUpClass` 里一次读完）；
* `20261017T173213Z`：`mmdm_gui --help gizmo_dump` 回来 0 字节（窗口那一面同一形状）。

ADR-0043 明令这种红是**测试系统的缺陷**：不许登记 flaky、不许重跑收、不许放宽、不许 skip、不许当绿。机制本体
已经落地（票 14，landed `5e2b5366`：`tests/api_json_support.py` 的 `require_well_formed()` + `ShortReading` +
`help_reading`/`listing_reading`），但它当时只接进了 `test_84_api_json_exit`、`test_132`（今天那几条判据
已搬进 `test_141`）与支持层自己。**本票把剩下的读帮助站点接上**，且不新造第二套配方：唯一实现仍住
`tests/api_json_support.py`，某处的「该有哪几行」作为参数传进去。

**Blocked by:** 无

**Status:** landed（原提交 `825f6a57`；这条状态行落定后 amend 过一次，amend 的顶端见本分支的同一个 commit —— 两者只差这一行，判据与读数一字未动）

- [x] 成形检查的**唯一实现**在 `tests/api_json_support.py` 里加了两块，判词仍是同一句：`entry_reading`
      （`mmdm_gui --help <入口>` 那一页 —— 与 `--help <算子>` 那一页**同一个形状**、同一份判词，只有
      「用法行起头是哪个程序名」与标签两格不同）与 `listing_reading` 的三个参数（`heading` / `label` /
      `closing_note`：窗口那个程序的第一段帮助用 `entries:`，并且清单之后有**一句固定收尾**）。
- [x] 四个「先成形再交出文本」的门（`operator_listing_text` / `operator_page_text` / `entry_listing_text` /
      `entry_page_text`）：交回来的那一份已经证明过成形，于是判据此后读到的「少了一行」只可能是产品。
- [x] 17 处读帮助的站点接上了（表在下面的 Comments 里，逐站）。
- [x] 每条接上的站点有自己的反证（Comments 的「逐站反证」那一节：原始输出逐站两条 —— 装上检查 ⇒
      `ShortReading` 并点名这一趟的读数；拿掉检查 ⇒ 同一份短读数变成「产品没渲染」或干脆变绿）。
- [x] 成形检查**不吃真红**：新判据 `TheHelpPageProvesItsOwnShapeTest`（`tests/test_87_gui_entries.py`）里有
      一条「成形而内容不符」的臂 —— 一页两处都少了同一个参数（自洽）时成形检查放它过去，两向比较照旧红并
      点名那个参数。
- [x] **没接**的站点逐条登记并写明理由（Comments 的「本票不接的站点」那一节）。
- [x] 不重试、不睡、不读钟、不给时长上界（ADR-0043；`test_140` 那三条结构判据照旧绿）。
- [x] 产品零变化：只动 `tests/**`，快照除 `api-json.out`（main 上 `caecdf62` 那一票改的出口）之外**无输出**。

## Comments

### 接在哪一层（唯一实现没有搬家）

成形检查这一问只有一处实现，仍在 tests/api_json_support.py：

* `_page_reading(name, proc, declared, program, label)` —— 一页 `--help <名字>` 的判词主体（rc / 非空 / 以换行
  结尾 / 这是那个名字的那一页 / `usage:` 与 `params:` 两段 / 读不懂的参数行 / usage 的 flags 与 params 的行
  必须是同一个集合 / `params:` 段既没有行也没有 `(none)` / 声明了参数而这一页一行参数都没有）。两个程序的
  那一页**是同一个形状**（渲染器把同一张参数表走两遍），所以只有「用法行起头是哪个程序名」与标签两格是参数。
* `help_reading(name, proc, declared=())` 与 `entry_reading(name, proc, declared=())` —— 那两个程序各自的薄壳。
* `listing_reading(proc, heading, label, closing_note)` —— 第一段帮助：名字行 + 说明行成对出现；窗口那个程序的
  那一页还多一句**固定收尾**（`(--help reads the entry table and runs nothing; …)`），它是这一页的结尾，所以
  「它不在」就是这份读数没读到那里。
* `require_well_formed(readings)` —— **唯一的抛出点**（抛 `ShortReading`，一条 `NotJudged`）。
* 四个门：`operator_listing_text` / `operator_page_text` / `entry_listing_text` / `entry_page_text` —— 交回来的
  那一份已经证明过成形。门不是第二份判词，它们只调上面那一处。
* `tests/test_27_invalid_params_exit_code.py::usage_flags(text, program="mmdm")` 多了一个参数：它只挑**哪一行**
  是用法行（`mmdm` vs `mmdm_gui`），默认值与从前逐字一致。

### 读帮助的站点

| 站点（文件:函数） | 读的是哪一页 | 今天怎么判「不成形」 | 本票 |
| --- | --- | --- | --- |
| tests/api_json_support.py（机制本体） | 四种帮助页 | 唯一实现，票 14 落的 | 扩了入口页 + 窗口清单两个参数 |
| tests/gui_entries_support.py::listed_entries / rendered_params | 窗口的第一段清单 / 入口参数表 | 纯文本读取器：缺那一段抛 AssertionError；**清单少了说明行不报**（名字收下、说明留空） | 读取器不动；它的调用点改走已证明成形的文本 |
| tests/test_87_gui_entries.py::help_render / stage_text | `mmdm_gui --help` 与 `--help <入口>` | rc≠0 抛「这一段渲染不出来」；rc=0 的短页随便读 | **接**（entry_listing_text / entry_page_text） |
| test_87::TheEntryListIsTheDeclaredVisibleSetTest | 入口清单 | 少了入口 = 集合差 ⇒ 红说产品（短读时也可能假绿） | 接 |
| test_87::TheEntryParameterTableIsTwoWayTest | 每个入口的参数表 | 少一行 = declared but not rendered ⇒ 红说产品 | 接 |
| test_87::TheInternalEntriesAreCallableButNotListedTest / ::TheInjectionVerbsLiveBehindAnInternalEntryTest | 内部入口的页与清单 | 同上；`assertNotIn` 那一半短读时**假绿** | 接 |
| test_88_viewport_entries.py::TheRenderedTableIsTheDeclaredOneTest / ::TheViewportParamGroupIsOneDeclarationTest / ::TheBackendNameSetIsTheOneInTheCodeTest | 入口页 + operator viewport_dump 页 | rendered_table 抛「a row of the parameter table is not …」；集合差说产品 | 接 |
| test_89_session_source_group.py::rendered_table / ::TheReadingsDeclareTheSameTiersTest / ::test_the_timeline_entries_are_registered… | 入口页 + operator 页 + 清单 | 同 test_88（同一套读取器） | 接 |
| test_16_selection.py::entry_help（GizmoEntryHelpTest 三条） | gizmo_dump 算子页 + gizmo_probe/gizmo_window 入口页 | assertIn 一串 needle ⇒「the --help of X is missing …」/「has no --op」 | 接 |
| test_113_the_viewport_entries_take_the_preview.py::TheTwoFamiliesDeclareTheSameRowTest | timeline_window + 两条手柄入口的页 | param_row 找不到 = 空串 ⇒「renders no --preview row at all」 | 接 |
| test_14_viewport.py::test_help_documents_the_viewport_entries | 窗口清单 + 2 入口页 + operator 页 | `stdout.split("entries:")[1]` 短读时 **IndexError**；needle 不在 ⇒ 说产品 | 接 |
| test_18_keyframing_loop.py::test_the_entry_help_lists_the_window_mode_and_the_new_ops | gizmo_window 页 | needle 不在 ⇒ 说产品 | 接 |
| test_28_gui_screenshot.py::test_the_first_stage_lists_entries_and_no_legacy_flag / ::test_the_screenshot_entry_help_names_its_declared_parameters | 窗口清单 + screenshot 页 | 「不在」那一半短读时**假绿**；`--size` 不在 ⇒ 说产品 | 接 |
| test_64_window_input_parity.py::test_the_entry_help_names_the_shot_and_says_it_is_not_a_judgement | window_probe 页 + 窗口清单 | needle 不在 ⇒ 说产品；清单那一句「不在」短读时假绿 | 接 |
| test_91_console_and_executor.py::TheCodeFeedingVerbLivesBehindTheInternalEntryTest | window_probe 页 + 窗口清单 | 同 test_64 | 接 |
| test_01_cli.py::HelpTest | `mmdm --help` | needle 不在 ⇒ 说产品 | 接 |
| test_11_cli_closure.py::test_the_three_operators_are_all_in_the_cli_registry | `mmdm --help` | 同上 | 接 |
| test_131_the_old_face_is_deleted.py::test_the_help_does_not_offer_the_old_namespace | `mmdm --help` | assertNotIn ⇒ 0 字符时**假绿** | 接 |
| test_133_the_first_windowless_host.py::TheGestureIsNotAnOperatorTest::test_the_help_carries_the_gesture | `mmdm --help` | 0 字符 ⇒ 那几行数到 0 ⇒ 说产品「新手势要出现在那里」 | 接 |
| test_84_api_json_exit.py / test_141_the_command_line_declares_its_answers.py | CLI 清单 + 逐算子页 | 票 14 已接 | 不动 |
| test_84_api_json_exit.py::TheHelpReadingProvesItsOwnShapeTest | 喂进来的短页 | 它是成形检查自己的反证臂 | 不动 |
| test_23_report_flag_scope.py::test_help_refuses_a_surplus_argument | `--help report junk` | rc=2 + 点名，页的内容不是判断对象 | **不接** |
| test_27_invalid_params_exit_code.py（349/356/383/386/404/435） | CLI 清单与逐算子页 | 它自己当场判形状（unreadable == [] + table == usage flags） | **不接**（import 方向会成环） |
| test_87::TheOldFormsKeepWorkingTest（1049）/ ::AFakeEntryShowsUpInBothStagesTest（1398/1412） | `--help junk` | rc=2 的拒绝，读数不是一页帮助 | **不接** |
| test_87::test_every_listed_entry_renders_its_own_parameter_table（rc 那一格） | 每个入口的页 | 只判 rc=0（产品拒 `--help <入口>` 时就是这一条红） | **不接** |
| test_89::test_the_timeline_entries_are_registered… 里的 `gone = run_gui("--help", "timeline_dump")` | 这个程序不认的名字 | rc≠0 那一臂 | **不接** |
| test_132_typed_operator_parameters.py（75–79） | 一处都没读 | 票 14→test_141 搬家留下的死 import | **不接** |
| 非帮助类的「答案必须送达」臂（proc.stdout + proc.stderr 那一族：test_98_mcp_can_act.py::TheDataRootAnswerIsDeliveredTest、control_port_support.py:934、test_01_cli.py 那几处…） | 一次子调用的答案 | 不是一页固定的帮助，判成形的形状是另一件事 | **只登记**（任务书：不扩 scope） |

### 逐站反证（原始输出）

照票 14 的写法：同一个门函数，喂一份**截短**的读数。每一行是「装上检查」与「拿掉检查」两向，
每条站点用的是**它自己的**门（entry_page_text / entry_listing_text / operator_page_text / operator_listing_text）与它自己的参数。

```
1	pages read: python 2503 chars / viewport_render 1862 / screenshot 296 / window_probe 1456 / rhi_probe 429 / gizmo_window 3012 / viewport_dump 2182 / timeline_dump 3490
2	listings read: mmdm --help 6424 chars / mmdm_gui --help 1446 chars
3	
4	### test_14_viewport.py::test_help_documents_the_viewport_entries (rhi_probe page, the --backend row lost)
5	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help rhi_probe -> rc=0, 173 character(s) came back over 6 line(s) (stderr: (empty))
6	[without the check] assertIn('--backend'): '--backend' only survives in the usage line above the cut => this arm goes GREEN on a short reading (a false green)
7	
8	### test_16_selection.py::GizmoEntryHelpTest.entry_help (gizmo_window page, the --op row lost)
9	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help gizmo_window -> rc=0, 2396 character(s) came back over 19 line(s) (stderr: (empty))
10	[without the check] assertIn('--op'): '--op' only survives in the usage line above the cut => this arm goes GREEN on a short reading (a false green)
11	
12	### test_18_keyframing_loop.py::test_the_entry_help_lists_the_window_mode_and_the_new_ops (gizmo_window page, keypose:<bone> lost)
13	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help gizmo_window -> rc=0, 2396 character(s) came back over 19 line(s) (stderr: (empty))
14	[without the check] assertIn('keypose:<bone>'): 'keypose:<bone>' is nowhere => the verdict blames the product ('the --help of gizmo_window is missing 'keypose:<bone>'')
15	
16	### test_28_gui_screenshot.py::test_the_screenshot_entry_help_names_its_declared_parameters (screenshot page, the --size row lost)
17	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help screenshot -> rc=0, 206 character(s) came back over 7 line(s) (stderr: (empty))
18	[without the check] assertIn('--size'): '--size' only survives in the usage line above the cut => this arm goes GREEN on a short reading (a false green)
19	
20	### test_64_window_input_parity.py::test_the_entry_help_names_the_shot_and_says_it_is_not_a_judgement (window_probe page, the --shot row lost)
21	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help window_probe -> rc=0, 1337 character(s) came back over 11 line(s) (stderr: (empty))
22	[without the check] assertIn('--shot'): '--shot' only survives in the usage line above the cut => this arm goes GREEN on a short reading (a false green)
23	
24	### test_91_console_and_executor.py::test_the_owning_internal_entry_documents_the_verb (window_probe page, 0 characters)
25	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help window_probe -> rc=0, 0 character(s) came back over 0 line(s) (stderr: (empty))
26	[without the check] assertIn('console:'): 'console:' is nowhere => the verdict blames the product ('window_probe's own help is missing 'console:'')
27	
28	### test_113_the_viewport_entries_take_the_preview.py::TheTwoFamiliesDeclareTheSameRowTest (gizmo_window page, the --preview row lost)
29	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help gizmo_window -> rc=0, 2473 character(s) came back over 19 line(s) (stderr: (empty))
30	[without the check] param_row('preview'): the entry 'gizmo_window' renders no --preview row at all
31	
32	### test_87_gui_entries.py::TheEntryParameterTableIsTwoWayTest (python page, the last row lost)
33	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help python -> rc=0, 2391 character(s) came back over 18 line(s) (stderr: (empty))
34	[without the check] rendered_params -> 12 row(s); the parameter table of the entry 'python': declared but not rendered: ['camera-aspect']
35	
36	### test_88_viewport_entries.py::TheRenderedTableIsTheDeclaredOneTest (viewport_render page, the last row lost)
37	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help viewport_render -> rc=0, 1714 character(s) came back over 16 line(s) (stderr: (empty))
38	[without the check] rendered_table -> 10 row(s) read back (the page renders 11); the parameter table of entry 'viewport_render': declared but not rendered: ['viewport-size']
39	
40	### test_89_session_source_group.py::rendered_table (viewport_render page, the last row lost)
41	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help viewport_render -> rc=0, 1714 character(s) came back over 16 line(s) (stderr: (empty))
42	[without the check] rendered_param_lines -> 10 row(s) (the declared table has 11)
43	
44	### test_88_viewport_entries.py::TheViewportParamGroupIsOneDeclarationTest (operator viewport_dump page, one row lost)
45	[with the check]    ShortReading -> the help page this run read back came back short: --help viewport_dump -> rc=0, 2025 character(s) came back over 15 line(s) (stderr: (empty))
46	[without the check] rows read back: 9 (the page renders 10)
47	
48	### test_89_session_source_group.py::test_the_timeline_entries_are_registered_and_the_reading_is_only_an_operator (operator page, the --output row lost)
49	[with the check]    ShortReading -> the help page this run read back came back short: --help timeline_dump -> rc=0, 3403 character(s) came back over 22 line(s) (stderr: (empty))
50	[without the check] assertIn('--output'): '--output' only survives in the usage line above the cut => this arm goes GREEN on a short reading (a false green)
51	
52	### test_01_cli.py::HelpTest.test_help_exits_zero_and_lists_version (the physics_selftest pair lost)
53	[with the check]    NO EXCEPTION (the check did not fire)
54	[without the check] assertIn('physics_selftest'): it is not in the listing => the verdict blames the product
55	
56	### test_11_cli_closure.py::test_the_three_operators_are_all_in_the_cli_registry (the collapse pair lost)
57	[with the check]    NO EXCEPTION (the check did not fire)
58	[without the check] assertIn('collapse'): the operator table of --help does not list collapse
59	
60	### test_131_the_old_face_is_deleted.py::test_the_help_does_not_offer_the_old_namespace (0 characters)
61	[with the check]    ShortReading -> the help page this run read back came back short: --help -> rc=0, 0 character(s) came back over 0 line(s) (stderr: (empty))
62	[without the check] assertNotIn('mmdm.session'): PASSES (a reading that came back with 0 characters makes this arm green)
63	
64	### test_133_the_first_windowless_host.py::TheGestureIsNotAnOperatorTest.test_the_help_carries_the_gesture (0 characters)
65	[with the check]    ShortReading -> the help page this run read back came back short: --help -> rc=0, 0 character(s) came back over 0 line(s) (stderr: (empty))
66	[without the check] the 'mmdm --session' lines read back: 0 => 'the new gesture has to show up there'
67	
68	### test_87_gui_entries.py::TheEntryListIsTheDeclaredVisibleSetTest (gizmo_window pair lost)
69	[with the check]    NO EXCEPTION (the check did not fire)
70	[without the check] listed_entries: ['python', 'screenshot', 'timeline_window', 'version', 'viewport_render']
71	
72	### test_14_viewport.py::test_help_documents_the_viewport_entries (listing, the viewport_render pair lost)
73	[with the check]    NO EXCEPTION (the check did not fire)
74	[without the check] assertIn('viewport_render'): the --help entry listing has no viewport rendering entry
75	
76	### test_28_gui_screenshot.py::test_the_first_stage_lists_entries_and_no_legacy_flag (0 characters)
77	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help -> rc=0, 0 character(s) came back over 0 line(s) (stderr: (empty))
78	[without the check] assertNotIn('--screenshot ') -> PASSES (false green) / assertIn('gizmo_window') -> the list is missing the entry 'gizmo_window'
79	
80	### test_64_window_input_parity.py::test_the_entry_help_names_the_shot_and_says_it_is_not_a_judgement (listing arm, 0 characters)
81	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help -> rc=0, 0 character(s) came back over 0 line(s) (stderr: (empty))
82	[without the check] assertNotIn('window_probe', listing) -> PASSES (false green)
83	
84	### test_91_console_and_executor.py::test_no_visible_entry_help_holds_the_verb (listing arm, 0 characters)
85	[with the check]    ShortReading -> the help page this run read back came back short: mmdm_gui --help -> rc=0, 0 character(s) came back over 0 line(s) (stderr: (empty))
86	[without the check] assertNotIn('console:', listing) -> PASSES (false green)
87	
(End of file - total 87 lines)
```

上面那四条「NO EXCEPTION」是**不成形状的抽掉**（把清单里的一对主动摘掉，剩下的仍然自成一篇），
不是字节截断：那不是「读少了字节」，而是「产品少列了一个入口」—— 两向比较照旧红并点名它，那才是它该走的路。

### 两种清单抓得住哪些截短（原始输出）

字节截断只可能是「尾部少了一截」。逐档量了一遍（窗口那一页每一档都抓得住，因为它的清单之后有一句固定收尾）：

```
1	mmdm --help: 104 lines, mmdm_gui --help: 28 lines
2	CLI listing, last 1 line(s) lost -> 33 character(s) came back over 103 line(s) (stderr: (empty))
3	CLI listing, last 2 line(s) lost -> not caught
4	CLI listing, last 3 line(s) lost -> 29 character(s) came back over 101 line(s) (stderr: (empty))
5	CLI listing, last 4 line(s) lost -> not caught
6	GUI listing, last 1 line(s) lost -> 372 character(s) came back over 27 line(s) (stderr: (empty))
7	GUI listing, last 2 line(s) lost -> 371 character(s) came back over 26 line(s) (stderr: (empty))
8	GUI listing, last 3 line(s) lost -> 266 character(s) came back over 25 line(s) (stderr: (empty))
9	GUI listing, last 4 line(s) lost -> 251 character(s) came back over 24 line(s) (stderr: (empty))
10	GUI listing, last 5 line(s) lost -> 137 character(s) came back over 23 line(s) (stderr: (empty))
(End of file - total 10 lines)
```

命令行那一页的第一段帮助没有收尾，所以正好剪在**一对的边界**上时抓不住（上面 2 / 4 行那两档）—— 这条限制写在
`listing_reading` 的 docstring 里，不假装它判得动；它守的那条两向比较（清单 == 可见集合）照旧是红。

### 这条形状抓不住什么（写在明处）

* **参数表不是这一页最后一个块**的那几页（窗口探针在参数表之后还印一段 op 语法）：剪在那一**行中间**抓得住
  （没有换行结尾），剪在**行边界**上抓不住。所以 test_91 那一站的「今天」一臂用的是 0 字符那种现场
  （census 三条现场的其中一条正是这个形状），它抓得住。
* 命令行那一页的第一段帮助：剪在「名字行 + 说明行」这一对的边界上抓不住（上面量过）。
* 一份**成形而内容不符**的页（两处都少了同一个参数）**不是**短读：它照旧红并点名 —— 下面那条新判据钉着它。

### 新判据（`tests/test_87_gui_entries.py::TheHelpPageProvesItsOwnShapeTest`，5 条）

* `test_a_complete_reading_is_judged_well_formed` —— 控制臂：真读数（一页入口帮助 + 第一段清单）必须成形，
  两个门交回的就是那两份文本。
* `test_a_page_that_lost_its_last_parameter_row_is_named_as_this_runs_reading` —— 末行整行丢掉 ⇒ 门抛
  `ShortReading`，判词点名「这一趟读回来的短了一截」+ 字符数 + 缺了哪一个参数，且**不说**产品。
* `test_a_listing_that_lost_its_tail_is_named_as_this_runs_reading` —— 清单末尾三行丢掉（少了说明行 + 收尾那句）
  ⇒ 同一句判词点名 `no summary line below it` 与 `closing note`。
* `test_without_the_shape_check_the_same_short_page_blames_the_product` —— 拿掉检查：同一份短页直接交给两向比较
  ⇒ 判词变成 `the parameter table of the entry 'python': declared but not rendered: ['camera-aspect']`
  （这就是今天那句话）。
* `test_a_page_that_dropped_one_parameter_everywhere_is_formed_and_still_reds` —— **不吃真红**：一页两处都少了
  同一个参数（自洽）⇒ 成形检查放它过去（problems == []），两向比较照旧红并点名那个参数。

### 本票不接的站点：理由写在这里

* **`tests/test_27_invalid_params_exit_code.py`** —— 它读命令行清单与逐算子页的地方（349/356/383/386/404/435）不接，
  理由是 **import 方向**：`api_json_support` 从它借行语法（`help_param_rows` / `flags_in` / `usage_flags`），反过来 import
  就成环。而且它自己**当场**就判了这一页的形状（`help_param_rows` 的 unreadable 那一格 + `set(table) == usage_flags()`），
  再套一把尺子只会是第二份配方。
* **拒绝路径那几处**（`--help junk` / `--help no_such_operator` / 多给一个词）：读回来的不是一页帮助，判的是 rc 与点名。
* **rc 那一格**（`test_87::test_every_listed_entry_renders_its_own_parameter_table`）：产品哪天开始拒 `--help <入口>`，
  红的地方就是这一条并点名它 —— 成形检查（它把 rc≠0 也当短读）不许吃掉它，所以这里保留专门的 rc 断言。
* **非帮助类的「答案必须送达」臂**（`proc.stdout + proc.stderr` 那一族）：任务书要求只登记、不扩 scope。它们是「一次子调用的
  答案」而不是一页固定的帮助，判成形的形状（该有哪几行）与这一族不是同一件事。
* **`tests/test_132_typed_operator_parameters.py`（75–79）**：那里对 `ShortReading` / `help_reading` / `require_well_formed` /
  `short_readings` / `short_reading_report` 的 import 一处都没用（票 14 那几条判据后来搬进了 `test_141`）。本票不动它，
  只登记：一条死 import 不是本票的 scope，删它会让这一票的两个 diff 混在一起。

### 验收读数

* `mise run build`：绿（冷构建 433 个目标；本票只动 `tests/**`，构建产物与 `caecdf62` 逐字节同一份，
  `exe-sha256=c26b8a6854e1e4162758d67aa4d36dc3fd258cac29d904cdbc4fc85bc46c5a6a`）。
* 快档 `mise run test -j 7`：`cases=2845 passed=2845 failed=0 errored=0 skipped=0 unknown=0 => green`
  （读数 `20261018T014552Z-fast-j7.txt`；比 2840 多的 5 条就是上面那 5 条新判据）。
* 自检档 `mise run test --tier self-test -j 7`：`cases=423 passed=423 failed=0 errored=0 skipped=0 unknown=0 => green`
  （读数 `20261018T014907Z-self-test-j7.txt`；`test_140` 那三条「判据不读钟」的结构判据在这一档里，绿）。
* 快照：`snapshot.sh build/mmdm.exe …/snap/short-reads` 之后 `diff -rq …/snap/base …/snap/short-reads` 只有一行
  —— `api-json.out` 不同（`mmdm.api/5` → `mmdm.api/6` 与每条的 `ways` 格），那是 main 上 `caecdf62` 那一票改的出口，
  本票**一个字节都没碰产品**；其余 444 份读数（帮助、逐算子帮助两种拼写、拒绝文本、退出码）逐字节相同。

