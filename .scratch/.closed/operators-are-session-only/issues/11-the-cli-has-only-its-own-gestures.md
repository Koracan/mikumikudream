# 11: 命令行只剩自己的手势，脚本走 mmdm python

**What to build:** `mmdm` 不再能按名字跑算子：它的命令行只剩自己的手势——在一段临时会话里跑一段脚本、起停后台宿主、问数据目录与 python 运行时、打印版本。`-b --python` 删除；脚本里拿到的模块只剩一条会话侧入口；临时会话在本进程内、不发布端口、不是宿主。

**Blocked by:** 04, 09.

**Status:** resolved

- [x] `mmdm python script.py [-- args…]` 在临时会话里跑脚本并按脚本自己的结论退出；参数原样交给脚本
- [x] 脚本里 `open_project`、`edit_pose`、`digest`、`export_baked_vmd` 都跑得通（一条端到端判据）
- [x] 脚本里没有「没有会话也能跑」的模块入口；调一个不存在的算子报原来那个异常
- [x] 临时会话不发布端口文件、不占数据根上那个后台宿主的名额（起一个后台宿主再跑一次脚本，两者互不加锁）
- [x] `mmdm select_model` 报「这是算子，请在脚本里调」并 rc=3；`mmdm bake` 报「没有这个命令、也没有这个算子」并 rc=2
- [x] `mmdm --help` 只列自己的手势，不列算子；版本那一行不再由一条算子产出
- [x] `-b` 与它的拼法不存在：拿旧语法来的调用被具名拒绝，不是被当成拼错的参数

## Comments

做了什么（产品那一半）：

- 命令面：`mmdm python <script.py> [-- args…]`、`--version`、`--help`、`--python-info`、`--data-dir`、`--api-json`、`--session start/stop`。`--help` 只列这八行（对齐用一个表算出来，不靠手数空格），末尾没有算子清单；`--help <算子>` 与 `help <算子>` 具名拒绝（rc=2）。`operators are not commands` 那一句留在页尾，说出唯一的那条路。
- 按名字跑算子：注册表里有的名字 → rc=3 并说「这是算子、在脚本里调、那条入口叫 invoke_operator」；既不是命令也不是算子的名字 → rc=2「没有这个命令，也没有这个算子」，再一行指向 `--help`。
- 旧拼法：`-b --python`、`--batch --python`、`--python` 各得 rc=2 与一句「它没有了，脚本走 `mmdm python`」。
- `version` 算子退场：三行文字（工具版本 / Bullet / 编译器，含那个 Bullet 探针）搬到 `src/runtime/version_text.{h,cpp}`，`--version` 由命令行自己答。
- `Operator::execute` 槽、`call_the_headless_operator`、`has_a_headless_answer`、`there_is_no_headless_entry`、`there_is_no_session_entry` 一并退场；`registration` 只数两个会话槽（实现数必须是 1，否则拒绝安装）。`phases` 与 `generate_fixtures` 搬进 `reads` 槽（收 `ReadingContext &`），仍然是算子；`version` 的槽位则是整条名字退场。
- `mmdm` 模块只剩 `invoke_operator`：`execute_operator` 的方法表项、文档、入口清单与它那两条 `RuntimeError` 退场；`--api-json` 的 `python_module.entries` 从两条变一条。
- 临时会话：`src/cli/temporary_session.{h,cpp}`。它在本进程内造一份 `gui::AppSession`，借条由 `HostSessionAccess` 交（没有窗口，所以 `ask_*` 按名拒绝），画布 1280x800 与后台宿主共用 `session_host.h` 里那一对常量，前台名 `script`；跑完解绑。不建 `SessionHost`、不 `start_the_wire`、不碰数据根。
- 窗口程序的脚本入口（`mmdm_gui --python`）在这之前没有绑定会话：模块只剩会话侧入口之后它一条算子都够不到，所以在 `src/gui/entry_commands.cpp` 里把窗口的 `WindowSessionAccess` 绑上（与控制台同形：一段脚本一个作用域，跑完解绑）。

做了什么（票 10 合并之后浮出来的四件，按「不留只写不读的格子」处置）：

- `AppSession::note_viewport_ledger` 没有产品调用者：删掉，连它只写不读的七格 `AppOutcome`（`upload_records` / `upload_first_identity` / `upload_last_identity` / `upload_last_scene_frame` / `upload_last_vertex_bytes` / `upload_platform` / `upload_last_facts`）一起删；`tests/test_148` 的编译见证行随之删掉（它的公共面少一条记录）。
- `ViewportSite::pixel_ratio` 没有读者：这一格退场，两处写入者（`gui/shell.cpp`、`gui/viewport.cpp`）一并删。没有一条读数报像素比，所以按「判不了就删」办；将来要它，得自带一个读者。
- `gizmo` / `viewport` 两条界面层入口的 `--viewport-size`：留。它是这一跑自己点名的那块画布（那两条入口的产物就是像素），现在随借条走、不写回会话；入口的缺省 1280x800 不变。
- `SessionDeclParam::session_values`（全表 `""`、无人读）：删，67 处实参一并去掉（其中一处是 `"json"`）。同一处只剩名字/说明/取值/必填/类型五格。

措辞清扫（只改「叫你去跑一个已经退场的名字」的句子）：

- `src/eval/motion_edit.cpp` 两处：`fk_to_ik --chain … + ik_takeover … + collapse (or bake)` → `build_ik_graph + ik_takeover --frames <range> + collapse_controllers`（并点名「在脚本里」）；短的那一处 `(fk_to_ik + ik_takeover + collapse/bake)` 同样改。
- `src/eval/ik_takeover.cpp` 一处：`key the controller and use the headless entry, or rebuild the graph with ik_graph_from_model` → `key the controller, or rebuild the graph with build_ik_graph`。
- `src/eval/ik_constraint_graph.cpp` 两处：`ik_graph_from_model` 读不动的图与「模型换了」那一句都改成 `build_ik_graph`。
- `src/session/session_decls.cpp` 一处：`the entry that writes a whole graph file is ik_graph_from_model` → `the graph travels with the project (save_project)`（这一版没有单独写图的入口）。
- `src/physics/physics_profile.cpp` 一处：`(bake: --physics off)` → 会话自己的 `toggle_physics`。

器械与文档：

- `tools/fk_ik_edit_pipeline.py` 整份退场，连 `mise-tasks/fk_ik_edit_pipeline.py` 与 `docs/build/fk-ik-edit-pipeline.md`。理由：它四步里有两步的算子这一版已经不在（第 1 步的 `fk_to_ik`、第 3 步的 `collapse`），第 4 步的产物又只来自第 3 步，所以改成走 `mmdm python` 也仍然跑不动；留一个必然停在第 1 步的样例，不如不留（票面允许两条路里选这一条）。
- `docs/build/portable.md`：删除「一次完整烘焙（`mmdm.exe bake …`）」那一条（那一步的判据已经删了），其余一字未动。
- benchmark 与 `tools/per_command_baseline.py` 里读相位表的那一句跟着模块入口改名（`execute_operator` → `invoke_operator`）；不改 `benchmarks/` 的标定。

量到的数字（前后）：

| 读数 | 前 | 后 |
|---|---|---|
| `--api-json` 的 `operators` | 57（可见 52 / 内部 5） | 56（可见 51 / 内部 5） |
| `readonly=true` 的算子 | 16 | 15 |
| `python_module.entries` | `execute_operator`、`invoke_operator` | `invoke_operator` |
| `mmdm --help` 里的算子行 | 57 行（清单 + 每页） | 0 行 |
| `--version` 由谁产出 | `version` 算子 | 命令行自己（注册表里再没有 `version`） |
| `mmdm select_model` | rc=3，"has no entry on this front end" | rc=3，「is an operator… run it in a script」 |
| `mmdm bake` | rc=2，"unknown operator: bake" | rc=2，「no command named 'bake', and no operator with that name either」 |
| `mmdm -b --python` | 跑脚本 | rc=2，具名拒绝 |

判据文件：删了 / 改写了哪些、为什么（新增 `tests/test_11_cli_gestures.py` 13 例与 `tests/operator_script_support.py`、`tests/no_session_access.h` 两个支撑件）：

- `test_27_invalid_params_exit_code.py`：整份重写。原来判「命令行与 Python 前端逐字节同一句、同一个码」与「每条算子的帮助页与注册表两向对账」——命令行不再按名字跑算子、也不再有一条算子的帮助页，那两族的主语没有了。留下并改写的是同一件事在脚本那一面的形状：四种拒绝的类名、`exit_code=2`、一句 bare `[FAIL]` 行、`ok=false`、未接住时进程退 2、非拒绝的崩溃仍退 1，外加正控（一次合法调用不带 `exit_code`）。参数名与拒绝类的期望值仍来自 `--api-json`。
- `test_84_api_json_exit.py`：删了「帮助页上的算子名单 / 参数表 / 短读法」那一整族（那两页不存在了），删了从它引出的 `global_help_operators` / `help_param_table` 的读者；留下的是出口自己（schema、两次逐字节相同、`--api-json` 多一个参数被拒）、ways 那一栏的缺席、模块只有一条入口，以及四个退出码仍逐一取到（0 那一格改由 `--version`）。
- `tests/api_json_support.py`：`help_reading` / `operator_page_text` / `operator_listing_text` / `FedReading` 与命令行那两个常量随命令行那两页一起删；`help_param_rows` / `usage_flags` 搬进来（界面层入口的帮助页还在用），不再从 `test_27` import。
- `test_382_the_phase_table_is_a_reading_operator.py`：那条「帮助页确实读到清单」的自检改成「帮助页一条算子都不列」（拿出口的算子名与页面求交），它判的是同一件事的反面。
- `test_133_the_first_windowless_host.py`：`version` 换成 `state`（`version` 没有了），帮助页那一条改成读整页 stdout（清单段不存在了），`--api-json` 的算子面照旧。
- `test_98_mcp_can_act.py`：删了「控制端口那一句 == 命令行那一句」那一条与它的 oracle —— 命令行不再给算子拼拒绝句，这一条的比较对象没了；`--session stop` 那一句与「窗口拒绝」那一句仍在。
- `test_124_session_actions_are_operators.py`：删了「execute 那一路是 no such entry」那一条（那条路没有名字可指）。
- `test_84_api_json_control_port.py`：删了两行不再存在的 import。
- `test_122_operator_answer_carries_data.cpp/.py`：器械从 `execute` 槽搬到 `reads` 槽，脚本改用 `invoke_operator`，并补了第四条器械（`answer_probe_plain`）来保「另一次调用不留下上一次的 data 那一半」；会话借条是 `tests/no_session_access.h` 那一份。
- `test_380_the_python_side_grows_three_cells.cpp`：同一处搬迁（器械 `reads` + `invoke_operator`），并在被打断那一段前面重新交给它自己那份会话（`ScriptInterpreter` 的析构会解绑）。
- `-b --python` → `mmdm python`：`test_01_python_home`、`test_02_python_pin`、`test_128_two_python_exports`、`test_137_the_interface_layer_is_absent`、`test_180_the_batch_is_reconciled`。
- `mmdm.execute_operator` → `mmdm.invoke_operator`（同一条入口）：`test_102`、`test_104`、`test_107`、`test_109`、`test_119`、`test_122_the_beat_clock`、`test_125`、`test_127`、`test_174`、`test_192`、`test_197`、`test_298`、`test_330`、`test_332`、`test_341`、`test_342`、`test_349`、`test_13_gui_shell`（顺带把 `version` 换成 `state`）。
- `generate_fixtures` 不再是一条命令：`test_232`、`test_233`、`test_234`、`test_235`、`test_24_camera_interp_byte_order`、`test_311`（`test_312` / `test_313` 借用它）、`test_02_fixtures` 的调用点改走 `tests/operator_script_support.py`（名字 + 参数交给一段 `mmdm python` 脚本，退出码 0 / 1 / 2 与 stdout 上的答案行与原来那一条命令同形）。
- `test_148_the_session_actions_are_the_library_private.py`：见证表里删掉 `note_viewport_ledger` 那一行。
- `test_182_the_internal_operator_list_ships.py`：它那份夹具文档的 `python_module.entries` 从两条改一条。

验收（在工作树里跑的，读数照抄）：

1. `mmdm python <script> -- one two three`：`ARGV ['one', 'two', 'three']`、rc=0。
2. 端到端（`tests/test_11_cli_gestures.py` 的 `AScriptRunsInATemporarySessionTest`）：`new_project → add_model → save_project → open_project → select_row → edit_pose → digest → export_baked_vmd` 全绿，`DIGEST <64 hex>`、`PRODUCT 326`、`SURFACE script`，rc=0。
3. 模块只有一条入口：`--api-json` 的 `python_module.entries` 只有 `invoke_operator`；脚本里 `hasattr(mmdm, 'execute_operator')` 是 `False`；调不存在的算子仍报 `UnknownOperatorError`、`exit_code=2`、那一句 `[FAIL] unknown operator: no_such_operator_at_all`（`test_27` 判）。
4. 后台宿主与脚本互不加锁（`test_11` 的 `TheTemporarySessionIsNotAHostTest`）：`--session start --port 0` 打出 `[SESSION] start address=127.0.0.1 port=13164 … pid=360124`，端口文件 `config/control-port.json` 的字节在脚本跑前跑后逐字节相同（`{"address":"127.0.0.1","port":13164,…,"pid":"360124",…}`），脚本 rc=0 且 `state.has_session=True`，数据根上仍只有 `cache`/`config`/`projects`，`--session stop` rc=0。
5. `mmdm select_model` → rc=3、stderr「'select_model' is an operator, not one of this command line's gestures: run it in a script ('mmdm python <script.py>', where mmdm.invoke_operator reaches it)」；`mmdm bake` → rc=2、stderr「there is no command named 'bake', and no operator with that name either」。两条 stdout 都是空的。
6. `mmdm --help` 的八行手势 + 退出码表 + 一句 `operators are not commands`，一个算子名都没有；`--version` 打三行（`MikuMikuDream 0.1.0 (tool version)` / `Bullet 2.76 (BT_BULLET_VERSION=276)` / `clang-cl 23.1.4 (C++17)`）加那一行 `[OK] version`，而注册表里再没有 `version`。
7. `mmdm -b --python x.py` → rc=2、「'-b --python <script.py>' is gone: a script runs as 'mmdm python <script.py> [-- args...]'」；`--batch --python` 与 `--python` 同形。
8. 快档：`mise run test --tier fast --no-build -j 7` → `[RESULT] passed 1092, failed 0, errored 0, skipped 6, unknown 0`；`counts: cases=1098 passed=1092 failed=0 errored=0 skipped=6 unknown=0 => green`；跑的是 `7df6dc22`（`dirty=no`，`exe-sha256=f153aedb…`，`cpus=14`）。改源码之后重建过（`mise run build`）。
   `python_module` 那一块改完之后的原文：

   ```
   "python_module": {
       "name": "mmdm",
       "entries": [
         {"name": "invoke_operator", "needs_context": true, "summary": "run one operator on the session this front end holds (a script run by 'mmdm python' gets a temporary session of its own); which parameters it honours and whether the session is enough are both settled before anything runs"}
       ],
   ```

与票面的偏差 / 边界外的事：

- 票面把「帮助页只列手势」写在验收里，但没写「一条算子的帮助页」怎么处置：这里选「整条退场」——一条算子的参数表只住在 `--api-json` 里，`--help <算子>` 具名拒绝（rc=2）。理由：非 .md 文件里不写 Markdown、少加一张手抄的表，少一处副本。
- 越界改了一份不属于这一票的文件：`tools/api_doc_prose.md`（随包文本，归票 13）。它当时还在描述 `execute_operator`，而 `test_128` 在进程内渲染这份散文源并真跑那些示例，不改那一份那条判据必红。改动只有三处：删掉 `### execute_operator` 那一节、把 `-b --python` 改成 `mmdm python`、把 `invoke_operator` 那一段里「headless 那一条 / execute only for it」两句改口。票 13 重写随包文本与 schema 号时可以整份覆盖它。
- `docs/build/python-pin.md` 第 17 行仍写着「另有 `mmdm -b --python` 证明…」：那是 `docs/`（归票 13），没动，须由票 13 顺手改一个拼法。
- 窗口程序的脚本入口原来不绑会话（模块只剩会话侧入口之后它够不到任何算子），这一票在 `src/gui/entry_commands.cpp` 里补了绑定；那份文件在票 10 的射程里（`src/gui`），两票改的是同一处的不同行。
- 与票 10 可能重叠、我都碰过的文件：`src/cli/session_host.{h,cpp}`（常量搬家）、`src/session/session_decls.{h,cpp}`（`session_values` 退场 + 一句措辞）、`src/session/app_session.h` 与 `app_session_view.cpp`（`note_viewport_ledger` 与外溢的 `upload_*` 格）、`src/operators/interaction_context.h`（`pixel_ratio` 退场）、`src/gui/shell.cpp` / `src/gui/viewport.cpp`（删掉写 `pixel_ratio` 的两行）、`src/gui/interface_reading_operators.cpp`（`has_a_headless_answer` 的两处读法）、`src/gui/entry_commands.cpp`（脚本入口的会话绑定）。
- 票文说 `--api-json` 现在是 57 条（可见 52 / 内部 5）—— 量到的正是这个数；这一票之后是 56（可见 51 / 内部 5），差的那一条是 `version`。

补做（复核抓到的遗漏）：`benchmarks/long_range_bake_magnitude.py` 的第 139 行还在跑 `mmdm bake --model … --output-dir … --start … --end … --ground-truth …`，那条命令这一版已经不存在了，而 spec 的 Out of Scope 写着基准「只改到能跑」。改法：

- 一条臂从「一条 `mmdm bake` 进程」变成「一个 `mmdm python` 进程」：脚本开工程（`add_model` 真资产 + `open_motion` 真动作）→ `set_frame(N)` → `export_baked_vmd`，把三半的墙钟、写出的字节数与会话自己报的那几格打成一行 `ARM {…}`；两臂的 N 仍是 3000 / 300（3001 帧 / 301 帧，与 `tests/test_79` 那两段跨度逐字相同）。
- **判的那一半**从「整条 `bake` 的墙钟」变成「推进世界那一半（`advance_ms`）」。理由说清：写出那一半现在跟着**动作的长度**走（这条动作 7191 帧、83 MB、两条臂各 ~12 s），它是两臂里的同一个常数；把它放进 `long - ratio * shallow` 会让这个比值把它放大十倍再抵消掉真正被量的那一段（实测它会给出 −35.8 s 的"结余"，于是逐帧变慢十倍也判不出来）。所以 `advance_ms` 进判据，`open_ms` / `export_ms` / 整条进程的 `process_ms` / `baked_bytes` **只记不判**，逐个进 `[READING]` 行。
- 前提那一批事实换了来源：原来读 `bake` 写的 `manifest.json`（`physics_inputs.profile_name` / `substeps` 与 `timeline.start/end`），现在读会话自己报的 `state`（`profile` / `profile_origin` / `substeps` / `physics` / `start_frame` / `frame` / `world_frame`），并且多要一格 `profile_origin != "builtin-default"` —— 仓库里那份具名 profile 文件真的被读到了（这一格原来那份 manifest 都没有）。
- 身份那一格（声明的逐字形状）跟着换成 `<mmdm> python <scratch>/arm.py -- <the real asset> <the real motion> 3000 <scratch>/long/baked.vmd | … 300 <scratch>/shallow/baked.vmd`，`identity_problems()` 照旧当场对账。
- 量到的（`python benchmarks/run_bench.py --_item long_range_bake_magnitude:long_range_bake_magnitude`，rc=0，bracket 29.8 s）：long 3001 帧推进 3970.5 ms（1.323 ms/帧），随后一次写出 12280.9 ms / 83098461 字节，整条进程 16501.6 ms；shallow 301 帧推进 434.2 ms（1.442 ms/帧），写出 11758.8 ms / 同一份字节，整条进程 12428.4 ms。两臂之比 9.970，结余 −358.2 ms of 120000 ms ⇒ 控制臂绿；反证臂（喂十分钟）红并点名 `600000.0` 与 `120000`。`profile.long`/`profile.shallow` 都是 `stable (exe-relative-profiles), substeps 2, physics True`，`session_frame` 是 `3000 (world 3000 of a 7191-frame motion)` / `300 (world 300 …)`。
- 顺手扫了另外 12 个 benchmark 文件与 `mise-tasks/`：benchmark 那边已经没有第二处退场入口（那六份读相位表的脚本在本票前半段就改成了 `invoke_operator`）。`mise-tasks/blender_motion_check.py` 还在跑 `mmdm dump_bones --model … --motion … --start … --end …`（这条命令也不存在了）：改成同一个 `mmdm python` 脚本 —— 开工程 → 逐帧 `set_frame` + `dump_bones`（`dump_bones` 这一版只写"会话当前那一帧"）→ 按帧序拼成一整份 JSONL；用 `assets/fixtures/single-joint-pendulum` 跑过 0..2（12 行，帧序 0/1/2，与 blender 那半边要的形状相同），任务本身在没设 `MMDM_BLENDER_EXE` 的机器上照旧 rc=4（环境缺）。
- 另外发现 `mise-tasks/blender_bake_check.py` 少了 `import subprocess`（一调用就 `NameError`，与退场入口无关）：顺手补上，它现在能走到 blender 那一步。
- 判据面没动：`tests/test_179`、`test_267`、`test_296`、`test_scratch_files_have_one_root`、`test_run_all_bench_machine_face` 一起跑过 31 例全绿；`python benchmarks/run_bench.py --list` 收 11 条待测项、rc=0。


补做（收尾整档的两条红，都在 `tests/test_65_physics_in_the_window.py`）：

- `FaithfulnessTest.test_the_cli_dump_is_the_same_encoding_as_the_window_dump`：这一臂还在跑 `mmdm dump_bones --model … --motion … --output … --format json`——那是本票删掉的命令面，我迁移的 35 个模块里漏了这一处（`test_65` 是整档里的模块，快档跑不到它）。改法：命令行那一半换成一段 `mmdm python` 脚本（`new_project → add_model → open_motion(产品 VMD) → set_frame(第 20 帧) → dump_bones(output, format=json)`），被比的两份编码一字不变（同一份产品 VMD、同一帧、同样的 16 个数），只是入口换成命令行这一版唯一的那条路。
- `TheBuiltinFallbackIsTheSameProfileTest.test_the_fallback_is_named_and_not_silent`：**不是产品的回归，这条臂的前提变了**。查证：① 产品仍然点名——`src/physics/physics_profile.cpp` 那段回落把 `[WARN] … using the built-in default, NOT a named profile …` 写进**会话装载记录**（`Timeline::log_`），而 `mmdm_gui timeline_window` 会把这份记录逐行印出来（隔离目录 + 空 `MMDM_PROFILES_DIR` 实测：`[WARN] MMDM_PROFILES_DIR is set to …`、`[INFO] physics profile 'stable': no profiles/stable.json …`、`[WARN] unknown physics profile 'stable': … using the built-in default …`）；② 会话状态仍然机读得出 `profile_origin=builtin-default`（这条臂的后半段一直在判、一直是绿的）。坏的是这一臂驱动的入口：它当初（票 09 的 `48b721b7`）跑的是 `mmdm_gui --window-probe --window-op …`，那条入口按 op 印会话记录；后来窗口探针换成 `python --script`，而**脚本入口一次调用只印那一次调用自己的事实行**（`[STEP]` / `[PHYSICS]` / `[STATE]`），它从来印不出会话装载记录（`AppSession::open_request` / `open_an_empty_project` 里没有任何一处把 `Timeline::log_` 抄进答案），于是那一行在这条路上静悄悄地没了。这个模块只在整档跑，所以一直没人发现。
  改法：把"有没有被点名"这一格挪到**会印会话装载记录的那条入口**上读（`timeline_window --model … --motion … --shot …`，`--shot` 让它自己收尾、不必杀窗口），同一个隔离目录、同一个空 `MMDM_PROFILES_DIR`；断言仍是那四条（`[WARN]` 里有 built-in default / stable / profiles / MMDM_PROFILES_DIR），外加前提（隔离目录的上一层真的没有 `profiles/`、具名那一跑真的读的是文件）与后半段原有的 `state.profile_origin=builtin-default` 与状态栏 `physics=on`。没有放松任何一条。
  反证也补上了：同一份二进制在仓库里跑同一条入口时那一行**不出现**（`test_the_named_run_says_nothing_about_a_built_in_default`），所以上面读到的是"退的那一下"，不是一条永远都在的告警。
- 产品侧没改：`[WARN]` 的产生处、文本与回落的数值等价都没动；改的只有"在哪条入口上读它"。
- 量到的：`cd tests && python -m unittest test_65_physics_in_the_window` → 15 例全绿（27.7 s）。

