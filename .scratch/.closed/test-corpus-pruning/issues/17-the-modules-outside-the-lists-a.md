# 17: 清单外的模块，过一遍新哲学（A 组）

**What to build:** 第四刀只覆盖了票 07~15 点名的模块。这一票把**清单外**的那批模块（本组 24 个，合计约 310 条用例）按同一把尺子过一遍：误咬表四列、每行一条正控、答不出就删、产品级反证才留。

**Blocked by:** 07~15.

**Status:** done

- [x] 每个模块给出「它拦哪 N 件真实会出错的事」清单，N 远小于今天的用例数
- [x] 每条留下的用例有一行四列判词（用例 / 事实 / 一次合法的改动 X→Y 而它仍绿 / 留删）；答不出的已删
- [x] 每个事实只留一条正控；内部写法的反证删掉，产品级反证可留一条
- [x] 每条留下的正控有一次真实注入的红（票面写坏法位置与红输出要点）；做不到的逐条写明理由交票 16
- [x] 削过的模块各留一行 docstring；整份删的不留（本组没有整份删的模块）
- [x] 快档整档绿（dirty=no），动过自检档模块的跑自检档；贴读数路径

本组模块：

- `tests/test_03_h2_window.py`
- `tests/test_107_nothing_replays_unless_someone_names_it.py`
- `tests/test_112_the_mode_is_a_session_cell.py`
- `tests/test_124_session_actions_are_operators.py`
- `tests/test_141_the_counter_proofs_are_arithmetic.py`
- `tests/test_147_the_capability_list_names_operators.py`
- `tests/test_157_the_pre_commit_hook_judges_the_comments.py`
- `tests/test_175_the_batch_shares_the_asset_geometry.py`
- `tests/test_18_interp_curve_attribution.py`
- `tests/test_23_report_flag_scope.py`
- `tests/test_27_invalid_params_exit_code.py`
- `tests/test_30_internal_ik.py`
- `tests/test_39_append_fixture_shape.py`
- `tests/test_40_ik_graph_from_model.py`
- `tests/test_40_ik_takeover_invoke.py`
- `tests/test_74_mmd_tools_replay.py`
- `tests/test_77_implicit_ground.py`
- `tests/test_77_probe_world_and_identity.py`
- `tests/test_89_session_source_group.py`
- `tests/test_92_control_port.py`
- `tests/test_run_all_parallel.py`
- `tests/test_run_all_result_file.py`
- `tests/test_run_all_subtree.py`
- `tests/test_tools_mise_build.py`

## Comments

落账：分支 `pass5-a`（基于 main `66108bdf`），本票一个提交。读数与三项验收的原始输出见第六节。

票面写的「约 310 条用例」是 grep 数出来的 `def test` 行，里面混着夹具字符串里的假方法与假仓库模块的探针方法。
用 unittest 收集器量：这 24 个模块今天一共 **289** 条，削完 **187** 条（−102）。逐模块的数见第一节。

### 一、每个模块拦哪几件真实会出错的事（今天 → 留下）

| 模块 | 事实（它拦哪几件真实会出错的事） | 今天 | 留下 |
|---|---|---|---|
| `test_03_h2_window` | ①默认窗口就是 lead-in 1/6 的 auto 规则（对齐 61 帧、丢 10、分析 51、首帧 10）②`--window 0` 保住瞬态（explicit 格与对齐格跟着变）③窗口真的改判词（同一输入只差窗口，至少一条判词翻转）④负窗口是用法错误且不写 h2.json ⑤窗口里带着「frame 0 的绝对值不可比」这一格 ⑥没跑 H2 的报告说 NOT_EXECUTED 且 window 为 null ⑦跑过的报告把它带出来 | 10 | 7 |
| `test_107_nothing_replays_unless_someone_names_it` | ①具名读一个摘要不动身份格 ②同一份字节的具名摘要逐位相同 ③真编辑动身份格 ④移动光标不跑世界 ⑤具名读才把世界跑到光标那一帧 ⑥越界光标仍被拒 ⑦什么都没改的命令不动回放相位账 ⑧交付路径仍烤整段、带着自己的世界 | 14 | 8 |
| `test_112_the_mode_is_a_session_cell` | ①无真窗口的会话缺省 export preview ②`--preview` 设的就是那一格 ③没人认识的名字具名拒且什么都不改 ④切换不是一次编辑（不进撤销栈）⑤这一格不在工程文件里 ⑥重开工程回到缺省 ⑦端口/脚本/记账行读同一格 ⑧真窗口缺省 real-time ⑨两个菜单项带同一个命令名 ⑩状态行与状态栏读同一格 ⑪声明的命令出现在机读出口里 ⑫入口参数还是同一个名字 | 23 | 12 |
| `test_124_session_actions_are_operators` | ①answer 的 data 半格（frame / surface）且旧面读到同一帧 ②端口答案带结论与数据、state 与 data 一致 ③点名窗口的两个动作被拒且什么都没做 ④execute 通路的码是「没有这个入口」不是判词 ⑤两个前端的算子表恰好差界面层那一族、共享行逐格相同 | 13 | 6 |
| `test_141_the_counter_proofs_are_arithmetic` | ①一拍的两半真的从无名带里出来（喂进来的读数上的算术）②某一半记成 0 就把那些钱放回无名带并点名 | 3 | 2 |
| `test_147_the_capability_list_names_operators` | ①清单每一行点名的算子两个出口都报 | 7 | 1 |
| `test_157_the_pre_commit_hook_judges_the_comments` | ①干净的提交静默通过且不读未改动的文件 ②点名文档的注释按 文件:行 被拒 ③同样的字在字符串/原串里不算注释 ④合并提交按既有约定让路 | 6 | 4 |
| `test_175_the_batch_shares_the_asset_geometry` | ①同一资产版本内是同一份资产几何 ②撤销打到索引与材质、并让顶点流失效 ③换动作不换几何 ④换模型是另一份几何 ⑤一次具名请求只交一次画面 ⑥记账仍读整条流（顶点/索引/材质段首尾相接/摘要）⑦会话从不写已经交出去的缓冲 ⑧拍与拍之间池子不重新分配 | 10 | 8 |
| `test_18_interp_curve_attribution` | ①旋转用目标键（右端）的曲线 ②平移用目标键的曲线 | 2 | 2 |
| `test_23_report_flag_scope` | ①越界的 flag 都被拒（rc=2）并点名它要的那个参数（含 `--from` 要 `--compose`）②退出码跟判词不跟「跑了」③`--help` 后面多给的参数被拒并点名 | 8 | 3 |
| `test_27_invalid_params_exit_code` | ①每种拒绝在 Python 面上是具名类型（exit_code=2、ok=false、KeyError 基类、一句裸文本、log 就是那一行）②`--help` 不执行算子也不留文件 ③`--help` 一个没人认识的算子名被拒 ④内部入口不出现在总表但仍可调用且有参数表 ⑤每个算子的 help 参数表就是注册表、每行都带值 ⑥`--help op` / `op --help` / `help op` 逐字节相同 ⑦每个拒绝两个前端一个码一行 ⑧没被接住的拒绝让进程退 2 ⑨另一个异常仍然退 1 ⑩合法调用不带 exit_code | 17 | 11 |
| `test_30_internal_ik` | ①够不到的目标：零位移、残差 = root_to_goal − chain_length = 0.23 ②共线目标：singular_collinear、残差 0.07 ③JSON 结果带机器读的格子 ④`--goal_bone` 用它自己的世界位置当目标 ⑤同一输入两次逐位相同 ⑥非法约束 rc≠0 且不报成 unreachable ⑦注入的初值真的改变解 ⑧直腿在盒里能解（盒约束住解）⑨盒不改调用者注入的初值 ⑩FK 回放与约束报出同一个世界侧 ⑪注入的姿态与 evaluator 同一世界侧 ⑫关掉 pmx IK 只改计数不改内部解 ⑬`--pmx_ik` 接受别的拼法并把规范文本报回来 ⑭不是那种拼法的值被声明拒 | 19 | 14 |
| `test_39_append_fixture_shape` | ①夹具带得住这个形状（付与子/付与率/回転与移動两支/父骨与子骨不共用钥匙）②manifest 记着这份夹具（sha256、kind、帧）③我们自己的读法与独立解析器读到同样的数 ④把回転付与子的那把钥匙改成单位时它红 | 7 | 4 |
| `test_40_ik_graph_from_model` | ①图与 PMX 自己声明的事实逐条相等（含 limit 盒的度数）②两次 fk_to_ik 只留一条约束、第二次覆写 ③没有 IK 的模型具名拒且不写产物 ④推导确定且 parse+serialize 逐字节稳定 ⑤算子只写一个文件、参数名就是 model/bindings | 6 | 5 |
| `test_40_ik_takeover_invoke` | ①两条入口的三份图逐字节相同且 45 条自检全过 | 2 | 1 |
| `test_74_mmd_tools_replay` | ①mmd_tools 逐帧回放带物理的产品 ②被判的产品真的带物理（世界轴 + 形状轴）③把产品里一把钥匙挪 0.5 MMD 单位就红、且红点名那一点 ④显式给错是红不是跳过 ⑤没给也没找到是跳过不是红 ⑥显式那条是权威（目录形状也接受）| 8 | 6 |
| `test_77_implicit_ground` | ①世界自带的地面被点名（y=0、filter_exempt）且刚体数=各实例之和 ②掩码把地面排除的刚体仍然落在它上面（贴在形状半径上静止）③把地面去掉，同一条读数红 | 4 | 3 |
| `test_77_probe_world_and_identity` | ①一个会给出另一个世界的 profile 被具名拒绝（逐项点名不一致的那几项）| 3 | 1 |
| `test_89_session_source_group` | ①每个加入的入口声明整层 ②「还没加入」那张表就是只声明一部分的那些（两向）③「不拿这一层」那张表两向 ④同一层的渲染在不同入口上逐字相同 ⑤共享声明不带 requiredness ⑥声明 model 的入口都有无 model 判词（两向）⑦无 model 由声明它的入口判 ⑧别的入口的参数被点名拒 ⑨输出组只出现在写它的地方 ⑩工程载入与其它会话源参数互斥 ⑪时间线入口已登记、读数只是算子 ⑫每条读数拿整层或写明为什么不 ⑬没有 model 的读数给自判词 | 25 | 13 |
| `test_92_control_port` | ①三个 shell 交出去的是同一个环境 ②一次请求回来一个 JSON 对象 ③声明的回答字段就是回来的字段 ④普通答案不带窗口读数 ⑤status 说这台主机服务哪些请求 ⑥三处报的是同一个端口 ⑦pid 就是端口文件那个号 ⑧正常路径不留无主读数与新警告 ⑨窗口是被这个环境启起来的 ⑩连一个没人报的端口是红 ⑪三种拒绝都是 rc=2 ⑫都点名它拒的是什么 ⑬拒绝不留半个产物 ⑭拒绝没动会话 ⑮不认识的字段被点名并列出接受的字段 ⑯绑的是 loopback ⑰在 loopback 上答 ⑱在本机别的地址上不答 | 27 | 18 |
| `test_run_all_parallel` | ①没声明块的模块恰好一个进程一个 pid ②一个 job 与多个 job 同一结论 ③崩掉的 worker 记 unknown 并让整跑红 ④卡住的块被杀、记未判定、点名停滞 ⑤0 与负数 `--jobs` 被拒 ⑥工作项比 `--jobs` 少时 clamp 且仍绿 | 10 | 6 |
| `test_run_all_result_file` | ①stdout 三行摘要、其余在文件里 ②失败用例在 stdout 上点名并带首行理由 ③模块乱序完成时段落仍有序 ④读数文件按 UTC 命名在 build/test-results ⑤`--verbose` 把转录留在 stdout ⑥改了环境的模块记成具名失败 ⑦一行一条用例、稳定前缀、自己的 elapsed ⑧计数闭合（一条判词一行）⑨子测试失败落在它自己那条上 ⑩两条失败子测试 = 一条失败用例 ⑪未判定不许装成通过 ⑫模块级 skip 落在每条上 ⑬不属于任何用例的判词被点名并作废那个块 ⑭run/block/stage 都带 elapsed ⑮块死亡现场（用例名、码、转录）⑯不交用例清单的块被点名 ⑰用例清单之后正常退也记成死亡 ⑱未捕获异常留着 traceback 与用例清单 ⑲两份文件带同一个死亡现场 ⑳还没写就死的块不给陈旧现场 ㉑死亡现场不随 job 数变 ㉒deny delete 的持有者不致命 ㉓转录流不起来被点名且判词仍在 ㉔现场写不下去在判词消失前被点名 ㉕别人留下的现场不算这一块的账 ㉖健康的跑不留死亡行 ㉗块的现场落在唯一那个 scratch 根下 ㉘jsonl 是同一次跑且逐行一致 ㉙三个问题能靠读 jsonl 回答 | 35 | 29 |
| `test_run_all_subtree` | ①一个已经不存在的号读成已走 ②号被别的进程复用时读成另一个人 ③被杀的整跑不留窗口 ④把 hold 摘掉之后同一场景点名幸存者 ⑤这一跑没起的窗口活下来 ⑥起它的块结束时窗口跟着走 | 8 | 6 |
| `test_tools_mise_build` | ①有旧 exe 时构建失败不许报 OK ②成功的构建仍报 OK ③成功但没有 exe 是失败 ④configure 失败不进构建步 ⑤前缀里没有 python 在 configure 之前红 ⑥错的 pin 系列具名红 ⑦构建参数原样到 cmake ⑧失败的构建点名占着 build 目录的进程 ⑨GUI 配过的 build 目录被具名拒 ⑩把 qt root 还回去就继续 ⑪声明 gui off 就继续 ⑫从没有 gui 的 build 目录照常 ⑬knob 拿到的 qt 就是寻址找到的那个 ⑭没有候选时无 gui 仍然绿 ⑮显式 root 赢过 knob ⑯声明 no gui 赢过 knob ⑰resolver 自己失败被具名拒 | 22 | 17 |

本组合计 **289 → 187**（−102）。整份删的模块：**无**（每份都还剩至少一条能答出误咬四列的用例）。

### 二、误咬表（每条留下的用例一行；共 187 行）

口径：第三列是**一处具体的、合法的改动**（改写法 / 改布局 / 改实现），产品换成那样时这条判据仍然绿。
写不出来的已经在第三节之外（本票删掉的 102 条，见各模块 docstring 的一行话）。

| 用例 | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| `test_03.` `test_the_default_window_is_a_whole_envelope_segment` | 默认窗口就是 lead-in 的 auto 规则：61 帧对齐、丢 10、分析 51、首帧 10、序列长度跟它 | 1/6 的窗口规则从浮点乘法改成整数除法加查表（值不变）；h2.json 的键序重排 | 留 |
| `test_03.` `test_window_zero_keeps_the_transient` | `--window 0` 保住瞬态：丢 0、分析 61、首帧 0、explicit=true、对齐格跟着 | 同上；segments 从数组换成分段对象 | 留 |
| `test_03.` `test_the_window_changes_the_conclusion` | 同一输入只差窗口，至少一条判词翻转（dominant_frequency PASS↔FAIL），failed 1↔2 | 判词从字符串换成枚举再渲染（值不变） | 留 |
| `test_03.` `test_negative_window_is_a_usage_error` | 负窗口 rc=2 且不写 h2.json | 用法错误那句话整段重写（判据只看退出码与产物在不在） | 留 |
| `test_03.` `test_h2_json_carries_the_frame_zero_cell` | window 里那一格 `frame_zero_absolute_not_comparable=true` | 那句 note 的措辞整段改写（判的是格子不是句子） | 留 |
| `test_03.` `test_an_unexecuted_h2_report_says_so_and_carries_no_window` | 没跑 H2 的报告 status=NOT_EXECUTED 且 window=null | report 的 JSON 从紧凑一行改成缩进多行、字段顺序换 | 留 |
| `test_03.` `test_an_executed_h2_report_carries_the_window` | 跑过的报告 status=EXECUTED，并带出丢 10 / 分析 51 / explicit=false | 同上（报告由另一条路径拼装、同一格子） | 留 |
| `test_107.` `test_naming_a_digest_does_not_move_the_identity_cell` | 具名读一个摘要不动身份格（两条读臂） | 身份文本从字符串拼接换成结构化再渲染（同一文本） | 留 |
| `test_107.` `test_the_named_digest_of_the_same_bytes_is_bit_for_bit_the_same` | 同一份字节的具名摘要逐位相同、形如 64 位十六进制 | 摘要从一次性读换成流式读 | 留 |
| `test_107.` `test_a_real_edit_moves_the_identity_cell` | 真编辑会动身份格，且两个具名摘要不同 | 编辑的写入次序换（值不变） | 留 |
| `test_107.` `test_moving_the_cursor_does_not_run_the_world` | 移动光标：世界帧不变、回放 0 次、光标落在目标帧 | 相位账从 dict 换成 dataclass 再渲染（读数不变） | 留 |
| `test_107.` `test_naming_it_runs_the_world_to_the_frame_the_cursor_stands_on` | 具名读才把世界跑到光标那一帧，且只在世界不在那一帧时跑 | 同上；缓存判据换成集合查 | 留 |
| `test_107.` `test_a_cursor_move_out_of_range_is_still_refused` | 越界光标仍被拒 | 拒绝文案重写（判退出码与是否具名） | 留 |
| `test_107.` `test_a_command_that_changed_nothing_leaves_the_replay_phase_alone` | 什么都没改的命令：回放相位账不动 | 相位名的拼法换（同一读数格） | 留 |
| `test_107.` `test_the_delivery_path_still_bakes_the_whole_range_with_its_own_world` | 交付路径仍烤整段、带着自己的世界（帧范围与自身 sha） | 烘焙的分块调度换（同一产物字节） | 留 |
| `test_112.` `test_a_session_without_a_real_window_defaults_to_the_export_preview` | 无真窗口的会话缺省 export preview（机读格） | 预览模式的枚举名换（报出的字符串不变） | 留 |
| `test_112.` `test_the_switch_sets_the_cell` | `--preview real-time` 设的就是那一格 | 开关解析从表驱动换成 switch | 留 |
| `test_112.` `test_an_unknown_name_is_refused_by_name_and_changes_nothing` | 没人认识的名字具名拒、什么都不改 | 拒绝文案重写（判 rc + 具名 + 状态未变） | 留 |
| `test_112.` `test_the_switch_is_not_an_edit` | 切换不进撤销栈、不动作业计数 | 撤销栈从 vector 换成 deque | 留 |
| `test_112.` `test_the_cell_is_not_inside_the_project_file` | 这一格不在工程文件里 | 工程文件序列化的键序换 | 留 |
| `test_112.` `test_reopening_the_project_returns_to_the_default` | 重开工程回到缺省（不是上一次的预览） | 同上 | 留 |
| `test_112.` `test_the_port_the_script_and_the_account_line_read_the_same_cell` | 端口 / 脚本 / 记账行读同一格 | 三个出口合并成一条读法（同一答案） | 留 |
| `test_112.` `test_a_real_window_that_can_draw_defaults_to_the_real_time_preview` | 真窗口缺省 real-time | 平台判定换一条 API（同一结论） | 留 |
| `test_112.` `test_the_two_menu_items_carry_the_one_command_name` | 两个菜单项带同一个命令名 | 菜单从 ui 文件换成代码构造 | 留 |
| `test_112.` `test_the_state_line_and_the_status_bar_read_the_same_cell` | 状态行与状态栏读同一格 | 状态栏渲染换（同一文本来源） | 留 |
| `test_112.` `test_the_declared_command_is_visible_in_the_machine_readable_exit` | 声明的命令出现在 `--api-json` 里 | 出口的键序换 | 留 |
| `test_112.` `test_the_entry_parameter_names_the_same_cell` | 入口参数还是同一个名字（`--preview`） | 参数表从 JSON 换 TOML | 留 |
| `test_124.` `test_the_answer_carries_the_session_state_and_it_can_be_indexed` | 脚本入口：算子跑了、data.frame=5、data.surface=script_entry、有文本结论 | data 半格从 map 换成结构体再渲染（同一 JSON） | 留 |
| `test_124.` `test_the_old_face_reads_the_same_frame` | 旧面读到同一帧（两个面一个会话） | 旧面的实现换（同一读数） | 留 |
| `test_124.` `test_the_answer_carries_the_conclusion_and_the_data` | 端口：exit_code=0、text 点名 set_frame、data.frame=7、data.surface=control_port、state==data | 答案的封装换（同一格子） | 留 |
| `test_124.` `test_the_two_window_actions_are_refused_by_name_and_do_nothing` | 两个点名窗口的动作 exit_code=2、refused=true、refusal 点名、没有 data 格、会话未动 | 拒绝文案重写（判格子） | 留 |
| `test_124.` `test_the_execute_path_is_no_such_entry_not_a_judgement` | execute 通路的码是 3（没有这个入口），不是判词 | 码表换容器（同一数） | 留 |
| `test_124.` `test_the_two_front_ends_differ_by_exactly_the_interface_layers_own_operators` | 两个前端算子表恰好差界面层那一族、共享行逐格相同 | 表从 dict 换 list of records；两处读法的调用次序换 | 留 |
| `test_141.` `test_the_two_halves_of_the_beat_come_out_of_the_unnamed_band` | 一拍两半真的从无名带里出来（喂进来的读数上的算术） | 无名带的算式换写法（先减后加 / 换单位再算，同一结果） | 留 |
| `test_141.` `test_a_half_recorded_as_zero_puts_that_money_back_into_the_unnamed_band` | 某半记成 0 → 判它没命名那笔钱并点名那一半 | 同一算式换写法 | 留 |
| `test_147.` `test_every_row_names_an_operator_the_exit_reports` | 清单每一行点名的算子两个出口都报 | 清单行换成命名元组或 dict（同一三格）；出口键序换 | 留 |
| `test_157.` `test_a_clean_commit_passes_silently_and_never_reads_the_untouched_file` | 干净提交静默通过，且不去读那个已经带着违例的未改动文件 | 钩子的实现换语言 / 拆函数（同一规则） | 留 |
| `test_157.` `test_a_comment_pointing_at_a_document_is_refused_by_file_and_line` | 点名文档的注释按 文件:行 被拒、提交没进去 | 报错措辞重写（仍带 文件:行 与被判的那个词） | 留 |
| `test_157.` `test_the_same_words_inside_a_string_or_a_raw_string_are_not_comments` | 字符串 / 原串里同样的字不算注释（提交通过） | 注释解析换成 clang 的 tokenizer | 留 |
| `test_157.` `test_a_merge_commit_carrying_a_pointer_passes_without_bypassing_the_hook` | 合并提交按既有约定让路（HEAD 是 merge，带进来的指针仍在） | 跳过条件从三个 state 换成 git porcelain 的另一条判据 | 留 |
| `test_175.` `test_the_asset_geometry_is_one_object_within_one_asset_version` | 同一资产版本内是同一份资产几何（id 相同、reused=yes） | 资产几何的句柄从裸指针换成 shared_ptr 别名（同一 id） | 留 |
| `test_175.` `test_an_undo_hits_the_index_and_the_materials_and_invalidates_the_vertex_stream` | 撤销打到索引与材质、并让顶点流失效（身份变、几何不变） | 撤销的记账从栈换成操作日志（同一读数） | 留 |
| `test_175.` `test_another_motion_hits_the_index_and_the_materials` | 换动作不换几何（同一资产再读一遍仍 reused） | 动作装载的路径换（同一几何缓存键） | 留 |
| `test_175.` `test_another_model_is_another_asset_geometry` | 换模型是另一份几何（id 变、reused=no） | 同上 | 留 |
| `test_175.` `test_one_named_request_hands_the_scene_over_exactly_once` | 一次具名请求只交一次画面（计数器 +1） | 交画面的去重从计数器换成幂等标记（同一 +1） | 留 |
| `test_175.` `test_the_accounting_still_reads_the_whole_stream` | 记账仍读整条流：顶点 / 索引与 dump 相等、材质段首尾相接、有 64 位摘要 | 记账从逐项累加换成一次 sizeof 推断（同一数） | 留 |
| `test_175.` `test_the_session_never_writes_a_buffer_somebody_else_holds` | 会话从不写已经交出去的块（那一格为 0） | 缓冲池从 ring 换成 free-list（同一计数器） | 留 |
| `test_175.` `test_the_pool_stays_warm_while_the_beats_go_on` | 拍与拍之间池子不重新分配（写次数前进、分配次数不变） | 同上 | 留 |
| `test_18.` `test_rotation_uses_the_target_key_curve` | 旋转用目标键（右端）的曲线：测得的角 = 右端曲线在 0.5 处的值，且与左端曲线的值差 >5° | 曲线求值从二分 200 次换成牛顿法（同值）；VMD 解析器换实现 | 留 |
| `test_18.` `test_translation_uses_the_target_key_curve` | 平移 y 用目标键那份曲线（通道 1） | 同上 | 留 |
| `test_23.` `test_every_out_of_scope_flag_is_rejected_and_names_what_it_needs` | 越界 flag 都被拒（rc=2）并点名它要的那个参数（`--from` 要 `--compose`） | 拒绝句重写（仍点名那个 flag 与它需要的参数）；参数表从表驱动换成 switch | 留 |
| `test_23.` `test_the_exit_code_follows_the_verdict_not_the_run` | 退出码跟判词：stability FAIL→1、replay PASS→0、收紧速度上限→1 且 FAIL 的那条判据叫 velocity_bounded | 判词与判据 id 从字符串换成枚举再渲染（值不变） | 留 |
| `test_23.` `test_extra_arguments_after_help_are_rejected_not_dropped` | `--help` 后面多给的参数被拒（rc=2）并点名它 | 拒绝句重写（仍带那个 token） | 留 |
| `test_27.` `test_every_refusal_is_a_typed_python_expression` | 每种拒绝是具名类型（exit_code=2、ok=false、KeyError 基类、一句裸文本、log 就是那一行） | 拒绝类型从类换成类 + 注册表（同一名字与属性）；`__str__` 实现换 | 留 |
| `test_27.` `test_help_never_executes_an_operator_and_leaves_no_file` | `--help`（四种写法）不执行算子、不在空目录里留文件 | help 从命令表生成改成手写页面（不跑算子） | 留 |
| `test_27.` `test_an_unknown_operator_name_for_help_is_refused_by_name` | `--help` 一个没人认识的算子名被拒（rc=2 并点名） | 拒绝句重写（仍点名） | 留 |
| `test_27.` `test_an_internal_entry_is_not_listed_yet_still_callable_and_documented` | 内部入口不出现在总表但仍可调用、有自己的参数表 | 总表的过滤从白名单换成属性判 | 留 |
| `test_27.` `test_every_operator_help_renders_exactly_the_registry_parameter_set` | 每个算子的 help 参数表 == 用法行 == 注册表：每个参数都带值、多给一个不认识的参数被点名拒 | 表格渲染换列宽 / 对齐；注册表从 JSON 换 TOML | 留 |
| `test_27.` `test_every_parameter_row_of_the_operator_help_takes_a_value` | 每个算子的 help 参数行都是 `<value>` 不是 `(flag)` | 同上（列宽与分隔符换） | 留 |
| `test_27.` `test_the_three_writings_of_one_operator_help_are_the_same_bytes` | `--help op` / `op --help` / `help op` 逐字节相同 | 三条入口合并成一条路径 | 留 |
| `test_27.` `test_every_refusal_has_the_same_code_and_the_same_line_on_both_fronts` | 每个拒绝：两个前端同一个码、逐字节同一行、拒绝时 stdout 空、不留半个产物 | 那句话的拼装从一处改成另一处（同一行）；码表换容器 | 留 |
| `test_27.` `test_every_uncaught_refusal_exits_with_the_cli_code` | 没被接住的拒绝让进程退 2，traceback 里带同一行并点名 `mmdm.<类>` | 顶层异常处理从 `sys.excepthook` 换成 `main` 里的 try（同一码） | 留 |
| `test_27.` `test_an_unrelated_uncaught_exception_still_exits_one` | 另一个没被接住的异常仍然退 1（不许被当成拒绝） | 同上 | 留 |
| `test_27.` `test_a_valid_call_still_works_and_carries_no_exit_code` | 合法调用不带 exit_code、ok=true | 成功答案的封装换 | 留 |
| `test_30.` `test_unreachable_goal_gives_zero_displacement_and_residual_0_23` | 够不到的目标：零位移、outcome=unreachable、残差 = root_to_goal − chain_length = 0.23 | 残差从 `std::hypot` 换成逐轴平方和再开方；链长从缓存读 | 留 |
| `test_30.` `test_collinear_goal_gives_zero_displacement_and_residual_0_07` | 共线目标：singular_collinear、残差 = chain_length − root_to_goal = 0.07、零位移 | 同上 | 留 |
| `test_30.` `test_json_result_is_machine_readable` | JSON 结果带机器读的格子（result 与每条 link 的那几格） | 序列化从手写换成库（同一键集） | 留 |
| `test_30.` `test_goal_bone_uses_that_bones_world_position_as_the_goal` | `--goal_bone` 用它自己的世界位置当目标：converged、零位移、goal_bone 名 = 左足首、1 次迭代 | 世界位置的求法换（同一矩阵） | 留 |
| `test_30.` `test_same_input_twice_is_bit_identical` | 同一输入两次逐位相同 | 解算器的迭代顺序固定化重构（同一位模式） | 留 |
| `test_30.` `test_illegal_constraint_is_rc_nonzero_and_not_reported_as_unreachable` | 非法约束 rc=1、点名 invalid_constraint、不报 residual 也不报 unreachable | 校验从入口挪到库内（同一码） | 留 |
| `test_30.` `test_two_different_initial_values_give_two_different_solutions` | 注入的初值真的改变解（同一条末端、hip/knee 各差 >30°） | 初值的注入路径换（同一姿态） | 留 |
| `test_30.` `test_straight_leg_inside_the_pmx_box_can_be_solved` | 直腿在盒里能解：converged、moved、final 落在盒里、clamp 记账、点名 initial_outside_limit | 夹取从逐轴改成向量式（同一区间） | 留 |
| `test_30.` `test_the_limit_box_never_rewrites_the_injected_initial_pose` | 盒不改调用者注入的初值（有无盒的 initial 块逐字节相同、回显 20°） | 同上；JSON 的 initial 块拼装换 | 留 |
| `test_30.` `test_fk_playback_keeps_the_same_pose_that_the_constraint_reports_outside_the_box` | FK 回放（knee→ankle 0.34 长、离 −Y 20°）与约束报出的初值同一个世界侧 | dump_bones 的矩阵序列化换（同一数） | 留 |
| `test_30.` `test_injected_pose_is_the_same_world_side_as_the_evaluator` | 注入的姿态与 evaluator 的世界侧一致（位置与四元数分量 <1e-6） | 四元数的提取从矩阵反解换成存一份（同一数） | 留 |
| `test_30.` `test_clearing_the_pmx_ik_changes_the_counter_but_not_the_internal_solve` | 关掉 pmx IK 只改计数（1→0）不改内部解（result 逐字节相同） | pmx IK 的开关从全局换成每模型（同一读数） | 留 |
| `test_30.` `test_a_spelling_other_than_on_off_is_taken_and_the_canonical_text_is_what_is_reported` | `--pmx_ik no` 被收下并把规范文本 off 报回来 | 拼法表从数组换成 map（同一集合） | 留 |
| `test_30.` `test_a_value_that_is_not_a_spelling_of_that_type_is_refused_by_the_declaration` | 不是那种拼法的值被声明拒（rc=2 并点名 `--pmx_ik`） | 拒绝句重写（仍点名） | 留 |
| `test_39.` `test_the_fixture_carries_the_shape` | 夹具带得住这个形状：付与子两族、付与率非零、父骨有钥匙、子骨与父骨不共用钥匙、0 根 IK | 夹具生成器重写（同一形状）；解析器换实现 | 留 |
| `test_39.` `test_manifest_accounts_for_the_fixture` | manifest 记着这份夹具：sha256 就是盘上字节、kind / vmd_kind / tracks / 帧 / 计数 | manifest 从手写换成生成器（同一格）；键序换 | 留 |
| `test_39.` `test_our_reader_reads_the_same_numbers` | 产品的 `inspect` 与独立解析器读到同样的数（付与率、两支、父骨、键值） | inspect 的解析器重写（同一数） | 留 |
| `test_39.` `test_red_when_the_child_key_becomes_identity` | 把回転付与子的那把钥匙改成单位时形状判据红并点名那个骨 | 形状判据换实现（同一规则） | 留 |
| `test_40_ik_graph.` `test_single_leg_fixture_matches_the_pmx_facts` | 图与 PMX 自己声明的事实逐条相等：约束数、目标骨、迭代数、链序反转、limit 盒度数、goal=0,0,0、takeover=0 | 图的写法从 `k=v` 文本换成另一份文本（同一遍读法）；度数换算换常量 | 留 |
| `test_40_ik_graph.` `test_two_fk_to_ik_runs_still_leave_one_constraint` | 两次 fk_to_ik 只留一条约束、第二次覆写迭代数 | 约束的键从下标换成名字（同一覆盖） | 留 |
| `test_40_ik_graph.` `test_a_model_without_any_ik_is_refused_by_name` | 没有 IK 的模型 rc≠0 且不写产物 | 拒绝句重写（判 rc 与产物） | 留 |
| `test_40_ik_graph.` `test_deriving_is_deterministic_and_round_trips_byte_for_byte` | 推导确定，parse+serialize 逐字节稳定 | 序列化换实现（同一字节） | 留 |
| `test_40_ik_graph.` `test_the_operator_writes_exactly_one_file_and_takes_no_motion_flag` | 算子只写一个文件、参数名就是 model/bindings、`--motion`/`--output` 被点名拒 | help 渲染换列宽；atoms 从 JSON 换 TOML | 留 |
| `test_40_takeover.` `test_fixture_single_leg_ik` | 两条入口的三份图逐字节相同且 45 条自检全过 | 图序列化的实现换（同一字节）；探针的检查顺序换 | 留 |
| `test_74.` `test_mmd_tools_replays_the_baked_product_frame_by_frame` | mmd_tools 逐帧回放带物理的产品：帧与骨集合相同、样本数 FRAMES×骨数、超差 0、两个出口的最坏偏差一致 | 比较矩阵的算法换（同一形变矩阵）；dump 脚本换实现 | 留 |
| `test_74.` `test_the_replayed_product_really_carries_physics` | 被判的产品真的带物理：世界轴位置/旋转都在地板之上、形状轴上只有 mode-1 的位置键、物理骨那条支路全在容差内 | 地板的比较从逐帧换成向量化（同一数） | 留 |
| `test_74.` `test_a_corrupted_frame_of_the_product_turns_the_replay_red` | 把产品里一把钥匙挪 0.5 MMD 单位就红，且红点名那个（骨, 帧）、最坏就在它附近、只污染 ±1 帧 | 损坏的落点从最坏那一点换成另一处（同一红形） | 留 |
| `test_74.` `test_an_explicit_path_that_is_not_usable_turns_red_and_never_falls_back` | 显式给错是红不是跳过，且点名它读到的那个值 | 例外类换成带 code 的同一个类；理由渲染换 | 留 |
| `test_74.` `test_nothing_given_and_nothing_found_skips_with_every_candidate_and_the_fetch_command` | 没给也没找到是跳过不是红，并点名缺哪个具体文件与那个变量 | 候选枚举的实现换（同一结论） | 留 |
| `test_74.` `test_an_explicit_path_is_authoritative_and_accepts_an_install_directory` | 显式那条是权威，目录形状也接受（拼成 \blender.exe） | 路径拼接换 `std::filesystem` 等价物 / `Path` | 留 |
| `test_77_implicit.` `test_the_world_s_ground_is_named_on_both_sides` | 世界自带的地面被点名（法线 (0,1,0)、offset 0、filter_exempt）且刚体数 = 各实例之和 | 地面对象从字面量换成构造器（同一格） | 留 |
| `test_77_implicit.` `test_a_body_whose_mask_excludes_the_ground_still_lands_on_it` | 掩码排除地面的刚体仍落在它上面：先落下、停在形状半径、最后 30 帧不动 | 碰撞过滤的写法换（同一豁免）；预滚步数换实现（同一终态） | 留 |
| `test_77_implicit.` `test_removing_the_ground_makes_the_same_reading_red` | 把地面去掉，同一条读数红（present=false、一路掉到 −1 以下、不落在半径高度） | 那条反证开关的实现换（同一效果） | 留 |
| `test_77_probe.` `test_a_profile_that_would_change_the_world_is_refused_by_name` | 一个会给出另一个世界的 profile 被拒（rc≠0）并点名那个文件与三项不一致 | 拒绝句重写（仍点名路径与三项值） | 留 |
| `test_89.` `test_every_joined_entry_declares_that_whole_tier` | 每个加入的入口声明整层 | 声明表的解析换实现（同一集合） | 留 |
| `test_89.` `test_the_entries_that_have_not_joined_yet_are_the_declared_ones` | 「还没加入」那张表两向：声明了整层的不许在表上、声明了一部分的必须在表上且有理由 | 表的形状换（同一两向） | 留 |
| `test_89.` `test_the_tiers_an_entry_does_not_take_are_named_with_a_reason` | 「不拿这一层」那张表两向且有理由 | 同上 | 留 |
| `test_89.` `test_those_rows_are_word_for_word_the_same_everywhere` | 同一层的渲染在不同入口上逐字相同 | 那句声明整段改写（一处改、处处改） | 留 |
| `test_89.` `test_the_shared_declaration_carries_no_requiredness` | 共享声明不带 requiredness（都是 optional） | 参数表的渲染换列 | 留 |
| `test_89.` `test_every_entry_that_declares_the_model_has_a_written_verdict` | 声明 model 的入口都有无 model 判词（两向） | 表从 dict 换成 list of pairs | 留 |
| `test_89.` `test_a_missing_model_is_judged_by_the_entry_that_declares_it` | 无 model 由声明它的入口判：每家的码与那一张表一致、拒绝时 stdout 空且不留产物 | 参数校验从入口挪进库（同一码） | 留 |
| `test_89.` `test_a_parameter_of_another_entry_is_refused_with_its_name` | 别的入口的参数被点名拒 | 拒绝句重写（仍点名） | 留 |
| `test_89.` `test_the_output_group_is_only_where_it_writes` | 输出组只出现在写它的那些入口上 | 输出参数的注册从表换成属性 | 留 |
| `test_89.` `test_project_load_stays_exclusive_with_the_other_session_source_parameters` | 工程载入与其它会话源参数互斥 | 互斥的判法从手写换成声明式（同一拒绝） | 留 |
| `test_89.` `test_the_timeline_entries_are_registered_and_the_reading_is_only_an_operator` | 时间线入口已登记、读数只是算子 | 登记从表换成编译期列表 | 留 |
| `test_89.` `test_every_reading_takes_a_whole_tier_or_says_why_not` | 每条读数拿整层或写明为什么不 | 同上 | 留 |
| `test_89.` `test_a_reading_without_a_model_gives_its_own_verdict` | 没有 model 的读数给自判词（不是拿别家的） | 判词表实现换（同一格） | 留 |
| `test_92.` `test_the_two_shells_and_this_one_hand_the_window_one_and_the_same_environment` | 两条 shell 与这一条交出去的是同一个环境（格子逐格相同） | 环境清单的构造从字面量换成表驱动（同值） | 留 |
| `test_92.` `test_one_request_comes_back_as_one_json_object` | 一次请求回来一个 JSON 对象 | 序列化换库（同一对象） | 留 |
| `test_92.` `test_the_declared_response_fields_are_exactly_the_fields_that_came_back` | 声明的回答字段就是回来的字段（两向） | 字段表从 JSON 换 TOML | 留 |
| `test_92.` `test_the_ordinary_answer_leaves_the_window_readings_out_entirely` | 普通答案不带窗口读数（那一组格子一个都不出现） | 答案的组装换（同一取舍） | 留 |
| `test_92.` `test_the_status_answer_says_which_requests_this_host_serves` | status 说这台主机服务哪些请求 | 那张表的渲染换 | 留 |
| `test_92.` `test_all_three_reporting_places_name_the_same_port` | 三处（stdout / 数据目录里那份文件 / 状态栏）报同一个端口 | 三处合并成一处渲染（同一数） | 留 |
| `test_92.` `test_the_pid_is_in_the_response_and_is_the_port_file_s_own_number` | pid 在答案里，且就是端口文件那个号 | 同上 | 留 |
| `test_92.` `test_the_normal_path_leaves_no_unowned_reading_and_no_new_warning` | 正常路径不留无主读数、不添新警告 | 日志缓冲换实现 | 留 |
| `test_92.` `test_the_window_was_started_with_the_environment_this_layer_states` | 真起来的那个窗口拿到的是这一层声明的环境 | 启动路径换（同一环境） | 留 |
| `test_92.` `test_connecting_to_a_port_nobody_reports_is_red` | 连一个没人报的端口是红（不是沉默） | 客户端的错误分类换（同一结论） | 留 |
| `test_92.` `test_every_one_of_them_is_a_refused_with_the_shared_exit_code` | 三种拒绝都是 refused + exit_code=2 | 码表换容器 | 留 |
| `test_92.` `test_every_one_of_them_names_what_it_refused` | 都点名它拒的是什么（那个算子名 / 那个参数 / 那个值） | 拒绝句重写（仍点名） | 留 |
| `test_92.` `test_no_half_a_product_was_left_behind` | 拒绝不留半个产物（数据目录里没有新的 .vmd） | 写入改成临时文件再改名 | 留 |
| `test_92.` `test_the_session_was_not_touched_by_any_of_them` | 拒绝没动会话（八格状态逐格相同） | 状态的快照方式换 | 留 |
| `test_92.` `test_it_names_that_field_and_lists_the_accepted_ones` | 不认识的字段被点名，并列出接受的字段 | 那句列表从手写换成从注册表渲染（同一集合） | 留 |
| `test_92.` `test_the_reported_bound_address_is_the_loopback_one` | 报出来的绑定地址是 loopback | 地址从字面量换成常量 | 留 |
| `test_92.` `test_it_answers_on_the_loopback_address` | 在 loopback 上真的答 | socket 的封装换 | 留 |
| `test_92.` `test_it_does_not_answer_on_any_other_address_of_this_machine` | 在本机别的地址上不答 | 同上 | 留 |
| `test_run_all_parallel.` `test_an_undeclared_module_is_still_exactly_one_process_with_one_pid` | 没声明块的模块恰好一个进程一个 pid（[BLOCK] 行逐行可读） | 假仓库的模块文本换写法；worker 的启动从 spawn 换 fork（同一进程） | 留 |
| `test_run_all_parallel.` `test_one_job_and_many_jobs_reach_the_same_conclusion` | 一个 job 与多个 job 同一结论（摘要行与归一化后的读数逐行一致） | 块调度从轮询换队列（同一输出） | 留 |
| `test_run_all_parallel.` `test_a_crashed_worker_is_unknown_named_and_makes_the_run_red` | 崩掉的 worker 记 unknown、点名并让整跑红（rc=no-verdict） | 崩溃的检出从退出码换成管道 EOF（同一格） | 留 |
| `test_run_all_parallel.` `test_a_stalled_run_kills_the_hung_block_unknown_and_names_the_stall` | 卡住的块被杀、记未判定、点名停滞 | 停滞检测的实现换（同一格与同一句话的要点） | 留 |
| `test_run_all_parallel.` `test_zero_and_negative_jobs_are_refused_by_name` | 0 与负数 `--jobs` 被拒并点名 | 参数校验换库（同一 rc） | 留 |
| `test_run_all_parallel.` `test_more_jobs_than_work_items_is_clamped_and_still_green` | 工作项比 `--jobs` 少时 clamp 且仍绿 | 同上 | 留 |
| `test_run_all_result_file.` `test_stdout_is_three_summary_lines_and_the_file_carries_the_rest` | stdout 只有三行摘要，其余在读数文件里 | 摘要的拼装换（同一行数与同一格） | 留 |
| `test_run_all_result_file.` `test_the_failing_case_is_named_on_stdout_with_its_first_reason_line` | 失败用例在 stdout 上点名并带首行理由 | 理由的截取长度换（同一行） | 留 |
| `test_run_all_result_file.` `test_sections_stay_sorted_when_modules_finish_out_of_order` | 模块乱序完成时段落仍按模块名有序 | 排序从插入排序换成 sort（同一序） | 留 |
| `test_run_all_result_file.` `test_the_result_file_is_utc_named_under_build_test_results` | 读数文件按 UTC 命名、落在 build/test-results | 时间戳的格式化换 strftime 写法（同一形状） | 留 |
| `test_run_all_result_file.` `test_verbose_keeps_the_transcript_on_stdout` | `--verbose` 把转录留在 stdout | 输出的分流换（同一取舍） | 留 |
| `test_run_all_result_file.` `test_a_module_that_leaves_the_environment_changed_is_a_named_failure` | 改了环境的模块记成具名失败 | 边界检查的实现换（同一格） | 留 |
| `test_run_all_result_file.` `test_every_case_is_one_line_with_a_stable_prefix_and_its_own_elapsed` | 一行一条用例、稳定前缀、自己的 elapsed | 记录的字段顺序换（前缀与 elapsed 仍在） | 留 |
| `test_run_all_result_file.` `test_a_normal_run_has_exactly_one_line_per_verdict` | 计数闭合：一条判词一行，[RUN] 的四个数与 [CASE] 行数一致 | 计数从累加换成排序后再数（同一数） | 留 |
| `test_run_all_result_file.` `test_a_subtest_failure_lands_on_its_own_cases_line` | 子测试失败落在它自己那条用例上（父用例不重复计数） | 子测试的记录路径换（同一行） | 留 |
| `test_run_all_result_file.` `test_two_failing_subtests_are_one_failing_case` | 两条失败子测试 = 一条失败用例 | 同上 | 留 |
| `test_run_all_result_file.` `test_a_case_nobody_judged_does_not_pose_as_a_pass` | 未判定记 unknown，不许装成通过 | 未判定的出口换（同一格） | 留 |
| `test_run_all_result_file.` `test_a_module_level_skip_lands_on_every_case_of_that_module` | 模块级 skip 落在那个模块的每条用例上 | 跳过的记账换（同一行数） | 留 |
| `test_run_all_result_file.` `test_a_verdict_that_belongs_to_no_case_is_named_and_voids_that_block` | 不属于任何用例的判词被点名、并作废那个块 | 无主判词的检出换（同一格） | 留 |
| `test_run_all_result_file.` `test_the_run_the_blocks_and_the_stage_all_carry_their_elapsed` | run / block / stage 三种记录都带自己的 elapsed | 计时的落点换（同一格） | 留 |
| `test_run_all_result_file.` `test_a_case_it_died_in_names_the_case_the_code_and_the_transcript` | 块死亡现场点名那个用例、那个码与转录 | 现场的序列化换（同一三格） | 留 |
| `test_run_all_result_file.` `test_a_block_that_never_hands_back_its_case_list_is_named` | 不交用例清单的块被点名 | 检出换（同一行） | 留 |
| `test_run_all_result_file.` `test_a_normal_exit_after_the_case_list_is_recorded_as_a_death` | 交了用例清单之后异常退出也记成死亡 | 同上 | 留 |
| `test_run_all_result_file.` `test_an_uncaught_exception_keeps_its_traceback_and_the_case_list` | 未捕获异常留着 traceback 与已报的用例清单 | traceback 的截断换（同一段） | 留 |
| `test_run_all_result_file.` `test_both_result_files_carry_the_same_death_scene` | 两份读数文件带同一个死亡现场 | 两个写者的共用实现换（同一行） | 留 |
| `test_run_all_result_file.` `test_a_block_that_dies_before_writing_anything_is_not_given_a_stale_scene` | 还没写就死的块不给陈旧现场 | 现场的清理时机换（同一结论） | 留 |
| `test_run_all_result_file.` `test_the_death_scene_does_not_change_with_the_job_count` | 死亡现场不随 job 数变 | 块划分换（同一现场） | 留 |
| `test_run_all_result_file.` `test_a_holder_that_denies_delete_does_not_kill_the_block` | deny delete 的持有者不致命 | 文件替换从 rename 换成重试（同一结论） | 留 |
| `test_run_all_result_file.` `test_a_transcript_that_cannot_be_streamed_is_named_and_the_verdict_stands` | 转录流不起来被点名，判词仍在 | 转录的写入换（同一取舍） | 留 |
| `test_run_all_result_file.` `test_a_scene_that_cannot_be_written_is_named_before_the_verdict_disappears` | 现场写不下去在判词消失之前被点名 | 现场写入的次序换 | 留 |
| `test_run_all_result_file.` `test_a_scene_left_by_another_run_is_not_taken_as_this_blocks_account` | 别人留下的现场不算这一块的账 | 现场的归属判据换（同一结论） | 留 |
| `test_run_all_result_file.` `test_a_healthy_run_leaves_no_death_row` | 健康的跑不留死亡行 | 同上 | 留 |
| `test_run_all_result_file.` `test_the_block_scene_lands_under_the_one_scratch_root` | 块的现场落在唯一那个 scratch 根（build/test-tmp）下 | 落点的拼装换 `tmp_root` 的另一个函数（同一根） | 留 |
| `test_run_all_result_file.` `test_the_jsonl_is_the_same_run_and_agrees_row_for_row` | jsonl 与人读那份是同一次跑、逐行一致 | 两个写入者合并成一个（同一行） | 留 |
| `test_run_all_result_file.` `test_the_three_questions_are_answerable_by_reading_the_jsonl` | 三个问题（最慢的用例 / 失败与跳过 / 每块耗时）能靠读 jsonl 回答 | 记录的字段集扩张（三个问题的答案不变） | 留 |
| `test_run_all_subtree.` `test_a_number_that_names_no_process_reads_as_gone` | 一个已经不存在的号读成已走（不是错误、也不是还在） | 等待的出口从轮询换成事件（同一结论） | 留 |
| `test_run_all_subtree.` `test_a_number_recycled_by_another_process_reads_as_someone_else` | 号被别的进程复用时读成另一个人 | 身份的取法从创建时间换成另一条进程属性（同一判） | 留 |
| `test_run_all_subtree.` `test_a_killed_run_leaves_no_window_behind` | 被杀的整跑不留窗口（块起的窗口跟着走） | 作业对象的收法从 kill-on-close 换成显式枚举（同一结论） | 留 |
| `test_run_all_subtree.` `test_with_the_hold_removed_the_same_scenario_names_the_survivors` | 把 hold 摘掉之后同一场景点名幸存者（反证有牙） | hold 的实现换（同一效果） | 留 |
| `test_run_all_subtree.` `test_a_window_this_run_did_not_start_survives` | 这一跑没起的窗口活下来 | 收的方式换（同一取舍） | 留 |
| `test_run_all_subtree.` `test_the_window_goes_when_the_block_that_started_it_ends` | 起它的块结束时窗口跟着走 | 同上 | 留 |
| `test_tools_mise_build.` `test_build_failure_with_stale_exe_must_not_report_ok` | 有旧 exe 时构建失败不许报 OK（rc≠0） | 假 cmake 的文本换；入口的实现换（同一 rc） | 留 |
| `test_tools_mise_build.` `test_successful_build_still_reports_ok` | 成功的构建仍报 OK | 同上 | 留 |
| `test_tools_mise_build.` `test_success_without_exe_is_a_failure` | 成功但没有 exe 是失败 | 同上 | 留 |
| `test_tools_mise_build.` `test_configure_failure_never_reaches_the_build_step` | configure 失败不进构建步 | 同上 | 留 |
| `test_tools_mise_build.` `test_a_prefix_without_python_is_red_before_configure` | 前缀里没有 python 在 configure 之前红 | pin 闸的实现换（同一 rc） | 留 |
| `test_tools_mise_build.` `test_a_wrong_pin_series_is_red_by_name` | 错的 pin 系列具名红 | 同上 | 留 |
| `test_tools_mise_build.` `test_the_build_arguments_reach_cmake_untouched` | 构建参数原样到 cmake（假 cmake 自己打印的 args= 行） | 入口的转发换写法（同一 argv） | 留 |
| `test_tools_mise_build.` `test_a_failed_build_names_the_process_that_is_running_out_of_the_build_dir` | 失败的构建点名占着 build 目录的进程 | 进程枚举的实现换（同一点名） | 留 |
| `test_tools_mise_build.` `test_a_gui_configured_build_dir_is_refused_by_name` | GUI 配过的 build 目录被具名拒 | 标记的读法从 cache 解析换成另一条（同一结论） | 留 |
| `test_tools_mise_build.` `test_giving_the_qt_root_back_lets_the_build_go_on` | 把 qt root 还回去就继续 | 同上 | 留 |
| `test_tools_mise_build.` `test_declaring_the_gui_off_lets_the_build_go_on` | 声明 gui off 就继续 | 同上 | 留 |
| `test_tools_mise_build.` `test_a_build_dir_that_never_had_a_gui_builds_as_usual` | 从没有 gui 的 build 目录照常构建 | 同上 | 留 |
| `test_tools_mise_build.` `test_the_knob_takes_the_qt_the_addressing_finds` | knob 拿到的 qt 就是寻址找到的那个 | 寻址的实现换（同一路径） | 留 |
| `test_tools_mise_build.` `test_without_a_candidate_the_build_stays_green_without_a_gui` | 没有候选时无 gui 仍然绿 | 同上 | 留 |
| `test_tools_mise_build.` `test_an_explicit_root_wins_over_the_knob` | 显式 root 赢过 knob | 同上 | 留 |
| `test_tools_mise_build.` `test_declaring_no_gui_wins_over_the_knob` | 声明 no gui 赢过 knob | 同上 | 留 |
| `test_tools_mise_build.` `test_a_resolver_that_fails_is_refused_by_name` | resolver 自己失败被具名拒 | 同上 | 留 |

**本票留下的用例数：187**（03 7、107 8、112 12、124 6、141 2、147 1、157 4、175 8、18 2、23 3、27 11、30 14、39 4、40_graph 5、40_takeover 1、74 6、77_implicit 3、77_probe 1、89 13、92 18、run_all_parallel 6、run_all_result_file 29、run_all_subtree 6、tools_mise_build 17）。

### 三、注入表（24 条，24 个模块一个不漏）

坏法只落在**副本**上：一份是"内存副本"（驱动脚本 import 模块后改它命名空间里的一个声明 / 一条请求 / 一张期望表，跑完进程就没了，碰不到盘上的树），一份是"盘上副本"（I6 往
`assets/fixtures/` 写了一份坏字节的 motion 副本并把模块指过去，跑完删掉）。
每条都用 `build/test-tmp/pass5-a/inj.py` 跑单条用例（不经 runner），红输出由那条用例自己给出。
红名单覆盖的模块数：**24 / 24**。

| # | 坏法（哪份副本的哪一处） | 红输出要点（判什么 / 期望 / 实际） | 红了哪条留下的正控 |
|---|---|---|---|
| I1 | `test_03_h2_window` 的命名空间里 `compare` 被包一层：每次都多带 `--window 0`（请求换成另一个窗口） | 判什么：默认窗口丢 10 帧；期望 10，实际 0（`0 != 10 {'frames_dropped': 0, ...}`） | `test_03.` `test_the_default_window_is_a_whole_envelope_segment` |
| I2 | `test_18` 里独立算出来的曲线值被换成常数 0.5 | 判什么：旋转跟目标键的曲线；期望 45.0°，实际 15.4757°（`15.47 != 45.0 within 0.02`） | `test_18.` `test_rotation_uses_the_target_key_curve` |
| I3 | `test_23` 里 `run_mmdm` 被包一层：只留 argv 前三项（越界的 flag 到不了产品） | 判什么：越界 flag 被拒 rc=2；实际产品跑了并报 `bake requires --output-dir` | `test_23.` `test_every_out_of_scope_flag_is_rejected_and_names_what_it_needs` |
| I4 | `test_27` 里 `case_refusals()` 的 `exception` 格被换成 `WrongRefusalType` | 判什么：每种拒绝是哪个具名类型；期望 WrongRefusalType，实际 InvalidParamsError | `test_27.` `test_every_refusal_is_a_typed_python_expression` |
| I5 | `test_30` 里 `GOAL_UNREACHABLE` 换成够得到的 `0.1,0.0,0.0` | 判什么：够不到的目标必须零位移；`False is not true`（zero_displacement） | `test_30.` `test_unreachable_goal_gives_zero_displacement_and_residual_0_23` |
| I6 | 盘上：`assets/fixtures/inj-append-keys.vmd`（由 `child_key_to_identity` 把回転付与子@20 改成单位），`MOTION` 指过去 | 判什么：夹具带得住形状（子骨要有一把非单位的钥匙）；红里点名 `回転付与子` 的那一支 | `test_39.` `test_the_fixture_carries_the_shape` |
| I7 | `test_40_ik_graph` 里 `inspect_model` 被包一层：第一条 IK 的 `iteration_count` +1 | 判什么：图的迭代数原样带过来；期望 41，实际 40（`40 != 41`） | `test_40_ik_graph.` `test_single_leg_fixture_matches_the_pmx_facts` |
| I8 | `test_40_takeover` 里 `EXPECTED_CHECKS` 45 → 46 | 判什么：自检全过；`'46/46 checks passed' not found` | `test_40_takeover.` `test_fixture_single_leg_ik` |
| I9 | `test_74` 里 `blender_path()` 换成 `lambda: None` | 判什么：显式给的那条是权威；`None != ...\blender.exe : the one given explicitly is the one that gets used` | `test_74.` `test_an_explicit_path_is_authoritative_and_accepts_an_install_directory` |
| I10 | `test_77_implicit` 里 `NO_GROUND_ENV` 换成一个产品不读的名字（地面没被去掉） | 判什么：没有地面时 present=false；`True is not false : {'present': True, ...}` | `test_77_implicit.` `test_removing_the_ground_makes_the_same_reading_red` |
| I11 | `test_77_probe` 里 `other_world_profile()` 换成直接返回 `profiles/stable.json`（不再是不一致的世界） | 判什么：会改世界的 profile 必须被拒；实际跑起来了（`profile=builtin` 那一行起头） | `test_77_probe.` `test_a_profile_that_would_change_the_world_is_refused_by_name` |
| I12 | `test_89` 里 `NO_MODEL_VERDICT` 换成空表 | 判什么：声明 model 的入口都有判词；红里点名 `gizmo_probe` / `gizmo_window` | `test_89.` `test_every_entry_that_declares_the_model_has_a_written_verdict` |
| I13 | `test_92` 里 `TheRefusalsDidNothingTest.cases()` 的 needle 换成 `no_such_token_anywhere` | 判什么：拒绝要点名它拒的东西；`'no_such_token_anywhere' not found in 'unknown operator: no_such_operator_anywhere'` | `test_92.` `test_every_one_of_them_names_what_it_refused` |
| I14 | `test_107` 里 `CURSOR_CELL` 换成一个答案里没有的格子名 | 判什么：光标落在目标帧；`the cursor was supposed to stand on frame 900 and the answer says None` | `test_107.` `test_moving_the_cursor_does_not_run_the_world` |
| I15 | `test_112` 里 `cell_of` 换成一个常数 `'not_the_cell'` | 判什么：端口 / 脚本 / 记账行读同一格；`after set_preview('real-time') the cell is 'not_the_cell'` | `test_112.` `test_the_port_the_script_and_the_account_line_read_the_same_cell` |
| I16 | `test_124` 里 `front_end_difference_problems` 被包一层：多返回一个问题 | 判什么：两个前端恰好差那一族；红里多出 `injected: the two exits disagree about one row` | `test_124.` `test_the_two_front_ends_differ_by_exactly_the_interface_layers_own_operators` |
| I17 | `test_141` 里 `TheWindowHalves…Test.HAND_OVER_MS_PER_BEAT` 换成 0.0（喂进来的读数有一半是 0） | 判什么：一拍两半真的从无名带里出来；`viewport_beat_hand_over recorded 0.0 over this stretch` | `test_141.` `test_the_two_halves_of_the_beat_come_out_of_the_unnamed_band` |
| I18 | `test_147` 里 `CAPABILITY_LIST` 第一行的算子名换成 `no_such_operator_at_all` | 判什么：每一行的算子两个出口都报；`row 1 (file.new_project -> no_such_operator_at_all) names the operator ...` | `test_147.` `test_every_row_names_an_operator_the_exit_reports` |
| I19 | `test_157` 里 `POINTER` 换成一句不带指针的注释（违例消失） | 判什么：点名文档的注释必须被拒；实际提交成功（红里带 `1 file changed, 3 insertions(+)`） | `test_157.` `test_a_comment_pointing_at_a_document_is_refused_by_file_and_line` |
| I20 | `test_175` 里 `BATCH_IDENTITY` 换成永不匹配的正则 | 判什么：批身份是那八格；`Regex didn't match: '^never_matches$' not found in 'frame:0/start:0/preview:start-frame/...'` | `test_175.` `test_the_accounting_still_reads_the_whole_stream` |
| I21 | `test_run_all_parallel` 里 `harness.normalise` 换成恒等（两次跑的读数不再归一） | 判什么：j=1 与 j=4 的读数逐行一致；`Diff is 8844 characters ... the two result files must be equivalent` | `test_run_all_parallel.` `test_one_job_and_many_jobs_reach_the_same_conclusion` |
| I22 | `test_run_all_result_file` 里 `harness.result_body` 被包一层：多追加一行伪造的 `[CASE]` | 判什么：计数闭合（一条判词一行）；`this line is not shaped like a [CASE] row ...` | `test_run_all_result_file.` `test_a_normal_run_has_exactly_one_line_per_verdict` |
| I23 | `test_run_all_subtree` 里 `its_end` 换成恒 False | 判什么：已经走掉的号要答「它走了」；`its_end has to answer 'it ended' ...` | `test_run_all_subtree.` `test_a_number_that_names_no_process_reads_as_gone` |
| I24 | `test_tools_mise_build` 里 `run_build` 换成恒 `(0, '')` | 判什么：失败的构建不许报 OK；`0 == 0 : the build failed yet returned 0` | `test_tools_mise_build.` `test_build_failure_with_stale_exe_must_not_report_ok` |

**红名单（模块级）**：03、18、23、27、30、39、40_ik_graph、40_ik_takeover、74、77_implicit、77_probe、89、92、107、112、124、141、147、157、175、run_all_parallel、run_all_result_file、run_all_subtree、tools_mise_build —— 24 个模块全在。
**红名单（用例级）**：24 条，一条注入红一条留下的正控。

**这一轮没跑成的**（交票 16）：

1. `test_74` 的 `test_mmd_tools_replays_the_baked_product_frame_by_frame` 与 `test_the_replayed_product_really_carries_physics`：
   红要一次真的 Blender + mmd_tools 回放（本机没有装），约 5 分钟；本票只给同模块里不依赖 Blender 的三条做了注入（I9）。
2. `test_92` 的端口族与 `test_112` / `test_124` / `test_175` 的窗口族要做到**产品级**红（改产品的答案而不是判据的期望）：
   要改 `src/` 再重建一次 mmdm.exe / mmdm_gui.exe（约 4 分钟一场，各模块至少一场）；本票的注入都是"副本里改一条请求 /
   一个读数格 / 一张声明表"，红是真的，但坏法没有落在产品的字节上。
3. `test_27` 的 `test_every_uncaught_refusal_exits_with_the_cli_code` 与 `test_92` 的三种拒绝：产品级红要把拒绝码改成别的值再重建。
4. `test_run_all_*` 三份的整跑族（`test_a_crashed_worker...` 等）要产品级红得先弄坏 runner 的一份实现——那属于测试机器，
   按 §6.2「动 runner 就跑整族假仓库」，本票只做了读数侧的注入（I21–I23）。

### 四、整份删的模块、削过的模块的 docstring

整份删的模块：**无**。因此 `tests/window_ledger.py` 的冷启预算与理由行、`tests/run_all_collect.py` 三张字典与
模块第二行自声明、以及 import 它们的模块，一处也没动。

动过的自检档模块（5 个，都还在，且它们的结构判据一条没动）：`test_157`（注册表两向：`SELF_TEST_ONLY` 与标记都在）、
`test_run_all_parallel`、`test_run_all_result_file`、`test_run_all_subtree`、`test_tools_mise_build`。
三档双向覆盖、分块全且不重、判据不读源码、scratch 单落点、注册表两向这五条结构判据一条没少，也没有减弱
（本票删的都是用例，没有删过任何一条结构判据；`test_run_all_subtree` 的「块的现场落在唯一那个 scratch 根」与
`test_run_all_result_file` 的同名一条都留着）。

削过的 23 个模块各留了一行 docstring（模块 docstring 的最后一段，写清原来判什么、为什么删、什么条件下该重新立）：

- `test_03_h2_window`：默认窗口与 auto 同格是第二条样本；`--window 30` 是同一旋钮的另一个值；没有 window 段的旧 h2.json 是旧物验收。
- `test_107`：四条造坏读数的反证、一条同义反复、一条窗口路径上的重演。
- `test_112`：七条造坏某一格的反证、一条第二平台重演、一条反证、一条同名拒绝。
- `test_124`：两条前提、一条两入口重演、一条同义反复、三条造坏算子表的反证。
- `test_141`：相位整条不在的那个形状（与「记成 0」同族）。
- `test_147`：两条防空转计数与四条造坏清单/出口的反证。
- `test_157`：块注释里票号那条样本、摘掉合并跳过那三行的反证。
- `test_175`：读数够不够的前提、池子再要一块的反证。
- `test_18`：**一条没删**，没有 docstring 行（它今天只有两条，各判一个事实）。
- `test_23`：五条（flag 一件拆两条、空值那句、两条 stdout 散文）。
- `test_27`：六条（空壳一条、两条同族拒绝、三条「只有没被接住的拒绝才是 2」的样本），并把手抄的两句拒绝句摘掉。
- `test_30`：五条（有无盒那对、盒外记录、盒在解算里起作用、MMD 自己的 IK 与内部约束两条路）。
- `test_39`：逐格数值那条与三条字节反证里的两条。
- `test_40_ik_graph`：全角色十链那条（同一件事实在真资产上的重演）。
- `test_40_takeover`：全角色十链那条。
- `test_74`：两条 skip 理由的措辞（ohne mmd_tools 的 blender.exe、扩展目录那句）。并把 `$MMDM_T74_CORRUPT` 那条负控摘掉（第三条已经是同一红）。
- `test_77_implicit`：六个场景那条（与 collision-demo 同一件事）。
- `test_77_probe`：点名自己世界那句配方散文、`--substeps` 抵掉 N 的第二个样本。
- `test_89`：十二条（两条前提、一条第二样本、四条造坏声明/渲染的反证、旧 flag 拼法、两条两向重复）。
- `test_92`：九条（一份清单的理由、五条造坏读数的反证、两条同一格的两处、一条前提）。
- `test_run_all_parallel`：四条（死 worker 与崩 worker、非数字 jobs、clamp 自报、自报一致）。
- `test_run_all_result_file`：六条（两条造坏读数的反证、一条同义、两条类级记账、一条 stage 的第二个样本）。
- `test_run_all_subtree`：两条（同一个等待出口的第二个样本、第二个家族上的重演）。
- `test_tools_mise_build`：五条（负 errorlevel、非程序 python、空 knob 那份标记、resolver 的另两个样本）。

### 五、判不准与有意为之

1. **`test_147` 只剩一条**（7 → 1）。它今天判的全部是"清单里每一行点名的算子在两个出口里都在"，其余六条是计数与造坏清单的反证。
   这个模块的名字还叫"能力清单点名算子"，而清单本身（`CAPABILITY_LIST`）今天只由这一条对账；如果以后要让"清单覆盖了改动这一档的哪几族"重新有人看着，
   得先让产品把"这一版的能力清单"作为一格读数报出来（那时这条就有了不误咬的写法）。
2. **`test_92` 的 `test_the_list_says_which_cells_are_pinned_and_which_are_dropped_and_why` 被删**：它判的是那份环境清单里每行的理由。
   留下的 `test_the_two_shells_and_this_one_hand_the_window_one_and_the_same_environment` 仍然要求那份清单覆盖会决定文字与几何的格子
   （`stated_environment_problems` 里仍然点它们的名），所以"该钉的格子被钉住"这件事没有丢，"为什么钉"那句散文丢了。
3. **`test_89` 的十三条里有四条是两向对账表**（还没加入 / 不拿这一层 / 无 model 判词 / 读数拿整层）。它们判的是判据侧的组织纪律
   （§8「两向对账照旧成立」），产品侧的那一半都是盘上的声明（`--help` 的参数表），所以不算"读源码"，也不算措辞。
4. **`test_run_all_result_file` 只删了六条**（35 → 29）。这一份判的是读数文件的契约与块死亡的十二种坏掉方式，每一条对应一种不同的坏法
   （死在用例之前 / 死在用例之后 / 现场写不下去 / 别人留下的现场 / deny delete 的持有者……），我没有把它们并成一条：
   并起来就只剩下"某个块死过"，而红要说得出是哪一种死法。三份 runner 模块里这一份是唯一"删得少"的，理由在此。
5. **`test_30` 的 `test_goal_and_goal_bone_together_are_refused` 删了**：它只判 rc=1，不点名也不判"什么都没写"。若那条「一个参数只许给一次」
   的声明要有人看着，应该从 `--help` 的参数表那一侧立（`test_27` 的 help 对账已经在判参数表 == 注册表）。
6. **`test_18` 一条没删**：两条各自判一个通道（旋转用第 4 条曲线、平移用第 2 条），彼此不是同族的第二个样本；每条都带"两种归因必须分得开"
   的自检（>5° / >1.0），所以它不会在两种归因算出来相等时假绿。
7. **`test_74` 的两条回放用例没有产品级注入**（见第三节末尾第 1 条）：它们判的是真 Blender + mmd_tools 的回放，本机没有装，
   交票 16 在装好的机器上补一次红。
8. 票面里的"约 310 条"与实测 289 的差：`def test` 行里混着夹具字符串（`CLASS_LEVEL_SKIP` 之类）里的假方法与假仓库探针类。
   本票所有 before/after 数都是 unittest 收集器量出来的。

### 六、验收（原始输出）

**1. 快档整档**（先提交再跑，`--no-build`）：

```
$ mise run test --tier fast --no-build -j 3
[FILE] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\prune-d2\build\test-results\20261023T181834Z-fast-j3.txt
#20261023T181834Z-fast-j3 fast D:\Koracan\source\cpp\mikumikudream\.dsh\wt\prune-d2@ecc88369 ... (dirty=no, branch=pass5-a, ...)
counts: cases=2106 passed=2106 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

读数路径：`build/test-results/20261023T181834Z-fast-j3.txt`（head `ecc88369`，dirty=no，verdict=green，collected=2106，passed=2106）。
本组 24 个模块在这一跑里的 `[MODULE]` 行（cases 与我第一节的数逐个相同）：

```
[MODULE] module=test_03_h2_window cases=7 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_107_nothing_replays_unless_someone_names_it cases=8 blocks=1 window_cold_starts=2 window_cold_start_budget=2
[MODULE] module=test_112_the_mode_is_a_session_cell cases=12 blocks=1 window_cold_starts=4 window_cold_start_budget=5
[MODULE] module=test_124_session_actions_are_operators cases=6 blocks=1 window_cold_starts=3 window_cold_start_budget=3
[MODULE] module=test_141_the_counter_proofs_are_arithmetic cases=2 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_147_the_capability_list_names_operators cases=1 blocks=1 window_cold_starts=1 window_cold_start_budget=1
[MODULE] module=test_175_the_batch_shares_the_asset_geometry cases=8 blocks=1 window_cold_starts=2 window_cold_start_budget=2
[MODULE] module=test_18_interp_curve_attribution cases=2 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_23_report_flag_scope cases=3 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_27_invalid_params_exit_code cases=11 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_30_internal_ik cases=14 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_39_append_fixture_shape cases=4 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_40_ik_graph_from_model cases=5 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_40_ik_takeover_invoke cases=1 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_74_mmd_tools_replay cases=6 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_77_implicit_ground cases=3 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_77_probe_world_and_identity cases=1 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_89_session_source_group cases=13 blocks=1 window_cold_starts=20 window_cold_start_budget=35
[MODULE] module=test_92_control_port cases=18 blocks=1 window_cold_starts=4 window_cold_start_budget=4
```

**2. 全量档专属模块**：本组 24 个模块**没有一个**在 `FULL_TIER_ONLY` 里。票面举例的 `test_92_control_port` 是全量档**也**收的
快档模块（上面那一跑就收了它 18 条，`window_cold_starts=4`），所以没有 `--tier full --pattern` 需要跑的东西；
`test_29_tda_miku_full_character` 不在本票的 24 个模块里。

**3. 自检档**（动过 5 个自检档模块）：

```
$ mise run test --tier self-test --no-build -j 3
[FILE] .../build/test-results/20261023T182739Z-self-test-j3.txt
#20261023T182739Z-self-test-j3 self-test ...@ecc88369 ... (dirty=no, branch=pass5-a, ...)
counts: cases=423 passed=422 failed=1 errored=0 skipped=0 unknown=0 => not green
[FAIL] test_run_all_cold_start_budget.BudgetTableShapeTest.test_every_window_module_is_covered_and_every_budget_is_a_real_module:
       + [] : the budget table holds a module that does not declare that it starts windows (either the declaration is missing or that entry is obsolete)
```

那一条红**不是本票的**，且在本票的基线上一样红：

```
$ git rev-parse --short 66108bdf   # 本票的基线
$ (在 66108bdf 的干净工作树里) python -m unittest \
    tests.test_run_all_cold_start_budget.BudgetTableShapeTest.test_every_window_module_is_covered_and_every_budget_is_a_real_module
+ [] : the budget table holds a module that does not declare that it starts windows (...)
Ran 1 test ... FAILED (failures=1)
```

成因：`tests/window_ledger.py` 的冷启预算表里还留着 `test_67_help_is_visible`，而那份模块的 `# WINDOW-MODULE:` 标记
在 `c9b9027c`（`pruning: the window, its entries and its control readings keep one judgement per bad thing`，是基线 `66108bdf` 的祖先）
之后就不在文件里了（那份文件的第二行现在是 docstring）。`test_67` 与 `window_ledger` 都不在本票的 24 个模块里，
所以我没有动它：修法是"在 `test_67` 里补回那一行自声明，或者在预算表里删掉那一行"，归 `test_67` 的拥有者。
自检档里其余 422 条全绿（包括我动过的五份：`test_157` 4、`test_run_all_parallel` 6、`test_run_all_result_file` 29、
`test_run_all_subtree` 6、`test_tools_mise_build` 17）。

**4. 注入的红**：24 条，见第三节。原始日志：`build/test-tmp/pass5-a/inj.log`（每条 `[INJ I<n>] RED` + 首行失败理由）。
驱动脚本 `build/test-tmp/pass5-a/inj.py` + `inj_config.py` 在 `build/test-tmp/` 下，不进仓。

**5. 提交时连带的两处分块声明**：`test_run_all_result_file.block_partition()` 与 `test_tools_mise_build.block_partition()`
点名了被删的用例，自检档第一次跑就抓到（`AttributeError: ... has no attribute 'test_a_hand_written_load_cell...'`，46 条记 unknown）。
按"分块全且不重"把两块表改成剩下的用例与新的计数（29 = 29、17 = 17），再跑就只剩上面那条继承来的红。

**关于 sha 的说明**：上面两跑都是在 `ecc88369` 上做的（当时 `dirty=no`）。本票的最后一次 amend 只加了这一节
（`.scratch/` 下的一份 `.md`），`tests/` 与 `src/` 与 `ecc88369` 一字不差：`git show --stat <本票提交>` 里除这份票面之外
只有那 23 个 `tests/*.py`。所以"dirty=no 的那一跑"对应的代码，与本票提交里的代码是同一批字节。
