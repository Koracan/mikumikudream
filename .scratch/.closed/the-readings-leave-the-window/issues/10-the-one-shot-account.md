# 10: 一次性验收账

**What to build:** 把这次迁移的账**数出来**（不是写出来）：迁移前后逐模块的**两个程序**的启动数、墙钟、两档（动到测试机器再加自检档）读数，并带**前提**（哪份二进制、当时有没有别的活）。这份账写进计划/票面**一处**。

**这是一次性的验收门**：不往仓库里加永久判据、不加新的预算表。

**账里还要有一格**：这一跑里**最大的一个块有多重**（票 02 之后全仓最贵的两笔已经不在，09 那句 stall-timeout 的锚要有个实测数字可依）。

**Blocked by:** 08, 09

**Status:** ready-for-review（一笔提交；等 lead 复核。仓库里没有新增判据、没有新增预算表：这张账只住在本文件与计划那三五行里）

- [x] 迁移前后逐模块的窗口程序启动数与命令行程序启动数**分别**列出（不许只给一个合计数）。
- [x] 墙钟与两档（+ 自检档）读数各一份，带前提。
- [x] 结论点名两件事：省下的窗口启动没有被新出现的命令行启动抵掉；留下的每一条都判窗口 / 活控件 / 像素，或被测对象就是那个程序。
- [x] 这份账进计划/票面一处；仓库里没有新增永久判据。

## 这笔账是什么、前提是什么

**要数的两件事**：那个窗口程序（`mmdm_gui.exe`）与那个命令行程序（`mmdm.exe`）各被启动了**多少次**，逐模块，迁移前后各一份。数的是**启动次数**，不是耗时、不是并发、不是"打开了什么"。

**数在哪条缝上**：`tests/run_all_worker.py` 里那个既有钩子 —— 换掉 `subprocess.Popen` 之后按**可执行文件名**认人（因此不依赖 PATH / 环境变量）。窗口那一份是既有的 `WindowColdStartCounter`，**口径一个字没改**；命令行那一份是同一份补丁里加的兄弟 `CliStartCounter`（同样形状，认 `mmdm.exe`），每模块两个数一起进读数 JSONL 的新一格 `cli_starts`。

**这份补丁是一次性的，没进提交**：`.dsh/ten/cli-starts.patch`（102 行，只碰 `tests/run_all_worker.py` 与 `tests/run_all_report.py`），两棵树用的是**同一份**补丁，跑完 `git checkout --` 退掉 —— 两棵树 `git status --porcelain` 都是**空**。

**前提**：

- 一台机器、14 核、`-j 8`（两边同一个 `-j`，都是 runner 的默认上限）；两趟测量期间没有别的档位在跑（`tests/test_tools_mise_clean.py` 的临时根是进程全局的，两棵树同时跑会互撞）。
- 「迁移前」那一侧 = 工作树 `mmdm-wt-read-10-base`（**detached** `a6d6b2bc`，本 feature 开工时的 main；它自己那套 `build/` 是这一趟现建的，`mise run build`）；「迁移后」那一侧 = `mmdm-wt-read-10`（branch `read/10`，base `ec2f9c12`）。
- 两趟测量读数都带 `dirty=yes`（树上就是那处临时补丁）。退掉补丁之后另跑的一趟干净快档（`20261017T123510Z-fast-j8`，`dirty=no`、**2822/0 green**、**476** 次窗口启动、318.8 s）说明**补丁没有改变窗口那一侧的数**：182 模块 / 476 次与带补丁那趟逐格相同。
- 窗口侧的两个总数与既有事实逐格相同：迁移前快档 **1478**、全量档 **1648**；迁移后 **476** / **634**。
- 全量档独有的那 **9** 个窗口模块（表里带 `+`）不在快档里，所以它们的数来自两边各一趟**窄跑** `--tier full --pattern "<那 8 个>"`；`test_69` 要包里的产物（先要便携构建），它的**命令行那一格没量**（表里写 `—`）。这 9 行**不进**快档合计。

## 读数的身份

| 侧 | 读数 | verdict | 模块 | 例 | 窗口启动 | 命令行启动 | 墙钟 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 迁移前（`a6d6b2bc`） | `mmdm-wt-read-10-base/build/test-results/20261017T122000Z-fast-j8.jsonl` | product-red（**1 条**：`test_26_saba_harness_recipe`，与本次改动无关，见末段） | 176 | 2805 | **1478** | **1912** | 310.5 s |
| 迁移后（`ec2f9c12` + `read/10` + 补丁） | `mmdm-wt-read-10/build/test-results/20261017T122915Z-fast-j8.jsonl` | **green** | 182 | 2822 | **476** | **2321** | 304.0 s |
| 迁移后（补丁退掉） | `mmdm-wt-read-10/build/test-results/20261017T123510Z-fast-j8.jsonl` | **green** | 182 | 2822 | **476** | —（没装计数器） | 318.8 s |
| 迁移前窄跑（只收全量档的那 8 个） | `mmdm-wt-read-10-base/build/test-results/20261017T123752Z-pattern-j8.jsonl` | **green** | 8 | 245 | 163 | 21 | 53.8 s |
| 迁移后窄跑（同 8 个） | `mmdm-wt-read-10/build/test-results/20261017T123626Z-pattern-j8.jsonl` | **green** | 8 | 245 | 157 | 27 | 53.8 s |

只借它两格的既有读数（不是这一趟的账）：迁移前全量 `20261016T195447Z-full-j8`（green，193 模块 / 3210 例 / **1648** 次窗口启动 / 813.7 s）、迁移后全量 `20261017T120002Z-full-j8`（green，199 模块 / 3237 例 / **634** 次 / 639.1 s）、迁移后自检档 `20261017T112859Z-self-test-j8`（387 例；迁移前那一侧 386 例）。

**自检档这一趟没重跑**：这一票落进仓库的只有本文件与计划里那三五行（`tests/` 一个字都不改 —— 那处补丁退掉了），所以没有"动了测试机器"那件事要加跑自检档。

## 逐模块：迁移前后的两个程序

四列 = 迁移前窗口 / 迁移前命令行 / 迁移后窗口 / 迁移后命令行。列出的行 = **窗口侧有名字的那些**（迁移前有窗口启动的 64 行：含 9 行"搬走之后归零"的、1 行已删除的 `test_90`）+ **只收全量档的那 9 行**（`+`）+ **新增的 7 行**（`(new)`）。表尾三行把整跑的账闭合。

| module | pre window | pre command line | post window | post command line |
| --- | ---: | ---: | ---: | ---: |
| test_102_command_phases | 1 | 1 | 1 | 1 |
| test_103_world_start_points | 13 | 0 | 3 | 10 |
| test_105_evidence_leaves_the_ordinary_answer | 1 | 1 | 1 | 1 |
| test_106_the_appearance_leaves_the_ordinary_answer | 1 | 0 | 1 | 0 |
| test_107_nothing_replays_unless_someone_names_it | 2 | 1 | 2 | 1 |
| test_110_first_press_shows_the_session | 1 | 0 | 1 | 0 |
| test_111_one_world_machinery_two_policies | 12 | 2 | 4 | 8 |
| test_112_the_mode_is_a_session_cell | 5 | 2 | 5 | 2 |
| test_113_the_viewport_entries_take_the_preview | 7 | 0 | 3 | 3 |
| test_114_the_world_keeps_running | 2 | 1 | 2 | 1 |
| test_115_menu_face | 1 | 0 | 1 | 0 |
| test_115_seed_transient | 4 | 0 | 2 | 2 |
| test_115_start_frame_hint | 3 | 0 | 3 | 0 |
| test_115_switching_and_resetting | 2 | 0 | 2 | 0 |
| test_116_edits_read_the_pose_before_physics | 7 | 0 | 2 | 5 |
| test_117_the_real_time_criteria_and_their_anchors | 3 | 0 | 3 | 0 |
| test_119_nothing_replays_unless_named_in_real_time | 2 | 0 | 2 | 0 |
| test_121_the_digest_operator | 3 | 0 | 2 | 1 |
| test_122_the_beat_clock_keeps_its_schedule | 1 | 0 | 1 | 0 |
| test_124_session_actions_are_operators | 2 | 25 | 2 | 0 |
| test_126_the_account_and_the_front_end_record | 2 | 1 | 2 | 1 |
| test_127_the_answer_says_it_refused | 4 | 3 | 4 | 1 |
| test_128_two_python_exports | 5 | 3 | 5 | 3 |
| test_129_one_name_two_paths | 4 | 10 | 4 | 10 |
| test_130_quit_with_save_prompt | 9 | 0 | 9 | 0 |
| test_131_the_old_face_is_deleted | 3 | 2 | 3 | 2 |
| test_132_typed_operator_parameters | 2 | 67 | 2 | 7 |
| test_134_the_port_declares_what_this_host_serves | 2 | 4 | 2 | 1 |
| test_135_the_windowless_host_edits | 1 | 4 | 1 | 2 |
| test_138_run_script_really_runs_on_a_windowless_host | 1 | 8 | 1 | 8 |
| test_13_gui_shell | 7 | 0 | 7 | 0 |
| test_14_viewport | 32 | 2 | 13 | 21 |
| test_15_timeline | 71 | 1 | 14 | 59 |
| test_16_selection | 79 | 1 | 32 | 48 |
| test_17_undo | 28 | 1 | 0 | 29 |
| test_18_keyframing_loop | 26 | 4 | 7 | 23 |
| test_19_ik_grab_key_space | 3 | 3 | 0 | 5 |
| test_20_project_file | 62 | 3 | 0 | 65 |
| test_28_gui_screenshot | 28 | 0 | 28 | 0 |
| test_29_silent_flags | 6 | 59 | 0 | 36 |
| test_33_write_back | 22 | 9 | 1 | 30 |
| test_34_session_camera | 17 | 6 | 1 | 22 |
| test_36_session_honesty | 11 | 0 | 2 | 9 |
| test_38_append_translation_key_space | 4 | 1 | 0 | 5 |
| test_40_ik_grab_gui | 23 | 5 | 0 | 28 |
| test_59_window_wiring | 26 | 1 | 25 | 2 |
| test_64_window_input_parity | 19 | 0 | 17 | 2 |
| test_67_help_is_visible | 15 | 0 | 15 | 0 |
| test_77_rewind_and_the_layer | 3 | 0 | 0 | 3 |
| test_77_step_inputs_one_source | 2 | 10 | 0 | 12 |
| test_77_world_advance | 2 | 12 | 2 | 0 |
| test_82_i18n_catalog | 19 | 0 | 19 | 0 |
| test_87_gui_entries | 532 | 12 | 107 | 8 |
| test_88_viewport_entries | 28 | 0 | 17 | 12 |
| test_89_session_source_group | 52 | 0 | 35 | 16 |
| test_90_help_matches_the_binary (gone) | 197 | 0 | 0 | 0 |
| test_91_console_and_executor | 31 | 0 | 31 | 0 |
| test_92_control_port | 4 | 0 | 4 | 0 |
| test_92_kill_and_the_control_class | 4 | 1 | 4 | 1 |
| test_92_limits_and_preferences | 7 | 1 | 7 | 1 |
| test_92_what_the_port_runs | 3 | 2 | 3 | 2 |
| test_92_window_follows_the_port | 4 | 2 | 4 | 2 |
| test_98_mcp_can_act | 4 | 8 | 4 | 8 |
| test_99_mcp_kill | 1 | 0 | 1 | 0 |
| test_60_file_actions + | 21 | 0 | 20 | 1 |
| test_61_outliner_and_properties + | 22 | 1 | 21 | 2 |
| test_62_viewport_timeline_binding + | 27 | 0 | 25 | 2 |
| test_63_export_baked_vmd + | 22 | 3 | 21 | 4 |
| test_65_physics_in_the_window + | 35 | 9 | 35 | 9 |
| test_66_viewport_navigation + | 26 | 0 | 26 | 0 |
| test_68_export_progress + | 6 | 3 | 6 | 3 |
| test_69_strings_point_at_real_things + | 7 | — | 1 | — |
| test_70_atomic_bake_products + | 4 | 5 | 3 | 6 |
| test_141_a_run_keeps_no_window (new) | 0 | 0 | 0 | 19 |
| test_141_the_command_line_declares_its_answers (new) | 0 | 0 | 0 | 91 |
| test_141_the_counter_proofs_are_arithmetic (new) | 0 | 0 | 0 | 0 |
| test_141_the_executor_and_the_stepper_are_named_once (new) | 0 | 0 | 0 | 0 |
| test_141_the_fixture_the_judgment_assumes (new) | 0 | 0 | 0 | 1 |
| test_141_the_flag_matrix_of_the_plain_commands (new) | 0 | 0 | 0 | 29 |
| test_141_the_sources_say_it (new) | 0 | 0 | 0 | 0 |
| **the 64 window-side rows above** | **1478** | **279** | **476** | **519** |
| **the other 119 modules (no window on either side)** | **0** | **1633** | **0** | **1802** |
| **whole fast run (176 -> 182 modules)** | **1478** | **1912** | **476** | **2321** |

## 墙钟与最重的那两个块（测量，不是判据）

**墙钟**（ADR-0043：它随负载走，写在这里只为说"这一跑有多长"，**不设上界、不当判据**）：

- 快档：迁移前 **310.5 s**（`20261017T122000Z-fast-j8`）、迁移后 **304.0 s**（`20261017T122915Z-fast-j8`）/ 同一棵树退掉补丁那趟 **318.8 s**（`20261017T123510Z-fast-j8`）。更早的两趟迁移后快档是 352.7 s（`20261017T101812Z-fast-j8`）与 321.5 s（`20261017T110153Z-fast-j8`）—— 同一个档位在负载不同时读到的差就是这个量级（`-j 8` 的并行度、机器当时还有谁在跑）。
- 全量档：迁移前 **813.7 s**（`20261016T195447Z-full-j8`）、迁移后 **639.1 s**（`20261017T120002Z-full-j8`，199 模块、3237 例、零红）。

**最重的两个块**（"这一跑里最大的一个块有多重"）：

- **快档最重**：迁移后 `test_02_vendor_verify` **105.2 s**（`20261017T101812Z`；同一模块在 `20261017T110153Z` 是 95.6 s、在我这两趟里是 72.0 s / 68.4 s，迁移前那趟它是 **60.1 s**）。这一个块在每一趟都是快档最重的那一个。
- **全量档最重**：`test_86_deterministic_relink` —— 迁移前 **416.7 s**、迁移后 **266.6 s**（同一趟里第二重是 `test_06_portable_package` 238.1 s）。
- **与 09 那处 stall 锚的关系**：`tests/run_all_collect.py` 那句锚写的是"一趟**绿的快档**里最重的那一个块是 119.6 s（`test_02_vendor_verify`）⇒ 360 s 是它的 3.0 倍"，并且把"同一个块另一趟 77.3 s"写进同一句当 ADR-0043 的现场。我这五趟快档读到的同一个块是 60.1 / 68.4 / 72.0 / 95.6 / 105.2 s —— 与那句锚**同向**（快档最重的块就是它、量级几十到一百秒出头）。**全量档那个 266.6 s 的块是 360 s 的 1.35 倍**：锚那句自己写明只看快档，所以它没被推翻；但"360 s 是 3.0 倍"这个余量只在**快档**成立，写在这里备查 —— 这一票不改那个数、也不为它立判据。

## 结论一：省下的窗口启动没有被新出现的命令行启动抵掉

用上面那张四列表算出来的三个数：

| | 迁移前 | 迁移后 | 差 |
| --- | ---: | ---: | ---: |
| 窗口程序 `mmdm_gui.exe` 的启动 | 1478 | 476 | **−1002**（剩 32%） |
| 命令行程序 `mmdm.exe` 的启动 | 1912 | 2321 | **+409**（+21%） |
| 两个程序合计 | 3390 | 2797 | **净 −593**（−17.5%） |

两句话：**窗口那一侧少了 1002 次启动，命令行那一侧多了 409 次 —— 省下的没有被抵掉**，两个程序加起来净少 **593** 次进程启动；平摊下来，每省下一次窗口启动只花了 **0.41** 次命令行启动。

**这 409 次是从哪儿长出来的**（表能直接读出来）：窗口侧那 64 行自己的命令行启动 279 → **519**（+240，典型的"同一个模块换启动器"：`test_15_timeline` 1→59、`test_16_selection` 1→48、`test_20_project_file` 3→65、`test_40_ik_grab_gui` 5→28、`test_33_write_back` 9→30、`test_34_session_camera` 6→22）；其余 119 行 1633 → **1802**（+169，其中 7 条**新增**的 `test_141_*` 占 **+140**，原有那些合计 +29）。

反向也看得到：窗口数**归零**的那 9 行（`test_17_undo` 28→0、`test_19_ik_grab_key_space` 3→0、`test_20_project_file` 62→0、`test_29_silent_flags` 6→0、`test_38_append_translation_key_space` 4→0、`test_40_ik_grab_gui` 23→0、`test_77_rewind_and_the_layer` 3→0、`test_77_step_inputs_one_source` 2→0、`test_90_help_matches_the_binary` 197→0，合计 328 次）正是预算表里消失的那 9 个键 —— 它们搬走以后在窗口侧不再有理由行。只收全量档的那 8 个模块（窄跑）里 `test_62` 27→25 / 0→2、`test_63` 22→21 / 3→4 也是同一件事的小样本。

## 结论二：留下的每一条都判窗口 / 活控件 / 像素 / 菜单 / 模态，或被测对象就是窗口那个程序

`tests/window_ledger.py` 的理由表今天是 **64 条 = `window-run` 63 条 + `packaged-artifact` 1 条**（预算表 64 键，与理由逐键对上；第三类 `interface-entry` 已被本次迁移证伪并整类删掉）。逐类抽样点名（不是把 64 条抄一遍）：

- **像素 / 截图**：`test_14_viewport`（`viewport_render` 真画一帧写 PNG、`rhi_probe` 问这台机器的后端、`--screenshot` 写窗口）、`test_28_gui_screenshot`（三份截图产物 + 几何与像素那一跑）、`test_110_first_press_shows_the_session`（四次快门 + 它们写出的 PNG，离屏壳按名字拒绝 ⇒ 没有图可比）。
- **活控件**：`test_16_selection`（`gizmo_probe` 真驱动视口自己的控件并与无头孪生比对、`gizmo_window` 真画）、`test_15_timeline`（探针的活面板行 + 真窗口跑）、`test_61_outliner_and_properties`（逐行活面板 + 截图）。
- **菜单 / 模态**：`test_115_menu_face`（probe 点菜单项，那张脸只有 probe 读得到）、`test_60_file_actions`（`[DIALOG]` 行按 op 序号读）、`test_130_quit_with_save_prompt`（真窗口里的模态 + 触发内建脚本的菜单行）、`test_67_help_is_visible`（那个程序印的帮助与菜单行）。
- **输入 / 实时**：`test_64_window_input_parity`（活窗口对鼠标键盘的处理）、`test_66_viewport_navigation`（鼠标键盘打进活视口 + 截图）、`test_110`/`test_114`/`test_117`/`test_122`（**真显示**的控制口——离屏壳按名字拒绝，这条读数只有真窗口给得出）。
- **被测对象就是窗口那个程序**：`test_13_gui_shell`（它的 `--smoke-test` 报表、版本与截图入口、python 脚本入口）、`test_87_gui_entries`（那个 exe 自己的入口面：12 条入口的参数表、可见性划分、内部入口是否仍可点名、帮助与声明表的对账）、`test_128_two_python_exports`、`test_127_the_answer_says_it_refused`（拒绝从进程码逃出来，进程码只能从它自己的入口读）。
- **包里产物**（唯一不属 `window-run` 的那一条）：`test_69_strings_point_at_real_things` —— 证据是**包里的东西**，不是一跑着的会话。

没有第三类去处：`WINDOWLESS_HOST_MODULES` 里那 7 份无窗口模块（`test_97`/`test_101`/`test_104`/`test_108`/`test_109`/`test_118`/`test_125`）与窗口侧那 64 条**逐键**合起来就是预算表，中间没有第三种去处（`host_distribution_problems()` 两向钉住）。

## 没做的 / 判不了的 / 撞上的

- **`test_69_strings_point_at_real_things` 的命令行启动数没量**：它的证据是包里的产物 ⇒ 要先把便携版构建出来（`mise run portable-build`，十几分钟），这一票的账不值这一趟。它的窗口数是 7 → 1（两趟全量读数的逐模块那一格）。
- **迁移前那一侧的全量档没有整跑**：它只有开工前那趟 `20261016T195447Z-full-j8`（1648 次窗口启动，与既有事实逐格相同）。为这笔账再付一趟十几分钟不划算；全量档的墙钟与最重块就用那一趟与迁移后那趟比。
- **迁移前那棵树撞到一条与本次改动无关的红**：`test_26_saba_harness_recipe`（部署的 `saba_dump.cpp` 与仓库里那份配方**逐字节不同**：recipe `19149fe8e1b7` / deployed `a6e5be834200`；修法是 `tools/verify_saba_harness.py --deploy`）。它数在窗口侧之外（`test_26` 一条窗口启动都没有），所以不影响这张表；**没去修**（那台机器共享的部署件，不属于本票，也和迁移无关）。两支树里只有 base 侧撞到它。
- **中途退掉的一趟读数没进账**：第一次带补丁的 base 快档（`20261017T121305Z-fast-j8`）数出 `cli_starts=0` —— 补丁只把那一格写进了块的现场，模块记录那一格没接上；补上之后重跑，才有上面那两趟。第一趟的窗口数（1478）与重跑那趟逐格相同，两趟都留在 base 那棵树的 `build/test-results/` 里可查。
- **临时补丁的去向**：`.dsh/ten/cli-starts.patch`（一次性，未跟踪）。两棵树跑完都 `git checkout -- tests/run_all_worker.py tests/run_all_report.py`，`git status --porcelain` 为空；`tests/` 里没有一处 `cli_starts` / `CliStartCounter` 留在提交里。
