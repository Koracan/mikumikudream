# 17: 按主题移自检档（§10）

**What to build:** 在 14 合入之后，把 `audit-03-remaining.md` §10 的模块移到自检档：改 `tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 与每个模块头的 `# SELF-TEST-MODULE:`。判据本体不动。

**Status:** landed
**Type:** task
**Worktree:** `.dsh/wt/tc17`（branch `test-cleanup/17-tier-moves`）
**Files:** `tests/run_all_collect.py`、`tests/test_71_comments_carry_no_ticket_or_doc_pointer.py`、`tests/test_61_recorded_bytes_eol.py`、`tests/test_fixture_channel_discipline.py`、`tests/test_02_python_home.py`、`tests/test_02_python_embed.py`、`tests/test_02_python_pin.py`、`tests/test_02_dsh_root.py`、`tests/test_02_fixtures.py`、`tests/test_02_fixture_provenance_pins.py`、`tests/test_02_vendor_verify.py`、`tests/test_60_sha256_single_implementation.py`、`tests/test_81_engine_math_single_implementation.py`、`tests/test_85_link_determinism_flag.py`、`tests/test_26_saba_harness_recipe.py`、`tests/test_101_the_queued_request_gets_its_answer.py`。
**Depends on:** 14（它会改 `test_02_*` 等文件的内容）

- 每条 `SELF_TEST_ONLY` 登记写理由，模块头加标记；产品内部快/全分工不动。
- 例外：`test_101` 的 220 s 忙等是快档的慢尾巴，按成本移到 `FULL_TIER_ONLY`（不是自检档），理由写清 220 s 忙等 + 120 s 拆卸常数；这是 §10 唯一一条按成本移的。
- `test_85_link_determinism_flag` 与 test_60/test_81 同主题（读链接图，不读产品行为），按 §10 的同一理由移自检档；spotcheck 21a 也点了它。
- 移档后快档不再收集这些模块，自检档收；`test_run_all_tiers` 仍绿。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --tier self-test --pattern 'test_02_*|test_26*|test_60_sha256*|test_61_recorded*|test_71_comments*|test_81_engine_math*|test_85_link*|test_fixture_channel*|test_run_all_tiers*' -j 2` 绿。
- [x] 同树 `--list` 证明快档少这些模块、自检档多这些模块；理由与标记双向反证仍红。
- [x] 只改上述文件；`## Readings` 写清档位账；提交并回报 branch + sha。

## Readings

### 改了什么（判据本体一个字节没动）

- `tests/run_all_collect.py`：`SELF_TEST_ONLY` 增 13 条登记，每条写清它判的是哪台机器 / 哪一棵树、以及为什么产品换一种正确写法也不会红在这里；`FULL_TIER_ONLY` 与其它任何登记一个字没改。
- 13 个模块文件各加一行 `# SELF-TEST-MODULE: <被测入口> -- <它判什么>`，紧贴 docstring 之后（无 docstring 的 `test_02_python_pin` 贴 shebang 之后）。`git diff --numstat` 对这 13 份逐份是 `1 0`。
- 判据、期望值、用例数一处未动。

| 模块 | 标记的被测入口 | 用例 |
|---|---|---|
| test_02_dsh_root | `tools/dsh_root.py` | 7 |
| test_02_fixture_provenance_pins | `assets/oracle/*/provenance.json` | 5 |
| test_02_fixtures | `assets/fixtures` | 11 |
| test_02_python_embed | `tools/python_embed.py` | 4 |
| test_02_python_pin | `mise.toml` 与 cmake | 5 |
| test_02_vendor_verify | `tools/vendor_refs.py` | 4 |
| test_26_saba_harness_recipe | `mise run fetch_saba_harness` 与 `tools/verify_saba_harness.py` | 4 |
| test_60_sha256_single_implementation | `tools/check_sha256_implementations.py` 与链接集合 | 5 |
| test_61_recorded_bytes_eol | 仓库里录下来的字节 | 3 |
| test_71_comments_carry_no_ticket_or_doc_pointer | 被跟踪的文本树 | 2 |
| test_81_engine_math_single_implementation | 构建图与链接集合 | 4 |
| test_85_link_determinism_flag | `build/build.ninja` | 3 |
| test_fixture_channel_discipline | `assets/fixtures/manifest.json` | 10 |

合计 67 条用例、13 个模块换了档。

### 档位账（同一棵树、同一份 exe 的 `--list`，改前 / 改后）

| 档 | 改前 | 改后 | 差 |
|---|---|---|---|
| fast | 1715 cases / 240 modules | 1648 cases / 227 modules | −67 / −13 |
| full | 1893 cases / 258 modules | 1826 cases / 245 modules | −67 / −13 |
| self-test | 326 cases / 30 modules | 393 cases / 43 modules | +67 / +13 |

- 改后：`build/t17-list-fast.log` / `build/t17-list-full.log` / `build/t17-list-self-test.log`。
- 改前：`build/t17-baseline-list-fast.log` / `-full.log` / `-self-test.log`。在同一棵树、同一份 exe 上用 `git stash push -- tests` 停掉本票两处改动量出来的，`git stash pop` 之后 `tests/run_all_collect.py` 的 sha256 与量完那一刻逐字节相同（`ff0fa14055522af46f5ec1ae26f8d066d00362f7e55c904bb0785e5be6ab0052`）。
- 快档那一跑的 not-run 格子现在把这 13 个模块连同已在自检档的其余 30 个一起点名（`43 more modules belong to the self-test tier ... run them with: mise run test --tier self-test`）；逐个 grep 这 13 个名字：fast 0 条、full 0 条、self-test 逐个 2~11 条，与上表用例数逐格相同。

### test_101：按成本移全量档的那条例外

`FULL_TIER_ONLY` 里它早在（`bcb9edf8f` 起，理由写着「真的跑 220 s 的那条请求 + 排在它后面的那条」，以及「环境在 120.0 s 拆掉半关闭的空闲连接，必须落在里面」）。本票不重复登记，也没有改它：读数确认快档 `--list` 里它 0 条、全量档 2 条。

### 反证：登记与标记双向仍红（都用副本还原，没有 `git checkout --`）

1. 标记侧：删掉 `tests/test_61_recorded_bytes_eol.py` 里那行标记，`cd tests && python -m unittest test_run_all_tiers.SelfTestMarkerAndRegistryTest` 红：
   `test_61_recorded_bytes_eol: the registry names it but its source carries no SELF-TEST-MODULE: marker (the marker is what makes it self-declare; without it the registry entry rots silently)`
2. 登记侧：把 `SELF_TEST_ONLY` 里 `test_02_fixtures` 那 5 行拿掉，同一条红：
   `test_02_fixtures: its source carries the SELF-TEST-MODULE: marker but the registry does not name it (a self-test module that is not registered would silently land in the fast tier)`
3. 归位后同一条转绿（`Ran 1 test ... OK`），两份文件回到量完那一刻的 sha256（`run_all_collect.py` `ff0fa140...0052`、`test_61_recorded_bytes_eol.py` `983df75474bc3f9a876b3618a1c22348f3701a511a1dc57affc2361958efa49f`）。

### 读数

构建：`mise run build` -> rc=0。下面的跑都在同一份 exe 上（`exe-sha256=cad911f7e2317dd449e27da2159f8fe1a6232762079cd31059797ad5cd4f2674`，`stale=no`，branch `test-cleanup/17-tier-moves`，树 `b42b7b23`，`dirty=yes`）。

票面那条 pattern（`mise run test --no-build --tier self-test --pattern 'test_02_*|test_26*|test_60_sha256*|test_61_recorded*|test_71_comments*|test_81_engine_math*|test_85_link*|test_fixture_channel*|test_run_all_tiers*' -j 2`）：`build/test-results/20261026T160012Z-pattern-j2.txt`，`counts: cases=78 passed=78 failed=0 errored=0 skipped=0 unknown=0 => green`（`[INFO] tier=pattern jobs=2 elapsed=44.1s perf=0`）。

逐模块 `[MODULE]` 行：`test_02_dsh_root cases=7`、`test_02_fixture_provenance_pins 5`、`test_02_fixtures 11`、`test_02_python_embed 4`、`test_02_python_pin 5`、`test_02_vendor_verify 4`、`test_26_saba_harness_recipe 4`、`test_60_sha256_single_implementation 5`、`test_61_recorded_bytes_eol 3`、`test_71_comments_carry_no_ticket_or_doc_pointer 2`、`test_81_engine_math_single_implementation 4`、`test_85_link_determinism_flag 3`、`test_fixture_channel_discipline 10`、`test_run_all_tiers 11`。

按票面「不要跑全量档」，本票没有跑快档 / 自检档 / 全量档整档；三档的整体覆盖由 `test_run_all_tiers` 的三档双向覆盖那条结构判据在这趟里判过（它就在上面那 11 条里）。

### 未决

- 票面 `Files` 列的 `tests/test_02_python_home.py` 在树上不存在（`git log --all -- tests/test_02_python_home.py` 也是空的）。最接近的是 `tests/test_01_python_home.py`：它判便携包里 `--python-info` 的读数（产品面），不在本票 Files 里，按边界没有动它；若它也该按 §10 的「解释器」一族换档，补一句或另开一张票。
- `FULL_TIER_ONLY` 里 `test_86_deterministic_relink` 的理由仍写着「cheap half 在 `test_85_link_determinism_flag.py`」：test_85 换到自检档之后这句话仍然成立（那半还在，只换了档），按「只加档位登记」没有改别人的理由文本。

