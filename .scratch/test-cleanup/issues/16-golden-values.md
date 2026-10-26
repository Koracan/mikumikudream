# 16: 数值 / golden §7：实测带与实测值改成规范 / 相对关系

**What to build:** 按 `audit-03-remaining.md` §7 的 1、2、4、5、6 行改四个模块；§7 的资产 / 规范事实留。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc16`（branch `test-cleanup/16-golden`）
**Files:** `tests/test_05_physics.py`、`tests/test_03_start_frame_semantics.py`、`tests/test_04_eval.py`、`tests/test_55_fixture_shape.py`。其它文件禁止改。
**Depends on:** 无

- test_05_physics：反弹次数 `15..30` 改成同一跑内"有地面 vs 无地面"的相对关系或产品自报计数；`1e-5` 容差改成同跑两侧之差或 Bullet 规范界。
- test_03_start_frame：`0.27203917` 改成从 `g`、`dt`、子步数算出的期望位移。
- test_04_eval L910：重锚 golden 改成从曲线块字节 + 规范算；需要一次行级判读。
- test_55_fixture_shape：实测带改成同跑相对关系（越界样本 > 0 且夹紧后角度 < 越界前）或规范硬界（180 度那类）。
- 改不出来（上游确实没有）的，删并写清判不了什么；不许保留"实测值 + 余量"。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_05_physics*|test_03_start_frame*|test_04_eval*|test_55*' -j 2` 绿。
- [ ] 每条改写都有产品级/资产级反证：换一种正确实现仍绿，改坏数值红。
- [ ] 只改上述文件；`## Readings` 写清期望值的新上游；提交并回报 branch + sha。
