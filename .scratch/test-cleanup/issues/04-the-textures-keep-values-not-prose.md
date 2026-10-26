# 04: 纹理判据只留值、条数与像素关系

**What to build:** 按 `audit-03.md` §2.4 的第 2、3、4、5、7、9 条改 `tests/test_166_the_textures_alpha_test_and_the_cannot_draw_gate.py`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc04`（branch `test-cleanup/04-textures`）
**Files:** 只改 `tests/test_166_the_textures_alpha_test_and_the_cannot_draw_gate.py`。
**Depends on:** 无

- 删 `MISSING_NEEDLES` / `BITS_NEEDLES` / `RLE_NEEDLES` 与 `decode_warning_problems` 里的成因词匹配；保留"每材质恰好一行、行里点名贴图路径"。
- 删 `decode_warning_problems` 与 `warning_line_problems` 里的"去掉名字后至少 40 字符"长度断言。
- 删 `test_03` 的 `" texture '"` 短语区分与 `test_06` 的"任何点名该材质的 WARN 都红"。
- 背景色不再硬编码 `(63,63,63)`：从这张图的四角取背景色，再判"该是背景的地方是背景、该有东西的地方不是背景"。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_166*' -j 2` 绿。
- [ ] 两条反证：换一句同义警告但保留材质名与路径 → 绿；把一块该画的像素改成背景色 → 红。
- [ ] 删掉的"成因是否点明"写清：产品没有 `reason=` 读数之前判不了。
- [ ] 只改上述文件；没有新测试文件。
- [ ] 提交到分支，回报 branch + sha + 原始读数。
