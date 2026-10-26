# 01: 状态行只判"有哪些"，删掉同义反复与散文

**What to build:** 按 `audit-03.md` §2.1 的第 4、5、8、9、16 条改 `tests/test_210_the_status_line_and_the_star.py`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc01`（branch `test-cleanup/01-status-line`）
**Files:** 只改 `tests/test_210_the_status_line_and_the_star.py`。`src/`、其它 `tests/*` 一律不动。
**Depends on:** 无

- 删 `bare_fragment_problems`、`test_the_status_line_carries_no_bare_fragment` 与它的两个 doctored 自检。产品 `shell.cpp:1072 the_cells_the_status_line_says` 只保留 `kStatusLineCells` 里的 name=value 片段，形状按构造成立。
- `test_a_refused_command_is_in_the_status_line_verbatim`：删掉 `statusbar == "failed: " + step["message"]` 的整句相等；保留 `failed:` 起头与"状态行点名缺失路径"这个值；删掉 `"file not found"` 的散文片段。
- `test_a_held_candidate_is_not_an_edit`：删 `candidate_poses == len(held)`（`app_session.cpp:576` 同一份源）；保留 `gesture_bones == [dragged]`、标题/ dirty / undo 的行为。
- `TheStarIsNotInTheCatalogTest`：删掉扫 `window.title` 目录文本的那条；在 `test_the_edit_wears_the_star_and_the_save_takes_it_away` 里改成在渲染出来的标题上数星——编辑后恰好一颗、装载/存盘后零颗。

**Acceptance:**
- [ ] `mise run build`（工作树里）后 `mise run test --no-build --pattern 'test_210*' -j 2` 绿。
- [ ] 产品级反证至少两条：把一份标题改成两颗星 → 新判据红；把拒绝消息换一句同义话但保留路径 → 绿。
- [ ] 删掉的判据在票的 `## Readings` 里写清：删的是哪一面覆盖、重新立的条件。
- [ ] 只改上述文件；没有新产品开关；没有新测试文件。
- [ ] 提交到分支，回报 branch + sha + 原始读数。
