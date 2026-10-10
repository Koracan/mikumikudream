# 02: 模式是会话状态的一格，切换它是一条会话命令

**What to build:** 预览模式从"每次运行的一个入口参数"变成**会话状态的一格**：人、脚本、端口、判据读到的是同一格；切换它是**一条会话命令**（GUI 菜单挂同一个命令名）。缺省按"有真窗口**且**画得出来"分。切换不算一次编辑。

**Blocked by:** None (can start immediately)

**Status:** done（2026-10-10，分支 rtp/02-session-cell）

- [x] 会话状态里多出一格：字段名 `preview`，取值就是既有两个名字；端口、脚本、状态栏三处读到的是**同一格**。
- [x] 一条会话命令按**设值**的方式改它（不是取反）；不认识的名字**点名拒绝**、什么都不做、不退回缺省。
- [x] GUI 菜单有一个动作挂同一个命令名；命令进声明表之后随 `--api-json` 自动可见。
- [x] 缺省：有真窗口且画得出来 ⇒ 实时预览；否则 ⇒ 导出预览（无真窗口的既有判据零改动）。
- [x] 切换**不算一次编辑**：不进撤销栈、不改脏、不跟工程走（关掉工程再开回默认）。
- [x] 开场声明照旧可用（入口参数的名字与拒绝文本一字不改）。
- [x] 一条判据钉住"这一格与工程文件无关"（照编辑器相机那条先例的形状写）。

## 落在哪儿

- `src/gui/preview_modes.h/.cpp`（新）：两个名字 + **缺省规则**（`default_preview_name(真窗口且画得出来)`）。
  那一层 Qt 无关：会话命令声明表（`src/cli/embedded_python.cpp`）与入口参数表引的是同一份常量。
- `src/gui/timeline.h`：两个名字搬进 `preview_modes.h`；`TimelineRequest::preview` 重新定性为**开场声明**
  （装载时由会话那一格填进去；脚本入口不点名时它是空的，意思是"会话那一格自己定"）。
- `src/gui/app_session.*`：`AppState::preview` / `AppSession::preview_cell()` / `AppSession::set_preview()`；
  装载落点只有一处（`load_request`：空 ⇒ 缺省规则，点名 ⇒ 那一份，装载失败 ⇒ 原样退回）；
  开**新**会话（open_model / open_motion / open_project / 脚本入口 / new_project）回到缺省，
  切 profile（`reload_with_profile`）是同一个会话重建，这一格不动。
- `src/gui/session_executor.cpp`：命令分派 + 端口答案里多出 `preview` 一格。
- `src/gui/shell.cpp` + `app_actions()`：View 菜单两项（导出预览 / 实时预览）挂**同一条命令** `set_preview`，
  值写在 `AppAction::value` 里；可选中、勾的是会话那一格。
- `src/gui/timeline_cli.cpp`：`--preview` 的解析与拒绝文本一字未动；脚本入口不点名时把这一格**清空**交给会话。
- `src/gui/gizmo_session.cpp`：手柄那一族自己开只读会话，没有会话那一格可问 ⇒ 缺省导出预览（拖拽跨模式判据因此写得出来）。

## 实测读数（全部从一次真跑里取；机器：Windows-11-10.0.29683-SP0 / AMD64 / 14 cpus，醒着）

快档：`mise run test` ⇒ `[RUN] tier=fast jobs=8 elapsed=195.0s cases=2218 pass=2218 fail=0 error=0 skip=0 unknown=0`
（`perf=7`；本模块 23 条，`window_cold_starts=5 window_cold_start_budget=5`，块耗时 8.4 s）。

| 读数 | 值 |
|---|---|
| 离屏控制端口（夹具 single-joint-pendulum.pmx/.vmd）开完会话 | `state()["preview"] = "export"` |
| 同一窗口上 `set_preview('real-time')` 之后 | `= "real-time"`（ok，rc=0） |
| 再 `set_preview('nonsense')` 之后 | `= "real-time"`（**没动**），rc=2，拒绝句点名 `nonsense` / `export` / `real-time` |
| 撤销深度 / 游标跨这一步 | 一格都不动（`not_an_edit` 判据两份读数相同） |
| 三处同格 | 端口答案 `preview=real-time`、脚本自己 `state()['preview']` = `real-time`、命令日志那一行 `preview=real-time` |
| 真显示窗口（QT_QPA_PLATFORM=windows） | `preview = "real-time"`（端口与脚本两个面一致） |
| 窗口探针（离屏）触发菜单动作 | 状态行 `preview=real-time`、状态栏 `preview=real-time`；同一个动作之前状态栏是 `preview=export` |
| `--api-json` | `session` 块里有 `set_preview`，`params[0].values = ["export","real-time"]` |
| 写出来的工程文件 | 53 个成员，**没有一个叫 `preview`**；再 `open_project` 读到 `export`（缺省） |
| `--preview realtime`（脚本入口） | rc=2，`[FAIL] entry 'python' needs --preview export or real-time (the two starting points of the world), got 'realtime'; nothing was done` |
| `--preview real-time`（脚本入口） | rc=0，脚本自己印出 `CELL real-time` |

## 反证在哪里红的（源码级，改回去再转绿）

1. `default_preview_name()` 一律回 `export` ⇒ 8 条红，其中
   `the real-display window: the session's preview cell is 'export' while this platform earns 'real-time'`。
2. 不认识的名字被接受 + 切换不落格 ⇒
   `the switch: after set_preview('real-time') the cell is 'export'`、
   `an unknown preview name ('nonsense') was accepted`。
3. （单独一轮）`open_project` 不再把这一格带回缺省 ⇒
   `the reopened project: the session's preview cell is 'real-time' while this platform earns 'export'`。
4. 模块内还有一批"喂弄坏读数"的反证臂（控制臂先自证本来是绿的）：切换落空、撤销栈多一格、
   工程文件里有 `preview` 成员、这一格跟着工程走、三个面读出一个别的值、出口少了这条命令 /
   闭集少一个值 —— 每一条都点名它比的是什么。

## 给下一条车道的边界

- 缺省规则只有一份实现（`default_preview_name`），而"这一格"的读写只有 `AppSession` 一处。
- **切模式之后世界怎么跟上不在本票**（票 05）：`set_preview` 只改这一格与"下一次装载跑哪一份"，
  不重建会话（重建会清撤销栈，与票 05"跑到你站的那一帧"的语义冲突）。
- `timeline_dump` / `timeline_probe` / `timeline_window` 三条路**不用** `AppSession`（它们自己开
  `TimelineSession`）⇒ 它们的缺省仍是导出预览，`--preview` 照旧点名可用。哪一条要改成跟随会话那一格，
  属于把它们接到会话上的那一票。
- `tools/skill_prose.md` / `tools/control_port_prose.md` 里"export is what a session runs unless it is
  asked for the other"这句现在只对**没有真窗口**的会话成立（票 08 那一族改这三份随包文本）。
