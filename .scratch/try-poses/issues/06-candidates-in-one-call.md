# 06: 候选：一次调用问一组姿态

**What to build:** 一次调用问一组候选姿态：动的骨取所有候选里出现过的骨的并集再加各自子树，候选之间共享建帧、共享未动顶点的蒙皮结果、共享未受影响部位的几何索引；只重蒙主导权重落在那组骨上的顶点。每个候选逐条答三档与归属。出现集合外的骨不退化，而是具名拒绝。

**为什么它是真事：** 这是这一轮唯一那条性能承诺的落点。摊销不存在，一千帧的搜索就还是一千趟。

**Blocked by:** 05

**Status:** done

- [x] 一次传十八个候选，逐条答出三档与归属；某一候选答的数与"单独传它"逐位相同。
- [x] 同一组候选分两次调用、顺序不同，答出的数逐位相同。
- [x] 动的骨集合外的骨被具名拒绝，名字说得出是第几个候选取的哪根骨。
- [x] 反证：把"只重蒙动过的顶点"换成"全量重蒙"，答案不变而判据仍绿——这证明它是成本不是语义。

## Report

### 建了什么

三份新文件，按概念分工；两份既有文件只多了一道门。

- `src/eval/trial_pose.{h,cpp}`（80 + 127 行）：骨这一侧的"一个候选"。`TrialTurn`（一根骨 + 一个已经拼好的轴角），`TrialReach`（一次调用能动的骨：每个候选点过名的骨加每根骨自己的子树，拓扑序），`TrialTurnedPose`（在当帧姿态上按父空间左乘转出这个候选的世界矩阵，只写它自己那几条 turn 够到的子树）。
- `src/eval/trial_candidates.{h,cpp}`（81 + 220 行）：一次调用怎么把一套候选摊开。建帧、当帧的蒙皮、当帧的骨矩阵流、每根骨的反向索引、每个顶点是哪几个部位的角、每部位的几何索引、当帧自己的穿透表，全部按调用取一次；每个候选只写它自己的骨矩阵流那几行、只重蒙它够到的顶点、只重放它够到的部位、只重查它动过的那几对。
- `src/operators/trial_family.cpp`（+107 行，344 行）：解析 `candidates`（骨名到下标、轴归一、角度为 0 或轴长为 0 的一条 turn 丢掉）、两条具名拒绝、把每个候选的穿透表交给既有的 `one_candidate()` 拼答案。答案的键一个没动。
- `src/eval/penetration_depth.{h,cpp}`（+32 / +84 行）：`PenetrationIndex`（一次姿态的几何索引：每部位的 BVH 按这份姿态摆好，一次调用里共享、只重摆动过的部位）与 `penetration_crossing_between()`（一对（顶点，部位）的判定，就是既有那条口径）。既有的 `penetration_crossings_of()` 多了一个可选的 index 出参，其余语义一个字没变：垂足须在三角形内、取最小正深度、法线取自资产声明、基线按（顶点，部位）逐条扣并在零处截断。
- `src/eval/skinning.{h,cpp}` + `src/cpu_render/skinning.{h,cpp}`：`skin_vertices` 多一个"只蒙这几个顶点"的入参。算式仍只有那一份，加法顺序没动，蒙皮结果没有第二处归属，也没有塞进资产几何。

### M 怎么算的

两根管子，各一次：

- 骨那一侧：把每个候选里每条 turn 的骨名解析成下标，落成一张"点过名"的表；`TrialReach::open` 从下标小的骨开始，凡点过名而还没被覆盖的，就把它和它下面的整棵子树按前序收进集合（父先于子），已被覆盖的跳过。所以 M = 点过名的骨 + 各自子树的并集，每根骨只进一次。
- 顶点那一侧：M 里每根骨在 `PenetrationParts::bone_vertex_start / bone_vertices`（票 04 那一条反向索引）上那一段，就是"主导权重落在这根骨上"的顶点。这是"只重蒙动过的顶点"唯一的前提。

`answers` 里 `bones_kept_at_truth` = 骨数 − |M|（这份样机 6 − 1 = 5）；`rigidly_followed_bones` 仍是 0，`physics_stepped` 仍是 false（刚性跟随是票 07），`skipped_part_pairs` 仍是空表。空候选时 |M| = 0，所以零点那一条的近似自陈与票 05 逐位相同。

### 一次调用摊开了什么（共享的三样 vs 每个候选各做一次）

按调用做一次（18 个候选摊在这一次上）：

1. `the_settled_pose_of_a_frame()` 取这一帧（票 05 那张表，命中就只是一次比较）；
2. 当帧的蒙皮两条流（`derived_store().skinned_of`，渲染器自己那一份）；
3. 当帧的骨矩阵流（`world × inverse(bind world)`，与 `skin_pass.cpp` 同一条写法，只有那一行是那一份）；
4. 每根骨的反向索引那一段（M 的顶点集）；
5. 当帧每部位的 BVH 摆放（`PenetrationIndex::place_all` 由 `penetration_crossings_of` 顺手填满）；
6. 当帧自己的穿透表 `frame_crossings_`；
7. "每个顶点是哪几个部位的角"的反向索引：只对 M 里的顶点建（一趟走完每部位的三角形，重复的角按部位只记一次）。这条索引是"哪些部位要重摆"的答案，因为一个顶点可以被两个部位的三角形共用，而它自己只归第一个引用它的材质。

每个候选各做一次（并且只做这些）：

1. 那几条 turn 的骨矩阵与子树 FK（`TrialTurnedPose::apply`：父世界 × 自己的 local，local 是当帧那一份，动过的骨只换旋转）；
2. 它够到的骨在骨矩阵流里的那几行；
3. 它够到的顶点的那几段反向索引（并集，按顶点序去重——一根骨只登记一次，所以不用去重）；
4. 重蒙：`skin_vertices(..., only = 这几个顶点)`，只写这些格；
5. 它够到的顶点是哪几个部位的角 → 这几个部位的 BVH 重摆；
6. 重查：**动过的顶点 × 每一部位** 加 **每一顶点 × 动过的部位**，两处不重叠；其余（顶点，部位）对直接取当帧那一条数（那一对的顶点没动、面也没动，同一条判据读同一个数）；
7. 把上一步写下的东西还原（顶点两条流、骨矩阵流那几行、那几个部位的 BVH），所以下一个候选从当帧出发。

一个候选从当帧出发这件事是可判的：`eighteen` 与 `backwards` 两次调用对同一个角度读到逐位相同的三档与归属。

### 判据（原始输出）

判据 1（十八个候选一次答完，逐条三档与归属；第八个单独传一次）。十八个候选是绕 `左足` 的第 12 帧、角度 −0.34 到 +0.34 每档 0.04 弧度（列出来的是 `vertices/deepest/depth_squared_sum` 与 `worst`）：

    [T18] {"angle": -0.34, "index": 0, "reading": "hh=4/1.0691757202148438/2.609805684092187 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 1.0691757202148438, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": -0.3, "index": 1, "reading": "hh=4/1.034354329109192/2.5328321782305707 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 1.034354329109192, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": -0.26, "index": 2, "reading": "hh=4/0.9986779689788818/2.4642286603816004 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.9986779689788818, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": -0.22, "index": 3, "reading": "hh=4/0.9622039794921875/2.4044880515738853 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.9622039794921875, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": -0.18, "index": 4, "reading": "hh=4/0.9249905347824097/2.3540373284707243 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.9249905347824097, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": -0.14, "index": 5, "reading": "hh=4/0.8870971202850342/2.3132370817315007 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.8870971202850342, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": -0.1, "index": 6, "reading": "hh=4/0.8485844135284424/2.2823791569551375 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.8485844135284424, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": -0.06, "index": 7, "reading": "hh=4/0.8095141649246216/2.2616845176353593 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.8095141649246216, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": -0.02, "index": 8, "reading": "hh=4/0.7699487209320068/2.251299930938565 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.7699487209320068, \"vertex\": 5}", "what": "eighteen"}
    [T18] {"angle": 0.02, "index": 9, "reading": "hh=4/0.7699487209320068/2.251299930938565 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.7699487209320068, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"angle": 0.06, "index": 10, "reading": "hh=4/0.8095141649246216/2.2616845176353593 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.8095141649246216, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"angle": 0.1, "index": 11, "reading": "hh=4/0.8485844135284424/2.2823791569551375 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.8485844135284424, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"angle": 0.14, "index": 12, "reading": "hh=4/0.8870971202850342/2.3132370817315007 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.8870971202850342, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"angle": 0.18, "index": 13, "reading": "hh=4/0.9249905347824097/2.3540373284707243 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.9249905347824097, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"angle": 0.22, "index": 14, "reading": "hh=4/0.9622039794921875/2.4044880515738853 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.9622039794921875, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"angle": 0.26, "index": 15, "reading": "hh=4/0.9986779689788818/2.4642286603816004 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.9986779689788818, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"angle": 0.3, "index": 16, "reading": "hh=4/1.034354329109192/2.5328321782305707 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 1.034354329109192, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"angle": 0.34, "index": 17, "reading": "hh=4/1.0691757202148438/2.609805684092187 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 1.0691757202148438, \"vertex\": 4}", "what": "eighteen"}
    [T18] {"approximation": {"bones_kept_at_truth": 5, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, "what": "eighteen-approximation"}
    [T18] {"angle": -0.06, "reading": "hh=4/0.8095141649246216/2.2616845176353593 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.8095141649246216, \"vertex\": 5}", "same_as_the_one_of_eighteen": true, "what": "alone"}

（`-0.02` 与 `+0.02` 那一对的最深数相同而归属顶点不同，是因为腿那一块的四个角在这两个角度上深度并列，最深那一次按部位序再按顶点序取第一个。判的不是并列怎么破，是同一组答案在两种传法下逐位相同。）

判据 2（同一组倒过来传，逐条按候选对齐）：

    [T18] {"angle": 0.34, "index": 0, "reading": "hh=4/1.0691757202148438/2.609805684092187 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 1.0691757202148438, \"vertex\": 4}", "same_as_the_one_at_17": true, "what": "backwards"}
    [T18] {"angle": -0.06, "reading": "hh=4/0.8095141649246216/2.2616845176353593 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.8095141649246216, \"vertex\": 4}", "same_as_the_one_at_10": true, "what": "backwards"}
    [T18] {"of": 18, "same": 18, "what": "backwards-total"}

（`index` 是列表里的位置，所以倒过来之后它也跟着倒：`index 0` 是原来的第 18 个。判的是同一个候选的数没变，18 条全 true。）

判据 3（骨名不在这副骨架里 ⇒ 具名拒绝，第几个候选、哪根骨）：

    [T18] {"ok": false, "said": "try_poses: refusing: candidate 2 names a bone this model's skeleton does not carry (bone.nope); nothing was done", "what": "misspelt"}
    [T18] {"ok": false, "said": "try_poses: refusing: candidate 1 names a bone this model's skeleton does not carry (足); nothing was done", "what": "second-name"}

（第二次那条是把 `左足` 写成 `足`：名字表里没有它，就具名拒绝。这既是脚本拼错，也是拿了别的模型的骨名。）

判据 4（反证：把"只重蒙动过的顶点"换成"全量重蒙"）。改的是 `src/eval/trial_candidates.cpp` 里那一句，把 `&vertices_` 换成 `nullptr`（于是每个候选把整份模型蒙一遍、部位也照旧只重摆它够到的几个），重编，跑同一份读数：

    $ python .tmp/drive.py .tmp/t18.py > .tmp/t18.full2.log
    $ diff .tmp/a.txt <(grep -v '"what": "cost"' .tmp/t18.full2.log) && echo 'NO LINE DIFFERS'
    NO LINE DIFFERS

加上全量重蒙之后 18 条、零点三条、单独那一条、拒绝那两条，一行都不差；同一份二进制上 `test_17[0-3]*.py` 33 个 case 全绿：

    [RESULT] passed 33, failed 0, errored 0, skipped 0, unknown 0
    counts: cases=33 passed=33 failed=0 errored=0 skipped=0 unknown=0 => green
    [FILE] build/test-results/20261128T173750Z-pattern-j8.txt

（改回 `&vertices_`、touch 重编、再跑同一份读数，与改动之前逐行相同。它是成本不是语义。）

判据 5（零点的绝对值，与票 05 之后逐位相同）：

    [T18] {"approximation": {"bones_kept_at_truth": 6, ...}, "candidates": [{"index": 0, "reading": "hh=0/0.0/0.0 hs=0/0.0/0.0 ss=0/0.0/0.0 worst=null"}], "frame": 0, ...}
    [T18] {"approximation": {"bones_kept_at_truth": 6, ...}, "candidates": [{"index": 0, "reading": "hh=4/0.75/2.25 hs=0/0.0/0.0 ss=0/0.0/0.0 worst={\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.75, \"vertex\": 4}"}], "frame": 12, ...}
    [T18] {"approximation": {"bones_kept_at_truth": 6, ...}, "candidates": [{"index": 0, "reading": "hh=0/0.0/0.0 hs=0/0.0/0.0 ss=0/0.0/0.0 worst=null"}], "frame": 24, ...}

腿裙第 12 帧仍是 4 / 0.75 / 2.25、worst (脚, スカート地, 顶点 4, 0.75)，帧 0 与 24 仍全零，`bones_kept_at_truth` 仍是 6、`rigidly_followed_bones` 仍是 0、`physics_stepped` 仍是 false。

判据 6（一次调用十八个候选的耗时，只进报告，不是判据）。量法：CLI 的 `mmdm.exe python` 一个进程，开空工程、装裙腿样机与它的动作、`set_start_frame(0)`、`set_preview('export')`；先空传一次让派生量（穿透事实、姿态表那一趟世界走动、蒙皮网格）都建好，再用 `time.perf_counter()` 套住**整次 `invoke_operator('try_poses', frame=12, candidates=...)`**（含 Python 侧的 turn-groups 转换、取帧、答案拼装）连跑 30 次，排序取 min / p50 / max。同一进程里另有一组"空候选"的同法读数，它挡住的东西就是"不含一次性派生量与建表"这一条：

    [T18] {"ms": 4.575, "what": "first-call"}                                    # 第一次：含穿透事实、姿态表那一趟走动、蒙皮网格
    [T18] {"at": 0, "eighteen": {"max_ms": 0.139, "min_ms": 0.093, "p50_ms": 0.097}, "what": "round", "zero": {"max_ms": 0.028, "min_ms": 0.025, "p50_ms": 0.026}}
    [T18] {"at": 1, "eighteen": {"max_ms": 0.102, "min_ms": 0.092, "p50_ms": 0.095}, "what": "round", "zero": {"max_ms": 0.033, "min_ms": 0.024, "p50_ms": 0.025}}
    [T18] {"at": 2, "eighteen": {"max_ms": 0.193, "min_ms": 0.092, "p50_ms": 0.094}, "what": "round", "zero": {"max_ms": 0.026, "min_ms": 0.024, "p50_ms": 0.025}}

十八个候选：min 0.092 / p50 0.094-0.097 / max 0.102-0.193 ms；空候选：min 0.024 / p50 0.025 / max 0.033 ms。两者之差除以 18 就是这份样机（8 顶点、2 部位、6 骨）上一个候选的边际成本，约 4 微秒。这份样机小得说明不了票 08 那条 30 ms 门槛，门槛归 bench。

判据 7（快档整档）：

    [INFO] tier=fast jobs=8 pattern=test_*.py elapsed=35.1s perf=0
    counts: cases=700 passed=700 failed=0 errored=0 skipped=0 unknown=0 => green
    [FILE] build/test-results/20261128T174212Z-fast-j8.txt

（700 = 票 05 合并之后的 691 + 这一票新模块的 9 个 case。）

判据 8：这一节。

### 判据落在哪

新模块 `tests/test_173_the_candidates_of_one_call.py`（9 个 case）：只走 `mmdm.exe python <脚本> -- <参数>` 这一条缝，一段脚本读齐全套——十八个候选、其中一个单独传一次、同一组倒过来传一次、三种"空"写法（不给、角度 0 的一条 turn、空的一组）、一次骨名拼错的拒绝。它判五件事，各有一条反证（把这一侧手里的读数改坏，判据必须红并点名）：序号就是列表位置且每条都答三档与归属；单独传的那一个与混在十八个里逐位相同；倒过来之后同一个候选逐位相同；三种空写法答同一个零点、而那个零点就是票 04 的那三个数；十八个候选不是一个读数（角度真的落到了骨上）；拼错的骨名被具名拒绝且名字里有第几个候选与哪根骨。

既有那一条 `tests/test_170`：`refused_candidates` 那一格原来期望拒绝里出现 `--candidates` 这个参数名（那一版是"这个构建只答空候选集"）。这一票之后同一句话的主语换成了骨，所以期望改成 `candidate 0` 与那根骨的名字，反证那一条（"一句点不出是哪一条的失败"）跟着改成断言 `candidate 0`。判据的主语没变（一句点不出是谁的拒绝不算具名拒绝）。

### 每处新注释为什么必须写在那里

- `TrialTurn` / `TrialReach` / `TrialTurnedPose` / `TrialOfCandidates` / `PenetrationIndex` 上的那几段：这一层每个概念都有自己的 docstring，讲的是"为什么是这个形状"（左乘即键语义、M 是并集加子树、只写动过的那几格），代码说不出。
- `TrialReach::open` 里"已被覆盖的 turned 骨跳过"：跳过而不是重复收，是"每根骨只进一次"的全部理由；不写，下一个人会以为漏了一种情况。
- `TrialTurnedPose::parent_world_of`：挂在别的模型上的骨，父世界不在本模型骨架里 —— 为什么"当帧世界乘 local 的逆"就是它，以及为什么这不等于每问一次就要问另一个模型。
- `TrialTurnedPose::apply` 顶部一句与 `forget_the_last_candidate`：一个候选从当帧出发（先还原再写），这是"顺序不影响数"的全部依据。
- `TrialOfCandidates::open` 里两处：顶点集为什么就是反向索引那几段（预算的前提）；"当帧自己的穿透表按调用读一次"（它要当零点被每个候选共享）。
- `name_the_vertex_parts`：为什么"一个顶点是哪几个部位的角"要单独有，而它与"顶点侧部位（第一个引用它的材质）"不是一件事 -- 两者各有一个读者（重摆看前者，归属看后者）。
- `name_the_vertices_of_this_candidate`：为什么不用去重（一根骨只登记一次）。
- `judge` 的两段：未动过的对直接取当帧那一条数为什么不是偷懒；两处重查为什么正好互补、不重不漏。
- `penetration_depth.h` 的 `PenetrationIndex`：一次姿态的索引为什么是一个可共享的东西（切分是资产的、只有包围盒随姿态）。
- `skin_vertices` 两处（`eval/` 与 `cpu_render/`）：为什么"只蒙一部分"与"整份蒙一遍"逐位相同（一个顶点挨不着别人），以及容器长度归调用方。
- `trial_family.cpp` 里三处：角度为 0 与轴长为 0 的 turn 为什么丢掉（恒等，且这是零点逐位不变的实现方式）；"当帧姿态、当帧蒙皮、当帧索引都交给同一次 open"；"空候选答一个候选"。

### 每句新英文串面

- 新拒绝（`try_poses: refusing: ` … `; nothing was done` 之间的那一段）：
  - `candidate ` + 序号 + ` names a bone this model's skeleton does not carry (` + 骨名 + `)`
- `candidates` 参数的说明（改）：`the poses to judge beside the frame, as a list of groups: one group is one candidate and holds its turns, and one turn is a list of a bone name, an axis of three numbers and an angle in radians. A group of no turns and a turn of no angle both ask for the frame as it stands, so leaving this out is the one candidate that is the frame itself. A bone name this model's skeleton does not carry is refused by name: the bones a call names are what says which vertices and which part pairs it has to read again`
- `try_poses` 的摘要（改）：`the trial: one frame of the export preview, judged against itself and against every candidate pose the call names - …（见源码，一整句）`
- 代码里的新英文串面只有拒绝那一条；没有新答案键（票 04 钉死的那张表一个字没动），`MMDM_API_VERSION` 没动。

### 做偏了的地方

1. **"动的骨集合外的骨"这条规则（票面字面）没有照抄，按票 06 之前的裁决做。** M 取并集之后"集合外"是空集，所以这一条的可测版本是"骨名不在这副模型的骨架里 ⇒ 具名拒绝"。没有为"集合外"另造规则。
2. **"重蒙的判据看它的主导权重"没有换成"看它属于哪个部位"。** 一个被两个部位共用、而主导权重落在 M 上的顶点，一定重蒙；它归哪个部位是另一个读者（归属），两者不混。为了"哪些部位要重摆"这一格，另建了一条"顶点 → 它作为角的部位"的反向索引：不建它，第二材质的三角形会拿着旧包围盒被查，那是静默答错。这条索引按调用建一次（只对 M 里的顶点），没有进派生存储的资产格。
3. **重查的范围是"顶点 × 动过的部位"并"动过的顶点 × 部位"，不是票面字面的"受影响的部位对"的最省版本。** 一个候选重摆的部位只有它够到的几个，但查的时候那个部位的每一对（顶点，部位）都要重查——顶点没动、面动了，那一对仍可能变。省掉它的写法会漏掉"面挪到静置顶点身上"这一整类。
4. **一条 turn 只吸收轴与角，不吸收平移。** 票面只给了"轴向三个数 + 角度"。
5. **挂在别的模型上的骨被转时，父世界取"当帧世界 × local 的逆"。** 另一个模型的骨这一趟不动，所以那是它真实的父世界；也因此不用为这件事另立一条具名拒绝（一条不可测的规则）。这份样机上没有这种骨，判据没覆盖它。
6. **答案的 `bones_kept_at_truth` 从"整副骨数"变成"骨数 − |M|"。** 空候选时它还是整副骨数（零点逐位不变）；有候选时 M 里的骨不再"停在真值上"，而 `rigidly_followed_bones` 仍是 0（票 07）。
7. **姿态表那一格一个字节没碰**：候选只读 `the_settled_pose_of_a_frame()` 那一份姿态，写的是自己的缓冲。

### 提交

分支 `try-poses/06-candidates`，基于 main 的 b5cd7fc2；未 merge 回 main、未 push。
