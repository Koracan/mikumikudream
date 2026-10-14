# cli-session-host：落地顺序与现场

base 提交：`a9126f84`（工作树干净；设计那批在 `7ac1e050` / `02a7499e`）。

## 顺序（票面为准，`.scratch/cli-session-host/issues/`）

01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 → 10

票面已定（2026-10-14，用户回复"都取推荐"）：

- 07 的 blocked-by 补上 05（装载是 05 的范围）。
- 08 在一个分支里按模块分批落地（一批一 commit），不切票。
- 10 独立成票，等 04 落地。

## 每票的验收口径

- 一票一 commit，前缀 `clihost:`；实现者报自己那趟 `mise run build` + `mise run test`（快档）的读数与结果文件路径。
- lead 独立复核后收账（标 landed、记上 lead 那趟读数）；集成点跑 `mise run test --tier full`，动到测试机器时追加 `--tier self-test`。
- 顺序不并行：01→06 这条链上各票落在同一批文件上（会话、端口表、命令行入口面），并行工作树会互相打架。
- **一票一工作树**（票 02 起；仓库传统，即使只有一个写者）：`git worktree add -b clihost/NN ../mmdm-wt-NN <当前 main>`，实现者只在它那棵树里干活；主树归 tech lead（集成档在主树跑）。`.dsh` 资源与 mise 信任都自动落到主检出那一份，不用每个工作树各配一遍。

## 进度

- 01 **landed**（main `b1a1fe4a`）—— 会话实现住进 `src/session/`（不链 Qt 的 `mmdm_session`）；lead 独立复核：快档 2620/0、全量档 3022/0、自检档 260/0，库图逐条查过。
- 02 **landed**（main `838b8e4a` + 补账 `3f2cc1e9`）—— 宿主持有会话 + 控制端口 + 串行队列（`src/control/host.*`），端口核心搬进 `src/control/`（不链 Qt），窗口是宿主上的视图；`state` 那块渲染落进共享那一半（`src/session/session_state_json.*`）。lead 独立复核：快档 2620/0、集成全量档 3022/0、自检档 260/0。
- 03 **landed**（main `e40c5040`）—— 第一台没有窗口的宿主：`mmdm --session start|stop|host` 三条手势（不作算子、不带值点名拒绝）、父进程有界等待后印端口与 pid（超时"什么都没发生"并收掉子进程）、无视图宿主上 `state` 走共享渲染、新增控制类 `quit`、新判据 `tests/test_133_the_first_windowless_host.py`（24 例，正控 + 反证 + 对照臂；runner 自己那行 `window_cold_starts=0`）。lead 独立复核：快档 2644/0、自检档 260/0、集成全量档 3046/0。注：这个 agent 第一次**静默退出**过（未提交的改动留在树里），唤醒后续做并交付。
- 04 **在跑**（工作树 `../mmdm-wt-04`，分支 `clihost/04`，从 `e40c5040` 切出）—— 端口按宿主**编译期组合**界面层那一半。
- 另有一条**独立**的票在并行跑：`.scratch/splitting-long-files/`（拆 >1500 行的文件，工作树 `../mmdm-wt-split`，分支 `split/01`）—— 它不进本 feature 的依赖链，按"文件不冲突才拆"的节奏由 lead 喂下一批。

## 现场纪律

- 写文件偶发 `ReplaceFileW EIO (Win32 1175)` ⇒ 重试即过，重试前先 `read` / `grep` 确认哪一处真的落了。
- 行尾：`docs/` 与仓库根 md 是 CRLF，`.scratch/` 是 LF（ADR-0016）。
