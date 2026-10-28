# 11: `tests/bone_overlay_pixels.py` 的 sha256 未登记

**What to build:** 自检档的 `test_sha256_guard_runs_in_self_test` 在基线 `4d7e8def` 上就红：`tests/bone_overlay_pixels.py:362` 用 `hashlib.sha256(source.encode("utf-8"))` 给临时脚本起名字，没有登记在 `tools/check_sha256_implementations.py` 的豁免表里。

**Status:** done
**Type:** task

## 证据

- `20261026T143943Z-self-test-j8`：cases=326 passed=325 failed=1；唯一红是这条。
- `git diff 4d7e8def..c19117d3 -- tests/bone_overlay_pixels.py tools/check_sha256_implementations.py` 为空；该行在基线就在。
- guard 的原话：`tests/bone_overlay_pixels.py:362: ... hashlib.sha256() -- the single implementation on this surface is tools/hashing.py; either use it, or register this file in EXEMPTIONS with its reason and the allowed count`。

## 处置建议

- 首选：改用 `tools/hashing.py` 的 `sha256_bytes` / `sha256_text`；或
- 次选：在 `tools/check_sha256_implementations.py` 的 `EXEMPTIONS` 里给 `tests/bone_overlay_pixels.py` 登记 1 处，理由写清"这个摘要只给临时脚本起唯一名字，不参与产品字节"。
- 改完跑 `mise run test --no-build --tier self-test -j 8` 全绿。

## Readings

- `tools/check_sha256_implementations.py` 的 `EXEMPTIONS` 加上 `tests/bone_overlay_pixels.py`，count=1；理由：这个摘要只给窗口要跑的临时脚本起唯一名字，不参与任何录下来的产品字节。
- `mise run test --no-build --pattern 'test_sha256_guard_runs_in_self_test*' -j 1`：cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green（`20261026T145319Z-pattern-j1.txt`）。
