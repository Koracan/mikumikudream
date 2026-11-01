# 06: 缓存只有一处，计数器搬去测量处

**What to build:** 会话与时间线上散着的十来格缓存成员搬进一个会话持有的缓存对象：状态快照与它的版本戳、行模型那一份、装配出来的那一份、编辑数据摘要、产物证据、相机摘要。计数器（例如算过几次内容摘要）搬去与相位表同一处的测量家。算子可以借缓存，但不许自己持有。

**Blocked by:** 05.

**Status:** resolved

- [x] 会话与时间线上没有散落的缓存成员；声明为可变的成员只剩缓存对象里的那几格
- [x] 同一份状态下连问两次，答案逐字节相同，且第二次是从缓存命中（可判的迹象：算过的次数不增）
- [x] 会话身上不再有任何计数器；相位读数仍然报得出它自己那一本
- [x] 缓存的键仍然是状态版本：改一次会话之后，早先的缓存不再命中
- [x] 判据：既有读摘要/装配/行模型的那些判据一条都不改仍全绿

## Comments

做了什么

- 缓存只有一处：新增 `src/session/session_cache.h`（`SessionCache`，一格一个槽：状态快照与它的版本戳、行模型、装配出来的那一份与这一次调用交出去的那一张画面、编辑数据摘要、逐模型产物证据、相机摘要、世界尾段被驳回一次的那一格），`AppSession` 与 `TimelineSession` 各持一格 `mutable SessionCache cache_`。散在两边头文件里的十六格 `mutable` 成员全删，读者改成向缓存要，键的比较各只有一处（`the_state_still_answers` / `the_edit_digest_for` / `the_product_evidence_for` / `the_camera_digest_for`）。`AppState` 与版本戳 `AppStateStamp` 搬到 `src/session/app_state.h`（戳上加 `the_same_version`，一次比完，取代原来手写的那一大串早退），`AppViewport` 搬进缓存那一份头（它本来就是缓存交出去的那一格）。`ExportWorldPolicy` 里那格一次性闩（`tail_rejected_`）也搬进缓存，策略改成收一个指针，自己一格可变的都不留。
- 时间线的帧缓存成员改名 `frame_cache_`，把 `cache_` 这个名字让给唯一的缓存对象。
- 计数器搬去测量处：`TimelineSession::content_digests_computed_` 与它那个读法删掉，换成 `phase_ledger.*` 里与相位同一本的 `content_digests_computed()` / `note_a_content_digest_was_computed()`，并由 `phase_totals_reset()` 一起清零（清零点与原来自增零点完全相同，所以读数不变）。
- 相位改名：`Phase::StateAndLog` → `Phase::State`、名字 `state_and_log` → `state`（它不再落任何一行账，名字里那个 log 已经没有对应物）；四处按名字取相位的名单跟着换名。
- 日志收尾：`AppSession::carry_session_log()` 与 `TimelineRun::log` 在会话侧的写法一起删掉 —— 开场的说明本来就先写在那一本、再由 `log_ = meta_.log` 整本抄进会话自己的 `log_`，一份事实两处存放，而 gizmo 那一侧还会再抄一遍（同一批装载警告于是重复出现）。现在开场说明只写进 `log_`（`open()` 开头清它、结尾不再整本覆盖），命令行与探针读到的字节不变：`open()` 里那 23 处 `meta_.log.push_back` 改成 `log_.push_back`，逐字未动。
- `TimelineSession::open()` 现在整格清缓存（`cache_ = SessionCache{}`）。AppSession 装载时换的是一份新的 `TimelineSession`，所以这一句对产品路径是空操作；它管的是"同一个对象开两次"那种情况下几格摘要会跨会话留着。

量到的前后数字

- `src/session` 里 `mutable` 声明：16 处 / 2 个头文件 → 2 处 / 2 个头文件，而且剩下这两处就是那两个缓存对象本身（`app_session.h:764`、`timeline.h:919`）。
- `content_digests_computed_`：6 处 / 3 文件 → 0。
- `carry_session_log` 与 `meta().log` / `meta_.log`：32 处 / 5 文件 → 0。
- 相位名 `state_and_log`：9 处 / 7 文件 → 0。
- 整条：30 个文件、+406 / −341 行；新增 2 个文件（`src/session/app_state.h`、`src/session/session_cache.h`），删除 0 个。
- 缓存命中（无窗口宿主 + 控制端口，读 `phases` 的 `calls` 前后之差）：
  - 编辑数据摘要连问两次：值同一枚（`cc9c9f3f160007b7…`），第一次 `edit_digest` +1、第二次 +0。
  - 状态连问两次：两封答案逐字节相同（`changes` 都是 6）、`state` 那一相 +0。
  - 行模型连问两次：两封同上（15 行）、`row_model` 第一次 +1、第二次 +0。
  - 改一次会话（`edit_pose py=1.5`）之后再问摘要：值变了（`2c93d2d9af245c46…`）、`edit_digest` +1 —— 键仍是状态版本，早先那一格不再答。
- `phases` 那本账仍报十条（`state` 在里头）；`mise run lint` 静默。

删掉/改写了哪些判据，为什么

- 只改名字、不改判什么：`tests/test_102_command_phases.py`、`tests/test_109_the_cost_stops_growing_with_the_project_size.py`、`tests/test_330_one_command_one_state.py`、`tests/test_332_one_snapshot_per_version.py` 与 `benchmarks/session_action_cost.py`、`benchmarks/two_models_one_move.py` 里的相位名单（`state_and_log` → `state`）。相位改名是本票的一部分，这几处按名字取相位，不换名就红。
- 没有删任何判据，也没有为判缓存命中开新的观察口子：命中由既有的 `phases` 与 `digest` / `row_model` / `state` 三处答案判（读数见上）。

验收跑的命令与读数

- `mise run build`：绿（重排那一提交之后一次、两个提交之后各一次），`mise run lint` 静默。
- 窄跑 `mise run test --tier fast --no-build -j 4 --pattern 'test_330*'`（在只含重排的那一提交上、相位名还是旧的）：4 例全绿 —— 纯重排那一提交行为零变化。
- 窄跑（两个提交之后，逐族）：`test_239*` 14 例、`test_36*` 35 例、`test_292*` 3 例、`test_123*` 3 例、`test_102*` 2 例、`test_325*` 3 例、`test_361*` 7 例、`test_331*` 4 例、`test_190*` 8 例 —— 全绿，不新增红。
- 完整快档 `mise run test --tier fast -j 4`（HEAD a37a746f，工作树干净，stale=no）：`[RUN] tier=fast jobs=4 elapsed=509.7s cases=2115 pass=1976 fail=47 error=86 skip=6 unknown=0`。
  基线（main@b2de239e，`build/test-results/20261101T153756Z-fast-j10.txt`）：`cases=2115 pass=1987 fail=47 error=81 skip=0`，红的是 42 个模块 / 128 例。
- `mise run readings -- compare <基线> <本分支>`：`value: different (2093 case(s) identical and folded; 0 case(s) only in a; 0 only in b)`；红模块集合 42 → 42，无新增、无消失；逐例状态只有 11 处变化，全是这一份新检出与那一份老检出之间的场地差：
  - 5 例 test_34_session_camera 从 pass 变 error：它们读 `camera_dump` 这条子命令写出的 `build/test-tmp/t34-session-camera/*.jsonl`，而 `camera_dump` 在基线提交 b2de239e 上已经不存在（`git grep camera_dump b2de239e -- src` 零命中，它在 4395fd2e 与另外三个只有命令行的入口一起退场）；主检出里那些文件是 21:51 的旧产物（基线那一跑在 23:37），所以基线那 5 例是拿旧文件"恰好绿"。新检出没有那些文件，于是红。
  - 6 例 test_379 从 pass 变 skip：随包产物这一份检出没建，快档不建它。
  - 其余 112 处 `changed` 行是理由文本里的路径（工作树路径与主检出路径不同）与表演读数，不是判定。

与票文的偏差与原因

- 「会话身上不再有任何计数器」按"缓存算过几次"这一族落地：内容摘要那一格搬走，状态快照的重算次数进了缓存对象（`StateSnapshot::changes`，它就是答案里 `changes` 那一格）。时间线上还留着 `evaluations_` / `cache_hits_` / `cache_misses_` / `rewinds_` / `rebuild_requests_` / `world_edits_` / `edit_records_written_` 这几格：它们是"这一跑算了几次 / 重建了几次"的读数（逐帧 before/after 差、`TimelineRun` 与 `state` 的答案读它们），不是缓存命中计数；把它们搬去进程一级的那一本账，同一进程里两份会话就会共用一个数（新造第二处来源），所以没搬。要让它们也离开会话，得先给"一次会话自己那一本测量账"一个形状，那不在本票。
- 两本日志只删了一本：删的是 `TimelineRun::log`（会话那一侧的 `meta().log`）连同 `carry_session_log()` 与 gizmo 那一侧的整本复制；`TimelineSession::log_` 与 `GizmoSession::log_` 留着 —— `log_` 是这一条命令自己的叙述，被 test_36 的 `[WARN] motion_edit.source_not_reproducible` 与 test_239 的 `content_digests=` 当读数读（前者是既有判据、后者是既有读摘要的判据），删它等于删掉两条绿判据的证据面。`GizmoSession::log_` 与它那个游标（探针把会话的叙述逐条抄进自己这一本）属于 09 那一侧。

边界外、但必须有人做的

- `tests/test_34_session_camera.py` 的五条用例只在有旧 `camera_dump` 产物的检出上绿（见上）。要让它们立得住：要么把那份对照换成会话里的读数算子，要么按 spec 整份退场 —— 两条都不在本票。
- `test_379_the_artifact_claims_no_test_injection` 的六条需要随包产物，快档在任何新检出里都是 skip；与本票无关，只是基线那一跑恰好有那份产物，读数的对比要按这一点读。
