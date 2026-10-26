# 13: 账本与帮助的剩余同义反复、散文、整行形状

**What to build:** 按 `audit-03-remaining.md` §4.2 的 2、5、6、7 行改 `test_61` / `test_64` / `test_66`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc13`（branch `test-cleanup/13-ledger-help`）
**Files:** `tests/test_61_the_structure_view_and_properties.py`、`tests/test_64_window_input_parity.py`、`tests/test_66_viewport_navigation.py`。其它文件禁止改。
**Depends on:** 无

- 删 test_61/66 的 `help_versus_declaration_problems` 与调用（帮助渲染与器械读同一份 `entry.params`）。
- test_66：删 `A_PARAMETER_ROW` 的行首锚，改成取整页所有 `--name`；删 `words` needle；`[OK] gui viewport ...` 整行改成解析 `backend`。
- test_64：删 `words` needle；保留"一次调用恰好一行"契约数（test_61/64）与 `record_only_problems`（test_126 已留）。
- 不删 test_61/64 的"一次调用恰好一行"；不补新的手抄名单。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_61*|test_64*|test_66*' -j 2` 绿。
- [ ] 两条反证：帮助参数换一种渲染仍绿；`backend=Vulkan` 仍红。
- [ ] `grep -rn "help_versus_declaration_problems\|A_PARAMETER_ROW\|words=" tests/test_61* tests/test_64* tests/test_66*` 为空。
- [ ] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。
