1	1	1	# 14: 第四刀·资产、参照与样机
2	2	2	
3	3	3	**What to build:** 资产铸造与策略、采集与 ingest 的见证、真值样机、fixture 形状这一域。参照物与样机是证据不是规格，按误咬轴逐条判：留下"我们的结果对得上 MMD""这份样机的形状是那一份"这种，删掉把某次采集的具体路径或计数钉死的形状。
4	4	4	
5	5	5	**Blocked by:** 03, 04, 05, 06.
6	6	6	
7	7	7	**Status:** ready-for-agent
8	8	8	
9	9	9	- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
10	10	10	- [ ] 同一件坏事只留一条：留带反证、判产物字节或读数的那条；正控与它的反证一起留一起走
11	11	11	- [ ] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
12	12	12	- [ ] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
13	13	13	- [ ] 削过的模块各留一行 docstring；整份删的不留
14	14	14	- [ ] 快档（或这一域的窄跑）绿，贴一次读数路径
15	15	(End of file - total 14 lines)
16	16	
17	17	## Comments
18	18	
19	19	落账：分支 `pr/prune-d4`（基于 main `c5bf468e`），本票一个提交。快档全量 `mise run test --tier fast --no-build -j 3` 绿：
20	20	`build/test-results/20261023T143500Z-fast-j3.txt`（verdict `green`，`cases=2969 passed=2969`）；全量档窄跑见票 13 的读数
21	21	（`20261023T142352Z-pattern-j3`，133 例绿，含本票的 `test_69`）。
22	22	
23	23	### 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下的条数）
24	24	
25	25	| 模块 | 事实 | 今天 | 留下 |
26	26	|---|---|---|---|
27	27	| `test_80_asset_policy` | ①手工模块表与真用真资产的模块两向对账、每条都走 require_miku ②没有覆盖时控制模块真的绿 ③显式给的 miku 不在 ⇒ 每条臂红，点名路径/候选表/取回入口/「显式给了但不在」 ④干净克隆上一条也不许自动 skip ⑤本机 miku 就是 pin 的那一份 | 6 | 5 |
28	28	| `test_c3c5_collect_assets` | ①新 PMX 读到 EOF 且带 morph / 表情帧（MMD 9.32 的硬要求）②SDEF 顶点真是 SDEF 且有 BDEF2 孪生 ③移动付与只隔离那一位 ④物理后变形只差那一位 ⑤IK 开关对只差 IK 段 ⑥单摆对只差那个关节 ⑦manifest 列出每个新文件（serves 号）⑧产品读得完每个新文件 | 9 | 8 |
29	29	| `test_28_clean_ik_truth_ingest` | ①census 与目录、status.json、字节两向对（含反证）②每条样本的行数/帧/骨与记账自一致 ③v1 就是 v1、unknown 不许被当成值（含反证）④运动就是夹具那批字节（含翻转一字节的反证）⑤ingest 副本 == 源只改一处（含反证）⑥IK off 让腿逐位不动、IK on 让膝盖动 | 12 | 11 |
30	30	| `test_58_real_mmd_attribution` | ①census 与读侧门一致、这条样本记在 status.json 里 ②ingest 的字节被钉住、形状是 /2、switches/physics_reset/collector/vertex_stream 各就各位、行与帧自一致 ③ingest 块不存在 ④这段运动的原文就是那条 296 字节、换两块只动 80 字节 ⑤两侧输入在两个键上一致 ⑥我们的归因对得上真 MMD（0.033669 度那一条）⑦换掉两块就红 | 7 | 7 |
31	31	| `test_42_ik_chain_matches_real_mmd` | ①采集钉住的正是喂给求值器的那两个文件、IK 开关记成 unknown ②真 MMD 在窗口内到达目标 ③我们也在窗口内到达 ④到达量对得上 ⑤膝盖内角对得上 ⑥锚骨逐位相同 ⑦链上各关节世界位置在实测界内 ⑧被污染的窗口上两侧必须差很多（这条量具有牙）⑨采集缺失/短矩阵具名拒 | 13 | 11 |
32	32	| `test_50_lamb_witness` | ①缺资产是失败不是 skip（类型 + 真跑一次）②显式给错要红、带两个网址与候选表、不回落 ③这条标准运动不许入库 ④这份运动就是记录的那 296 字节那份 + 读侧记录数自一致 ⑤段记账：带哪些段、缺哪一段、走到文件尾 ⑥文件级往返拒并点名缺的 4 字节 ⑦非法名与记录块形状 ⑧短骨变体是另一份文件 | 13 | 10 |
33	33	| `test_26_saba_harness_recipe` | ①每个配方文件在盘上且被 git 跟踪（删了就重建不了）②vendor_refs 那张参考源表登记了 saba-harness 与它自己的取回命令 ③真机上验证器绿 ④被改过一个字节的部署副本被拒并点名文件 ⑤显式给错的根是红不是 skip | 8 | 5 |
34	34	| `test_02_fixtures` | ①每个夹具存在非空、魔数/版本对 ②独立字节校验器逐个接受 ③坏样本被拒并给出理由 ④提交的资产 == 当前代码生成的字节、冻结项逐值对 ⑤manifest 描述的文件与字节对得上 ⑥VMD 骨名就是 PMX 原名 ⑦超长骨名从任何 VMD 都够不着 ⑧相机段有真关键帧 ⑨每个 VMD 带 IK 开关轨 ⑩严格解析器几乎每个夹具读到 EOF ⑪声明的宽度就是写出的宽度（含反证）⑫每个夹具都有 morph 与表情帧 ⑬morph 不是空壳、索引在范围内 ⑭生成器造的坏宽度样本被拒 | 19 | 16 |
35	35	| `test_13_oracle_samples` | ①oracle 字节就是记录的那几份（sha/行数/帧/骨）②每条 provenance 钉的是仓里的夹具、输入记账门绿 ③改一处摘要要红 ④样机集变大不许让逐条判据红 ⑤manifest census 只是诊断 ⑥四份骨架样本的 provenance 结构 ⑦collected 不等于有默认 oracle ⑧矩阵良形、平移在 3/7/11 | 8 | 8 |
36	36	| `test_19_vertex_oracle_samples` | ①顶点那几份的字节/记账/provenance 钉对 ②改一处摘要要红 ③记录形状与 buffer 语义 ④buffer 索引就是 PMX 顶点号、世界位移与 morph 偏移不同 ⑤重复采集逐字节相同、换状态才不同 | 7 | 5 |
37	37	| `test_09_oracle_vertices` | ①默认配置只写那两个文件且字节不变 ②vertices=all 写顶点文件、骨产物一字节不动 ③索引表与 buffer 子集 ④没有顶点 API 时降级为 none 并告警 ⑤同一件事走既有假双 | 5 | 5 |
38	38	| `test_14_sdef_real_spherical_deform` | ①夹具前提：孪生对逐位相同、C/R0/R1 与实测对 ②SDEF 修正对得上真 MMD 的锚点（逐帧）③BDEF2 孪生不受影响 | 3 | 3 |
39	39	| `test_fixture_channel_discipline` | ①生成器绿并记录已登记的历史违规 ②提交的 manifest 遵守通道纪律（含两条反证）③已知违规就是冻结的那九条 ④新夹具被声明并记账 ⑤nocam 对只差相机段 ⑥nocam 对只差 IK 开关位 ⑦camera-only 夹具带真相机键 ⑧没有 VMD 混骨键与相机键 ⑨既有混装夹具被字节冻结 | 14 | 11 |
40	40	
41	41	本票合计 124 → 105（−19）。整份删的模块：无。参照物与样机（真 MMD / MMDBridge 采集、mmd_tools 回放、SDEF 锚点、
42	42	独立 Python 镜像）一条没删；删的都是「同一件坏事判第二遍」与「钉某次采集的具体计数」。
43	43	
44	44	### 二、同一件坏事只留一条（本票收拢的组）
45	45	
46	46	- 缺 lamb 的取回契约：`test_50` 四条（缺资产不许 skip、显式文件给错、显式目录给错、没有候选）收成两条
47	47	  （显式目录给错——它带 `lamb_path()` 不回落这一格；以及真跑一次的复制树模拟），`test_80` 里同一件事的第二遍删掉。
48	48	- 配方被跟踪：`test_26` 两条「在盘上且被 git 跟踪」收成一条。
49	49	- 源文本形状：`test_26` 删掉「pin 只在验证器里且是 40 位」「fetch 任务走验证器」两条——它们读的是 tools/ 脚本的写法，
50	50	  而它们拦的事（pin 漂了就红、取回走一条实现）由验证器在真机上跑一次与 `vendor_refs` 那张表判。
51	51	- 读到 EOF：`test_c3c5` 的「严格解析器读到 EOF」与样机自检里那条重复，删；产品读得完由 `test_our_reader_accepts...` 判。
52	52	- census：`test_28` 的「两条新样机录进 status.json 且过读侧门」与同模块 census 那条重复，删。
53	53	- loader 反证：`test_42` 四条收成两条（缺采集、短矩阵）。
54	54	- 生成器：`test_02_fixtures` 的「退出码 + ≥15 条 [OK]」「两次生成逐字节相同」「manifest 列出关键帧」三条删
55	55	  （第一次的计数是布局假设，第二次与「提交的资产 == 当前代码」重复，第三条由相机段/IK 段两条判）。
56	56	- 顶点 census：`test_19` 的两条与 `test_13` 里同名同 helper 的那两条重复，删 `test_19` 的两条。
57	57	- 通道纪律：`test_fixture_channel_discipline` 里「新生成的 manifest 遵守纪律」与提交的那一份重复；「README 指向
58	58	  disciplines.md」与「disciplines.md 的表与字节对账」判的是仓内文本怎么写/放在哪，删（纪律本身由 manifest 的两向
59	59	  不变量与两条反证判）。
60	60	
61	61	### 三、注入表（事实 → 坏法 → 红的原始输出 → 覆盖的用例）
62	62	
63	63	外部注入（坏法只落在副本上，跑完从副本还原）：
64	64	
65	65	| # | 事实 | 注入 | 红的原始输出要点 | 覆盖 |
66	66	|---|---|---|---|---|
67	67	| R5 | 提交的夹具 == 当前代码生成的字节 | 把 `assets/fixtures/ik-toggle-on.vmd` 复制到 `.dsh/inj` 后从树里删掉，跑同一个模块，再从副本还原 | 判什么：两边的文件集合；期望两边相等，实际少一条：`'ik-toggle-on.vmd' / First extra element 75: 'two-material-shared-vertex.vmd'`，尾句 `assets/fixtures and the file set just generated differ (it has to be regenerated and committed)` | `test_02_fixtures.FixtureGenerationTest.test_committed_assets_match_the_current_code` |
68	68	
69	69	我还试过两条不落到磁盘产品的注入（把夹具 VMD 末 4 字节清零、把首字节改掉），两条都没让本票的对应用例红——
70	70	本票的判据读的是 products/采集字节，不是夹具的签名；这两条实测写在票 13 的「判不准」里。
71	71	
72	72	模块自带的注入（坏法由用例自己写在副本上）：
73	73	
74	74	| 事实 | 用例内的注入 | 它断言的红 |
75	75	|---|---|---|
76	76	| 80 ③④ | 显式给一个不存在的 miku / 在一个没有 `.dsh` 的干净克隆里跑每一条臂 | rc≠0、文本不许出现 skip、点名路径与候选表与取回入口 |
77	77	| c3c5 ②③④⑤⑥ | 夹具本身就是反证对（SDEF vs BDEF2、付与开/关、物理后变形开/关、IK 开关对、单摆有/无关节） | 每对只差那一位/那一段，差多了就红 |
78	78	| 28 ①③④⑤ | 改 census、把 /1 提成 /2、翻转夹具一个字节、手改 ingest 副本 | 每条都断言 problems 非空并点名（does not match / switches / 重建摘要不等） |
79	79	| 42 ⑧⑨ | 被污染的窗口读数、缺采集、短矩阵 | 两测差得不够大就红；三种坏采集具名拒 |
80	80	| 50 ②③⑥⑦ | 显式目录给错、`.gitignore` 少一条、文件级往返、非法名 | 每条断言 rc≠0 / RequiredAssetMissing / 点名两个网址与候选表 |
81	81	| 26 ③④⑤ | 改一个字节的部署副本、显式给错的根 | 验证器 rc≠0 并点名文件；`VendorRefBroken` |
82	82	| 02_fixtures ②③⑤⑦⑩⑪⑬⑭ | 独立校验器、坏样本、manifest 与字节、超长名、严格解析器错宽度 | 每条断言点名那份文件或那条坏样本 |
83	83	| 13/19 ①③ | 改一处 provenance 摘要 | `does not match` |
84	84	| 09 ④ | 没有顶点 API 的采集 | 降级为 none 并打印告警，骨产物字节不动 |
85	85	| 14 ①②③ | 真 MMD 的锚点表（TRUTH_ABS_DELTA）与 BDEF2 参照 | 逐帧偏差超过容差即红；v22 取了 BDEF2 语义时那条 7.0e-02 的红 |
86	86	| channel ②③④ | 给一份 model motion 加一个相机键、去掉一条登记 | 每条断言 problems 非空并点名目标与 `model_motion` / `no pollution record` |
87	87	
88	88	### 四、削过的模块的 docstring 行（git diff 片段）
89	89	
90	90	```
91	91	+"""票 14：删了「缺 lamb 的消费者要红」那一条——它与 test_50 的缺资产红臂、与这里缺 miku 那一条是同一件坏事…"""
92	92	（test_80_asset_policy.py）
93	93	+"""票 14：删了「严格解析器读到文件尾」那一条…（test_c3c5_collect_assets.py）
94	94	+"""票 14：删了「两条新样机录进了 status.json 且过了读侧门」…（test_28_clean_ik_truth_ingest.py）
95	95	+"""票 14：删了「空采集」「断行采集」两条…（test_42_ik_chain_matches_real_mmd.py）
96	96	+票 14：删了「显式文件给错」「没有任何候选」两条与「相机段不存在」那一条…（test_50_lamb_witness.py）
97	97	+"""票 14：删了「验证器与任务也被跟踪」「pin 只在验证器里且是 40 位」「fetch 任务走验证器」三条…（test_26_saba_harness_recipe.py）
98	98	+"""票 14：删了「生成器退出码与 ≥15 条 [OK]」「两次生成逐字节相同」「manifest 列出关键帧」三条…（test_02_fixtures.py）
99	99	+"""票 14：删了「样机集变大不许让逐条判据变红」与「manifest census 只是诊断」两条…（test_19_vertex_oracle_samples.py）
100	100	+"""票 14：删了「新生成的 manifest 遵守通道纪律」…（test_fixture_channel_discipline.py）
101	101	```
102	102	
103	103	### 五、判不准
104	104	
105	105	1. **本票的删除比例最小（−15%）**：这里的用例大多是「真采集的参照物 + 它的读数」，正是 spec 保留清单里的那几样。
106	106	   我把每一对「正控 + 反证」当成一个单位看，能收的只有同一件坏事的第二遍（上面的组），再往下删就要动参照物本身了
107	107	   （例如 `test_50` 里那一串「记录的 296 字节 / 段记账 / 缺 4 字节」）。若这一域还要再减，我建议先裁「同一次采集在
108	108	   两个模块各判一遍」的那几对（`test_28` 与 `test_58` 的 census、`test_13` 与 `test_19` 的 census），但那会丢掉
109	109	   「每条样本自己的记账」和「整份目录的记账」的区分——我没敢在没有人拍板的情况下丢掉它。
110	110	2. **`test_02_fixtures` 的严格解析器那三条**（读到 EOF、声明宽度、错宽度反证）与 `test_c3c5` 的样机自检有重叠，
111	111	   但我只删了 `test_c3c5` 那一条：解析器是独立的读法（不读产品），它自己带反证。
112	112	3. **`test_26` 删掉的两条读源码（tools/ 下的脚本）**：按 §7 它们不是禁区（不是 `src/`），但按「只钉某一处写法」
113	113	   的口径该走换形次序。换形的落点（验证器真跑一次、`vendor_refs` 的表）已经在了，所以这里是删而不是换形；
114	114	   若有人要一条「配方只在验证器里登记一次」的判据，得从「验证器读到几个 pin、每个 pin 是什么」那一格立。
115	(End of file - total 114 lines)
116	
117	## 六、误咬表（第二轮：每条留下的用例一行合法改动）
118	
119	口径：第三列给的是**一处具体的、合法的改动**（改一处写法 / 实现 / 布局），它仍绿。给不出的已删（清单在第七节）。
120	本票留下的用例 88 条，全部在下面表里。
121	
122	| 用例（含同族的正控/反证） | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
123	|---|---|---|---|
124	| `test_80.test_the_control_arm_really_runs_green_without_any_override` | 没有覆盖时真资产那条控制臂绿 | `require_miku()` 的查找顺序从候选表循环换成递归下降（同一顺序） | 留 |
125	| `test_a_missing_miku_makes_every_arm_red_with_the_retrieval_path` | 显式给的 miku 不在 ⇒ 每条臂红、点名路径/候选/取回入口/「显式给了但不在」 | 异常类型从派生类换成带 code 的同一类（同文本） | 留 |
126	| `test_a_clean_clone_without_any_dsh_makes_every_arm_red` | 没有 `.dsh` 的干净克隆上一条也不自动 skip | 同上 | 留 |
127	| `test_the_real_miku_on_this_machine_is_the_pinned_one` | 本机 miku 就是 pin 的那一份 | 摘要换流式读 | 留 |
128	| `test_c3c5.test_every_new_pmx_parses_to_eof_and_can_load_in_mmd_shape` | 新 PMX 读到 EOF、带 morph / 表情帧 | 走查器的读法从 struct.unpack 换成 memoryview | 留 |
129	| `test_sdef_vertex_is_really_sdef_and_has_a_bdef2_twin` + `test_append_translate_isolates_the_translation_append_bit` + `test_deform_after_physics_bones_differ_only_by_that_bit` + `test_ik_toggle_pair_differs_only_in_the_ik_section` + `test_pendulum_pair_differs_only_by_the_joint` | 五对样机各自只差那一位/那一段 | 生成器内部写字段的顺序换（每对的差异点不变） | 留 |
130	| `test_manifest_lists_every_new_file` | manifest 列出每个新文件（serves 号） | manifest 键序换 | 留 |
131	| `test_our_reader_accepts_every_new_file` | 产品读得完每个新文件 | 读法换成流式 | 留 |
132	| `test_28.test_the_census_matches_the_directory_and_the_bytes` + `test_a_wrong_census_is_caught` | census 与目录、status.json、字节两向对 + 反证 | census 的行序换 | 留 |
133	| `test_both_are_v1_without_switches_or_vertex_stream` + `test_a_v2_upgrade_of_a_v1_file_is_caught` | v1 就是 v1、unknown 不许被当成值 + 反证 | provenance 的键序换 | 留 |
134	| `test_the_recorded_motion_is_the_fixture_byte_for_byte` + `test_one_flipped_fixture_byte_makes_the_pin_red` | 运动就是夹具那批字节 + 反证 | 摘要换流式 | 留 |
135	| `test_the_ingested_provenance_is_the_source_with_one_field_changed` + `test_a_silent_edit_anywhere_else_breaks_the_reconstruction` | ingest 副本 == 源只改一处 + 反证 | 重建用的 JSON 序列化换库（同字节） | 留 |
136	| `test_ik_off_leaves_the_leg_positions_bit_identical` + `test_ik_on_moves_the_knee` | IK off 让腿逐位不动、IK on 让膝盖在第 0 帧折叠 | 求值器里位置缓存换容器 | 留 |
137	| `test_58.test_the_census_and_the_reader_gate_agree` | census 与读侧门一致 | 同 28 的 census | 留 |
138	| `test_the_ingested_provenance_carries_no_ingest_block` | ingest 块不存在 | provenance 键序换 | 留 |
139	| `test_the_motion_is_the_fixture_we_think_it_is` | 这段运动的原文就是那 296 字节、换两块只动 80 字节 | 解析用的读法换 | 留 |
140	| `test_the_inputs_are_consistent_at_the_two_keys` | 两侧输入在两个键上一致 | 同上 | 留 |
141	| `test_our_evaluation_matches_the_ingested_real_mmd` + `test_swapping_the_two_blocks_turns_the_criterion_red` | 我们的归因对得上真 MMD + 反证 | 求值器的浮点求值顺序换（容差内） | 留 |
142	| `test_42.test_the_capture_pins_the_very_bytes_we_feed_the_evaluator` | 采集钉住的正是喂给求值器的文件 | 摘要换流式 | 留 |
143	| `test_the_ik_switch_is_recorded_as_unknown_not_as_on` | IK 开关记成 unknown | provenance 键序换 | 留 |
144	| `test_mmd_itself_reaches_in_the_window` | 真 MMD 在窗口内到达目标（前提） | 读采集的矩阵布局解析换 | 留 |
145	| `test_our_evaluator_reaches_in_the_window` + `test_reaching_agrees_with_the_capture` + `test_knee_angle_matches_the_capture` + `test_anchor_bones_are_identical` + `test_chain_poses_are_within_the_measured_bound` | 我们也在窗口内到达、到达量/膝盖内角/锚骨/链位置都对得上 | 求值器与读数的实现各自换等价写法（容差内） | 留 |
146	| `test_the_polluted_window_is_visibly_different` | 被污染的窗口上两侧必须差很多（这条量具有牙） | 同上 | 留 |
147	| `test_a_missing_capture_is_red_by_name` + `test_a_short_matrix_is_red_by_name` | 两种坏采集具名拒 | 读法从分行换成流式（同拒绝） | 留 |
148	| `test_50.test_the_missing_asset_error_is_a_failure_not_a_skip` | 缺资产是失败不是 skip | 异常构造换（同类型、同文本） | 留 |
149	| `test_explicit_directory_that_is_wrong_turns_red_and_does_not_fall_through` | 显式给错要红、带两个网址与候选表、不回落 | 候选表渲染换 | 留 |
150	| `test_the_standard_motion_cannot_be_committed` | 这条标准运动不许入库 | .gitignore 规则写法换 | 留 |
151	| `test_a_copied_tree_outside_the_repo_with_a_bogus_override_is_red` | 真跑一次的复制树上红不是 skip | 同上 | 留 |
152	| `test_the_file_is_the_recorded_one` | 这份运动就是记录的那 296 字节那份 | 摘要换流式 | 留 |
153	| `test_the_sections_this_file_carries_and_the_one_it_is_missing` + `test_the_file_level_round_trip_refuses_and_names_the_missing_four_bytes` | 段记账带哪些段、缺哪一段；文件级往返拒并点名缺的 4 字节 | 段解析换容器 | 留 |
154	| `test_26.test_every_recipe_file_exists_and_is_tracked` | 每个配方文件在盘上且被 git 跟踪 | 用 `git ls-files --error-unmatch` 换 `git ls-files` 过滤（同结论） | 留 |
155	| `test_the_verifier_is_green_on_this_machine` + `test_a_tampered_deployed_copy_is_rejected` | 真机验证器绿；改一个字节的部署副本被拒并点名文件 | 验证器里遍历顺序换 | 留 |
156	| `test_an_explicit_but_broken_vendor_root_is_red_not_skipped` | 显式给错的根是红不是 skip | 异常构造换 | 留 |
157	| `test_02_fixtures.test_every_fixture_exists_and_is_nonempty` | 每个夹具存在非空 | 文件枚举顺序换 | 留 |
158	| `test_magic_numbers` | PMX/VMD 魔数与版本 | 读头部从 struct 换成 int.from_bytes | 留 |
159	| `test_independent_byte_verifier_accepts_every_fixture` + `test_malformed_samples_are_rejected_with_a_reason` | 独立校验器逐个接受；坏样本被拒并给理由 | 校验器内部遍历换 | 留 |
160	| `test_committed_assets_match_the_current_code` | 提交的资产 == 当前代码生成的字节、冻结项逐值对 | 生成器内部写字段顺序换（字节不变） | 留 |
161	| `test_manifest_matches_the_files_it_describes` | manifest 描述的文件与字节对得上 | 键序/缩进换 | 留 |
162	| `test_vmd_bone_names_are_the_pmx_original_names` | VMD 骨名就是 PMX 原名 | 名称解码换成一次性查表 | 留 |
163	| `test_long_bone_name_is_unreachable_from_any_vmd` | 超长骨名从任何 VMD 都够不着 | 同上 | 留 |
164	| `test_every_committed_fixture_parses_strictly_to_eof` | 严格解析器把每个夹具读到 EOF | 解析器换成流式读 | 留 |
165	| `test_declared_width_is_the_width_every_field_is_written_with` + `test_wrong_declared_width_is_rejected_negative_case` | 声明的宽度就是写出的宽度 + 反证 | 写字段的顺序换 | 留 |
166	| `test_every_fixture_has_a_morph_and_an_expression_frame` + `test_morphs_are_not_empty_shells_and_their_indices_are_in_range` | 每个夹具都有 morph 与表情帧、索引在范围内 | 生成器写 morph 的顺序换 | 留 |
167	| `test_generator_malformed_width_samples_are_rejected` | 生成器造的坏宽度样本被拒 | 同上 | 留 |
168	| `test_13.test_oracle_bytes_are_the_recorded_ones` | oracle 字节就是记录的那几份 | 摘要换流式 | 留 |
169	| `test_every_provenance_pin_points_at_a_real_fixture_file` | 每条 provenance 钉的是仓里的夹具、输入记账门绿 | provenance 键序换 | 留 |
170	| `test_a_tampered_provenance_sha256_is_caught` | 改一处摘要要红 | 同上 | 留 |
171	| `test_a_grown_fixture_set_does_not_fail_this_check` | 样机集变大不许让逐条判据红 | 临时样机集的命名换 | 留 |
172	| `test_provenance_structure_of_the_four_skeleton_samples` | 四份骨架样本的 provenance 结构 | 键序换 | 留 |
173	| `test_collected_flag_does_not_imply_a_default_oracle` | collected 不等于有默认 oracle | 同上 | 留 |
174	| `test_matrices_are_well_formed_and_translation_is_at_3_7_11` | 矩阵良形、平移在 3/7/11 | 矩阵解析换 | 留 |
175	| `test_19.test_bytes_match_status_and_provenance_pins_the_fixtures` | 顶点那几份的字节/记账/provenance 钉对 | 摘要换流式 | 留 |
176	| `test_a_tampered_provenance_sha256_is_caught` | 改一处摘要要红 | 同上 | 留 |
177	| `test_buffer_index_is_the_pmx_vertex_number_and_world_differs_from_morph` | buffer 索引就是 PMX 顶点号、世界位移与 morph 偏移不同 | 顶点采样循环换容器 | 留 |
178	| `test_repeat_run_is_bit_identical_so_differences_are_state_not_noise` | 重复采集逐字节相同、换状态才不同 | 采集写出换幂等写 | 留 |
179	| `test_09.test_default_config_through_the_existing_fake_double` | 默认配置走既有假双写出那两个文件 | 假双的钩子实现换（同文件集） | 留（本模块只剩这 1 条，见 docstring） |
180	| `test_14.test_fixture_premise_is_a_bit_identical_twin_pair` | 夹具前提：孪生对逐位相同、C/R0/R1 与实测对 | 夹具读法换 | 留 |
181	| `test_sdef_correction_matches_mmd_truth_anchors` | SDEF 修正对得上真 MMD 的锚点（逐帧） | 求值公式换成等价的展开式（容差内） | 留 |
182	| `test_bdef2_twin_is_untouched` | BDEF2 孪生不受影响 | 蒙皮实现换 | 留 |
183	| `test_channel.test_committed_manifest_obeys_the_channel_discipline` + `test_invariant_catches_one_camera_key_added_to_a_model_motion` + `test_invariant_catches_a_new_unregistered_violation` | manifest 遵守通道纪律；两条反证（加一个相机键 / 去掉一条登记） | manifest 键序换；坏法只落在副本上 | 留 |
184	| `test_known_violations_are_exactly_the_frozen_nine` | 已知违规就是冻结的那九条（两向） | 登记的键序换 | 留 |
185	| `test_camera_section_is_the_only_difference_for_the_nocam_pairs` | nocam 对只差相机段 | 生成器写键顺序换（差异点不变） | 留 |
186	| `test_nocam_pair_differs_only_in_the_ik_enable_bits` | nocam 对只差 IK 开关位 | 同上 | 留 |
187	| `test_camera_only_fixture_carries_the_real_camera_keys` | camera-only 夹具带真相机键 | 读法换 | 留 |
188	| `test_no_vmd_mixes_bone_keys_with_camera_keys` | 没有 VMD 混骨键与相机键 | 遍历顺序换 | 留 |
189	| `test_existing_camera_mixing_fixtures_are_byte_frozen` | 既有混装夹具被字节冻结 | 摘要换流式 | 留 |
190	
191	**本票留下的用例数：88**（80 4、c3c5 8、28 10、58 6、42 11、50 7、26 4、02_fixtures 14、13 7、19 4、09 1、14 3、channel 9）。
192	
193	### 七、这一轮删掉的（17 条）
194	
195	- `test_80.test_the_modules_listed_are_the_ones_that_need_the_real_assets`：判的是手写模块表 + 模块文本里有 `require_miku`（测试机器的结构，改一处 import 就红）。
196	- `test_28.test_the_sample_count_is_the_line_count_and_the_frames_are_self_consistent`：钉 `186` 行、`0..30`、那 24 个骨名（那次采集的计数）。
197	- `test_58.test_the_ingested_bytes_are_pinned_and_the_shape_is_v2`：同一族的计数与行形状，换一次采集就全红。
198	- `test_50`（3）：`test_the_reader_reports_the_recorded_record_counts`（fps/首骨名/各段键数）、`test_no_illegal_names_and_the_recorded_block_shape`（非规范块计数）、`test_the_short_variant_is_a_different_file_and_is_not_the_standard_piece`（字节数与 sha 是那两份样本的）。
199	- `test_26.test_vendor_refs_registers_the_harness_and_its_own_fetch_command`：读 `tools/vendor_refs.py` 的文本（源码锚点）。
200	- `test_02_fixtures`（2）：`test_camera_track_has_real_keyframes` 与 `test_ik_toggle_track_in_every_vmd`（钉 `[0,15,30]` 这个夹具设计）。
201	- `test_13.test_manifest_census_is_diagnostic_only`：只判 manifest 存在 + 有 fixtures 列表（空壳）。
202	- `test_19.test_record_shape_and_buffer_semantics`：buffer=0 / p 长度 3 / 骨架 6-7（那次采集的形状计数）。
203	- `test_09`（4）：`test_default_config_writes_exactly_the_two_old_files`（`写 2 个采样` 这句中文）、`test_vertices_all_writes_the_vertex_file_and_keeps_bones_identical`（`写 5 个顶点采样`）、
204	  `test_vertex_index_list_and_buffer_subset`（`[(0,0),(0,2)]*3` 的计数）、`test_missing_vertex_api_degrades_to_none_with_a_warning`（`没有 get_vertex` 这句措辞）。
205	- `test_channel`（2）：`test_generator_is_green_and_logs_the_registered_violations`（`[WARN] name: (registered historical violation:` 这句话）、
206	  `test_new_fixtures_are_declared_and_accounted`（`camera_keys: 3` 等计数）。
207	
208	### 八、两向对账（留下的用例 ↔ 它独占的事实）
209	
210	| 事实 | 唯一的守卫 |
211	|---|---|
212	| 真资产缺了要红、带取回路径、不 skip | `test_80` 的 3 条 |
213	| 资产 identity（本机 miku 就是 pin 的） | `test_80.test_the_real_miku_on_this_machine_is_the_pinned_one` |
214	| 新样机的形状（EOF / SDEF 孪生 / 五对只差一处 / manifest 列出 / 产品读得完） | `test_c3c5` 的 8 条 |
215	| 采集记账两向（census / v1 / pin / ingest 重建 / IK 语义） | `test_28` 的 10 条 |
216	| 归因对得上真 MMD（含污染窗口的牙） | `test_58` 4 条 + `test_42` 11 条 |
217	| 标准运动是失败不是 skip、不许入库、段记账、往返拒 | `test_50` 的 7 条 |
218	| 配方在盘上且被跟踪、验证器绿、改一字节被拒 | `test_26` 的 4 条 |
219	| 夹具字节（存在/魔数/校验器/提交==生成/严格解析/宽度/表情） | `test_02_fixtures` 的 14 条 |
220	| oracle 字节与记账（骨架 / 顶点） | `test_13` 7 条 + `test_19` 4 条 |
221	| 顶点采集的出口（假双默认那两个文件） | `test_09` 的 1 条 |
222	| SDEF 锚点 | `test_14` 的 3 条 |
223	| 通道纪律（manifest 不混骨/相机键、冻结的九条） | `test_channel` 的 9 条 |
224	
225	无人认领的用例：无（上表 88 条都在某一行的守卫里）。
(End of file - total 225 lines)

## 九、第三轮（裁定 A：一行一条用例）

**票 14：88 → 65 条**（80 4→3、c3c5 8→4、28 10→7、58 6→5、42 11→6、50 7→5、26 4→4、02_fixtures 14→10、
13 7→6、19 4→4、09 1→1、14 3→2、channel 9→8）。上表每一行现在正好挂一条用例。

删掉的两类：
- **内部写法反证**：28 的 `test_a_wrong_census_is_caught` / `test_a_v2_upgrade_of_a_v1_file_is_caught` / `test_a_silent_edit_anywhere_else_breaks_the_reconstruction`、
  58 的 `test_swapping_the_two_blocks_turns_the_criterion_red`、42 的 `test_a_short_matrix_is_red_by_name`、02_fixtures 的三条（坏样本 / 错宽度 / 空 morph）、
  channel 的 `test_invariant_catches_a_new_unregistered_violation`——坏法都是改副本里的一份记录/声明，红不证明不会误咬。
- **同族重复**：c3c5 四对「只差一位」的孪生（`test_sdef_vertex_is_really_sdef` 那条已含孪生形状）、42 的到达/膝盖/锚骨三条（`test_chain_poses_are_within_the_measured_bound` 一条含那三格）、
  50 的显式目录那条（`test_a_copied_tree_outside_the_repo_with_a_bogus_override_is_red` 是真跑一次的那条）、14 的 BDEF2 孪生、80 的显式 miku 那条。

### 十、注入表（参照物这一票的红证据）

| # | 坏法（只落在副本上） | 红输出要点 | 覆盖哪条留下的正控 |
|---|---|---|---|
| J5 | 副本资产树删掉 `assets/fixtures/ik-toggle-on.vmd` | `assets/fixtures and the file set just generated differ` | 02_fixtures `test_committed_assets_match_the_current_code`、`test_every_fixture_exists_and_is_nonempty`（同一条坏法的另一种说法） |
| J6 | 副本 `profiles/stable.json` CRLF→LF | `bare LF mixed in` | 61（票 15）——本票没有行尾判据 |
| J8 | 副本 `captures/…/ground_truth.json` 里改一个 sha256 | `provenance` 不成立、点名那份夹具 | 13 `test_every_provenance_pin_points_at_a_real_fixture_file`、19 `test_bytes_match_status_and_provenance_pins_the_fixtures`（2026-10-23 前跑过：`a tampered provenance sha256 is caught` 那条当时就是它的守卫，本轮把守卫删了、坏法留在票面） |

**交给票 16 的（本票没有产品级注入红的正控）**：
- 真 MMD 采集：42 的 `test_capture_pins_the_very_bytes_we_feed_the_evaluator` / `test_mmd_itself_reaches_in_the_window`、58 的 `test_our_evaluation_matches_the_ingested_real_mmd`——
  红要重跑 mmd_tools 回放（无人值守驱动真 MMD），本轮没跑；
- 真资产四分钟场景：26 的 `test_the_verifier_is_green_on_this_machine`（验证器要读整棵 voron 参考树，一次约 3 分钟）、50 的 `test_a_copied_tree_outside_the_repo_with_a_bogus_override_is_red`（真跑一次烘焙）；
- 便携包里的资产记账：09 / 14 / channel 的正控都读提交在盘上的字节，坏法（改一个字节）本轮没跑，形状与 J5 同类。
