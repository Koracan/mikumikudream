# 收尾：工程文件一份格式，两条编码

Status: done。六张票的实现、验收与读数都在各自的票里；这一份只放收尾那一趟整跑、与基线的对照、spec 的 Out of Scope 在仓库里的现状，以及清理。

## 落地

- 产品侧只剩一个模块：`src/format/` 装布局表（每个结构体一份 `describe`）、唯一的遍历器、文本编码、二进制编码与 Schema 导出；算子层只调用 `write_project` / `read_project`，不再自己拼树。
- 格式号 = sha256(布局规范文本) 的前 4 字节，按大端写成 8 位小写十六进制，最终是 `fe8a4731`；文本包装层的 `format`、二进制头第 8..11 字节、Schema 的 `$id` 三处同一个号。
- `save_project(path, encoding)` 闭集 `binary,text`，缺省 `binary`；`open_project(path)` 凭文件头选解码器；扩展名在两侧都不参与。`MMDM_API_VERSION` 28 → 29。
- zlib 1.3.1 vendored 在 `third_party/zlib`（`4e4cbd77`），只做熵编码。

## 收尾整跑

`mise run test --tier full -j 8`，读数 `build/test-results/20261123T091717Z-full-j8.txt`（head `d2bbe6b8`）：

- `cases=514 passed=514 failed=0 errored=0 skipped=0 unknown=0 => green`，`[RUN] elapsed=367.4s`。
- 与基线 `build/readings-closeout/20261123T042959Z-full-j8.txt`（head `f8a37b2b`，`cases=497 passed=494 skipped=3`，`elapsed=212.2s`）的 `readings compare`：`cases 497 -> 514`、`passed 494 -> 514`、`skipped 3 -> 0`。

基线的合法性：`f8a37b2b..d43d9b77` 之间 `src/`、`tests/`、`CMakeLists.txt`、`third_party/` 逐字节无差异（那两条提交只动 docs 与 issues），所以它是"这次改动之前"的同一份产品。

模块级增减：

| 模块 | 基线 | 收尾 | 为什么 |
|---|---|---|---|
| test_129 二进制编码与头部 | 无 | 12 | 新判据（票 03） |
| test_139 跨编码往返 | 无 | 10 | 新判据（票 06） |
| test_46 导出的 Schema | 无 | 11 | 新判据（票 04） |
| test_82 动作来源 | 14 | 无 | 主语已退役（动作来源成员删除） |
| test_81 最大键帧 | 13 | 11 | 时间轴两个旧端点的两臂退役 |
| test_118 transform 是一次模型写 | 14 | 12 | 未知成员桶的两臂退役 |
| test_84 时间视图的末端 | 6 | 5 | stale `end_live` 一臂退役 |
| test_123 / 125 / 126 pmm | 9 / 7 / 5 | 8 / 6 / 4 | 各少一条依赖本机 `.pmm` 的用例（按用户要求删掉） |
| test_107 / 109 文件行与对话框行 | 4 / 7 | 5 / 8 | 窗口按名字挑编码（票 05） |

净 +17。涨的是新主语，减的是主语已退役的那几类；没有一条判据为了"保持绿"被削弱，也没有一条新接缝为判据而开。

一处提示行（不是判据）：收尾那一趟里 `test_36_deterministic_relink` 的冷构建块记到 314.5 s（基线同一模块 166.1 s）。单独再跑一次同一模块是 120.2 s（`build/test-results/20261123T092140Z-pattern-j8.txt`，rc=0），所以那一趟是它与同一份检出上另一个构建抢机器，不是这次改动的代价。

## spec 的 Out of Scope 在仓库里的现状

- 其它落盘物的格式系统：`src/io`、`src/bake`、`src/physics`、`src/eval`、`src/cpu_render`、`src/gpu_render`、`src/host`、`src/gui/qml` 在这条链上一行没动。
- 会话与文档本身的流式构建：只有编解码器的 I/O 是流式的，文档仍在内存里建。
- 旧形状的迁移路径：`src/format` 里没有 `legacy` / `migrat` / `old_root` / `fallback` 任何一种分支；根上没有 `format` 的文本被拒绝，旧根形状没有读分支。
- 随机访问与内存映射：格式模块里没有 `mmap` / `MapViewOfFile`。
- 文本编码的压缩：文本编码器里没有 `compress` / `deflate`。
- `save_project` 的答复格子与落盘原子性：`install_bytes` 与 `src/core/file_ops.*` 零改动，答复仍是 outputs / instances / reference / camera_keys / undo_depth / undo_cursor 六格。
- 动作、PMX、VMD 的读写路径：零改动。

## 读数

- 体积（`tools/project_volume_readings.py`，产物落 `build/test-tmp/project-volume/`，被 `/build/` 挡住）：同一份会话 text 6998 B、紧凑 JSON 3160 B、压缩后 812 B、二进制 336 B、键数 162。
- 提交进仓库的字节没有被当成任何判据的基准；判据里的字节基准全是它自己那一趟写出来的。

## 清理

- `git worktree list` 只剩主检出；`format/project-file`、`format/schema`、`format/roundtrip`、`format/window` 四条分支已删。
- 临时落在 `.dsh/wt/contract.md` 的那份落地契约随工作树一起留着，不进仓库。
