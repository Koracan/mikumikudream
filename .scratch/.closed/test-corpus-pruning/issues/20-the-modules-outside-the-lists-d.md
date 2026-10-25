# 20: 清单外的模块，过一遍新哲学（D 组）

**What to build:** 第四刀只覆盖了票 07~15 点名的模块。这一票把**清单外**的那批模块（本组 24 个，合计 314 条用例）按同一把尺子过一遍：误咬表四列、每行一条正控、答不出就删、产品级反证才留。

**Blocked by:** 07~15.

**Status:** done

- [x] 每个模块给出「它拦哪 N 件真实会出错的事」清单，N 远小于今天的用例数
- [x] 每条留下的用例有一行四列判词（用例 / 事实 / 一次合法的改动 X→Y 而它仍绿 / 留删）；答不出的已删
- [x] 每个事实只留一条正控；内部写法的反证删掉，产品级反证可留一条
- [x] 每条留下的正控有一次真实注入的红（第三章；做不到的逐条写明理由交票 16）
- [x] 削过的模块各留一行 docstring；整份删的模块：无
- [x] 快档整档绿（dirty=no）、全量档窄跑绿、自检档窄跑绿；读数路径见落账

## 落账

分支 `pass5-d`（基于 main `66108bdf`），本票一个提交。

- 本组产品面 11 个模块窄跑：`build/test-results/20261023T171437Z-pattern-j3.txt`（15 条全绿）与
  `20261023T171356Z-pattern-j3.txt`（71 条：59 绿 + 12 errored —— 那是 `test_33` 少了一行 `import json`，
  当场修掉，所以以 171437 那一份为准）。
- 本组窗口面 6 个模块窄跑：`build/test-results/20261023T171523Z-pattern-j3.txt`（35 条全绿）。
- 自检档 6 个模块窄跑：`build/test-results/20261023T172036Z-pattern-j3.txt`（82 条全绿）。
- 全量档专属模块 `test_04_crt_app_local`：`build/test-results/20261023T174039Z-pattern-j8.txt`（5 条全绿；
  这一次带 build 跑，因为 `build/portable-build` 在这棵树上原本不存在）。
- 注入读数全部在 `.dsh/inj/*.log`；每次从 `.dsh/inj/*.orig` 还原，md5 逐次核过。

## 一、每个模块拦哪几件真实会出错的事（今天的用例数 → 留下）

| 模块 | 它拦的真实会出错的事 | 今天 | 留下 |
|---|---|---|---|
| `test_03_inspect` | ①inspect 的答案不是机器可读的（schema / 一条模型）②十个计数与独立解析器不一致 ③源字节计数与盘上不一致（无损写回的前提）④刚体 mode 落到 unknown ⑤骨/刚体索引越界 ⑥坏输入崩而不是具名拒绝 ⑦坏字节被当好的读进去 | 15 | 7 |
| `test_04_crt_app_local` | ①包里少一个 CRT dll、版本规则被绕过 ②同一份 vcruntime 出现两份（Windows 只会加载其中一份）③活下来的是旧那份 ④清单里混进机器路径 | 6 | 5 |
| `test_05_profile` | ①默认来源不再是 exe 旁边的 profiles/ ②环境给的目录压不过 exe 旁边那个 ③名字解析不到时不具名拒、悄悄回落到 built-in ④缺字段被当成默认值 ⑤多一个字段就拒（合法加字段）⑥旧版本的 profile 被当新的读 ⑦--preroll 的覆盖没进世界 ⑧substeps 的计数与 dt 不合 frames×N ⑨substeps 不改变结果 ⑩重力 / 迭代数 / erp / additional damping / sleeping 五个字段没有真的进引擎 | 26 | 15 |
| `test_109_the_cost_stops_growing_with_the_project_size` | ①一条普通命令重算了与工程大小有关的那个阶段（代价随工程长回来） | 3 | 2 |
| `test_111_one_world_machinery_two_policies` | ①向后拖回时世界没从起点重建 ②重建出来的那一帧与直接拖过去不是同一个世界 ③real-time 那条路把同样的重建也做了一遍 ④世界输入变了而帧号没变时不重建 ⑤注入开关真的从它点名的那一帧起生效 ⑥同一帧上续走没把 real-time 世界重新播种 ⑦三条判定被削弱时判据自己看不见 | 13 | 12 |
| `test_119_nothing_replays_unless_named_in_real_time` | ①两个预览各自造一份 product（real-time 偷偷算了一份）②两臂其实是同一个世界（判据空转） | 6 | 3 |
| `test_134_the_port_declares_what_this_host_serves` | ①没有界面层的前端报了第二张表（或反过来）②两张表不互斥 / 并集不是这个 host 的表 ③界面层的一条请求没有 block、或 block 不在词表里 ④两张表在两个前端里说的不是一回事 ⑤窗口 host 的 status 与它声明的表不一致 ⑥每一条请求答复时塞的不是它自己那一块 ⑦块是空对象 ⑧普通答案里混进了这三块 | 18 | 11 |
| `test_143_the_operator_api_is_a_leaf` | ①算子 API 那个库链了一个实现库 ②它的编译图伸进实现目录 ③这个库里多了一份别的东西（第二个 TU）④有实现库不链它 / 多一个没人写下的库 / 反向环 / 说好不命名算子的库链了它 | 13 | 4 |
| `test_144_the_cursor_parks_on_the_old_frame_or_the_named_one` | ①设帧之后游标落在第三处（既不是挪之前那一帧也不是答案点名的那一帧）②两个合法落点其实是同一个（判据空转） | 11 | 2 |
| `test_151_the_render_core_is_the_only_way_to_draw` | ①画法被第二个目标编译（两份画法）②画法只被一个目标编译这件事没人看着（空读数）③第二个目标也链 Qt6Gui ④第二个目标也读那个头 | 8 | 4 |
| `test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys` | ①拖手柄不写字 ②按在空处却写了东西 ③G / R 起不了模态拖拽、确认后不落笔 ④Esc 之后仍然写 | 4 | 4 |
| `test_161_the_menu_turns_the_display_switches` | ①三行菜单不在、或不落到 display 那条算子 ②点一行翻了两个开关 ③勾选态不跟会话 | 6 | 3 |
| `test_27_collect_semantics` | ①采集器没把配置里的开关原样抄进 provenance（缺一条 / 多一条 / 类型变了）②/1 的历史账被读成今天的判定（或读崩）③/2 的答案被读成 unknown ④model/motion 的摘要不是盘上那两个文件的 ⑤缺输入文件时静默写出一份账 ⑥collector 的摘要不是采集器自己算的 ⑦physics_reset 写成 null（"没做"与"不知道"混了）⑧不完整的 input pin 从账上掉了 ⑨gate 拿 /1 的历史开刀 | 20 | 10 |
| `test_33_write_back` | ①GUI 与 CLI 两条编辑路给的不是同一批字节 ②一次 no-op 编辑也落了笔 ③删一条不存在的键不被拒 ④有人绕过唯一那处写回缝 ⑤输入文件被动过 ⑥那一帧没重新求值 ⑦活区间没重算、或第二个生产者不同意 ⑧内存里的编辑与存盘再读回不是同一个姿态 ⑨gizmo_dump 不自报那两个算子 ⑩probe 收了属于数据路的 op ⑪坏 op 语法不被拒 ⑫一次拖拽没落进同一道缝 | 22 | 15 |
| `test_72_joint_limit_guard` | ①关节相对位移跑出资产声明的盒子（真资产、样机各一臂）②起始那一帧的零点不是骨架静置（量错了对象）③控制臂（静置起始）也越界 ④不可判的那些关节不是恰好含 mode 2 的那些 | 9 | 6 |
| `test_73_mode2_angular_guard` | ①暂态窗口里的越界样本数超预算 ②预滚关掉时同一窗口不再越界（判据没在量暂态）③稳态越界样本数因为预滚而变多 ④静置起始的角盒预算被吃掉 ⑤被判的关节不是恰好含 mode 2 的那些 ⑥读侧的分解与自己那份数学不自洽 | 8 | 6 |
| `test_77_audit_text` | ①产品的审计正文被一把定长的刀切在括号不成对的地方 | 3 | 1 |
| `test_no_machine_local_paths_in_tests` | ①测试模块拿某台机器的绝对路径拼路径 | 1 | 1 |
| `test_run_all_blocks` | ①分块不全（一条用例落在所有块之外）②分块重叠（一条用例在两个块里）③声明函数不纯（起进程）④声明里的读不是污染 ⑤块数跟着 -j 变 ⑥池子同时跑的块超过 -j ⑦一个块跑了别人的用例 ⑧一个块崩了毁掉整份读数 ⑨一个块卡死毁掉整份读数 ⑩跨块窗口预算相加后超了却不作废 ⑪父子对同一份声明的意见不一致 ⑫成员书写次序被当成契约 | 42 | 18 |
| `test_run_all_perf` | ①目标不是一个按档位声明的数、两种臂没有把生效值说出来 ②坏的 $MMDM_TEST_PERF_TARGET 让整跑崩掉 ③一块一行、格子在（elapsed / target / rc / cases）④目标之下也产出那一行（空转）⑤perf 行影响了判定 ⑥每块一行而不是每模块一行 ⑦floor 不是 work/jobs ⑧结论随负载变 | 10 | 8 |
| `test_run_all_stall` | ①计时器在块之间没有重置（健康块被前一块的时间拖死）②界是个可以被环境覆盖的常数 ③健康的分块跑被它误杀 | 3 | 3 |
| `test_sha256_guard_runs_in_self_test` | ①这棵树上守卫是绿的、扫描面不是空的 ②副本里恰好是登记的那几个文件 ③新的裸实现被点名 file:line ④⑤豁免项的登记数偏多 / 偏少 ⑥唯一的 python 实现被抽掉 ⑦空树仍绿 ⑧豁免项的文件没了 | 8 | 8 |
| `test_tools_mise_clean` | ①默认只出计划、不删 ②--apply 删了现场、留下白名单 ③长得像 build 的目录被整个带走 ④没有 .dsh/build 的树是绿的 ⑤未知参数被具名拒 ⑥--keep 保住表上要删的 ⑦--purge 删掉白名单 ⑧--purge 什么都没匹配到时拒且不删 ⑨同一个路径既 keep 又 purge 被拒 ⑩活着的整跑在跑时拒、什么都不碰 ⑪陈旧的锁不挡清理 ⑫只读的现场文件仍被删 ⑬仓库内的 build 目录一起清 ⑭仓库外的 build 目录只报不动 ⑮.dsh 资源白名单与 dsh_root.SUBS 两向对账 ⑯mise run clean 真的走到入口 ⑰⑱⑲⑳㉑孤儿窗口四种留 / 删 | 25 | 22 |
| `test_tools_mise_test` | ①build 失败 / 坏 Python 前缀 / pin 系列不对时用例一条都没跑 ②成功时跑了、产品红是 3、没有判定是 7 ③build 参数被具名拒且什么都不建 ④未知参数 / 缺值 / 未知档位 / 默认 pattern 写出都被拒 ⑤--tier 到 runner 而不到 build ⑥收窄的 pattern 原样到达 ⑦无参数时先 build 再跑快档 ⑧--help 不 build 不跑 ⑨快档建开发版、不建便携版 ⑩全量档先开发版再便携版 ⑪自检档只 configure 一次 ⑫--no-build 什么都不 configure 而用例照跑 ⑬--no-build 与 --allow-stale-binary 正交 ⑭--mmdm 的 exe 原样到达 ⑮⑯--no-build 不吃 stale 守卫（坏 exe 被 rc=2 拒、新 exe 照跑） | 34 | 23 |

合计 314 → 193（删 121 条，38.5%）。

## 二、误咬表（留下的每一条一行）

四列：用例 / 它判的事实 / **一次具体的合法改动（X→Y）而它仍然绿** / 留删。

### `test_03_inspect`（15 → 7）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_json_output_is_machine_readable` | inspect 的 JSON 有 schema 与一条模型 | 把 JSON 缩进 2→4、键按字母序输出 | 留 |
| `test_counts_match_the_independent_strict_parser` | 十个计数与独立严格解析器一致 | 产品的 PMX 读取从「一次读进 vector」改成 mmap + 游标 | 留 |
| `test_source_bytes_are_kept_for_lossless_write` | source_byte_count 等于盘上长度 | 把源字节存成 chunks 再累加长度 | 留 |
| `test_rigid_body_transform_types_cover_the_three_pmx_modes` | 每个刚体的 mode 都认得（没有 unknown） | mode 判定从表驱动改成 switch | 留 |
| `test_bone_and_rigid_body_indices_are_in_range` | 骨/刚体索引在范围内 | 越界检查从「先收集再判」改成边解析边判 | 留 |
| `test_a_bad_input_is_refused_and_never_crashes` | 缺文件 / 未知 --format 非零退出且不崩 | 拒绝原因的话术从 [FAIL] ... 换成另一句 | 留 |
| `test_truncated_to_the_first_half_is_rejected` | 截一半的 PMX 被拒 | 同一个拒绝换一种 printf 格式 | 留 |

删：文本格式那条（钉 [OK] inspect / '全ての親' / rigid_body[0] 这些 stdout 拼法）、六条坏输入收成一条、
fixtures/manifest.json 与 inspect 计数互校（清单里抄了一份计数 = 一处事实两个来源）。

### `test_04_crt_app_local`（6 → 5）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_source_dir_exists_and_the_version_rule_holds` | redist 源目录在、版本规则成立 | 版本比较从字符串改成 tuple | 留 |
| `test_every_vcruntime_name_appears_exactly_once` | 每个 vcruntime 名字在包里只出现一次 | 遍历方式从 os.walk 改成 glob | 留 |
| `test_the_newer_copy_is_the_one_that_survived` | 活下来的是工具集那份 | 先拷再比与先比再拷互换 | 留 |
| `test_duplicating_one_copy_turns_the_judge_red` | 副本里再放一份同名 dll 时判定红 | （产品级反证：改盘上字节） | 留 |
| `test_the_manifest_records_provenance_version_and_sha256` | 清单里每个文件有摘要、source 是相对形式 | 摘要长度从 64 改成 base32 | 留 |

删：deploy_crt.py --self-test 那条（工具自证）、版本规则里 label.upper() 的拼法那半句、清单里那句
assertEqual(entry["size"], entry["size"])（空判）。

### `test_05_profile`（26 → 15）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_exe_relative_profiles_dir_is_the_default_source` | 默认来源是 exe 旁边的 profiles/ | 查找从「先试环境再试 exe」改成候选表（顺序不变） | 留 |
| `test_env_profiles_dir_is_checked_before_the_executable_directory` | 环境给的目录压过 exe 旁边那个 | 优先级实现从 if 链改成候选表 | 留 |
| `test_unknown_name_is_refused_by_name_not_replaced_by_the_builtin_default` | 名字解析不到时具名拒、不回落 | 拒绝的措辞换一句（名字仍在） | 留 |
| `test_missing_field_is_an_error` | 缺字段是错误、点名那个字段 | 校验从逐字段改成遍历 schema 表 | 留 |
| `test_unknown_field_warns_but_still_runs` | 多一个字段仍然跑 | 警告改成 debug 行 | 留 |
| `test_the_previous_profile_version_is_refused_by_name` | 旧版本 profile 被具名拒 | 版本的读法从字符串比较改成结构比较 | 留 |
| `test_the_override_reaches_the_probe_and_is_recorded_as_an_override` | --preroll 进了世界、且记成 override | profile 那一块多一格（加一格不红） | 留 |
| `test_the_override_value_really_moves_the_bodies` | 覆盖值真的改变了最后一帧 | 预滚的混合曲线换一种同样正确的插值写法（值不变） | 留 |
| `test_allowed_counts_change_the_step_count_and_dt` | steps = frames×N、dt = 1/(30N) | dt 从 double 改成 float 计算 | 留 |
| `test_substeps_really_change_the_result` | substeps 改变结果 | 步进循环从 for 改成 while | 留 |
| `test_gravity_reaches_the_world` | 重力进了世界 | 重力从配置读到 setGravity 的路径重排 | 留 |
| `test_solver_iterations_reach_the_solver` | 迭代数到了求解器 | 同上 | 留 |
| `test_erp_reaches_the_solver` | erp 到了求解器 | 同上 | 留 |
| `test_additional_damping_reaches_apply_damping` | 附加阻尼真的被应用 | 阻尼循环从「每步一次」改成「每子步一次」且步长同步除以 N（值等价） | 留 |
| `test_sleeping_fields_reach_the_body` | 三个 sleeping 字段到了刚体 | 同上 | 留 |

删：字段清单 + 数值那两条（手抄的第二个来源）、notes 散文那条、--profile <路径> 那条、坏引用三条收成一条、
坏 schema / 越界值 / preroll 子字段必填 / 负 preroll / preroll 读数（钉 preroll: blend_steps=20 hold_steps=200 这句与键集合）。

### `test_109_the_cost_stops_growing_with_the_project_size`（3 → 2）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_readings_come_from_one_real_run_on_the_real_fixtures` | 三个规模臂来自一次真跑，编辑那一段的记账在 | 阶段的记账从 map 换成 vector<pair> | 留 |
| `test_the_phases_that_used_to_grow_do_not_move_on_an_ordinary_command` | 普通命令不再重算与工程大小有关的阶段 | 那几个阶段的计算挪进一个 helper（调用次数仍是 0） | 留 |

删：拿手写的前一版读数喂判定函数、要求它红那条（改的是判定函数的输入）。

### `test_111_one_world_machinery_two_policies`（13 → 12）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_a_backwards_scrub_rebuilds_the_world_from_the_start_frame` | 向后拖回时世界从起点重建 | 重建理由的措辞换一遍（rewinds 与 digest 那几格不变） | 留 |
| `test_the_rebuilt_frame_is_the_same_frame_as_a_direct_scrub` | 重建那一帧 == 直接拖过去那一帧 | 增量重算的路径改成从检查点起 | 留 |
| `test_the_realtime_path_does_not_rebuild_when_the_scrub_goes_backwards` | real-time 那条路不重建 | 同上 | 留 |
| `test_weakening_this_one_judgment_is_red_and_names_what_it_judged`（frame-rewound） | 把这一个判定削弱时判据能看见 | （产品级反证：$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT） | 留 |
| `test_a_changed_world_input_rebuilds_the_world_while_the_frame_number_stands_still` | 世界输入变了、帧号没变时也重建 | 输入的水位比较从严格大于改成版本号 | 留 |
| `test_the_injection_takes_effect_from_the_frame_it_names` | 注入从点名那一帧起生效 | 注入的实现换一处 | 留 |
| `test_the_injection_with_a_none_mode_moves_nothing` | mode=none 时注入不动任何东西（控制组） | 同上 | 留 |
| `test_weakening_this_one_judgment_is_red_and_names_what_it_judged`（world-inputs-changed） | 同上 | 同上 | 留 |
| `test_the_edit_is_visible_on_every_arm` | 那次编辑在三臂上都看得见 | 编辑的应用从「三处分别写」改成「一处分发」 | 留 |
| `test_the_two_previews_are_two_worlds_from_the_first_frame` | 两个预览从第一帧起就是两套世界 | 预滚的实现换一种等价写法 | 留 |
| `test_the_realtime_world_is_reseeded_on_the_frame_it_stands_on` | 在同一帧上续走时 real-time 世界重新播种 | 播种时机从「续走前」改成「进入续走时」 | 留 |
| `test_weakening_this_one_judgment_is_red_and_names_what_it_judged`（same-frame-rerun） | 同上 | 同上 | 留 |

删：「孪生臂不是同一个世界」（与两预览可分那条同族）。continue_probe 那一族仍留在这份文件里，因为
`tests/test_141_a_run_keeps_no_window.py` 从这里导入它。

### `test_119_nothing_replays_unless_named_in_real_time`（6 → 3）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_premise_is_the_two_declared_copies_and_commands_that_really_edited` | 两个预览各自是声明的那一份、每条命令真的改了东西 | 前置检查的措辞换一遍（格子仍在） | 留 |
| `test_the_real_time_arm_reports_the_same_product_as_the_all_export_run` | 两个预览交出同一批 product 字节 | 产品的记账多写一格 | 留 |
| `test_the_two_arms_really_are_two_worlds` | 两臂确实上传了不同的批次（控制组） | 同上 | 留 |

删：三条把内存里的读数换布局再要求红（digest 写 0 / 两臂 product 拼一起 / 批次 sha 抄另一臂）。

### `test_134_the_port_declares_what_this_host_serves`（18 → 11）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_front_end_without_an_interface_layer_reports_one_table` | 没有界面层的前端只报一张表 | 表的序列化从手写 JSON 改成通用 writer | 留 |
| `test_the_front_end_with_an_interface_layer_reports_both` | 有界面层的前端报两张 | 同上 | 留 |
| `test_the_shared_half_is_the_same_one_in_both_exits` | 两半共享的那几条在两个前端一致 | 算子注册顺序换一遍 | 留 |
| `test_the_second_table_says_which_block_every_request_of_that_layer_answers_with` | 界面层每条请求都带 block | 同上 | 留 |
| `test_the_two_halves_are_disjoint_and_their_union_is_the_host_s_table` | 两半互斥、并集是这 host 的表 | 产品**加**一条新请求（表由产品自己声明、两向对账） | 留 |
| `test_the_block_vocabulary_is_the_same_in_both_exits` | 块词表在两个前端一致 | 同上 | 留 |
| `test_each_interface_request_carries_a_block_from_that_vocabulary` | 每条请求的 block 在词表里 | 同上 | 留 |
| `test_the_status_names_exactly_what_the_two_tables_declare` | status 与两张表一致 | 同上 | 留 |
| `test_each_of_them_answers_with_its_own_block` | 每条请求答复时带自己那一块 | 块的内容从 map 换成结构体 | 留 |
| `test_the_blocks_are_real_readings_not_an_empty_object` | 块不是空对象 | 同上 | 留 |
| `test_an_ordinary_answer_on_this_host_carries_none_of_the_three_blocks` | 普通答案里不带这三块 | 普通答案多一格别的读数 | 留 |

删：七条把答案复制一份换形状再要求红（清空第二张表 / 冒充别人的 block / 删一行 / fields 指空 / 往普通答案贴 window 块）。
另把「两张表的并集 == 手抄的两份常量」改成「互斥 + 产品自己声明的那几条在场」。

### `test_143_the_operator_api_is_a_leaf`（13 → 4）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_01_the_leaf_links_only_core` | 算子 API 那个库只链 core | ninja 里那条 build 行的依赖顺序换一遍 | 留 |
| `test_02_the_leaf_build_graph_holds_no_implementation_directory` | 它的编译图不伸进实现目录 | 读图从 -t inputs 换成解析 build 行（同一批事实） | 留 |
| `test_03_the_leaf_holds_the_registry_and_nothing_else` | 这个库里只有 registry.cpp 那一个 TU | 同上 | 留 |
| `test_01_every_implementation_library_links_the_leaf` | 每个实现库都链它（清单两向，多一个没人写下的库即红） | 产品加一个新库时按纪律把它写进表 | 留 |

删：两条把链路表 / 输入表加一格再要求红；NoWholeArchiveRemainsTest 整份（"那条选项没再出现" = 旧物已删）。

### `test_144_the_cursor_parks_on_the_old_frame_or_the_named_one`（11 → 2）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_two_legal_places_really_are_two_places_this_time` | 两个合法落点这次真的是两处（判据不空转） | 探针脚本的调用顺序换掉（只要求两处不同） | 留 |
| `test_the_cursor_parks_on_the_old_frame_or_the_one_the_answer_named` | 设帧之后游标落在其中一处 | 游标的落点从 state 那一格换成一个等价的新格（判据按新格读） | 留 |

删：五条判判定函数自己的分支、两条拿手写 [STEP] 文本喂解析器、一条只判探针退出码、一条拿本次读数另造落点。

### `test_151_the_render_core_is_the_only_way_to_draw`（8 → 4）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_reading_covers_the_tree` | 读数覆盖整棵树、不空转 | build.ninja 的行序与缩进换一遍 | 留 |
| `test_the_way_to_draw_is_compiled_into_exactly_one_target` | 画法只被一个目标编译 | ninja 的变量引用改成转义形式（图一样） | 留 |
| `test_only_one_target_links_the_drawing_toolkit` | 只有一个目标链 Qt6Gui | 工具集的绝对路径 vs 相对名（按 basename 判） | 留 |
| `test_only_the_drawing_target_compiles_against_its_header` | 只有那个目标读这个头 | 头的依赖记录从 .ninja_deps 换成另一种来源 | 留 |

删：三条把内存里的链路集合加边再要求红、一条判「空图要红」。

### `test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys`（4 → 4）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_A_a_drag_on_a_handle_writes_one_translation_key` | 拖手柄写进一个平移键 | 拖拽的像素到世界换算换一种等价矩阵写法 | 留 |
| `test_B_a_press_away_from_the_handles_writes_nothing` | 按在空处一个字节都不写 | 同上 | 留 |
| `test_C_g_and_r_start_a_modal_drag_that_writes_on_confirm` | G / R 起模态拖拽、确认落笔 | 模态的状态机从 enum 改成类层次 | 留 |
| `test_D_escape_cancels_the_modal_drag` | Esc 之后摘要停在之前那一份 | 同上 | 留 |

只删了 Esc 那条里「最后那条键跑的命令叫 pointer_cancel」这半句（内部命令名）。

### `test_161_the_menu_turns_the_display_switches`（6 → 3）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_three_rows_are_there_and_they_land_on_the_display_operator` | 三行菜单在、都落到 display 那条算子 | 菜单行的文案与次序换一遍（落点不变） | 留 |
| `test_every_click_turns_around_its_own_switch_and_leaves_the_others_alone` | 点一行只翻它自己那个开关 | 三个 bool 改成一个 bitset（读数三格不变） | 留 |
| `test_the_check_marks_follow_the_session` | 勾选态跟着会话走 | 同上 | 留 |

删：三条把坏读数喂判定函数（没翻 / 翻了别的 / 勾选态不跟）。

### `test_27_collect_semantics`（20 → 10）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_switch_values_are_copied_verbatim` | 配置里的开关原样进 provenance | 写盘的字段顺序换一遍 | 留 |
| `test_partial_switches_fill_the_rest_with_null` | 只给一半时其余是 null | 同上 | 留 |
| `test_a_real_v1_file_reads_without_error_and_as_unknown` | 真的 /1 文件读成 unknown、不崩 | 读侧从 if/elif 改成表 | 留 |
| `test_a_v2_output_reads_as_declared_not_unknown` | /2 的答案读成声明的值 | 同上 | 留 |
| `test_model_and_motion_hashes_are_the_real_files_hashes` | 两个摘要就是盘上那两个文件的 | 摘要从流式改成一次读进 | 留 |
| `test_a_missing_input_file_is_an_error_and_writes_nothing` | 缺输入时是错误且不写账 | 错误路径的文案换一句 | 留 |
| `test_collector_sha256_is_computed_by_the_collector_itself` | collector 的摘要由它自己算 | 摘要来源改成 argv[0] 的同一次读 | 留 |
| `test_physics_reset_is_a_boolean_never_null` | physics_reset 是布尔、不是 null | 记账从 dict.update 改成逐个赋值 | 留 |
| `test_incomplete_pins_are_not_dropped_from_the_ledger` | 不完整的 pin 不从账上掉 | 合并逻辑从两趟改成一趟 | 留 |
| `test_the_gate_does_not_judge_v1_history` | gate 不拿 /1 的历史开刀 | 同上 | 留 |

删：四条改采集器源码再跑的反证、默认跑 switches 全 null、默认跑不许出现 vertex 键、十二份历史 /1 的名册、
v2 缺 switches（与 v2 声明同族）、gate 列出它看过的字段与文件。

### `test_33_write_back`（22 → 15）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_replacing_a_key_matches_the_cli_product_byte_for_byte` | 替换一条键：两条路同一批字节 | 归档从逐字段写改成打包结构（同一批字节） | 留 |
| `test_deleting_the_last_bone_keys_matches_the_cli_product_byte_for_byte` | 删掉最后一组键：同上 | 同上 | 留 |
| `test_a_no_op_edit_reports_exactly_that` | 同值编辑是 no-op、不写产物 | no-op 的判定提前一层 | 留 |
| `test_deleting_a_key_that_is_not_there_is_refused_by_name` | 删不存在的键被具名拒 | 拒绝的措辞换一句（帧号与算子名仍在） | 留 |
| `test_the_bypass_injection_is_still_caught` | 绕过唯一写回缝时产品自己发现 | （产品级反证：$MMDM_EDIT_BYPASS） | 留 |
| `test_the_source_file_on_disk_is_never_touched` | 输入文件被动过就红 | 读输入从 mmap 改成流（摘要不变） | 留 |
| `test_the_bone_really_moves_at_that_frame` | 那一帧的骨头真的动了 | 姿态摘要换成另一种哈希（只要动/不动能分开） | 留 |
| `test_the_frame_really_gets_evaluated_again` | 编辑之后帧缓存被作废 | 缓存从 map 换成 LRU（作废计数仍在） | 留 |
| `test_the_session_recomputes_the_range_and_names_the_stale_value_first` | 活区间重算、并把旧值先说一遍 | 旧值的措辞换一句（非空即可） | 留 |
| `test_the_second_producer_agrees_on_the_new_max_frame` | 第二个生产者对新最大帧意见一致 | inspect 那边的实现换一遍 | 留 |
| `test_scrubbing_to_the_new_last_frame_matches_the_file_round_trip` | 内存里的编辑 == 存盘再读回 | 载入路径从一次读改成两次读 | 留 |
| `test_the_dump_names_the_write_back_operators` | dump 自报那两个算子名 | dump 多一格 | 留 |
| `test_the_probe_refuses_data_path_ops` | 窗口 probe 拒收数据路的 op 并点名 gizmo_dump | 拒绝码仍是 2、措辞换一句 | 留 |
| `test_bad_op_grammar_is_refused` | 七种坏 op 语法都是 rc=2 | 语法解析从手写扫描改成 split | 留 |
| `test_a_drag_still_lands_through_the_same_seam` | 一次拖拽落进同一道缝 | 拖拽的位移换算换一种等价写法 | 留 |

删：源文件是 111 根骨那条、插入一条新键那条（与替/删同族）、"用交互入口"那句日志、GUI 与 CLI 的
world=(...) -> (...) 比文本、"加载记录与活区间都看得见"（recompute 那条已读那三格）、"只转不动的拖拽只写旋转"
（名不副实、与"一次拖拽落进同一道缝"重复）。

### `test_72_joint_limit_guard`（9 → 6）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_joint_frames_are_the_assets_rest_data` | 读数取的是骨架静置、宿主骨确实动了 | 静置的取法从世界矩阵改成局部矩阵再乘父链（值相同） | 留 |
| `test_the_posed_start_leaves_every_joint_box` | 摆好的起始把关节推出盒子（判据能看见） | 盒子的比较从逐轴改成向量 | 留 |
| `test_the_same_model_with_a_rest_start_stays_inside_its_boxes` | 静置起始不越界（控制臂） | 同上 | 留 |
| `test_the_real_asset_tail_leaves_its_boxes` | 真资产 + lamb-long 起始就出界 | 同上 | 留 |
| `test_the_real_asset_with_a_rest_start_stays_inside_its_boxes` | 真资产静置起始在盒子里 | 同上 | 留 |
| `test_the_unmeasurable_joints_are_exactly_the_mode2_ones` | 不可判的就是含 mode 2 的那些、样本数对得上 | 关节筛选从两趟改成一趟 | 留 |

删：样机盒子零宽那条、样机每个关节可判那条（夹具前提）、"把预滚改成 0,0 仍然绿"（同一件坏事跑第二遍）。

### `test_73_mode2_angular_guard`（8 → 6）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_decomposition_inverts_the_transposed_composition` | 读侧那份欧拉分解与合成互逆 | 三角函数的调用换成 atan2 的另一种等价分支 | 留 |
| `test_the_start_transient_stays_inside_its_angle_boxes_with_the_preroll` | 暂态窗口里的越界样本在预算内 | 预滚的混合从线性改成同一条曲线的闭式（值相同） | 留 |
| `test_the_same_window_is_red_with_the_preroll_switched_off` | 预滚关掉后同一窗口不再越界（判据在量暂态） | 同上 | 留 |
| `test_the_steady_state_count_does_not_grow` | 稳态越界样本数没被预滚弄多 | 同上 | 留 |
| `test_the_same_model_with_a_rest_start_stays_inside_its_angle_boxes` | 静置起始在角盒预算内 | 同上 | 留 |
| `test_the_judged_joints_are_exactly_the_mode2_ones` | 被判的关节恰好是含 mode 2 的 | 同上 | 留 |

删：两奇异分支那条（上一條自己那份数学的第二组样本）；另删掉"真资产第一帧 ﾈｸﾀｲ１ 是 (20.153, -0.235, 1.539) 度"
（今天的实测值，产品改对一点就红）与两处钉死今天数字/名字的半句（35 个关节、最坏那条必在 ﾈｸﾀｲ 上）。

### `test_77_audit_text`（3 → 1）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_every_audit_body_closes_its_parentheses_and_its_sentence` | 审计正文被切时括号不成对 | 把正文换成另一句同样完整的话（括号仍成对） | 留 |

删：「最长的一条至少 700 字符」（700 是今天那条正文的长度：产品写短一点就红）、"切一刀要求判定函数红"（改判据输入）。

### `test_no_machine_local_paths_in_tests`（1 → 1）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_no_test_module_builds_a_path_out_of_a_machine_local_absolute_path` | 没有测试模块拿机器绝对路径拼路径 | 扫描从 AST 改成 tokenize | 留 |

### `test_run_all_blocks`（42 → 18）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_no_module_that_carries_a_half_is_filtered_out` | 字节闸门不漏掉真的带声明的模块 | 闸门从「找两个字面量」改成「编译正则」 | 留 |
| `test_a_declared_module_runs_one_process_per_block_with_its_own_pid` | 一个块一个进程、自己的 pid、自己的 [CASE] | 调度的实现从 Pool 换成 Process 列表 | 留 |
| `test_the_module_row_carries_the_block_count_and_no_elapsed` | 模块行带 blocks / cases | 模块行多一格别的读数 | 留 |
| `test_an_undeclared_module_is_still_exactly_one_process` | 不声明的模块仍是一个块 | 同上 | 留 |
| `test_a_declaration_that_starts_a_process_is_red_and_named` | 声明起进程是红并点名 | （被测入口在假仓库里真的起进程） | 留 |
| `test_a_declaration_that_only_reads_is_still_green` | 声明里读文件不是污染 | 读的实现换一遍 | 留 |
| `test_a_partition_that_leaves_a_case_out_is_red_and_names_that_case` | 分块不全即红、点名那条用例 | 校验的实现换一遍（名字仍在） | 留 |
| `test_a_case_in_two_blocks_is_red_and_names_both_blocks` | 分块重叠即红、点名两个块 | 同上 | 留 |
| `test_the_block_count_is_fixed_by_the_declaration_and_does_not_follow_jobs` | 块数由声明定、不跟 -j | 同上 | 留 |
| `test_peak_concurrency_stays_below_jobs_because_blocks_share_one_pool` | 同时跑的块不超过 -j | 计数从文件锁换成计数目录 | 留 |
| `test_a_block_runs_only_its_own_cases` | 一个块只跑自己的用例 | 同上 | 留 |
| `test_a_crash_destroys_only_its_own_block_and_names_every_case_in_it` | 一个块崩了只毁自己 | 同上 | 留 |
| `test_a_stall_kills_only_the_block_that_hung` | 一个块卡死只杀自己 | 同上 | 留 |
| `test_two_blocks_whose_windows_sum_within_the_budget_are_green_and_the_count_is_the_sum` | 预算按块相加、和在内即绿 | 预算表的读法换一遍 | 留 |
| `test_two_blocks_whose_windows_sum_over_the_budget_void_the_whole_module` | 相加超预算即作废该模块 | 同上 | 留 |
| `test_a_partition_that_drifts_between_the_parent_and_the_worker_is_red_and_named` | 父子对同一份声明的意见不一致即红 | 比对的实现换一遍 | 留 |
| `test_a_worker_that_really_runs_another_blocks_cases_is_named_case_by_case` | 一个块跑了别人的用例、逐条点名 | 同上 | 留 |
| `test_members_written_in_the_other_order_are_still_green` | 成员书写次序不是契约 | 声明换成 set 再排 | 留 |

删：两条「闸门只读字节」（猴子补丁数 ast.parse / tokenize 的调用次数）、"runner 里不许有 BLOCKS_BY_MODULE 这张表"
（读 runner 源码、改一个常量名就红）、分块校验九条规则里的六条、"声明写了文件"那条（与起进程同族）、
"-j1 与 -jN 归一化后等价"（与 stall 模块的控制臂重复）、父子对账两条、块次序两条。

### `test_run_all_perf`（10 → 8）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_target_is_a_named_constant_and_both_arms_echo_the_effective_value` | 每档有目标、两种臂都把生效值说出来 | 目标表的取值从 dict 换成函数 | 留 |
| `test_a_broken_override_falls_back_to_the_declaration_instead_of_breaking_the_run` | 坏覆盖回落、不崩 | 解析从 float() 改成 try/except 包一层 | 留 |
| `test_the_block_gets_one_row_and_stdout_only_reports_the_count` | 一块一行、格子在、jsonl 与文本同一批 | 行的写出从一处 printf 改成两处等价 | 留 |
| `test_the_very_same_blocks_below_the_target_produce_no_row_at_all` | 目标之下不产出那一行 | 同上 | 留 |
| `test_a_perf_row_is_a_hint_and_touches_no_verdict` | perf 行不影响判定 | 同上 | 留 |
| `test_two_blocks_two_rows_and_a_count_of_two` | 每块一行（不是每模块一行） | 同上 | 留 |
| `test_the_floor_divides_the_work_by_the_jobs_the_run_really_used` | floor = work / 实际用到的 jobs | 计时从 perf_counter 换成 monotonic | 留 |
| `test_two_loads_of_the_same_cases_reach_the_same_conclusion` | 负载不改变结论 | 归一化的实现换一遍 | 留 |

删：「两种 INFO 变体都带同一条记录」（与一块一行同族）、"没有块超目标时只剩 work 行"（与"目标之下不产出"重复）、
以及两处"行的先后次序"断言（[MODULE] / [BLOCK] 必须在 [PERF] 之前）。

### `test_run_all_stall`（3 → 3）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_timer_resets_only_when_a_new_block_starts` | 只有新块开始才重置计时 | 计时的实现从 monotonic 换成 perf_counter | 留 |
| `test_the_bound_is_a_flat_constant_with_an_override_knob` | 界是常数 + 环境覆盖、坏覆盖回落 | 常数的读法换一遍 | 留 |
| `test_a_normal_split_run_never_trips_it` | 健康的分块跑不被误杀 | 同上 | 留 |

### `test_sha256_guard_runs_in_self_test`（8 → 8）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_the_guard_runs_on_this_tree_and_reports_what_it_scanned` | 这棵树上守卫绿、扫描面不空 | 守卫的扫描从 os.walk 改成 glob | 留 |
| `test_the_copy_holds_exactly_the_registered_files` | 副本里恰好是登记的文件 | 同上 | 留 |
| `test_a_second_bare_implementation_is_red_and_names_file_and_line` | 新的裸实现被点名 file:line | （产品级反证：副本里加一份裸实现） | 留 |
| `test_an_exemption_file_with_one_more_than_registered_is_red` | 豁免数偏多即红 | （产品级反证：副本改 bytes） | 留 |
| `test_an_exemption_file_with_one_fewer_than_registered_is_red` | 豁免数偏少即红（两向） | 同上 | 留 |
| `test_removing_the_one_python_implementation_is_red_and_names_it` | 唯一的实现被抽掉即红 | （产品级反证） | 留 |
| `test_an_empty_tree_is_red_because_that_surface_is_gone` | 空树不绿（不空转） | （产品级反证） | 留 |
| `test_an_exemption_whose_file_is_gone_is_red` | 豁免项的文件没了即红 | （产品级反证） | 留 |

删：assertNotIn("cxx", out) 那半句（拿输出的拼法当判据）。

### `test_tools_mise_clean`（25 → 22）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_every_fake_repo_a_builder_builds_is_import_complete` | 假仓库是 import 完整的 | 仓库构造从 dict 改成 builder | 留 |
| `test_the_default_is_a_plan_and_nothing_is_deleted` | 默认只出计划 | 计划行的排版换一遍 | 留 |
| `test_apply_deletes_the_scene_and_keeps_every_whitelisted_path` | --apply 删现场、留白名单 | 删除从 shutil 改成 os.remove 递归 | 留 |
| `test_a_look_alike_build_tree_under_a_scene_dir_goes_whole` | 长得像 build 的目录整个带走 | 判定的实现换一遍 | 留 |
| `test_a_tree_without_dsh_or_build_is_green` | 空树绿 | 同上 | 留 |
| `test_an_unknown_argument_is_refused_by_name` | 未知参数被拒 | 参数解析从手写改成 argparse | 留 |
| `test_keep_protects_a_path_the_table_would_delete` | --keep 保住表上要删的 | 匹配从字符串改成 pathlib | 留 |
| `test_purge_deletes_a_whitelisted_path` | --purge 删白名单 | 同上 | 留 |
| `test_purge_that_matches_nothing_is_refused_and_deletes_nothing` | --purge 无匹配即拒且不删 | 同上 | 留 |
| `test_a_path_that_is_both_keep_and_purge_is_refused` | 既 keep 又 purge 被拒 | 同上 | 留 |
| `test_a_live_whole_run_refuses_and_touches_nothing` | 活着的整跑在跑时拒 | 锁的实现从文件改成目录 | 留 |
| `test_a_stale_lock_does_not_block_the_cleanup` | 陈旧锁不挡清理 | 同上 | 留 |
| `test_a_read_only_scene_file_is_still_deleted` | 只读文件仍被删 | 同上 | 留 |
| `test_an_in_repo_build_dir_is_cleaned_alongside_build` | 仓库内 build 目录一起清 | 同上 | 留 |
| `test_an_out_of_repo_build_dir_is_reported_and_left_alone` | 仓库外 build 目录只报不动 | 同上 | 留 |
| `test_every_resource_dsh_root_knows_is_on_the_whitelist_with_a_reason` | .dsh 资源白名单与 dsh_root.SUBS 两向 | 表的写法换一遍 | 留 |
| `test_mise_run_clean_runs_the_entry_point` | mise 真的走到入口 | 入口的参数传递换一遍 | 留 |
| `test_the_plan_names_this_trees_orphan_and_apply_collects_it` | 本树的孤儿窗口被点名并收掉 | 扫窗口的实现换一遍 | 留 |
| `test_a_copy_without_the_collection_leaves_the_orphan_and_the_verdict_says_who_survived` | 少了那一步时孤儿留着、判定说出来 | （产品级反证：副本里删掉那一步） | 留 |
| `test_a_window_with_a_live_parent_is_left_alone` | 有活父进程的窗口不动 | 判定的实现换一遍 | 留 |
| `test_the_same_shaped_window_of_another_tree_is_left_alone` | 别的树的同形窗口不动 | 同上 | 留 |
| `test_a_named_port_or_a_project_file_is_left_alone` | 具名端口 / 带项目文件的窗口不动 | 同上 | 留 |

删：「--purge 指到白名单目录里面」（与 --purge 删白名单同族）、"每张白名单表每条都带理由"（与两向对账同族）、
"重建要用的四份 build 状态在表上"（拿今天这份表当判据：换成按后缀保白就红）。

### `test_tools_mise_test`（34 → 23）

| 用例 | 事实 | 一次合法改动仍绿 | 判 |
|---|---|---|---|
| `test_build_failure_blocks_tests` | build 失败时一条用例都没跑 | 入口的实现从 shell 改成 python | 留 |
| `test_a_bad_python_prefix_blocks_the_build_and_the_tests` | 坏 Python 前缀挡住 | 同上 | 留 |
| `test_a_wrong_pin_series_blocks_the_tests` | pin 系列不对挡住 | 同上 | 留 |
| `test_successful_build_runs_the_tests` | 成功时跑了 | 同上 | 留 |
| `test_a_product_red_from_the_runner_is_still_the_entrys_tests_failed` | runner 的产品红映射成 3 | 码表从 dict 换成常量链 | 留 |
| `test_the_runner_no_verdict_code_gets_the_entrys_own_code` | 没有判定映射成 7 | 同上 | 留 |
| `test_the_tier_switch_reaches_the_runner_and_not_the_build` | --tier 到 runner 不到 build | 参数分类从列表改成谓词 | 留 |
| `test_a_build_argument_is_refused_by_name_and_names_the_build_command` | build 参数被具名拒且什么都不建 | 拒绝的措辞换一句 | 留 |
| `test_an_unknown_argument_is_refused_by_name` | 未知参数被拒 | 同上 | 留 |
| `test_a_runner_flag_without_its_value_is_refused_by_name` | 缺值的 flag 被拒 | 同上 | 留 |
| `test_an_unknown_tier_is_refused_before_anything_is_built` | 未知档位在 build 之前被拒 | 同上 | 留 |
| `test_the_default_pattern_is_refused_before_anything_is_built` | 写出默认 pattern 被拒（三种写法） | 同上 | 留 |
| `test_a_narrower_pattern_is_let_through_to_the_runner` | 收窄的 pattern 原样到达（带/不带 .py） | 同上 | 留 |
| `test_no_argument_is_still_build_then_the_fast_tier` | 无参数先 build 再快档 | 同上 | 留 |
| `test_help_through_mise_builds_and_runs_nothing` | --help 不 build 不跑（三种写法） | 同上 | 留 |
| `test_the_fast_tier_builds_the_dev_variant_and_not_the_portable_one` | 快档建开发版、不建便携版 | 任务组合从 make 改成依赖图 | 留 |
| `test_the_full_tier_builds_the_dev_variant_then_the_portable_one` | 全量档先开发版再便携版 | 同上 | 留 |
| `test_the_self_test_tier_configures_once_and_never_builds_the_portable_one` | 自检档只 configure 一次、不建便携版 | 同上 | 留 |
| `test_no_build_runs_no_configure_at_all_but_the_tests_still_run` | --no-build 不 configure 而用例照跑 | 同上 | 留 |
| `test_no_build_and_allow_stale_binary_are_orthogonal` | --no-build 不吃 --allow-stale-binary | 同上 | 留 |
| `test_mmdm_reaches_the_runner_untouched` | --mmdm 的 exe 原样到达 | 同上 | 留 |
| `test_no_build_still_refuses_a_stale_binary_with_rc_2_and_names_the_newest_source` | --no-build 不吃 stale 守卫 | 守卫的实现换一遍（码与点名不变） | 留 |
| `test_the_same_task_runs_the_tests_when_the_exe_is_fresh` | 新 exe 照跑（控制臂） | 同上 | 留 |

删：「两个码表不许漂移」（读 mise-tasks/test.py 的源码三行 + 一句 markdown）、"rc=-1 也是失败"、"jobs 也到 runner"、
build 参数另两种写法、匹配不到的 pattern 仍放行、runner 参数穿过整条链、全量档测开发版 exe、--no-build 也不建便携版、
--mmdm 蕴含 --no-build 那半句。

## 三、注入表（坏法 → 红了谁 → 判什么 / 期望 / 实际）

坏法只落在**副本**上（`.dsh/inj/`），每次跑完从副本还原并核 md5；`git checkout --` 一次也没用。窗口面那几次
多一步：`test_111` / `test_33` / `test_160` 自己会把注入开关从环境里清掉（那是它们保持控制臂干净的做法），
所以副本上先把模块自己那行 `env.pop(...)` 去掉（产品仍带开关跑），跑完从副本还原。

| # | 坏法落在哪 | 红了哪些模块 / 用例 | 判什么 / 期望 / 实际 |
|---|---|---|---|
| J1 | 产品自己的 `$MMDM_PHYSICS_NO_POSE_SEED=1`（世界里不读姿态通道） | `test_72` `test_the_real_asset_tail_leaves_its_boxes`；`test_73` `test_the_start_transient_stays_inside_its_angle_boxes_with_the_preroll` | 判「真资产起始姿态被折进越界记账」/ 期望最坏 ≤1.0 单位 / 实际 `14.017589849089829 not less than 1.0 … joint '右腰ベルト６' (modes (0, 1)), frame 0 … out of range by 14.018 units`；判「暂态窗口 0..8 的越界样本」/ 期望 0 条超预算 / 实际 `90 samples out of range (allowance 15.0 degrees)`。`.dsh/inj/i3.log` |
| J2 | `MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT=frame-rewound`（+ 副本里去掉 pop） | `test_111` `test_a_backwards_scrub_rebuilds_the_world_from_the_start_frame`、`test_the_rebuilt_frame_is_the_same_frame_as_a_direct_scrub` | 判「重建理由写的是 frame-rewound」/ 期望理由 == frame-rewound / 实际 diff `+ frame-rewound`；判「重建那一帧 == 直接拖过去」/ 实际 digest `309217421f66…` 不同。`.dsh/inj/i5b.log` |
| J3 | `MMDM_EDIT_BYPASS=direct-write`（+ 副本里去掉 pop） | `test_33` 8 条（替/删两条字节相同、no-op、round-trip、拖拽落缝、dump 自报算子…） | 判「写回必须走唯一那处缝」/ 期望算子 `motion_set_key` 是写的那一个 / 实际 `the edit data CHANGED after the write-back, and someone bypassed the only write-back seam to do it ($MMDM_EDIT_BYPASS=direct-write)`。`.dsh/inj/i6b.log` |
| J4 | `MMDM_GIZMO_HIT_NEAREST=1`（+ 副本里去掉 pop） | `test_160` `test_A_a_drag_on_a_handle_writes_one_translation_key`、`test_B_a_press_away_from_the_handles_writes_nothing` | 判「按在空处一个字节都不写」/ 期望探针那一串全绿 / 实际 `gui window probe: one of the ones named above did not hold (rc=2)`。`.dsh/inj/i4b.log` |
| J5 | 副本 `build.ninja`（`.dsh/inj/graph/` + `MMDM_BUILD`）：给算子 API 那个库的 `\|\|` 链加一条 `src\eval\mmdm_eval.lib` | `test_143` `test_01_the_leaf_links_only_core` | 判「这个库只许链 core」/ 期望 deps == [mmdm_core.lib] / 实际 `the operator API library links ['src\eval\mmdm_eval.lib']; the only library it may link is src\core\mmdm_core.lib`。`.dsh/inj/i7f.log` |
| J6 | 同一份副本图里把 `render_core.cpp.obj` 的落点从 `mmdm_gui.dir` 改成 `mmdm_render.dir` | `test_151` `test_the_way_to_draw_is_compiled_into_exactly_one_target` | 判「画法只被一个目标编译」/ 期望 [mmdm_gui] / 实际 `src/gui/render_core.cpp is compiled by ['mmdm_render']; the one home of the way to draw is mmdm_gui alone`。`.dsh/inj/i7e.log` |
| J7 | 副本 `scripts/mmd_oracle_collect.py`：`_switches_from_config` 里插 `return dict.fromkeys(SWITCH_KEYS)` | `test_27` `test_switch_values_are_copied_verbatim`、`test_partial_switches_fill_the_rest_with_null`、`test_a_v2_output_reads_as_declared_not_unknown` | 判「配置里的开关原样进 provenance」/ 期望逐字相同 / 实际 `the switch values written in the configuration must appear verbatim in the provenance`。`.dsh/inj/i8.log` |
| J8 | 副本 `tests/test_77_audit_text.py` 末尾加一行 `INJECTED_MACHINE_PATH = os.path.join("C:\\Tools", "python.exe")` | `test_no_machine_local_paths_in_tests` `test_no_test_module_builds_a_path_out_of_a_machine_local_absolute_path` | 判「测试模块不许拿机器绝对路径拼路径」/ 期望问题表空 / 实际 `a test module may not build a path out of a machine-local absolute path … path 'C:\Tools'`。`.dsh/inj/i9.log` |
| J9 | 副本 `profiles/stable.json` 挪走（产品数据文件不在它该在的地方） | `test_05` `test_exe_relative_profiles_dir_is_the_default_source`（另 9 条因没有 profile 而 error） | 判「默认来源是 exe 旁边的 profiles/」/ 期望 origin == exe-relative-profiles / 实际落到 built-in（diff `+ exe-relative-profiles`）。`.dsh/inj/i11.log` |
| J10 | 副本 `tests/run_all_report.py`：perf 行里的 `row["cases"]` 换成常量 `0` | `test_run_all_perf` `test_the_block_gets_one_row_and_stdout_only_reports_the_count` | 判「perf 行的 cases 格是这块真的跑了几条」/ 期望 "1" / 实际 "0"（diff `+ 1`）。`.dsh/inj/i9perf.log` |
| J11 | 副本 `tests/run_all_collect.py`：`stall_timeout()` 直接 `return 1.0` | `test_run_all_stall` 整个模块 3 条 unknown，整跑 verdict = no-verdict | 判「健康的分块跑不被界误杀」/ 期望 16 块跑完、passed 16 / 实际 `this run produced no verdict … nothing here was judged`（1.0 s 的界把健康块也杀了）。`.dsh/inj/i9stall.log` |

**红名单（12 个模块，上表那 11 次注入）**：`test_05`、`test_27`、`test_33`、`test_72`、`test_73`、
`test_111`、`test_143`、`test_151`、`test_160`、`test_run_all_perf`、`test_run_all_stall`、
`test_no_machine_local_paths_in_tests`。

另外 4 个模块的红在**用例自己身上**（判据每次整跑都把被测入口弄坏一次、并断言它红；坏的是盘上那份假仓库 /
假入口，不是判据的输入）：

- `test_run_all_blocks`：`test_a_declaration_that_starts_a_process_is_red_and_named`、
  `test_a_partition_that_leaves_a_case_out_is_red_and_names_that_case`、`test_a_case_in_two_blocks_is_red_and_names_both_blocks`
  三条断言「坏声明让整跑没判定并点名」；
- `test_sha256_guard_runs_in_self_test`：四条在副本上弄坏字节并要求点名（第二条裸实现 / 豁免数两向 / 抽掉唯一实现 / 空树）；
- `test_tools_mise_clean`：`test_a_copy_without_the_collection_leaves_the_orphan_and_the_verdict_says_who_survived`
  删掉副本里的那一步、并要求判定说清谁活下来；
- `test_tools_mise_test`：`test_build_failure_blocks_tests` 与三条拒绝臂让假入口真的拒、并断言什么都没建。

### 交票 16 的（本票没有注入红的 8 个模块，逐条写理由）

- `test_03_inspect`：要红得让 PMX 读取器的计数或「坏字节被拒」出错——唯一的坏法是改 `src/io/` 再重建（约 3 分钟），
  而那棵树上的 `src/` 不归本票动。这一条最值得补：计数与独立解析器对账那条只有撞不红的风险。
- `test_04_crt_app_local`：要红得重做一次便携包（`mise run pack`，约 4 分钟）并把一份重复的 vcruntime 塞回去；
  本轮只跑了全量档窄跑（绿）。
- `test_77_audit_text`：要红得让产品的审计正文被切在括号不成对的位置——那是一处定长缓冲，改它要重建。
- `test_109_the_cost_stops_growing_with_the_project_size`：要红得让一条普通命令重新算一次 edit_digest（改
  `src/session/` 再重建，约 3 分钟）。
- `test_119_nothing_replays_unless_named_in_real_time`：要红得让 real-time 预览自己造一份 product（重建 + 两个窗口进程）。
- `test_134_the_port_declares_what_this_host_serves`：要红得让 `--api-json` 少报一条请求（重建 + 两个窗口进程）。
- `test_144_the_cursor_parks_on_the_old_frame_or_the_named_one`：要红得让窗口的游标停在第三处（重建 + 一个窗口进程）；
  产品这一路没有注入开关。
- `test_161_the_menu_turns_the_display_switches`：要红得让一次点击翻两个开关或勾选态不跟（重建 + 一个窗口进程）；
  产品这一路没有注入开关。

## 四、整份删的模块

无。24 个模块都还有留下的用例，所以 `tests/window_ledger.py` 的冷启预算与理由行、`tests/run_all_collect.py` 的
三张字典与模块第二行自声明、以及 import 它们的地方一处也没有动（删掉的用例只让窗口启动次数变少，而预算是上界）。

## 五、删了它就没人看着产品的行（点名 + 理由）

- `test_151` 少了「目标内部多出一条画法」这件事：链接集合判据只能看见目标之间，看不见一个目标里多了一条路。
- `test_77` 少了「刀落在一个恰好括号成对的位置上」这半：那时正文被切也看不出来。
- `test_03` 少了「文本格式的 inspect 还能读」：现在只剩 JSON 那一半有人看着。
- `test_73` 少了「真资产第一帧的角度是那一组数」：那一组数今天没有任何判据看着（它是实测值，本来也不该判）。
- `test_144` 少了「判定函数自己的五种分支」：只有那次真跑的结果有人看着。
- `test_119` 少了「real-time 预览真的不再为每条命令付重放的钱」这件事本身：留下的三条判的是两个预览交出同一批
  product 与两臂可分；代价那一格只打出来、没有判据（模块 docstring 里原本就登记着这件事）。
- `test_109` 少了「拿手写的旧读数证明判定函数会红」：它现在只在真读数上判。
- `test_143` 少了「那条链接选项没再出现」：今天没人为它站岗，也不该有。
- `test_27` 少了「十二条采集规则逐一被短路时都红」：那一族现在只剩 J7 那一次注入的现场记录。

## 六、自检档模块（本组 6 个）

`test_run_all_blocks` / `test_run_all_perf` / `test_run_all_stall` / `test_sha256_guard_runs_in_self_test` /
`test_tools_mise_clean` / `test_tools_mise_test`。五条结构判据一条没少、没减弱：

- 三档双向覆盖：`test_tools_mise_test` 的三档各一条仍在（快档只建开发版 / 全量档两样都建 / 自检档只 configure 一次）。
- 分块全且不重：`test_run_all_blocks` 的「漏一条」与「一条在两个块里」两条都在；而且这两个模块自己的
  `block_partition()` 与它们收集到的用例逐条对齐（18 = 18、23 = 23，用脚本核过，见下）。
- 判据不读源码：本票没有新添读数源码的判据，反而删掉了两条（runner 里的 BLOCKS_BY_MODULE 名册、mise-tasks/test.py
  的三行源码）。
- scratch 单落点：`test_tools_mise_clean` / `test_tools_mise_test` 的 `outside_tmp_dir` 两处没动，
  `test_scratch_files_have_one_root` 里对它们的登记也没动。
- 注册表两向：`WindowLedger` 那几张表的登记没有增删（没有模块被整份删掉），冷启预算只降不升。

对齐核查的原始输出（提交前跑的）：

`@
$ python - <<'EOF'
... block_partition() 的成员 vs unittest 收集到的用例 ...
test_run_all_blocks members: 18 collected: 18
  missing: []
  extra: []
test_tools_mise_test members: 23 collected: 23
  missing: []
  extra: []
EOF
`@

## 验收（自己跑的原始输出）

### 1. 快档整档（提交后、dirty=no）

`@
$ mise run test --tier fast --no-build -j 3
[INFO] tier=fast jobs=3 pattern=test_*.py elapsed=615.3s perf=2
[RESULT] passed 2109, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 253 cases (run them with: mise run test --tier full); self-test tier 410 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
[FILE] build/test-results/20261023T180017Z-fast-j3.txt
[FILE] build/test-results/20261023T180017Z-fast-j3.jsonl
#20261023T180017Z-fast-j3 fast <root>@2da01cd5 build/mmdm.exe (dirty=no, branch=pass5-d, exe-sha256=7ba09adfc09a42e1365681413ca315374d97b5c827c6dba0acabdff46976cdb1, cpus=14, stale=no)
counts: cases=2109 passed=2109 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
`@

head `2da01cd5` / dirty `no` / verdict `green` / collected `cases=2109 passed=2109`。

（这张票面本身是在同一次提交里被 amend 进去的，所以本提交的 sha 与读数里的 head 差一个：`git diff 2da01cd5 HEAD -- tests/` 为空，测试语料逐字节相同，读数对这份代码仍然成立。）

### 2. 全量档专属模块

`@
$ mise run test --tier full --pattern "test_04_crt_app_local.py"
[INFO] tier=pattern jobs=1 (asked for 8, there are only 1 blocks to hand out, in 1 modules) pattern=test_04_crt_app_local.py elapsed=32.0s perf=0
[RESULT] passed 5, failed 0, errored 0, skipped 0, unknown 0
[FILE] build/test-results/20261023T174039Z-pattern-j8.txt
counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
`@

### 3. 自检档（本组 6 个模块都动过）

`@
$ mise run test --tier self-test --no-build -j 3 --pattern "test_run_all_blocks.py|test_run_all_perf.py|test_run_all_stall.py|test_sha256_guard_runs_in_self_test.py|test_tools_mise_clean.py|test_tools_mise_test.py"
[INFO] tier=pattern jobs=3 pattern=... elapsed=128.9s perf=0
[RESULT] passed 82, failed 0, errored 0, skipped 0, unknown 0
[FILE] build/test-results/20261023T172036Z-pattern-j3.txt
counts: cases=82 passed=82 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
`@

### 4. 分块对齐（自检档结构判据）

`@
$ python - <<'EOF'
... block_partition() 的成员 vs unittest 收集到的用例 ...
test_run_all_blocks members: 18 collected: 18
  missing: []
  extra: []
test_tools_mise_test members: 23 collected: 23
  missing: []
  extra: []
EOF
`@
