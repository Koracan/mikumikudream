# 12: 写回之后只更新它写过的子树

**What to build:** 写回之后那一趟只更新被写回骨的子树；没有物理写回的模型整段跳过。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 没有刚体的模型在一次 after-physics 趟里世界矩阵更新次数为 0（02 那一格）。
- [ ] 有写回的模型只从脏根走子树：更新次数与脏子树的骨数成正比；把与写回无关的那部分骨数翻倍时，这一格不涨。
- [ ] 结果逐位相同：既有的 after-physics 顺序与逐位判据一字不改。
- [ ] 反证：把整棵树更新退回（注入），第一条必红。

## 判不了什么

不判 append 与 IK 更新顺序的代价。脏根只覆盖被写回的骨，形态驱动造成的牵连不在此票。

## Report

分支 `bp-eval`（基线 `e408b312`），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 两处"整棵树"都换成"只为脏根走子树"（票面验收 5 点名的那两处，都在 `src/eval/skeleton_evaluator.cpp`）：
   - `Runtime::apply_physics_pose()`：`update_all_globals()` -> `update_the_dirty_subtrees(false)`。
   - `Runtime::evaluate_pass(true)`：同一个换法（`update_the_dirty_subtrees(true)`）；FK 那一趟
     （`evaluate_pass(false)`）仍走 `update_all_globals()`，因为它把每根骨的 local 都重算一遍。
   - `update_all_globals()` 没有删：FK 那一趟与注入那一臂仍用它。
2. 脏根的定义（票面要求写清）：
   - 写回那一趟的脏集合 = `state[i].has_physics_world` 为真的骨，也就是这一帧物理真的写回了的那几根
     （步进器在 pose channel 上打 `physics_driven`，只由动力刚体 mode physics / physics-and-bone 产生；
     kinematic 刚体、以及没有刚体的模型都不在内）。
   - 写回之后那一趟的脏集合 = `bone.deform_after_physics`（这一趟重算 local 的那几根）**减去**写回已经走过的：
     一根 after_physics 骨如果自己是写回骨、或祖先里有一根写回骨，写回那一趟已经把它连它的子树写过了。
   - 脏根 = 自己脏、而祖先里没有一根脏的骨。每根脏根只从自己往下走，所以写的是"脏根的子树的并"，每根骨至多
     写一次。写回之后那一趟往下走时碰上写回骨就停（`update_globals_the_write_back_left`）：那一棵子树的
     世界矩阵由样本给出，再写一遍是同一批字节。
   - 为什么逐位不变：写进 `BoneState::world` 的公式（`write_world`）只读两样——它自己的 local / 物理字段，
     与它父骨的 world。这两趟只改脏集合里那几根骨的这两样；没被脏根盖住的骨，两样输入与上一趟写它时逐位相同，
     重算只会写下同一个值。append 与 IK 那几处 `update_globals_from(index)` 的调用点一字未动。
3. 反证缝 `$MMDM_AFTER_PHYSICS_WHOLE_TREE=1`：两处都退回 `update_all_globals()`（就是这个改动之前的样子），
   产品第一次走那两趟时往 stderr 打一行 `[WARN] ... TEST INJECTION ...`。它只改这两格计数，不改任何字节
   （第三节的 RED-B 与 `test_322`）。
4. 验收 1（没有刚体的模型那一趟为 0）：`single-leg-ik`（6 骨、0 刚体）6 -> 0；`append-translate`（5 骨、
   0 刚体）5 -> 0；`pmx21-soft-body`（1 个 kinematic 刚体，没有写回）3 -> 0。读者：`test_319`（改形的那一条）
   与 `test_323`（注入那一臂红、不注入那一臂绿）。
5. 验收 2（只从脏根走子树、翻倍不涨）：`test_321` 的 A 臂——四份 spec 样机，脏子树 1 / 1 / 2 / 2 根骨，
   每帧写 1 / 1 / 2 / 2 次：narrow 与 wide 的写回宿主一样、旁支骨 1 根对 2 根，两格都是每帧 1；deep 与 narrow
   的旁支骨一样、宿主下面多一根，每帧 2；nest 把 after_physics 骨放在宿主上面，同样每帧 2（不剪枝那一版在
   这一臂上读 3/帧，见第三节 RED-C）。B 臂：仓里两份（`single-joint-pendulum` 4 骨 / 每帧 2、`chain-hang`
   7 骨 / 每帧 5）都非 0 且小于"每帧每根骨"。
6. 验收 3（逐位相同）：`test_322` 在六份样机上比两条臂——产品自己算的逐帧 sha256（世界矩阵 / 顶点 / 法线 /
   姿态水印）逐格相同，`dump_bones` 写下的骨矩阵产物逐字节相同。既有逐位判据一字未改，都跑过（第四节）。
7. 验收 4（反证）：`test_323`，见第三节 RED-B。
8. 没有新增读数格：这一票只改"写几次"，票 02 的两格（`after_physics_world_matrix_updates` /
   `world_matrix_updates`）就是它的读者，所以"每格新读数当场有读者"这一条是空的（没有新格）。产品面没有新
   参数、没有新开关，`--help` 一字不动；`src/session/` 下一个文件都没碰（包括那两条会与另一条道同文件的
   出口），所以这一票与别的道没有共同写点。

写下的注释（两处，都在 `src/eval/skeleton_evaluator.cpp`，理由）：

- `update_globals_the_write_back_left` 上面一句：为什么碰上写回骨就停（那一棵子树的世界矩阵由样本给出，
  写第二遍是同一批字节）——读代码只看得见"停"，看不见"为什么可以停"。
- `update_the_dirty_subtrees` 上面三句：脏集合是哪两类骨，以及"没被脏根盖住的骨为什么可以不写"——这依赖
  `write_world` 只读自己的 local 与父骨的 world，是另一处代码的事实。两条都是"读代码看不出来"的定义，不是
  过程记录。测试模块的 docstring 照既有惯例写（判什么 / 为什么仍然绿 / 判不了什么）。

### 二、改判据的清单与理由

只改形了一个既有的判据模块（`tests/test_319_the_evaluation_readings_land.py`，票 02 的那一份），三处，外加
清环境那一行：

| 判据 | 原来判什么 | 改成判什么 | 为什么不是弱化 |
| --- | --- | --- | --- |
| `world_problems` 里"一行等于合计"那一条 | 两模型那一趟里只要**有一行**的 `world_matrix_updates` / `after_physics_world_matrix_updates` 等于整批合计就红 | 只有**每一行**都等于合计才红 | 这一票之后"一份合计整个落在一份模型上"是合法的（两模型那一趟现在是 `(0, 2)`，之前是 `(12, 6)/(12, 8)`），旧形状会把一条正确的读数判红。它守的那件事（把整批抄进每一行）仍由同一条判据判，反证那一枪（把每一行改成合计）仍然红 |
| `a_model_without_rigid_bodies_problems`（`test_a_model_without_rigid_bodies_still_writes_world_matrices_in_that_trip` 用的就是它） | 没有刚体的模型那一趟 **> 0 且 ≥ 骨数**（"今天仍然走整棵树"的起点读数） | 那一格 **== 0**，另加一条非空转（整拍写的世界矩阵 > 0） | 不是弱化：同一条臂、同一份样机、同两格、同一个量；判的是这一票之后的事实。票 02 那条的 docstring 原话就是"今天不是 0，票 12 才让它变 0" |
| `test_a_reading_whose_after_physics_cell_is_zero_is_red` | 把那一格 doctored 成 0，必须红 | 改名为 `..._is_not_zero_is_red`：doctored 成"骨数"，必须红，并要求判词点名 `expected 0` 与那个数 | 不是弱化：改答案里的值那一枪跟着新的期望走。0 现在是正确值，再把 0 当反证就是"把绿判红" |
| `INJECTIONS`（环境清理那张表） | 清掉本批别的注入 | 多一条 `MMDM_AFTER_PHYSICS_WHOLE_TREE` | 不是判据：让外面的一个环境变量不能替这一跑做决定（这一批的注入不注入要由判据自己说） |

没有删任何判据；新增 `test_321` / `test_322` / `test_323`（票面给的号段）。既有的逐位判据
（`test_265` 的 PICTURE 摘要、`test_311` 与 `test_313` 的字节、`test_176` 的同帧那一族、`test_30` 的
after-physics 帧序、`test_45` 的付与写回）一字未改。

### 三、反证那一枪的原始红输出

**RED-A（改前的产品）：** 把 `git show HEAD:src/eval/skeleton_evaluator.cpp` 写回工作树、重建（改前的产品），
四个模块的原话：

    test_321: AssertionError: Lists differ: ["the model 't321-narrow': the trip after [1415 chars]ion'] != []
     First extra element 0:
    "the model 't321-narrow': the trip after the write-back wrote a world matrix 12 time(s), and the dirty subtree
     this spec declares holds 1 bone(s) over 2 evaluation(s) (expected 2): that trip walks the subtrees the write-back
     and this half made dirty, each bone once"
    "the model 't321-wide': ... wrote a world matrix 16 time(s), ... (expected 2): ..."
    "the model 't321-deep': ... wrote a world matrix 16 time(s), ... (expected 4): ..."
    "the model 't321-nest': ... wrote a world matrix 16 time(s), ... (expected 4): ..."
    "the committed model 'single-joint-pendulum': that trip wrote 16 world matrix/matrices over 2 evaluation(s) of a
     model of 4 bone(s), and walking the whole model every time would write 8: ..."
    "the committed model 'chain-hang': that trip wrote 28 world matrix/matrices over 2 evaluation(s) of a model of
     7 bone(s), and walking the whole model every time would write 14: ..."
    test_322: AssertionError: Lists differ: ['single-leg-ik: both arms report the trip[1220 chars]ing'] != []
    'single-leg-ik: both arms report the trip after the write-back as [24]: the arm that walks the whole tree has to
     pay more, otherwise these two arms are the same run and the comparison above proves nothing'
    'single-joint-pendulum: both arms report ... as [32]: ...'
    test_323: AssertionError: Lists differ: ['the model without rigid bodies: model 0 [162 chars]alk'] != []
     First extra element 0:
    'the model without rigid bodies: model 0 reports after_physics_world_matrix_updates=12 for a model of 6 bone(s),
     expected 0: no bone of this model was written back, so that trip has no dirty subtree to walk'
    test_323: AssertionError: [] is not true : the injected arm printed nothing that names itself a TEST INJECTION
     (stderr reads ''): a criterion cannot tell a red the injection caused from a red the product caused
    test_319: AssertionError: Lists differ: ['the model without rigid bodies: model 0 [161 chars]alk'] != []
     'the model without rigid bodies: model 0 reports after_physics_world_matrix_updates=6 for a model of 6 bone(s),
      expected 0: no bone of this model was written back, so that trip has no dirty subtree to walk'

（`test_322` 的 doctored 那一枪在改前也是绿的：它比的是两条臂自己的产物，与产品走哪一条路无关。）

**RED-B（产品级注入 `$MMDM_AFTER_PHYSICS_WHOLE_TREE=1`）：** 产品自己的那一行（stderr）：

    [WARN] $MMDM_AFTER_PHYSICS_WHOLE_TREE=1 is injected: the trip after the physics write-back writes a world matrix
    for every bone of a model again, instead of the subtrees the write-back and that trip's own pass made dirty, so its
    cells cannot say which bones paid. This is a TEST INJECTION (the counter-proof of the dirty subtrees), not a normal
    path.

同一条判据在注入臂上的红（判什么 / 期望什么 / 实际拿到什么）：

    [T323] B: the model without rigid bodies: model 0 reports after_physics_world_matrix_updates=12 for a model of
    6 bone(s), expected 0: no bone of this model was written back, so that trip has no dirty subtree to walk

注入前后两臂的值（同一份样机、同一跑，`--scrub 0,1`）：`clean=[0] injected=[12]`（每帧每根骨 6 次 × 2 帧），
即注入那一臂正好退回改前那个数。六份样机上注入那一臂的每帧数与改前的产品逐位对上：

    single-leg-ik 6 / single-joint-pendulum 8 / collision-pair 6 / deform-after-physics 10 /
    append-physics-host 14 / chain-mode2-hang 14   （每帧，注入臂 = 改前原样）

注入前后帧的字节逐位相同（`[T323] C: clean=[0] injected=[12], the frame digests are the same`），
`test_322` A 臂把这件事在六份样机上判死（逐帧 sha256 逐格相同 + 骨矩阵产物逐字节相同）。

**RED-C（多出来的那一枪：把剪枝去掉，`test_321` 的 nest 臂必红）：** 临时把写回之后那一趟的
`update_globals_the_write_back_left` 换成 `update_globals_from`（值一模一样，多写一遍写回走过的那一段）：

    test_321: "the model 't321-nest': the trip after the write-back wrote a world matrix 6 time(s), and the dirty
    subtree this spec declares holds 2 bone(s) over 2 evaluation(s) (expected 4): ..." （另有点名 nest 与 deep 的
    那一条：the arm whose after_physics bone sits above the write-back host reports the cell 6 and the arm with the
    same two dirty bones below the root 4: ... it would read 6 there）

这一枪不在提交里（改回来之后重建的 exe 与判据通过的那一枚逐位相同：sha256 `78daa608...`）；它证明 nest 那一
臂不是空转的，也证明这一格读得出"谁付了两遍"。

### 四、关键读数长什么样

每帧、单模型（`--profile stable --no-frame-cache --scrub 0`，`timeline_dump` 的 `model_usage` 行）：
改前 -> 改后（`after_physics_world_matrix_updates`；括号里是同一跑的 `world_matrix_updates`）：

    single-leg-ik          6 骨 0 刚体        6 -> 0    (12 -> 6)
    append-translate       5 骨 0 刚体        5 -> 0    (12 -> 7)
    pmx21-soft-body        3 骨 1 kinematic   3 -> 0    ( 6 -> 3)
    single-joint-pendulum  4 骨 2 刚体        8 -> 2    (12 -> 6)
    collision-pair         3 骨 2 刚体        6 -> 1    ( 9 -> 4)
    deform-after-physics   5 骨 3 刚体       10 -> 4    (15 -> 9)
    chain-hang             7 骨 6 刚体       14 -> 5    (21 -> 12)
    chain-mode2-hang       7 骨 6 刚体       14 -> 5    (21 -> 12)
    append-physics-host    7 骨 3 刚体       14 -> 6    (25 -> 17)

四份 spec 样机（两帧的合计，脏子树 1 / 1 / 2 / 2 根骨）：改前 12 / 16 / 16 / 16 -> 改后 2 / 2 / 4 / 4。

判据自己的读数（原样行）：

    [T321] A: {'t321-narrow': (3, 2, 2, 8), 't321-wide': (4, 2, 2, 10), 't321-deep': (4, 4, 2, 12),
               't321-nest': (4, 4, 2, 12)}
    [T321] B: {'single-joint-pendulum': (4, 4, 2, 12), 'chain-hang': (7, 10, 2, 24)}
    [T322] A: [('single-leg-ik', 6, [0], [24]), ('single-joint-pendulum', 4, [8], [32]),
               ('collision-pair', 3, [4], [24]), ('deform-after-physics', 5, [16], [40]),
               ('append-physics-host', 7, [24], [56]), ('chain-mode2-hang', 7, [20], [56])]
    [T322] B: frame 3, bone #0 ('全ての親'), component m[3]: 0 vs 0.5
    [T323] A: [WARN] $MMDM_AFTER_PHYSICS_WHOLE_TREE=1 is injected: ...
    [T323] C: clean=[0] injected=[12], the frame digests are the same

（`[T32x]` 每一行里的元组是：骨数、`after_physics_world_matrix_updates`、求值帧数、`world_matrix_updates`；
`[T322] A` 的方括号两条是 clean 与注入臂的这一格——两臂的字节相同而计数不同，正是这一票要的两件事。）

### 五、验收读数（这一趟真跑的，命令与原样的行）

- `CMAKE_BUILD_PARALLEL_LEVEL=4 mise run build` -> `[OK] ...\build\mmdm.exe`
  （`exe-sha256=78daa60872e542e11863fea836cc3aca4d740a245c5213ded7b8506ef3686152`，下面三跑都在这一枚上）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_319*|test_321*|test_322*|test_323*'`
  -> `counts: cases=16 passed=16 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T054613Z-pattern-j4.txt`）。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_319*|test_320*|test_321*|test_322*|test_323*|test_265*|test_311*|test_313*|test_176*|test_30_*|test_45*|test_75*|test_77*|test_102*|test_109*|test_114*|test_126*|test_172*|test_173*|test_239*|test_266*|test_272*|test_287*|test_288*|test_289*|test_290*|test_291*|test_292*|test_297*|test_111*'`
  （这一票动到的读数面的全部既有消费者：dump 的报告与摘要行、KEEP 行的 PICTURE 摘要、两条并行臂的字节、
  同帧那一族、after-physics 帧序、付与写回、世界/相位那几条）
  -> `counts: cases=190 passed=190 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T054241Z-pattern-j4.txt`）。整档留在主检出跑。
- `mise run lint` -> 一句也不说（`src/` 与 `fixtures/specs/` 零命中）。

### 六、留了什么旧账与判不了什么

- 不判 append 与 IK 在那一趟里额外写了几次（票面自己点名的第一条）：`append-physics-host` 那一格 6 里，
  几格来自写回子树、几格来自那两处 `update_globals_from(index)` 的调用点，这一票不分开（那一半是 15 的事）。
- 不判时长：这一票一格墙钟也没有；省下的时间不进任何判据（bench 那边才有）。
- 不判脏判定在别的路上对不对：预滚（07）、帧缓存失效（08/09）、预览重建（16）各有自己的入口，这一票只碰
  "写回之后那一趟"这两处。
- 不判形态驱动造成的牵连（票面第二条）：脏集合里没有 morph 那一维，今天也没有样机把"morph 改了骨、而那根骨
  不在脏子树里"摆出来。
- after_physics 骨"在写回骨下面"那一支没有正面样机：那一支由 nest 臂的反面（RED-C）覆盖——去掉剪枝就红——
  但仓里没有一份样机真的把 after_physics 骨放在写回骨下面，所以"写回那一趟已经写过它、这一趟必须跳过"这一句
  只有反证、没有正控。要补它得再写一份 spec 样机，票面没要求，记在这里。
- `deform-after-physics` 那一份的 after_physics 骨正好就是写回宿主，所以"after_physics 骨带来子树写"这一半
  在仓里的样机上与"写回骨"那一半重合；分开它们的正面证据只有 spec 写出来的 nest / 与 deep。
- 注入只有一个：它把两处一起退回整棵树。分不清"只退回写回那一处"与"只退回写回之后那一处"的读数差——这一票
  没有为它们各立一条注入（那会是两条只差一行的开关，收益不成比例）。
