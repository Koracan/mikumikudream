# 17: 按主题移自检档（§10）

**What to build:** 在 14 合入之后，把 `audit-03-remaining.md` §10 的模块移到自检档：改 `tests/run_all_collect.py` 的 `SELF_TEST_ONLY` 与每个模块头的 `# SELF-TEST-MODULE:`。判据本体不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc17`（branch `test-cleanup/17-tier-moves`）
**Files:** `tests/run_all_collect.py`、`tests/test_71_comments_carry_no_ticket_or_doc_pointer.py`、`tests/test_61_recorded_bytes_eol.py`、`tests/test_fixture_channel_discipline.py`、`tests/test_02_python_home.py`、`tests/test_02_python_embed.py`、`tests/test_02_python_pin.py`、`tests/test_02_dsh_root.py`、`tests/test_02_fixtures.py`、`tests/test_02_fixture_provenance_pins.py`、`tests/test_02_vendor_verify.py`、`tests/test_60_sha256_single_implementation.py`、`tests/test_81_engine_math_single_implementation.py`、`tests/test_85_link_determinism_flag.py`、`tests/test_26_saba_harness_recipe.py`、`tests/test_101_the_queued_request_gets_its_answer.py`。
**Depends on:** 14（它会改 `test_02_*` 等文件的内容）

- 每条 `SELF_TEST_ONLY` 登记写理由，模块头加标记；产品内部快/全分工不动。
- 例外：`test_101` 的 220 s 忙等是快档的慢尾巴，按成本移到 `FULL_TIER_ONLY`（不是自检档），理由写清 220 s 忙等 + 120 s 拆卸常数；这是 §10 唯一一条按成本移的。
- `test_85_link_determinism_flag` 与 test_60/test_81 同主题（读链接图，不读产品行为），按 §10 的同一理由移自检档；spotcheck 21a 也点了它。
- 移档后快档不再收集这些模块，自检档收；`test_run_all_tiers` 仍绿。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --tier self-test --pattern 'test_02_*|test_26*|test_60_sha256*|test_61_recorded*|test_71_comments*|test_81_engine_math*|test_85_link*|test_fixture_channel*|test_run_all_tiers*' -j 2` 绿。
- [ ] 同树 `--list` 证明快档少这些模块、自检档多这些模块；理由与标记双向反证仍红。
- [ ] 只改上述文件；`## Readings` 写清档位账；提交并回报 branch + sha。
