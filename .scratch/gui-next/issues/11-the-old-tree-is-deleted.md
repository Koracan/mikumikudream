# 11: 收尾：删旧树，改回正名

**What to build:** 纯改名、零逻辑：删掉旧 GUI 目录、把新树改回正名、把链接目标与产物改回正名、把测试入口点名 GUI 的缺省值指回正名，全仓对 `next` 的命中归零（临时目录与票面除外）。改完之后的行为由它在改名前跑过的那一份读数与那一组截图作证。

**Blocked by:** 10

**Status:** ready-for-agent

- [ ] 旧 GUI 目录删除，新树占据正名路径
- [ ] 链接目标与产物改回正名，测试入口的缺省值指回正名
- [ ] 全仓 `next` 命中归零（临时目录与票面除外）
- [ ] 这张票的差异里没有任何逻辑改动（只有路径与名字）
- [ ] 改名前最后一次七步交互与判据读数留在票面里

## tech lead 补的约束（2026-11-17，票 10 与 hash 分支合并之后）

- **改名前先把读数收齐并进票面**：七步（两套 exe 各一遍，`EXITCODE`）、`--api-json`（改名前的逐字节拷贝与 sha256）、`--picture --canvas 756x543` 两例 sha256、`api-compare` 四行、`--self-test` rc、`hang_rate 5 3`、快档/full/`pack` 的条目数与字节数。改名之后**没有旧 exe 可比**，所以这些必须在改名前落进票面。
- **算子表是唯一的对外承诺**：`--api-json` 除了「前端名字/产物名」这类必然跟着改的字段，其余必须与改名前逐字节相同；`mmdm.api/*` 的号**不动**（形状没变，只是文件改了名）。把改名前后的 `--api-json` 差异逐行列出并解释每一条。
- **改名之后必须仍然**：视口像素逐字节等于基线（`7e45e55a…` / `8ad0c1cb…`，各 1,232,225 B）、七步 `EXITCODE: 0 (0x0)`、`--self-test` rc=0、`hang_rate 5 3` 0/5、`mise run test --tier fast` 与 `--tier full` 绿、`mise run lint` 绿。
- **`mise run pack` 里只能有一份 GUI**：`build/dist` 的条目数与字节数要与改名前一致（现在 261 条目 / 37,872,894 B，只有一份 GUI）。
- 符号仍留在 `mmdm::gui`；只有链接目标与产物带过 `next`，改名就是把它们收回去。`CMakeLists.txt`、`cmake/mmdm_qt.cmake`、`docs/build/qt-gui.md`、`tests/test_70_run_all_stale_guard.py`（它点名了两棵树）都在射程内。
- 「全仓 `next` 命中归零」的口径：`.scratch/**`（票面与证据）与 `docs/adr/**`（历史决定里提到「新树」的地方按需改，但 ADR 记的是当时的事实，不许为了消词去篡改）除外。
