# 06: 帧步进

**What to build:** 一条步进算子：给相对帧数，越界夹到首末帧；键盘 ←/→ 走一帧、PgUp/PgDn 走十帧，走的是同一份键位表。步进不推进物理世界。

**Blocked by:** 04 时间视图，05 键位表与带修饰键的按键入口

**Status:** done（实现 commit `47f82739`，合入 main 时 rebase）

- [x] 步进算子存在：相对帧数、越界夹取、首末帧两端都能到达
- [x] ←/→ 走一帧、PgUp/PgDn 走十帧，键盘与脚本两条路都成立
- [x] 步进后帧号变了而世界的拍数不变（不推进物理）
- [x] 每按一次恰走一步，不合并、不补拍

## Comments

一条步进算子：`step_frame(frames)`（会话算子，`SessionDeclKind::Action`，参数 `frames` 为相对整数帧）。
它把游标夹到 `[meta().start_frame, timeline_end()]` 之后走 `move_cursor`（不是 `go_to`），所以游标换帧而
世界不动；`frames=0` 点名拒绝，边界上再走一步是成功并说清"夹到首帧 / 末帧"，不是静默拒绝。
键位表加四行（票面说"三行"，但点名的组合是 ←/→/PgUp/PgDn 四个；按"一个组合一行"写了四行，PgUp/PgDn
是两行）：`left -> mmdm_action_step_back_one`、`right -> mmdm_action_step_forward_one`、
`pageup -> mmdm_action_step_back_ten`、`pagedown -> mmdm_action_step_forward_ten`。四个菜单项都在 View 菜单，
参数是 `frames = -1 / 1 / -10 / 10`，落点都是 `step_frame`；窗口里没有第二份键名。

判在 `tests/test_198_frame_stepping.py`（11 条）：一扇离屏窗口（`--profile stable`）走完整串按键，一台没有窗口的
宿主（`mmdm.exe`，不链 Qt）用同一批会话算子走脚本那条路。期望值来自样机动作的首末帧（0 / 40）与产品自报的
格子；不读 src 下的文本、不取时间。

一（夹取，脚本那条路）：宿主上 `state` 的两格 `frame` / `world_frame` 依次读到
opened 0/0 -> `step_frame(-1)` 0/0（首帧再退一步仍在首帧，且 ok）-> `step_frame(1)` 1/0 ->
`step_frame(10)` 11/0 -> `step_frame(-10)` 1/0；`set_frame(12)` 后 `-10` 得 2/0、`+10` 得 12/0；
`set_frame(40)` 后 `+1` 与 `+10` 都得 40/0（末帧再进一步仍在末帧，且 ok）；`set_frame(0)` 后 `-1` 与 `-10`
都得 0/0。窗口那条路的同一件事：首帧按 ← / PgUp 后 frame 仍是 0，末帧按 → / PgDn 后仍是 40，四次都 ok。

二（←/→ 一帧、PgUp/PgDn 十帧，两条路）：脚本路见上（±1、±10 各判一次）。键盘路：`window_key` 按 right 从 0 到 1，
连按三次到 2 / 3 / 4；`set_frame(12)` 后 PgUp 到 2、PgDn 回到 12；每次按键的答案都报
`action=mmdm_action_step_*`、`landed=step_frame`、`keymap_consulted=true`。键位表读数报这四行分别是
left / right / pageup / pagedown，菜单那一侧带着同一组合（Left / Right / PgUp / PgDown），
`menu_target=step_frame`、`same_combination=true`、`menu_row_enabled=true`；表里共 7 行（原 3 行 + 新 4 行）。

三（帧号变、世界不变）：脚本路的每一格都读 `state` 的 `frame` 与 `world_frame` 两格：世界从打开起一直站在
0，而游标从 0 走到 1 / 11 / 1 / 2 / 12 / 40 / 3，`world_frame` 一个都没动（见上面每一对数字）。每一条步进答案
自己的 state 块也在同一次调用里报这两格（frame 已变、world_frame 未变），所以这不是"事后被别的读推过去"的读数。
窗口那条路不判这两格：探针每观察完一次调用就用自己的 `[GIZMO]` 证据在游标处装配（`evaluate_at`），于是窗口进程里
任何事后读到的 `world_frame` 都等于游标；这一步在窗口里没有重新装配，从该步的 `[VIEWPORT]` 行看得到
（游标从 2 按 ← 到 1 时 `session_frame=1` 而 `scene_frame=2`、`conclusion_upload=-`），但这条只作为手工读数记录，
不进判据。

四（每按一次恰走一步）：窗口里连按三次 → 游标 2 / 3 / 4，每次之后时间视图读数的 `frame` 与 `frame_text`
都跟着会话（"3" / "3"），不是第二份；宿主上连走三次 → 1 / 2 / 3，`world_frame` 始终 0（不补拍）。
`step_frame(0)` 两条路都点名拒绝且游标与世界一格不动。

红过的注入（都已复原，复原后同一模块 11/11 绿）：

- 把 `step_frame` 里的 `move_cursor` 换成 `go_to`（步进推进世界）：三条判世界那两格的用例红，判词要点
  "press 3: the world moved to 3 - a press must not add a beat"、
  "forward_ten_from2: the world stands at 12 while the session opened at frame 0 - a step must not run the world"、
  "forward_ten_at_end: a step at the end ran the world (world_frame=40)"。
- 去掉夹取（`target = asked`）：两条边界用例红，判词要点 "forward_ten_at_end: the step was refused instead of
  clamped: '... frame 50 is not in [start, end] = [0, 40] ...'"、"key_left_at_start: the key was refused:
  '... frame -1 is not in [start, end] ...'"。
- 把 `mmdm_action_step_forward_one` 的 `frames` 从 1 改成 2：一条一帧的判据红，判词要点
  "right from the first frame: the cursor stands at 2, and the step promised 1"。

跑过的命令：`CMAKE_BUILD_PARALLEL_LEVEL=5 mise run build`；
`mise run test --no-build --pattern 'test_198*'`（11 passed）、`'test_59_*'`（15）、`'test_195_*'`（10）、
`'test_82_*'`（4）、`'test_183_*'`（2）、`'test_run_all_cold_start_budget*'`（5）；不带 --pattern 的快档
`mise run test --no-build` 在 `0add896b` 上 1529 passed / 0 failed / 0 skipped / 0 unknown（175.2s，green）。

判不了的与偏离：

- "不合并"按"N 次调用 = N 帧"判；步进这条路上没有定时器或队列，但 OS 的按键自动重复本身不在判据里（那要时间）。
- 游标换帧清手势覆盖是 09 的规格，`move_cursor` 里那一处没改、也不由本票判。
- 窗口的"世界那两格"如三所述判不了（探针自己的装配证据会把世界推到游标）；那两格判在没有窗口的宿主上
  （spec 的接缝 2 明写步进属于无窗口会话事实）。
- 窗口侧为了让"只挪游标"不变成"重新装配并推世界"，加了 `AppOutcome::cursor_only` / `AppCarriedEvidence::cursor_only`
  （`app_session.h` 的 struct 尾追加），`apply_outcome` 对它只同步控件、不装配；探针折叠答案时也照抄这一格。
  没有改 `src/session/timeline.cpp`。
- 票面写"键位表加三行"，实际是四个组合；按"一个组合一行"写了四行（PgUp/PgDn 各一行）。
- 既有 `test_195` 的键位表判据原来钉"表里恰好三行"，合法的第四行会让它误咬；先在 `c12c1856`（纯重排，产品未动）
  把它的射程改成"这三行都在、菜单都带着同一组合"，功能提交 `0add896b` 再加行。
- `test_59_window_wiring` 的动作表 / 账目表、`window_ledger` 的窗口预算与理由、`i18n/catalog.tsv` 的
  action / action_tip 行都跟着补了；`app_actions()` 只在表尾追加四行。


## 收尾补记（tech lead，合入后由我补）

快档不跑打包前置，所以这一票缺的那一条在 `--tier full` 的打包前置里才现形：四行 `readme.walkthrough.note.step_*`（en + zh）没写，打包器按"菜单多了一行，README 那一段就得跟着有人话"点名八处红。已在 `i18n/catalog.tsv` 补齐（en + zh 各四行，插在 `save_project` 与 `undo` 之间，保持既有排序），打包前置随后绿（zip 72 项、30387765 字节）。
公开的账：`mise run test` 的快档看不到这一格，只有 `--tier full` 的打包前置看得到。
