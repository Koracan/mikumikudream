# 06: 物理不再每拍重建没人读的骨头报告

**What to build:** 每拍逐骨的骨头报告不再重建，改成被问时才建；物理探针那几个读者读到的内容与今天相同。物理的推进（世界帧号、步数、写回）一个字节不改。

**为什么它是真事:** 那份报告每拍把全部骨头重建一遍，每根骨头还拷一次名字字符串，而它在实时预览里没有任何读者。它占的是"物理 17–20 ms"里的一截，属于纯浪费。

**Blocked by:** 无（可与 03–05 并行）

**Status:** done

- [x] 一拍里骨头报告的构建次数 = 0（新增一格计数读得出来）。
- [x] 物理探针那几个读者读到的骨头条数与内容与今天逐字相同（同一次跑内两臂对比）。
- [x] 物理每拍照旧推进：世界帧号、步数、写回标记都不变。
- [x] 反证：让报告在没人问的时候也建，那条计数必须红。

## Report

分支 `feat/06-physics-report-on-demand`，一张功能提交（sha 见本分支的 git log；这一票的落地记录就在这一段里）。

### 改了什么（逐文件）

- `src/physics/bullet_physics_stepper.cpp`：`end_frame` 不再重建逐骨报告，只把「这一拍的状态变了」记下来；报告本体改成有人问的时候才建（`report()` 里调 `build_bone_report()`）。世界推进、写回、步数一个字没动。骨头名字改成建世界时抄进世界里（每个世界一次，不是每拍一次）：报告是晚于那一拍建的，它手里没有场景可问。
- `src/physics/physics_stepper_impl.h`：`report()` 改成 out-of-line（它要能触发按需构建），另加三个私有状态：帧末状态标记、报告是否过期、这一轮建过几次。
- `src/core/physics_report.h`：`PhysicsRunReport` 多一格 `bone_report_builds` —— 「到最后一帧结束时为止，骨头报告建过几次」。相位账没有动（那一格归 08 号票）；这一格是产品自报的读数，探针把它答出来。
- `src/physics/physics_probe_operator.cpp`：探针把那一格读出来（`--output` JSON 的顶层 `bone_report.builds`，另有一行读数行）。
- `tests/test_172_the_bone_report_is_built_when_asked.py`：三条判据（新建模块）。

产品自带的反证臂：`$MMDM_PHYSICS_EAGER_BONE_REPORT=1` 让 stepper 回到逐拍重建（这一票之前的样子），读数里会打一条 WARN 点名自己、说明没有生产入口会设它。判据用它做正控，也用它做两臂对比。

### 验收

- 命令：`mise run build`，然后 `mise run test -j 4`（快档）
- 结果文件：`build/test-results/20261021T170816Z-fast-j4.txt`（同名的 `.jsonl` 是机读那份）
- `mise run readings -- verdict build/test-results/20261021T170816Z-fast-j4.txt` ⇒ `counts: cases=3090 passed=3090 failed=0 errored=0 skipped=0 unknown=0 => green`
- 窄跑（物理一族 241 条）：`mise run test -j 4 --pattern "test_05_physics|test_21_eval_probe_selfchecks|…|test_172_the_bone_report_is_built_when_asked"` ⇒ 241 条全绿，结果文件 `build/test-results/20261021T164129Z-pattern-j4.txt`

### 反证（红 → 修好 → 绿）

1. 计数那条：把产品的默认改成逐拍重建（`end_frame` 里无条件建）⇒ 红，原始输出：

```
FAIL: test_the_report_is_not_built_while_nobody_asks_for_it
AssertionError: 5 != 0 : the per-bone report was built 5 time(s) while nobody asked for it (expected 0):
```

改回来（条件回到那个反证臂开关）⇒ 绿：`Ran 3 tests … OK`。

2. 两臂字节那条：让按需构建的那一臂交回差 0.001 的位置 ⇒ 红，原始输出：

```
FAIL: test_the_two_arms_read_the_same_bone_bytes
AssertionError: Lists differ: [-0.799000025, 1, 0, -0.258800596, -0.0103451[34 chars]True] != [-0.800000012, 1, 0, -0.258800596, -0.0103451[34 chars]True]
First differing element 0:
-0.799000025
-0.800000012
```

改回来 ⇒ 绿：`Ran 3 tests … OK`。

3. 推进那条：让每一帧少走一个 substep ⇒ 红，原始输出：

```
FAIL: test_the_physics_advance_is_the_same_in_both_arms
AssertionError: 5 != 10 : the on-demand arm took 5 physics steps (expected 10)
```

改回来 ⇒ 绿：`Ran 3 tests … OK`。

### 如实说明

- `report()` 现在有副作用：它可能顺手把骨头报告建出来。会话里只有「往回拖」那条路读 `report().world_rewound`，它顺带建一次（那一路本来就要重建整个世界，代价可以忽略）。逐拍推进那条路上没有人读报告，所以构建次数是 0。
- 骨头名字是每个世界抄一次的：世界没重建而骨骼被改名的话，报告里的名字是旧的。今天没有任何读者读那个字段（探针的 JSON 不带名字，eval_probe 也不读它），所以今天看不到差别；哪天有人读它，这一格得改成按需从场景取。
- 探针的 `--output` JSON 多了一个顶层 `bone_report` 段；既有各格的含义一个没改，schema/version 也没动。
- 快档第一次跑（`20261021T165005Z-fast-j4.txt`）有一条红在 `test_27_invalid_params_exit_code`：report 那个算子的帮助文本在这一次跑里被截断在约 4 KB（表里只剩前 18 行，usage 行却是全的）。这一条与物理无关（那是 report 算子的帮助），单跑 5 次、并行 4 份、连着 120 次跑那个 exe 都没有再现；第二次快档整跑（上面那份）是绿的。这一条按纪律如实记在这里，不做掩饰。
