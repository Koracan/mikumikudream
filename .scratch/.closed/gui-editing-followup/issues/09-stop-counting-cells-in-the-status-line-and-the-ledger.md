# 09: 把"状态行 / 上传账有哪些格"那几条判据改成不数格数

**What to build:** `docs/agents/test-disciplines.md` §0.3（2026-10-25 加）点名了一种典型错误：**断言某个读数有几格**、**断言某处文本长什么样**。上一批与本批有几条判据正是这个形状，产品一加格它们就红，而加的格完全合法：

- `tests/test_126_the_account_and_the_front_end_record.py`：`STATUS_CELLS` 把状态行的名字表钉成四个、本批又被改成五个，判"状态行说的名字集合 == 产品声明的字段集合"。
- `tests/test_210_the_status_line_and_the_star.py`：同一张表（五个），另外还有几处"状态行里有没有那句散文"的整串比对。
- `tests/test_62_viewport_timeline_binding.py`：上传账那条 `CELLS` 正则，本批多两个具名组才没红。

要改成：判**点名的那几格各自的值**、以及**名字都来自产品自己那份声明**，不判总格数、不判整行文本逐字相等；产品多出一格（合法的加法）必须仍然绿。

**Status:** resolved

- [x] `test_126`：不再点数，改成"状态行每一格的名字都在产品声明的字段表里"（拿产品自报的那份表来比，不写死一份）+ "我关心的那几格取到我期望的值"
- [x] `test_210`：同上；"没有一个散文句"改成判"这一行解析不出任何不带 `=` 的片段"，不判整行逐字相等
- [x] `test_62`：上传账那条改成取名字到值的映射再点名叫的那几个键，产品多一格不许红
- [x] 每条都给出"产品多一格仍然绿"的证明：在副本上给产品答案塞一格额外的具名格（或改产品让它多报一格），这几条仍然绿；再把其中**我关心的那格的值**改坏，必须红并点名
- [x] 三处各 20 次隔离跑全绿（这些不起窗口，几十秒的事）
- [x] 票的 Comments 里写清：改前哪一条会误咬、改后它为什么不会再误咬（§8 主问的答案）

## Comments

### 改了什么

- `tests/test_126_the_account_and_the_front_end_record.py`：`STATUS_CELLS`（五格）改成 `NAMED_CELLS`（这一条真正读值的三格：undo_depth / undo_cursor / candidate_poses）。状态行按 `session:` 那一段解析成"名字到值"，每个名字必须在产品自报的声明表里（`read_declared_cells()`，即 `session_state_shape_test` 的 SESSIONCELL 行）；三格的值与同一步 `[STEP] state=` 里同一格比。红里点名是哪一格、期望什么、实际什么。
- `tests/test_210_the_status_line_and_the_star.py`：删掉 `STATUS_CELLS` 和"名字集合恰好等于五格"的整表比对；新增 `declared_cell_problems`（每个格名都在产品的会话状态声明表里）与 `bare_fragment_problems`（状态行按空白切，每一段都必须是 `name=value`；分号后面除 `Help -> ...` 之外同理）。"五格跟着会话走"改成 `test_the_named_cells_follow_the_session`，读的还是那几格的值。散文黑名单（this drag moves / ...）删掉，换成"解析不出不带 `=` 的片段"。
- `tests/test_62_viewport_timeline_binding.py`：`CELLS` 正则删掉；`ledger_cells_of` 从 `this batch ` 之后按"空格 + 下一个格名"切出名字到值的映射；`ledger_cell_problems` 只点名叫 `identity`、四类 created 缓冲、两格 uploaded 字节、`skipped`。产品多一格（或把一格插在 identity 后面）不红。

### §8 主问：哪种合法改动会让它红，改后为什么不会

- test_126：旧的五格名单要求状态行必须印 `physics` 与 `preview`，而这一条不读这两格的值；产品把状态行收窄成它真正要读的那几格（两格仍在会话状态声明里、仍能从 `state` 读到）就会红 —— 那是判今天的名单，不是判产品。改后点名的三格是这一条真正比较值的三格；加格、改不在名单里的格名都不红（实测见下）。
- test_210：旧的两条都会误咬合法的加法。`sorted(names) != sorted(STATUS_CELLS)` 在状态行多印一格时红（实测见下）；散文黑名单在一格的值里出现这些词时红（值也是产品数据）。改后：加一格只要名字在声明表里就绿；散文只在"这一行出现了一段不是 name=value 的文字"时红，格的值里有什么词不判。
- test_62：旧正则把十五个格按顺序钉死，`identity=(.*?)` 还会把紧跟在 identity 后面的一格吞进 identity 的值里；产品加一格合法的账就读错（实测见下）。改后按"名字到值"取，只点名叫那几格；多一格不红，少一格或坏值会点名。

### 验收一：产品多一格仍然绿

副本注入住在 `.dsh/inject/`（不进提交）：`wrap.cmd` 包住 `build/mmdm_gui.exe`，`filter.py` 只改写那一份 stdout 里的一格，`MMDM_INJECT` 选注入。起到的就是"产品在副本上多报一格 / 改坏一格"的同一份读数。

- 状态行多一格（`status-extra`：每行 `session:` 后面追加 `dirty=0`，这是声明表里已有的格）：
  `MMDM_GUI_EXE=<tree>/.dsh/inject/wrap.cmd MMDM_INJECT=status-extra python tests/test_126_the_account_and_the_front_end_record.py TheTwoAccountsTest`
  → `Ran 1 test in 1.508s` / `OK`，`[T126-status] 6 cell(s) on the status line; the product's session-state declaration names 44`
  `MMDM_GUI_EXE=<tree>/.dsh/inject/wrap.cmd MMDM_INJECT=status-extra python tests/test_210_the_status_line_and_the_star.py`
  → `Ran 9 tests in 2.890s` / `OK`，`[T210-status] 12 line(s), 72 cell(s) on them; the product's session-state declaration names 44 cell(s)`
- 对照：把 HEAD 上的 test_210 取成 `tests/_old_210_injection.py` 跑同一份注入 → `FAILED (failures=1)`，红里 `op #1 prints ['undo_depth', 'undo_cursor', 'physics', 'preview', 'candidate_poses', 'dirty'] where the status line says only ['undo_depth', 'undo_cursor', 'physics', 'preview', 'candidate_poses']`（九条成功行逐条红）。跑完即删。
- 上传账多一格（`ledger-extra`：在 identity 后面插 `created_uniform_buffers=0`）：
  `MMDM_GUI_EXE=<tree>/.dsh/inject/wrap.cmd MMDM_INJECT=ledger-extra python tests/test_62_viewport_timeline_binding.py UploadLedgerCellsTest` → `Ran 1 test in 2.743s` / `OK`
  对照（HEAD 上的 test_62）→ `FAILED (failures=1)`，红里 `the cells name the batch 'frame:.../indices:72 created_uniform_buffers=0' while the ledger's last identity is 'frame:.../indices:72'`。
- test_126 的旧表在"加一格"上并不红（它只逐个要求那五格在）；它误咬的是上面 §8 说的"收窄状态行/改名"。改后加一格不红这一半见上面 `[T126-status] 6 cell(s)`。

### 验收二：我关心的那格值坏了必须红

- `MMDM_INJECT=status-undo`（只把状态行的 `undo_depth` 改成 7，同一步的 `[STEP] state=` 不动）→ test_126 红：
  `the status line's undo_depth cell reads '7' while the session state of that same step reads '1': 'session:undo_depth=7 undo_cursor=1 physics=off preview=export candidate_poses=0'`
- `MMDM_INJECT=status-physics`（每一行 `physics=on`）→ test_210 红：
  `the physics cell did not move over View -> physics preview ('on' -> 'on')`
- `MMDM_INJECT=ledger-bad`（`uploaded_vertex_bytes=0`）→ test_62 红：
  `the uploaded vertex bytes cell reads 0, expected 768`

### 验收三：三处各 20 次隔离跑

- `python tests/test_126_the_account_and_the_front_end_record.py` ×20（每次一个新进程）→ `test_126 green runs: 20/20`
- `python tests/test_210_the_status_line_and_the_star.py` ×20 → `test_210 green runs: 20/20`
- `python tests/test_62_viewport_timeline_binding.py` ×20 → 第一批 `19/20`，第二批 `20/20`。
  第一批的 run 5 红在 `UploadLedgerCellsTest`：`the uploaded vertex bytes cell reads 0, expected 768`，同一条读数的 skipped 说 `the vertex stream hit (the batch identity did not change: the pose did not change, the vertex bytes are already on the device)`，`uploads=5`：最后一拍是合法的缓存命中。这是 test_62 里"最后一拍就是带几何那一拍"这条既有前提与负载相关（§0.2），不是本票改的三处判法；只报不改。

### 顺手看见的别的"数格数"形状（只报不改）

- `tests/test_126...py` 的 `test_that_cell_is_one_number_of_the_state_document`：`about_the_account == [COUNT_CELL]`，要求状态文档里名字带 account 的格恰好一格。产品再多一格关于账的读数就红。
- `tests/test_126...py` 的 `slice_problems` / `test_a_script_reads_that_one_count_cell...`：`len(lines) != grew`、`len(lines) == 1`，数的是这一跑落了几行账（这一条自己用"多了不是合法改动会做的事"解释过，但形仍是数行数）。
- `tests/test_62...py` 的 `test_the_ledger_answers_what_this_beat_rebuilt`：上面那条"最后一拍"前提（负载相关）。

### 追补：合并后的回归（test_177 / test_178 / test_189 与 test_62 的最后一拍）

- 回归：`ledger_cells_of` 现在按产品名字返回（`created_vertex_buffers` …），而 test_177 / test_178 的表还拿旧 `CELLS` 正则的短 group 名（`vertex_buffers` …）取格，全量档 10 条 KeyError。189 已经用产品名字，未改。
- 改法：test_177 / test_178 的表与直接取格全部换成长名；`ledger_cells_of` 的 docstring 写明"键就是产品印出来的名字，这里不做重命名"；test_62 的 `ledger_expectations` / `NAMED_LEDGER_CELLS` 不再读 `uploaded_vertex_bytes`。
- test_62 的"最后一拍就是带几何那一拍"前提：产品只报最后一拍的 facts，一次重画可以合法地再记一拍缓存命中（身份没变、字节已在设备上 → `uploaded_vertex_bytes=0`），而"最后一拍是不是带几何那一拍"没有读数能回答。按 §0.2 删掉这一格的期望（`uploaded_vertex_bytes` 与 `[VIEWPORT] upload_vertex_bytes` 的整条流断言），不加等待、不放宽阈值。少的覆盖：test_62 不再判"这一拍把整条顶点流传上去"；这一面仍由 test_177 的 `test_the_vertex_stream_is_uploaded_when_the_batch_identity_changed` 在它自己那一拍上判（它同样读最后一拍；若它也在负载下红，按同一条处理）。
- 读数：
  - `mise run test --no-build --pattern 'test_62*|test_126*|test_210*|test_177*|test_178*|test_189*' -j 4` ×3（提交后跑，`dirty=no`）→ 每趟 `passed 52, failed 0, errored 0, skipped 0, unknown 0`，`stale=no`；读数在 `build/test-results/*-pattern-j4.txt|jsonl`。
  - 隔离跑（每次一个新进程）：test_62 20/20；test_177 20/20；test_178 20/20；test_126 20/20；test_210 20/20；test_189 20/20。
  - 坏值：`MMDM_INJECT=ledger-created-bad` 把 `created_vertex_buffers` 改成 7 → `the created vertex buffers cell reads 7, expected 0`。
  - 加一格：`MMDM_INJECT=ledger-extra` 插 `created_uniform_buffers=0` → OK；`MMDM_INJECT=ledger-vertex-bad` 把 `uploaded_vertex_bytes` 改成 0 → 当时的 test_62 已不读它；本条追补后由 test_177 判红（见下）。
  - 注入副本：`.dsh/inject/wrap.cmd` 包住 `build/mmdm_gui.exe`，`filter.py` 只改那份 stdout 里的一格；不进提交。

### 追补二：test_177 的整条流判在"身份变了的那一拍"，不在最后一拍

- 改法：`test_the_vertex_stream_is_uploaded_when_the_batch_identity_changed` 不再取 ledger 的最后一拍。它在同一跑的 `[VIEWPORT]` 行里取 `conclusion_batch_sha256` 与上一拍不同的那一拍（`changed_beat`），判那一拍的 `upload_vertex_bytes` 等于整条流（`upload_identity` 里的顶点数 × 32），并要它 > 0。找不出这样一拍就是红，红里说"这一跑没有任何一拍换过批次身份"。
- ledger 的 `uploaded_vertex_bytes` 仍是最后一拍的格：只有当 `[VIEWPORT] uploads` 与身份都证明最后一拍仍是身份变的那一拍时，才额外判它（数量没长 = 没有新记录追加）；否则不判（那一拍是合法的缓存命中）。
- 读数：
  - `python tests/test_177_the_viewport_rebuilds_only_what_changed.py` ×20（每次新进程）→ `test_177 green runs: 20/20`。
  - 产品级反证：`MMDM_INJECT=ledger-vertex-bad`（只把 `uploaded_vertex_bytes` 改成 0）→ 红：`the upload ledger's last record is still the beat whose batch identity changed (the upload count did not grow past op #2), yet its uploaded_vertex_bytes cell reads 0, expected the whole stream (768 bytes)`；`MMDM_INJECT=viewport-vertex-bad`（`upload_vertex_bytes=0`）→ 红：`the upload_vertex_bytes cell of the beat whose batch identity changed (op #2) reads 0 byte(s), expected the whole stream (768 bytes)`。
  - 验收时 `mise run test --no-build --pattern 'test_62*|test_126*|test_210*|test_177*|test_178*|test_189*' -j 4` 3 趟，每趟 `passed 52, failed 0, errored 0, skipped 0, unknown 0`，`dirty=no` / `stale=no`。


