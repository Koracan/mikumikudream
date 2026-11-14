# 24: 没人解析的那套把手语法

**What to build:** 删掉两处只有声明与定义、没有任何调用者的函数：(s        ) => Q + s + Qparse_gizmo_op(s        ) => Q + s + Q（`src/session/gizmo_session.cpp:233`）与 (s        ) => Q + s + Qgizmo_op_syntax_text(s        ) => Q + s + Q（`src/session/gizmo.cpp:465`）。它们的读者是上一轮删掉的那条探针（`run_gizmo_session`），探针走了，语法还在。

**Blocked by:** 07（它在动 `gizmo_session.h` 一带，等它那批落地再做，免得白解冲突）

**Status:** resolved

- [x] 先量：这两个函数各自多少行；它们独占的类型与分支（解析出来的 `GizmoOp` 种类、语法说明那几句、只为它们存在的辅助函数）
- [x] 删的时候连根拔：只被它们用的种类与辅助一起删；`GizmoOp` 自己仍被活代码构造，留着
- [x] 三样绿；`--api-json` 两跑逐字节不变；件数净增减 ≤ 0（这一票是纯删，应当是 0 或负）

## Comments

实测（`22f88469`）：(s        ) => Q + s + Qparse_gizmo_op(s        ) => Q + s + Q 全树 2 处命中（声明 + 定义），(s        ) => Q + s + Qgizmo_op_syntax_text(s        ) => Q + s + Q 同样 2 处；同族的 (s        ) => Q + s + Qcombine_drag_results(s        ) => Q + s + Q 有 2 处活调用者，**不要删**。

来源：票 05b 的收尾报告（它删了 `run_edit_op` 却没动这套语法，理由正当：那是另一处的事）。

### 落地

- 第一提交（`241a6f82`，-294 行）：`parse_gizmo_op`、`gizmo_op_syntax_text`，以及只被它们读的 `gizmo_drag_grab_syntax_text`、`gizmo_handle_mode_list`、`parse_gizmo_handle_mode`、`parse_gizmo_handle`、`parse_gizmo_space`、`parse_gizmo_constraint`、`parse_pixel`、`parse_float_text`、`parse_int_text`。
- 第二提交（-77 行）：`GizmoSessionRequest::ops`（零写者）、`validate_request` 的 `require_ops` 分支、`GizmoSession::open`、`open_own_gizmo_session`、`timeline_request_of`，以及随之只剩写者的 `start_frame` / `end_frame` / `profile` / `preview` / `ik_graph_path` / `substeps` / `upload_evidence` 七格。`GizmoOp` 与它的 11 个 `Kind` 一个没动：`run_op_inner` 仍逐个分派，其中三个仍由 `app_session_edit.cpp` 构造。
- 删前零调用者命中（扫 `src` / `tests` / `tools`）：`parse_gizmo_op` 2 / 0 / 0；`gizmo_op_syntax_text` 2 / 0 / 0；`validate_request` 5 / 0 / 0（5 处是定义、声明与三个调用点，其中 `app_session_load.cpp` 那一处传 `require_ops=false`）；`GizmoSession::open` 1 / 0 / 0（`.open(` 在 `src` 的 7 处逐条看过：5 处 Qt、2 处 `TimelineSession::open`）；`open_own_gizmo_session` 2 / 0 / 0；`timeline_request_of` 3 / 0 / 0；`request.ops` 1 / 0 / 0。`open_and_load` 仍是活的（4 个测试翻译单元调它），没动。
- 三样绿：`mise run build` rc 0；fast 1489 / 0；self-test 398 / 0（与主干基线相同，件数 0 增 0 减）。
- `--api-json` 两跑 sha256 `a9aa73ed…e86952a`（67763 字节），与删前逐字节相同。
- `--help` 里从来没有这套语法（全树 `pick:<x>`、`scrub:<frame>` 零命中）；说它有这句话的，只有被删掉的那句 "the syntax is in --help"。
- 今天由什么保证：人写的 op 文本合不合语法——没有文本入口能进到会话（`GizmoOp` 只由 C++ 构造）；`--gizmo-op` 必须指名——没有任何调用者会问这句话。两条都没有补判据。

