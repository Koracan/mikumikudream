# 05 文档与 ADR

Status: resolved
Type: task

## 问题

- `docs/build/compiler-cache.md`：三格旋钮、缓存目录、怎么读命中率、怎么清、为什么便携构建不吃、
  以及"主树 → 工作树留 44 个 Qt 单元"这条天花板。
- ADR-0049：为什么是 ccache 不是 sccache；为什么必须 `CCACHE_BASEDIR` + `CCACHE_NOHASHDIR`；
  便携构建不吃缓存这条决定；被否决的几条（含"把主检出的根也算一个 basedir"，量过、无效）；
  以及量出来的数字。
- `docs/adr/summary.md` 一行摘要。

## Answer

- `docs/build/compiler-cache.md`（新）：环境与用法一页。
- `docs/adr/0049-the-compiler-cache-is-content-hashed-and-crosses-worktrees.md`（新）：决定、读数表、
  三条"缓存有没有改产物"的量法、被否决的、后果、射程。
- `docs/adr/summary.md`：末尾一行 0049。
- 票面与 ADR 里的每个数字都来自这三处之一：`.dsh/spike/cc/*.log` 里 `mise run build` 自己打的那一行、
  `build/test-results/*.txt` 的 header/counts、或 ccache 自己的 `--print-stats`。
