# ADR 只留当前事实：63 条 → 28 条

## 判据

- 条数 ≤28；`wc -l docs/adr/*.md` ≤900 行（含 `summary.md`）；单条软上限 25 行，合并条硬上限 40 行。
- 一次性读数（只验收这一次，不进 `lint`、不进 pre-commit）：`docs/adr` 之外 `ADR-\d{4}` 命中 0；`.scratch` 路径命中 0；`src/` 注释里的文档指针命中 0。豁免 `.scratch/`、`assets/oracle/`、`third_party/`、`docs/adr/` 与二进制。
- `mise run test` 快档绿。

## 映射

| 新 | 旧 |
|---|---|
| 0001 physics-purpose-and-start | 0001 0009 0021 0022 0023 |
| 0002 third-party-boundary | 0002 |
| 0003 qt-shell-and-own-kernel | 0003 |
| 0004 delivery-path | 0004 0010 |
| 0005 mit-and-binary-release | 0005 |
| 0006 own-project-format | 0006 |
| 0007 operators-and-frontends | 0007 0025 0026 0029 0041 0042 |
| 0008 mmd-coordinates | 0008 |
| 0009 fk-ik-takeover | 0011 |
| 0010 undo-and-transactions | 0012 |
| 0011 runtime-data-location | 0013 0014 0015 |
| 0012 line-endings | 0016 |
| 0013 window-holds-the-session | 0017 |
| 0014 text-is-not-contract | 0018 0019 0061 |
| 0015 test-tiers-and-blocks | 0020 0027 0028 |
| 0016 exit-codes | 0024 |
| 0017 agent-first | 0030 |
| 0018 control-port | 0031 0032 0033 0034 |
| 0019 previews-and-the-beat | 0035 0036 0040 |
| 0020 judgement-discipline | 0037 0043 0045 |
| 0021 digests-on-demand | 0038 |
| 0022 philosophy-above-adrs | 0039 |
| 0023 render-and-assembly | 0044 0047 0048 0062 0063 |
| 0024 drag-and-candidate-pose | 0046 0052 0060 |
| 0025 build-and-toolchain | 0049 0050 0057 0058 0059 |
| 0026 interface-state-homes | 0051 |
| 0027 ik-graph | 0053 |
| 0028 layout-and-row-model | 0054 |

删除：0055（活的那半已在 `docs/glossary/interface.md` 的骨骼叠加层 / 标记 / 骨线词条）、0056（被 0058 全文取代，唯一还成立的量测已在 0049 那一族里）。

## 不再做

不立“ADR 只记当前事实”的规矩，不加 `ADR-\d{4}` 的 lint 门。补记是发展期的合法手段（已写下的 ADR 不是谁都能改），膨胀被接受，由周期性清理处理；这一轮的 28 条与 900 行是本次产出指标，不是规矩。

### 为什么这条门只做一次

`src/` 注释里的文档指针由 pre-commit 钩子判（只扫暂存的 C++，词法稳定），`.scratch` 路径由 `tests/test_71` 判，两族已有门。唯一没门的是 `docs/adr` 之外的 `ADR-\d{4}`；把手写扫描器扩到任意文本换不来稳定，要么误报要么堆白名单，所以只做一次性验收，结果记在这张票上。

## 收尾读数（这一轮的实际结果）

- 条数：63 → 28（含 `summary.md` 共 29 个文件；`summary.md` 每行一条、编号加一句定论）。
- 篇幅：`wc -l docs/adr/*.md` 3982 → 356 行（其中 `summary.md` 30 行），为原量的 8.9%。
- 单条最长 20 行（`0016-exit-codes.md`），合并条最长 15 行；无一条触到 25 / 40 的上限。
- `docs/adr` 之外的 `ADR-####`：0；`.scratch` 路径：0；`src/` 注释里的文档指针：0。
- 快档 `-j 14`：1661 passed / 1 failed / 1 errored。failed 是 `test_26`（`tools/saba_harness` 的部署副本落后于被我改过的配方，`--deploy` 后复跑 4/4 绿）；errored 是 `test_196` 导入缺失的 `test_189`，属另一条线，未处理。
- 全量档 `-j 14`（含 portable-build）：1841 passed / 0 failed / 1 errored，唯一 errored 仍是 `test_196`（导入缺失的 `test_189`，另一条线在改）。
