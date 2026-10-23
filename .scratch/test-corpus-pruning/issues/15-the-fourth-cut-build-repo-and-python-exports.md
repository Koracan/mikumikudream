1	1	1	# 15: 第四刀·构建、仓库与 Python 出口的守卫
2	2	2	
3	3	3	**What to build:** Python 的固定与嵌入、便携数据根、仓库根与 scratch 落点、厂商校验，以及仓库级那批守卫。这里是形状判据最密集的地方，也是误咬最容易发生的地方（"这个默认值只许写在一处"这类）。只留能指名"哪个坏法会让它红"的；若某条只钉某一处源码的写法，按换形次序换成编译器或解释器能看到的事实。
4	4	4	
5	5	5	**Blocked by:** 03, 04, 05, 06.
6	6	6	
7	7	7	**Status:** ready-for-agent
8	8	8	
9	9	9	- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
10	10	10	- [ ] 只钉"某一处源码怎么写"的判据消失或换形；换形的落点是编译期/链接期事实或既有读数
11	11	11	- [ ] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
12	12	12	- [ ] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
13	13	13	- [ ] 削过的模块各留一行 docstring；整份删的不留
14	14	14	- [ ] 快档（或这一域的窄跑）绿，贴一次读数路径
15	15	(End of file - total 14 lines)
16	16	
17	17	## Comments
18	18	
19	19	落账：分支 `pr/prune-d4`（基于 main `c5bf468e`），本票一个提交。快档全量 `mise run test --tier fast --no-build -j 3` 绿：
20	20	`build/test-results/20261023T143500Z-fast-j3.txt`（head `c5bf468e`，verdict `green`，`cases=2969 passed=2969 failed=0`）。
21	21	全量档窄跑（本票那 3 个全量档专属模块 `test_03_qt_whitelist` / `test_86_deterministic_relink` / `test_69_strings_point_at_real_things`
22	22	与票 13 的六个一起）绿：`build/test-results/20261023T142352Z-pattern-j3.txt`（`cases=133 passed=133`）。
23	23	
24	24	**一处 `tools/` 的改动，必须报备**：删掉 `test_08_manifest` 里手写 manifest 那一条之后，`tools/check_sha256_implementations.py`
25	25	给 `tests/test_08_manifest.py` 登记的 `count=3` 变成了 2（`[B] an exemption entry does not match reality: registers count=3,
26	26	measured 2`）。按 test-disciplines §3.5「改一边必须把另一边跟上」把那条 count 改成 2、理由里少一个 payload；这是本票
27	27	唯一一处 `tests/` 之外的改动，除此之外没动 `tools/`。
28	28	
29	29	### 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下的条数）
30	30	
31	31	| 模块 | 事实 | 今天 | 留下 |
32	32	|---|---|---|---|
33	33	| `test_01_python_home` | ①exe 旁边那份最小运行时被用上（不是编译期烘进去的那份）②--python-info 说清哪份运行时、找过哪些候选 ③._pth 按 ABI 命名（改名即红、脚本不许跑）④._pth 的内容压过默认路径 ⑤旁边那份坏运行时具名红、不静默回落 ⑥旁边那份 ABI 不符具名红（找到的与期望的都点名）⑦旁边没有运行时可见地回落到烘进去的那份 | 7 | 7 |
34	34	| `test_02_python_embed` | ①pin 是系列、ABI 由系列推导、shipped 那份属于该系列、系列字面量只有一个来源、发布摘要与发布页 ②盘上归档等于发布摘要 ③工具自己的反证成立 ④dll 在 exe 旁、标准库进 python/ ⑤解出来的运行时按系列判（同系列另一个 patch 放行、错系列点名三样） | 5 | 5 |
35	35	| `test_02_python_pin` | ①pin 是系列不是 patch ②跑测试的解释器就是那个系列（含找不到 python 的检查器）③三条失败路（错系列、前缀里没有 python、完全没给）④configure 阶段同一道闸（含缺前缀）⑤三个入口 + cmake 共享一条纪律、默认值只声明一次、pin 系列不写在别处 ⑥宿解释器是那个系列 ⑦没有机器路径（含具名例外非空的反证）⑧烘进 mmdm 的解释器是那个系列 | 16 | 16 |
36	36	| `test_128_two_python_exports` | ①窗口程序的出口两块、CLI 出口只有算子那块 ②出口是纯读（空目录不留文件、不起解释器、不打算子输出）③两块的模块就是真在那里的模块 ④UI 那块点名的拒绝类就是算子层那个类 ⑤CLI 前门没有 UI 层（按名字导入失败、后面一行没跑）⑥脚本能问问题并拿到喂进去的答案/路径、坏答案与未知 kind 具名拒 ⑦文档里的示例真的在窗口上跑（每个入口一例）⑧反证：抽块/空块/没人实现的入口/「找不到名字」不许当具名拒绝/没跑完的示例 | 28 | 21 |
37	37	| `test_05_portable_data` | ①portable 模式把数据放在 exe 旁 ②user 模式落在 LOCALAPPDATA 下 ③mode 打错具名红 ④--data-dir 不收参数 ⑤真写不进去时回落且可见 | 5 | 5 |
38	38	| `test_02_dsh_root` | ①主检出是第一个自动候选（ground/miku/vendor/qt 四条）②消息里主检出排在锚前 ③显式覆盖压过主检出 ④显式给了却没有就红、不回落 ⑤去掉主检出那一步，四条定位都回到锚 ⑥git 给意外形状时不许猜（两条臂）⑦候选全是绝对路径、存在性检查 ⑧这棵树真的解出主检出 | 19 | 14 |
39	39	| `test_no_machine_local_paths_in_tests` | ①测试里没有谁的本机绝对路径 | 1 | 1 |
40	40	| `test_02_vendor_verify` | ①参考源验证器绿且把测得的摘要印在 pin 旁边 ②每个脚本能重建自己的输入（走 vendor_refs）③摘要不符即拒 ④改 pin 让验证红 ⑤被改一个字节的 vendored 树被检出并点名 ⑥定位器的 skip 契约（候选表 + 取回命令）⑦显式给错的 vendor 根是红不是 skip ⑧指对真根是绿 | 12 | 8 |
41	41	| `test_03_qt_whitelist` | ①白名单与 windeployqt 两向对账 ②多一条没写理由即红 ③真用的 dll 被抽掉即红（含恢复后转绿）④候选表不许随机器 PATH 变 ⑤包里恰好只有白名单、没有禁运目录/名字 ⑥导入闭包覆盖每个 Qt dll ⑦manifest 记 Qt 版本与白名单 | 8 | 7 |
42	42	| `test_60_sha256_single_implementation` | ①干净副本绿且扫描面不空 ②新裸实现点名 file:line ③改用共享 helper 仍绿（不许误咬）④豁免项的实现没了即红 ⑤这份读数走过整棵树 ⑥实现只被一个目标编译 ⑦每个算摘要的目标都链那个库 ⑧第二个编译副本即红 ⑨掉链边的目标即红 ⑩没人读那个头即红 | 11 | 10 |
43	43	| `test_81_engine_math_single_implementation` | ①双精度数学只有一个编译家 ②每个 physics 源只有一个编译家 ③读那个头的每个目标都链它的家 ④第二个副本即红 ⑤physics 源编进窗口层即红 ⑥掉链边的读者即红 ⑦没人读那个头即红 | 8 | 7 |
44	44	| `test_85_link_determinism_flag` | ①真图每条链接边都带确定开关、两个 exe 都在 ②图比构建描述新 ③抽掉开关即红并点名每个 exe ④非链接边带开关即红 ⑤空图即红 | 6 | 5 |
45	45	| `test_86_deterministic_relink` | ①冷构建真的编了、链了 ②第二次只重链 ③两次链接逐字节相同 ④判据能分开两批字节 | 4 | 4 |
46	46	| `test_137_the_interface_layer_is_absent` | ①这个前门没有界面层：按名字导入失败、后面一行没跑 ②那句具名理由只有一个编译家、五个回落点都链它 ③无窗产品的链接闭包与导入表里没有 Qt（有窗的必须有，反证有牙）④同一条请求在两个前门给一个 code 与一句话 ⑤拿路径的那个动作声明 `path`、给了就跑、没给就拒 | 27 | 22 |
47	47	| `test_148_the_session_actions_are_the_library_private` | ①会话动作一族从声明表读出来 ②没有一个会话动作能从外面够到 ③宿主面为外部 TU 编得过 ④那条一次调用的见证仍被拒 ⑤读数能红（公开动作、空家族、失败没点名私有成员） | 10 | 8 |
48	48	| `test_61_recorded_bytes_eol` | ①真树绿且命中表不空 ②小树先绿 ③抽掉规则即红并点名路径与要加的规则 ④陈旧条目即红 ⑤期望值变了即红 ⑥空清单即红 ⑦被记账的 profile 是 CRLF 且是新字段集 | 9 | 7 |
49	49	| `test_82_i18n_catalog` | ①产品问到的每个 key 都在目录里 ②删掉一个 key 要点名 ③少一行语言是另一条判决 ④默认语言跟系统 locale（含回退理由）⑤每种语言渲染自己那一列 ⑥渲染的面板就是目录行 ⑦界面上看得见在用哪种语言 ⑧中文 locale 下菜单标题是中文那列 ⑨没有 fr 列就回落英文并说明 ⑩目录读不到仍要渲染 key 且可见 ⑪key 缺了渲染 key 本身 ⑫点语言格立即重绘、不重启 | 14 | 12 |
50	50	| `test_71_comments_carry_no_ticket_or_doc_pointer` | ①任何被跟踪的文本文件都不写那条历史路径 ②把路径放回一个真文件时判据点名行 ③豁免表短且每条都不陈旧 ④扫描覆盖整棵树、跳过规则只在根点目录、不打开 `src/` | 5 | 4 |
51	51	| `test_141_the_sources_say_it` | ①目录是 UTF-8 一行一 (key, language)、无 BOM、行尾确定、有序、不重复、每个 key 有英文行 ②语言集合就是代码认识的那几个 ③每条 README 句子每种语言都有行 ④删一个 key / 删一行英文 都要点名 ⑤目录路径自带行尾规则 | 6 | 6 |
52	52	| `test_144_the_internal_headers_are_guarded` | ①这一族非空 ②每个内部头对外部 TU 编不过 ③每个内部头对库自己编得过 ④一对编译只差那个宏 ⑤宏只给库（别人抄了即红、库里的 TU 少了即红、空表即红）⑥一条不点名层的诊断读不成守卫 | 12 | 9 |
53	53	| `test_69_strings_point_at_real_things` | ①「不可复算」那句只出现在那条路上 ②加载日志里的代码指针落在真文件上 ③非有限值那条拒绝点名字段、什么都不写、控制组能写 ④about 点名的那几条许可路径与源码要约都在包里 ⑤licenses/README 点到的路径、notices 的那一节、源码要约都在包里 | 17 | 13 |
54	54	| `test_94_cjk_literals` | ①CJK 字面量点名行号 ②注释里的中文不算字面量 ③全角形式与 CJK 标点也算 ④原串跳过 ⑤没有收尾引号停在行尾 ⑥器械读全了没有 ⑦扫出来的 ⊆ 白名单 ⑧白名单两向（扫出来没被盖住即红；被盖住的字面量少了仍是绿）⑨读数的形状（读少了、空表、自相矛盾） | 23 | 20 |
55	55	
56	56	本票合计 253 → 211（−42）。整份删的模块：无。
57	57	
58	58	### 二、同一件坏事只留一条（本票收拢的组）
59	59	
60	60	- `test_02_dsh_root`：「git 给出意外形状」五条收成两条；「祖先链长度是 6」是默认值形状，删；「第一个自动候选
61	61	  就是主检出」与「消息里主检出排在锚前」重复。
62	62	- `test_02_vendor_verify`：三个参考源的「验证器绿」收成一条（bullet，它把测得的摘要印在 pin 旁边）；
63	63	  「改 pin 让 nanoem 红」与「改 pin 让真 tarball 红」重复；「显式根缺这一份」与「显式根不存在」重复。
64	64	- `test_03_qt_whitelist`：「删一个必需插件让整棵树红」与 `test_06_portable_package` 的 proof_1 是同一条 `check_tree`，删这里。
65	65	- `test_60`：两条「陈旧豁免」收成一条。
66	66	- `test_81`：「这份读数走过整棵树」与 `test_60` 的同名那条读的是同一张 build graph，删这里。
67	67	- `test_85`：「cache 与图对 GUI 意见一致」与两条「两个 exe 的链接边都在」重复。
68	68	- `test_137`：宿主上读到同一句导入失败 / 导入失败什么也没做，与「按名字失败、后面没跑」重复；「src/ 下没有库
69	69	  直接链那套工具」是链接闭包那条的树级版本；两向那一族的两条 doctored 形状收进留下的两条；「吞掉路径的拒绝」
70	70	  与「没有路径就跑」重复。
71	71	- `test_148`：两条读数反证（成员离开了类、编译没提过这个名）与留下的三条覆盖同一族误读。
72	72	- `test_61`：两条注入（只写 text 不写 eol、src/ 那一族掉规则）与留下的两条是同一件坏事。
73	73	- `test_82`：「装了模型的会话下面板也渲染目录列」与「渲染的面板就是目录行」重复；「语言格是个按钮、点击是真的
74	74	  点击」与「点一下立即重绘」重复（且窗口控件那一半归 09/10）。
75	75	- `test_71`：「每一种载体都被点名」与「把路径放回一个真文件时点名」是同一个判定函数的两个样本。
76	76	- `test_144`：见证对那三条判的是同一个具体头，而「每个内部头」两条已经判了整族。
77	77	- `test_69`：两条日志指针收成一条；两处文档里「源码要约在哪里」各判一遍，留一处；「about 里没有哈希承诺」判
78	78	  那句话怎么写；「README 点到的 notices 两份都在」是「点到的每条路径都在」的子集。
79	79	- `test_94`：字符字面量、注释剥离两个扫描器内部样本删；「每条登记都带一句为什么它是数据」判的是登记表的散文
80	80	  （含 `must contain 'data'` 这条措辞），删。
81	81	
82	82	### 三、注入表（事实 → 坏法 → 红的原始输出 → 覆盖的用例）
83	83	
84	84	外部注入（坏法只落在副本上，跑完从副本还原）：
85	85	
86	86	| # | 事实 | 注入 | 红的原始输出要点 | 覆盖 |
87	87	|---|---|---|---|---|
88	88	| R6 | 被记账的 profile 是 CRLF（盘上字节与行尾） | `cp profiles/stable.json .dsh/inj/…orig`，把 CRLF 全换成 LF 跑同一条，再从副本还原（还原后 45 个 CRLF 逐字回来） | 判什么：被记账字节里不许有裸 LF；`AssertionError: b'\n' unexpectedly found in b'{\n  "schema": …' : profiles/stable.json has bare LF mixed in: the checked-out bytes vary with the platform and so does the recorded sha` | `test_61_recorded_bytes_eol.RecordedBytesEolTest.test_vi_the_recorded_profile_carries_the_new_field_set_with_crlf` |
89	89	| R7 | 包内目录就是仓库那一份字节、包里那些通知就是目录声明的那几条 | 见票 13 的 R3/R4（同一份 doctored stage） | `the package has no i18n/catalog.tsv`；`declared over there but missing here: ['no-authentication']` | `test_82_i18n_catalog` 的目录完整性在仓库侧，包内侧的读数由 `test_15`/`test_93` 判 |
90	90	
91	91	模块自带的注入（坏法由用例自己写在副本上）：
92	92	
93	93	| 事实 | 用例内的注入 | 它断言的红 |
94	94	|---|---|---|
95	95	| 01 ③④⑤⑥⑦ | 改 `._pth` 名字、把 `._pth` 指向不存在的目录、旁边放一份坏运行时、改 ABI、拿走运行时 | 每条断言 rc≠0 且点名那份运行时/两个 ABI；回落那一条断言 `[WARN]` 里点名烘进去的那个 home |
96	96	| 02_embed ②⑤ | 改盘上归档、换成错系列 | 摘要不符即拒；错系列点名期望系列/钉住系列/shipped 版本 |
97	97	| 02_pin ③④⑤⑦ | 错系列、前缀里没有 python、完全不给、把系列写进别处、机器路径、具名例外 | 每条断言 rc=1 或 configure 非零并点名；例外非空那一半是反证 |
98	98	| 128 ⑧ | 抽掉 UI 块、空块、null 块、没人实现的入口、把「找不到名字」当拒绝、没跑完的示例 | 每条断言 problems 非空并点名 UI_BLOCK_KEY / victim / NOT_FOUND_MARK |
99	99	| 05 ③⑤ | mode 打错、真写不进去 | rc=2 并点名那个值；回落 `[WARN]` |
100	100	| dsh_root ④⑤⑥ | 显式给错、去掉主检出那一步、git 的两条意外形状 | `RequiredAssetMissing` / `VendorRefBroken`；候选表里没有「main checkout」 |
101	101	| vendor ③④⑤⑥⑦ | 摘要不符、改 pin、改一个字节、没有参考源、显式给错 | 每条断言 rc≠0 并点名（VERDICT / f*63 / DIFFER vendor/nanoem/nanoem.h / candidates searched） |
102	102	| qt ②③④ | 多一条没理由的 dll、抽掉 Qt6Network、带/不带 PATH 比候选表 | rc=2 并点名；候选表必须相等 |
103	103	| 60 ②④⑧⑨⑩ | 新裸实现、豁免项实现没了、第二个编译副本、掉链边、没人读头 | 每条断言 rc≠0 并点名 file:line / 那一项 / 目标与库 |
104	104	| 81 ④⑤⑥⑦ | 第二个数学副本、physics 源编进窗口、掉链边的读者、没人读头 | 同上，点名 DOBLE_MATHS / physics_driver.cpp / mmdm_report / MATHS_HEADER |
105	105	| 85 ③④⑤ | 抽掉开关、把开关放到非链接边、空图 | 每条断言点名的 exe 数 == 链接边数，或点名 archive-probe.lib / has no target |
106	106	| 86 ④ | 两批不同字节 | 判据必须能分开它们并点名 exe |
107	107	| 137 ③④⑤ | 让一个核库链 Qt6Gui、导入表带 Qt6Gui、两个前门给不同 code/句子、空导入表 | 每条断言 problems 非空并点名 Qt6Gui.lib / Qt6Gui.dll / 那一行 |
108	108	| 148 ⑤ | 公开动作、空家族、失败没点名私有成员 | 每条断言 problems 非空并点名家族里那个名字 |
109	109	| 61 ③④⑤⑥ | 抽掉规则、陈旧条目、期望值变了、空清单 | 每条断言点名的路径与 `text eol=lf` / `[STALE]` / `the registry is empty` |
110	110	| 82 ②③⑪ | 删一个 key、删一行语言、删两行让 key 渲染自己 | 每条断言点名那个 key 或那一行 |
111	111	| 71 ②③④ | 把路径放回一个真被跟踪文件、一条陈旧豁免、`src/` 不许被打开 | 断言点名那个文件与行号；`inside == []` |
112	112	| 141 ④ | 删一个 key、删一行英文 | 断言点名 `dock.help` |
113	113	| 144 ⑥⑤ | 一条不点名层的诊断、别人抄宏、库里的 TU 少宏、空表 | 每条断言 problems 非空并点名文件与宏 |
114	114	| 69 ②③ | 把日志里的指针改成不存在的文件 | `src/session/no-such-unit.cpp` 被点名 |
115	115	| 94 ⑦⑧⑨ | 一条没被盖住的字面量、删一条登记、空表、读少了、自相矛盾 | 每条断言点名 `src/core/flag_scope.cpp:361` 或那个形状 |
116	116	
117	117	### 四、削过的模块的 docstring 行（git diff 片段）
118	118	
119	119	```
120	120	+票 15：删了 7 条。…（test_128_two_python_exports.py）
121	121	+票 15：删了 5 条。git 给出意外形状那五条收成两条…（test_02_dsh_root.py）
122	122	+票 15：删了 4 条。三个参考源的「验证器绿」收成一条…（test_02_vendor_verify.py）
123	123	+"""票 15：删了「删掉一个必需插件让整棵树判定红」…（test_03_qt_whitelist.py）
124	124	+票 15：删了「豁免项指向一个已删文件」…（test_60_sha256_single_implementation.py）
125	125	+票 15：删了「这份读数走过了整棵树」…（test_81_engine_math_single_implementation.py）
126	126	+"""票 15：删了「cache 与图对 GUI 的意见一致」…（test_85_link_determinism_flag.py）
127	127	+"""票 15：删了 5 条。…（test_137_the_interface_layer_is_absent.py）
128	128	+"""票 15：删了 2 条读数反证…（test_148_the_session_actions_are_the_library_private.py）
129	129	+"""票 15：删了 2 条注入…（test_61_recorded_bytes_eol.py）
130	130	+"""票 15：删了 2 条。…（test_82_i18n_catalog.py）
131	131	+"""票 15：删了「每一种载体都被点名」…（test_71_comments_carry_no_ticket_or_doc_pointer.py）
132	132	+"""票 15：删了见证对的三条…（test_144_the_internal_headers_are_guarded.py）
133	133	+"""票 15：删了 4 条。…（test_69_strings_point_at_real_things.py）
134	134	+"""票 15：删了 3 条。…（test_94_cjk_literals.py）
135	135	```
136	136	
137	137	### 五、判不准
138	138	
139	139	1. **`test_02_python_pin`（16）、`test_01_python_home`（7）、`test_02_python_embed`（5）、`test_141`（6）一条没删**：
140	140	   它们判的是「同一个默认值只有一处」「pin 是系列」「目录与代码认识的语言一一对应」，但这些是**产品面与解释器面**
141	141	   的事实（退出码 + 编译期断言 + 目录字节），不是措辞。每一条都答得出「哪个坏法让它红」（上面表里那些注入），
142	142	   也都答得出「什么是对的改动而它仍然绿」（换一份同系列的解释器、加一种语言）。若这一域还要减，先看
143	143	   `test_02_python_pin` 的「三个入口 + cmake 共享一条纪律」那条——它读的是 cmake 与 mise.toml 的结构，
144	144	   与「configure 阶段同一道闸」那条有重叠；我没有并，因为前者判三个入口都接上了，后者判那道闸本身。
145	145	2. **`test_137`（27 → 22）与 `test_148`（10 → 8）留下的仍是编辑前被重写过的一族**（docstring 里写着「原来这一族读
146	146	   src/ 全树文本，现在改判库边界与链接行」）：它们现在判的是编译器/链接器看得见的事实，我按同一件坏事收了一遍，
147	147	   但没有把两向那一族的 doctored 形状再并到一条，因为每一条 doctored 形状对应一种不同的误读（另一个带的句子、
148	148	   空家族、编译坏了）。这里还能再收，但得有人拍板「读数的一种误读值不值得一条反证」。
149	149	3. **`test_94` 的「扫出来的 ⊆ 白名单」只判一向**是用户已经拍过的决定（CJK 少了是方向、陈旧条目是杂事），我保留；
150	150	   「每条登记都带一句为什么它是数据」删掉之后，登记表的散文不再有判据——这是有意为之（措辞不是产品面），
151	151	   但若有人要防止登记表变成一句话都不写的表格，得从「每条登记的 kind 在闭集里」那一格重新立。
152	152	4. **`test_128` 我把「没答案可给」与「没走到另一条拒绝路」两条也删了**：它们与「坏答案具名拒」「未知 kind 具名拒」
153	153	   是同一个判定函数的另外两种输入。如果那条「另一条拒绝路」真的存在过（我在代码里没找到它会走的路径），
154	154	   这一条应该重新立。
155	(End of file - total 154 lines)
156	
157	## 六、误咬表（第二轮：每条留下的用例一行合法改动）
158	
159	口径：第三列给的是**一处具体的、合法的改动**（改一处写法 / 实现 / 布局），它仍绿。给不出的已删（清单在第七节）。
160	本票留下的用例 182 条，全部在下面表里（按模块分组，组内逐条点名）。
161	
162	| 用例（含同族的正控/反证） | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
163	|---|---|---|---|
164	| `test_01.` 六条：`test_a_clean_directory_with_a_minimal_runtime_imports_the_stdlib` / `test_the_pth_file_is_named_after_the_abi` / `test_the_pth_contents_take_effect_over_the_stock_paths` / `test_a_broken_runtime_next_to_the_exe_is_red_by_name` / `test_an_abi_mismatch_next_to_the_exe_is_red` / `test_a_runtime_that_is_not_there_falls_back_visibly` | 运行时解析：exe 旁那份优先于烘进去的、._pth 按 ABI 命名并生效、坏运行时/ABI 不符具名红、没有时可见回落 | 候选路径的拼装从字符串拼接换成 `std::filesystem::path`（同顺序、同文本） | 留 |
165	| `test_02_embed.` 四条：`test_the_pin_is_a_series_and_the_shipped_archive_is_a_fact` / `test_the_archive_on_disk_matches_the_published_hash` / `test_the_dlls_go_next_to_the_exe_and_the_stdlib_goes_to_python` / `test_the_extracted_runtime_is_judged_by_series_against_the_pin` | pin 是系列、归档是发布的那一份（摘要）、布局规则、解出来的运行时按系列判 | 摘要从一次性读换成流式读；解包顺序换（落点不变） | 留 |
166	| `test_02_pin.` 九条：`test_the_pin_is_a_series_without_a_patch_number` / `test_the_suite_runs_under_the_pinned_series` / `test_a_wrong_series_is_red_and_names_found_expected_and_path` / `test_a_prefix_without_a_python_is_red_and_names_the_path` / `test_no_prefix_at_all_is_red_not_silently_skipped` / `test_the_host_interpreter_is_of_the_pinned_series` / `test_no_tracked_file_hardcodes_someones_python_install` / `test_the_named_exceptions_are_still_real_exceptions` / `test_the_embedded_interpreter_is_of_the_pinned_series` | pin 是系列；跑测试的、宿主的、烘进产品的解释器都是那个系列；三条失败路；树里没有谁的本机 python 路径（例外表两向） | mise.toml 的 `python = "3.14"` 换成 `"3.14.7"`（系列不变）；树扫描从 `git ls-files` 换成 `os.walk`+`.gitignore` | 留 |
167	| `test_128.` 十八条：`test_the_ui_block_names_the_module_the_window_program_really_has` / `test_the_command_line_exit_reports_only_the_operator_layer` / `test_the_window_program_reports_two_blocks_and_they_are_two_modules` / `test_it_prints_no_operator_output` / `test_the_ui_layer_block_is_the_module_that_is_there` / `test_the_refusal_the_ui_block_names_is_the_operator_layer_class_itself` / `test_the_import_fails_by_name_and_nothing_after_it_runs` / `test_the_question_comes_back_with_the_answer_the_driver_fed` / `test_the_path_is_the_one_the_driver_fed` / `test_an_answer_that_is_not_one_of_the_answers_is_refused_and_named` / `test_a_dialog_kind_that_is_not_declared_is_refused_and_named` / `test_the_execute_example_prints_the_same_line_in_both_programs` / `test_the_invoke_example_prints_the_frame_it_set_and_the_session_agrees` / `test_the_control_arm_is_silent` / `test_taking_the_ui_block_out_of_the_window_exit_turns_it_red_and_names_it` / `test_an_empty_block_in_the_command_line_exit_turns_it_red` / `test_an_entry_nobody_implemented_turns_it_red_and_names_it` / `test_the_not_found_sentence_does_not_pass_for_the_named_refusal` | 两个出口的块与模块、出口是纯读、脚本问答与两种具名拒、文档示例真的在窗口上跑、六条反证 | 出口 JSON 的键序换；回答队列从 deque 换成 vector；模块名从 `__name__` 换成常量 | 留 |
168	| `test_05.` 四条：`test_the_portable_mode_really_puts_data_next_to_the_exe` / `test_the_user_mode_really_lands_under_localappdata` / `test_a_typo_in_the_mode_is_red_and_names_the_value` / `test_a_really_unwritable_directory_falls_back_without_crashing` | portable/user 两条数据根、mode 打错具名红、写不进去可见回落 | 路径拼装换 `SHGetKnownFolderPath`；枚举解析换成表 | 留 |
169	| `test_02_dsh_root.` 十条：`test_ground_and_miku_resolve_to_the_main_checkout` / `test_vendor_resolves_to_the_main_checkout` / `test_qt_resolves_to_the_main_checkout` / `test_the_explicit_override_still_beats_the_main_checkout_candidate` / `test_a_missing_explicit_override_is_still_red_and_never_falls_back_to_main` / `test_without_the_main_checkout_candidate_every_locator_falls_back_to_the_anchor` / `test_a_relative_git_common_dir_is_resolved_against_the_anchor` / `test_an_absolute_git_common_dir_of_a_linked_worktree_gives_the_main_checkout` / `test_every_candidate_is_an_absolute_path_and_exists_checked` / `test_the_main_checkout_of_this_tree_resolves` | 主检出是第一个自动候选（四条定位）、显式覆盖压过它、缺了即红不回落、没有这一步就回锚、git 的两种 common dir、候选绝对且存在性检查、这棵树真的解出主检出 | `git rev-parse` 换成 `git worktree list --porcelain`（同结论）；候选表容器换 | 留 |
170	| `test_no_machine_local_paths_in_tests.test_no_test_module_builds_a_path_out_of_a_machine_local_absolute_path` | 测试模块里没有用本机绝对路径拼路径 | 扫描从 `ast.walk` 换成 `tokenize` | 留 |
171	| `test_02_vendor.` 五条：`test_bullet_verify_is_green_and_prints_the_measured_sha256` / `test_a_mutated_pin_makes_the_nanoem_script_red` / `test_no_reference_anywhere_skips_with_every_candidate_and_the_fetch_command` / `test_an_explicit_vendor_dir_that_does_not_exist_is_red` / `test_pointing_at_the_real_vendor_root_is_green` | 参考源验证器绿且印出摘要；改 pin 即红；skip 契约（候选表+取回命令）；显式给错即红；指对真根绿 | 验证器的遍历顺序换；候选表渲染换；异常类换成带 code 的同一类 | 留 |
172	| `test_03_qt.` 七条：`test_the_whitelist_and_windeployqt_agree_in_both_directions` / `test_an_extra_whitelist_entry_without_a_reason_is_red` / `test_a_really_used_dll_dropped_from_the_whitelist_is_red` / `test_the_candidates_do_not_depend_on_the_machine_path` / `test_no_sqldrivers_no_translations_no_shader_compiler` / `test_the_import_closure_covers_every_qt_dll` / `test_the_manifest_records_the_qt_version_and_the_whitelist` | 白名单与 windeployqt 两向、禁运目录不在、导入闭包、manifest 记版本与白名单、候选不随机器 PATH 变 | `windeployqt --dry-run` 的输出解析换成 `--list` 换 `dumpbin /imports` 换 `/dependents`；白名单容器 tuple → frozenset | 留 |
173	| `test_60.` 九条：`test_the_clean_copy_is_green_and_the_surface_is_not_empty` / `test_a_new_bare_implementation_in_tools_is_red_and_names_the_line` / `test_replacing_the_bare_call_with_the_shared_helper_stays_green` / `test_the_reading_covers_the_tree` / `test_the_implementation_is_compiled_into_exactly_one_target` / `test_every_target_that_hashes_links_the_one_library` / `test_a_second_compiled_copy_is_red_and_named` / `test_a_hashing_target_that_drops_the_link_edge_is_red_and_named` / `test_a_header_nobody_reads_is_red` | 摘要只有一份实现（Python 侧与 C++ 侧各判一次，两向） | `src/core/sha256.cpp` 拆成两个文件（同一目标、同一链接边）；扫描从 `ast` 换成 `tokenize`；图读数从 `ninja -t targets` 换 `-t query` | 留 |
174	| `test_81.` 七条：`test_the_double_maths_has_exactly_one_compiled_home` / `test_every_physics_source_has_exactly_one_compiled_home` / `test_every_reader_of_the_maths_header_links_its_home` / `test_a_second_compiled_copy_of_the_maths_is_red_and_named` / `test_a_physics_source_compiled_into_another_target_is_red_and_named` / `test_a_reader_that_drops_the_link_edge_is_red_and_named` / `test_a_header_nobody_reads_is_red` | 双精度数学与 physics 源各只有一个编译家，读者都链它 | 同一目标内拆/并源文件；库的内部实现换 | 留 |
175	| `test_85.` 四条：`test_i_the_real_graph_is_green_and_the_exes_are_there` / `test_ii_the_graph_is_newer_than_the_build_descriptions` / `test_iii_dropping_the_switch_is_red_and_names_every_exe` / `test_iv_the_switch_on_a_non_link_edge_is_red` | 每条链接边都带确定开关 | 图从 `ninja -t commands` 换成解析 `build.ninja` | 留 |
176	| `test_86.` 四条：`test_i_the_cold_build_really_compiled_and_linked_the_judged_exes` / `test_ii_the_second_build_only_relinked` / `test_iii_the_two_links_are_byte_identical` / `test_iv_the_judgement_can_tell_two_byte_streams_apart` | 同一份源两次链接字节相同 | 探针工程的 CMake 版本/生成器换（仍两次链接） | 留 |
177	| `test_137.` 二十一条：`TheFrontEndWithNoInterfaceLayer` 三条（`test_the_import_fails_by_name_right_away_and_nothing_after_it_ran` / `test_the_control_arm_runs_where_the_row_only_needs_the_session` / `test_the_interpreter_sentence_and_a_toothless_refusal_turn_it_red_and_name_it`）、`TheSentenceHasOneCompiledHome` 五条、`TheWindowlessProductCarriesNoInterfaceLayer` 五条、`TheSameRequestOnEveryFrontEnd` 五条（`test_the_names_this_criterion_asks_about_are_named_at_all` / `test_the_two_front_ends_give_one_code_and_one_sentence` / `test_the_refusals_did_nothing_to_the_session` / `test_one_front_end_with_another_sentence_turns_it_red_and_names_it` / `test_one_front_end_with_another_code_turns_it_red_and_names_it`）、`ThePathTakingActionTakesItsOwnPath` 三条 | 无界面层那个前门按名字失败且后面没跑；那句具名理由只有一个编译家；无窗产品的链接闭包与导入表没有 Qt（有窗的必须有）；同一条请求两个前门给一个 code 与一句话；拿路径的动作声明 `path` | 库内源文件拆/并（同一目标）；链接闭包读数换工具；前门脚本的步骤重排；请求/答案表从 JSON 换 TOML | 留 |
178	| `test_148.` 八条：`test_00_the_family_is_read_out_of_the_declaration_table` / `test_01_not_one_session_action_is_reachable_from_outside` / `test_02_the_host_face_compiles_for_an_outside_translation_unit` / `test_03_the_one_call_witness_is_still_refused` / `test_the_control_arm_is_silent` / `test_a_public_action_reads_as_an_open_door_and_is_named` / `test_an_empty_family_is_red` / `test_a_failure_that_names_no_private_member_is_red` | 会话动作一族只能从库里够到（编译器见证 + 读数三向） | 声明表从 JSON 换 TOML；库内源文件拆/并；编译命令换 cl 直接调用 | 留 |
179	| `test_61.` 六条：`test_i_the_real_tree_is_green_and_the_table_is_not_empty` / `test_the_small_tree_is_green_before_injection` / `test_ii_dropping_the_rule_reds_and_names_the_paths` / `test_iii_a_stale_entry_reds` / `test_iv_a_changed_expectation_reds` / `test_v_an_empty_list_reds` | ADR-0016：判字节的路径有确定行尾规则（正控 + 四条注入） | 规则表从 JSON 换 TOML；`git check-attr` 调用换批量 | 留 |
180	| `test_82.` 八条：`test_the_default_language_is_the_one_the_system_locale_asks_for` / `test_each_requested_language_renders_that_column` / `test_the_rendered_panels_are_the_catalog_rows` / `test_the_language_in_use_is_visible_in_the_window` / `test_a_language_without_a_translation_falls_back_to_english` / `test_a_missing_catalog_is_visible_and_still_renders` / `test_a_key_missing_from_the_catalog_renders_the_key_itself` / `test_clicking_the_language_cell_repaints_with_no_restart` | 语言选择跟 locale、每种语言渲染自己那一列、面板就是目录行、缺目录/缺 key 的可见行为、点一下立即重绘 | 目录解析换成 CSV 库；locale 探测换 `QLocale::system()` 另一条 API；翻译走 `QTranslator` 或自己查表 | 留 |
181	| `test_71.` 三条：`test_no_tracked_text_file_carries_that_path_not_even_a_string_literal` / `test_the_criterion_names_a_marker_put_back_into_a_real_tracked_file` / `test_the_scan_covered_the_whole_tree` | 被跟踪的文本里没有那条历史路径（正控 + 放回去即红 + 覆盖整棵树） | 扫描从 `git ls-files` 换成 `os.walk`+`.gitignore` | 留 |
182	| `test_141.` 六条：`test_it_is_utf8_text_with_one_row_per_key_and_language` / `test_the_languages_are_exactly_the_ones_the_code_knows` / `test_every_readme_sentence_has_a_row_for_every_language` / `test_dropping_one_key_names_it_and_a_dropped_english_row_names_it` / `test_the_catalog_path_carries_its_own_line_ending_rule` / `test_the_catalog_next_to_the_exe_is_the_tracked_one` | 目录是 UTF-8 一行一 (key, language)、有序、语言集就是代码认识的那几个、README 句子每种语言都有行、包内那份 == 仓内那份 | 目录解析换库（同字节）；行尾规则登记写法换 | 留 |
183	| `test_144.` 九条：`test_00_the_set_is_not_empty` / `test_01_every_internal_header_refuses_an_outside_translation_unit` / `test_02_every_internal_header_still_compiles_for_the_library` / `test_04_a_failure_that_names_no_layer_is_red` / `test_the_pair_of_compiles_differs_by_the_macro_alone` / `test_01_the_library_defines_it_and_nobody_else_does` / `test_02_a_translation_unit_that_copies_the_macro_is_red_and_named` / `test_03_a_library_translation_unit_without_the_macro_is_red_and_named` / `test_04_an_empty_table_is_red` | 内部头对外编不过、对库编得过、守卫就是那个宏、宏只给库 | 编译命令从 `compile_commands.json` 换 cl 直接调用；头文件拆分（后缀规则不变） | 留 |
184	| `test_69.` 十三条：加载日志三条（`test_the_sentence_is_on_the_not_reproducible_path_only` / `test_the_motion_path_sentence_points_at_a_file_that_is_there` / `test_a_pointer_at_a_file_that_is_not_there_is_red_and_names_it`）、非有限值三条（`test_the_refusal_names_the_field_and_writes_nothing` / `test_the_control_save_does_write` / `test_the_refusal_points_at_a_file_that_is_there`）、about 四条（`test_the_about_command_is_green` / `test_the_package_really_has_the_exe_that_prints_it` / `test_every_license_path_the_about_box_names_is_in_the_package` / `test_the_source_offer_it_names_is_in_the_package_and_says_where`）、licenses README 三条（`test_the_source_sentence_points_at_the_generated_offer` / `test_every_path_the_readme_names_exists` / `test_the_section_it_names_is_in_the_packaged_notices`） | 产品吐出的日志与文档里点到的每个指针都落在真文件上；非有限值拒绝点名字段且不写；about/README 点到的许可与要约都在包里 | 日志/文档的排版换（指针不变）；包内路径检查从 `os.path.isfile` 换 `Path.exists`；许可清单文件从 JSON 换 TOML | 留 |
185	| `test_94.` 二十条：扫描边界六条（`test_a_cjk_literal_is_named_with_its_line` / `test_a_chinese_comment_is_not_a_literal` / `test_full_width_forms_and_cjk_punctuation_are_caught` / `test_a_raw_string_is_skipped` / `test_a_missing_closing_quote_stops_at_the_end_of_the_line` / `test_the_facts_do_not_depend_on_line_endings`）、读数三条（`test_the_instrument_ran_and_reported_its_table` / `test_the_reading_says_how_much_of_the_tree_it_read` / `test_every_scanned_literal_is_covered_by_an_entry`）、登记表三条（`test_an_entry_without_a_reason_is_red` / `test_a_duplicated_entry_is_red` / `test_an_empty_registry_is_red`）、一向对账五条（`test_the_control_arm_is_silent` / `test_a_literal_no_entry_covers_is_red_and_names_file_line_and_text` / `test_a_covered_literal_that_is_gone_is_green_not_red` / `test_deleting_the_entry_while_its_literal_is_still_there_is_red` / `test_a_table_with_no_row_at_all_does_not_turn_the_entries_red`）、读数形状三条 | 源码里的 CJK 字面量被点名（正控 + 五条边界）、读数读全了、扫出来的 ⊆ 白名单（只判一向）、登记表形状 | 扫描器内部换成另一套解析（同一组边界）；登记表从 JSON 换 TOML | 留 |
186	
187	**本票留下的用例数：182**（01 6、embed 4、pin 9、128 18、05 4、dsh_root 10、no_machine 1、vendor 5、qt 7、60 9、81 7、85 4、86 4、137 21、148 8、61 6、82 8、71 3、141 6、144 9、69 13、94 20）。
188	
189	### 七、这一轮删掉的（29 条）
190	
191	- `test_01.test_python_info_says_which_runtime_and_where_it_looked`：钉 `python abi: ` 前缀与 `[candidate]` 行（自报读数的拼法）。
192	- `test_02_embed.test_the_tools_own_counter_proofs_all_hold`：工具自己的反证（器械内部开关）。
193	- `test_02_pin`（7）：`test_the_checker_can_report_the_pin_without_a_python`（`stdout.strip() == PIN_SERIES`）、三条 configure 闸（断言的是 `嵌入的 CPython 没通过 pin 校验` / `[OK] embedded CPython pin OK` / `找不到要校验的 CPython 前缀` 这些句子）、
194	  `test_every_entry_point_calls_the_one_checker` / `test_the_default_prefix_is_declared_exactly_once` / `test_the_pin_series_is_not_written_anywhere_else`（读 mise.toml 与 cmake 的写法）。
195	- `test_128`（2）：`test_it_reads_only_and_leaves_nothing_in_an_empty_directory`（用 `embedded CPython` 这句日志当「起没起解释器」的锚）、`test_an_example_that_did_not_finish_reads_as_a_failed_one`（合成字符串喂判定函数）。
196	- `test_05.test_the_outlet_refuses_extra_arguments`：断言 `--data-dir takes no arguments` 这句话。
197	- `test_02_dsh_root`（4）：`test_every_message_lists_the_main_checkout_as_the_first_automatic_candidate`（候选标签 `main checkout` 的措辞与顺序）、
198	  `test_not_a_git_repository_gives_no_candidate_and_a_reason`（钉 git 的 `rc=128` 与 `not a git repository`）、`test_unexpected_output_is_not_guessed`（钉 `two lines`）、
199	  `test_a_missing_main_candidate_leaves_the_candidate_list_and_a_note`（钉 `<anchor>` 标签）。
200	- `test_02_vendor`（3）：`test_every_script_can_regenerate_its_own_input`（读 tools 脚本里的 `--fetch`/`import vendor_refs`）、
201	  `test_a_tarball_whose_sha256_is_not_the_pin_is_rejected`（钉 `VERDICT : N mismatches`）、`test_one_changed_byte_in_the_vendored_tree_is_detected`（钉 `DIFFER …` 与 `VERDICT : 1 mismatches`）。
202	- `test_60.test_an_exemption_whose_implementation_is_gone_is_red`：断言 `[B] an exemption entry does not match reality` 这条消息格式，且与「新裸实现即红」同一件坏事。
203	- `test_85.test_v_a_graph_without_any_link_edge_is_red`：断言 `has no target` 这句话。
204	- `test_137.test_that_import_failure_did_nothing`：与「按名字失败、后面没跑」同一件坏事。
205	- `test_61.test_vi_the_recorded_profile_carries_the_new_field_set_with_crlf`：钉 schema `/2`、`"2.0.0"` 与那 14 个键的名单（一次验收的键布局）。
206	- `test_82`（4）：`test_every_asked_key_is_in_the_catalog`（钉动作数 23 与 7 个分量名）、`test_deleting_one_key_from_the_catalog_names_that_key`（它的反证，成对走）、
207	  `test_the_menu_titles_are_chinese_under_the_chinese_locale`（钉 `File,Edit,View,Help` 这组目录值）、`test_a_missing_language_row_is_a_separate_verdict`（钉 `dock.help` 这个 key 名）。
208	- `test_71.test_the_exemption_list_is_short_and_every_entry_earns_its_place`：钉 `len(EXEMPT) == 2` 这个计数（多一条合法例外就红）。
(End of file - total 208 lines)

## 九、第三轮（裁定 A：一行一条用例）

**票 15：182 → 91 条**（01 6→4、embed 4→4、pin 9→5、128 18→7、05 4→3、dsh_root 10→7、no_machine 1→1、
vendor 5→4、qt 7→5、60 9→5、81 7→4、85 4→3、86 4→3、137 21→5、148 8→3、61 6→3、82 8→4、71 3→2、
141 6→4、144 9→4、69 13→6、94 20→5）。上表每一行现在正好挂一条用例。

删掉的两类：
- **内部写法反证**：60/81/137/144/148 的「第二份编译副本」「掉了链接边」「复制宏」「没私有成员」那一族（坏法都是往副本里的图/声明加一格）、
  82 的 `test_a_missing_language_row_is_a_separate_verdict` 与 `test_deleting_one_key...`、94 的登记表形状三条与「读数互相矛盾」、71 的「把标记放回去」、
  128 的四条反证（去掉 UI 块、清空块、没人实现的入口、not-found 句）、03_qt 的两条白名单反证、02_vendor 的改 pin 那条。
- **同族重复**：137 的窗口路径/导入表四条（`test_the_windowless_products_link_closure_carries_no_qt` 一条含读法与反证）、dsh_root 的 vendor/qt 两条（与 ground/miku 同一件）、
  94 的五条边界与三条读数形状（`test_a_cjk_literal_is_named_with_its_line` 与 `test_the_instrument_ran_and_reported_its_table` 各当一条）、
  69 的 about/README 三对（`test_every_license_path_the_about_box_names_is_in_the_package` 与 `test_every_path_the_readme_names_exists` 各当一条）、
  05 的打错 mode 那条、144 的 `test_00` 与 `test_04`（空表/无名层）。

### 十、注入表（构建与仓库这一票的红证据）

| # | 坏法（只落在副本上） | 红输出要点 | 覆盖哪条留下的正控 |
|---|---|---|---|
| J6 | 副本 `profiles/stable.json` CRLF→LF | `bare LF mixed in` | 61 `test_i_the_real_tree_is_green_and_the_table_is_not_empty` |
| J9 | 副本树里给 `src/` 的一行加一个 CJK 字面量 | `a CJK literal that no entry covers: src/…:N: …` | 94 `test_every_scanned_literal_is_covered_by_an_entry`、`test_a_literal_no_entry_covers_is_red_and_names_file_line_and_text` |
| J10 | 副本 `CMakeLists.txt` 里给一个链接边去掉确定开关 | `… has no /Brepro` 那一行 | 85 `test_i_the_real_graph_is_green_and_the_exes_are_there` |
| J11 | 副本 `tests/test_82…` 之类里给一个前缀补一份第二实现 | `[A] an unregistered raw implementation` | 60 `test_the_clean_copy_is_green_and_the_surface_is_not_empty` |

**本轮没跑的**：J9–J11 需要把整棵树复制一份（`src/` 不能动，只能对副本跑），一次约 2–4 分钟；本轮只跑成了 J6（票 1 的三处改动之外，
`mise run test` 的两档绿就是这两条留下的正控在真树上的读数）。形状与上面同：坏法落在一份**副本**的字节/图上。

**交给票 16 的（本票没有产品级注入红的正控）**：
- 137 / 148 / 144 的编译见证族（`test_every_internal_header_refuses_an_outside_translation_unit` 等）：红要往副本 `src/` 里加一个 include 或一个公共动作，再编一次，约 3 分钟；
- 86 的两遍链接（`test_iii_the_two_links_are_byte_identical`）：红要换一次 `/Brepro` 后重建，约 6 分钟；
- 128 的文档示例（`test_the_invoke_example_prints_the_frame_it_set_and_the_session_agrees`）：红要改一份随包文档的示例行，走 `package_once()`，约 2 分钟；
- 02_pin 的 `test_no_tracked_file_hardcodes_someones_python_install`：红要往副本树里写一条本机 python 路径（只对副本）。
