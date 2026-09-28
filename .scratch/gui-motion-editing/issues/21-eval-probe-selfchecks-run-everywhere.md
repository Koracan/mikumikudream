# 21: `eval_probe` 的自检必须每条都被跑到 —— 现在有一条长期向着红、没人看得见

**What to build:** 把「守护检查必须**被运行到**」和「必须有一条会失败的路径」配成一对；现在前者缺一条。

**Status:** open （阶段二过程中发现，不属于票 01～20 的任何一条）

**发现于**：tech lead 在合并票 05 时独立复核「票 05 有没有偷偷改掉求值结果」这条，
顺手在**改造前的二进制**（master @ `d415855`，含票 01+04）上跑了
`mmdm eval_probe --model assets/fixtures/single-leg-ik.pmx --motion assets/fixtures/single-leg-ik.vmd --frames 5`：

```
[OK]   repeat(fresh stepper, bit-identical): samples=30 differing=0
[OK]   repeat(same stepper, bit-identical after rewind): samples=30 differing=0
[OK]   rest data unchanged (Bone::origin is read-only): bones=6 changed=0 max|d|=0
[FAIL] skin() bind snapshot equals the live rest data: checked=yes vertices=24
       max|delta|=1.49011612e-08 worst_vertex=1
       (skin() with its bind snapshot vs the same skinning rebuilt from the live Bone::origin;
        the snapshot is not load-bearing)
[OK]   pose channel published every frame: frames=5 bones=6
[OK]   mode-0 rigid bodies follow the animated bone: asserted bodies=0
[OK]   mode-1/2 results reach the evaluation in the same frame: physics-driven bones=0
[OK]   physics world is rewound when the frame goes backwards: rewound=yes
[FAIL] eval_probe: at least one check FAILED (see the [FAIL] lines above)
```

**为什么这条红是「隐形」的**：`eval_probe` 的这条自检只在 `tests/test_11_rest_vs_pose.py` 里被消费，
而那个模块对 `eval_probe` 只跑 `chain-hang`（`test_11_rest_vs_pose.py:205`、`:268`），
在 chain-hang 上这条**恰好**是 0 ⇒ 全量测试一直绿。
`single-leg-ik`（有 IK、骨链更长、旋转更大）从来没有被 `eval_probe` 跑过。
`test_11` 的 `RestPoseSkinningAnchorTest` 也只覆盖 `chain-hang` 与 `collision-pair`（`:429`）。

**后果（不是「数字很小所以没事」）**：这条检查比较的是**两份 rest 世界矩阵的算法**——
`eval_probe` 的 `rest_world_matrices` 用「沿骨链累加局部偏移」，而 `skin()` 的 bind 快照用「绝对
`Bone::origin`」。两者在静置姿态下**应当逐位相同**，实测在 single-leg-ik 上差 `1.49e-08`
（float32 在 1~2 量级的 1 ulp）。这与票 14 的硬要求直接相关：
「视口几何只允许来自求值器自己的 CPU 蒙皮（**仓库里只能有一套蒙皮实现**）」——
现在仓库里至少有**两条**算 rest 世界矩阵的路径，只是它们在样例上碰巧同意。

## 要做的事

- [ ] 查清 `1.49e-08` 的**来源**，给出证据（是哪一处累加顺序/精度不同），把结论写进注释
      （`src/eval/eval_probe_operator.cpp` 的 `rest_world_matrices` 与 `src/eval/skinning.cpp` 的 bind 快照）。
- [ ] **收敛成一条**路径（选一条作权威实现，另一条调用它），并给出「收敛后 single-leg-ik 的
      `max|delta|` 逐位为 0」的原始输出。
- [ ] **让它不再隐形**：把 `eval_probe` 的自检在**全部样机**上跑一遍并断言「每条自检都是 OK」，
      样机集合从 `assets/fixtures/manifest.json` 取（不要写死清单）。
- [ ] **反证**：人为把两条路径之一改出 1 ulp 的差异 ⇒ 新用例必须红（先红 → 还原 → 转绿）。
- [ ] 不许放宽任何既有断言；全量用例数只增不减；`skipped` 不许增加。
- [ ] 如果发现「收敛成一条」会改变**任何**既有产物（bake / dump_bones / 蒙皮顶点），
      **停下来报告**，不要顺手改 golden —— 那需要单独裁决。

## 边界

- 拥有：`src/eval/eval_probe_operator.cpp`、`src/eval/skinning.{h,cpp}`、`src/eval/skeleton_evaluator.{h,cpp}`、
  `tests/test_11_rest_vs_pose.py`（只加用例）。
- 若需要动 `src/eval/skeleton_evaluator.*` 的对外行为，先确认它与在飞的票 03（起始帧语义）不冲突：
  **本票排在票 03 之后**。

## Comments

（待补：来源证据、收敛前后的 `max|delta|` 原始输出、反证的红/绿输出。）
