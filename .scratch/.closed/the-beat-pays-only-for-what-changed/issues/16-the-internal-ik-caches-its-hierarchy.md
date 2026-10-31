# 16: 内部 IK 缓存层级、在原位求解

**What to build:** 骨架层级按模型缓存；求解在一份草稿姿态上原位做；只回传变化的 links 与骨。

**Blocked by:** 15

**Status:** resolved

- [ ] 每帧每约束不再构建层级：构建层级次数与模型数成正比、与帧数无关（02 那一格）。
- [ ] 整份复制姿态的次数降到每约束 0 次或常数次（今天两次）。
- [ ] 求解结果逐位相同：既有的 outcome 与 residual 读数一字不改地绿。
- [ ] 骨表变化（换模型、加骨）时缓存失效，下一次重新构建。
- [ ] 反证：把层级缓存冻住不让失效，骨表变化那一臂必红。

## 判不了什么

迭代次数与收敛行为不变，这一票不减少迭代。缓存层级不跨模型共享。

## Report

### 一、做了什么（逐条对验收点）

1. **层级按骨表缓存（第 1、4 条）**：`src/eval/internal_ik.cpp` 里 `build_hierarchy` 不再是"每次求解都建"，
   而是 `hierarchy_of(skeleton)` 的回答：缓存条目是 `{骨数, 指纹, parent, children}`，键是**这份骨表的内容**
   （每根骨的父下标 + 骨数；指纹只把候选收到一格，命中之后仍逐格对 parent，答案由骨表自己说，所以哈希撞车不改
   答案）。骨表变了（换模型、加骨、换父）就是另一份内容，于是下一次求解重新建 —— 这就是"失效"，不需要谁记得
   去发布一个失效事件：缓存里没有第二处真相。条目最多 8 份，满了丢最旧的一份（丢了只是重建，不是错答案）。
   计数的唯一写者仍是 `build_hierarchy` 自己，于是 `internal_ik_hierarchy_builds` 数的是"真的建了几次"。
2. **在原位求解、只留链自己的那一块（第 2 条）**：`solve_internal_ik` 的入参从 `const initial` 变成
   `std::vector<IkBoneTransform> &draft`，`IkSolveResult::bones` 删掉（一处事实：姿态就是调用方手上那一份）。
   求解原先整份复制两次（开局一次、验完再一次），现在一次都不复制：初值与"到目前为止最好的一份"只留**链上那几棵
   子树**里的骨（`footprint`），`moved` / `zero_displacement` 只在那块上比。所有校验都排在第一次旋转之前，
   所以被拒的约束不会改草稿（这一点写进了头文件的契约里）。调用方 `ik_apply` / `collapse` /
   `collapse_controllers` 里那三处 `pose = solved.bones` 随之删掉；`internal_ik` / `ik_graph_from_model` /
   `fk_to_ik` 三个探针各留自己的一份拷贝（它们要报"改前 / 改后"两列）。
3. **结果逐位相同（第 3 条）**：索解、迭代、夹取、两节闭式解、outcome / residual 的算法一格没动；变的只是
   "初值与最好值存在哪"。证据：`test_30_internal_ik`（求解器自己的逐骨位姿 / residual / outcome）、
   `test_08b` / `test_10_*` / `test_244` / `test_245`（collapse 折叠出的 VMD 字节逐字节相同）、
   `test_347` / `test_348`（IK 半边与开关那一族）全绿，见第五节。
4. **骨表变化就重建（第 4 条）**：正面判据是 test_353 的 C 臂 —— 一份工程里两份**骨数不同**的模型（5 与 6，
   第二份比第一份多一根链外骨）都走到解算器，4 帧之后 `internal_ik_hierarchy_builds=2`（每份骨表一次；改前是
   8 = 2 × 帧数）。两份样机由本模块写下 spec、由产品自己的 `generate_fixtures` 写出来（落在 test-tmp 下），
   不是提交进 `assets/` 的新资产。
5. **反证（第 5 条）**：产品级注入 `$MMDM_INTERNAL_IK_HIERARCHY_FROZEN=1` —— 解算器建过的第一份层级发给之后
   每一份骨表，也就是"缓存再也不失效"；产品自己往 stderr 打一行 `[WARN] ... TEST INJECTION ...`（形状照
   `src/eval/gesture_override.cpp`）。test_354 在那一臂上要求 C 臂红（拿到 1，期望 2），并逐位比对两臂：
   4 帧的 `pose_sha256` / `frame_identity` 相同、报告其余 82 格与 `model_usage` 逐位相同，只差那一格与日志里
   一行墙钟。
6. **读数面**：没有新格。`internal_ik_hierarchy_builds` / `internal_ik_pose_copies` 还是 dump 的报告 JSON 与
   摘要行那两处，读者是 test_319（改形，见第二节）与 test_353 / test_354。

改动文件：`src/eval/internal_ik.{h,cpp}`、`src/eval/ik_apply.cpp`、`src/eval/collapse_operator.cpp`、
`src/eval/internal_ik_operator.cpp`、`src/eval/ik_graph_from_model_operator.cpp`、
`src/session/timeline_collapse.cpp`、`tests/test_319_the_evaluation_readings_land.py`，新增
`tests/test_353_the_internal_ik_caches_its_hierarchy.py`、`tests/test_354_the_frozen_hierarchy_goes_red.py`。
`src/eval/motion_edit.cpp` 一个字节没动（它改动前就已经 1505 行）。

写的注释只有四处，理由：① 指纹为什么只覆盖父下标与骨数（读代码看不出"骨名不参与层级"）；② 指纹命中之后为什么
还要逐格比一次（哈希撞车）；③ `footprint` 是什么、为什么它够（"一次求解只动链上的子树"这一步读代码要自己推）；
④ 头文件里 `draft` 的契约（会被原地改写、被拒时不动）——调用方必须知道。

### 二、改判据的清单与理由

| 判据/读者 | 原来判什么 | 现在判什么 | 为什么不是弱化 |
| --- | --- | --- | --- |
| `test_319` 的 `ik_problems`（带 controller 约束的图） | `internal_ik_pose_copies == 2 * internal_ik_hierarchy_builds`（"每解一次整份复制两次"） | `internal_ik_pose_copies == 0`，并保留 `hierarchies > 0`（这条仍然要求解算器真的跑过） | 这一格是**上界收紧**（2 → 0），不是放宽：同一个格、同一个臂，期望值跟着票面从"每次两份"变成"一份都不许" |
| `test_319` 的 H 臂（改答案里的值） | 把复制数改成 `= hierarchies`，要求红并说"expected two copies per solve" | 把复制数改成 `= 2 * hierarchies`（改前的样子），要求红并说"expected 0" | 反证仍然落在同一格：一个说"每次求解整份复制两次"的读数必须红。改前那一版在新产品上恰好是"合法的读法"，留它会把改前的产品判绿——那是把主从关系弄反 |
| 同上（docstring 三、与"为什么它仍然绿"） | 写的是"每解一次建一次层级、整份复制两次" | 写成"层级按骨表建、整份复制 0 次（只为链上那几棵子树留初值与最好值）"，并指到 test_353 / test_354 | 散文跟着判据走；射程说明改对了，语义没动 |

- 没有删任何判据；test_347 / test_348 / test_320 / test_265 / test_266 一字未动（都跑过，见第五节）。

### 三、反证那几枪的原始红输出

**RED-A（改前的产品，`exe-sha256=753f8e5f52cac1f04a3a66b3e8e191fba69fbf13348f04483aed1bebb75db126`）**
把 `src/` 的改动 stash 掉、重建出改前的产品，跑新判据（`mise run test --tier fast --no-build -j 4 --pattern
'test_353*|test_354*|test_319*'` -> `cases=19 passed=13 failed=6`）：

```
FAIL: test_the_hierarchy_is_built_once_and_not_once_per_frame
AssertionError: the four-frame run: the solver built 4 skeleton hierarchie(s) over 4 frame(s), expected exactly 1:
               the bone table is the same on every frame, so the hierarchy is built once and reused
               the four-frame run: the solver copied the whole pose 8 time(s) over 4 frame(s), expected 0: ...
FAIL: test_a_bone_table_change_builds_the_hierarchy_again
AssertionError: the two-table run: 2 model(s) whose bone tables differ reached the solver and it built 8
               hierarchy/hierarchies, expected one per bone table (2): ...
FAIL: test_the_internal_solver_reads_its_hierarchies_and_its_pose_copies   (test_319 改形之后的那一条)
AssertionError: the controller graph: the solver built 1 hierarchy/hierarchies and copied the whole pose 2 time(s),
               expected 0: it solves on the draft pose it is handed and keeps only the chain's own bones
FAIL: test_the_injection_says_what_it_is                  (test_354)
AssertionError: 'TEST INJECTION' not found in '' : the injected run printed no '[WARN] ... TEST INJECTION ...' line
FAIL: test_the_bone_table_change_is_red_under_the_freeze   (test_354)
AssertionError: 'built 1 hierarchy' not found in "the frozen run: 2 model(s) whose bone tables differ reached the
               solver and it built 8 hierarchy/hierarchies, expected one per bone table (2): ..."
FAIL: test_the_plain_arm_is_green_on_the_same_criterion    (test_354)
```

（第六条红的是"不注入那一臂在同一条判据上也不是绿的"——在改前的产品上它是红的，红的正是整份复制那 16 次；
改成之后这一条转绿，见第四节。）

**RED-B（产品级注入 `$MMDM_INTERNAL_IK_HIERARCHY_FROZEN=1`，改后的产品）**：产品自己的那一行（stderr）：

```
[WARN] $MMDM_INTERNAL_IK_HIERARCHY_FROZEN=1 is injected: the skeleton hierarchy the solver built first is served to
every bone table afterwards, so a model whose bone table differs from it reuses a hierarchy that is not its own.
This is a TEST INJECTION (the counter-proof of 'a bone table change builds the hierarchy again'), not a normal path.
```

同一条判据在注入臂上的红（判什么 / 期望什么 / 实际拿到什么，test_354 的 `[T354] B:` 原样行）：

```
[T354] B: the frozen run: 2 model(s) whose bone tables differ reached the solver and it built 1
          hierarchy/hierarchies, expected one per bone table (2): the hierarchy a cache holds for another bone
          table is not this one's
```

两臂逐位相同：`[T354] C: 4 frame(s) byte-identical; 82 cell(s) identical but internal_ik_hierarchy_builds (2 vs 1)`
（`pose_sha256` / `frame_identity` 逐帧相同，报告其余每一格与 `model_usage` 逐位相同，只差日志里那一行墙钟
"这份模型装载用了多少毫秒"——既有产品面的旧账，不是这一票造的）。

另外两条"改答案里的值"的反证：

```
[T353] E: a doctored reading: the solver copied the whole pose 8 time(s) over 4 frame(s), expected 0: it solves on
          the draft pose it is handed and keeps only the chain's own bones
[T354] E: a doctored reading: the solver copied the whole pose 16 time(s) over 4 frame(s) x 2 model(s), expected 0: ...
```

### 四、关键读数（这一趟真跑的）

样机由本模块自己写 spec、产品自己的 `generate_fixtures` 写出来：A = 5 根骨，B = 5 根 + 一根链外骨（6 根），
链是 左腕 → 左ひじ → 左手首，目标是一个骨型控制器（首，它在链的子树之外），每帧都带键。

| 臂 | `internal_ik_hierarchy_builds` | `internal_ik_pose_copies` |
| --- | --- | --- |
| 一份模型、4 帧、每帧都解 | 4 → **1** | 8 → **0** |
| 两份骨表（5 / 6 根）、4 帧、两份都解 | 8 → **2** | 16 → **0** |
| 冻结注入下的同一趟（反证） | **1**（期望 2，红） | 0 |
| `single-leg-ik` + controller 图（`test_319` 的 D 臂，16 次求值里解 1 次） | 1 → 1 | 2 → **0** |

```
[T353] A: two samples, 5 and 6 bone(s) ('構造グループ' / '構造グループ')
[T353] B: 4 frame(s) -> evaluations=4 samples=4 hierarchies=1 pose_copies=0
[T353] C: 2 bone tables -> evaluations=4 hierarchies=2 pose_copies=0
[T353] D: {'internal_ik_hierarchy_builds': 2, 'internal_ik_pose_copies': 0}
[T354] D: the plain arm builds 2 hierarchie(s) for 2 bone tables
```

摘要行（两模型那一趟，同两格在 `internal_ik_pose_copies=` 与 `asset_parses=` 之间）：

```
... internal_ik_hierarchy_builds=2 internal_ik_pose_copies=0 asset_parses=2 ...
```

两模型那一趟的逐帧帧号与 pose（同一份工程、同一串帧）：

```
2 4 2 0
[(0, 'c762a0b0b1b1880a'), (1, 'a57d9c360ebbd0d7'), (2, 'b9a0915ef9f3efa1'), (3, 'c9c295485b6148e5')]
```

### 五、验收读数（这一趟真跑的，命令与原样的行）

- 开工前 `git merge main` 一次（`fa26903e..9f102824`，之后没有再 merge）。
- `CMAKE_BUILD_PARALLEL_LEVEL=4 mise run build` -> `[OK] ...build/mmdm.exe`，
  `exe_sha256 = 68a3abcc1c5e29516b76a9f4a0c436c6ca61896de72287a2c561fa5d0398c22e`（下面全部测试都跑在这一枚上）。
- 本票的判据：`mise run test --tier fast --no-build -j 4 --pattern 'test_353*|test_354*'`
  -> `cases=10 passed=10 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T124006Z-pattern-j4.txt`）。
- 读数面的既有消费者（IK 那一族 + collapse / fk_to_ik / internal_ik 那三支探针 + 读 dump 报告的那几族）：
  `mise run test --tier fast --no-build -j 4 --pattern
  'test_08b*|test_10_*|test_244*|test_245*|test_30_*|test_28*|test_193*|test_37*|test_42*|test_19*|test_237*|test_240*|test_241*|test_242*|test_243*|test_247*|test_260*|test_319*|test_320*|test_347*|test_348*|test_265*|test_266*|test_353*|test_354*'`
  -> `cases=483 passed=483 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T124449Z-pattern-j4.txt`）。
- `mise run lint` -> 无输出（干净）。
- 先红后绿走过一遍：把 `src/` 那七份 `git stash` 掉、重建出改前的产品，上面那六条红（第三节 RED-A），
  `git stash pop` 重建之后转绿（第四节）。

### 六、留了什么旧账、与票面不符的一处、判不了什么

- **与票面"缓存层级不跨模型共享"不符**：这一票的缓存按**骨表内容**共享（键是父下标 + 骨数），所以两份骨表
  完全相同的模型只会建一次。票面那一句写的是"判不了什么"里的一个边界，不是要求；我的判据按"一份骨表一份
  层级"写，用的两份样机骨数不同（5 / 6），所以对"按模型缓存"与"按骨表内容缓存"两种同样正确的写法都成立——
  这是不把判据钉在实现上的选择。要改成"只按模型"请主控定。
- **`internal_ik_pose_copies` 现在结构上是 0**：格还在（dump 报、test_319 与 test_353 读），但它数的是"求解器
  复制整份姿态的次数"，而求解器不再整份复制——它不再有"非 0"的路。这正是票面第 2 条要说的事；留着这一格是
  为了让"两次 → 0"这条变化有读者。链自己那一块（`footprint`）的复制不进这一格，因为它不是整份姿态。
- **outcome / residual 没有两模型那一面的格子**：dump 只报合计，逐条约束的 outcome / residual 只有单模型的
  `gizmo_dump` 有。所以 test_354 用逐帧 `pose_sha256` 逐位相同来说"答案没变"（比 outcome / residual 更强：
  同一个姿态不可能来自两次不同的解算），`test_348` / `test_30` / `test_08b` 继续守着解算本身的答案。
- **判不了缓存条目的代价**：这一格只数"建了几次"，不数建一次花多少（骨数规模不进判据），也不判 8 条目的上限
  与淘汰策略（注入了冻结之后才能判"不失效会红"）。
- **进程级计数**：`internal_ik_account()` 仍是进程累计（照 02 的形状），一趟 dump 里 `apply_controller_ik` 取
  自己那一段的差，所以一格读数只属于这一趟的求解。
- **两份样机的模型名相同**（都叫 構造グループ，spec 里的模型名只有一个符号可用）：这一票不判"两份模型按名字
  区分"，图与骨表按骨数对账（5 / 6），而 `ik_constraint_graph_matches_model` 照样按名字 + 骨数两样一起判。


## 主控定的一处（随 16 落地）

票面 What to build 写“骨架层级按模型缓存”、「判不了什么」写“缓存层级不跨模型共享”。落地的实现按
**骨表内容**缓存：两份骨表逐格相同时只建一次。这比“按模型”更少一份第二真相源（模型号不是骨表的身份），而命中后仍逐格比
父下标，所以哈希撞车不改答案。做法与它的两个边界（条目上限 8、超了就重建）已写进票面 Report。
判据用两份骨数不同的样机（5/6），对“按模型”与“按骨表内容”两种写法都成立——这是故意的：判据不钉在实现上。
