# 08: 指着已被删掉的注入的那些臂，扫干净

**Status:** claimed

删注入这几张票各自只删了自己碰过的模块里的臂，剩下的还留在树上。**主检出现在的整档快档是红的**：

```
counts: cases=2468 passed=2434 failed=24 errored=5 skipped=0 unknown=5 => not green
```

红的模块（我按 `[FAIL]` 数出来的）：`test_129`、`test_243`、`test_270`、`test_287`、`test_297`、`test_302`、`test_305`、`test_306`、`test_320`、`test_322`、`test_323`、`test_343`、`test_347`、`test_350`、`test_354`，另有 5 例 `unknown` 要一起查清（多半同源）。

典型的红长这样（原样）：

```
[FAIL] test_347_the_ik_half_counts_first.TheEarlyReturnCanGoRedTest.test_the_injection_says_what_it_is:
       'TEST INJECTION' not found in '' : the injected run printed no '[WARN] ... TEST INJECTION ...' line
       …so a run with the early return removed cannot be told from a normal one
[FAIL] test_350_…TheMemoryIsTheOnlyDifferenceTest.test_the_injection_takes_the_memory_away_…:
       with the memory switched off, a second naming of one version encodes the product again
```

## 要做的

1. 逐个模块：那些**指着已删注入**的臂（设一个不再存在的环境变量、然后期望"警告出现 / 读数变形 / 答案不同"）按规矩处置：
   - 能从**外面伪造读数**的，换成那一档（把答案里那一格改坏，判据必红并点名）——只有它原来拦的那件事还有意义时才这么做；
   - 从外面伪造不出来的，**整条连正控一起删**，并在 Report 写清：原来拦什么、现在由什么结构保证、删掉之后没人拦什么；
   - 只是"顺手的注入臂"而该模块的正面还在判另一件事的，删臂留正面。
2. 把这些模块里剩下的死名字（`tests/` 清理清单里已经删掉的 `MMDM_*`）一并清掉——清不存在的环境变量是无操作，但那是历史清单。
3. 收尾：`grep -rn 'TEST INJECTION' tests/` 必须是**零命中**，`grep -rn 'TEST INJECTION' src/` 也必须零命中（`src/gpu_render/skin_arms.cpp` 那处由 07 号票改，若它已合入就一并核）。

## 边界

- 只动 `tests/`（与本票 Report）。**不要动 `src/`**：产品侧的删除已经完成，剩下的红全是判据侧的事。若你确信某条红其实是产品缺陷（不是死臂），停下来先在 Report 里写清并回报我，不要自己改产品。
- 不许为了让红变绿而放宽任何判定、不许留下"只剩正控"的半条判据。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿；`-j 4`。

## 验收

`mise run test --tier fast --no-build -j 4` 的**整档**必须是绿的（这一票必须让整档回到绿，不是只让点名的模块绿）；`mise run lint` 绿。一次提交（判据改动 + 票面 Report）。

## 判不了什么

写清哪些臂消失、原来拦什么、今天谁保证（或没人保证）。
