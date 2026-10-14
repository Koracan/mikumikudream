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

## 现场纪律

- 写文件偶发 `ReplaceFileW EIO (Win32 1175)` ⇒ 重试即过，重试前先 `read` / `grep` 确认哪一处真的落了。
- 行尾：`docs/` 与仓库根 md 是 CRLF，`.scratch/` 是 LF（ADR-0016）。
