# 10: 整批核对与读数回填

**What to build:** 把这一批的三处对齐核一遍（决定记录与词汇表、代码、读数名），逐条核过被改了期望的判据都带反证，确认协议号在应当的那一处已经改成 /7；在一份重资产上人工读一次"一拍占用"，只把数字与前提回填进票面。

**为什么它是真事：** 这一批改的是一个词的义、一组读数的形状和一个协议号；三处不同步时，读的人会以为自己手里的读数坏了。而"一拍 32–35 ms"这个起点与收尾是同一台机器上的两次人工读数，不核一遍等于没交付。

**Blocked by:** 01、02、03、04、05、06、07、08、09、11

**Status:** resolved

- [x] 三处对齐核过：决定记录、词汇表、代码里的说法一致；读数名在声明表、Python 侧、bench 侧一致。
- [x] 被改期望的判据清单逐条核过，每条都带一条会失败的反证路径。
- [x] 协议号在这一批交付后是 /7；对外 Python API 的版本号只在读数真的进机器可读文档时跟了一版。
- [x] 人工读数回填：数字与前提（二进制身份、机器、预览模式）写进票面，不写资产名与路径。
- [x] 收尾的档位与 bench 由人挑时间跑，票面只回填结果文件路径。

## Report

分支 `feat/10-reconcile-and-reading`，一个提交。

### 一、三处对齐核过：比了什么，核出什么

**（1）决定记录与两份词汇表 vs 代码里的说法**

| 文档里那一句 | 代码里对应的那一处 | 结果 |
| --- | --- | --- |
| ADR-0047「装配交出三样，不是一整份字节：身份、共享的资产几何、自有的顶点流」 | 批次持有顶点流、指向一份资产几何；交接只移动不复制 | 一致 |
| ADR-0047「资产几何不可变，每个资产版本一份，多个实例共享」 | 资产几何带自己的 id、按共享所有权持有；同一资产版本的几个实例指向同一份 | 一致 |
| ADR-0047「顶点流留在批次里，每拍原地覆写……交给窗口时只移动，不复制」 | 会话侧常驻那一份顶点流，原地覆写；交画面那一路只移动 | 一致 |
| ADR-0047「索引流与材质段要不要重建看资产身份；顶点流要不要重传看批次身份」 | 渲染核心按资产几何 id 与批次身份分别决定重建哪一族 | 一致 |
| ADR-0047「顶点与索引的记账仍是整条流」 | 旧格（条数、首末身份、顶点字节）仍是整条流；上传账新格答的是"真的传了多少" | 见下面那一段 |
| 词汇表（渲染）「顶点流 = 位置、法线与 uv，每顶点八个 float」 | 顶点流步长 32 字节 = 八个 float；实测 80065 个顶点 × 32 = 2562080 字节，与上传账那一格逐字相同 | 一致 |
| 词汇表（渲染）「资产几何 = 一份资产版本的索引流与材质段，不可变，每版本一份，实例共享」 | 同上 | 一致 |
| 词汇表（验证）「视口那一批就是那一批字节」 | 那一批 = 自有的顶点流 + 指向的资产几何 | 一致（按名字指，没有要改的措辞） |
| 词汇表索引 GLOSSARY-MAP.md「装配交给视口的那一批字节」 | 同上 | 一致 |

核出的一处**要说清**的地方（不是缺陷，是两本账不是一回事）：ADR-0047 那句"顶点与索引的记账仍是整条流"说的是**旧格**（外观读数与视口 dump 那几格：条数、首末身份、顶点字节仍是整条流）。这一批上传账新增的那几格答的是另一件事："这一拍真的重建了什么、真的传了多少字节、凭什么跳过"（顶点流每拍整条上传，索引流命中时一个字节也不传）—— 代码里那一处的注释已经这么写着。ADR-0047 不在本票的文件清单里，我没有改它；新写的 ADR-0048 把这两本账的关系写清了（"代价"那一节）。两份词汇表没有需要改的措辞（`docs/glossary/` 一个字没动）。

**（2）读数名：声明表 / Python 侧 / bench 侧**

- **声明表** = 产品自己声明的那张相位名表（机读出口里的 `control_port.phase_fields`）：九格。
- **产品答的那一块**（控制端口 `op=phases`）：同样九格（`tests/test_174` 判着）。
- **Python 侧**：三份整份名单（`tests/test_102`、`tests/test_109`、`benchmarks/session_action_cost`）＝九格；`tests/test_133` 那份是**子集**（只有窗口那一线程会走的两格），它自己写着为什么不是整份。`tests/test_174` 与声明两个方向都判。
- **bench 侧**两份：`benchmarks/session_action_cost.py` 是整份九格（已被 `test_174` 看着）；`benchmarks/one_beat_occupancy.py`（09 号票新加的那一条待测项）按名字取四格：`real_time_world_advance`、`viewport_assembly`、`viewport_beat_hand_over`、`viewport_beat_upload_and_draw` —— **这一份此前没有任何判据看着**（`test_174` 看的是另外四份名单），这是这一批留的一个洞；本票用 `tests/test_180_the_batch_is_reconciled.py` 把它补上（bench 侧那一份名字必须是产品声明的那张表里的名字，退掉的 `viewport_beat_present` 不许再出现）。
- **上传账那几格**：产品答的是八个格名 + 这一批的身份（`created_vertex_buffers` / `created_index_buffers` / `created_material_buffers` / `created_world_line_buffers` / `uploaded_vertex_bytes` / `uploaded_index_bytes` / `skin_count` / `skipped` / `this batch identity`）。Python 侧读得齐（`tests/test_62` 的读法读七格，`tests/test_178` 的读法读 `skin_count`）；bench 侧走的就是这两个读法。
- **核出的一处洞（说清楚，不改）**：bench 侧那几个读数键（`upload_ledger.created_vertex_buffers` 等）是手写的标签，不是从产品那份答案里长出来的。产品在上传账答案里改一个格名、而 Python 侧的读法也跟着改了的话，bench 的标签会静默地留着旧名（读那份读数文件的人会以为产品还在报旧名）。`benchmarks/` 不在本票清单里，我没有改它；也没有判据能判它（判据不许读源码，能判的只有产品自报的那些）。
- 退掉的那个名字（`viewport_beat_present`）在整棵树里一处都不剩。

### 二、被改了期望的判据：逐条与它们会红的那条路径

| 判据 | 本批改了它的什么 | 它会红的那条路径（点名） |
| --- | --- | --- |
| `tests/test_62_viewport_timeline_binding.py` → `UploadLedgerCellsTest.test_the_ledger_answers_what_this_beat_rebuilt` | 04 号票把期望从"每实例一份顶点缓冲 + 一份索引缓冲、材质 1、世界线 1、索引字节整条流"改成"几何没变的那一拍：0/0/0/0、顶点字节仍是整条流、索引字节 0"，并加了前提（这一跑至少上传三次，答的不是第一拍） | 产品侧：让索引那一族每拍重建 ⇒ 读到 `created_index_buffers=1`（期望 0），04 号票的红输出（`build/test-results/20261021T194157Z-pattern-j4.txt`）。判据侧：同一模块的 `test_a_wrong_cell_is_red_and_names_the_number_it_read`（把某一格填成 5 / 99） |
| `tests/test_175_the_batch_shares_the_asset_geometry.py` → `test_the_pool_stays_warm_while_the_beats_go_on` | 05 号票把前提从"装配次数往前走"换成"每一拍之前先换一帧"（写次数 2→3→4→5），并拆成一条判函数 + 一条反证 | `test_a_pool_that_allocates_again_is_red_and_names_the_number`（把读数 doctored 成多要了一块）；产品侧：让每一拍重新分配顶点流 ⇒ 新分配的块数变多 |
| `tests/test_177_the_viewport_rebuilds_only_what_changed.py`（04 号票新加，05 号票改了措辞，期望的数没动） | 顶点流那条的措辞改成"批次身份变了的那一拍才重传" | `test_a_wrong_number_in_the_cells_is_red_and_names_the_number`；反例臂 `test_a_backend_that_is_not_direct3d11_creates_the_vertex_buffer_again_every_beat`（让后端判断那一格报别的名字） |
| `tests/test_178_the_camera_move_does_not_skin.py`（05 号票新加） | — | `test_a_wrong_skin_count_is_red_and_names_the_number`；`$MMDM_VIEWPORT_POSE_IDENTITY=stuck` 那一臂（画面停住 ⇒ 红并点名蒙皮次数与字节摘要） |
| `tests/test_172_the_bone_report_is_built_when_asked.py`（06 号票新加） | — | 正控臂 `$MMDM_PHYSICS_EAGER_BONE_REPORT=1`（那一臂构建次数 > 0，所以 0 不是天生的 0）+ 两臂逐字比 |
| `tests/test_176_the_same_frame_beat.cpp` / `.py`（07 号票新加的器械与判据） | — | 反证 A（快路少走物理写回之后那一趟 ⇒ `after_physics_passes` 读到 0，期望 1）、B（那一拍无条件走快路 ⇒ `fk_passes` 读到 0，期望 1）、C（那一段自己坏掉 ⇒ 既有判据 `test_30_deform_after_physics_frame_order` 红） |
| `tests/test_85_link_determinism_flag.py`（07 号票：新器械多一条链接边，名单补一行） | — | 判据自带的三条反证（iii 拆掉那个开关 / iv 开关加在非链接边上 / v 图里一条链接边都没有）+ 多一条没登记的链接边就红 |
| `tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS`（07 号票：新器械的构建图落在八个目录，表补八行） | — | `tests/test_run_all_stale_guard.py` 的 `test_directory_census_forces_a_decision`（图与表对不上就红，07 号票的红输出） |
| `tests/test_102_command_phases.py`（08 号票：名单与"八格"改成九格；`the_present_half_names_money_problems` → `the_window_half_names_money_problems`） | — | 把两格合并回一格 ⇒ 读数里没有 `viewport_beat_upload_and_draw` 这一格（08 号票的红输出，`build/test-results/20261021T170358Z-pattern-j2.txt`） |
| `tests/test_141_the_counter_proofs_are_arithmetic.py`（08 号票：喂进去的读数把那一拍到窗口的钱分两格） | — | `test_a_half_recorded_as_zero_puts_that_money_back_into_the_unnamed_band`（某一格记成 0 ⇒ 那笔钱回到无名那一段） |
| `tests/test_133_the_first_windowless_host.py`（08 号票：两格都要在无窗口的宿主上读 0，连同块划分里那个方法名） | — | 同上（合并两格）；模块自带的两条 doctored 反证（`test_a_doctored_account_with_a_window_launch_goes_red` / `test_a_doctored_registry_goes_red_and_names_the_gesture`） |
| `tests/test_109_the_cost_stops_growing_with_the_project_size.py`（08 号票：相位名名单） | — | `test_174` 的名单对账（两个方向都判）+ 模块自身那些相位读数的断言 |
| `tests/control_port_support.py` 的 `PROTOCOL`（08 号票：/6 → /7） | — | `test_92` 的 `test_the_response_and_the_port_file_report_the_same_protocol`（答案与端口文件报同一个号）+ 本票新加的 `test_180` |
| `tests/test_174_the_beat_hands_over_and_draws_in_two_cells.py`（08 号票新加） | — | 两条自带反证（两格合成一格 / 交接那一格吞了画）+ 名单那条（名字表带一个声明没有的名字） |
| `tests/test_173_the_two_arms_on_one_state.py`（11 号票新加） | — | `test_a_witness_that_answered_two_different_digests_turns_this_criterion_red` / `test_a_witness_that_answered_no_digest_turns_this_criterion_red` |
| `tests/test_32_invoke_identity.cpp`（11 号票：内部算子名单加 `physics_fast_path_probe`） | — | 注册表多一条内部入口而那张表没跟上就红（11 号票的红输出） |
| `tests/test_27_invalid_params_exit_code.py`（11 号票：每一条内部入口都要被真跑一遍） | — | 新算子不在那张驱动表里 ⇒ `KeyError`（11 号票的红输出） |
| `tests/test_122_operator_answer_carries_data.py`（11 号票：`EXTRA_DECLARERS`） | — | 注册表声明了新算子而那份名单里没有 ⇒ 红（11 号票的红输出）+ 模块自带的 doctored 臂 |
| `tests/test_84_api_json_exit.py`（11 号票：期望那份名单用空格连写，行尾以 `)` 收尾） | — | 模块自带的一批 doctored 臂（`test_a_renamed_identity_in_the_report_turns_it_red_and_names_it` 等） |
| `tests/test_179_the_one_beat_occupancy_bench_item.py`（09 号票新加） | — | 四条自带反证（拆开声明的两半 / 把名字写进档位表 / 拆掉 runner 的拒绝分支 / 改默认结果目录） |
| `tests/run_all_collect.py`（09 号票：自检档表登记 bench 那一支模块；档位名单双向判） | — | `test_179` 的 `test_no_test_tier_names_this_bench_item` + runner 自己那两张表的双向对账（对不上就拒跑） |
| `tests/window_ledger.py`（03/04/05/08 号票：新起的窗口模块在冷启动预算表与宿主分布表各登记一行，理由写在表里） | — | runner 自己的 `cold_start_budget_problems()`：起了窗口却没登记预算、或者登记了却没起、或者理由是空的 ⇒ 整跑拒跑（"the registry is broken"） |
| `tests/instrument_self_report.py`（07 号票：新器械多一个 tag，读者跟上） | — | 那一族自己的判据（tag 与读者对不上就红） |
| `tests/test_140_the_criteria_take_no_time.py`（09 号票叫住了新模块里那个 `timeout=`） | 改的是新模块自己的代码（去掉那个超时），不是那条判据 | 那条判据本身就是它的红路径（给子进程一个 `timeout=` 就红，09 号票的红输出） |

**核出的洞（两处，都在这一票里处理或说清）**：一是 bench 侧那一支新待测项的相位名此前没有人看着（上面第一张表以外的第五份名单）——本票用 `test_180` 补上；二是上面最后一节说的 bench 读数键那一处手写标签的漂移（不在本票清单里，如实报出）。

### 三、协议号

- **一处声明**：`src/control/control_port_declaration.cpp`（`control_port_protocol()`）＝ `mmdm.control/7`；产品自己报的那份机读出口里 `control_port.protocol` 也是这一个号。
- **两处读它**：`tests/control_port_support.py` 的 `PROTOCOL`、`tools/portable_common.py` 的 `PORT_PROTOCOL` —— 都是 `mmdm.control/7`。
- **别的号一个都没动**：对外那份机读文档的 schema 仍是 `mmdm.api/10`（`src/cli/api_json.cpp` 与 `tests/api_json_support.py`）。这一批的读数不进那份文档的**形状**：相位名表早就在那份文档里（它从前是八行），上传账那几格根本不在那份文档里（它是一条算子的答案里的内容）。测试里那三个 `mmdm.control/999` 是故意放的假号（mcp 那一族用来证明客户端不认错号），不是这一批的号。
- **决定记录**：`docs/adr/0048-the-beat-takes-two-phase-cells-and-the-upload-ledger-grows-cells.md`（新），`docs/adr/summary.md` 加了恰好一行。

### 四、人工读数（一拍占用，重资产）

**这一份是记录，不是判定。** 墙钟在这里只记不判：没有一条判据依赖这些数，目标（一拍 ≤ 25 ms）由读的人拿这些数自己比。

读法与 09 号票那条待测项同形：相位账走控制端口（`op=phases` 读两次，中间跑一段拍，按**名字**做差），上传账走窗口算子那一条路（`upload_ledger`），两台真显示窗口，同一份二进制。预览模式：**实时预览**（常驻那一拍）。

**前提**

- 二进制身份：`build/mmdm_gui.exe`，sha256 `c782b52842f736fdbc221cb4363df673779dd0e14ecae512f7a4887032a17966`，6377472 字节。
- 机器：Intel(R) Core(TM) Ultra 5 225H；电源方案 = 平衡（GUID 381b4222-f694-41f0-9685-ff5bb260df2e）。
- 预览模式：`real-time`（会话状态那一格自己报的）。
- 重资产身份（不写名字、不写路径）：8182223 字节，sha256 `c2ee738978c4dbbda6f4a0337b6779947d8189ee5ce5dce2fb787d4002a5b475`；它这一批是 80065 个顶点、385734 个索引、1 个实例。

**一拍占用（相位账按名字做差，毫秒/拍；同一台机器上同一份二进制连跑三趟）**

| 相位 | 第一趟 | 第二趟 | 第三趟 |
| --- | --- | --- | --- |
| `real_time_world_advance` | 19.670 | 10.894 | 18.558 |
| `viewport_assembly` | 6.401 | 3.934 | 5.652 |
| `viewport_beat_hand_over` | 0.029 | 0.037 | 0.038 |
| `viewport_beat_upload_and_draw` | 5.313 | 3.825 | 4.990 |
| **四格之和（一拍）** | **31.413** | **18.690** | **29.238** |

三趟的拍数分别是 31 / 32 / 32（等的是产品自报的拍数，不是钟）。

**上传账（几何没变的那一拍）**

`created_vertex_buffers=0`、`created_index_buffers=0`、`created_material_buffers=0`、`created_world_line_buffers=0`、`uploaded_vertex_bytes=2562080`、`uploaded_index_bytes=0`、`skin_count=1`；这一批的身份 = `frame:5/start:0/preview:current-state/sequence:5/edit:1/instances:1/vertices:80065/indices:385734`；"凭什么跳过"那一格答的是：顶点缓冲被复用（容量没变，整条流照旧上传）、索引流命中（资产几何 #1 是同一个对象）、材质段命中、世界线命中。
（几何刚到的那一拍：新建 1/1/1/1，顶点字节 2562080、索引字节 1542936，蒙皮 1 次。）

读的人自己比：一拍四格之和在这台机器上是 **18.7 / 29.2 / 31.4 ms**，目标是 ≤ 25 ms —— 有一趟在目标之内、两趟在外面。墙钟只记：这一份数是这台机器这台二进制这一份资产此刻的样子，不是判决。

### 五、收尾的两档

- 快档：`mise run test -j 8` → 3139 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261022T011532Z-fast-j8.txt`（机读孪生同名 `.jsonl`）。
- 自检档：`mise run test --tier self-test -j 8` → 451 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261022T011824Z-self-test-j8.txt`（机读孪生同名 `.jsonl`）。
- **全量档与 bench 由人挑时间跑**（本票不跑）：全量档的读数落在 `build/test-results/<UTC>-full-j<N>.txt`（本票这一版没有 portable-build 的产物，全量档要跑就自己带 `mise run test --tier full`），bench 的读数落在 `build/bench-results/<UTC>-bench.txt`（人读一份 + 机读同名 `.jsonl`）；这一批新加的那一条待测项在整趟 bench 里，名字是 `one_beat_occupancy`。这两条路径留给人来填。

### 六、本票建了什么

- `tests/test_180_the_batch_is_reconciled.py`（新，快档，不起窗口）：三条，各带一条会失败的路径 —— 协议号在三处是同一个号且是这一批交付的号（`mmdm.control/7`）、对外那份机读文档的号没有跟着动（`mmdm.api/10`）、bench 侧按名字取的那几格相位名是产品声明的那张表里的名字（退掉的 `viewport_beat_present` 不许再出现）。射程：产品自报的那几格 + 两侧 Python 常量 + bench 侧那份名字；不读 `src/`、不取时间。
  - 反证（红 → 修好 → 转绿）：把期望的协议号改成旧号（`mmdm.control/6`）⇒ 红（`[FAIL] … the packager's reader (portable_common.PORT_PROTOCOL) reads 'mmdm.control/7', expected 'mmdm.control/6': that number says which version of the wire this is, and the old one is not allowed to be rewritten in place`），改回来 ⇒ 绿（`counts: cases=6 passed=6 failed=0 … => green`，`build/test-results/20261022T005917Z-pattern-j4.txt` 与 `20261022T010010Z-pattern-j4.txt`）。判据内部另有两臂反证臂（喂一个声明没有的名字、喂一个动过的 schema 号），红里都点名它判的是哪一格、期望什么、实际拿到什么。
- `docs/adr/0048-the-beat-takes-two-phase-cells-and-the-upload-ledger-grows-cells.md`（新）与 `docs/adr/summary.md`（一行）。
- `docs/glossary/`：一个字没动（核过，没有要改的措辞）。

### 七、做不了与越界

- **bench 侧那几个读数键是手写的标签**（上面第一节那一处）：`benchmarks/` 不在本票清单里，我没有改它，也没有判据能判它（判据不许读源码）。如实报出。
- **ADR-0047 那句"顶点与索引的记账仍是整条流"**：它说的是旧格，这一批上传账新格答的是"真的传了多少"。ADR-0047 不在本票清单里，我没有改它；ADR-0048 把两本账的关系写清了。
- **票面点名要用的 mikumikudream skill 在这一场会话里没有装**（可用的 skill 只有 cdm / diagnosing-bugs / domain-modeling / grilling / writing-for-agents 等），而且这一台机器上没有活着的宿主（端口没人发布）。读数改走 09 号票那条待测项的同一条路：自己起真显示窗口，实时预览，按名字做差。
- **全量档与 bench 没有跑**（按派单留给人）。
