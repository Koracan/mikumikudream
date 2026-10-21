# 08: 交接与"上传+画"各占一格

**What to build:** 相位账从八格变成九格：交接一格、"上传+画"一格。一格一义，读数按名字取。

**为什么它是真事：** 今天这两件不同的事共用一个名字，于是"6.4 ms"到底是交接慢还是画得慢说不出来，任何关于画那一半的判断都建立在猜上面。

**Blocked by:** 02（先有计数，再动相位格）

**Status:** resolved

- [x] 相位账九格，读数按名字取得到；一格一义（交接不含上传与画，上传+画不含交接）。
- [x] 一拍恰有一次装配那条判据仍读得到（按名字）。
- [x] 三份 Python 侧的相位名表、bench 里的相位名表、声明表一起跟上，不多不少。
- [x] 反证：把两格合并回一格，按名字取"上传+画"的那条判据必须红。
- [x] 协议号按这一批合批处理（交付后是 /7），票面不单独 bump；票里写清"这一批交付后是 /7"。

## Report

落地：分支 `feat/08-phase-split`，一个提交（父 = `2ecec0fe`；提交号见 `git log` —— 把号写进这份票就改了这份票自己）。

### 建了什么

- 相位账从八格变成九格（`src/session/phase_ledger.h` / `.cpp`）：新格 `viewport_beat_hand_over`（交接）与 `viewport_beat_upload_and_draw`（上传+画）。旧名 `viewport_beat_present` 不再出现——它从前装的是两件事（"两段共用一个名字，calls 因此是一拍两次"），留着它等于让同一个名字悄悄改义，而这一批交付后协议号是 /7。
- 两个计时点没有搬家，也没有新造第三处：交接那一段在 `src/gui/shell.cpp` 的 `MainWindow::resident_world_beat`（`hand_over_session_scene` 那一段），上传+画那一段在 `src/gui/viewport.cpp` 的 `Viewport::render`（arm 了的那一次 render：上传 + 画）。今天它们共用一个名字，现在各记各的。
- 声明表（`src/control/control_port_declaration.cpp`）：一格一条 meaning，逐字写清那一格装什么、**不**装什么（交接那一格不含上传与画，上传+画那一格不含交接）；`op=phases` 那条 summary 的散文把相位清单补齐（"交接"与"上传+画"两格）。
- 协议号：`mmdm.control/6` → `mmdm.control/7`，改在**声明它的那一处**（`src/control/control_port_declaration.cpp`）与**读它的两处**（`tests/control_port_support.py` 的 `PROTOCOL`、`tools/portable_common.py` 的 `PORT_PROTOCOL`，连同它那份"每一版动了什么"的注释加上了 /7 这一句）。别的一律没动。
- 四份 Python 侧的相位名表一起跟上：`tests/test_102_command_phases.py`、`tests/test_109_the_cost_stops_growing_with_the_project_size.py`、`benchmarks/session_action_cost.py`（三份是整份九格）与 `tests/test_133_the_first_windowless_host.py`（它只列**只有窗口那一线程会走的两格**，是声明的一个子集，理由写在它自己那份表旁边）。
- **对外 Python API 的 schema 号没有动**（还是 `mmdm.api/10`，`src/cli/api_json.cpp`）：这一批的读数不进那份机器可读文档（相位名表在**控制端口**的声明里，那一份由协议号 /7 记着；`api_json` 里没有相位名这一项）。规格说的"只在读数真的进机器可读文档时跟一版"，这一批不跟。

### 判据

新模块 `tests/test_174_the_beat_hands_over_and_draws_in_two_cells.py`（两个窗口：离屏一个、真显示一个；收尾时改了号：同批的 06 号票已用 172、11 号票已用 173）：

- **九格、按名字取得到**：相位块九格，两格都在，`calls`/`ms` 两格都是数；产品自己声明的那一串（`mmdm --api-json` 的 `control_port.phase_fields`）与读数块逐字同一组。
- **一格一义**（纯函数 `two_cells_problems` 判读数）：
  - 真显示臂：视口真的画了（"上传+画"那一格动了），而交接那一格仍然**一拍一次**（`hand_over.calls == beats == assembly.calls`）——它没有把画的那一笔吞进去（吞进去就是两倍）；反过来"上传+画"那一格**不超过一拍一次**（`upload.calls <= beats`）——它没有把交接吞进去（吞进去就会超过拍数）。两个方向都用拍数当尺，而拍数是产品自己报的。
  - 离屏臂：那个平台插件没有 RhiBasedRendering ⇒ 视口拿不到 RHI ⇒ 一次上传也没有、一次画也没有（产品自己这么讲，见会话对上传账的那句拒绝：NOT ONE upload happens）。于是每一拍照样把这一批交到窗口（交接那一格记着每一拍），而"上传+画"那一格记着 **0**——那一格不装交接。
  - 外加一条非空性：窗口自己的移交计数（widgets 块的 `handovers`）不少于拍数——交接真的发生了，不只是计数器动了。
- **名单对账**（`phase_name_list_problems`）：四份 Python 侧的相位名表与产品的声明两个方向都判；一份子集可以，但子集要写清为什么它不是整份（test_133 那份的理由：只有窗口那一线程会走的两格，其余是会话自己的）。
- **一拍恰有一次装配那条判据仍读得到（按名字）**：`tests/test_114_the_world_keeps_running.py` 的 `resident_phase_problems` 用的就是 `real_time_world_advance` / `viewport_assembly` / `evaluation_replay` 三个名字，这次一个字没改，所以它照旧绿；新模块也自己按名字读那一格（`assembly.calls == beats`）。

撞到的既有判据在同一票里改好了：`tests/test_102_command_phases.py`（名单与"八格"改成九格、`the_present_half_names_money_problems` 改成两格那一对 `the_window_half_names_money_problems`）、`tests/test_141_the_counter_proofs_are_arithmetic.py`（喂进去的那份读数现在把那一拍到窗口的钱分两格，反证照旧：某一格记成 0 ⇒ 那笔钱回到无名那一段）、`tests/test_133_the_first_windowless_host.py`（两格都要在无窗口的宿主上读 0，连同它的块划分里那个方法名）。

### 反证：红 → 修好 → 转绿

把两格**合并回一格**（`phase_ledger.h` 去掉 `ViewportBeatUploadAndDraw`、名字表去掉那一项、视口那一段改记 `Phase::ViewportBeatHandOver`、声明表合回一条），重编，跑那条按名字取"上传+画"的判据：

```
[RESULT] passed 4, failed 6, errored 0, skipped 0, unknown 0
[FAIL] test_172_...test_the_ledger_carries_nine_cells_and_the_two_halves_are_reachable_by_name: AssertionError: 8 != 9 : the offscreen window: the phase ledger carries 8 cell(s), not 9: ['edit_digest', 'evaluation_replay', 'motion_encode', 'outline_and_live_range', 'real_time_world_advance', 'state_and_log', 'viewport_assembly', 'viewport_beat_hand_over']
[FAIL] test_172_...test_the_two_cells_hold_one_thing_each: the display window: the ledger carries no viewport_beat_upload_and_draw cell at all (it carries [... 'viewport_beat_hand_over']): the readings are taken by name, so a name that is not there is a reading that is not there
[FAIL] test_172_...test_the_phase_name_lists_move_with_the_declaration: tests/test_133_the_first_windowless_host.py: it names phases the declaration does not have: ['viewport_beat_upload_and_draw']
[FAIL] test_102_...test_a_session_without_a_real_window_reads_the_nine_phases_by_name: a phase reading on that session: the reading for viewport_beat_upload_and_draw is not an object of two cells (None)
[FAIL] test_102_...test_the_names_are_the_ones_the_declaration_declares: the port declaration (mmdm --api-json): the names this criterion expects are missing over there: ['viewport_beat_upload_and_draw']
读数文件：build/test-results/20261021T170358Z-pattern-j2.txt
```

修好（把两格分开，改回去），重编，再跑：

```
[RESULT] passed 10, failed 0, errored 0, skipped 0, unknown 0
counts: cases=10 passed=10 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261021T170833Z-pattern-j2.txt
```

判据自己那一半的反证也补了：喂一份"两格合成一格"的读数（交接那一格两次/拍、"上传+画"那一格没有）与一份"交接那一格吞了画"的读数，判读函数必须红并点名那一格。

### 验收

- `mise run build` → OK。
- `mise run test -j 3 --pattern "test_102_*|test_109_*|test_133_*|test_141_*|test_172_*"` → 160 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T170128Z-pattern-j3.txt`。
- `mise run test -j 3`（快档）→ 3092 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T171638Z-fast-j3.txt`（这一档不收全量档那 439 条与自检档那 442 条）。
- `mise run test -j 3 --tier self-test` → 442 cases 全绿；读数文件 `build/test-results/20261021T172208Z-self-test-j3.txt`（这一票动了 tests/window_ledger.py 那张表，所以自检档也跑一趟）。
- `mise run bench` → 11 item(s), 11 measured, 0 void, 0 invalid；读数文件 `build/bench-results/20261021T172534Z-bench.txt`（bench 那一侧的相位名表跟着改了，那一份读数里 `phase.viewport_beat_hand_over` 与 `phase.viewport_beat_upload_and_draw` 两格都在；这一跑是**记录**，不是判定，机器当时并不安静）。
- 没有取钟、没有 sleep、没有时长上界：新模块等的是产品自报的拍数（拍数够了就走），毫秒只进读数不进断言。

### 给收尾的话

- 控制端口协议号这一批交付后是 `mmdm.control/7`（声明在 `src/control/control_port_declaration.cpp`，读它的两处是 `tests/control_port_support.py` 与 `tools/portable_common.py`）。这一批里没有别的号被 bump：对外 Python API 的 schema 仍是 `mmdm.api/10`（相位名不进那份机器可读文档）。
- 旧相位名 `viewport_beat_present` 不再存在（它从前装两件事）。谁按名字取那一格，改取 `viewport_beat_hand_over` 与 `viewport_beat_upload_and_draw`。
- bench 那一侧：`benchmarks/session_action_cost.py` 的相位名表跟着改了（那一格是 bench 读相位按名字取值的唯一一份）。
- `src/gui/viewport.cpp` 顶上那行 include 的注释还写着"画出去"那一段（那一段现在叫"上传+画"）；它在票面给的那两处之外，没有动。
