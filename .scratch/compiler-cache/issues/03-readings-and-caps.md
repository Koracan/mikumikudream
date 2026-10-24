# 03 读数与上限：构建自己报这一次的命中率，缓存不给它涨成无主的大目录

Status: resolved
Type: task

## 问题

- 命中率必须是读数而不是判据（ADR-0037）：构建前后各读一次 `ccache --print-stats`，打一行差值。
- 缓存目录在树外（`%LOCALAPPDATA%\mikumikudream\ccache`），`mise run clean` 碰不到它 ——
  上限必须由我们给（`CCACHE_MAXSIZE`），并且这条要写进 docs。
- 计数不许手抄：本票每个数字都带它的生产者。

## Answer

- 读数由 `mise-tasks/build.py` 打，取的是 `tools/compiler_cache.py` 的 `read_stats` / `delta` /
  `format_delta`（生产者就是这两处）。样子见 `docs/build/compiler-cache.md`，实例：
  ```
  [INFO] compiler cache: ccache 4.14.2 -> C:\Users\korac\AppData\Local\mikumikudream\ccache | basedir <树> | max 10G
  [INFO] compiler cache: 455 requests: 454 hit / 1 miss (99.8%)
  ```
  关掉缓存时不打第二行（没有读数可打），而不是打一句 "could not be read"。
- 上限 `DEFAULT_MAX_SIZE = "10G"` 是 `tools/compiler_cache.py` 里唯一一份，经 `CCACHE_MAXSIZE` 交给 ccache；
  第一份全量缓存实测 41 MB（`No automatic cleanup needed (size 41.0 MB, files 1073, max size 10.0 GB)`，
  来自 `.dsh/spike/cc/dbgc` 里那次带 `CCACHE_DEBUG` 的构建日志）。455 个 TU 只有 41 MB —— 上限 10 G
  够多留好几套工具链（也够它自己去 LRU 之前不至于无声涨成几十 G）。
- 清的理由与做法写在 docs（树外目录，`mise run clean` 不管它）。
