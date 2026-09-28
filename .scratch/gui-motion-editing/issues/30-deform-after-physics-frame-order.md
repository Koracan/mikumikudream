# 30: 求值与物理步进不同帧 —— deform-after-physics（C5 族）上差 1.077

**What to build:** 让「物理後変形（deform_after_physics / PMX 0x1000）」的求值次序与真实 MMD 一致。
现在有一条自检在 `deform-after-physics.pmx` 上**长期红**，而在票 21 之前**没人看得见**。

**Status:** ready-for-agent

**Blocked by:** None

**发现于**：票 21。它把 `eval_probe` 的自检在**全部 13 个 pmx 样机**上跑了一遍（集合取自
`assets/fixtures/manifest.json`，没写死），于是这条红第一次露出来：

```
$ mmdm eval_probe --model assets/fixtures/deform-after-physics.pmx --frames 5
[FAIL] mode-1/2 results reach the evaluation in the same frame: physics-driven bones=2
       max|eval world position - physics position|=1.07703296
[FAIL] eval_probe: at least one check FAILED (see the [FAIL] lines above)
```
（我在合并票 21 后自己复跑过，一致。）

**它与票 21 收敛的两条 rest 世界矩阵路径**无关**：同一台样机上那两条检查都是 0。它属于
**C5 族**（阶段一记录里的「物理後変形 0x1000 两遍次序」）—— 也就是"物理驱动的骨在**同一帧**里
进入求值的次序/时机"。

## 要做的事

- [ ] 先**诊断**，别先改：说清 1.077 是"次序错了（我们算早/算晚了一帧或一个 pass）"还是
      "我们**根本没有**做第二遍 deform"（`eval_probe` 不给 `--profile` 时用 null stepper ⇒
      "physics position" 是从哪来的？把这条链讲清楚）。
- [ ] 按诊断结论修**被测行为**（`src/physics/**` / `src/eval/**` 的物理後変形路径）。
- [ ] 修好之后：`deform-after-physics.pmx` 的那条自检变绿 ⇒ **必须**同时把
      `tests/test_21_eval_probe_selfchecks.py` 的 `KNOWN_RED` 里那条**删掉**
      （那张表是**双向**钉的：没登记的新红会红，登记了的红变绿也会红 —— 这正是它不腐烂的原因）。
- [ ] **反证**：把修好的次序再弄坏 1 ulp / 一帧 ⇒ 那条自检与普查用例**必须红**（先红 → 还原 → 绿，三次原始输出）。
- [ ] **不许放宽判据**：`mode-1/2 results reach the evaluation in the same frame` 的**含义**不许改
      （它可以更精确，但不许变成"随便一个范围内的差都算过"）。
- [ ] 不许弄红：13 台样机的普查仍须 104 条自检**全绿**（红=0），全量用例数与 skip 基线不变。

## 边界

- **拥有**：`src/physics/**`、`src/eval/skeleton_evaluator.{h,cpp}`、`src/eval/skinning.{h,cpp}`、
  `src/eval/eval_probe_operator.cpp`、`tests/test_21_eval_probe_selfchecks.py`（**只删 KNOWN_RED 那条**）、
  `tests/**`（新建）、`.scratch/gui-motion-editing/issues/30-*.md`。
  若诊断表明根因在 `src/eval/` 的其它文件或 `src/core/**`，**先报我**再动。
- **不许碰**：`src/io/**`、`src/cli/**`、`src/operators/**`、`src/bake/**`、`src/report/**`、`src/gui/**`、
  `src/eval/internal_ik.*`、`src/eval/collapse_operator.cpp`、`src/eval/camera*`、`src/eval/motion_sampler.*`、
  `cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、`scripts/**`、`assets/**`（**一个字节都不许改**）、
  `profiles/**`、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`、`tests/run_all.py`、
  `tests/test_run_all_stale_guard.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、
  `THIRD_PARTY_NOTICES`、`licenses/**`、别人的票面。

## 为什么这条值得单开一票

它是**第二条**「守护检查其实一直向着红、但没人跑到它」的实例（第一条是票 21 自己修的 rest/bind 那条）。
仓库的规矩是「每条守护检查都必须**被运行到**」+「必须有一条会失败的路径」——
票 21 把前者补上了，于是第二条红立刻暴露。**不许**把它塞回「数字很小/反正没影响」里去。
