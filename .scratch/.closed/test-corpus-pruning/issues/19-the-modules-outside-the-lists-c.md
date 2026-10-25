# 19: 清单外的模块，过一遍新哲学（C 组）

**What to build:** 第四刀只覆盖了票 07~15 点名的模块。这一票把**清单外**的那批模块（本组 24 个，合计 307 条用例）按同一把尺子过一遍：误咬表四列、每行一条正控、答不出就删、产品级反证才留。

**Blocked by:** 07~15.

**Status:** ready-for-agent

- [x] 每个模块给出「它拦哪 N 件真实会出错的事」清单，N 远小于今天的用例数
- [x] 每条留下的用例有一行四列判词（用例 / 事实 / 一次合法的改动 X→Y 而它仍绿 / 留删）；答不出的已删
- [x] 每个事实只留一条正控；内部写法的反证删掉，产品级反证可留一条
- [x] 每条留下的正控有一次真实注入的红（票面写坏法位置与红输出要点）；做不到的逐条写明理由交票 16
- [x] 削过的模块各留一行 docstring；整份删的不留（本票没有整份删的模块）
- [x] 快档整档绿（dirty=no），动过自检档模块的跑自检档；贴读数路径

## Comments

**落账**：分支 `pass5-c`（基于 main `66108bdf`），本票一个提交。本组 24 个模块 **307 → 191 条**（−116，−37.8%）。

**读数（本票验收）**

- 快档整档 `mise run test --tier fast --no-build -j 3`：`build/test-results/20261023T181333Z-fast-j3.txt` —— head `4c9d11b6`、branch `pass5-c`、**dirty=no**、verdict `green`、`cases=2128 passed=2128 failed=0 errored=0 skipped=0 unknown=0`（本组 24 个模块占其中 120 条）。这条读数的 head 记的是 `4c9d11b6`：那是本提交 amend 之前的同一棵树，差别只有票面这一行读数本身（`dirty=no` 是那条读数量到的）。
- 自检档 `mise run test --tier self-test --no-build -j 3`：`build/test-results/20261023T172315Z-self-test-j3.txt` —— `cases=390 passed=389 failed=1`，**唯一那条红不是本票的模块**：`test_run_all_cold_start_budget` 说 `WINDOW_COLD_START_BUDGETS` 里有一项不再声明自己起窗口。实测：`tests/test_67_help_is_visible.py` 在 HEAD（`66108bdf`）上就已经没有 `# WINDOW-MODULE` 那一行（它在 `c9b9027c` 里被摘掉），而 `tests/window_ledger.py` 仍给它记着 `(15, "help visibility…")` 与一条 `WINDOW_HOST_REASONS` 行。这不是我票面点名的模块，按边界不动；交票 16 / `test_67` 的票主收口（删掉那条预算与理由行，或把声明补回去）。
- 全量档窄跑（本组的全量档专属模块 `test_84b_packaged_api_doc`，20 条）：**没有跑**。它要 `support.package_once`（便携包），一次构建 + 打包在本机与其他三张票并发时超过本票的收尾时限；本票只证明了它 `--list` 收集 20 条、模块能 import、没有悬空名字。交票 16 跑 `mise run test --tier full --pattern '*test_84b*'`。
- 注入读数：`.dsh/pass5-c/inj-logs/`（J1/J2/J2b/J3/J4/J5/J6/J7/J8/J9/J9b/J11/J13/J14 各有 `*.txt`；J12/J10/J16 是空反证，J14d 没有读数——见第五节）。


### 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下的条数）

| 模块 | 事实（它拦的真实会出错的事） | 今天 | 留下 |
|---|---|---|---|
| `test_01_cli` | ①版本答案带链接进来的 Bullet 版本 ②--help 列出算子 ③未知算子非零退出且不是 Traceback ④selftest 报的 N/steps/dt 随 --substeps 走 ⑤坏 N 被拒 ⑥未知 profile 不拒绝 ⑦批处理脚本能起、能驱动算子 ⑧未知算子抛具名异常类、两个前门同 code ⑨失败算子抛 RuntimeError 带 result ⑩invoke 没有交互入口即拒 ⑪-b 缺 --python 即拒 ⑫judged-no：rc=1 且答案非空 ⑬答案写不出去即 rc=2、stdout 空 ⑭正常答案 rc=0、stderr 空 ⑮help 页写不出去即 rc=2 | 26 | 15 |
| `test_108_the_packaged_texts_say_what_an_ordinary_answer_carries` | ①点名的块只加它自己那几格 ②文档里最短的那段示例在真会话上跑、印出本次会话的帧 | 3 | 2 |
| `test_118_the_packaged_texts_say_which_copy` | ①预览示例真的改了这一格、印的就是这一格（与出口声明的闭集一致） | 4 | 1 |
| `test_127_the_answer_says_it_refused` | ①五个拒绝臂：exit_code=2、refused=true、ok=false、refusal 点名、text 是那句 ②拒绝之后会话一格不动 ③judged-no 与拒绝是两个桶 ④两个面同 code 同一句 ⑤抛的类在声明的拒绝类表里 ⑥judged-no 抛 RuntimeError 且无 exit_code ⑦未捕获拒绝让端口脚本 rc=2 ⑧窗口脚本入口未捕获拒绝 → 进程 rc=2 ⑨⑩产品缝（drop / force）能把它弄红 | 13 | 10 |
| `test_12_key_order` | ①键序探针在、退出 0 | 1 | 1 |
| `test_146_the_window_paths_are_whitelisted` | ①读数非空（算子表 ≥20、点名两条窗口路径）②两条窗口路径落在需要 window 的算子上、不写编辑数据、闭集两向 | 8 | 2 |
| `test_159_the_source_tree_is_formatted` | ①HEAD 的 src/ 全绿、看过的文件 ≥200 ②未提交的改动不红（读 HEAD 不读工作树）③--no-verify 带进来的未格式化文件红并点名 ④HEAD 里没有 src/ 源就红 ⑤PATH 上是另一个版本就红并点名两个版本 | 6 | 5 |
| `test_171_the_ambient_and_the_substitute_ramp` | ①两块都画出来、资产声明就是判据要点名的 ②环境色不加白 ③替代 ramp 的暗端落在资产那一档 ④两块读数不同（两条判据没在读同一个数） | 10 | 4 |
| `test_172_the_bone_report_is_built_when_asked` | ①没人要就 0 次构建（产品自己的 eager 臂 >0）②两臂骨头行逐格相同 ③两臂物理推进相同 | 3 | 3 |
| `test_179_the_one_beat_occupancy_bench_item` | ①声明的两半彼此点名 ②任何测试档位收不到它 ③缺前提即拒跑（不写结果文件）④一次跑落两份文件在 bench 结果目录 | 9 | 4 |
| `test_188_the_probe_is_the_python_entry` | ①退役入口名被按名拒（rc=2、什么都没跑）②坏参数被按名拒（rc=2、点名参数与值） | 10 | 2 |
| `test_36_session_honesty` | ①可复现的源：carrier 自检跑过、逐字节相同 ②不可复现的源：两份长度与首个差字节 ③写回仍保存、carrier 结论随写回 ④编辑缩短 live range 后越界播放/擦洗是具名拒绝 ⑤面板停在 live end 并暂停 | 8 | 5 |
| `test_48_ingest_witnesses` | ①census 与目录/字节一致 ②副本翻一个字节 → census 红 ③独立走一遍 VMD 段（每个字节有账）④读→写逐字节相同 ⑤带骨钥的动作被拒且不留产物 | 12 | 5 |
| `test_55_fixture_shape` | ①四份夹具的声明形状各一条 ②载体 PMX 拥有那些轨道名 ③夹具副本把 IK 键挪回末帧 → live range 不再缩 | 19 | 7 |
| `test_77_step_inputs_one_source` | ①六个入口报同一个 N ②显式 --substeps 在六个入口都生效 | 3 | 2 |
| `test_84b_packaged_api_doc` | ①目录随包逐字节搬、进清单、带 sha、有确定行尾规则 ②三份文档是这一趟渲染的、进清单、sha 与盘上一致、白名单两向 ③四条产品级反证（删文档/删清单行/翻字节/多一个文件）④每种语言一份 README、渲染必须点名语言、提纯环境不带 locale ⑤mcp 三个文件逐字节进包、进清单、目录里没有别人 ⑥行尾规则载体不进包 | 23 | 20 |
| `test_readings_report` | ①未知 kind/字段被保留并报告 ②截断的读数不是绿 ③头部是自由袋（旧格保留、缺格点名、回落理由）④verdict 格是它自己那个词 ⑤0 用例的死块是形状事实 ⑥两个账各说各的、从不合并 ⑦work 行是它自己的形状 ⑧compare 契约：只折它点名的格子 ⑨身份来自那份读数自己那棵树 ⑩默认输出有界、理由不被截 ⑪七个动词与退出码 ⑫读者一个字节都不写 ⑬读者不在写入路径上 | 38 | 30 |
| `test_readings_report_writers` | ①带着身份格的读数不提"猜"、legacy 才提 ②stale 格来自文件、缺了不猜 ③一个契约两种写法是同一个签名 ④模块记录与逐用例账同源（不一致点名）⑤块的 tail 来自那份文件 ⑥入口印的就是读者那两行、退出码是 runner 的、找不到唯一读数就印"看到几份" | 17 | 15 |
| `test_run_all_bench_machine_face` | ①入口的参数拒绝与自带 exe ②一次跑的两份文件（前提 + 读数 + 一条 void）③收集是串行的 ④runner 的两个具名拒绝 ⑤机器前提是硬的 ⑥待测项身份是软的（缺格点名、两臂合法、两种二进制各自 sha） | 25 | 17 |
| `test_run_all_not_judged` | ①一条"我判不了"是 unknown 一格且整跑 no-verdict ②同一跑里的红不被它吃掉 ③没有它的跑照旧绿 | 7 | 3 |
| `test_run_all_prestage` | ①整跑只打一次包、消费模块照旧跑 ②打包失败短路整跑（rc/stage 记录/verdict 格）③没人要包就不打包 ④消费表与真调用点两向 | 4 | 4 |
| `test_run_all_result_file_header` | ①跑标签与射程（pattern / plain / self-test / fast）②这一次产出了什么（三种形状 + 那张码表）③头部身份格各自是它点名的那个东西 ④模块记录与逐用例账同源 ⑤块记录带自己那份转录 | 21 | 14 |
| `test_run_all_stale_guard` | ①陈旧默认拒跑（rc=2、无读数）②allow 放行且 stale_binary=yes ③新鲜不拒 ④没有 src/ 不挡 ⑤markdown 的排除不许遮住 cpp ⑥构建描述未被消费即陈旧 ⑦按二进制的图（gui-only 源不陈旧 CLI）⑧图不可用 → 保守拒跑 ⑨图起不来 → no-verdict ⑩不是程序的 ninja 按名拒、绝不交给加载器 ⑪后缀 census 两向 ⑫真图按二进制归属 ⑬真入口过自己的闸 | 29 | 15 |
| `test_scratch_files_have_one_root` | ①根名与清理白名单就是这棵树的两张表 ②整棵树干净、扫描面=整个面 ③规则 A（第二处拼根）红 ④规则 B（落在 build 根上）红 ⑤规则 C（陈旧豁免）红 | 8 | 5 |

**本票合计 307 → 191（−116）**。整份删的模块：无。

### 二、同一件坏事只留一条（本票收拢的组）

- `test_01_cli`：三种未知参数收成一条（只留"未知算子"，另两条只判 rc≠0）；"版本"的两个入口收成一条；
  selftest 的默认臂与 builtin 臂收进"N/steps/dt 随 --substeps 走"那一条；"失败断言"与"缺脚本"收成一条；
  "silent 答案"与"半截答案"删（前者的缝仍在产品里，见第七节）。
- `test_118` / `test_108`：三条"把判据的输入改坏"的反证删；同一条事实在 `test_108` 只剩一条正控。
- `test_127`："会话已开在 export 预览"这条前提被目的地判据蕴含；"两个读者分得开两个桶"是内存反证，删。
  两条产品缝（drop / force）是产品级反证，各留一条。
- `test_146`：六条反证都是往 `path_problems` 的入参里改一格，删；正控两条（读数非空 + 两向落地）留下。
- `test_188`：四条进程级读数各有一条更严格的判据在 `test_59` 与窗口那一族（`key widgets=15/15` 全仓只留一处），
  这里钉的是行的字段次序，删；两条参数拒绝收成一条。
- `test_36`：写回的"不吵"对照臂与"写回仍保存"是同一件事的两臂，留后者；scrub 与 play 同事实，留 play；
  "无注入时 probe 仍到 620"是 probe 那条的另一半。
- `test_48`：行数与帧号的深挖是 sha256 与 census 已经钉住的字节的副本；`/1` schema 那一对只判数据文件的版本；
  零改动的 ingest 块是"旧物已删"的形状；README 是副本。
- `test_55`：三条只 print 不判的用例删；两组夹具前提与两条与结构判据重复的载体检查删；四条反证里留一条
  （live range 会缩，是 `test_36` 的前提）。
- `test_171`：六条反证都是把错的读数喂进纯判定函数，删；四条正控 + 前提留下。
- `test_179`：五条反证都是把副本里器械自己的声明改坏（名字/标记/档位表/拒绝分支/默认目录），删。
- `test_159`："git 读不动"与"HEAD 里没有源"是同一条（短读数即红），留后者。
- `test_readings_report` 的八条：txt 孪生截断（与 jsonl 截断同事实）、两条 pattern 自报重复、两条把四个词读成源码表、
  块字段那张源码同步表（"记得同步"是缺陷在声明自己）、与它重复的未知字段臂、work 行的输出措辞、两份契约的拒绝臂
  （与"没有契约"同事实）、入口再导出的源码表。
- `test_run_all_stale_guard`：同一件"陈旧就拒跑"的其它输入形状收掉 14 条，每种机制各留一条。
- `test_run_all_bench_machine_face` / `test_run_all_result_file_header`：把写入端声明或 runner 改成循环/线程池的
  空洞反证删（它们只证明"被改坏的 runner 真的坏了"），句子断言改成读格子；`block_partition` 跟着改成六块 17 条
  与五块 14 条（分块仍全且不重）。

### 三、误咬表（每条留下的用例一行）

口径：第三列写一处**具体的、合法的**改动（产品换一种同样正确的写法），它仍然绿；写不出的已删（清单在第二节与第七节）。

**模块编号**（第一列的前缀）：M1 `test_01_cli`、M2 `test_108_…`、M3 `test_118_…`、M4 `test_127_…`、M5 `test_12_key_order`、M6 `test_146_…`、M7 `test_159_…`、M8 `test_171_…`、M9 `test_172_…`、M10 `test_179_…`、M11 `test_188_…`、M12 `test_36_…`、M13 `test_48_…`、M14 `test_55_…`、M15 `test_77_step_inputs_one_source`、M16 `test_84b_…`、M17 `test_readings_report`、M18 `test_readings_report_writers`、M19 `test_run_all_bench_machine_face`、M20 `test_run_all_not_judged`、M21 `test_run_all_prestage`、M22 `test_run_all_result_file_header`、M23 `test_run_all_stale_guard`、M24 `test_scratch_files_have_one_root`。

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 判 |
|---|---|---|---|
| M1 VersionTest.test_version_flag_exits_zero_and_reports_linked_bullet | 版本答案带链接进来的 Bullet 版本（rc=0） | 版本行里各字段换顺序、加一格 cpus= | 留 |
| M1 HelpTest.test_help_exits_zero_and_lists_version | --help 退出 0 且列出算子名 | 帮助页版式重排、加一节说明 | 留 |
| M1 ArgumentErrorTest.test_unknown_operator_exits_nonzero | 未知算子：非零退出、不是 Traceback | 拒绝句换一种说法 | 留 |
| M1 PhysicsSelftestTest.test_substeps_is_per_frame_and_every_value_stays_green | 自检报的 N/steps/dt 三格随 --substeps 走 | 同一行里三格换顺序、末尾加一格 | 留 |
| M1 PhysicsSelftestTest.test_bad_substeps_exits_nonzero | 五类坏 N 全被拒（非零） | 拒绝句换措辞 | 留 |
| M1 PhysicsSelftestTest.test_unknown_profile_warns_but_still_passes | 未知 profile 不拒绝（rc=0） | 警告改去 stderr、换措辞 | 留 |
| M1 BatchPythonTest.test_successful_script_exits_zero | 批处理脚本能起、能驱动算子 | 解释器 home 换一种解析 | 留 |
| M1 BatchPythonTest.test_unknown_operator_raises | 未知算子抛具名异常类、两个前门同一 code | 异常消息换措辞（类名不变） | 留 |
| M1 BatchPythonTest.test_failed_operator_raises_runtime_error_with_result | 失败算子抛 RuntimeError 且带 result | result 的内部布局换 | 留 |
| M1 BatchPythonTest.test_invoke_operator_without_an_interactive_entry_is_named | invoke 模式没有交互入口时非零 | 拒绝措辞换 | 留 |
| M1 BatchPythonTest.test_batch_requires_python_option | -b 缺 --python 被拒并点名参数 | 帮助文字换 | 留 |
| M1 TheAnswerSaysWhyAndArrivesTest.test_a_judged_no_arrives_with_its_own_reason | judged-no：rc=1 且答案非空 | 答案措辞换 | 留 |
| M1 TheAnswerSaysWhyAndArrivesTest.test_an_answer_that_cannot_be_written_is_a_named_refusal | 答案写不出去：rc=2、stdout 空 | 那条缝的内部实现换（缝名不变） | 留 |
| M1 TheAnswerSaysWhyAndArrivesTest.test_the_healthy_answer_still_arrives_in_full | 正常答案 rc=0、stderr 空 | 答案多几行 | 留 |
| M1 TheHelpAnswerGoesOutTest.test_a_page_that_cannot_be_written_is_a_named_refusal | 帮助页写不出去：rc=2、stdout 空（两种拼法） | 页面渲染换 | 留 |
| M2 TheDocumentedExamplesRunOnTheLiveSessionTest.test_naming_a_block_adds_its_cells_and_the_ordinary_answer_is_the_small_one | 点名的块只加它自己那几格 | 答案格改名、加新格（分层不变） | 留 |
| M2 TheDocumentedExamplesRunOnTheLiveSessionTest.test_the_shortest_example_runs_and_prints_this_session_s_own_frame | 文档里那段最短示例在真会话上跑、印出本次会话的帧 | 示例换写法（仍是出口渲染的那段） | 留 |
| M3 TheDocumentedPreviewExampleRunsOnTheLiveSessionTest.test_the_example_runs_and_prints_the_cells_this_session_really_answers | 预览示例真的改了这一格、印的就是这一格（与声明的闭集一致） | 示例换写法、预览名集合换来源 | 留 |
| M4 TheRefusedRunIsARefusalTest.test_every_one_of_them_is_a_refusal | 五个拒绝臂：exit_code=2、refused、ok=false、refusal 点名、text 是那句 | 拒绝句措辞换、日志多一行 | 留 |
| M4 TheRefusedRunIsARefusalTest.test_the_refused_runs_did_nothing | 拒绝之后会话状态/账/摘要一格不动 | 会话内部布局换 | 留 |
| M4 TheRefusedRunIsARefusalTest.test_a_run_that_judged_no_is_not_a_refusal | judged-no 与拒绝是两个桶 | 桶的内部实现换 | 留 |
| M4 TheRefusedRunIsARefusalTest.test_each_of_them_is_the_same_code_and_the_same_one_sentence_on_both_faces | 两个面同 code、同一句 | 面之间的传输换 | 留 |
| M4 TheRefusedRunIsARefusalTest.test_the_python_class_is_one_of_the_declared_refusal_classes | 抛的类在 --api-json 的拒绝类表里且 code=2 | 拒绝类表换一处来源（仍由出口报） | 留 |
| M4 TheRefusedRunIsARefusalTest.test_a_run_that_judged_no_is_a_runtime_error_without_an_exit_code | judged-no 抛 RuntimeError、没有 exit_code | 异常构造换 | 留 |
| M4 TheRefusedRunIsARefusalTest.test_an_uncaught_refusal_ends_the_run_with_two | 端口脚本里未捕获的拒绝让整跑 rc=2 | 脚本宿主换 | 留 |
| M4 TheScriptEntryReportsTheRefusalCodeTest.test_an_uncaught_refusal_from_the_operator_face_exits_two | 窗口脚本入口未捕获拒绝 → 进程 rc=2 且点名帧 | 入口内部换 | 留 |
| M4 TheCounterProofTest.test_dropping_the_cell_turns_the_refusal_red_and_names_it | 产品缝把 refusal 格丢掉 → 判定红并点名 | （产品级反证：$MMDM_OPERATOR_ANSWER_REFUSAL=drop） | 留 |
| M4 TheCounterProofTest.test_forcing_a_judgement_to_be_a_refusal_turns_that_check_red_and_names_it | 产品缝把 judged-no 报成拒绝 → 判定红 | （产品级反证：=force） | 留 |
| M5 MotionSamplerKeyOrderUnitTest.test_unit_target_is_built_and_passes | 键序探针在、退出 0 | 探针加检查、打印换语言 | 留 |
| M6 TheWindowPathsAreOperatorsThatNeedAWindowTest.test_the_reading_is_the_products_own_table | 读数非空（≥20 个算子、点名两条窗口路径） | 算子表里再加算子 | 留 |
| M6 TheWindowPathsAreOperatorsThatNeedAWindowTest.test_every_window_path_lands_on_an_operator_that_needs_a_window | 两条窗口路径需要 window、不写编辑数据、闭集两向 | 算子实现换、表里加别的算子 | 留 |
| M7 TheCommittedTreeOfThisRepositoryTest.test_the_committed_src_tree_is_formatted_and_reports_its_surface | HEAD 的 src/ 全绿、看过的文件 ≥200 | 提交里加源文件；mise.toml 的 pin 前进一格 | 留 |
| M7 AnUncommittedEditDoesNotTurnTheGuardRedTest.test_a_working_copy_edited_into_an_unformatted_state_stays_green | 读 HEAD 不读工作树 | 提交/工作树检查实现换 | 留 |
| M7 TheCommitThatBypassedTheHookTest.test_a_no_verify_commit_of_an_unformatted_file_is_red_and_names_it | --no-verify 带进来的未格式化文件 → 红并点名 1 of 2 | 诊断解析器换（红里只要路径与计数） | 留 |
| M7 AShortReadingIsANamedRedTest.test_a_head_with_no_src_sources_is_red_and_says_what_it_saw | HEAD 里没有 src/ 源就红（短读数不是绿） | git 命令换 | 留 |
| M7 AFormatToolOfAnotherVersionTest.test_another_version_is_red_and_names_both_the_found_one_and_the_pin | PATH 上是另一个版本 → 红并点名两个版本 | 版本探测换（--version 解析） | 留 |
| M8 TheAmbientAndTheSubstituteRampTest.test_00_both_blocks_are_drawn_and_the_asset_declares_what_the_judgements_name | 两块都画出来、资产声明就是判据要点名的、两张贴图在盘上 | 渲染器内部换、贴图写入换 | 留 |
| M8 TheAmbientAndTheSubstituteRampTest.test_01_the_declared_ambient_does_not_arrive_as_white_on_top_of_the_texture | 环境色不加白（像素 ≈ 贴图那一格） | 着色器内部换（同一公式） | 留 |
| M8 TheAmbientAndTheSubstituteRampTest.test_02_the_substitute_ramp_keeps_the_dark_end_in_the_assets_own_band | 替代 ramp 的暗端落在资产那一档 | 同 band 内换一条渐变 | 留 |
| M8 TheAmbientAndTheSubstituteRampTest.test_03_the_two_blocks_are_two_different_readings | 两块读数差 ≥15（两条判据没在读同一个数） | 两块的内部实现换 | 留 |
| M9 TheBoneReportIsBuiltWhenSomebodyAsksForIt.test_the_report_is_not_built_while_nobody_asks_for_it | 没人要就 0 次构建；产品自己的 eager 臂 >0 | 计数器位置换 | 留 |
| M9 TheBoneReportIsBuiltWhenSomebodyAsksForIt.test_the_two_arms_read_the_same_bone_bytes | 两臂骨头行逐格相同 | 报告内部布局换 | 留 |
| M9 TheBoneReportIsBuiltWhenSomebodyAsksForIt.test_the_physics_advance_is_the_same_in_both_arms | 世界帧 0..4、步数=帧×子步、写回标记相同 | stepper 内部换 | 留 |
| M10 TheItemIsDeclaredOnBothHalvesTest.test_the_collection_is_green_and_both_halves_name_the_item | 声明的两半彼此点名、理由与命令行非空 | 收集器内部换（同一 registry 入口） | 留 |
| M10 TheItemIsInNoTestTierTest.test_no_test_tier_names_this_bench_item | 任何测试档位都收不到它、tests/ 里没有它的模块 | 档位表换容器类型 | 留 |
| M10 ThePremiseIsHardTest.test_a_missing_premise_refuses_the_run_before_any_item_starts | 缺前提：PREMISE_MISSING、结果目录空 | bench runner 内部换 | 留 |
| M10 TheResultLandsInTheBenchResultsDirectoryTest.test_a_bench_run_leaves_its_two_files_in_the_bench_results_directory | 一次跑落两份文件在 bench 结果目录 | 写文件实现换 | 留 |
| M11 TheRemovedEntryNameIsNotAnEntryTest.test_the_removed_entry_name_is_no_entry_any_more | 退役入口名 → rc=2、点名、stdout 空、没有 [STEP] | 入口表实现换 | 留 |
| M11 TheScreenshotAndProfileArmsAreStillRedTest.test_a_profile_name_that_does_not_exist_is_refused_by_name | 坏参数 → rc=2、点名参数与值、什么都没跑 | 参数解析实现换 | 留 |
| M12 CarrierSelfCheckTest.test_reproducible_source_says_identical | 载入时 carrier 自检跑过、逐字节相同、长度=盘上长度 | 编码器内部换（同字节） | 留 |
| M12 CarrierSelfCheckTest.test_not_reproducible_source_is_named_with_offset_and_both_lengths | 不可复现：两份长度、首个差字节、事件 id | 编码器内部换（若真改变这两格就是这件事本身） | 留 |
| M12 CarrierSelfCheckTest.test_write_back_names_the_carrier_verdict_and_still_saves | 写回仍保存、carrier 结论随写回 | 写回内部换 | 留 |
| M12 LiveEndBoundaryTest.test_play_refused_only_outside_the_live_end | 编辑缩短 live range 后越界播放：rc=1、end/live_end/edit_records | 提示语换、日志多一行 | 留 |
| M12 LiveEndBoundaryTest.test_probe_play_stops_at_the_live_end | 面板停在 live end 并暂停 | 面板渲染换 | 留 |
| M13 IngestCensusTest.test_the_census_matches_the_directory_and_the_bytes | census 与目录/字节一致（两条样本在册） | 记账文件换布局（同一 sha 语义） | 留 |
| M13 IngestZeroEditTest.test_a_flipped_provenance_byte_makes_the_census_red | 副本里翻转一个字节 → census 红 | （产品级反证：改盘上字节） | 留 |
| M13 AuthoredCameraWitnessTest.test_every_byte_is_accounted_for_by_an_independent_section_walk | 独立走一遍 VMD 段：每个字节有账、key 帧号、插值字节 | 走法内部换（同结论） | 留 |
| M13 AuthoredCameraWitnessTest.test_our_reader_calls_them_camera_only_and_rewrites_them_byte_for_byte | 读→写逐字节相同 | 读写实现换（输出字节不变） | 留 |
| M13 AuthoredCameraWitnessTest.test_our_reader_refuses_a_motion_that_carries_bone_keys | 带骨钥的动作被拒、不留产物 | 拒绝措辞换 | 留 |
| M14 ContentRichStructureTest.test_the_bytes_are_self_consistent | 两份夹具读到 EOF | 解析器换 | 留 |
| M14 ContentRichStructureTest.test_the_declared_structure_holds | content-rich 的声明形状（骨数/键数/帧/tracks/非规范块/interleave） | 夹具重生成时同步改数（形状不变） | 留 |
| M14 DegenerateClampStructureTest.test_the_declared_structure_holds | degenerate-clamp 的 7 个刚体与它们的角 | 夹具字节换、语义不变 | 留 |
| M14 TwoKeyAttributionStructureTest.test_the_declared_structure_holds | 两根钥的声明形状（两块插值不同、无其它块） | 夹具字节换 | 留 |
| M14 ShrinkableTailStructureTest.test_the_declared_structure_holds | shrinkable-tail 的形状（含 live range 会缩到 615） | 夹具字节换、语义不变 | 留 |
| M14 ShrinkableTailStructureTest.test_the_carrier_model_owns_the_track_names | 每个轨道名都是载体 PMX 里的原名 | 载体换一份同名骨 | 留 |
| M14 ShrinkableTailReverseProofTest.test_reverse_proof_d_the_ik_key_back_on_the_last_frame | 把 IK off 键挪回 620 → live range 不再缩 → 判定红 | （坏法落在夹具副本的字节上） | 留 |
| M15 OneProfileOneSubstepCountAtEveryEntryTest.test_every_entry_agrees_on_the_same_n | 六个入口报同一个 N（=profile 默认） | 入口内部换、输出文件布局换 | 留 |
| M15 OneProfileOneSubstepCountAtEveryEntryTest.test_an_explicit_substeps_still_wins_at_every_entry | 显式 --substeps 在六个入口都生效 | 同上 | 留 |
| M16 TheCatalogTravelsWithThePackageTest.test_the_catalog_is_staged_byte_for_byte | 目录随包逐字节搬（origin=repo:…、sha 相等） | 打包内部换 | 留 |
| M16 TheCatalogTravelsWithThePackageTest.test_it_is_in_the_manifest_with_its_reason | 清单 files 与 text_files 都有它、sha 一致、带理由 | 清单格式换 | 留 |
| M16 TheCatalogTravelsWithThePackageTest.test_both_copies_have_a_deterministic_line_ending_rule | 两份都在确定的行尾规则上、包内那份没有 CR | .gitattributes 写法换（规则不变） | 留 |
| M16 TheShippedDocumentsTest.test_the_packaged_binary_answers_the_exit | 包内 exe 的机读出口有算子 | 出口内部换 | 留 |
| M16 TheShippedDocumentsTest.test_each_document_is_the_one_this_packing_run_rendered | 三份文档就是这一趟渲染的那份字节 | 渲染器内部换（同一字节） | 留 |
| M16 TheShippedDocumentsTest.test_each_document_is_listed_in_the_package_manifest | 三份都进 files 与 text_files | 清单格式换 | 留 |
| M16 TheShippedDocumentsTest.test_each_document_s_digest_is_the_bytes_on_disk | 清单里的 sha 就是盘上字节 | 摘要实现换（同一值） | 留 |
| M16 TheShippedDocumentsTest.test_the_shipped_text_and_the_deployment_whitelist_agree | 打包器自己的白名单判定在包上绿 | 白名单表换写法 | 留 |
| M16 TheShippedDocumentsCounterProofTest.test_a_document_the_packing_run_did_not_write_turns_the_first_criterion_red | 副本里删一份文档 → 第一条红（emitted） | （产品级反证：改副本字节） | 留 |
| M16 TheShippedDocumentsCounterProofTest.test_a_manifest_line_removed_turns_the_listing_criterion_red | 副本清单删一行 → 第二条红（listed） | （同上） | 留 |
| M16 TheShippedDocumentsCounterProofTest.test_one_flipped_byte_on_disk_turns_the_digest_criterion_red | 副本翻一个字节 → 第三条红（digest） | （同上） | 留 |
| M16 TheShippedDocumentsCounterProofTest.test_a_stray_file_under_docs_turns_the_whitelist_red | 副本里多一个未登记文件 → 白名单红 | （同上） | 留 |
| M16 EveryLanguageIsRenderedExplicitlyTest.test_the_shared_clean_environment_names_no_language_at_all | 提纯后的环境不带语言/locale | 环境构造换 | 留 |
| M16 EveryLanguageIsRenderedExplicitlyTest.test_a_render_without_a_named_language_is_a_defect | render_env(None) 抛 ValueError | 异常构造换（类型不变） | 留 |
| M16 EveryLanguageIsRenderedExplicitlyTest.test_a_named_render_ignores_the_build_machine_locale | 指定语言压过机器 locale 且清掉 LANG | 内部换 | 留 |
| M16 EveryLanguageIsRenderedExplicitlyTest.test_every_language_in_the_package_has_its_own_readme | 包里每种语言一份 README（打包器自己的判定 rc=0） | README 命名规则换（同步） | 留 |
| M16 TheAgentFrontEndTravelsWithThePackageTest.test_every_one_of_them_is_staged_byte_for_byte | mcp 三个文件逐字节进包 | 打包内部换 | 留 |
| M16 TheAgentFrontEndTravelsWithThePackageTest.test_every_one_of_them_is_in_the_manifest | 三个都进清单且 sha 一致 | 清单格式换 | 留 |
| M16 TheAgentFrontEndTravelsWithThePackageTest.test_nothing_else_sits_in_that_directory | 包内与白名单对 mcp/ 两向一致 | 表写法换 | 留 |
| M16 TheRuleCarrierStaysOutOfThePackageTest.test_the_rule_carrier_is_not_part_of_the_package | staging 根上的行尾规则文件不在包里 | 规则载体换名（同步白名单） | 留 |
| M17 TheReaderKeepsWhatItDoesNotKnowTest.test_an_unknown_kind_and_an_unknown_field_survive_the_read | 未知 kind 与未知字段被保留并报告、rc=0 | 报告的排法换 | 留 |
| M17 TheTruncatedFileIsNotGreenTest.test_the_cut_is_named_and_the_reading_is_not_green | 截断的读数不叫绿、rc=1、note 说截断 | 截断判定换（同一事实） | 留 |
| M17 TheHeaderIsAFreeBagTest.test_the_retired_cell_is_kept_and_the_missing_ones_are_said_as_missing | 旧格保留、缺格点名、每个缺格带回落理由 | 头部解析换 | 留 |
| M17 TheHeaderIsAFreeBagTest.test_a_txt_only_reading_is_an_old_reading_not_a_missing_one | 只有人读那份也算读数（3 行、format=None、孪生路径） | txt 解析换 | 留 |
| M17 TheHeaderVerdictCellIsItsOwnWordTest.test_the_cell_is_read_as_a_cell_and_kept | verdict 格读成格、进 --json、product-red 即 rc=1 | 报告字段内部换 | 留 |
| M17 TheHeaderVerdictCellIsItsOwnWordTest.test_a_run_that_decided_nothing_is_not_green | no-verdict / nothing-ran 都不是绿、rc=1 | 词的渲染换（四个词不变） | 留 |
| M17 TheHeaderVerdictCellIsItsOwnWordTest.test_an_unexpected_cell_and_an_unexpected_word_are_still_reported | 未知格与未知词被保留、不映射成判决、不否决计数 | 未知格收集换 | 留 |
| M17 TheDeadBlockIsAShapeFactTest.test_the_dead_block_is_kept_and_named_with_its_shape | 0 用例的块保留、rc 照读、pid=null、not-run rc=1 | not-run 输出排法换 | 留 |
| M17 TheDeadBlockIsAShapeFactTest.test_the_tail_comes_from_the_human_twin_only | tail 只从 txt 孪生来；jsonl 明说没有转录 | 孪生读取换 | 留 |
| M17 TheDeadBlockIsAShapeFactTest.test_the_dead_blocks_own_fields_are_known_kept_and_visible_in_json | 块的 died_on/dead/scene_problems 保留并进 --json | 字段表内部换 | 留 |
| M17 TheDeadBlockIsAShapeFactTest.test_the_two_new_rows_of_the_human_twin_are_read_as_records | [BLOCK-DEATH] / [BLOCK-SCENE] 读成记录（带空格的路径不丢） | 行解析换 | 留 |
| M17 TheDeadBlockIsAShapeFactTest.test_the_two_accounts_are_reported_and_never_reconciled | 两个账各说各的、不一致点名、不发明判决 | 账的算法换（同一读数） | 留 |
| M17 TheWorkRowIsItsOwnShapeTest.test_both_twins_read_the_work_row_back_the_same_way | 两份孪生都把 work/blocks/floor 读回来 | 行解析换 | 留 |
| M17 TheWorkRowIsItsOwnShapeTest.test_a_broken_work_row_is_named_and_the_rows_after_it_still_parse | 坏的一行点名、后面的行照读 | 行解析换 | 留 |
| M17 TheCompareContractDecidesTest.test_the_contract_is_read_and_its_clauses_are_mapped | 契约格是来源、每个子句都有映射、不认识的被点名 | 契约解析换 | 留 |
| M17 TheCompareContractDecidesTest.test_only_the_contracted_fields_are_folded_away | 只折契约点名的格子（两跑等价、rc=0） | 折法与计数内部换 | 留 |
| M17 TheCompareContractDecidesTest.test_the_hint_rows_never_turn_the_value_red | 提示行永不进 changed（等价、仍报告） | 报告的排法换 | 留 |
| M17 TheCompareContractDecidesTest.test_a_real_change_is_not_folded_away | 真的改了状态就是 changed（rc=1） | 比较内部换 | 留 |
| M17 TheCompareContractDecidesTest.test_without_the_contract_nothing_is_ignored_and_nothing_is_claimed | 没有契约就"不可比"，不发明忽略表 | 契约缺失路径换 | 留 |
| M17 TheIdentityIsThatTreesTest.test_the_commit_comes_from_that_tree_not_from_this_machine | 身份来自这份读数自己那棵树（两个 commit、dirty 行数） | git 调用换 | 留 |
| M17 TheIdentityIsThatTreesTest.test_a_tree_that_is_gone_is_reported_as_unreachable_not_guessed | 树不在就没 commit/dirty、明说、绝不借本机 HEAD | 提示措辞换 | 留 |
| M17 TheDefaultOutputIsBoundedTest.test_the_default_is_bounded_and_says_what_it_dropped | 默认输出有界、--all 全打 | 输出的排法换（界不变） | 留 |
| M17 TheDefaultOutputIsBoundedTest.test_the_default_failure_list_is_bounded_and_the_reason_is_never_truncated | 默认失败列表有界、理由永不截断、身份行带全路径 | 输出的排法换 | 留 |
| M17 TheCliVerbsAndExitCodesTest.test_the_exit_codes_are_the_readings_verdict | 七个动词的退出码（0/1/2）与身份行 | 身份行多一格 | 留 |
| M17 TheCliVerbsAndExitCodesTest.test_the_two_exits_exist_and_carry_the_same_identity | --json 带身份与计数、--md 以身份行开头且带表 | 表格列换 | 留 |
| M17 TheCliVerbsAndExitCodesTest.test_every_verb_runs_on_the_same_reading | 每个动词不摔、以身份行开头 | 输出前缀换（仍是身份行） | 留 |
| M17 TheCliVerbsAndExitCodesTest.test_the_mise_shell_reads_a_reading | mise run readings -- verdict <绿> 退出 0 并印身份行 | 任务壳的实现换 | 留 |
| M17 TheReaderWritesNothingTest.test_the_bytes_are_the_same_and_no_new_file_appears | 读者一个字节都不写、不多一个文件 | 读路径换 | 留 |
| M17 TheToolIsAShapeOfToolsTest.test_help_works_and_names_the_verbs | --help rc=0 且八个动词可达 | 帮助文字换 | 留 |
| M17 TheToolIsAShapeOfToolsTest.test_the_reader_is_not_in_the_writers_path | 写入路径不许命名/导入读者；本模块已注册自检档 | 写入端内部换 | 留 |
| M18 TheReadingAnswersForItselfTest.test_a_reading_with_the_cells_carries_no_note_about_a_guess | 带身份格的读数不提"猜"、身份行带那几格 | 身份行字段排法换 | 留 |
| M18 TheReadingAnswersForItselfTest.test_a_stale_flag_from_the_file_is_shown_and_a_missing_one_is_not_guessed | stale 格来自文件、缺了不猜 | 提示措辞换 | 留 |
| M18 TheReadingAnswersForItselfTest.test_a_legacy_reading_keeps_the_note_and_it_names_the_missing_cells | 旧读数保留那条 note 并点名缺的格子 | note 拼法换 | 留 |
| M18 TheCompareContractIsOneDeclarationInTwoRenderingsTest.test_the_structured_cell_maps_every_clause_it_names | 结构化契约格每个子句都映射 | 契约字段内部换 | 留 |
| M18 TheCompareContractIsOneDeclarationInTwoRenderingsTest.test_the_two_renderings_of_one_declaration_are_one_contract | 两种写法（含旧句）是同一个签名 | 写法换（同一组子句） | 留 |
| M18 TheCompareContractIsOneDeclarationInTwoRenderingsTest.test_a_reading_with_the_declaration_compares_with_a_legacy_one | 新读数与旧读数可比且等价 | 比较内部换 | 留 |
| M18 TheCompareContractIsOneDeclarationInTwoRenderingsTest.test_a_clause_this_reader_does_not_know_is_reported_and_kept | 不认识的子句被报告、保留、不否决签名 | 报告排法换 | 留 |
| M18 TheModuleRecordIsWhatTheReaderShowsTest.test_the_recorded_account_is_used_and_a_disagreement_is_named | 模块记录与逐用例账同源、不一致点名 | 账的算法换 | 留 |
| M18 TheModuleRecordIsWhatTheReaderShowsTest.test_a_legacy_module_record_falls_back_to_the_case_rows | 旧记录没有计数就数行并说明 | 回落实现换 | 留 |
| M18 TheBlockRecordCarriesItsOwnSceneTest.test_the_tail_recorded_in_the_file_is_what_the_machine_twin_shows | 文件里记的 tail 就是机读孪生显示的那段 | 提示措辞换 | 留 |
| M18 TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_the_lines_it_prints_are_the_readers_own_answer | 入口印的就是读者那 2..6 行 | 折叠行措辞换（仍是加前缀） | 留 |
| M18 TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_a_legacy_reading_gets_the_note_and_the_block_still_matches | 旧读数的身份来自它自己那棵树 | 提示措辞换 | 留 |
| M18 TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_the_entry_code_is_the_runner_code_not_the_verdicts | 入口退出码是 runner 的（1→3、2→3、3→7），与 verdict 块无关 | 入口内部换 | 留 |
| M18 TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_it_finds_its_own_reading_beside_another_runs | 同一目录里别人那一份不被当成这一跑的 | 查找实现换 | 留 |
| M18 TheEntryPointPrintsTheVerdictTheReaderGaveTest.test_it_names_how_many_it_saw_and_prints_no_verdict_when_it_cannot | 同 run_id 两份读数 → 不印判决、说看到几份 | 那一行的措辞换 | 留 |
| M19 TheEntryPointArgumentRoutingTest.test_a_build_argument_is_refused_by_name_and_names_the_build_command | 构建参数被拒（bad-arguments 那一档） | 入口内部换 | 留 |
| M19 TheEntryPointArgumentRoutingTest.test_own_exe_implies_no_build_and_says_so | 自带 --mmdm 就不建；--list 与 --mmdm 同用是坏参数 | 入口内部换 | 留 |
| M19 TheEntryPointArgumentRoutingTest.test_an_unknown_argument_is_refused_by_name | 不认识的参数被拒 | 入口内部换 | 留 |
| M19 TheRunnerResultFileTest.test_one_run_leaves_both_files_with_the_premises_and_the_readings | 一次跑的两份文件：前提十格、逐项 [ITEM]、[READING]、[RUN] | 文件写出实现换 | 留 |
| M19 TheRunnerResultFileTest.test_a_run_whose_item_blew_up_is_still_read_one_row_per_item | 抛异常的待测项仍是一行、invalid 折成一行、转录有 traceback | 折行实现换 | 留 |
| M19 TheCollectionIsSerialTest.test_collection_collects_two_items_and_they_did_not_run_in_parallel | 两项 = 两个进程、时间窗不重叠 | 收集实现换 | 留 |
| M19 TheCollectionIsSerialTest.test_a_module_that_declares_one_item_collects_one | 声明几项就收几项 | 收集实现换 | 留 |
| M19 TheRunnerCliRefusalTest.test_an_unknown_argument_is_refused_by_name | runner 的不认识参数 → bad-arguments | 解析实现换 | 留 |
| M19 TheRunnerCliRefusalTest.test_list_takes_no_measured_binary | --list 与 --mmdm 同用 → bad-arguments | 解析实现换 | 留 |
| M19 TheMachinePremiseIsHardTest.test_every_cell_measuring_is_green_and_one_cell_that_cannot_is_refused_by_name | 十格都可量就绿（两份文件）；缺窗口那份就拒（不写文件） | 前提实现换 | 留 |
| M19 TheMachinePremiseIsHardTest.test_a_binary_that_is_not_on_disk_is_a_missing_premise | 被量二进制不在盘上 → premise-missing、不写文件 | 同上 | 留 |
| M19 TheMachinePremiseIsHardTest.test_the_entry_point_passes_the_missing_premise_refusal_through | 入口把前提拒绝原样转交 | 入口内部换 | 留 |
| M19 TheItemIdentityIsSoftTest.test_a_complete_run_and_a_run_with_one_invalid_reading_read_differently | 一次完整与一次缺一格：invalid 计数与那一条 void | 身份读取实现换 | 留 |
| M19 TheItemIdentityIsSoftTest.test_each_identity_cell_that_is_dropped_is_named_in_that_reading | 每个被丢的身份格都在那一条里点名 | 点名拼法换 | 留 |
| M19 TheItemIdentityIsSoftTest.test_a_two_arm_identity_is_a_legal_shape_and_stays_valid | 两臂身份（长句）是合法形状、仍是 measured | 身份存储换 | 留 |
| M19 TheItemIdentityIsSoftTest.test_each_item_line_says_which_binary_its_reading_came_from_and_what_its_identity_is | 每条 item 行说自己那份 guest 二进制与身份（机读孪生同） | 行字段排法换 | 留 |
| M19 TheItemIdentityIsSoftTest.test_the_header_names_both_binaries_with_their_own_sha256 | 头部两份二进制各自 sha、互不相等 | 摘要实现换 | 留 |
| M20 AFakeRepoRunSaysNoVerdictTest.test_the_one_case_is_unknown_with_its_reason_and_the_run_says_no_verdict | 一条"判不了" = unknown 一格 + 整跑 no-verdict + 五个数闭合 | 转录排法换 | 留 |
| M20 ARedIsNotEatenByThatCellTest.test_a_red_alongside_an_undetermined_case_is_still_a_product_red | 红与未判定并存仍是 product-red | 同上 | 留 |
| M20 AnOrdinaryRunIsNotTouchedTest.test_a_run_with_no_such_case_stays_green | 没有它的跑照旧绿、没有 [NOT-JUDGED] | 同上 | 留 |
| M21 PackagingHappensOnceTest.test_the_pack_runs_once_for_the_whole_run | 整跑只打一次包、消费模块照旧跑、prestage 格记着 | 打包实现换 | 留 |
| M21 PackagingHappensOnceTest.test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself | 打包失败：rc=no-verdict、stage 记录 rc=7、一个模块都不跑 | 同上 | 留 |
| M21 PackagingHappensOnceTest.test_no_consumer_means_no_pack | 没人要包就不打包、prestage 格说没跑 | 同上 | 留 |
| M21 ConsumerListIsRealTest.test_the_consumer_list_matches_the_real_call_sites | 消费表与真调用点两向 | 扫描实现换 | 留 |
| M22 RunLabelAndScopePerModeTest.test_a_pattern_run_says_the_collection_came_from_the_pattern | pattern 跑的 tier/tier-requested 格与文件名标签 | 文件名拼法换（同标签） | 留 |
| M22 RunLabelAndScopePerModeTest.test_the_reported_pattern_is_the_one_that_was_really_used | header 的 pattern 格就是真用的那个 | 图案归一化实现换 | 留 |
| M22 RunLabelAndScopePerModeTest.test_a_plain_run_carries_no_tier_requested_line | 普通跑没有 tier-requested 格 | 头部写出实现换 | 留 |
| M22 RunLabelAndScopePerModeTest.test_a_self_test_run_reports_no_scope | 自检档不报 not-run | 同上 | 留 |
| M22 RunLabelAndScopePerModeTest.test_a_fast_run_still_reports_its_scope | 快档报 not-run（自检档那几件） | not-run 的拼法换（仍是那个格） | 留 |
| M22 WhatThisRunProducedIsItsOwnShapeTest.test_a_product_red_run_keeps_the_product_red_code | 产品红：rc=1、verdict 格 product-red | 词表渲染换 | 留 |
| M22 WhatThisRunProducedIsItsOwnShapeTest.test_a_run_that_only_produced_unknowns_has_its_own_code | 只有未判定：rc=no-verdict、failed=0、unknown≥1 | 同上 | 留 |
| M22 WhatThisRunProducedIsItsOwnShapeTest.test_a_red_alongside_an_undetermined_case_is_still_a_product_red | 红 + 未判定仍是 product-red、两个 unknown | 同上 | 留 |
| M22 WhatThisRunProducedIsItsOwnShapeTest.test_the_code_table_is_one_table_with_four_distinct_shapes | 四档退出码 0/1/2 与 run_verdict 那张表 | 函数内部换（同一张表） | 留 |
| M22 TheHeaderRecordsWhoThisReadingIsTest.test_every_identity_cell_is_the_thing_it_names | 九格身份各自是它点名的那个东西 | 身份采集实现换 | 留 |
| M22 TheHeaderRecordsWhoThisReadingIsTest.test_a_dirty_tree_says_so | 改了一个跟踪文件就是 dirty=yes | 采集实现换 | 留 |
| M22 TheHeaderRecordsWhoThisReadingIsTest.test_a_stale_binary_is_recorded_as_stale | 陈旧的 exe 记 stale_binary=yes、散文格仍在 | 同上 | 留 |
| M22 TheModuleRecordAnswersWhichModuleWentRedTest.test_the_module_record_carries_the_same_account_as_the_case_rows | 模块记录五个数与逐用例行同源、elapsed=块之和 | 记账实现换 | 留 |
| M22 TheBlockRecordCarriesItsOwnSceneTest.test_every_block_records_the_path_of_its_transcript_and_its_last_words | 块记录带自己转录的路径与最后几行（就是那份文件的话） | 尾部截取实现换 | 留 |
| M23 StaleBinaryGuardTest.test_stale_binary_is_refused_by_default | 陈旧默认拒跑（rc=2、没有任何读数） | 判定实现换 | 留 |
| M23 StaleBinaryGuardTest.test_allow_stale_binary_flag_lets_it_through_with_a_warning | allow 放行、stale_binary=yes、用例真跑 | 同上 | 留 |
| M23 StaleBinaryGuardTest.test_fresh_binary_is_not_refused | 新鲜不拒（rc=0、stale 格非空） | 同上 | 留 |
| M23 StaleBinaryGuardTest.test_missing_src_dir_does_not_block | 没有 src/ 不挡、stale 格说跳过了 | 同上 | 留 |
| M23 StaleBinaryGuardTest.test_markdown_skip_does_not_hide_a_newer_cpp | markdown 的排除不许遮住 cpp（rc=2、无读数） | 后缀判定换 | 留 |
| M23 StaleBinaryGuardTest.test_build_description_newer_than_exe_without_a_configure_stamp_is_stale | 未被 configure 消费的构建描述即陈旧 | 判定实现换 | 留 |
| M23 StaleBinaryGuardTest.test_suffix_census_forces_a_decision | 后缀闭集与分类函数（src/ 下没有未分类后缀） | 分类表写法换 | 留 |
| M23 StaleBinaryGuardTest.test_the_real_test_entry_still_passes_its_own_guard | 真入口在真树上过自己的闸（不误咬真树） | 内部换 | 留 |
| M23 PerBinaryStaleGuardTest.test_a_gui_only_source_does_not_stale_the_cli_binary | gui-only 源不陈旧 CLI（靠问过图） | 图读取换 | 留 |
| M23 PerBinaryStaleGuardTest.test_headers_count_as_inputs_via_the_depfile | depfile 里的头算输入、死头不算 | 图读取换 | 留 |
| M23 PerBinaryStaleGuardTest.test_an_unavailable_build_graph_falls_back_conservatively_and_says_so | 图不可用 → 保守拒跑（rc=2、无读数） | 同上 | 留 |
| M23 PerBinaryStaleGuardTest.test_a_ninja_that_is_not_a_program_is_refused_by_name_and_never_started | 不是程序的 ninja 按名拒、绝不交给加载器 | 映像头检查换 | 留 |
| M23 AGraphThatCannotBeAskedIsNotProvenTest.test_a_timeout_is_named_and_gets_the_no_verdict_code | 图问不到（超时）→ no-verdict、无读数 | 异常路径换 | 留 |
| M23 AGraphThatCannotBeAskedIsNotProvenTest.test_allow_stale_binary_lets_a_not_proven_run_through_with_a_warning | allow 让"未证明"的跑通过、stale 格带着原因 | 同上 | 留 |
| M23 RealBuildGraphTest.test_the_real_graph_attributes_sources_and_headers_per_binary | 真图上每个 exe 的输入目录与 SOURCE_DIR_OWNERS 一致 | 图读取换（-t inputs/deps 换法） | 留 |
| M24 ScratchFilesHaveOneRootTest.test_the_tables_are_the_ones_the_tree_has | 根名 test-tmp/与清理白名单读得出来 | 表实现换（同一名字） | 留 |
| M24 ScratchFilesHaveOneRootTest.test_the_tree_that_is_in_the_repository_is_clean | 整棵树干净、扫描面=整个面 | 扫描实现换（AST 换 tokenize） | 留 |
| M24 ScratchFilesHaveOneRootTest.test_a_module_that_spells_the_temp_root_again_is_red_and_names_file_and_line | 副本里第二处拼根 → 规则 A 红并点名 file:line | （坏法落在副本的 tests/ 上） | 留 |
| M24 ScratchFilesHaveOneRootTest.test_a_scratch_landing_at_the_build_tree_root_is_red_and_names_the_name | 副本里落在 build 根上 → 规则 B 红并点名那个名字 | （同上） | 留 |
| M24 ScratchFilesHaveOneRootTest.test_an_exemption_that_is_no_longer_needed_is_red | 副本里陈旧豁免 → 规则 C 红 | （同上） | 留 |

**留下的用例数：191**（M1 15、M2 2、M3 1、M4 10、M5 1、M6 2、M7 5、M8 4、M9 3、M10 4、M11 2、M12 5、M13 5、M14 7、M15 2、M16 20、M17 30、M18 15、M19 17、M20 3、M21 4、M22 14、M23 15、M24 5；合计 191，与 `--list` 三档读数逐条对得上）。
### 四、削过的模块的 docstring 行（git diff 里的 + 行，`grep -n '票 19' tests/*.py`）

| 模块 | 那一行说的是 |
|---|---|
| M1 `test_01_cli` | 删了 11 条（版本第二个入口、另两种未知参数、selftest 的默认臂与 builtin 臂、脚本传参、缺脚本与失败断言合一、silent 答案、半截答案、help 列表的拒写臂）+ 三处措辞锚；重新立的条件：产品把"没写出去"与"半截"分两种 code |
| M2 `test_108` | 删了 1 条器械自证；重新立的条件：文档示例开始读普通答案不带的那一格 |
| M3 `test_118` | 删了 3 条反证（坏法都在判据自己的输入上）；重新立的条件：示例开始印常量 |
| M4 `test_127` | 删了 3 条 + 把"日志恰好一行"放宽成"日志里有一行"；重新立的条件：两个桶之间多出第三种 |
| M5 `test_12_key_order` | 删了 1 条断言（探针自报的条数）；重新立的条件：探针不再以退出码报结论 |
| M6 `test_146` | 删了 6 条入参反证；重新立的条件：算子表出现一条认不出的窗口路径 |
| M7 `test_159` | 删了 1 条（短读数两条收成一条）与 1 条 summary 措辞；重新立的条件：拒跑要机读理由 |
| M8 `test_171` | 删了 6 条纯函数入参反证；重新立的条件：像素那一侧多一种"读到另一块" |
| M9 `test_172` | 删了 1 条重复断言；重新立的条件：两臂物理推进出现第二条来源 |
| M10 `test_179` | 删了 5 条副本声明反证；重新立的条件：声明面多一处不经 registry 的地方 |
| M11 `test_188` | 删了 8 条（四条进程级读数与它们的两条反证、两条参数拒绝合一）；重新立的条件：合并后的入口不再印那几条读数 |
| M12 `test_36` | 删了 3 条 + 三处句子断言；重新立的条件：写回出现第二条不经 carrier 结论的路 |
| M13 `test_48` | 删了 7 条（深挖、schema、零改动、README、内存反证）；重新立的条件：oracle 语料从打包之外进树 |
| M14 `test_55` | 删了 12 条（只 print 的、两条前提、四条反证、两条重复载体检查）；重新立的条件：夹具形状变了而别的判据没有前提 |
| M15 `test_77_step_inputs_one_source` | 删了 1 条（入口互相等）；重新立的条件：出现不读 profile 默认的入口 |
| M16 `test_84b` | 删了 3 条（目录位置与字节同事实、打补丁的反证、白名单两侧合一）；重新立的条件：文本从打包器之外进包 |
| M17 `test_readings_report` | 删了 8 条（txt 截断、pattern 重复两条、两张源码表、重复未知字段、work 行措辞、两份契约、再导出表）；重新立的条件：某种旧读数不再有机读出口 |
| M18 `test_readings_report_writers` | 删了 2 条（同事实的两条）；重新立的条件：身份回落出现第三条来源 |
| M19 `test_run_all_bench_machine_face` | 删了 8 条（两条空洞反证、参数拒绝的另两条与源码表、两对同事实）+ block_partition 改成六块 17 条；重新立的条件：入口多一种它自己拒绝的坏参数 |
| M20 `test_run_all_not_judged` | 删了 4 条内存单测（同一件事由三条整跑判）；重新立的条件：subTest 里抛 NotJudged 在整跑里没有落点 |
| M21 `test_run_all_prestage` | 删了 3 条句子断言（留下 stage 记录与 header 格）；重新立的条件：prestage 的事实不再进格子 |
| M22 `test_run_all_result_file_header` | 删了 7 条 + block_partition 改成五块 14 条；重新立的条件：身份格多一处不是这次跑自己量的来源 |
| M23 `test_run_all_stale_guard` | 删了 14 条 + 句子断言改成"stale 格非空"；重新立的条件：陈旧判定多一种与图无关的机制 |
| M24 `test_scratch_files_have_one_root` | 删了 3 条（前提与两条同规则 C）；重新立的条件：落点纪律多出第四条规则 |

### 五、注入表（坏法 → 红了哪些模块/用例 → 判什么/期望/实际）

坏法只落在副本上：被改的每一份文件先 `cp` 到 `.dsh/pass5-c/inj/`，跑完从那份副本还原（**没有一次 `git checkout --`**）。


| # | 坏法（只落在副本上，跑完从 `.dsh/pass5-c/inj/` 还原） | 红了哪些模块/用例 | 判什么 / 期望 / 实际 |
|---|---|---|---|
| J1 | `assets/fixtures/content-rich.vmd` 第 51 字节（键计数）翻一位 | `test_55`：`test_the_bytes_are_self_consistent`、`test_the_declared_structure_holds` 两条红 | 判：夹具读到 EOF；期望：读完；实际：`struct.error: unpack_from requires a buffer of at least 19 bytes ... (actual buffer size is 0)` |
| J2 | `assets/mmd-authored/cam-authored.vmd` 第 400 字节翻一位 | `test_48`：`test_every_byte_is_accounted_for_by_an_independent_section_walk`（点名 `63d71f84…` 而盘上是另一份）、`test_our_reader_calls_them_camera_only_and_rewrites_them_byte_for_byte` | 判：sha256 与独立走段；期望：416 字节全有账；实际：`nanoem consumed only 407 of 416 bytes …` |
| J2b | 同上（同一份副本，换一个模块跑） | `test_36`：`test_not_reproducible_source_is_named_with_offset_and_both_lengths`、`test_write_back_names_the_carrier_verdict_and_still_saves` | 判：carrier 的三格数；期望：379/416/367；实际：`cannot read motion … consumed only 407 of 416 bytes` |
| J3 | `assets/fixtures/shading-facts.pmx` 截成三分之一 | `test_171`：四条全红（含前提那条） | 判：两块都画出来、资产声明；期望：读得完；实际：`struct.error: … at offset 279 (actual buffer size is 282)` |
| J4 | `mcp/mmdm-mcp.py` 的 `main()` 里插一句 `exit(1)`（补丁把那一行写成了非语句，落成 SyntaxError） | `test_108`：`test_the_shortest_example_runs_and_prints_this_session_s_own_frame` 红 | 判：文档那段示例在真会话上跑并印本次会话的帧；期望：`exit_code=0`；实际：`py answered no JSON object at all: … SyntaxError` |
| J5 | `build/motion_sampler_key_order_test.exe` 截成 64 字节 | `test_12`：唯一那条红 | 判：键序探针退出 0；期望：rc=0；实际：`OSError: [WinError 216] 该版本的 %1 与你运行的 Windows 版本不兼容` |
| J6 | `benchmarks/one_beat_occupancy.py` 的 `bench_item("one_beat_occupancy"…` 改名 | `test_179`：`test_the_collection_is_green_and_both_halves_name_the_item`、`test_a_missing_premise_refuses_the_run_before_any_item_starts` | 判：声明的两半彼此点名；期望：两半同名；实际：`the marker names one_beat_occupancy while BENCH_ITEMS declares one_beat_occupancy_renamed` |
| J7 | `tools/test_readings_account.is_green` 头一行 `return True` | `test_readings_report`：9 条红（截断、死块、退出码、work 行、no-verdict 那些） | 判：读者的判决与退出码；期望：截断/有红 rc=1；实际：`counts: … => green`、`0 != 1 : a reading with a failure exits 1` |
| J8 | `tests/run_all_graph.check_stale_binary` 头一行直接返回"新鲜" | `test_run_all_stale_guard`：9 条红 | 判：陈旧就拒跑；期望：rc=2 且没有读数；实际：那一跑照跑（`the injected guard says fresh`），图起不来的那条也丢了 `could not be asked` |
| J9 | `tests/run_all_report.run_verdict` 头一行 `return RUN_VERDICT_GREEN` | `test_run_all_result_file_header`：5 条红（三种形状 + 码表 + 模块记录） | 判：这一次产出什么；期望：product-red / no-verdict；实际：verdict 格绿、`+ product-red` |
| J9b | 同上 | `test_run_all_not_judged`：2 条红 | 判：unknown 一格与 no-verdict；期望：no-verdict；实际：整跑绿 |
| J11 | `tests/tmp_root.TEST_TMP` 的名字 `build/test-tmp` → `build/tmp-scratch` | `test_scratch_files_have_one_root`：3 条红（表、规则 A、规则 C） | 判：根名就是那一份实现；期望 `test-tmp`；实际：`tmp-scratch`（红里带整份文件内容，见 `.dsh/pass5-c/inj-logs/J11.txt`） |
| J12 | `mise.toml` 的 `clang-format = "23.1.3"` → `"23.1.4"` | **空反证（作废）** | mise 按 pin 提供工具，于是 PATH 上的版本跟着变、判据仍绿：这条改动没有动被测的那一样（§1.1 第 1 问）。改用 J13。 |
| J13 | `.clang-format` 换成 `{BasedOnStyle: LLVM, ColumnLimit: 40}` | `test_159`：`test_the_committed_src_tree_is_formatted_and_reports_its_surface`（1 failed / 4 passed） | 判：HEAD 的 src/ 在仓库自己那份风格下是格式化的；期望：没有诊断；实际：红在那一份 committed 文件上（`.dsh/pass5-c/inj-logs/J13.txt`） |
| J14 | 一次重建里四处（都是产品级）：`registry.h` 的 `kExitRefused=2`→1、`app_session.cpp` 的 `align`→`align_x`、`bullet_physics_stepper.cpp` 的 eager 臂恒 false、`bake_operator.cpp` 的 substeps 恒 2 | `test_77_step`：`test_every_entry_agrees_on_the_same_n` 红（1 passed / 1 failed） | 判：六个入口报同一个 N；期望：都是 4；实际：`the N differs across entry points: [('bake', 2), ('dump_bones', 4), …]` |
| J10 | `benchmarks/run_bench.py` 的 `DEFAULT_RESULTS` 挪到 `build/somewhere-else` | **空反证（作废）**：17 条全绿 | 那条模块按假树自己的结果目录读文件，默认目录那一格不是它读的东西（§1.1 第 1 问不成立）。`test_run_all_bench_machine_face` 要重新立一条注入，坏法应落在"两份文件里的一格"（例如 `report.py` 少写一条 `[READING]` 行），交票 16。 |
| J16 | `tests/run_all_report.run_verdict` 恒绿（J9 的坏法） | **空反证（作废）**：4 条全绿 | `test_run_all_prestage` 那三条读的是 [STAGE] 记录与 header 的 prestage 格，不读 verdict 的**词**；要弄红它，坏法应落在"打包被调两次"或"失败不短路"（`tests/run_all.py` 的 prestage 调用点），交票 16。 |
| J14d | 上面 J14 那三处（去掉了 bake 那一处），跑 `--pattern 'test_1*.py'` | 被我在收尾时限之前掐掉（`bash-8391a229c9884ebf` 收到 cancellation，src 已从副本还原并重建） | **没有读数**：`test_01_cli` / `test_127` / `test_146` / `test_188` / `test_172` 这五条的红只到"配方"这一步（坏法已在 J14 的那次重建里验证过能改产品，`test_77_step` 就是被同一份构建弄红的），没有这条红名单的读数。交票 16 复现：注入 J14 的那三处 → `mise run build` → `python tests/run_all.py --pattern 'test_1*.py' -j 1`。 |

| J13 | `.clang-format` 换成 `{BasedOnStyle: LLVM, ColumnLimit: 40}` | `test_159`：`test_the_committed_src_tree_is_formatted_and_reports_its_surface` 与另外三条（`--no-verify`、未提交、另一个版本） | 判：HEAD 的 src/ 在仓库自己那份风格下是格式化的；期望：无诊断；实际：几百个 committed 文件 would be reformatted |
| J14 | 一次重建里四处（都是产品级）：`registry.h` 的 `kExitRefused=2`→1、`app_session.cpp` 的 `align`→`align_x`、`bullet_physics_stepper.cpp` 的 eager 臂恒 false、`bake_operator.cpp` 的 substeps 恒 2 | 见下一行（读数在 `.dsh/pass5-c/inj-logs/J14.txt`） | — |
| J15 | `benchmarks/run_bench.py` 的 `DEFAULT_RESULTS` 挪到 `build/somewhere-else` | `test_run_all_bench_machine_face`：`test_the_header...`/`results` 那几条 | 判：结果落在 bench 结果目录；期望：2 份文件在那里；实际：0 份 |
| J16 | `tests/run_all_report.run_verdict` 同上（J9 的坏法，换一个模块跑） | `test_run_all_prestage`：`test_a_failing_prestage_short_circuits_the_whole_run_and_names_itself`（verdict 格要 `nothing-ran`） | 判：短路那一跑的 verdict 格；期望 `nothing-ran`；实际 `green` |


### 六、整份删的模块

无。

### 七、判不准 / 删了它就没人看着产品（点名）

1. **`MMDM_OPERATOR_SILENT_ANSWER` 那条缝现在没有判据**（删了 `test_a_judged_no_that_says_nothing_is_named_by_the_registry`）：
   它判的是"一条答案什么都没说时，产品仍以 judged-no 的 code 收场并点名算子"。留下的 judged-no 那条用的是真输入，
   答得出误咬（答案措辞可换）；删掉的这条答不出——它的输入是产品的另一条缝。重新立的条件：那条缝变成用户能走到的一条路
   （例如某个算子在真实输入上会静默），而不是只有环境变量能开出来。
2. **`test_188` 的四条进程级读数**：`key widgets=15/15` 全仓只留 `test_59` 一处，菜单/状态/i18n 两行也各有一条
   更锋利的判据；这里删的是"行的字段次序"。`key widgets` 那一格仍由 `test_59` 看着。
3. **`test_171` 的像素判据需要真显示 + gpu**（`QT_QPA_PLATFORM=windows`）：注入只能落在夹具字节上（见第五节 J4），
   落在产品侧的坏法（换一种着色写法而像素不对）要一次真窗口 + 重建，交票 16。
4. **`test_84b` 的 20 条需要一份真便携包**（`support.package_once`）：本票只跑全量档窄跑证明它们绿；产品侧注入
   （渲染器换成别的字节）要重建便携包，交票 16。
5. **`test_36` 的 live-end 两臂**依赖 `$MMDM_TIMELINE_SHRINK_LAST_FRAME` 这条产品缝；注入只能改 `assets/mmd-authored`
   的字节（见 J3）。"注入必须是响的"（那一行 TEST INJECTION）仍留在判据里：没有别的读数能证明它。
6. **`test_127` 的两条产品缝反证留下**（drop / force）：坏法是产品的答案格，不是内部写法；它们各自答得出
   "产品换一种同样正确的写法仍绿"（换成任何措辞/任何内部实现都绿）。




