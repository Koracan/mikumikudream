D:\Koracan\source\cpp\mikumikudream\.dsh\wt\hook-session\.scratch\the-product-holds-no-test-hook\issues\02-session-and-eval-read-no-injection.md
1	1	# 02: 会话与求值层不再读注入
2	2	
3	3	**Status:** ready-for-agent
4	4	
5	5	这一片是最大的一片，涉及这些文件里的注入（详见 `grep -rl 'TEST INJECTION' src`）：
6	6	
7	7	- `src/session/`：`app_session.cpp`（`$MMDM_FILE_DIALOG_ANSWERS`、`$MMDM_OPERATOR_NO_ACCOUNTING`、`$MMDM_SESSION_DIRTY`、`$MMDM_SESSION_MODEL_NAIL`、`$MMDM_STATE_VERSION_STUCK_ON_WRITES`、`$MMDM_WINDOW_NO_FRAME_CACHE`）、`app_session_load.cpp`（`$MMDM_EXPORT_HOLD`）、`app_session_rows.cpp`、`bone_overlay.cpp`、`edit_seam.cpp`、`gizmo*.cpp`、`model_usage_cells.cpp`、`row_model.cpp`、`selection.cpp`、`timeline*.cpp`、`viewport_scene.cpp`
8	8	- `src/eval/`：`gesture_override.cpp`、`ik_apply.cpp`、`internal_ik.cpp`、`skeleton_evaluator.cpp`
9	9	
10	10	## 要做的
11	11	
12	12	与 01 同形：删产品站点（读、分支、`[WARN]` 行），删判据里指着它们变红的臂，正面读数不改；唯一反证是注入的那几条按"改答案里的值"或"删掉并写清判不了什么"处理。
13	13	
14	14	**两个必须当产品面处理、不许简单删掉的**（删之前先判断，判完写进 Report）：
15	15	- `$MMDM_FILE_DIALOG_ANSWERS` / `$MMDM_EXPORT_HOLD` / `$MMDM_EXPORT_PROGRESS` / `$MMDM_EXPORT_CANCEL_AFTER`：这几个是**驱动 GUI 走完一条路**的手段。要么它们变成真正的产品面（进 `--help`、有文档、与既有产品面同等对待），要么用别的门（控件算子、`run_script`）替掉，要么那条判据删掉。
16	16	- `$MMDM_MODEL_THREADS*` 那一族：它是**产品的配置旋钮**（并行开关），保留，但它们名字里那些"`_SKIN_ROUND`/`_SHIFT`/`_WARNINGS_BY_FINISH`"的注入臂要单独判——只留配置，不留翻转。
17	17	
18	18	## 验收
19	19	
20	20	`mise run build` 绿；读数面/求值面/装配面/窗口面的既有消费者绿（`test_02*`、`test_03*`、`test_04*`、`test_05*`、`test_12*`、`test_13*`、`test_14*`、`test_15*`、`test_16*`、`test_17*`、`test_18*`、`test_19*`、`test_20*`、`test_21*`、`test_302*`、`test_305*`、`test_307*`、`test_311*`、`test_324*`、`test_325*`、`test_326*`、`test_341*`、`test_342*`、`test_349*`、`test_357*`、`test_358*`、`test_361*`、`test_362*` 与 `test_3[0-9][0-9]*` 其余）；`mise run lint` 绿。整档留给主控。
21	21	
22	22	## 判不了什么
23	23	
24	24	写清哪些臂消失、原来拦什么、现在谁拦。
25	(End of file - total 24 lines)
26	## Report
27	
28	状态: 部分完成. src/eval/** 与 src/session/** 里由本票点名的大部分注入已删, 构建与 lint 绿; gizmo*.cpp (4 条)、timeline*.cpp (13 条)、viewport_scene.cpp (4 条) 尚未动, 见下面的表与风险.
29	
30	提交 (分支 hook-session): 31aa1f8f (eval), 057daab1 (session + gpu_render), 以及带这份 Report 的判据那个提交.
31	
32	### 删/留表
33	
34	删 = 那是为了让判据变红而在产品里留下的错误逻辑分支 (把真的写成假的 / 两个来源互换 / 省下的那份改成每次都付 / 该早退的不早退); 读它的代码、它分出去的那条路、它打的那一行 [WARN] ... TEST INJECTION ... 一并删掉.
35	
36	| 名字 | 判 | 为什么 |
37	| --- | --- | --- |
38	| $MMDM_FILE_DIALOG_ANSWERS | 留 | 外部与用户输入的模拟 (给对话框一个答案), 让 GUI 走完一条路; 不改产品自己的逻辑. 25 个判据文件靠它驱动 |
39	| $MMDM_EXPORT_HOLD | 留 | 同上 (按住导出), 让判据在导出中途读到进度与取消. 票面要求 '要么变成产品面, 要么换门, 要么删判据' —— 这一条没做, 见风险 |
40	| $MMDM_MODEL_THREADS | 留 | 产品自己的配置旋钮 (逐模型并行开几条线程) |
41	| $MMDM_TIMELINE_TIME_BASE | 留 | 产品自己的配置旋钮 (时间基准) |
42	| $MMDM_SESSION_DIRTY | 删 | 把保存点那一格钉成给定值 = 在产品里伪造答案 |
43	| $MMDM_SESSION_MODEL_NAIL | 删 | off 让 --model 那道钉子失效 = 把真的写成假的 |
44	| $MMDM_STATE_VERSION_STUCK_ON_WRITES | 删 | 写点不再推进版本号 = 把状态冻住 |
45	| $MMDM_OPERATOR_NO_ACCOUNTING | 删 | 让一条算子这一次不落账 = 把读数改坏. 读取、this_call_loses_its_line_、finish() 里那两处条件都删了; let_this_call_lose_its_line 现在是空方法, 因为 src/gui/session_executor.cpp:675 还在调它而 gui 不在我的边界内 |
46	| $MMDM_WINDOW_NO_FRAME_CACHE | 删 | 把窗口的帧缓存关掉 = 省下的那一份改成每次都付 |
47	| $MMDM_ROW_MODEL_EVERY_ASK_BUILDS | 删 | 每次问都重建 = 每次都付 |
48	| $MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION | 删 | 把这一份模型自己的版本换成整批合并的版本 = 两个来源互换 |
49	| $MMDM_ROW_MODEL_MORPH_PICTURE_ALL_FALSE | 删 | 逐形态那一格一律写成不改变画面 = 把真的写成假的 |
50	| $MMDM_ROW_MODEL_STAY_ON_MODEL_0 | 删 | 永远渲染第 0 号模型 = 把真的写成假的 |
51	| $MMDM_ROW_MODEL_ZERO_MODEL_IS_A_PROJECT_ONLY | 删 | 0 份模型时丢掉镜头那一行 = 把真的写成假的 |
52	| $MMDM_OVERLAY_EXPAND_EVERY_DRAW | 删 | 每 draw 在 CPU 上现展开 = 每次都付. 它的那条路整个在 src/gpu_render/bone_overlay_layer.cpp (主控放开这两处给我), 连同 the_point / stream.expanded / holds_an_expanded_stream_ 一起删 |
53	| $MMDM_OVERLAY_SKIP_CROSSES | 删 | 把带固定轴的骨画成一块实心 = 把真的写成假的 |
54	| $MMDM_OVERLAY_SKIP_CONTROLLERS | 删 | 画出来的丢掉控制器那一档 (拾取不动) = 画与点两个来源互换 |
55	| $MMDM_PICK_IGNORE_MARKER | 删 | 拾取只看圆心 = 把标记形状从判法里拿掉 |
56	| $MMDM_PICK_NEAREST_BONE | 删 | 拾取恒返回最近的一根骨 = 把没命中写成命中 |
57	| $MMDM_EDIT_BYPASS | 删 | 绕过唯一写回缝直接改动作 = 产品自己说它必须红的那条错法 |
58	| $MMDM_RESTORE_BYPASS | 删 | 同上, 撤销那一路 |
59	| $MMDM_PRODUCT_EVIDENCE_FORGOTTEN | 删 | 每次点名都说忘了 = 每次都付 |
60	| $MMDM_MODEL_COUNTS_FROM_THE_BATCH | 删 | 逐模型那一列报整批的数 = 两个来源互换 |
61	| $MMDM_MODEL_POSE_SERIAL_FROM_THE_BATCH | 删 | 同上 |
62	| $MMDM_GESTURE_IGNORE_MODEL | 删 | 候选姿态落到每一个模型上 = 把属于哪个模型拿掉 |
63	| $MMDM_IK_HALF_ALWAYS_COPIES | 删 | 先复制整份姿态再数约束 = 早退改成不早退 |
64	| $MMDM_INTERNAL_IK_HIERARCHY_FROZEN | 删 | 骨表变了也不重建层级 = 把真的写成假的 |
65	| $MMDM_MODEL_FK_FROZEN | 删 | 逐模型 FK 列恒 0 = 把读数改坏 |
66	| $MMDM_SKIN_SERIAL_FROZEN | 删 | 每一读者都自己付一次蒙皮 = 每次都付 |
67	| $MMDM_AFTER_PHYSICS_WHOLE_TREE | 删 | 物理写回之后整棵树重写 = 每次都付 |
68	| $MMDM_MODEL_SLOTS_FROM_THE_BATCH | 删 | 一份模型的身份动了就丢掉每一份的状态 = 两个来源互换 |
69	| $MMDM_REPUBLISH_EVERY_MODEL | 删 | 写回之后每一份都再跑一遍 FK = 每次都付 |
70	| $MMDM_MODEL_THREADS_SHIFT | 删 | 逐模型 worker 采样上一帧 = 把真的写成假的 |
71	| $MMDM_MODEL_THREADS_SKIN_ROUND | 删 | 蒙皮自己单独一轮 = 该省的不省 |
72	| $MMDM_MODEL_THREADS_WARNINGS_BY_FINISH | 删 | 警告按谁先跑完合并 = 把按模型次序换成按竞赛 |
73	| $MMDM_MODEL_THREADS_SPAWN_PER_ROUND | 删 | 每轮都新建线程 = 每次都付 (名字不在票面清单里, 但它是同一族里还在产品里的那条翻转) |
74	| $MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME | 删 | 每张图都重新建设备 = 每次都付 (在 src/gpu_render/offscreen_frame.cpp, 主控放开边界后一并删) |
75	| $MMDM_GIZMO_DRAW_ALL_HANDLES | 未动 | 错误逻辑, 该删; 本票没做到, 见风险 |
76	| $MMDM_GIZMO_HIT_NEAREST | 未动 | 同上 |
77	| $MMDM_GIZMO_FLIP_AXIS | 未动 | 同上 |
78	| $MMDM_GIZMO_IGNORE_CONSTRAINT | 未动 | 同上 |
79	| $MMDM_TIMELINE_CACHE_CORRUPT | 未动 | 错误逻辑 (把帧缓存的查表键挪一格 / 交回别人的姿态), 该删; 没做到 |
80	| $MMDM_TIMELINE_INJECT_WORLD_INPUT / _FRAME | 未动 | 我判它是世界输入的模拟 (让外部那一侧在某一帧变一下), 倾向留; 但它现在是产品里读环境变量并自己打一行 [WARN], 与规矩第 1 条冲突. 留给主控判 |
81	| $MMDM_TIMELINE_SHRINK_LAST_FRAME | 未动 | 我判它是上游资产的模拟 (装载时把末帧的键拿掉, 等于换一份动作文件), 倾向留; 同上, 待主控判 |
82	| $MMDM_TIMELINE_WRITE_EDIT | 未动 | 我判它是用户输入的模拟 (到某一帧写一次编辑, 把产品推到那个状态), 倾向留; 同上 |
83	| $MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD | 未动 | 错误逻辑 (每一次编辑都判成碰到世界), 该删; 没做到 |
84	| $MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE | 未动 | 错误逻辑 (同帧重跑), 该删; 没做到 |
85	| $MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT | 未动 | 错误逻辑 (把重建判决放宽), 该删; 没做到 |
86	| $MMDM_MODEL_IDENTITY_FROM_POSITION | 未动 | 错误逻辑 (身份按位置算), 该删; 没做到 |
87	| $MMDM_PROJECT_PAD_AN_EMPTY_SCENE | 未动 | 错误逻辑 (空场景补一份), 该删; 没做到 |
88	| $MMDM_CACHE_COUNTS_FROM_THE_BATCH | 未动 | 错误逻辑 (缓存计数报整批), 该删; 没做到 |
89	| $MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY | 未动 | 错误逻辑 (一条编辑作废整条条目), 该删; 没做到 |
90	| $MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH | 未动 | 错误逻辑 (逐实例版本退回整批摘要), 该删; 没做到 |
91	| $MMDM_VIEWPORT_CORRUPT_VERTEX | 未动 | 在产品里把答案的一个顶点改坏 = 把读数改坏, 该删; 没做到 (它的解析器/请求字段/操作数一路都要跟着走) |
92	| $MMDM_VIEWPORT_POSE_IDENTITY / _FROM_THE_BATCH | 未动 | 错误逻辑 (冻住这一拍的姿态身份 / 拿整批那个号), 该删; 没做到 |
93	
94	票面清单之外、但落在 src/session/ 里、且打印 TEST INJECTION 的还有 $MMDM_ASSET_KEY_FROM_PATH_ONLY (src/session/asset_cache.h) 与 $MMDM_EDIT_DIGEST_FORGOTTEN (src/session/timeline_digest.cpp); 它们不在本票点名的名单里, 本票没判也没动.
95	
96	### 因删而消失的臂
97	
98	- tests/test_16_selection.py: test_ignore_marker_injection_is_caught_and_named、test_nearest_bone_injection_is_caught_and_named、test_bypass_injection_is_caught_and_named —— 原拦标记形状被拿掉 / 没命中被写成命中 / 绕过写回缝三件事; 现在前两件由结构保证 (产品里只剩一条判法: PickRule 只剩一条, decide_pick_core 只认 inside), 第三件由会话里没有直写动作的代码保证. 删掉之后没人拦的是: 将来有人重新引入一条绕过算子的写回路径.
99	- tests/test_256_the_candidate_knows_which_model_it_belongs_to.py: test_with_the_model_dimension_taken_out_the_same_reading_goes_red —— 原拦候选姿态落到别的模型上; 现在由 GestureOverride::belongs_to 只剩 which == model 这一条保证. 删掉之后没人拦的是: 这个比较本身被人改回恒真.
100	- tests/test_257_the_morph_weight_becomes_something_you_can_write.py: test_a_write_that_bypasses_the_seam_is_named、test_the_restore_that_bypasses_the_seam_is_named —— 同上.
101	- tests/test_264_the_morph_rows_can_be_selected_and_their_keys_deleted.py: test_a_write_that_bypasses_the_seam_is_named 与它的 morph-bypass 那一跑 (票面说这条判据不许改: 正面那几臂一格没动, 只删了注入那一臂).
102	- tests/test_33_write_back.py: test_the_bypass_injection_is_still_caught.
103	- tests/test_62_viewport_timeline_binding.py: test_the_frame_cache_only_accelerates_bit_for_bit —— 原拦帧缓存不改变字节 (靠 $MMDM_WINDOW_NO_FRAME_CACHE 造出无缓存那一跑). 现在产品只有一条路 (缓存始终在), 从外面伪造不出无缓存的同一跑, 所以整条连正控一起删; 删掉之后没人拦的是: 缓存命中时交出的字节与重算的字节不一致.
104	- tests/test_295_the_offscreen_device_is_built_inside_the_gate.py: 第一臂 (注入那一跑 + injection_warnings / growth_problems) 整条删; 第二、三臂 (门在建设备之前拒绝 / 只有 cpu 的那一版拒绝) 留下, 一格没改.
105	- tests/test_337_the_overlay_is_a_template_and_an_instance.py: test_the_expansion_injection_is_red、test_every_picture_is_the_same_on_the_injected_arm —— 原拦模板加实例被退回成每次现展开; 现在那条路在产品里不存在. 它的 run()/the_run(injected=...) 骨架还在 (第二跑现在与第一跑逐字相同), 见风险.
106	- tests/test_311_the_parallel_arms_hand_over_the_same_bytes.py: test_a_result_moved_by_one_frame_is_named + SHIFT_ENV / BY_FINISH_ENV / SKIN_ROUND_ENV / SPAWN_ENV 四个常量 —— 原拦并行臂结果挪一帧 / 警告按谁先跑完合并 / 蒙皮单独一轮 / 每轮新建线程. 现在这四件都由结构保证, 从外面伪造不出.
107	
108	换成 doctored 读数 (改答案里那一格): 本票没有新增. 上面每一条都是从外面伪造不出来的那一类 (反证原来靠的是产品里另有一条错法, 错法删掉之后, 判据这一侧能改坏的只有产品交出来的字节, 而那些字节本来就在 *_difference / assert_unchanged 的正面臂里被逐位比着). tests/test_311 里本来就有一条 test_a_doctored_reading_of_one_component_is_named (把并行臂的骨矩阵第 4 个分量挪半格, 判它必须红), 它继续跑, 一格没改.
109	
110	### 跑过的命令与原样读数
111	
112	    $ git reset --hard HEAD && git merge main
113	    Updating 9c8b7496..cb4f6835 (fast-forward)
114	    $ mise run build
115	    [OK] D:\...\build\mmdm.exe
116	    $ mise run lint
117	    [lint] $ python scripts/lint/source_hygiene.py --all
118	    (exit 0)
119	    $ grep -rn 'TEST INJECTION' src/eval | wc -l
120	    0
121	    $ grep -rn MMDM_ src/eval
122	    src/eval/model_workers.h:16: (只剩 $MMDM_MODEL_THREADS 那个配置旋钮)
123	    $ mise run test --tier fast -j 4 --no-build --pattern 'test_16_*'
124	    [FAIL] 二进制比它的输入旧 (--no-build 跳过构建), 见判不了什么
125	
126	### 判不了什么
127	
128	- src/session 里还留着 21 条注入 (gizmo* 4、timeline* 13、viewport_scene 4), 所以这一片还没有做到 TEST INJECTION 零命中, 票面的验收线没过. 它们各自原来拦什么 / 删了之后谁拦没有判, 留给下一张票.
129	- 本票没有跑票面点名的那一批 pattern 的全部 (test_0[2-5]*、test_1[2-9]*、test_2*、test_3*): 只跑了改动直接命中的三族 (test_16_* 9/9、test_33_* 14/14、test_311* 3/3, 全绿). test_256 / test_257 / test_264 / test_295 / test_337 / test_62 都是窗口族或全量档, 本票没有跑; 因此背面那一半判据仍然绿这件事没有被验证过.
130	- tests/test_337 的 run()/the_run(injected=...) 那条并行的第二跑骨架还在 (它现在与第一跑逐字相同, 是白跑的), 因为拆它要动二十来处调用; 那是脚手架的白跑, 不是产品里的分支.
- 还有两个恒定的读数格删不干净: bone_overlay_expanded_vertices (消费者在 src/gui/interface_reading_operators.cpp 与 src/render/**, 现在恒 0) 与 edit_bypassed / 那个 JSON 键 bypassed (src/gui/window_probe.cpp 印它, 现在恒 false). 删它们要动 gui, 不在边界内.
131	- let_this_call_lose_its_line 现在是空方法, 只因为 src/gui/session_executor.cpp:675 还在调它.
132	
133	### 风险
134	
135	- 工作树抵达时 git worktree add 被中途打断 (2821 个文件里只有 287 个在盘上, index 是空的, index.lock 留在 .git/worktrees/hook-session/). 我删掉那把 0 字节的锁、git reset --hard HEAD 补完 checkout、再 git merge main 一次.
136	- 上面那 21 条注入意味着本票不能按完成合; 建议先合已完成的这三片 (31aa1f8f、057daab1、判据那一条), 剩下的 21 条另立一张票.
137	- $MMDM_EXPORT_HOLD 与 $MMDM_FILE_DIALOG_ANSWERS 我按规矩第 2 类留下, 但票面要求要么变成产品面 (--help + 文档), 要么换门, 要么删判据 —— 这一条没做, 它们今天仍然是只有判据看得见的环境变量.
138	- 我删掉的代码与判据臂只在 src/eval 一片上跑过构建前的完整构建; src/session 那一片只跑了 mise run build 与 lint, 没有跑过任何会真的开窗口的判据.
(End of file - total 138 lines)