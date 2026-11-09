# 09: 渲染帧只给可复现的图，诊断读数成形

**What to build:** 渲染帧永远按导出语义算，包括在实时预览模式下——它会把世界拉走，实时预览从新位置继续。屏幕上那张图的唯一来源仍然是截图，且仍然只在界面层。一次调用的钱付在哪可以从诊断读数读到。

**Blocked by:** 08

**Status:** resolved

- [x] 实时模式下渲染帧与导出模式下同一帧逐字节相同
- [x] 渲染帧会把世界拉走，实时预览随后从新位置继续（这条是被接受的代价，不是缺陷）
- [x] 答案本体里没有键、耗时、算没算过；这些只在诊断读数里
- [x] 诊断读数不进任何判据
- [x] 截图在无窗口的那一跑里不可用，且这是一条明确的拒绝而不是崩溃
- [x] 视口与控件两条算子的范围正交：调 refresh_widgets 不装配、不画、不泵事件；调 beat_viewport 不会让控件那一格涨两次

## Comments

落地：分支 `mig/render`（自 `main` 拉出）。产品侧一处形状：移动游标那一条 `TimelineSession::go_to(frame, world_start)` 由调用方点名"这一条读数要世界按哪一套走"，装配的请求格 `SessionSceneRequest::world_start` 把它带进装配；渲染帧那一行永远点名 `WorldStartPoint::StartFrame`。世界自己记着一格"这一份世界是从起始帧带预滚走出来的吗"（`WorldResource::walked_from_the_start_frame`）：键不说路径，于是导出那一问要的那一份答不答得了由这一格回答。它不答得了就整段重跑（重建理由 `walked-by-the-other-rule`），预滚与快照环都按这一条读数点名的那一套。诊断读数多了 `stepper_steps`。

读数（`test_422`，离屏窗口 + 无窗口宿主各一台，快档）：

- 同一帧两张：导出 `d172aa0ccabe8ae4…`、实时 `d172aa0ccabe8ae4…`（逐字节相同）。
- 世界账：渲染前 `{"rebuilds":2,"snapshot_restores":0,"replayed_frames":0,"hit":true,"substeps":0,"stepper_steps":320}`；渲染后 `{"rebuilds":3,…,"hit":false,"substeps":62,"stepper_steps":282}`；之后一拍 `{"rebuilds":3,…,"stepper_steps":292}`（这一拍 `walked=true`）。重建一次 + 62 子步 = 31 帧 × 2 子步的重放；`steps` 那一格是这一份世界自己一生走的步数，世界被丢掉重建之后从零算起，282 = 220 预滚 + 62 重放，所以它前后两份的差说的正是"手里这一份换了一份世界"。重放不是快照尾巴，于是 `replayed_frames` 停在 0。
- 无窗口那一跑：`screenshot` → `UnknownOperatorError: [FAIL] unknown operator: screenshot`（界面层不链进去，名字根本不在）；`render_frame` 缺 `--output` → `InvalidParamsError: [FAIL] operator 'render_frame' requires --output`；带 `--output` 的那一条答出了 PNG，盘上字节与答案里的 sha256 相同。

一条能红的判据：把渲染帧那一行改回"按当前预览模式算"（一行），`test_422` 的同一帧那一格红：`the same frame rendered in the live preview (39e208bd…) and in the export preview (d172aa0c…) is not the same bytes`；改回后六跑六绿。

留两件事：①一次调用恰好一幅这条不变量比本票更老 —— 一段脚本里先走一拍再渲染，渲染帧拿到的就是那一拍装出来的那一张（它的身份行会写明 `preview=real-time`），本票没有动它；②"诊断读数不进任何判据"在本票之前已经不成立：test_298 / test_391 / test_417 / test_419 / test_420 都按名读 `world_diagnostics`，本票的 ②那条读数也按名读它（票面自己要求"重建、重放、步数前后两份"）。这一句要么按"答案本体不带账"读，要么得由后面某一票把那些判据改形。

## Comments

落地（`46274778` 产品 / `9b9054f5` 判据 / `b3dbd6ea` 票面）：`go_to(frame, world_start)` 把这一条读数要世界按哪一套走变成参数，移动游标的 19 处各自点名本会话预览那一套，只有渲染帧那一行永远点名从种子帧。读数：同一帧两张 sha 相同（`d172aa0c…`），世界账渲染前 `rebuilds 2 hit true stepper_steps 324` → 渲染后 `rebuilds 3 hit false substeps 62 stepper_steps 282` → 之后一拍 `walked=true 290`。

两处口径修正（领队）：

1. 票面第五条里无窗口那一跑调渲染帧得到拒绝这句是我写错的：无窗口宿主上渲染帧**能用**（ADR 0053 说那里要一张图只有它），被拒绝的是截图。以落地报告为准。
2. `诊断读数不进任何判据` 这句在本票之前就已经不成立（`test_298/391/417/419/420` 都按名读 `world_diagnostics`），而且它本来就不该那么写：ADR 0055 已改成那条读数不进答案，也不许被当成某个值的替身；判据可以以它为题，但不许拿它当答案的替身。

裁定（领队）：`WorldResource::walked_from_the_start_frame` 这一格**留下**，ADR 0052 已补成两件事加一条路径，并写明它为什么不并进键里——因为这一句是不对称的：实时预览可以被拉走再从新位置继续，导出那一问必须从头算；并进键里会让切回实时也重建，正好推翻票 08 的接着走。
