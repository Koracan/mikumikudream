# 10: 收尾：§0.3 样张这一波的读数与范围

**What to build:** 记录这一波（票 01-09）的合并、最终读数、与基线的对照、未做的部分与清理结果。不再改判据。

**Status:** done
**Type:** closeout

## 范围

- 只做 `docs/agents/test-disciplines.md` §0.3；样张 7 个测试模块 + 1 个 support helper + 1 个 caller 根因。
- 自检档只按主题移档（票 08），不清理它的判据。
- `tests/*.cpp` 见证、fixture 生成器、今天已红的模块不入镜。

## 分支与合并

| 票 | 分支 | 分支 sha | main 合并 |
|---|---|---|---|
| 01 | test-cleanup/01-status-line | 506f2f0f | b7160556 |
| 02 | test-cleanup/02-account-ledger | 7addbbf1 | e02e2c57 |
| 03 | test-cleanup/03-viewport-parser | c8fde8fc | 1897b06d |
| 04 | test-cleanup/04-textures | 0035ea36 | 9a9a341e |
| 05 | test-cleanup/05-physics-fences | 85ca85dd | 94e78c30 |
| 06 | test-cleanup/06-cli | debf6bdd | 6d4688df |
| 07 | test-cleanup/07-accounting-family | ce774e03 | 1c0d0834 |
| 08 | test-cleanup/08-tier-move | 71ecc747 | 738f7327 |
| 09 | test-cleanup/09-audit-rest | abcc2e7d | 80b22e6a |

收尾补的三笔：`38f46903`（dt 事实修正）、`14bda310`（预算理由与剩下的启动对齐）、`c19117d3`（`test_140` 的物理步长豁免指向新断言）。

## 读数

- 快档：`20261026T142357Z-fast-j8`，head `14bda310`，cases=1718 passed=1718 failed=0 errored=0 skipped=0 unknown=0 => green，214.6s，`-j 8`。
- 全量档：`20261026T143202Z-full-j8`，head `14bda310`，cases=1896 passed=1896 failed=0 errored=0 skipped=0 unknown=0 => green，328.3s，`-j 8`；便携构建与打包前置 rc=0。
- 自检档：`20261026T143943Z-self-test-j8`，head `c19117d3`，cases=326 passed=325 failed=1 => not green；唯一红是 `test_sha256_guard_runs_in_self_test`，红在 `tests/bone_overlay_pixels.py:362` 的未登记 `hashlib.sha256`，**基线 `4d7e8def` 上就已经存在**（该文件与 guard 在 `4d7e8def..c19117d3` 都没有改动），另开票 11。
- 第一次快档用 `-j 14` 时 `test_156` 的 5 条被停滞检测收走（unknown=5，真窗口未响应）；隔离跑 `test_156*` 5/5 绿，随后 `-j 8` 整档 1718/1718 绿。当时主检出上还有一个别的会话的整跑持有锁（pid 已不在），属环境干扰，不是判据回归。

## 与基线的对照

基线：`20261026T124459Z-fast-j10`，head `4d7e8def`，cases=1722 passed=1722 => green。
`mise run readings -- compare` 的结论：

- cases 1722 -> 1718（passed 1722 -> 1718，fail/error/skip/unknown 都是 0）。
- 1711 条用例逐字相同；11 条只在基线、7 条只在这次。
- 模块级：`test_126` 7 -> 5；`test_210` 9 -> 7；`test_78` 13 -> 14；`test_no_machine_local_paths_in_tests` 从快档记录里消失（移到自检档）；`test_64` 的 window_cold_starts 11 -> 10。
- 只在基线里的用例（删/改名，节选）：`test_126...test_that_cell_is_one_number_of_the_state_document`、`test_126...test_the_three_reading_ops_write_not_one_accounting_line`、`test_126...test_the_view_state_ops_land_in_the_front_end_record`、`test_210...test_the_status_line_carries_no_bare_fragment`、`test_210...test_a_refused_command_is_in_the_status_line_verbatim`、`test_210...test_the_window_title_rows_carry_no_star`、`test_78...test_bad_shapes_are_skipped_by_name_with_the_consequence`、`test_78...test_malformed_json_is_refused_with_the_line_and_column_and_the_reason`。
- 只在这次里的用例（改名/拆条）：`test_126...test_the_view_state_and_the_readings_stay_off_the_session_account`、`test_210...test_a_refused_command_is_in_the_status_line_with_the_path`、`test_59...test_every_menu_item_is_green_and_each_writes_exactly_one_line`、`test_78...test_the_type_byte_decides_whether_the_joint_moves`、`test_78...test_malformed_json_is_refused_with_the_line_and_column`、`test_78...test_bad_shapes_are_skipped_by_name`。
- 删/改的每一条都在对应票的 `## Readings` 里写清哪一面覆盖没了、重新立的条件；这里只做总量对照。

## 未做 / 留给下一波

- `audit-03-remaining.md` 覆盖 253 个剩余模块，给了 319 条判读（删 56 / 改 22 / 留 241）与 §12 八条边界；这一波没有执行它，等签字后再开票。
- 自检档的 §0.3 只做了主题移档，没有清判据；疑似清单还没单独列。
- `tests/bone_overlay_pixels.py:362` 的 sha256 未登记，见票 11；不属于 §0.3，未修。
- `tests/account_declaration_support.py` 的 `capped()` / `the_two_faces_that_must_differ()` 改前就没有读者，未顺手删。
- `tests/window_ledger.py` 的预算理由已按剩下的启动改过；预算数字仍是上界。

## 清理

- 票 01-09 的工作树与分支在收尾时删除；主检出只剩 main。
- 主检出最终 head：本票的收尾提交之后另行记录；自检档读数在 `c19117d3` 上。
