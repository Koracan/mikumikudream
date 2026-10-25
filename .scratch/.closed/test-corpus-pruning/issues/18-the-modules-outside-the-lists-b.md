# 18: 清单外的模块，过一遍新哲学（B 组）

**What to build:** 第四刀只覆盖了票 07~15 点名的模块。这一票把**清单外**的那批模块（本组 24 个，合计约 310 条用例）按同一把尺子过一遍：误咬表四列、每行一条正控、答不出就删、产品级反证才留。

**Blocked by:** 07~15.

**Status:** done

- [x] 每个模块给出「它拦哪 N 件真实会出错的事」清单，N 远小于今天的用例数
- [x] 每条留下的用例有一行四列判词（用例 / 事实 / 一次合法的改动 X→Y 而它仍绿 / 留删）；答不出的已删
- [x] 每个事实只留一条正控；内部写法的反证删掉，产品级反证可留一条
- [x] 每条留下的正控有一次真实注入的红（§四；做不到的五条逐条写明理由交票 16，见 §六）
- [x] 削过的模块各留一行 docstring；整份删的不留（整份删的模块：无）
- [x] 快档整档绿（dirty=no）、全量档窄跑（test_62）绿、自检档（本组六个自检模块）绿；贴读数路径

本组模块（24 个，全部按本票的尺子过过一遍）：

- `tests/test_117_the_real_time_criteria_and_their_anchors.py`
- `tests/test_11_cli_closure.py`
- `tests/test_121_the_digest_operator.py`
- `tests/test_125_the_readings_are_their_own_operators.py`
- `tests/test_132_typed_operator_parameters.py`
- `tests/test_141_the_fixture_the_judgment_assumes.py`
- `tests/test_150_the_view_state_names_are_operators.py`
- `tests/test_153_the_session_frame_and_its_device.py`
- `tests/test_154_the_display_switches_are_operators.py`
- `tests/test_158_the_source_read_audit.py`
- `tests/test_186_the_probe_takes_a_script.py`
- `tests/test_24_camera_interp_byte_order.py`
- `tests/test_29_tda_miku_full_character.py`
- `tests/test_35_inserted_curve_rule.py`
- `tests/test_62_viewport_timeline_binding.py`
- `tests/test_71_environment_boundary.py`
- `tests/test_77_rewind_and_the_layer.py`
- `tests/test_84_api_json_documents.py`
- `tests/test_92_kill_and_the_control_class.py`
- `tests/test_io_vmd_curve_semantics.py`
- `tests/test_run_all_cold_start_budget.py`
- `tests/test_run_all_foreign_binary.py`
- `tests/test_run_all_lock.py`
- `tests/test_run_all_tiers.py`

## Comments

落账：分支 `pass5-3`（用户口径里的 `pass5-b`；本工作树 `.dsh/wt/prune-d3` 上已有的名字），基于 main `66108bdf`，本票一个提交。

快档整档（干净树）：`mise run test --tier fast --no-build -j 3` 绿 —— 读数 `build/test-results/20261023T172353Z-fast-j3.txt`
（head `426d3f95`，dirty=no，branch=pass5-3，verdict `green`，`counts: cases=2109 passed=2109 failed=0 errored=0 skipped=0 unknown=0`，
elapsed=634.9s，perf=1；not-run 那一格：full tier 244 cases、self-test tier 410 cases）。

全量档窄跑（本组唯一的全量档模块 `test_62`）：`mise run test --tier full --no-build --pattern test_62_viewport_timeline_binding.py -j 2` 绿 ——
`build/test-results/20261023T172436Z-pattern-j2.txt`（head `426d3f95`，dirty=no，verdict `green`，`counts: cases=15 passed=15 failed=0 skipped=0 unknown=0`）。

自检档整档：`mise run test --tier self-test --no-build -j 3` —— `build/test-results/20261023T173203Z-self-test-j3.txt`
（head `426d3f95`，dirty=no，`counts: cases=410 passed=409 failed=1 errored=0 skipped=0 unknown=0`）。唯一那条红是 §六.2 记的
**本票之前就有**的那一条（`test_run_all_cold_start_budget.BudgetTableShapeTest.test_every_window_module_is_covered_and_every_budget_is_a_real_module`，
起因是 HEAD 上 `tests/test_67_help_is_visible.py` 没有 `WINDOW-MODULE:` 标记而 `window_ledger.py` 还留着它的两行，两个文件都不在本票射程）；
本组六个自检模块的其余 29 条全绿（窄跑 `build/test-results/20261023T165936Z-pattern-j3.txt` 是那六个数自己的读数，29/30）。

这三个读数都在 `426d3f95`（本提交的前一版）上取；随后只把这三行落进票面并 amend，产品与用例一个字节没动，所以没有重跑。

### 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下的条数）

口径：一行一条**事实**（一件真实会出错的事），N 是事实数而不是用例数；留下那一列是本票削完的用例数。

| 模块 | 事实（每一条都是「哪种坏法会让它红」） | 今天 | 事实 | 留下 |
|---|---|---|---|---|
| `test_117_the_real_time_criteria_and_their_anchors` | ①实时预览真的在跑（beat 计数、交接批身份、交接次数、游标与世界帧不动）②实时预览下世界帧==游标帧 ③导出预览下只动游标不带世界（两格可以不等）④同一个脚本在两条入口臂上，导出状态的 evidence 五格逐格相同 ⑤两条臂各在自己的副本里（交接的批不同） | 11 | 5 | 6 |
| `test_11_cli_closure` | ①两条前端跑同一个算子产出的字节逐字节相同 ②三条算子都在 CLI 的算子表里 ③一条越界的旗在两条前端上同码同句、不留产物 ④示例脚本那条 mise file task 真的跑出非空产物 | 17 | 4 | 4 |
| `test_121_the_digest_operator` | ①三个 scope 的摘要==同跑另一条前端交给同一消费者的值 ②同一请求两遍同一个值 ③一次真实编辑改变全部三个 scope ④闭集外的 scope 具名拒并列出合法值 ⑤阶段账只把 edit_digest 记在点了它的那一段 ⑥普通答案不带 digest_* 三格 | 9 | 6 | 6 |
| `test_125_the_readings_are_their_own_operators` | ①四条读数各自的名字就是它的 face ②state 文档每一格只属一条读数（两向）③出口报出它们、answer_carries_data、visible ④空会话的 state 两条前端同一份文档 ⑤每条读数只带自己那一族的格 ⑥点一条读数只付它那一笔工作 ⑦点到的工作真做、且一次 ⑧关于帧的摘要带帧、edit_data 那一臂不带 ⑨两条前端同一批格子同值 ⑩信封里的 state 不带族格 | 13 | 10 | 10 |
| `test_132_typed_operator_parameters` | ①四个前端各自真的答了 ②一个类型不符的值在四个前端同码同句、点名参数与类型 ③类型在选执行路径之前问（两条路同一答复）④被拒的调用什么都没动 ⑤被测参数在声明里是 switch ⑥三种拼法在四个前端同码同句 | 8 | 6 | 6 |
| `test_141_the_fixture_the_judgment_assumes` | ①判别骨与对照骨的 own key 逐位相同（那条对照成立的前提）②那份 key 走逐步 float32 归一化与双精度归一化差 2 ulp（判别力的前提） | 3 | 2 | 2 |
| `test_150_the_view_state_names_are_operators` | ①出口（两份并集）报三个名字 ②三张参数表逐格（ways/context/写不写编辑数据/参数名/类型/必填/闭集）③九条臂在两条路上同码同句、且都是具名拒绝 ④语言那一格真的移动且留在移动后的值 ⑤面板是真开关 ⑥不动撤销栈与存盘点 ⑦工程文件逐字节不变 | 15 | 7 | 12 |
| `test_153_the_session_frame_and_its_device` | ①一条请求一张图，答案登记的三格与盘上对得上 ②尺寸是宿主画布、四角背景色、非背景像素>0 ③跟着会话的帧（同一请求两遍同一张）④会话的视图相机（导航之后就是编辑器那台）⑤读一次不动会话二十六格、世界停在会话帧 ⑥会话那一路读会话自己的显示格 ⑦render_device 那一格（缺省/可选/具名拒/不进工程）⑧render_frame 的两条路与九个参数各自的适用域 ⑨会话那一路按名拒只属无头那跑的七个参数 ⑩命令行 gpu 具名拒、三个显示开关收得下 | 24 | 10 | 14 |
| `test_154_the_display_switches_are_operators` | ①出口报两个名字 ②会话那一路的三格表 ③无头那一路三个 pin 的适用域 ④四次按键各自读回三个开关 ⑤两条具名拒绝 ⑥不是编辑（六格不动、账每次按键一行）⑦六条无头臂各落一张图、像素按各臂的开关取值 ⑧什么都不点==全点 on 的字节 ⑨gizmo=off 收得下 | 19 | 9 | 12 |
| `test_158_the_source_read_audit` | ①读 src/ 的用例让整跑红并点名模块/文件/行（默认档、自检档、全量档、--pattern 四条路各一次）②去掉那一行同一假仓库转绿 ③读 tests/ tools/ i18n/ vendor/ build/ 与临时目录不红 | 6 | 3 | 6 |
| `test_186_the_probe_takes_a_script` | ①只收文件：不存在的路径是具名拒绝、一行 [STEP] 都没有 ②脚本抛异常不被吞（非零，异常前那条调用仍报一行）③一条被拒的调用报 ok=0 / status=refused ④没有输入时具名拒绝、什么都没跑 | 10 | 4 | 4 |
| `test_24_camera_interp_byte_order` | ①真产物里 X 那一组落在 4 个连续字节（转置读法会散成 0/6/12/18）②那块按 (x1,x2,y1,y2) 读出来是 (0,127,127,0) ③我们写侧六组按 mmd_tools 顺序打包 ④写→读互为逆（io 自检） | 8 | 4 | 4 |
| `test_29_tda_miku_full_character` | ①显式给了目录却没有模型时不回落、红并点名 ②这支模型不能被提交（.dsh 被忽略）③身份行就是这支模型 ④每根骨读到、矩阵有限 ⑤十条 IK 与那两个 40 / 两个 3 读对 ⑥每个顶点都蒙皮 ⑦夹具动作驱动左腿链而别的链不动 ⑧没有步进器时刚体没被假装没有 | 12 | 8 | 8 |
| `test_35_inserted_curve_rule` | ①那条对照不空（源文件两条曲线不同、都不是默认）②折叠与编辑插入的同一个键拿到逐位同一块曲线（且等于右邻） | 2 | 2 | 2 |
| `test_62_viewport_timeline_binding` | ①视口尺寸就是控件尺寸 ②装配的 aspect 与相机==viewport_dump ③擦洗真的改字节、控件跟着 ④跳到 n==走到 n、回去也回到 n ⑤帧缓存只是加速 ⑥播放推进会话、视口与时间轴跟上 ⑦到末帧停 ⑧可见范围跟着活范围 ⑨真资产跟随 ⑩编辑/undo/redo 在同一个帧上重组 ⑪越界帧具名拒 ⑫无头下要真上传账具名拒 ⑬帮助==入口声明（两向）⑭真窗口上传跟随、新工程清空 ⑮上传账答出这一拍重建了什么 | 25 | 15 | 15 |
| `test_71_environment_boundary` | ①留下一个键的模块让整跑红并点名键与模块 ②把键都放回去的模块绿 ③真树里那两个 exec 采集器的模块不留下键 | 4 | 3 | 3 |
| `test_77_rewind_and_the_layer` | ①往回溯那一步报 world_rewound、world 12→8、同帧字节不改、物理仍在推进 | 3 | 1 | 1 |
| `test_84_api_json_documents` | ①语言集==目录自己声明的那一份 ②真目录每行三格 ③两格的目录被拒并点名行号 ④文本列不被当成语言 ⑤缺目录被拒并点名路径 | 8 | 5 | 5 |
| `test_92_kill_and_the_control_class` | ①控制类答复不带会话读数与 window 块 ②kill 的三种结局（0/1/2）与 ok 那一格 ③control 块（killed/cleared/abandoned）在「什么都没跑」「被拒」「杀了」三种情形下的值 ④窗口线程卡住时 status 与 kill 仍由 wire 线程答 ⑤status 点名正在跑的那一条 ⑥无人等待的那一条不跑、也不被丢掉 ⑦杀完窗口又答话 ⑧被清掉的排队请求各拿到具名拒绝 ⑨取消停在下一个进度边界、不落产物、不粘到下一次 ⑩没人要杀时长循环跑到底 ⑪两种信封对 ok 读法相同 ⑫两次发送死亡各自具名与计数、都计入 dropped | 47 | 12 | 34 |
| `test_io_vmd_curve_semantics` | ①翻转块按我们的读法不是线性（帧 15 离 45 度 3 度以上） | 2 | 1 | 1 |
| `test_run_all_cold_start_budget` | ①预算表自身没毛病（模块真在、非负整数、理由非空、宿主一侧一致）②自声明起窗口的模块集合与预算表两向相等 ③宿主分布表与预算表两向一致 ④冷启真的数在进程缝上（一串读数只起一次窗口）⑤越预算落 no-verdict 并点名模块 | 16 | 5 | 5 |
| `test_run_all_foreign_binary` | ①跑了本配置不是目标的产物→那一模块记 not-run（不判红）、同跑别的模块仍 pass ②没人跑的多余产物不影响整跑 | 3 | 2 | 2 |
| `test_run_all_lock` | ①第二份独立整跑启动即被拒（rc=2、点名锁与持有者）②持锁者的后代带标记放行 ③死 pid 的锁被接管 | 4 | 3 | 3 |
| `test_run_all_tiers` | ①快档不收全量档模块并在 not-run 里报出 ②全量档收它 ③注入一个档位时 not-run 按声明顺序报出两个桶 ④注册表里每个模块真在、理由非空 ⑤真树 --list 的条数==发现到的用例数 ⑥三档两向覆盖整个 tests/ ⑦自检档那一跑不报 not-run ⑧标记与注册表两向 ⑨后缀不影响收集 ⑩默认 pattern 被拒且不写读数 ⑪更窄的 pattern 不被拒 | 29 | 11 | 11 |

本票合计 298 → 176（−122）。整份删的模块：无。自检档模块（`test_71`、`test_158`、`test_run_all_cold_start_budget`、`test_run_all_foreign_binary`、`test_run_all_lock`、`test_run_all_tiers`）里那五条结构判据一条没少、没减弱：三档双向覆盖（`ThreeTiersCoverEverythingTest`）、注册表两向（`RegistryMustBeRealTest` / `SelfTestMarkerAndRegistryTest` / `BudgetTableShapeTest` / `HostDistributionTableTest`）、判据不读源码（`test_158` 全族）、scratch 单落点与分块（不在本组模块里，未动）。

### 二、误咬表（每条留下的用例一行；176 行 = 176 条用例）

第三列是**一处具体的、合法的产品改动**（改一处写法 / 实现 / 布局），它仍然绿。给不出这样一处改动的用例已删（§三）。

#### `test_117_the_real_time_criteria_and_their_anchors`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheRealWindowInTheRealTimePreviewTest.test_the_premise_is_the_real_time_preview_on_a_real_window` | 这一跑站在实时预览上：preview 格、装了模型与动作、widget 读数里有视口帧 | 起窗口时先建视图再开会话（顺序换，同一局面） | 留 |
| `TheRealWindowInTheRealTimePreviewTest.test_the_real_time_preview_keeps_running_by_its_named_readings` | 站着不动时世界在推进：beat 计数>0、交接批身份变了、交接次数长了、游标与世界帧不动 | 心跳从定时器换成事件投递驱动（同读数） | 留 |
| `TheRealWindowInTheRealTimePreviewTest.test_the_world_keeps_going_on_the_frame_the_cursor_stands_on` | 实时预览下世界帧==游标帧 | 世界帧改在推进之后回写（同一帧号） | 留 |
| `TheRealWindowInTheRealTimePreviewTest.test_in_the_export_preview_the_two_cells_may_differ_and_are_reported_as_they_are` | 导出预览下只动游标不带世界：两格不等、世界留在原帧 | 游标与世界的两条更新路径调换先后（同结论） | 留 |
| `TheProductDoesNotDependOnTheCopyTest.test_the_named_evidence_is_bit_for_bit_the_same_in_the_export_state` | 两条入口臂在导出状态下 evidence 五格逐格相同 | evidence 从每次现算换成复用同一份装配缓存 | 留 |
| `TheProductDoesNotDependOnTheCopyTest.test_the_two_arms_really_are_two_worlds` | 两条臂各在自己的副本里交接不同的批（前提：不是同一个值） | 副本目录命名换（仍是两批不同字节） | 留 |

#### `test_11_cli_closure`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `OperatorDualPathTest.test_collapse_writes_the_same_vmd_on_both_fronts` | CLI 与 Python 出口跑同一算子得到逐字节同一份 VMD | 两个前端的参数解析换成一页声明表（同参数名） | 留 |
| `OperatorDualPathTest.test_the_three_operators_are_all_in_the_cli_registry` | --help 的算子表列出 fk_to_ik / ik_takeover / collapse | 算子表由声明渲染（同三个名字） | 留 |
| `FailureCodeParityTest.test_flag_scope_refusal_is_code_2_with_the_same_text_on_both_fronts` | 一条越界的旗在两条前端上退出码相同、那句拒绝逐字相同、不留产物 | 那句拒绝改由一处共享函数生成（同码同句） | 留 |
| `ExampleScriptTest.test_the_task_entry_runs_the_same_script` | mise 那条 file task 真的跑同一份脚本并落一份非空产物 | 任务入口从进程内调用换成起一个子进程（同产物） | 留 |

#### `test_121_the_digest_operator`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheDigestOperatorTest.test_the_three_scopes_are_the_values_today_produces` | 三个 scope 的摘要==同跑另一条前端（timeline_dump）交给同一消费者的值 | 摘要从一次拷贝改成流式读（同一批字节） | 留 |
| `TheDigestOperatorTest.test_the_same_request_twice_is_bit_for_bit_the_same` | 同一请求两遍给同一个值 | 摘要缓存策略换（不改值） | 留 |
| `TheDigestOperatorTest.test_one_changed_byte_changes_every_scope` | 一次真实编辑之后三个 scope 的摘要都变 | 摘要覆盖面从导出缓冲换成视图（同一批字节） | 留 |
| `TheDigestOperatorTest.test_an_unknown_scope_is_refused_and_the_closed_set_is_named` | 闭集外的 scope rc=2、点名它、并列出三个合法值 | 闭集校验换成表驱动（同 rc、同三个名字） | 留 |
| `TheDigestOperatorTest.test_the_phase_ledger_counts_it_inside_that_bracket_only` | 只有点了摘要的那一段把 edit_digest 计数 +1（改不动数据的命令 0） | 阶段计数点从算子入口挪到实际计算处（同计数） | 留 |
| `TheDigestOperatorTest.test_the_ordinary_answer_carries_none_of_those_cells` | 普通答案不带 digest_scope / digest_value / digest_frame 三格 | 答案装箱换成另一个序列化实现（同格子集） | 留 |

#### `test_125_the_readings_are_their_own_operators`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheReadingDeclarationIsOneTableTest.test_the_declaration_has_exactly_four_readings_and_each_has_a_face` | 声明表把四条读数各自的名字当自己的 face | 声明表从 TSV 换成 JSON（同格子） | 留 |
| `TheReadingDeclarationIsOneTableTest.test_every_cell_of_the_state_document_belongs_to_exactly_one_reading` | state 文档的每一格只属于一条读数（两向） | 声明表的读法换成一次表解析（同归属） | 留 |
| `TheReadingDeclarationIsOneTableTest.test_the_exit_reports_those_faces_and_their_data_declaration` | --api-json 报出四条读数、answer_carries_data=true、visible | 出口从模板渲染换成数据序列化（同格） | 留 |
| `TheReadingsAnswerThroughTheOperatorFaceTest.test_the_state_reading_answers_on_a_session_with_nothing_loaded` | 空会话下 state 读数与脚本入口答同一份文档（has_session=false） | state 装配换成复用同一个结构体 | 留 |
| `TheReadingsAnswerThroughTheOperatorFaceTest.test_each_reading_answers_with_exactly_its_own_family` | 每条读数只带自己那一族的格、不串族 | 答案装配从逐格追加换成一次映射（同格子集） | 留 |
| `TheReadingsAnswerThroughTheOperatorFaceTest.test_naming_a_reading_pays_for_that_family_s_work_and_nothing_else` | 点一条读数只付它那一笔工作（别的昂贵阶段 0 次） | 阶段记账从计数器换成采样（同计数） | 留 |
| `TheReadingsAnswerThroughTheOperatorFaceTest.test_the_named_work_is_really_done_and_once_per_request` | evidence / appearance / digest 的读数非空、且各只算一次 | 摘要与批装配各只保留一份实现（同值、同一次） | 留 |
| `TheReadingsAnswerThroughTheOperatorFaceTest.test_the_digest_arm_about_a_frame_carries_the_frame_it_is_about` | 关于帧的摘要带 digest_frame==会话帧；edit_data 那一臂不带那一格 | 两臂从同一处分支生成（同格子） | 留 |
| `TheReadingsAnswerThroughTheOperatorFaceTest.test_the_script_face_and_the_operator_face_answer_the_same_cells` | 两条前端对同一批格子给同一批值 | 两条前端共用一个装配函数 | 留 |
| `TheReadingsAnswerThroughTheOperatorFaceTest.test_the_envelope_state_never_carries_a_named_family` | 信封里的 state 只带共享格、不带被点名那一族的格 | 信封装箱顺序换（同格子集） | 留 |

#### `test_132_typed_operator_parameters`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheFourFrontEndsAgreeOnOneIllShapedValueTest.test_the_four_readings_are_four_front_ends` | 四个前端各自真的答了（rc=2 / 有信封 / 会话在） | 四个前端的启动方式换（同答复） | 留 |
| `TheFourFrontEndsAgreeOnOneIllShapedValueTest.test_the_four_front_ends_give_one_conclusion` | 一个类型不符的值在四个前端同码同句，并点名参数与类型 | 拒绝从手写 if 换成声明表校验（同码同句） | 留 |
| `TheFourFrontEndsAgreeOnOneIllShapedValueTest.test_the_type_is_asked_before_the_execution_path_is_picked` | execute 与 invoke 两条路对同一个值给同一答复，窗口脚本与端口同一句 | 两条路共用一个入口函数（同答复） | 留 |
| `TheFourFrontEndsAgreeOnOneIllShapedValueTest.test_a_refused_value_did_nothing` | 被拒的调用没动会话状态与编辑摘要 | 拒绝时的事务回滚换成根本不开事务 | 留 |
| `TheFourFrontEndsAgreeOnOneIllShapedValueTest.test_the_switch_family_reads_a_parameter_the_declaration_calls_a_switch` | 被测参数在声明里 type=switch | 声明序列化换实现（同类型名） | 留 |
| `TheFourFrontEndsAgreeOnOneIllShapedValueTest.test_a_switch_value_gets_one_conclusion_at_the_four_front_ends` | 1 / None 收下、maybe 拒（rc=2）并点名参数、类型与全部拼法，四个前端同码同句 | 开关解析换成表 + 一处共享的拒绝构造 | 留 |

#### `test_141_the_fixture_the_judgment_assumes`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `FixtureShapeTest.test_the_two_bones_have_identical_own_keys` | 夹具里判别骨与对照骨同一帧的 own key 逐位相同（那条对照成立的前提） | 任何产品改动（它只读 assets/fixtures 的字节，不碰产品） | 留 |
| `SamplerNormalizationTest.test_double_normalization_is_the_control_and_float32_steps_move_two_ulps` | 那份 key 走逐步 float32 归一化后与双精度归一化差 2 ulp（判别力的前提） | 任何产品改动（同上：只读夹具字节与本地数学） | 留 |

#### `test_150_the_view_state_names_are_operators`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheViewStateOperatorFaceTest.test_the_exit_reports_the_three_names` | 出口（有窗口与无窗口两份的并集）报出 move_camera / toggle_panel / set_language | 按窗口层裁剪出口的实现换（同名） | 留 |
| `TheViewStateOperatorFaceTest.test_every_parameter_table_is_the_one_this_ticket_promises` | 三条算子的 ways / context / writes_edit_data / 参数名 / 类型 / 必填 / 闭集逐格 | 那张表由声明生成而不是手写（同格） | 留 |
| `TheSameRequestOnTwoPathsTest.test_the_session_was_really_there` | 端口那一路的会话里真装了模型 | 装模型走的算子路径换（同状态） | 留 |
| `TheSameRequestOnTwoPathsTest.test_every_arm_answered_on_both_paths` | 九条臂在两条路上都有答复 | 脚本前端把九条一次问完（同集合） | 留 |
| `TheSameRequestOnTwoPathsTest.test_the_two_paths_land_on_the_same_code_and_the_same_sentence` | 同一请求经端口与经 Python 出口同码同句 | 两条路共用一个拒绝构造 | 留 |
| `TheSameRequestOnTwoPathsTest.test_every_one_of_them_is_a_named_refusal_and_nothing_was_done` | 九条臂都是 rc=2 且 refused=true | 拒绝归类换成一张表 | 留 |
| `TheThreeThingsReallyHappenTest.test_the_session_was_really_there` | 那台窗口装了模型、存过一次工程（dirty=false） | 存工程走的路径换 | 留 |
| `TheThreeThingsReallyHappenTest.test_the_camera_panel_and_language_requests_ran` | 五条请求（相机、面板两次、语言两次）rc=0 | 三条算子改由命令分发（同答复） | 留 |
| `TheThreeThingsReallyHappenTest.test_the_language_cell_moved_and_stayed_moved` | language 两次给 en→zh、第二次 before==en、changed=true | 语言切换实现换（同格） | 留 |
| `TheThreeThingsReallyHappenTest.test_the_panel_toggle_is_a_real_toggle` | 同一面板连问两次的结论不同（一次收起、一次放出） | 结论句子改由目录渲染（仍不同） | 留 |
| `TheThreeThingsReallyHappenTest.test_the_undo_stack_and_the_save_point_did_not_move` | 六格（undo_depth / undo_cursor / dirty / project_path / has_model / frame）逐格不动 | 看的方式改走只读事务 | 留 |
| `TheThreeThingsReallyHappenTest.test_the_project_file_is_byte_identical_before_and_after` | 三件事做完再存的工程与之前逐字节相同 | 工程写出换实现（只要不改那几格，字节仍相同） | 留 |

#### `test_153_the_session_frame_and_its_device`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheSessionWayWritesOneFrameTest.test_the_request_wrote_the_file_the_answer_registers` | 一条请求出一张图，答案 outputs 的 path / bytes / sha256 与盘上逐项 | 输出登记改由一次 stat + 流式摘要 | 留 |
| `TheSessionWayWritesOneFrameTest.test_the_picture_is_the_hosts_canvas_with_the_background_around_it` | 尺寸==宿主画布、四角是背景色、非背景像素>0 | 画布那一对从常量换成从显示声明读 | 留 |
| `TheSessionWayWritesOneFrameTest.test_the_picture_follows_the_frame_the_session_stands_on` | 换一帧是另一张图；同一条请求两遍逐字节同一张 | 帧缓存开/关（同字节） | 留 |
| `TheSessionWayWritesOneFrameTest.test_the_editor_camera_moves_the_picture_because_it_is_the_sessions_view_camera` | 导航之后相机摘要变、图也变（会话的视图相机就是这一台） | 相机选择从 if 链换成表 | 留 |
| `TheSessionWayWritesOneFrameTest.test_the_request_moved_no_cell_of_the_session` | 请求前后二十六格逐格不动、世界停在会话站着的那一帧 | 前后各读一次 state 的实现换 | 留 |
| `TheSessionsDisplaySwitchesReachThePictureTest.test_the_first_picture_carries_the_grid_and_the_second_one_does_not` | 会话那一路读会话自己的显示格：关网格后底部灰格 0 | 网格绘制换后端（同灰格数） | 留 |
| `TheRenderDeviceCellTest.test_the_command_line_host_reports_cpu` | 后台宿主的 render_device 报 cpu | 缺省值从常量换成宿主表 | 留 |
| `TheRenderDeviceCellTest.test_choosing_what_this_build_carries_runs_and_reads_back_that_value` | 选 cpu rc=0 且读回来还是它 | 选择实现换 | 留 |
| `TheRenderDeviceCellTest.test_choosing_gpu_is_refused_and_the_cell_stays_where_it_was` | gpu rc=2、点名它、格留在原处 | 拒绝从闭集表查 | 留 |
| `TheProjectFileDoesNotCarryTheCellTest.test_the_saved_project_carries_no_render_device_cell` | 工程 JSON 里没有 render_device 那一格 | 工程序列化换实现（仍不带那一格） | 留 |
| `TheMachineReadableExitReportsTheUnionTableTest.test_the_headless_program_reports_one_name_with_nine_parameters_and_two_ways` | render_frame 报两条路 + 九个参数各自的适用域 | 并集表由声明生成（同格） | 留 |
| `TheSessionWayRefusesTheHeadlessParametersTest.test_each_of_them_is_refused_by_name_and_writes_nothing` | 七个只属无头那跑的参数在会话那一路 rc=2、点名、不落文件 | 路过滤换成表驱动 | 留 |
| `TheHeadlessWayOnTheCommandLineTest.test_gpu_is_a_named_refusal_and_leaves_no_file` | 命令行 --device gpu rc=2、点名 renderer、不留文件 | 同上（同 rc、同点名） | 留 |
| `TheHeadlessWayOnTheCommandLineTest.test_the_headless_way_takes_the_three_display_switches` | 三个显示开关在无头那一路收得下并落图 | 开关解析换实现（同收下） | 留 |

#### `test_154_the_display_switches_are_operators`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheTwoParameterTablesTest.test_the_exit_reports_both_names` | 出口报出 render_display 与 render_frame | 按窗口层裁剪出口的实现换（同名） | 留 |
| `TheTwoParameterTablesTest.test_the_display_table_is_the_one_this_ticket_promises` | 会话那一路的三格表（switch / 可缺 / 只在会话路 / 无闭集） | 那张表由声明生成 | 留 |
| `TheTwoParameterTablesTest.test_the_headless_pins_are_the_same_three_names` | 无头那一路三个 pin 落在 execute 路 | 同上（同格） | 留 |
| `TheSwitchesOnTheSessionTest.test_the_session_was_really_there` | 装了模型、存过一次工程（dirty=false） | 装模型的顺序换（同状态） | 留 |
| `TheSwitchesOnTheSessionTest.test_each_switch_moves_and_is_read_back` | 四次按键各自把三个开关读回成期望值 | 读回由 state 装配换实现（同值） | 留 |
| `TheSwitchesOnTheSessionTest.test_the_two_refusals_are_named` | 什么都不给 / 给了非开关值 → rc=2 并点名要的那几个 | 校验换成表驱动（同 rc、同名字） | 留 |
| `TheSwitchesOnTheSessionTest.test_neither_the_undo_stack_nor_the_save_point_nor_the_frame_moved` | 六格（含 undo_depth / dirty / frame / project_path）逐格不动 | 按键改走只读事务 | 留 |
| `TheSwitchesOnTheSessionTest.test_the_session_account_gained_one_line_per_press` | 会话账每次按键 +1 行、两次拒绝不写 | 记账实现换（同计数） | 留 |
| `TheTwoArmsOfOneHeadlessCommandTest.test_every_arm_wrote_its_picture` | 六条臂各落一张图 | 写出从流式换成一次缓冲写 | 留 |
| `TheTwoArmsOfOneHeadlessCommandTest.test_each_arm_reads_the_way_its_switches_say` | 灰格与三色像素按各臂的开关取值（默认开、关掉为 0） | 叠加绘制换后端（同结论） | 留 |
| `TheTwoArmsOfOneHeadlessCommandTest.test_naming_nothing_and_naming_all_three_ons_write_the_same_bytes` | 什么都不点与全点 on 的字节和像素都相同 | 缺省从显示声明读（同字节） | 留 |
| `TheTwoArmsOfOneHeadlessCommandTest.test_the_handle_switch_is_accepted_and_its_pixels_are_left_to_its_own_ticket` | gizmo=off 收得下并落一张图 | 以后加上手柄几何也不改变「收得下」这一条 | 留 |

#### `test_158_the_source_read_audit`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheReadingCaseTurnsTheWholeRunRedTest.test_the_default_tier_run_is_red_and_names_the_reader_and_the_file` | 读 src/ 的用例让整跑红，红里点名模块、文件与行号 | 钩子从审计钩子换成读包装（同红、同点名） | 留 |
| `TheReadingCaseTurnsTheWholeRunRedTest.test_the_same_fake_repo_turns_green_once_that_line_is_gone` | 去掉那一行的同一假仓库转绿（证明红来自那一次读） | 同上 | 留 |
| `TheReadingCaseTurnsTheWholeRunRedTest.test_the_self_test_tier_run_is_red_too` | 自检档那一跑同样红 | 档位选择实现换（同红） | 留 |
| `TheReadingCaseTurnsTheWholeRunRedTest.test_the_full_tier_run_is_red_too` | 全量档那一跑同样红 | 同上 | 留 |
| `TheReadingCaseTurnsTheWholeRunRedTest.test_a_pattern_narrow_run_is_red_too` | --pattern 窄跑同样红，且收集的是整个模块 | 同上（同收集集） | 留 |
| `TheHookDoesNotMisfireTest.test_a_run_that_reads_every_other_directory_stays_green` | 读 tests/ tools/ i18n/ vendor/ build/ 与临时目录不红 | 钩子的路径判定换实现（同射程） | 留 |

#### `test_186_the_probe_takes_a_script`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheScriptMustBeAFileTest.test_a_path_that_is_not_there_is_refused_by_name` | 不存在的脚本路径 rc=2、点名那条路径、一行 [STEP] 都没有 | 拒绝由参数表校验产生（同 rc、同点名） | 留 |
| `TheScriptConclusionIsNotHiddenTest.test_the_run_is_not_green_and_the_calls_before_it_are_still_reported` | 脚本抛异常时 rc≠0，而异常前那条调用仍报一行 ok=1 的 [STEP] | 步骤记账换成异常安全的作用域 | 留 |
| `ARefusedCallIsNamedTest.test_the_step_line_says_the_call_did_not_run` | 一条被拒的调用报 ok=0 / status=refused | 步骤行由答案对象渲染（同两格） | 留 |
| `TheEntryHelpFollowsTheInputTest.test_the_one_input_is_refused_by_name` | 没有输入时 rc=2、点名 --script、没有 [STEP] | 同上 | 留 |

#### `test_24_camera_interp_byte_order`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `CameraInterpByteOrderTest.test_real_mmd_x_tweak_changes_only_group_0_contiguously` | 真产物里 X 那一组落在 4 个连续字节（转置读法会落在 0/6/12/18） | 读侧把 24 字节的遍历换成结构体读（同结论） | 留 |
| `CameraInterpByteOrderTest.test_the_x_golden_block_matches_the_mmd_tools_semantics` | 那块按 (x1,x2,y1,y2) 读出来是 (0,127,127,0) | 同上（同语义读法） | 留 |
| `CameraInterpByteOrderTest.test_our_writer_packs_all_six_camera_groups_in_mmd_tools_order` | generate_fixtures 写出的 24 字节==按 mmd_tools 顺序打包的期望值 | 写出从逐字段写换成一次拷贝 | 留 |
| `CameraInterpByteOrderTest.test_io_selftest_camera_write_read_round_trip_is_green` | 写→读互为逆（io 自检 rc=0、无 [FAIL]） | 自检里的段顺序换 | 留 |

#### `test_29_tda_miku_full_character`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheModelIsRequiredNotSkippedTest.test_explicit_directory_that_is_wrong_turns_red_and_does_not_fall_through` | 显式给了目录却没有模型：不回落、红并点名 | 候选表的实现换（同结论） | 留 |
| `TheModelIsRequiredNotSkippedTest.test_the_model_cannot_be_committed` | .dsh/tda/miku.pmx 被 git 忽略 | .gitignore 规则写法换（同忽略） | 留 |
| `TheFullCharacterModelLoadsTest.test_the_model_is_the_expected_one` | inspect 的身份行是这支模型（名字与七个数） | 身份行由读数表渲染（同值） | 留 |
| `TheFullCharacterModelLoadsTest.test_every_bone_is_read_and_every_matrix_is_finite` | 206 行骨、索引 0..205 连续、矩阵有限 | dump 从顺序容器换成映射（同输出） | 留 |
| `TheFullCharacterModelLoadsTest.test_her_ik_chains_survive_the_read` | 十条 IK、40 与 3 各两条 | IK 读法换实现（同数） | 留 |
| `TheFullCharacterModelLoadsTest.test_she_skins_every_vertex` | 顶点数==模型顶点数、每点三维有限 | 蒙皮换成等价实现（同数） | 留 |
| `TheFullCharacterModelLoadsTest.test_an_existing_fixture_motion_drives_her` | 左腿链真的动、别的链不动、最极端帧≥8 根骨 | 求值顺序换（同结论） | 留 |
| `TheFullCharacterModelLoadsTest.test_her_rigid_bodies_are_not_silently_pretended_away` | 没有步进器时印 physics_not_advanced | 通知的实现换（同记号） | 留 |

#### `test_35_inserted_curve_rule`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `BothCallSitesAgreeTest.test_the_pins_are_not_vacuous` | 源文件里 左腕@50 与 @0 的曲线不同、且都不是默认（那条对照成立的前提） | 任何产品改动（只读 assets/fixtures 的字节） | 留 |
| `BothCallSitesAgreeTest.test_the_same_key_inserted_by_the_fold_and_by_the_edit_gets_the_same_curves` | 折叠与编辑插入的同一个键拿到逐位同一块曲线，且等于右邻那条 | 插入曲线只留一份实现、两个调用点共用 | 留 |

#### `test_62_viewport_timeline_binding`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `ViewportPixelTest.test_the_offscreen_probe_uses_the_widget_geometry` | 探针的 [VIEWPORT] 尺寸==同一程序 smoke 报的控件尺寸 | 视口尺寸从布局读换成从 widget 读（同值） | 留 |
| `ViewportPixelTest.test_the_assembly_agrees_with_the_viewport_dump_on_the_same_pixels` | 装配的 aspect 与相机矩阵==viewport_dump 在同一个尺寸下 | 相机矩阵算一次共用 | 留 |
| `ScrubbingTest.test_scrubbing_moves_the_bytes_and_the_widget_follows` | 五个 op 的不变式 + 至少三批不同 + 帧 5/9 不同 | 装配缓存换实现（同批身份） | 留 |
| `ScrubbingTest.test_scrubbing_to_n_equals_running_from_the_start_to_n` | 直接跳帧 5==一步步走到 5；5→8→5 回到 5 | 帧缓存实现换（同字节） | 留 |
| `ScrubbingTest.test_the_frame_cache_only_accelerates_bit_for_bit` | 关掉帧缓存后每一拍的批身份逐个相同 | 缓存从映射换成 LRU（同结果） | 留 |
| `ScrubbingTest.test_playback_advances_the_session_and_the_viewport_follows` | play(3) 把会话从 5 推到 8，视口与时间轴跟上，批变了 | 推进从 ticks 循环换成一次 set_frame（同落点） | 留 |
| `ScrubbingTest.test_playback_pauses_at_the_live_end` | 在末帧 play 停住、playing=0 | 夹取实现换 | 留 |
| `ScrubbingTest.test_the_live_end_follows_the_edit` | 删掉末帧键之后可见范围跟着活范围（620→615） | 范围计算换实现 | 留 |
| `ScrubbingTest.test_a_real_character_and_a_real_motion_follow_the_scrub` | 真模型 + 真动作下五个 op 的不变式、帧 0/10 不同 | 求值换等价实现 | 留 |
| `EditReassemblyTest.test_an_edit_and_its_undo_reassemble_at_the_same_frame` | 编辑后批变、undo 逐字节回到之前、redo 等于编辑后、帧不漂 | 失效标记换实现（同结论） | 留 |
| `FailurePathTest.test_a_frame_out_of_range_is_refused_by_name` | 越界帧 rc≠0、拒绝点名帧与范围、会话帧不动 | 范围校验换成表驱动 | 留 |
| `FailurePathTest.test_asking_for_the_real_upload_ledger_offscreen_is_refused_by_name` | 无头下要真上传账 rc≠0、点名要真窗口、账不可用 | 拒绝实现换（同点名） | 留 |
| `FailurePathTest.test_the_help_reports_exactly_the_parameters_the_entry_declares` | 帮助渲染的参数集==入口声明（两向） | 帮助渲染换表驱动（同参数名） | 留 |
| `RealWindowUploadTest.test_the_uploads_follow_the_scrub_and_clear_on_new_project` | 真窗口上传次数只增、换帧至少多一次、新工程清空上传身份 | 上传实现换（计数仍单调） | 留 |
| `UploadLedgerCellsTest.test_the_ledger_answers_what_this_beat_rebuilt` | 账里那一拍的六格==批身份里的数×步长（0 与整条流） | 记账点挪到缓冲提交处（同数） | 留 |

#### `test_71_environment_boundary`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `ModuleBoundaryIsJudgedTest.test_a_module_that_leaves_a_key_behind_is_red_and_named_by_key_and_module` | 留下一个键的模块让整跑红，[CASE] 的 reason 点名键与模块，旁观的模块仍 pass | 边界检查从套件包装换成 worker 里对比（同红同点名） | 留 |
| `ModuleBoundaryIsJudgedTest.test_a_module_that_puts_every_key_back_is_green` | 把键都放回去的模块绿 | 同上 | 留 |
| `CollectorModulesPutTheEnvironmentBackTest.test_the_modules_that_exec_the_collector_leave_no_key_behind` | 真树里那两个 exec 采集器的模块不留下任何键 | 那两个模块准备环境的写法换（只要还原） | 留 |

#### `test_77_rewind_and_the_layer`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `RewindIsAFlagNotProseTest.test_scrubbing_backwards_reports_the_world_rebuilt_from_the_start_frame` | 往回溯那一步 rewound=true、world 12→8、frame_mismatch=false、physics_advanced=true | 重建实现换（同读数） | 留 |

#### `test_84_api_json_documents`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheCatalogIsTheOnlyLanguageListTest.test_the_language_set_is_exactly_what_the_catalog_declares` | 目录声明的语言集==打包器用的那一份 | 目录解析换成 CSV 库 | 留 |
| `TheCatalogIsTheOnlyLanguageListTest.test_every_data_row_of_the_real_catalog_has_the_three_declared_fields` | 真目录每一行都是三格 | 读法换（同格式） | 留 |
| `TheCatalogIsTheOnlyLanguageListTest.test_a_row_that_is_not_three_fields_is_red_and_names_the_line` | 两格的目录被拒并点名行号与字段数 | 解析错误消息换（同行号） | 留 |
| `TheCatalogIsTheOnlyLanguageListTest.test_the_text_column_is_not_mistaken_for_a_language` | 语言集与文本列不相交 | 列索引从常量换成表头 | 留 |
| `TheCatalogIsTheOnlyLanguageListTest.test_a_missing_catalog_is_red_and_names_the_path` | 缺目录被拒并点名那条路径与它在仓内的位置 | 错误构造换（同两点） | 留 |

#### `test_92_kill_and_the_control_class`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `TheControlClassCarriesNoSessionReadingsTest.test_the_session_really_had_readings_to_be_stale_with` | 这个窗口有可读的会话读数与 window 块（「控制类答复不带读数」这条的前提） | 读数块的分组换（同两格） | 留 |
| `TheControlClassCarriesNoSessionReadingsTest.test_the_control_class_answer_carries_no_session_reading` | kill（什么都没跑 / 被拒）/ status / quit 四种答复都不带会话读数 | 控制类答复的装箱换实现（同格子集） | 留 |
| `TheControlClassCarriesNoSessionReadingsTest.test_killing_nothing_is_the_ran_and_judged_no_exit_code` | 什么都没跑时 kill 是「跑了、判否」：rc=1、refused=false、ok=false | 退出码映射换成一张表 | 留 |
| `TheControlClassCarriesNoSessionReadingsTest.test_the_control_block_says_nothing_was_killed_and_nothing_was_cleared` | control.killed=null、cleared=0 | control 块的装配换实现（同两格） | 留 |
| `TheControlClassCarriesNoSessionReadingsTest.test_a_kill_request_that_carries_an_argument_is_refused_by_name` | kill 带一个它不收的字段（声明过的形参名与没人声明的名字）→ rc=2 并点名那个字段 | 拒绝由参数表校验产生（同 rc、同点名） | 留 |
| `TheControlClassCarriesNoSessionReadingsTest.test_the_session_and_the_queue_were_untouched_by_those_three` | 那三次 kill 之后会话七格与队列（depth=0、cleared=0）都没动，且普通答复不带 control 块 | 会话状态装配与队列读数换实现（同值） | 留 |
| `TheControlClassCarriesNoSessionReadingsTest.test_quit_on_a_window_host_is_refused_by_name` | 窗口宿主上 quit 是 rc=2 的具名拒绝（点名 window、说没事发生、不带 state） | 拒绝文案走目录（同 rc、同点名） | 留 |
| `TheControlClassCarriesNoSessionReadingsTest.test_that_refusal_did_nothing_and_the_host_is_still_serving` | 那次拒绝之后宿主仍在服务：端口答话、进程在、port 文件还在、队列空 | port 文件写出换实现（同内容） | 留 |
| `TheControlClassCarriesNoSessionReadingsTest.test_the_command_line_gesture_reports_that_named_fact` | --session stop rc=2、stdout 空、点名宿主与 window 那句、宿主仍在 | 那条手势的拒绝改由共享的构造产生（同 rc、同点名） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_window_thread_really_was_wedged` | 前提成立：跑飞的脚本到了第一行、队列里排着两条、有主的那条无人等待 | 前提读数从 status 换一次采样（同判定） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_status_is_answered_while_the_window_thread_is_stuck` | 窗口线程卡住时 status 仍由 wire 线程当场答（rc=0、不是拒绝、不带读数、没排过队） | 控制类答复的分派换实现（同结论） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_status_names_the_request_that_is_running` | status 的 control.running 与 kill 的 control.killed 指同一条请求（op 与 connection 相同） | 两处读数从同一份记录取（同值） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_a_status_names_the_queued_request_nobody_is_waiting_for` | 无人等待的那一条：control.abandoned=1、queue.depth 不长不减、running 仍在、started-answers=1 | 队列读数换实现（同四格） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_unowned_request_never_ran` | 那条无主的请求一行都没跑（标记文件没出现） | 队列出队实现换（同结论） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_two_abandoned_readings_are_two_different_things` | control.abandoned 回 0 而 queue.abandoned 仍 ≥1（累计） | 两处记账换实现（同语义） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_kill_was_answered_while_the_window_thread_was_stuck` | kill 在窗口线程卡住时答 rc=0、ok=true、不带读数 | 同上（同结论） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_kill_bypasses_the_queue` | kill 的答复里没排过队（waited_polls=0、control_answers 记了这一次） | 队列记账点换实现（同计数） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_kill_names_the_request_it_killed` | control.killed 点名被杀那条（op、running_ms>0、connection、peer），句子里也点名它 | 那句话改由同一份 killed 记录渲染 | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_run_away_script_ended_with_a_traceback` | 被打断的脚本是「跑了、判否」（rc=1、traceback 带 KeyboardInterrupt） | 中断实现换（同结论） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_the_window_answers_again_afterwards` | 杀完之后窗口又答话（rc=0、带 state、窗口 poll 计数在长） | 答复路径换实现 | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_every_queued_request_got_its_own_named_refusal` | 被清掉的两条各拿到 rc=2 的具名拒绝（点名 kill 与 nothing was done、不带读数、waited_ms>0） | 拒绝构造换实现（同 rc、同点名） | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_a_refused_kill_did_nothing` | 带不收字段的 kill 是拒绝：killed=null、cleared=0、跑飞那条还活着 | 同上 | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_both_envelopes_read_that_one_field_the_same_way` | ok 那一格在两种信封上对三种结局（0/1/2）读法相同 | ok 由同一处计算 | 留 |
| `TheKillRunsWhileTheWindowThreadIsWedgedTest.test_with_nobody_asking_the_long_work_was_never_interrupted` | 没人要杀时一段长循环跑到底：rc=0、无 traceback、control_answers 不变 | 中断检查实现换（同结论） | 留 |
| `TheKillCancelsTheCancellableLongWorkTest.test_the_flight_really_was_parked_before_the_kill` | 前提成立：那次导出真的被缝停在半路（held、running_op=run_script、有会话） | 停在半路的实现换（同前提读数） | 留 |
| `TheKillCancelsTheCancellableLongWorkTest.test_the_same_judgement_names_the_premise_when_nothing_was_parked` | 没被停住的那一跑里同一个判定点名前提，而没被停住的导出仍 rc=0 并落产物 | 前提判定换实现（同点名） | 留 |
| `TheKillCancelsTheCancellableLongWorkTest.test_the_kill_names_the_long_work_it_stopped` | kill 答 rc=0 并点名 run_script | 同上 | 留 |
| `TheKillCancelsTheCancellableLongWorkTest.test_the_cancelled_export_installed_nothing` | 被取消的导出在下一个进度边界停下，目标文件不存在 | 取消检查点挪一个边界（同结论） | 留 |
| `TheKillCancelsTheCancellableLongWorkTest.test_the_stopped_export_says_what_happened` | 被停下的导出说出来（CANCELLED 或 KeyboardInterrupt、rc≠0） | 说法换措辞（同两个标记之一） | 留 |
| `TheKillCancelsTheCancellableLongWorkTest.test_the_cancel_did_not_linger_onto_the_next_export` | 下一次导出 rc=0 并落产物（取消不粘到下一次） | 取消旗的清理点换（同结论） | 留 |
| `TheSendFailureHasANameTest.test_a_send_error_is_named_with_its_number_and_leaves_a_half_response` | 一次发送失败按 Win32 号具名一行，并说出去了多少字节、总共多少 | 记行格式换（同两个数与同一个号） | 留 |
| `TheSendFailureHasANameTest.test_a_zero_byte_send_gets_a_line_of_its_own` | 零字节发送有自己的一行（不并进 error 那一行），也带两个数 | 同上 | 留 |
| `TheSendFailureHasANameTest.test_the_two_deaths_are_counted_separately_and_both_count_as_dropped` | queue.send_errors=1、send_zero=1，两者相加等于 dropped | 计数点换实现（同三个数） | 留 |
| `TheSendFailureHasANameTest.test_the_normal_request_after_the_injections_leaves_no_new_line_and_no_new_count` | 注入之后的一条普通请求不添新行、不添新计数、答复完整（结尾 \0、rc=0） | 答复写出换实现（同结论） | 留 |

#### `test_io_vmd_curve_semantics`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `VmdCurveSemanticsTest.test_the_flip_readings_linear_block_is_not_linear_for_us` | 翻转读法下「线性」的那块，按我们的读法在帧 15 上离 45 度 3 度以上（约 39.685） | 曲线求值换等价实现（同角度） | 留 |

#### `test_run_all_cold_start_budget`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `BudgetTableShapeTest.test_the_table_itself_has_no_problems` | 预算表本身没有毛病（每个模块真存在、预算是非负整数、理由非空、宿主那一侧一致） | 两张表由一处声明生成（同内容） | 留 |
| `BudgetTableShapeTest.test_every_window_module_is_covered_and_every_budget_is_a_real_module` | 自声明起窗口的模块集合与预算表两向相等 | 自声明的读法换（同集合） | 留 |
| `HostDistributionTableTest.test_the_two_tables_cover_the_budget_table_both_ways` | 宿主分布表与预算表两向一致（一个模块一个宿主） | 同上 | 留 |
| `ColdStartIsCountedNotEstimatedTest.test_a_module_inside_its_budget_is_green_and_the_count_is_in_the_file` | 冷启真的数在进程缝上：一串读数只起一次窗口，[MODULE] 行里 cold=1 且不越预算 | 计数钩子从 Popen 包装换成审计事件（同计数） | 留 |
| `ColdStartIsCountedNotEstimatedTest.test_per_assertion_window_starts_go_over_budget_and_the_run_names_the_module` | 每条断言各起一次窗口就越预算：整跑落 no-verdict、读数点名模块与两个数 | 越预算的判决换实现（同 rc、同点名） | 留 |

#### `test_run_all_foreign_binary`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `ForeignBinaryTest.test_a_module_that_runs_a_foreign_artifact_is_not_judged` | 跑了本配置不是目标的产物的模块记 not-run（不判红），另一个模块仍 pass，读数里点名它 | 外来产物的判定换实现（同结论） | 留 |
| `ForeignBinaryTest.test_a_leftover_binary_nobody_runs_does_not_disturb_the_run` | 没人跑的多余产物不影响整跑（passed 1、foreign build 0 cases） | 同上 | 留 |

#### `test_run_all_lock`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `OneWholeRunPerCheckoutTest.test_a_second_independent_whole_run_is_refused_before_it_runs_a_single_module` | 第二份独立整跑启动即被拒：rc=2、点名锁文件与持有者 pid、不写读数、不动第一份的产物 | 锁的实现换（同 rc、同点名） | 留 |
| `TheHoldersDescendantsAreLetThroughTest.test_a_nested_whole_run_from_a_block_worker_is_not_refused` | 持锁者的后代（带标记）放行、同样命令摘掉标记即拒 | 标记的传递换实现（同放行/拒绝） | 留 |
| `StaleLockTest.test_a_lock_whose_pid_is_gone_is_taken_over_and_the_run_is_green` | 锁上那个 pid 已经不在了：接管它、写新锁、整跑绿、结束后释放 | 接管判定换实现（同结论） | 留 |

#### `test_run_all_tiers`

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `FastTierIsACollectionLayerTest.test_a_heavy_module_is_not_collected_in_the_fast_tier_and_is_reported` | 快档不收全量档的模块，并在 header 的 not-run 里报出条数与怎么跑到它们 | not-run 那一格的渲染换实现（同三样） | 留 |
| `FastTierIsACollectionLayerTest.test_the_full_tier_collects_it` | 全量档收它（5 条都跑，tier=full） | 同上 | 留 |
| `NotRunBucketsComeFromOneListTest.test_an_injected_tier_shows_up_in_all_three_places_after_the_full_tier` | 注入一个档位之后，header 的 not-run 按声明顺序报出两个桶与各自的命令 | 桶的生成换成从同一张表渲染 | 留 |
| `RegistryMustBeRealTest.test_the_real_registry_names_real_modules_with_non_empty_reasons` | 真注册表里每个模块都存在且理由非空 | 注册表从 dict 换成 tuple 表（同内容） | 留 |
| `ListMatchesTheCollectedSetTest.test_the_real_list_count_is_count_test_cases` | 真树 --list 报的条数==发现到的用例数减自检档 | 计数从 len(suite) 换成自己数（同数） | 留 |
| `ThreeTiersCoverEverythingTest.test_the_three_tiers_cover_the_whole_tests_directory_both_ways` | 三档两向覆盖整个 tests/：没有模块落在两档、没有模块落在任何档之外 | 档位选择换实现（同三个集合） | 留 |
| `SelfTestTierReportsNoScopeTest.test_the_self_test_run_reports_no_scope` | 自检档那一跑不写 not-run 那一格 | header 写出换实现（同缺那一格） | 留 |
| `SelfTestMarkerAndRegistryTest.test_the_real_markers_and_the_registry_agree` | 自声明标记的模块集合==自检档注册表（两向、理由非空、点名被审的入口） | 标记的解析换实现（同集合） | 留 |
| `PatternNormalisationTest.test_the_collected_modules_do_not_depend_on_the_suffix` | 带不带 .py 后缀收集到同一批模块（真树） | 归一化换实现（同结果） | 留 |
| `DefaultPatternRefusalTest.test_the_default_pattern_is_refused_before_anything_runs` | 默认 pattern 被拒（rc=2）且不写读数 | 拒绝实现换（同 rc） | 留 |
| `DefaultPatternRefusalTest.test_a_narrower_pattern_is_not_refused` | 更窄的 pattern 不被拒（rc=0） | 同上 | 留 |

### 三、这一轮删掉的（122 条，按类）

四类，按模块点数（一条不多、一条不少，和 §一 的差额对得上）：

**A. 靠弄坏内部写法才红的反证（裁定 A：删反证、留正控，坏法记成 §四 的注入）**

- `test_117`（5）：四条「自己动了游标 / 世界走开 / 两臂同一批字节 / 少一份 evidence」的改读数臂，加一条控制臂。
- `test_125`（3）：「把别的 family 塞进来」「一分钱不付」「一次请求算两遍」。
- `test_132`（2）：「把另一个前端读成 1」「接受这个拼法」。
- `test_150`（3）：摘参数 / 换类型 / 改闭集、「空表也是红」、「换码换句」。
- `test_153`（10）：整族 `TheCriterionCanGoRed`（五条喂合成读数）、并集表两条、未知渲染器名与命令行未知名字（同一个闭集拒绝的第二、第三个输入）。
- `test_154`（7）：摘 / 换类型、「空表」、改坏读数、两次「丢一格 / 一条什么都不点的拒绝」、像素两条反证臂。
- `test_121`（1）：六份合成读数喂判定函数。
- `test_62`（10）：帮助两向对账的反证臂、上传账改数字、两条窗口契约（15 个控件 / 23 条动作 = 计数锚点 + 旧物已删）、三条无会话族的同族臂、真窗口几何再判一次、`appearance` 那句话。
- `test_92`（13）：九条改读数（control 换形状、贴旧读数、摘 control 块、quit 改成已下去、四份没填满的前提、塞队列、running=null、abandoned=0、计数换 bool）、两条前提自证、三条同一件事的第二/第三次判决（三个退出码、什么都没杀到、字段集两向）。
- `test_run_all_cold_start_budget`（11）：八条在进程里改预算表 / 宿主表一格，两条 `WindowColdStartCounter` 单元用例。
- `test_run_all_tiers`（5）：注册表两条（编一个不存在的模块、空理由）、自检档三条标记反证。

**B. 同一件坏事的第二、第三次判决（同族重复）**

- `test_11`（3）：三条算子各判一次「两条前端同一批字节」→ 留 collapse 那一条；operator 失败码、InvalidParams 码与句子是同一件坏事的第二、第三次。
- `test_121`（2）：operator 入口与控制台两条路各再判一次「同一个摘要」。
- `test_153`（2）：「没动那批字节」（与「没动会话那一格」同）与另一支动作那一条（与编辑器相机同）。
- `test_154`（2）：面板三次读数（与「每个开关读回来」同）、工程逐字节相同（与「撤销栈与存盘点没动」同，且 `test_150` 已判同一件事）。
- `test_77`（2）：纯向前那一条（留下那条的反面臂）、physics off 的键集比较（`sorted(keys())` 锚点）。
- `test_92`（0，已并入 A 的三条）。
- `test_run_all_foreign_binary`（1）：「图里认得那个二进制」控制臂。
- `test_run_all_lock`（1）：活 pid 的手放锁（第二份整跑那一条的第二个输入）。
- `test_run_all_cold_start_budget`（0，已并入 A）。
- `test_run_all_tiers`（6）：bucket 两条同族臂、`--list` 与计数那一条、self-test 再报 not-run 的控制臂、无后缀默认 pattern 那一条。
- `test_186`（2）：目录那一条（与「路径不在」同）、traceback 那一条（与「非零且前面的调用照报」同）。
- `test_24`（1）：写侧「默认组等于金标」（与「六组都按顺序」同一事实）。
- `test_29`（1）：贴图那一组（与「模型不能被提交」同一个 .gitignore 事实）。
- `test_84`（1）：空语言那一格（与「三格」同一个格式拒绝）。

**C. 措辞、计数、内部形状、旧物已删、冻结的旧录制 pin**

- `test_11`（10）：示例脚本那一族 —— 端到端命名四个 step、mise file task 的 shebang 与 #MISE、源码里不许出现盘符与 UNC（还要求出现 `find_repo_root` 这个记号）、脚本放在 `tools/` 下、三条按 step 号当退出码并点名那句「stopped at step N/4」、CLI-only 副本。
- `test_186`（4）：收尾那三句产品文本（`[STATE]` / `[MENU]` / `[FAIL]`）、stderr 里点名算子、帮助页 `--script <value>` 与「no inline source」、退役 `--op`（旧物已删）。
- `test_24`（3）：真 MMD 默认块那一条（默认块是回文的，判不出顺序；且钉的是两个文件的 sha256）、两条只判本文件里两个 Python 打包函数判别力的自检。
- `test_84`（1）：`tools/` 里不许再出现 `PRODUCT_UI_LANGUAGE`（旧物已删 + 读 tools/ 的源码文本）。
- `test_29`（3）：「缺资产是红不是跳」（判 ground_truth 两个类的继承关系）、显式文件给错与「没有覆盖时红并列出候选」（判的是三段话术）。
- `test_141`（1）：判「判别骨是付与子、付与親是 #1」那一条读的是 `inspect` 的人读文本（`append_parent=` 这一格）。
- `test_run_all_tiers`（7）：`normalize_pattern` 五条单元用例、pattern 两条窄跑臂、「DEFAULT_PATTERN 不在两侧漂移」（读 `mise-tasks/test.py` 的源码文本）。
- `test_run_all_cold_start_budget`（0，已并入 A）。
- `test_62`（0，已并入 A 与 B）。
- `test_92`（0，已并入 A）。

小计：A 74、B 22、C 26 = 122。

### 四、注入表（事实 → 坏法 → 红的原始输出 → 覆盖的用例）

坏法只落在副本上，跑完从副本还原（没有一次 `git checkout --`）。前四条是产品级（改盘上的字节），后两条改的是产品的那份声明在**进程里**的副本。

| # | 坏法（落在哪份副本的哪一处） | 红的原始输出要点 | 红了哪些模块 / 用例 | 读数 |
|---|---|---|---|---|
| J1 | 真资产的副本：把 `.dsh/tda/miku.pmx` 复制到 `.dsh/inj/miku-doctored.pmx`，头 4 字节 `PMX ` → `XXXX`，用 `MMDM_TDA_MIKU` 指过去 | 判什么：那条请求读到的模型；期望能开，实际 `cannot read model '...\\miku-doctored.pmx': not a PMX/PMD file: the signature is neither 'PMX ' nor 'Pmd'`；`test_121` / `test_125` 的 setUpClass 抛 `the fixtures did not load` | `test_29`（6 条，其中身份 / 骨 / IK / 蒙皮 / 驱动 / 刚体全红）、`test_121`、`test_125`（整族）、`test_117`（两条入口臂） | `20261023T170110Z-pattern-j2`：cases=30 pass=8 fail=7 error=15 |
| J2 | 窗口程序：`build/mmdm_gui.exe` 换成 5002 字节的假 MZ（好的一份留在 `.dsh/inj/mmdm_gui-good.exe`，跑完按 sha256 验回） | 判什么：那一条窗口请求；实际 `OSError: [WinError 216] 该版本的 %1 与你运行的 Windows 版本不兼容` | `test_150`、`test_154`、`test_186`、`test_92` | `20261023T170143Z-pattern-j2`：cases=62 pass=12 fail=0 error=50 |
| J3 | 同上，但目标是全量档那一条：同一份坏窗口程序 + J1 的坏模型 | 同上（`WinError 216`） | `test_62`（15 条全红，含真资产那一条） | `20261023T170336Z-pattern-j2`：cases=15 pass=0 error=15 |
| J4 | 命令行程序：`build/mmdm.exe` 换成 5002 字节的假 MZ（好的一份留在 `.dsh/inj/mmdm-good.exe`，跑完按 sha256 验回） | 判什么：那一条 CLI 调用；实际 `OSError: [WinError 216]`（`test_11` 那一条以 rc≠0 报出来） | `test_11`、`test_24`、`test_35`、`test_io_vmd_curve_semantics`、`test_77`、`test_132`、`test_153`（`test_141` 两条只读夹具字节，不红 —— 见 §六） | `20261023T170212Z-pattern-j2`：cases=28 pass=3 fail=1 error=24；`20261023T170230Z-pattern-j1`：cases=6 error=6（`test_132`） |
| J5 | 进程里的那份声明：`run_all.WINDOW_COLD_START_BUDGETS['test_121_the_digest_operator']` 的理由改成空白，并从 `run_all.WINDOW_HOST_REASONS` 删掉同一行（文件不动） | 判什么：预算表自身没有毛病；实际 `test_121_the_digest_operator: the reason is empty` 与 `it has a window cold-start budget but the host-distribution table does not say why it stays there` | `test_run_all_cold_start_budget`：`test_the_table_itself_has_no_problems`、`test_the_two_tables_cover_the_budget_table_both_ways` 红；两条计数臂仍绿 | 无读数文件（进程内跑，脚本 `.dsh/inj_budget.py`，输出 `INJ-BUDGET: failures 3 errors 0`） |
| J6 | 进程里的那两份注册表：`run_all.FULL_TIER_ONLY` 与 `run_all.SELF_TEST_ONLY` 各多一行不存在的模块（文件不动） | 判什么：注册表里每个模块真在；实际 `test_zzz_not_a_module: tests/test_zzz_not_a_module.py does not exist`、`the self-test registry names modules that are not in tests/: ['test_zzz_also_not_a_module']`、`its source carries no SELF-TEST-MODULE: marker` | `test_run_all_tiers`：`test_the_real_registry_names_real_modules_with_non_empty_reasons`、`test_the_real_markers_and_the_registry_agree`、`test_the_three_tiers_cover_the_whole_tests_directory_both_ways` 红；`test_the_real_list_count_is_count_test_cases` 仍绿 | 无读数文件（进程内跑，脚本 `.dsh/inj_tiers.py`，输出 `INJ-TIERS: failures 3 errors 0`） |

**红名单覆盖的模块：19 / 24。** J1 覆盖 4、J2 覆盖 4、J3 覆盖 1、J4 覆盖 8、J5 覆盖 1、J6 覆盖 1（去重后 19）。剩下 5 个模块的红要动本票射程之外的东西，逐条理由在 §六。

### 五、削过的模块的 docstring 行（22 个模块各一行；`test_35` 与 `test_158` 一条没删，没加）

```
+票 18 削过：……（test_117 / test_11 / test_121 / test_125 / test_132 / test_141 / test_150 / test_153 /
+  test_154 / test_186 / test_24 / test_29 / test_62 / test_71 / test_77 / test_84 / test_92 /
+  test_io_vmd_curve_semantics / test_run_all_cold_start_budget / test_run_all_foreign_binary /
+  test_run_all_lock / test_run_all_tiers）
```

每一条都是三件事：原来还判什么、为什么删（哪一半是措辞 / 计数 / 内部写法 / 同一事实的第二次判决）、什么条件下该重新立。整份删的模块：无（所以不需要清 `window_ledger` 的冷启预算、`run_all_collect` 的三张字典与模块第二行自声明、也没有 import 它的地方要改）。

### 六、判不准 / 交票 16

1. **红要动本票射程之外的那份产品**（5 个模块，各一条）：
   - `test_71_environment_boundary`：留下那三条判的是 `tests/run_all_collect.py` 里的 `EnvironmentBoundarySuite`（worker 边界）。要红得把那份实现弄坏，而它在 `tests/run_all_collect.py`（runner 本体），不在本票的 24 个模块里，也不在"副本"能覆盖的范围（用例自己在假仓库里跑真 runner）。
   - `test_158_the_source_read_audit`：同样，钩子住在 `tests/run_all_worker.py`。
   - `test_run_all_foreign_binary`：外来产物的判定住在 `tests/run_all.py`（图与 header 的 not-run 那一格）。
   - `test_run_all_lock`：锁住在 `tests/run_all.py`，且留下那三条各自要起真整跑与真进程。
   - `test_141_the_fixture_the_judgment_assumes`：留下两条只读 `assets/fixtures` 的字节与本地数学，不碰产品；要红就得改夹具的字节，而 `assets/` 不在本票射程。
   这五条按票面口径逐条交票 16。
2. **`test_run_all_cold_start_budget.test_every_window_module_is_covered_and_every_budget_is_a_real_module` 在我这一趟之前就是红的**（不是本票造成的）：HEAD `66108bdf` 上 `tests/test_67_help_is_visible.py` 已经没有 `# WINDOW-MODULE:` 标记，而 `tests/window_ledger.py` 还留着它的预算行（第 23 行）与宿主理由行（第 589 行）。两条修法都在本票射程外（`test_67` 与 `window_ledger.py` 都不是本组模块）：要么删那两行，要么把标记补回去。我没有为了让读数变绿而删掉这条结构判据。
3. **删了它就没人看着产品的那几条**（点名 + 理由，按用户口径要报）：
   - `tests/test_11_cli_closure.py`：`tools/fk_ik_edit_pipeline.py` 与 `mise-tasks/fk_ik_edit_pipeline.py` 现在只剩"跑得通、落一份非空 VMD"一条正控看着。原来十一条判的是那份示例脚本的四个 step 名、任务入口的 shebang/#MISE、它不硬编码盘符、它放在 `tools/` 下、三条失败按 step 号当退出码 —— 全是那份脚本**怎么写**，产品换一种同样正确的写法就红。代价是：那份脚本以后没人判"四个步骤都走到了"。重新立的条件写在模块 docstring 里（脚本进包，或它的 step 编号进答案的格子）。
   - `tests/test_121_the_digest_operator.py`：控制台面板那条路算出的摘要现在没人看着（它与脚本那条路同值那一条删了，理由：同一件坏事的第三次判决）。要重新立的条件：控制台那条路不再与另两条共用同一份实现。
   - `tests/test_24_camera_interp_byte_order.py`：真 MMD 产物的 sha256 不再被钉住（那是一份冻结的旧录制 pin）。今天只看那块字节的**形状**（连续 4 字节 + 语义读法）。若有人换了那两个文件，字节形状仍然会红；但"换成另一份同样形状的产物"看不出来。
   - `tests/test_153_the_session_frame_and_its_device.py`：另一支动作带进来的相机现在没人判（与编辑器相机那一条是同一事实的两个臂）。只在"会话的视图相机"这一层留下了判据。
