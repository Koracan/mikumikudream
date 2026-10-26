# 14: 文本 / i18n §5.1：删措辞、留值

**What to build:** 按 `audit-03-remaining.md` §5.1 的 1-4、7、9-19 行改下列文件；§5.1 的 5、6、8 行是留，不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc14`（branch `test-cleanup/14-text`）
**Files:** `tests/test_77_audit_text.py`、`tests/test_82_i18n_catalog.py`、`tests/test_02_vendor_verify.py`、`tests/test_05_profile.py`、`tests/test_08_h1.py`、`tests/test_02_fixtures.py`、`tests/test_02_dsh_root.py`、`tests/test_02_fixture_provenance_pins.py`、`tests/test_114_the_world_keeps_running.py`、`tests/test_136_the_host_lives_once_per_data_root.py`、`tests/test_92_window_follows_the_port.py`、`tests/test_84_api_json_exit.py`、`tests/test_fixture_channel_discipline.py`、`tests/test_61_recorded_bytes_eol.py`。其它文件禁止改。
**Depends on:** 无（移档归 17，排在 14 之后）

- 散文 needle 默认删；带具体值的改判那个值（test_82 `pose.problem`、test_05 `profile.name/source`）；判据自己的话（`"historical fact"` / `"nothing was compared"` / `"2 of the two starts"` / `"did not follow"` / `"does not render"` 等）删。
- test_77_audit_text 的"括号成对"删；test_02_vendor_verify 的 `[OK] reference source` / `candidates searched` 删，skip 的取回命令留。
- test_fixture_channel_discipline 与 test_61_recorded_bytes_eol 的措辞删；主题移档留给 17。

**Acceptance:**
- [ ] `mise run build` 后按文件的 pattern 跑绿；至少两组：`test_77_audit_text*|test_82*|test_02_vendor*|test_05_profile*|test_08_h1*` 与 `test_02_fixtures*|test_02_dsh_root*|test_02_fixture_provenance*|test_114*|test_136*|test_92_window_follows*|test_84_api_json_exit*|test_fixture_channel*|test_61_recorded*|test_64*`（-j 2）。
- [ ] 至少一条改写的反证（`pose.problem` 或 `profile.name/source` 仍能红）。
- [ ] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。
