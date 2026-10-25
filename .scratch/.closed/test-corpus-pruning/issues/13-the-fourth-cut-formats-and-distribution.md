1	1	1	# 13: 第四刀·格式与分发
2	2	2	
3	3	3	**What to build:** 导出与烘焙产物、原子产物、便携包与它的打包验收这一域。包里的事实（清单、sha256、白名单两向对账）留下；"这份文本怎么写"已经归 04，与 04 重复的在这里删掉，不要在两处判同一句话。
4	4	4	
5	5	5	**Blocked by:** 03, 04, 05, 06.
6	6	6	
7	7	7	**Status:** ready-for-agent
8	8	8	
9	9	9	- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
10	10	10	- [ ] 同一件坏事只留一条；与 04 重合的文本判据在此不再出现（同一句话只判一处）
11	11	11	- [ ] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
12	12	12	- [ ] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
13	13	13	- [ ] 削过的模块各留一行 docstring；整份删的不留
14	14	14	- [ ] 快档（或这一域的窄跑）绿，贴一次读数路径
15	15	(End of file - total 14 lines)
16	16	
17	17	## Comments
18	18	
19	19	落账：分支 `pr/prune-d4`（基于 main `c5bf468e`），本票一个提交。快档全量 `mise run test --tier fast --no-build -j 3` 绿：
20	20	`build/test-results/20261023T143500Z-fast-j3.txt`（head `c5bf468e`，dirty=yes（本票未提交的树），verdict `green`，
21	21	`counts: cases=2969 passed=2969 failed=0 errored=0 skipped=0 unknown=0`）。全量档窄跑（本票那 6 个全量档专属模块
22	22	加上随票 15 一起动的三个）`--tier full --no-build -j 3` 绿：`build/test-results/20261023T142352Z-pattern-j3.txt`
23	23	（`counts: cases=133 passed=133`）。
24	24	
25	25	### 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下的条数）
26	26	
27	27	| 模块 | 事实（每一条都是「哪个坏法会让它红」） | 今天 | 留下 |
28	28	|---|---|---|---|
29	29	| `test_06_bake` | ①bake 写出一份 VMD 与一份可核的清单（digest/字节数对得上盘）②密集物理键 + 稀疏 FK 键的键数形状 ③曲线是真 Bezier 不是默认块 ④第 0 帧 IK-off 键替换源 IK 轨 ⑤付与子拿到逆变换后的 local ⑥烘焙产物回放回同一批世界矩阵 ⑦physics profile 改变产物 ⑧内置默认 == 命名 stable 那份（数值等价，且清单记来源）⑨真资产回放对得上 ⑩交接的 profile 摘要被记账、摘要不符即拒 | 14 | 11 |
30	30	| `test_07_abc` | ①abc_selftest 写出 Ogawa 归档 + expected.json ②expected.json 与 ABC 参数一致（帧、面、闭合网格、绕向）③坐标规则 (x,y,-z) ④写不进去要红且不留半成品 ⑤缺参数拒 ⑥真模型静止姿势导出 | 7 | 6 |
31	31	| `test_07_export_abc` | ①ABC + 清单写出且记账对得上 ②面索引原样传过（绕向）③物理改变导出顶点 ④dump_bones 与导出对得上 ⑤静止姿势在夹具上精确（BDEF 权重和为 1）⑥帧范围参数驱动时间线 ⑦参数拒绝（end<start、缺必填、未知 profile 不许静默回落）⑧真模型静止/多帧导出 | 12 | 11 |
32	32	| `test_08_manifest` | ①写出的清单有 plan 6.1 那几格、digest 与字节数对得上、正斜杠、无时刻 ②读清单的 JSON 出口是一份文档且 ok/warning_count 对 ③sha256 与 stdlib 在块边界上一致 ④干净清单 verify 绿 ⑤字节被改 verify 红且点名文件 + 两个摘要 ⑥不是这个 schema 的清单被拒并点名两个版本 ⑦缺字段的清单被拒并点名字段 ⑧失败时 JSON 出口仍是一份文档（entries_failed / problems[0].entry）⑨report 模式参数校验 ⑩确定性：整条管线两遍逐字节相同（含四个 checker 反证）⑪stamp 只差那一格 ⑫写模式参数校验 ⑬清单旁的副本优先于 cwd（带诱饵）⑭cwd 回落 | 29 | 20 |
33	33	| `test_08_e2e` | ①compose 出的清单带全部节 ②输入输出覆盖整条管线（role 不多不少）③physics 节点名那次跑用的 profile ④算子表列两个上游算子 ⑤每条路径相对清单位置 ⑥从别的 cwd verify 绿 ⑦上游不可复算就拒（stale sha / 缺文件）⑧驱动脚本报一场绿的端到端跑 | 14 | 9 |
34	34	| `test_63_export_baked_vmd` | ①GUI 动作导出的字节 == CLI 的字节（源文件不动、只有产物落地、无 .part 断言都在同一条里）②结果点名 run_operator(bake) 与参数 ③交给算子的运动 == 会话运动逐字节 ④状态栏报产物路径与字节数 ⑤菜单项走同一条命令（注入答案）⑥项目文件那条路解析出模型并仍走算子入口 ⑦拒绝面（没有会话、写不进去、对话框队列拒绝）不许留半成品 ⑧读回只有一份实现、一次读、缺文件具名 ⑨帮助渲染的即是入口声明的参数集、未声明参数拒 ⑩真资产探针（模型名、骨数、长度） | 33 | 18 |
35	35	| `test_68_export_progress` | ①进度是真实的帧序列、控件真的跟着走 ②带进度的产物 == CLI 产物 ③事件循环真的转了（夹具 + 长真资产）④取消决定写在界面与结果里、进度停在落点 ⑤已存在的目标文件不动、无半成品 ⑥一次取消只花一条命令、不留半个 undo 点 ⑦取消后再导出得到从未取消的字节 ⑧回调抛异常不冻住窗口且被具名 ⑨进度不是命令（出口只写一条账）⑩两条「判据能红」的读法（取消/尾段）⑪五种 doctored 读数收成两种 | 33 | 20 |
36	36	| `test_70_atomic_bake_products` | ①观察三段判决与 tally（unreadable 不算半成品）②产物长时间读不回来要红（两种阈值）③读回只有一次 ④出口自报每条进度与那一次 rename（有缝/无缝两臂）⑤账本：健康为空、摘要不是这一跑的、一次也没看过 ⑥参考 bake 绿且清单带盘上摘要 ⑦别人按住产物时不读回 ⑧算子失败不带问题文本即具名缺陷 ⑨两个进程同一相对目标不共用 scratch ⑩轮询从没看见完整但非最终状态 | 23 | 17 |
37	37	| `test_06_portable_package` | ①整棵树一遍判定绿 ②zip 只有一个顶层目录且名字对 ③三处版本号相同 ④两个入口在根、EXE_MAP 一份映射 ⑤CLI 不链 Qt ⑥产物被 gitignore ⑦清单里没有时刻、记 commit、zip mtime 固定 ⑧生成期字段在包外且记 zip 摘要 ⑨打包器拒绝坏树、不留 zip ⑩许可全声明 + PSF 原文同一份 ⑪抽掉一个组件要红 ⑫字节可复现（两遍同字节 / mtime 不影响 / 一个字节翻转改摘要与判定）⑬解出来的树与清单逐文件对账 ⑭净化环境真的是净化的 ⑮无窗宿主真的能跑 ⑯只拿外部输入跑一次真 bake ⑰这一跑没读仓库 ⑱GUI 真的渲染出图 ⑲四个反证（缺 dll / 烘焙绝对路径回来 / python dll 改名 / 运行时系列）⑳堵住数据根让宿主那条红 ㉑一条脚本臂不可能绿的读数 | 37 | 27 |
38	38	| `test_15_packaged_acceptance_extended` | ①净化环境没有 Qt/Python 且那问题不空（放 Qt 上 PATH 会翻）②port 那一族在副本上跑、包不动 ③新入口名下窗口路径绿且点名入口与旧拼法 ④那条准则仍判状态与上传摘要 ⑤旧拼法被包内二进制拒（rc=2）⑥包内目录与仓库逐字节相同 ⑦每种语言渲染目录文本不是 key ⑧干净屋里控制端口默认开、答一个请求、协议号 ⑨偏好关掉就不监听且可见 ⑩三处报同一个端口 ⑪反证：删目录/清空目录/换 GUI 为 CLI/偏好说 off ⑫shim：净化环境、到达那个窗口并点名 pid、驱动会话状态、截图字节按摘要、上传批摘要、索引不靠窗口、错数据根具名 ⑬前门不是可选的（缺 mcp 目录红、shim 依赖 PATH 解释器红） | 30 | 24 |
39	39	| `test_93_control_port_notices_in_the_package` | ①每种语言 README 带着不多不少的通知 ②包里那些通知就是包里目录自己声明的那几条（两向）③抽掉一条要红并点名 | 3 | 3 |
40	40	| `test_182_the_internal_operator_list_ships` | ①内部文档那一半 == 出口那一半（两向）②可见/内部算子各不进对方文档（两向）③两份文档的逐算子节是同一段渲染 ④新增内部算子自己多一节而散文一个字节不动 ⑤缺读数格即拒、不渲染 ⑥默认程序就是 build 下那个窗口程序 ⑦那条命令渲染出的就是包内准则比的那份字节 ⑧替身程序带自己的节 ⑨程序不在/跑不起来具名拒且不打印 ⑩包内副本就是渲染出来的那份字节（改一个字节即红） | 18 | 14 |
41	41	
42	42	本票合计 253 → 180（−73）。整份删的模块：无。
43	43	
44	44	### 二、同一件坏事只留一条（本票收拢的组）
45	45	
46	46	- 确定性：`check_determinism` 那一趟真实管线（`test_08_manifest.DeterminismCheckerTest`，正控 + 三条反证）留下；
47	47	  删掉 `test_06_bake` / `test_07_abc` / `test_07_export_abc` / `test_08_e2e` / `test_08_manifest` 里各自的第二次判决
48	48	  （写两遍逐字节相同、带 stamp 跑两遍、两个 compose、两次烘焙同一清单）。
49	49	- 逐字节相同的入口：`test_63` 原来四个入口（CLI / GUI 动作 / 项目文件 / 真资产）各判一遍，留 GUI 对 CLI 那一条
50	50	  （它已经断言源文件不动、只有产物落地、无 .part）；「两个 GUI 入口互相比」是推论。
51	51	- 拒绝面：`test_63` 八条收成三条（没有会话、写不进去、对话框队列拒绝），其余五条是同一件事的第二个前提；
52	52	  `test_06_bake` 的五条参数错误（钉五句话）与 `test_07_export_abc` 的拒绝重复，整条删。
53	53	- 清单校验：`test_08_manifest` 的四条 schema 拒绝收成两条（版本不符、缺字段）；三条「manifest 与盘不符」收成两条
54	54	  （字节改了、文件不在），「大小不符」与「python 写的清单缺文件」是它们的第二次判决。
55	55	- 包内副本：`test_182` 的四条包内副本反证（改字节 / 翻读数格 / 混可见小节 / 整份不在）收成「改一个字节」一条
56	56	  （包内副本就是渲染出来的字节，字节判据覆盖另三种）。
57	57	- 随包文本：`test_06_portable_package` 的 README 五个 needle（票 04 点名）与它的 proof_7、Qt 源码要约的四个词
58	58	  一并删——「这份文本怎么写」归 04；包里那份文件在不在由许可清单与 manifest 记账判。
59	59	- 窗口路径：`test_06_portable_package` 那三条与 `test_15` 的同一条准则重复，留 `test_15`（带自己的正控与反证）。
60	60	- 自检输出：`test_06_portable_package` 的 `--version/--python-info/--data-dir` 三截，后两截分别由
61	61	  `test_01_python_home` 与 `test_05_portable_data` 判，整条删。
62	62	- `test_08_manifest` 的 `test_summary_text_reports_the_key_numbers`（逐句钉住文本输出）删，JSON 出口那一格留下。
63	63	
64	64	### 三、注入表（事实 → 坏法 → 红的原始输出 → 覆盖的用例）
65	65	
66	66	外部注入（坏法只落在副本上，跑完从副本还原）：
67	67	
68	68	| # | 事实 | 注入 | 红的原始输出要点 | 覆盖 |
69	69	|---|---|---|---|---|
70	70	| R1 | 包里的事实：清单逐文件对账 / 必需文件在 | 把 `build/test-tmp/portable/stage` 复制到 `.dsh/inj/stage`，删掉 `platforms/qwindows.dll`，用 `MMDM_TEST_PACKAGE_STAGE` 喂给同一个模块 | 判什么：check_tree 的必需文件；期望 rc=0，实际 rc=2；`[FAIL] the manifest lists platforms/qwindows.dll and the package does not have it` | `test_06_portable_package.TheManifestAndLayoutTest.test_the_whole_judgement_is_green`（同一族还有 `test_the_extracted_tree_matches_the_manifest_file_by_file` 与 `test_03_qt_whitelist` 的白名单必需项） |
71	71	| R2 | 解出来的树与清单逐文件对账 | 同一份副本里把 `Qt6Core.dll` 第 2048 个字节翻转 | 判什么：盘上 sha256 vs 清单记账；期望 `22c113a5…`，实际 `3b4a5cee…`，路径 `Qt6Core.dll` | `test_06_portable_package.TheZipIsByteReproducibleTest.test_the_extracted_tree_matches_the_manifest_file_by_file` |
72	72	| R3 | 包内目录就是仓库那一份字节 | 同一份副本删掉 `i18n/catalog.tsv` | 判什么：包内有那份目录文件；实际 `AssertionError: the package has no i18n/catalog.tsv` | `test_15_packaged_acceptance_extended.ThePackagedCatalogDrivesTheWindowTest.test_the_catalog_is_in_the_package_byte_for_byte` |
73	73	| R4 | 包里那些通知就是目录声明的那几条 | 同一份副本从 `README.txt` 抽掉 `no-authentication` 那一行 | 判什么：两向对账；期望 `[]`，实际 `['the notices in the en README: declared over there but missing here: [\'no-authentication\']']` | `test_93_control_port_notices_in_the_package` 的两条正控 |
74	74	
75	75	模块自带的注入（坏法由用例自己写在副本上；留下这一条 = 它的红路径仍在，绿的那一趟就是它真的看见过那次红）：
76	76	
77	77	| 事实 | 用例内的注入 | 它断言的红 |
78	78	|---|---|---|
79	79	| 06_bake ①⑤⑩ | `HandedOverProfileDigestTest` 用一份改了 gravity 的 profile 副本 + 错摘要 | rc≠0，文本点名 profile 路径与两个摘要，产物目录为空 |
80	80	| 06_bake ⑥⑨ | `--ground-truth` 与 dump_bones 回放比世界矩阵（真资产 0..120 帧） | 最坏偏差 > 容差即红，红里点名帧与骨 |
81	81	| 07_abc ④⑤ | 写不进去的目录、缺 `--expected-file` | rc≠0 / `[FAIL]` / 不留归档 / 文本点名参数 |
82	82	| 07_export_abc ⑦ | end<start、缺参数、未知 profile 路径 | rc≠0（缺参数是 rc=2）且点名参数/路径、不留 ABC |
83	83	| 08_manifest ②⑤⑥⑦⑧⑨⑫⑬⑭ | 改产物一个字节、删字段、改 schema、写非 JSON、带诱饵的 cwd、写模式 end<start | 每一条都断言 rc≠0 / entries_failed=1 / problems[0].entry，并点名文件与两个摘要 |
84	84	| 08_manifest ⑩⑪ | 把 stamp 豁免关掉、用一条真不确定的命令、只在一次跑里出现的文件 | checker rc≠0 并点名 manifest.json / stamp.txt / run1 only |
85	85	| 08_e2e ⑦ | 上游清单里写一个不存在的 sha、删掉一个上游文件 | compose rc=1 且不留半份清单 |
86	86	| 63 ⑦⑧⑨ | 没有会话、写不进去、对话框队列拒绝、缺文件的产品回读 | ok=0 / status=refused / rc≠0，点名路径，无 .part |
87	87	| 68 ④⑤⑥⑦⑧ | 在第 N 个进度事件后取消、已存在目标文件、回调抛异常 | 进度停在落点、目标文件 sha 不变、无半成品、异常被具名且产物仍等于 CLI |
88	88	| 68 ⑩ | 两条 doctored 读法（没有取消仍绿 / 假取消仍绿）、尾段结论回落到帧号 | 判据红并点名「ok=1 / left a product behind / NOT discarded / does not name」 |
89	89	| 70 ①②③⑤⑥⑦⑧⑨⑩ | 观察序列与 tally、长时间读不回来、按住的产物、没有 commit 事件的账本、摘要不是这一跑的、两个进程同一相对目标 | 每条断言具体的 excuse / 问题行（产物长时间读不回来 / 摘要不是这一跑的 / 没看过产物 / 共用 scratch） |
90	90	| 15 ①③⑤⑧⑨⑪⑫⑬ | 放 Qt 上 PATH、旧拼法、偏好说 off、删目录、清空目录、换 GUI 为 CLI、错数据根、缺 mcp 目录、shim 依赖 PATH | 每条断言 rc=2 或那条准则的红行与它点名的那个名字 |
91	91	| 182 ①②③④⑤⑩ | 删一节、把可见算子混进来、改散文里的名字/数字、缺读数格、包内副本改一个字节 | 每条断言 problems 非空且点名 operator-missing / other-half-section / API_DOC_READING_KEY / not the same bytes |
92	92	
93	93	### 四、削过的模块的 docstring 行（git diff 片段）
94	94	
95	95	```
96	96	+"""削过（票 13）：原来这里还判「同一输入跑两遍逐字节相同」与「五条参数错误各回哪句话」。前者与 test_08_manifest 里
97	97	+两个 run 各跑一遍真实管线的确定性是同一件坏事（判一次就够）；后者既钉措辞又与 test_07_export_abc 的参数拒绝重复。…"""
98	98	（test_06_bake.py）
99	99	+票 13：删了「同一输入跑两遍逐字节相同」那一条——它与 test_08_manifest 里两个 run 各跑一遍真实管线（含 abc_selftest）
100	100	+的确定性判据是同一件坏事，判一次就够。…（test_07_abc.py / test_07_export_abc.py）
101	101	+票 13：删了 9 条。…（test_08_manifest.py）
102	102	+票 13：删了 5 条。…（test_08_e2e.py）
103	103	+票 13：删了 15 条。…（test_63_export_baked_vmd.py）
104	104	+"""削过（票 13）：原来这里还判长真资产那一族的五条…（test_68_export_progress.py）
105	105	+"""削过（票 13）：原来这里还判「每种观察落进三种判决」…（test_70_atomic_bake_products.py）
106	106	+"""削过（票 13）：原来这里还判随包文本怎么写…（test_06_portable_package.py）
107	107	+票 13：删了 6 条。…（test_15_packaged_acceptance_extended.py）
108	108	+票 13：删了 4 条。…（test_182_the_internal_operator_list_ships.py）
109	109	```
110	110	
111	111	### 五、判不准
112	112	
113	113	1. **纯正控的用例没有独立的红路径可注入**：`test_06_bake.test_writes_vmd_and_manifest_is_verifiable`、
114	114	   `test_08_manifest.test_written_manifest_round_trips_with_plan_6_1_fields` / `test_summary_json_is_one_document_on_stdout`、
115	115	   `test_06_portable_package` 的布局那几条只判「产品正常时的读数」。它们的坏法只能由产品代码注入（本批不许改产品），
116	116	   所以我把它们的红路径记在同一族里真正会注入的那一条上（第三节第二张表）。我试过两条外部注入（把夹具 VMD 末 4 字节
117	117	   清零、把签名首字节改掉），两条都没让对应用例红——夹具那份运动只按长度读，这两处改动产品根本不看。这既是
118	118	   「这两条判不了那个坏法」的实测，也是它们不必再立第二条的理由。
119	119	2. **`test_70` 的 `TwoProcessesOneRelativeTargetTest` 三条保留了，但它们判的是同一场并发的三个读数**
120	120	   （两个进程都成功 / 不共用 scratch / 轮询没看见非最终状态）。我没有把前两条并掉，因为第二条的「同一相对目标」
121	121	   前提断言在并掉之后没有落点；这里可能是下一刀还能收的地方。
122	122	3. **`test_68` 删掉的长真资产三条**（进度覆盖整段、真产物落地、又一次「进度不是命令」）与夹具那几条是同一件坏事，
123	123	   但长真资产那一跑本身是这一族里最贵也最独特的一条——我留下的是「长跑下事件循环真的转了」。若有人判「长跑
124	124	   的进度覆盖必须逐帧判」，那三条得重新立。
125	125	4. **`test_15` 的 shim 那一族**（`TheAgentDrivesThatWindowThroughTheShimTest`，7 条）判的是包内 MCP 前门，
126	126	   与票 12（算子/端口/mcp）的域相邻。按「同一模块编号小的票拥有它」它归本票，我没有删到只留一条，因为
127	127	   每一条读的是不同的格子（环境、pid、会话状态、截图摘要、上传批摘要、索引、错数据根）。若 12 已经判了
128	128	   同一批格子，这里还能再收。
129	(End of file - total 128 lines)
130	
131	## 六、误咬表（第二轮：每条留下的用例一行合法改动）
132	
133	口径：第三列给的是**一处具体的、合法的产品改动**（改一处写法 / 实现 / 布局），它仍绿。给不出这样一处改动的用例已删；
134	判措辞、顺序、计数、内部键布局、今天实现细节的也直接删（删掉的清单在第七节）。本票留下的用例 133 条，全部在下表。
135	
136	| 用例（含同族的正控/反证） | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
137	|---|---|---|---|
138	| `test_06_bake.TestBakeOutputs.test_writes_vmd_and_manifest_is_verifiable` | 产物 VMD + 可核清单（digest/字节数对得上盘）+ `report --verify` 绿 | 清单写出器里 JSON 的键序从固定顺序换成 map 遍历（格子名不变） | 留 |
139	| `test_dense_physics_and_sparse_fk_key_counts` | 物理烘的骨逐帧出键、无 IK 的 FK 骨保留源稀疏键 | 骨的遍历从 vector 换成 unordered_map（每根骨的帧号集合不变） | 留 |
140	| `test_curves_are_real_bezier_not_a_constant_default_block` | 密集骨的插值随轨迹变、稀疏键保留读到的曲线 | 曲线块的重建改成先算四通道再拼那 64 字节 | 留 |
141	| `test_frame0_ik_off_key_replaces_the_source_ik_tracks` | 第 0 帧一条 IK-off 键替换源 IK 轨 | IK 段写出从逐字段写改成一次 memcpy | 留 |
142	| `test_append_children_get_the_inverse_transformed_local` | 付与子拿到逆变换后的 local（最终 local 远离单位） | 逆矩阵从转置换成 cofactor（数值等价） | 留 |
143	| `test_baked_vmd_replays_into_the_same_world_matrices` + `RealAssetReplayFidelityTest.test_the_product_replays_into_the_same_world_matrices` | 烘出的 VMD 回放回同一批世界矩阵（夹具与真资产） | 写出四元数前的归一化换成另一条等价路径（容差按实测量级） | 留 |
144	| `test_builtin_default_matches_the_named_stable_profile` | 内置默认与 `profiles/stable.json` 数值等价、清单记来源 | `stable.json` 重新排版（空格/键序），或内置默认从常量换成结构体字面量 | 留 |
145	| `HandedOverProfileDigestTest.test_the_manifest_records_the_bytes_of_the_profile_that_was_read` + `test_a_digest_that_does_not_match_is_refused_by_name` | 交接 profile 的摘要被记账；摘要不符具名拒、不留产物 | 摘要计算换成一次流式读（同一批字节） | 留 |
146	| `test_07_abc.test_selftest_writes_ogawa_archive_and_expected_json` | 归档 + expected.json 写出、Ogawa 魔数/版本、schema | 归档写出从 fwrite 逐块换成一次 buffer 写 | 留 |
147	| `test_expected_json_matches_abc_parameters` | expected.json 与 ABC 参数自一致（帧、面、闭合、绕向同序） | 顶点枚举顺序整批换一种（面索引与顶点表同步重排） | 留 |
148	| `test_coordinate_rule_is_x_y_minus_z_then_blender_x_negz_y` | 坐标规则 | 变换从逐分量写换成一次矩阵乘 | 留 |
149	| `test_unwritable_output_fails_loudly` | 写不进去 rc≠0、`[FAIL]`、不留半成品 | 失败从抛异常改成返回错误码（同 rc、同标记） | 留 |
150	| `test_missing_required_parameter_fails` | 缺参数 rc≠0 且点名该参数 | usage 行重排/换措辞（仍含 `--expected-file`） | 留 |
151	| `RealModelRestPoseTest.test_model_rest_pose_abc_and_expected_json` | 真模型静止姿势导出 | 蒙皮公式换成等价写法 | 留 |
152	| `test_07_export_abc.test_abc_and_manifest_are_written` | ABC + 清单记账 | 清单键序/写出路径改（格子名不变） | 留 |
153	| `test_face_indices_are_passed_through_unchanged` | 面索引原样（绕向） | 面表从 `vector<uint32>` 换成指针视图 | 留 |
154	| `test_physics_changes_the_exported_vertices` | 物理进入导出顶点（前后帧差与上下界） | 积分改写成等价的累加顺序（同一公式、不同求值序） | 留 |
155	| `test_dump_bones_vertices_agree_with_the_export` | 两个产物一致 | 两者共用同一个蒙皮实现 | 留 |
156	| `test_rest_pose_vertices_are_exact_on_the_fixture` | BDEF 权重和为 1、静止姿势逐位 | 蒙皮改成先归一化再乘（同值） | 留 |
157	| `test_frame_range_flags_drive_the_timeline` | 帧范围驱动时间线 | 参数解析换成表驱动 | 留 |
158	| `test_end_before_start_fails` + `test_missing_required_parameters` + `test_unknown_profile_path_fails_instead_of_silently_using_the_builtin` | 三种非法调用 rc≠0（缺参数 rc=2）且点名、不留产物 | 参数校验从手写 if 换成声明表校验（同 rc、同参数名） | 留 |
159	| `RealModelExportAbcTest.test_rest_pose_export_matches_the_raw_asset_vertices` + `test_animated_multi_frame_export` | 真资产静止/多帧导出 | 蒙皮/写出换等价实现 | 留 |
160	| `test_08_manifest.test_summary_json_is_one_document_on_stdout` | 读清单的 JSON 出口一份文档、格子对 | JSON 序列化换成另一个库（同格子） | 留 |
161	| `test_sha256_matches_python_across_padding_and_chunk_boundaries` | 产品 sha256 == stdlib | 产品侧改流式读、块大小 64KiB ↔ 1MiB | 留 |
162	| `test_verify_passes_for_a_fresh_manifest` | 干净清单 verify 绿 | verify 改成并行遍历条目 | 留 |
163	| `test_changed_output_byte_fails_and_names_file_expected_and_actual` | 字节被改 rc≠0 且点名文件与两个摘要 | 报错从 printf 换成 std::format（同三个值） | 留 |
164	| `test_missing_required_field_fails_with_the_field_name` + `test_bad_schema_version_fails_with_a_clear_message` | 不合 schema 的清单被拒并点名（字段 / 两个版本） | 校验从手写 if 换成 schema 表驱动 | 留 |
165	| `test_json_format_failure_still_prints_one_json_document` | 失败时 JSON 出口仍是一份文档 | 换序列化库 | 留 |
166	| `test_report_needs_exactly_one_mode` | 模式二选一 | 参数解析换成表驱动 | 留 |
167	| `test_stamp_only_differs_in_the_stamp_field` | stamp 是唯一允许的差异 | stamp 的时钟从 system_clock 换成 utc_clock（同格式） | 留 |
168	| `test_write_mode_rejects_inconsistent_timeline` | 写模式时间线自相矛盾即拒 | 校验改成表驱动 | 留 |
169	| `test_verify_prefers_the_file_next_to_the_manifest` + `test_cwd_is_still_used_as_a_fallback` | 路径解析优先级（旁路优先、cwd 回落） | 候选表的顺序实现从 vector 换成 stack（同顺序） | 留 |
170	| `test_real_pipeline_is_deterministic` | 整条管线两遍逐字节 | 工具里的文件遍历换成 `sorted(glob)` | 留 |
171	| `test_08_e2e.test_every_plan_section_is_present` | compose 清单带全部节 | 段的合并从 map 换成 vector（同键） | 留 |
172	| `test_inputs_and_outputs_cover_the_whole_pipeline` | inputs/outputs 的 role 覆盖 | 上游清单合并顺序换（role 集合不变） | 留 |
173	| `test_every_path_is_relative_to_the_manifest_directory` | 路径相对、正斜杠、文件在 | 路径拼接换成 `std::filesystem::relative` | 留 |
174	| `test_stale_sha_in_an_upstream_is_rejected` | 上游不可复算即拒、不留半份 | 校验顺序改（先大小后摘要） | 留 |
175	| `test_63.test_the_probe_is_green` | 夹具上探针跑通 | 探针脚本的步骤合并/重排（同一批操作） | 留 |
176	| `test_the_cli_bake_is_green_and_wrote_its_own_product` | CLI 烘焙绿、产物在、报自己的 sha | CLI 日志格式换（sha 仍在） | 留 |
177	| `test_the_gui_product_is_byte_identical_to_the_cli_product` | 两个入口同一批字节 | GUI 动作里的算子调用从直接调用换成命令分发 | 留 |
178	| `test_the_motion_handed_to_the_operator_is_the_session_motion_byte_for_byte` | 交给算子的运动 == 源字节 | 会话运动物化改成一次拷贝而不是重写 | 留 |
179	| `test_without_a_session_is_refused_by_name` | 没有会话即具名拒 | 拒绝改从表里查（同 rc、同名字） | 留 |
180	| `test_a_target_that_cannot_be_written_is_refused_and_leaves_nothing` | 写不进去即拒、不留半成品 | 临时文件策略从 `.part` 换成目录内 tmp | 留 |
181	| `test_the_read_back_is_one_read_and_a_denial_is_named` | 读回一次、拒绝具名 | 读回从 ifstream 换成 CreateFile | 留 |
182	| `test_a_product_the_export_reported_but_is_not_there_is_red_by_its_own_name` | 报过但盘上没有即具名红 | 同上 | 留 |
183	| `test_the_entry_help_renders_the_parameter_set_the_entry_declares` + `test_a_parameter_the_entry_does_not_declare_is_refused_by_name_and_nothing_runs` | 声明参数集 == 帮助；未声明参数拒且不跑 | 帮助渲染换成表驱动（同参数名） | 留 |
184	| `test_68.test_the_probe_is_green` | 探针通 | 重排脚本步骤 | 留 |
185	| `test_the_product_is_byte_identical_to_the_cli_product` | 带进度的产物 == CLI | 进度回调从直接调用换成信号 | 留 |
186	| `test_the_progress_is_the_real_frame_sequence` | 进度是 1..41 的真实帧序 | 事件在帧前还是帧后发（编号不变） | 留 |
187	| `test_the_widget_really_followed_the_progress` | 控件跟着走 | 换成另一个信号槽 | 留 |
188	| `test_the_event_loop_turned_during_the_fixture_export` + `LongRealBakeStaysResponsiveTest.test_the_event_loop_really_turned_during_the_long_bake` | 事件循环真的转了（夹具与长真资产） | 心跳从 processEvents 换成 QTimer | 留 |
189	| `test_the_cancel_decision_is_written_on_the_interface_and_in_the_outcome` | 取消决定写在界面与结果 | 文案走目录（改目录就跟着改） | 留 |
190	| `test_the_progress_is_not_a_command` | 进度不写账 | 账本行合并成一条（同一行内容） | 留 |
191	| `test_a_throwing_progress_callback_does_not_freeze_the_window` | 回调抛异常不冻住 | catch(...) 换成 catch(std::exception) 并把未知异常包一层 | 留 |
192	| `test_the_progress_stopped_at_the_boundary_the_cancel_landed_on` | 取消后进度停在落点 | 取消信号从直接连接换成队列连接（落点不变） | 留 |
193	| `test_the_file_that_was_already_there_is_untouched_and_nothing_half_written_remains` | 已存在目标不动、无半成品 | 临时文件命名换 | 留 |
194	| `test_exporting_again_in_the_same_session_gives_the_never_cancelled_bytes` | 取消后再导出 == 从未取消 | 清会话状态的时机换 | 留 |
195	| `TheCriterionGoesRedForFakeCancelsTest.test_without_a_cancel_the_same_criterion_goes_red` | 没有取消时取消判据红 | 判据改读另一个格子（同结论） | 留 |
196	| `test_70.test_the_read_back_is_one_read` | 读回一次 + 摘要 | 读回从 ifstream 换成 CreateFile | 留 |
197	| `test_with_the_seam_the_export_reports_every_event_and_its_commit` + `test_without_the_seam_not_one_line_and_the_answer_is_byte_for_byte_the_same` | 有缝时每条进度 + 那一次 rename + 盘上摘要；无缝时不打一行且答案不变 | 事件缓冲换成 batch flush（编号不变） | 留 |
198	| `test_a_healthy_reading_is_empty` | 健康读数为空 | 判定函数的消息换措辞（仍为空/非空） | 留 |
199	| `test_a_digest_that_is_not_this_runs_names_the_digest` + `test_a_reading_that_was_never_taken_is_named` | 摘要不是这一跑的 / 一次也没看过 → 具名 | 判定函数改表驱动 | 留 |
200	| `test_the_reference_bake_is_green` + `test_the_manifest_carries_the_digest_of_the_product_that_is_on_disk` | 参考 bake 绿、清单带盘上摘要 | 摘要换流式读 | 留 |
201	| `test_a_product_somebody_else_holds_open_is_never_read_back` | 别人按住时不读回 | 共享模式从 FILE_SHARE_READ 换成 0（同结论） | 留 |
202	| `TwoProcessesOneRelativeTargetTest` 四条（`test_the_cli_reference_is_green_and_pins_the_bytes` / `test_both_processes_succeed_on_the_same_relative_target` / `test_the_two_runs_do_not_share_a_scratch_directory` / `test_the_poller_never_saw_a_complete_but_not_final_product`） | 两个进程同一相对目标各自成功、scratch 带进程身份、轮询不见非最终态 | scratch 目录名从 pid 换成 pid+随机数 | 留 |
203	| `test_06_portable_package.test_the_whole_judgement_is_green` + `test_proof_1_deleting_a_required_dll` + `test_proof_2_the_baked_absolute_path_comes_back` + `test_proof_3_renaming_python_314_dll` + `test_proof_4_swapping_the_runtime_series` + `test_proof_9_blocking_the_data_root_turns_the_windowless_host_criterion_red` + `test_proof_8_the_window_path_criterion_really_runs_the_binary` | 整棵树一遍判定绿；六条反证各弄坏一处（缺 dll / 烘焙路径 / python dll 改名 / 运行时系列 / 数据根 / 窗口路径） | 准则内部检查顺序换、dll 检查从白名单换成导入表（同结论） | 留 |
204	| `test_the_zip_has_exactly_one_top_level_directory` | 一个顶层目录、名字跟着版本 | zip 写成流式或 seek 写 | 留 |
205	| `test_the_two_entry_points_are_at_the_root` | 两个入口在根、EXE_MAP 一份映射 | EXE_MAP 从 dict 换成 tuple 表 | 留 |
206	| `test_the_cli_does_not_link_qt` | CLI 不链 Qt | dumpbin 调用方式换 | 留 |
207	| `test_the_artifacts_are_gitignored` | 产物被忽略 | .gitignore 规则从 `build/` 换成 `build/**` | 留 |
208	| `test_the_build_info_lives_outside_the_package` | 生成期信息在包外 | 文件名换 | 留 |
209	| `test_a_missing_required_file_stops_the_zip_from_existing` | 坏树不产出 zip | 检查顺序换 | 留 |
210	| `test_every_component_is_declared_and_the_psf_text_is_kept` + `test_dropping_a_component_from_the_notices_turns_the_judge_red` | 许可全声明、PSF 原文同一份；抽掉组件即红 | 许可清单从 JSON 换成 TOML | 留 |
211	| `test_two_packing_runs_produce_the_same_bytes` + `test_touching_every_mtime_does_not_change_the_bytes` + `test_one_flipped_byte_changes_the_bytes_and_the_judgement` | zip 字节可复现（两遍同字节、mtime 不影响、翻一字节改摘要与判定） | 压缩级别从 deflate-6 换成 deflate-9（两遍同级别） | 留 |
212	| `test_the_extracted_tree_matches_the_manifest_file_by_file` | 解出来与清单逐文件对账 | 摘要换流式读 | 留 |
213	| `test_the_environment_really_is_clean` | 验收环境是净化的 | 临时根命名换 | 留 |
214	| `test_the_unpacked_command_line_program_really_is_a_host` | 无窗宿主真能跑 | 启动参数写法换 | 留 |
215	| `test_a_full_bake_runs_on_inputs_brought_from_outside` + `test_the_run_read_nothing_from_the_repository` | 只用外部输入跑一次 bake、没读仓库 | 输入复制策略换 | 留 |
216	| `test_the_gui_really_renders_a_picture` | GUI 渲染出图 | 截图后端/格式换 | 留 |
217	| `test_15.test_the_tree_the_port_arm_runs_is_a_copy_and_the_package_is_untouched` | port 那一族不写包 | 副本位置换 | 留 |
218	| `test_the_legacy_flag_spelling_is_refused_by_the_packaged_binary` | 旧拼法 rc=2 且点名 | 参数解析换成表驱动 | 留 |
219	| `test_the_catalog_is_in_the_package_byte_for_byte` + `test_every_language_renders_the_catalog_text_and_not_the_keys` | 包内目录同一批字节、每种语言渲染文本不是 key | 目录解析换成 CSV 库 | 留 |
220	| `test_the_three_reporting_places_name_the_same_port` | 三处同一端口 | 端口分配换成 bind(0) 后取 sockname | 留 |
221	| `test_proof_2_deleting_the_packaged_catalog_names_it` + `test_proof_3_emptying_the_packaged_catalog_makes_the_window_render_keys` + `test_proof_4_swapping_the_gui_for_the_cli_breaks_both_new_entry_arms` | 三条反证（删目录具名 / 清空目录渲染 key / 换 GUI 为 CLI 断两条） | 准则内部顺序换 | 留 |
222	| `TheAgentDrivesThatWindowThroughTheShimTest` 六条（`test_the_shim_reaches_that_window_and_names_its_pid` / `test_the_session_state_is_driven_through_the_shim` / `test_the_bytes_that_window_hands_over_are_read_by_digest` / `test_the_bytes_to_upload_are_digested_for_the_state_the_shim_reached` / `test_the_index_answers_without_the_window` / `test_a_wrong_data_root_is_red_and_names_where_it_looked`） | shim 到达窗口并报 pid、驱动会话状态、截图字节按摘要、上传批摘要、索引不靠窗口、错数据根具名 | shim 的传输从 stdin 换成 socket（同格子） | 留 |
223	| `test_a_missing_mcp_folder_is_red_and_names_it` | 缺 mcp 目录即红并点名 | 白名单检查顺序换 | 留 |
224	| `test_93.test_every_language_readme_carries_exactly_the_declared_notices` + `test_dropping_one_notice_from_the_readme_is_red_and_names_it` | README 带着不多不少的通知（两向）+ 抽一条即红 | 通知的解析从行扫描换成表格解析 | 留 |
225	| `test_the_notices_in_the_package_are_the_ones_the_package_itself_declares` | 包里通知 == 包内目录声明 | 目录行序换 | 留 |
226	| `test_182.test_the_internal_half_of_the_export_is_exactly_the_document_s_half` + `test_dropping_an_internal_operator_from_the_render_turns_the_two_way_check_red` | 内部文档那一半 == 出口那一半（两向）+ 删一条即红 | 渲染器内部实现换（同节内容） | 留 |
227	| `test_a_visible_operator_gets_no_section_here_and_an_internal_one_gets_none_there` + `test_mixing_a_visible_operator_into_this_document_turns_the_negative_check_red` | 两侧算子互不越界 + 混一个即红 | 同上 | 留 |
228	| `test_a_missing_reading_cell_is_named_and_no_document_is_rendered` | 缺读数格即拒、不渲染 | 校验换成 schema 表 | 留 |
229	| `test_the_default_program_is_the_window_program_at_the_build_directory` | 默认程序是 build 下那个窗口程序 | 默认值从常量换成 CMake 变量 | 留 |
230	| `test_the_command_renders_that_same_copy_for_the_packaged_criterion` | 命令渲染 == 包内准则比的那份 | 命令参数解析换 | 留 |
231	| `test_a_stand_in_program_brings_its_own_extra_section` + `test_a_program_that_is_not_there_is_refused_by_name_and_no_document_is_printed` | 程序真的被读；不在即拒 | 子进程启动换成 CreateProcess | 留 |
232	| `test_a_visible_name_or_a_number_written_into_the_prose_turns_it_red` | 散文里不写可见算子名/数字 | 散文排版换（不出现名字/数字） | 留 |
233	| `test_one_changed_byte_in_the_packaged_copy_turns_that_check_red` | 包内副本就是渲染出的字节 | 摘要换流式读 | 留 |
234	
235	**本票留下的用例数：133**（上表逐条点名；06_bake 10、07_abc 6、07_export_abc 11、08_manifest 13、08_e2e 4、63 10、68 13、70 13、06_portable_package 24、15 15、93 3、182 11）。
236	
237	### 七、这一轮删掉的（45 条，答不出第三列 / 判措辞·计数·布局）
238	
239	- `test_06_bake.test_physics_profile_changes_the_artifact`：峰值帧落在「早摆段还是落地段」那个窗口是按当前 solver 实测钉的，换默认 substeps/preroll 就红。
240	- `test_08_manifest`（7）：`test_written_manifest_round_trips_with_plan_6_1_fields`（钉 tool.version `0.1.0` 与 `Release`）、
241	  `test_missing_output_file_fails_with_a_clear_message`（与改字节那条同一件坏事）、`test_wrong_type_fails_with_the_field_name`（与缺字段同一件）、
242	  `test_write_mode_requires_a_profile`（参数校验的第二条）、`test_checker_fails_when_the_stamp_exemption_is_disabled` /
243	  `test_checker_fails_on_a_deliberately_nondeterministic_command` / `test_checker_fails_when_a_file_only_exists_in_one_run`（把工具内部开关弄坏，能红不等于不误咬）。
244	- `test_08_e2e`（5）：`test_physics_section_names_the_profile_it_ran_with`（`start_frame` 只在一份里出现是今天的键布局）、
245	  `test_operators_list_both_upstream_operators`（params 值是字符串 `"2"`）、`test_verify_passes_from_another_cwd`（与 08_manifest 的旁路优先同一件）、
246	  `test_missing_upstream_file_is_rejected`（与 stale sha 同一件）、`test_driver_reports_a_green_end_to_end_run`（钉 steps[5] 与 h2 状态等驱动脚本内部布局）。
247	- `test_63`（8）：只有产物落地（已断言在逐字节那条里）、结果消息里的 `run_operator("bake")` 与参数拼法、状态栏以 `session:` 开头、
248	  菜单项那条（dialog 过滤串与 kind 是布局，且逐字节那条已判同一批字节）、项目文件那条（参数拼法）、对话框 wrapper 的 `source=queue-rejected` 格、
249	  读回走了哪个函数（monkeypatch 调用表 = 实现形状）、真资产探针的 `bones=206`（那一次采集的计数）。
250	- `test_68`（7）：长真资产探针的 `bones=206`/`end>7000`；取消的账本拆分 `account_delta=0/record_delta=1` 与夹具初始 undo 数字；
251	  尾段结论里的阶段名；换掉结论句子那条（doctored 产品措辞）；`TheResponsivenessCriterionCanGoRedTest` 三条（判的是判据自己的读数形状）。
252	- `test_70`（4）：观察分类器的三段判决与两条阈值（器械内部）、算子失败的问题文本那一条（`（内部错误）` 等措辞）。
253	- `test_06_portable_package`（3）：三处版本号那条（钉 `MikuMikuDream <v> (tool version)` 这句拼法）、清单无时刻那条（钉 zip 的 1980-01-01 那个选定的纪元）、
254	  `test_proof_12`（判的是判定函数对一份合成读数的形状）。
255	- `test_15`（9）：净化环境的 PATH 逐字相等 + 它的翻转臂、窗口路径判据对 `len(steps)==8` 与步骤格的布局、默认端口那条结论句、
256	  偏好关掉那条的「visible」措辞、`proof_5`（与它成对）、shim 的 PATH 逐字相等、shim 依赖 PATH 解释器那条（`[FAIL] mmdm-mcp: refusing:` 措辞 + 唯一路径）、
257	  `test_the_whole_judgement_is_green`（只断言准则输出里点名入口与旧拼法，判的是准则的措辞）。
258	- `test_182`（3）：两份文档的逐算子节形状（内部布局）、「散文源一个字节都没动」（实现形状）、程序跑不起来那条（`(rc=3)` 的拼法）。
(End of file - total 258 lines)

## 九、第三轮（裁定 A：一行一条用例）

按 `spec.md`「成对（2026-10-23 修订）」重做：**一行（一个事实）只留一条正控**，产品级反证可以再留一条；
靠弄坏内部写法变红的反证（改副本里一份声明的形状、换记账布局、喂合成读数）一律删，坏法记成本节注入。

**票 13：133 → 96 条**（06_bake 10→8、07_abc 6→6、07_export_abc 11→8、08_manifest 13→11、08_e2e 4→4、
63 10→9、68 13→12、70 13→7、06_portable_package 24→16、15 15→7、93 3→2、182 11→6）。
上表每一行现在正好挂一条用例，**只有一处例外**：06pp 净化验收那一行是「前提 + 读数」两条
（`test_a_full_bake_runs_on_inputs_brought_from_outside` 与 `test_the_run_read_nothing_from_the_repository`）。
后者读的就是前者写下的那份 manifest：删掉前者的那一轮实测直接红（`AssertionError: False is not true : run the bake first`，
读数 `20261023T161249Z-pattern-j3`），所以按裁定 A 成对留下、同一个解包现场。
`test_06_portable_package` 的 `block_partition()` 已同步成 5 块 16 条（`partition_problems` 返回空）。

删掉的两类：
- **内部写法反证**：08_manifest 的 `test_changed_output_byte` 一族只剩正控（坏字节注入见 J2）；`test_a_digest_that_does_not_match_is_refused_by_name`、
  06pp 的 proof_2/3/4/9/8 与「删一个通知」、15 的 proof_3/4 与「偏好关掉」那一族、182 的四条反证、70 的「无缝时一行不写」与「一次也没看过」、
  68 的判据读数三条、63 的「未声明参数」——它们的坏法都是改一份副本里的声明/账本/合成读数。
- **同族重复**：70 的 `test_the_reference_bake_is_green`（与 manifest 摘要那条同一件事）、`test_the_poller_never_saw_a_complete_but_not_final_product`（与两进程同一目标那条同一件事）、
  15 的 shim 四条读数（shim 到达那条已含 pid/端口/摘要）、06pp 的 `test_a_full_bake_runs_on_inputs_brought_from_outside`（与「没从仓库读」同一件事）。

### 十、注入表（一条红覆盖一片）

| # | 坏法（只落在副本上） | 红输出要点 | 覆盖哪条留下的正控 |
|---|---|---|---|
| J1 | 副本 stage 删掉 `platforms/qwindows.dll` | `[FAIL] the manifest lists platforms/qwindows.dll and the package does not have it` | 06pp `test_the_whole_judgement_is_green`、`test_proof_1_deleting_a_required_dll` |
| J2 | 副本包里 `Qt6Core.dll` 翻一个字节 | `expected 22c113a5… actual 3b4a5cee…`、path `Qt6Core.dll` | 06pp `test_the_extracted_tree_matches_the_manifest_file_by_file`、`test_two_packing_runs_produce_the_same_bytes`（摘要那一半） |
| J3 | 副本 stage 删掉 `i18n/catalog.tsv` | `the package has no i18n/catalog.tsv` | 15 `test_the_catalog_is_in_the_package_byte_for_byte` |
| J4 | 副本 stage 的 `README.txt` 少一行 `- no-authentication` | `declared over there but missing here: ['no-authentication']` | 93 `test_every_language_readme_carries_exactly_the_declared_notices`、`test_the_notices_in_the_package_are_the_ones_the_package_itself_declares` |
| J5 | 副本资产树删掉 `assets/fixtures/ik-toggle-on.vmd` | `assets/fixtures and the file set just generated differ` | 02_fixtures `test_committed_assets_match_the_current_code` |
| J6 | 副本 `profiles/stable.json` CRLF→LF | `bare LF mixed in` | 61 `test_i_the_real_tree_is_green_and_the_table_is_not_empty` |
| J7 | 副本 stage 里删掉 `licenses/Qt-SOURCE-OFFER.txt` | `every license path the about box names is in the package` 失败（`the about box names ... which is not in the package`） | —（本轮未跑成，见下） |

**本轮尝试过但没触发的一次**：直接在 stage 的 `README.txt` 里删掉 `- no-authentication` 后再跑 `test_93`，**没有红**——
`package_once()` 会按 `MMDM_TEST_PACKAGE_ZIP` 重新打一份包（78 秒那 2 条），场上的 stage 被覆盖，坏法没进被测的那棵树。
要红必须把坏法落在 `MMDM_TEST_PACKAGE_ZIP` 指向的那份 zip 或 `MMDM_TEST_PACKAGE_STAGE` 指向的副本上——J1–J4 就是这样跑出来的。
J7 同理未跑（`test_69` 走同一条 `package_once()`），留给票 16 按这套口径补。

**交给票 16 的（本票留着的正控里没有产品级注入红的）**：
- 真资产与四分钟场景：63 的 `test_the_gui_probe_is_green`…（已删）/ 68 的长烘焙那条（已删）；
- 便携包的整树判定与净化验收（06pp 的 `test_the_environment_really_is_clean` / `test_the_unpacked_command_line_program_really_is_a_host` / `test_the_run_read_nothing_from_the_repository` / `test_the_gui_really_renders_a_picture`）：
  红要一次完整 pack + 解包 + 真跑，约 4 分钟一轮，本轮没跑；坏法形状与 J1 同类（副本里少一件必需物）。
- 14 与 15 票的源码扫描族见那两张票的第十节。
