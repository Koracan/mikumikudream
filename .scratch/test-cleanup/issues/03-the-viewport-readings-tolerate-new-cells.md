# 03: 视口/时间视图的读法容忍新增格，删掉散文与同义反复

**What to build:** 按 `audit-03.md` §2.3 的第 1、2、3、4、12、16、18、19、21、22、24 条改 `tests/test_62_viewport_timeline_binding.py`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc03`（branch `test-cleanup/03-viewport-parser`）
**Files:** 只改 `tests/test_62_viewport_timeline_binding.py`。`account_declaration_support.py`、`gui_entries_support.py`、其它 `tests/*` 一律不动。
**Depends on:** 无（helper 的删除归 07）

- `STEP` / `VIEWPORT` / `TIME_VIEW` 与 `_line_map`：改成按具名 `key=value` 取已知格、忽略未知格；产品合法加一格不再让整个模块红。`message` / `state` 这种带空格的尾巴仍按原来的边界取。
- 删 `help_versus_declaration_problems` 与 `test_the_help_reports_exactly_the_parameters_the_entry_declares`（帮助渲染与器械读同一份 `entry.params`）。
- 删 `account_line_of_a_step` 与 `accounting_line_problems` 的调用/import；保留 `assert_viewport_and_timeline_invariant` 的其它契约。
- 删 `words=` 参数与 `step["message"]` 的散文断言（播放、越界帧、离屏账、真窗口）。
- 删真窗口的 `"really uploaded"` 切句、`assertNotRegex(..., HEX64)`、整行 `[OK] gui viewport: ...`；改成解析 `backend` 这一格的值。
- `BATCH_IDENTITY`：改成解析具名域、容忍新增；要判的身份值与计数不变。
- `assertIn("bones=206", state)` 改成解析 `state_fields["bones"] == "206"`。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_62*' -j 2` 绿。
- [ ] 三条反证：给一份 `[VIEWPORT]` 读数加 `culled=0` → 解析仍绿；缺 `session_frame` → 红；`backend=Vulkan` → 红。
- [ ] 删掉的散文面写清：哪一面覆盖没了、重新立的条件。
- [ ] 只改上述文件；没有新测试文件。
- [ ] 提交到分支，回报 branch + sha + 原始读数。

## Readings

### 改了什么

- 三条读数的读法（audit §2.3 第 1 条，这一波最大的一处）：`[STEP]` / `[VIEWPORT]` / `[TIME-VIEW]` 不再整行钉正则。`STEP_HEAD` / `VIEWPORT_HEAD` / `TIME_VIEW_HEAD` 只读定长头（`index`，`[STEP]` 再加 `op` 那段标签），其余按具名 `key=value` 取格（`named_cells`）：不认识的格跳过，产品合法加一格不再让整个模块红。`state` / `upload_error` / `message` / `error` 这几格的值里带空格，取到下一个认得的格名为止（与改前的边界一致）。`viewport=WIDTHxHEIGHT` 拆成 `width` / `height` 两格（值不变）。缺一个认得的格 = 仪器读不懂这一行，红里点名缺哪个格与整行原文。
- 批身份（第 24 条）：`BATCH_IDENTITY` 那条全匹配正则删掉，改成 `identity_cells`（按 `名字:值` 取域）与 `identity_problems`（那几个域必须在、那几个数是数；多一个域不算问题）。用的地方：`conclusion_upload`、`upload_identity`、`ledger_expectations` 的"这是不是一批的身份"。
- 真窗口的后端（第 21 条）：`assertIn("[OK] gui viewport: requested=d3d11 backend=D3D11")` 改成 `gui_viewport_cells` 读 `requested` / `backend` 两格，只判 `backend == "D3D11"`。
- 真资产的骨头数（第 16 条）：`assertIn("bones=206", state)` 改成 `state_cells(state)["bones"] == "206"`（引号里的空格不算分隔）。
- `actions` 跟着 `_line_map` 的新形状走（头 + 具名格）；它那条整行 `ACTION_LINE` 正则随之删掉。
- 帮助那一族：`test_the_help_reports_exactly_the_parameters_the_entry_declares` 与它用的 `PROBE_ENTRY` / `A_PARAMETER_ROW` / `rendered_parameters` / `help_versus_declaration_problems` 一起删，`gui_entries_support` 与 `entry_page_text` 两条 import 一起删。
- 模块 docstring 加一行 tombstone（票 03 削过什么、什么条件下可以重新立）。

### 删了什么覆盖、什么时候能重新立

1. 帮助与声明的两向对账（第 2 条）。两侧是同一份源：帮助渲染就是循环 `entry.params`。这一面覆盖没了：帮助少印一个参数不再红。重新立的条件：帮助渲染与声明变成两份各自维护的源，或产品自报"帮助里印了哪些参数"的读数。
2. 会话账"读一次零行、做一次恰好一行"（第 3 条）：`accounting_line_problems` 与 `account_line_of_a_step` 的调用、`step["account_delta"]` 与声明的对账都删了（产品的 `the_one_line_verdict` 用同一份 `a_reading` 当场拒绝）。这一面覆盖没了：一次调用欠几行会话账不再由本模块判。重新立的条件：产品把"这一次调用是读还是做"报成具名格（例如 `step` 上多一格），由产品自己说，而不是测试抄一份名单。helper 本身的删除归票 07，这里只删调用与 import。
3. 措辞断言（第 4、12、18、19、22 条）：播放消息里的 `"3 ticks"` / `"5 -> 8"`；越界帧的 `"frame 41 is not in"` / `"[0, 40]"`；离屏账的 `"needs a REAL WINDOW"` / `"offscreen"` / `"NOT ONE upload happens"` / `"An empty ledger is NOT green"`；真窗口的 `"really uploaded"` 切句（拿消息里的次数与 `uploads` 比）、`"platform=windows"`、以及"新工程那条消息里没有 64 位摘要"。留下的标记与值：rc≠0、`status=refused`、越界后 `session_frame` 仍是 `0`、`ledger=unavailable(offscreen)`、`uploads=0`、`upload_identity="-"`、`upload_vertex_bytes="0"`、`platform=windows`（`[INFO]` 那一格）。这一面覆盖没了：拒绝时不点名不再红。重新立的条件：拒绝的成因进答案的具名格（`cause=` / `code=`），那时判那一格的值、再加一条反证。

### 读数

- 原始绿（改前，同一棵树 `7392e4b7`，`mise run build` 之后）：`build/test-results/20261026T133746Z-pattern-j2.txt` → `cases=15 passed=15 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 改后绿（隔离跑 3 趟，同一份 exe `c2e55c59…`，改后不再重建）：`20261026T134255Z` / `20261026T134634Z` / `20261026T134703Z` → `cases=14 passed=14 => green`；`[MODULE] window_cold_starts=15 window_cold_start_budget=25`（少的那一条是删掉的帮助渲染）。
- 兼容两趟（它们 import 本模块的 `steps` / `viewports` / `BATCH_NUMBERS` / `ledger_cells_of`）：`test_178*` `20261026T134526Z` → `cases=5 green`；`test_181*` `20261026T134543Z` → `cases=4 green`。

### 反证（在捕获的读数副本上做，产品源码没动）

副本与脚本在 `build/test-tmp/t62-proof/`（`offscreen.txt` / `real.txt` 是真跑捕获的 `[STEP]` / `[VIEWPORT]` / `[TIME-VIEW]` / `[OK] gui viewport:` 行；`proof.py` 只 import 本模块的读法，不改任何文件）。正控：没改坏的捕获读数照旧读成绿（op 2：`session_frame=5`，`uploads=0`，`ledger=unavailable(offscreen)`）。

1. 加一格仍绿：`[VIEWPORT]` 行加 `culled=0`、`[STEP]` 行加 `skin_ms=0`、`[TIME-VIEW]` 行加 `theme=dark`，`assert_viewport_and_timeline_invariant` 仍绿，读到的值仍是 `session_frame=5` / `uploads=0` / `matched=1`；批身份加一个域（`…/culled:0`）的 `identity_problems` 是空。
2. 缺 `session_frame` 红：`AssertionError: a line of this kind exists but it carries no 'session_frame': the INSTRUMENT is broken (a cell this module reads was renamed or dropped on the product's side), not the product; the line is:` 后面跟着整行原文。
3. `backend=Vulkan` 红：`AssertionError: 'Vulkan' != 'D3D11' : the real window drew on backend=Vulkan and this arm asks the D3D11 one: [OK] gui viewport: requested=d3d11 backend=Vulkan adapter="Intel(R) Arc(TM) Graphics" …`；同一行没改坏时读到 `backend=D3D11`（`requested=d3d11`）。

### 未决

- `tests/window_ledger.py` 里 test_62 的预算理由还写着那次帮助渲染与旧计数（预算 25 仍成立：实测 `window_cold_starts=15`）。该文件不在本票 `Files` 里，没动。
- `actions` / `ACTION_SIG` / `ACTION_CELLS` 在本仓没有任何调用者（改前也没有）；按票只把它迁到新读法，没删。
- `BATCH_NUMBERS`（整串 `frame:/start:/…/indices:` 的全匹配）留在本模块给 `test_177` / `test_178` 用；那两条仍会把"加一个域"读成非批身份（本票 `Files` 不含它们）。
- `hashlib` 与 `FIXTURE_BONES` 在本模块里没有读者（改前就没有），没顺手删。

