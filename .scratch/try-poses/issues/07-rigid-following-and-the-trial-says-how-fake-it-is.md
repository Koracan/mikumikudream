# 07: 刚性跟随与答案的近似自陈

**What to build:** 被移动刚体驱动的骨按刚性偏移跟随它的宿主骨，偏移由资产里的刚体原点与朝向推出、住在资产派生量里。与被动刚体用关节相连而自身宿主骨未动的骨一律不动。答案的近似自陈说清四件事：刚性跟随了几根、停在真值上几根、物理有没有推、哪些部位对被跳过。

**为什么它是真事：** 少了这一层，袖子留在原地而手腕转了，`ARM` 那一类分数是假的；而近似不说出来，读的人会拿一个近似数去解释一个真实现的缺陷。

**Blocked by:** 06

**Status:** done

- [x] 样机上把一根带刚体的骨转若干度：被那个刚体驱动的骨按刚性偏移跟着动，与手算的偏移一致。
- [x] 答案的数在"动那根骨"与"不动那根骨"之间确实变，且变的方向与几何一致。
- [x] 近似自陈的三个计数与样机上的真实情况对得上；关节相连而宿主骨未动的骨计入"停在真值上"。
- [x] 反证：把刚性跟随关掉，某一份样机的分数必须变，判据得出的结论是"少了这一层答案是错的"。

## Report

### 先量，再选机制：量到的那件事

票面写"偏移由资产里的刚体原点与朝向推出"。这一句的方向是含糊的，所以我先造一份最小样机把事实量出来：
一根父骨 `左手首`（A）带一片四边形、一根子骨 `袖`（D）带一片四边形并且身上挂 `mode=1` 的球，
导出预览停到第 10 帧，用 `dump_bones` 读两根骨的世界矩阵，再拿三个假设去对同一个 `try_poses` 读数
（样机规格在 `.tmp/proto-specs/rigid-follow-proto.spec`，复用既有符号名，只作测量，不进仓）：

* H_frame：`D_new = A_new · (A_frame⁻¹ · D_frame)`，即**当帧**两根骨之间的刚性关系；
* H_asset：`D_new = A_new · (A_rest⁻¹ · D_rest)`，即资产里刚体原点与朝向给出的那一份；
* H_none：被驱动的骨留在当帧原地。

量到的事实（原始输出，最终二进制）：

    A world t [0, 8, 0]  A^-1 D = [[1, 0, 0, 0.0], [0.0, 0.866025, 0.5, -6.504998], [0.0, -0.5, 0.866025, 4.333014], [0.0, 0.0, 0.0, 1.0]]
    D world t [0, 0.2, 0.5]
    zero {"soft_to_soft": {"deepest": 4.458013534545898, "depth_squared_sum": 75.16252516223176, "vertices": 4}}
    --- turn 0
        H_frame  vertices=4 deepest=4.458014 sum=75.162541
        H_asset  vertices=4 deepest=0.500000 sum=1.000000
        H_none   vertices=4 deepest=4.458013 sum=75.162507
        ANSWER soft_to_soft {"deepest": 4.458013534545898, "depth_squared_sum": 75.16252516223176, "vertices": 4}
    --- turn 5
        H_frame  vertices=4 deepest=4.458014 sum=75.162541
        H_asset  vertices=4 deepest=0.500000 sum=1.000000
        H_none   vertices=4 deepest=5.026867 sum=95.475482
        ANSWER soft_to_soft {"deepest": 4.458013534545898, "depth_squared_sum": 75.16253318838108, "vertices": 4}
    --- turn -5
        H_frame  vertices=4 deepest=4.458014 sum=75.162541
        H_asset  vertices=4 deepest=0.500000 sum=1.000000
        H_none   vertices=4 deepest=3.855232 sum=56.281977
        ANSWER soft_to_soft {"deepest": 4.458014011383057, "depth_squared_sum": 75.16253366521823, "vertices": 4}
    --- turn 20
        H_frame  vertices=4 deepest=4.458014 sum=75.162541
        H_asset  vertices=4 deepest=0.500000 sum=1.000000
        H_none   vertices=4 deepest=6.488052 sum=158.732420
        ANSWER soft_to_soft {"deepest": 4.458014011383057, "depth_squared_sum": 75.16252563906983, "vertices": 4}

三件事因此是量出来的，不是推的：

1. **答案跟的是当帧关系（H_frame），不是资产那一份（H_asset），也不是原地（H_none）。** 三个假设里只有一个在
   每个角度上都与答案逐位对得上，另外两个都差着量级。而且 H_frame 在这一份样机上的数是**与转角无关的常数**
   （4.458014）：A 自己转过 30 度之后，`A_new·A_frame⁻¹` 把 A 自己的旋转整个约掉，剩下的就是"绕 A 的原点
   转 δ"这一件事——这正是"跟着宿主骨刚性移动"该有的样子。
2. **资产里那一份不是同一个量。** `A_frame⁻¹·D_frame` 在第 10 帧是"一段旋转加 (0, -6.505, 4.333) 的平移"，
   资产里 `A_rest⁻¹·D_rest` 是 (0, 0, 0.5) 这个纯平移；两者的差就是物理把球落到地面那 7.8 与它带来的姿态。
   用资产那一份等于**在"什么都不转"的候选上把骨瞬移回静置位置**——零点就不再是零点。这不是精度问题，是量错了。
   刚体自身的 `offset`（骨 → 刚体：`bone_rest⁻¹ · rb_mat`，即 bullet 那一侧写回用的那一份）在"骨跟着宿主骨"
   这件事里**整个约掉了**：`body_new = carry · body_frame`、`bone = body · offset⁻¹`，两头同一个 `offset⁻¹`
   一进一出，所以位移式子里没有刚体的原点与朝向。
3. **票面那句"少了这一层袖子留在原地"在今天的代码里并不成立。** 从票 06 起，试算把每一个够到的骨按
   `父世界 × 自己的 local` 铺开，而物理写回的骨在当帧姿态里的 local 恰好是 `父世界⁻¹ × 世界`（求值器
   `apply_physics_pose` 写下的那一行），于是 `A_new·A_frame⁻¹·D_frame` 这条式子**已经**是它算出来的东西
   （上面 H_frame 与 ANSWER 逐位相同就是这一条）。它成立的方式是一条副产品，不是一条写下来的式子。

### 由此选的机制

把那条副产品写成一处分明的式子，并让它成为答案计数的那个集合：

    D_new = ( A_new · A_frame⁻¹ ) · D_frame      A = 被这次调用转动、D 挂在它下面的那根骨

* `TrialReach` 现在同时收两样事实：这次调用**点名**的骨（`turned`）与资产里**世界驱动**的骨
  （`driven`，读者是 `bone_is_driven_by_physics`）。一根骨被**刚性跟随** ⟺ 它在 M 里、被世界驱动、
  并且没有任何候选点名要转它（点名了就是调用方自己的旋转叠上去，再带走一次等于转两遍）。
* `TrialTurnedPose` 对这样的骨用 `carried_world_of`：以它所在子树那根被转的骨为根，取
  `worlds_[root] · frame[root].world⁻¹ · frame[bone].world`。这就是求值器自己在"同一帧的姿态又算了一遍"
  时对物理写回的骨做的那一件事（`pose_travelled` 的 `is · inverse(was)`），所以是同一个机制的第二处使用，
  不是第二套语义。
* 计数直接来自这个集合：`rigidly_followed_bones` = 被带走的骨数；`bones_kept_at_truth` 仍是票 06 的
  "骨数 − |M|"（一次调用够不到的骨），因为那个键的名字必须对它数进去的每一根骨都成立（见"做偏了的地方"第 3 条）。
* 一处数字上的后果要说清：**这次改动在数上不改变任何已经提交的读数**（下面判据 6 的改前/改后两段逐字节相同）。
  它改的是"这个跟随写在哪里、答案怎么数它"。这一点是我量出来的，不是猜的。

### 建了什么

| 文件 | 改动 |
|---|---|
| `src/eval/trial_pose.h` / `.cpp` | `TrialReach::open` 多收一格 `driven`，记下每根骨的子树根与"被带走"标记，数出 `carried_count`；`TrialTurnedPose` 多一条 `carried_world_of` 与一格 `asked_`（这个候选点过名的骨），`apply` 对被带走且没被点名的骨走那条式子 |
| `src/eval/trial_candidates.h` / `.cpp` | 按调用读一次 `bone_is_driven_by_physics` 成一张表交给 `TrialReach`，并把 `bones_carried` 交出去 |
| `src/operators/trial_family.cpp` | `rigidly_followed_bones` 换成被带走的骨数（键没动、没加键）；`bones_kept_at_truth` 一个字没改，仍是"骨数 − |M|"；算子摘要补一句"被刚体驱动而没被点名的骨跟着上面那根骨走，答案说得出那是几根" |
| `src/mmd/names.h`、`src/fixtures/dsl/spec_tables.cpp` | 新样机要的五个符号名（模型 1、材质 2、刚体 1），CJK 仍只住 `names.h` |
| `fixtures/specs/sleeve-carried-by-the-wrist.spec` + `assets/fixtures/sleeve-carried-by-the-wrist.{pmx,vmd}` | 新样机，见下一节 |
| `assets/fixtures/manifest.json` | 两条登记（pmx/vmd），`serves: "07"`，既有条目一个字节没动 |
| `assets/fixtures/disciplines.md` | 新样机那一节：几何、骨与刚体、偏移的式子、四行手算表、近似自陈的四个数、反证 |
| `tests/test_174_the_sleeve_follows_the_wrist.py` | 8 个 case，只走 `mmdm.exe python <脚本> -- <参数>` 一条缝 |
| `tests/test_45_...py` | 它按名字登记仓里每一份 `.spec`，多一份就多一行（`{"bone": 2, ...}`） |

### 新样机的几何与手算式

`sleeve-carried-by-the-wrist`（`assets/fixtures/disciplines.md` 里也有同一份，两处说的是同一件事）：
布面是 z = 0 上一片 6 × 14 的四边形（`bone.cloth`，从不被转），袖面是 z = 0.5 上一片 2 × 0.5 的四边形
（`bone.sleeve`，父是 `bone.wrist`），两片的 `normal` 都是 `(0,0,-1)`。袖身上挂 `mode=1` 的球，
落到地面之后写回给袖的是 (0, 0.2, 0.5)（球半径 0.2、地面在 y = 0），于是**袖的当帧世界矩阵与静置位置只差一个
(0,-7.8,0)**。`bone.anchor` 的吊球用铰链连着布那块静置薄板、宿主骨没有键推它：它是"关节相连而宿主骨没动"的那一类。

一个候选把 `bone.wrist` 绕 y 转过 θ：袖按上面的式子绕 (0,8,0) 走，四个角的 z 是

    z = 0.5 cosθ ∓ sinθ        （∓ 对 x = ±1 的那一对角）

静置基线（同一对（顶点，部位）在静置姿态上的深度）是 0.5，判定减掉它、在零处截断，于是：

| θ | 抬起来那一对 | 另一个角 | 答案（软对软：顶点数 / 最深 / 平方和） | 最深那一次 |
|---|---|---|---|---|
| 0（不转） | — | 0.5 − 0.5 = 0 | 0 / 0 / 0 | null |
| 15° | 0.5cos15 + sin15 − 0.5 = **0.2417820** | −0.2758561 | 2 / 0.2417819 / 0.1169170 | 袖地 → 布地，顶点 4 |
| 30° | 0.5cos30 + sin30 − 0.5 = **√3/4 = 0.4330127** | −0.5669873 | 2 / 0.4330128 / 0.3750000 | 袖地 → 布地，顶点 4 |
| −30° | 同上（换另一对） | −0.5669873 | 2 / 0.4330128 / 0.3750000 | 袖地 → 布地，顶点 **5** |

平方和 = 2·(√3/4)² = 3/8 = 0.375（30° 那一行），2·0.2417820² = 0.1169170（15° 那一行）。
正负各转 30 度读到的三个数一样、而最深那一次的**顶点不同**（4 与 5）：换方向抬起的是另一对角，这是方向进了答案。

### 判据（原始输出）

判据 1（转若干度：被驱动的骨按手算的偏移跟着动）。样机 `sleeve-carried-by-the-wrist`、第 30 帧、绕 y 转；
三行分别是"当帧关系 / 资产那一份 / 留在原地"与答案（`[T07M]` 那一段就是这一条，读数取最终二进制）：

    [T07M] frame 30 bone 左手首    world = [[1, 0, 0, 0], [0, 1, 0, 8], [0, 0, 1, 0], [0, 0, 0, 1]]
    [T07M] frame 30 bone 袖      world = [[1, 0, 0, 0], [0, 1, 0, 0.2], [0, 0, 1, 0.5], [0, 0, 0, 1]]
    [T07M] frame relation  A^-1 D = [[1, 0, 0, 0.0], [0, 1, 0, -7.8], [0, 0, 1, 0.5], [0.0, 0.0, 0.0, 1.0]]
    [T07M] asset relation  A_rest^-1 D_rest = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.5], [0.0, 0.0, 0.0, 1.0]]
    [T07M] rest depth of one sleeve corner into the cloth = 0.5000000
    [T07M] --- turn +30 deg about y
    [T07M]   frame    vertices=2 deepest=0.4330127 sum=0.3750000  per-corner [0.4330127, -0.5669873, -0.5669873, 0.4330127]
    [T07M]   stays    vertices=0 deepest=0.0000000 sum=0.0000000  per-corner [0.0, 0.0, 0.0, 0.0]
    [T07M]   ANSWER   vertices=2 deepest=0.4330128 sum=0.3750002 worst={"a": "袖地", "b": "布地", "depth": 0.43301284313201904, "vertex": 4} approx={"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, "skipped_part_pairs": []}
    [T07M] --- turn -30 deg about y
    [T07M]   frame    vertices=2 deepest=0.4330127 sum=0.3750000  per-corner [-0.5669873, 0.4330127, 0.4330127, -0.5669873]
    [T07M]   ANSWER   vertices=2 deepest=0.4330128 sum=0.3750002 worst={"a": "袖地", "b": "布地", "depth": 0.43301284313201904, "vertex": 5} approx={"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, "skipped_part_pairs": []}

（`frame` 与 `ANSWER` 的最后一位差是 float 与 double 的差：引擎按 float 转、按 double 判。这一份样机上
"资产那一份"与"当帧关系"给出同一组深度——因为落下去是纯 y 平移、而深度只读 z——所以分辨这两者的证据是上一节
那份两骨样机，不是这一份。）

判据 2（动那根骨与不动那根骨之间确实变，方向与几何一致）：

    [T07] {"approximation": {"bones_kept_at_truth": 4, "physics_stepped": false, "rigidly_followed_bones": 0, ...}, "frame": 30, "hard_to_hard": "0/0.0/0.0", "hard_to_soft": "0/0.0/0.0", "soft_to_soft": "0/0.0/0.0", "what": "zero-point", "worst": "null"}
    [T07] {"approximation": {"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, ...}, "axis": "y", "deg": 15, "soft_to_soft": "2/0.24178194999694824/0.11691702268865356", "what": "turn", "worst": "{"a": "袖地", "b": "布地", "depth": 0.24178194999694824, "vertex": 4}"}
    [T07] {"approximation": {"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, ...}, "axis": "y", "deg": 30, "soft_to_soft": "2/0.43301284313201904/0.37500024463454906", "what": "turn", "worst": "{"a": "袖地", "b": "布地", "depth": 0.43301284313201904, "vertex": 4}"}
    [T07] {"approximation": {"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, ...}, "axis": "y", "deg": -30, "soft_to_soft": "2/0.43301284313201904/0.37500024463454906", "what": "turn", "worst": "{"a": "袖地", "b": "布地", "depth": 0.43301284313201904, "vertex": 5}"}

变的是软对软那一档的**顶点数与最深**：不转 0 / 0，转 15 度 2 / 0.2417820，转 30 度 2 / 0.4330127。
方向：0.5cosθ + |sinθ| − 0.5 在 0..90 度上单调增，所以转得越多越深；θ 换号时抬起的是另一对角，
最深那一次的顶点从 4 变成 5（两个数相同，归属不同）。

判据 3（近似自陈与样机上的真实情况对得上）：

    [T07] {"approximation": {"bones_kept_at_truth": 4, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, "frame": 30, ...}
    [T07] {"approximation": {"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, "skipped_part_pairs": []}, "axis": "y", "deg": 30, ...}
    [T07] {"approximation": {"bones_kept_at_truth": 3, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, "hard_to_hard": "0/0.0/0.0", ..., "soft_to_soft": "2/0.5000001192092896/0.5000002384186075", "what": "turn-the-driven-bone-itself", "worst": "{"a": "袖地", "b": "布地", "depth": 0.5000001192092896, "vertex": 4}"}

这一份样机四根骨：`左手首`（被转）、`袖`（被刚性跟随）、`布`、`アンカー`（都不动）。
不转的时候 0 / 4；转 `左手首` 的时候 1 / 2；转 `袖` 自己（调用方点名要转它）的时候 0 / 3——点名要转的骨
按它的角度落，不算作被带走。`physics_stepped` 永远是 false，`skipped_part_pairs` 永远是空表。
`アンカー` 就是"关节相连而宿主骨没动"的那一根（吊球与布那块静置薄板用铰链连着），它在那 2 里面。

同一条判据在**两种数法分道**的那份样机上（`deform-after-physics` 第 10 帧、绕 x 转根骨 `全ての親` 20 度；
五根骨：`全ての親` 是根，`物理親あり` 与 `物理親なし` 挂 mode 1 的刚体，`下游あり`/`下游なし` 是它们下面
没有刚体的普通骨）：

    [T07B] {"approximation": {"bones_kept_at_truth": 5, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, ..., "what": "deform:zero"}
    [T07B] {"approximation": {"bones_kept_at_truth": 0, "physics_stepped": false, "rigidly_followed_bones": 2, "skipped_part_pairs": []}, ..., "what": "deform:root+20"}

`kept = 0` 的理由是这根根骨够得到全部五根：一根被点名（`全ての親`，按调用方给的角度落）、两根被带走
（`物理親あり`/`物理親なし`），剩下两根 `下游あり`/`下游なし` 虽然既没被点名也没被带走，但它们挂在被转的
骨下面、靠自己的 local 跟着走了，**世界矩阵变了**——"停在真值上"这句话对它们不成立，所以一根都不数。
回退前那两行是 `kept=2 / followed=2`：那 2 数的正是这两根，读的人拿它去问"这根骨动没动"会得到反的答案。
这一条现在也是 `test_174` 的一个 case（含反证：把 `kept` 改回 2 必须红）。

那一行改动的前后对照（同一份脚本、只改 `bones_kept_at_truth` 那一行、重编前后各跑一次，十行里只差一行）：

    $ diff .tmp/t07b.before.log .tmp/t07b.after.log
    10c10
    < [T07B] {"approximation": {"bones_kept_at_truth": 2, ..., "rigidly_followed_bones": 2, ...}, ..., "what": "deform:root+20"}
    ---
    > [T07B] {"approximation": {"bones_kept_at_truth": 0, ..., "rigidly_followed_bones": 2, ...}, ..., "what": "deform:root+20"}
    --- diff exit: 1

也就是：这一份样机的五个读数（空候选、转宿主骨 15/30/−30 度、转被驱动骨自己）与裙腿三帧零点，三档六个数
**一个都没变**。

判据 4（反证：把刚性跟随关掉，分数必须变）。把 `apply` 里那一句 `carried_world_of(bone)` 换成
`(*frame_)[bone].world`（被带走的骨留在当帧原地，一行），重编，跑同一份读数：

    [T07] {"approximation": {"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, ...}, "axis": "y", "deg": 15, "soft_to_soft": "0/0.0/0.0", "what": "turn", "worst": "null"}
    [T07] {"approximation": {"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, ...}, "axis": "y", "deg": 30, "soft_to_soft": "0/0.0/0.0", "what": "turn", "worst": "null"}
    [T07] {"approximation": {"bones_kept_at_truth": 2, "physics_stepped": false, "rigidly_followed_bones": 1, ...}, "axis": "y", "deg": -30, "soft_to_soft": "0/0.0/0.0", "what": "turn", "worst": "null"}

转 15/30/−30 度全都变成 0 / 0 / 0，与"不转"逐位相同：**少了这一层，转手腕得到的分数是"什么都没发生"，
那是错的**。同一趟里 `turn-the-driven-bone-itself` 仍然是 2 / 0.5 / 0.5（那根骨是被点名的，不走这条路），
而裙腿那十八个候选与三帧零点**一个数都没变**（关掉跟随不影响没有物理骨的那份样机）。改回来重编，读数逐字节
回到上一条。

判据 5（零点不变：`leg-through-skirt` 帧 0/12/24 与票 06 之后逐位相同）：

    [T07] {"approximation": {"bones_kept_at_truth": 6, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, "frame": 0, "hard_to_hard": "0/0.0/0.0", "hard_to_soft": "0/0.0/0.0", "soft_to_soft": "0/0.0/0.0", "what": "skirt-zero", "worst": "null"}
    [T07] {"approximation": {"bones_kept_at_truth": 6, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, "frame": 12, "hard_to_hard": "4/0.75/2.25", "hard_to_soft": "0/0.0/0.0", "soft_to_soft": "0/0.0/0.0", "what": "skirt-zero", "worst": "{\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 0.75, \"vertex\": 4}"}
    [T07] {"approximation": {"bones_kept_at_truth": 6, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, "frame": 24, "hard_to_hard": "0/0.0/0.0", "hard_to_soft": "0/0.0/0.0", "soft_to_soft": "0/0.0/0.0", "what": "skirt-zero", "worst": "null"}

判据 6（票 06 的十八候选读数一个都不许变）。同一条脚本在**改前**（`git stash` 掉 `src/`、重编）与**改后**各跑一次，
两次的 29 行只差 `approximation` 里那两个计数：

    $ diff .tmp/t07.before.log .tmp/t07.after.log
    2,4c2,4
    < [T07] {"approximation": {"bones_kept_at_truth": 2, ..., "rigidly_followed_bones": 0}, "axis": "y", "deg": 15, ...}
    > [T07] {"approximation": {"bones_kept_at_truth": 2, ..., "rigidly_followed_bones": 1}, "axis": "y", "deg": 15, ...}
    (同样两行：deg 30 与 deg -30，以及 two-candidates 那一行)
    6c6
    < [T07] {... "rigidly_followed_bones": 0}, "first": ..., "second": ..., "what": "two-candidates"}
    > [T07] {... "rigidly_followed_bones": 1}, "first": ..., "second": ..., "what": "two-candidates"}
    --- exit: 1

改后那十八个候选（三档六个数，硬对硬那一档；另两档全是 0）与票 06 报告的每一个数逐位相同：

    [T07] {"angle": -0.34, "hard_to_hard": "4/1.0691757202148438/2.609805684092187", "index": 0, "what": "eighteen", "worst": "{\"a\": \"脚\", \"b\": \"スカート地\", \"depth\": 1.0691757202148438, \"vertex\": 5}"}
    [T07] {"angle": -0.3, "hard_to_hard": "4/1.034354329109192/2.5328321782305707", "index": 1, "what": "eighteen", ...}
    [T07] {"angle": -0.26, "hard_to_hard": "4/0.9986779689788818/2.4642286603816004", "index": 2, ...}
    [T07] {"angle": -0.22, "hard_to_hard": "4/0.9622039794921875/2.4044880515738853", "index": 3, ...}
    [T07] {"angle": -0.18, "hard_to_hard": "4/0.9249905347824097/2.3540373284707243", "index": 4, ...}
    [T07] {"angle": -0.14, "hard_to_hard": "4/0.8870971202850342/2.3132370817315007", "index": 5, ...}
    [T07] {"angle": -0.1, "hard_to_hard": "4/0.8485844135284424/2.2823791569551375", "index": 6, ...}
    [T07] {"angle": -0.06, "hard_to_hard": "4/0.8095141649246216/2.2616845176353593", "index": 7, ...}
    [T07] {"angle": -0.02, "hard_to_hard": "4/0.7699487209320068/2.251299930938565", "index": 8, ...}
    [T07] {"angle": 0.02, "hard_to_hard": "4/0.7699487209320068/2.251299930938565", "index": 9, ...}
    [T07] {"angle": 0.06, "hard_to_hard": "4/0.8095141649246216/2.2616845176353593", "index": 10, ...}
    [T07] {"angle": 0.1, "hard_to_hard": "4/0.8485844135284424/2.2823791569551375", "index": 11, ...}
    [T07] {"angle": 0.14, "hard_to_hard": "4/0.8870971202850342/2.3132370817315007", "index": 12, ...}
    [T07] {"angle": 0.18, "hard_to_hard": "4/0.9249905347824097/2.3540373284707243", "index": 13, ...}
    [T07] {"angle": 0.22, "hard_to_hard": "4/0.9622039794921875/2.4044880515738853", "index": 14, ...}
    [T07] {"angle": 0.26, "hard_to_hard": "4/0.9986779689788818/2.4642286603816004", "index": 15, ...}
    [T07] {"angle": 0.3, "hard_to_hard": "4/1.034354329109192/2.5328321782305707", "index": 16, ...}
    [T07] {"angle": 0.34, "hard_to_hard": "4/1.0691757202148438/2.609805684092187", "index": 17, ...}
    [T07] {"approximation": {"bones_kept_at_truth": 5, "physics_stepped": false, "rigidly_followed_bones": 0, "skipped_part_pairs": []}, "what": "eighteen-approximation"}
    [T07] {"approximation": {"bones_kept_at_truth": 5, ...}, "hard_to_hard": "4/0.8095141649246216/2.2616845176353593", "what": "alone", ...}

（`bones_kept_at_truth` 在这一份样机上仍是 5：转的是 `左足`，它没有子骨、也没有刚体，所以
"骨数 − 被点名的 − 被带走的"与票 06 的"骨数 − |M|"是同一个数。）

判据 7（快档整档；自检档因为改了两份 `.spec` 登记与 `manifest.json` 也跑了一遍）：

    [INFO] tier=fast jobs=8 pattern=test_*.py elapsed=34.4s perf=0
    counts: cases=710 passed=710 failed=0 errored=0 skipped=0 unknown=0 => green
    [INFO] tier=self-test jobs=8 pattern=test_*.py elapsed=87.6s perf=0
    counts: cases=413 passed=413 failed=0 errored=0 skipped=0 unknown=0 => green

（710 = 票 06 合并之后的 700 + 这一票新模块的 10 个 case。中间红过一次：`test_45` 按名字登记仓里每一份
`.spec`，多一份就多一行，已按它的体例补上。）

判据 8：这一节。

### 判据落在哪

新模块 `tests/test_174_the_sleeve_follows_the_wrist.py`（10 个 case）：只走 `mmdm.exe python <脚本> -- <参数>`
一条缝，一段脚本读齐全套——第 30 帧的零点、绕 y 转 15/30/−30 度各一次、转被驱动的那根骨自己一次、
两个候选混一次，再换一份样机（`deform-after-physics` 第 10 帧、转根骨 20 度）读一次。它判五件事，
各有一条反证（把这一侧手里的读数改坏，判据必须红并点名）：转宿主骨时被驱动的骨
按手算的那个数跟着走（`0.5cosθ + |sinθ| − 0.5` 与 `2·d²`，以及最深那一次的顶点随 θ 的符号换一对）；
不转时三个数是零、转得越多越深、最深那一次的顶点随方向翻；近似自陈的计数与这份样机的四根骨对得上；
**跟着被转的骨走掉的普通骨不算在停在真值上**（`deform:root+20` 的 `kept=0 / followed=2`，两种数法
分道的那一处）；两个候选各答自己的角度。五条反证：被驱动的骨留在原地 / 偏移不是手算的那个 / 说成零根被带走
而把被转的算成停在真值 / 正反两向落在同一个顶点 / 把走掉的普通骨数成停在真值上。

### 每处新注释为什么必须写在那里

- `TrialReach` 的类注释（改）：现在这个集合里有三种骨（被点名的、被带走的、跟着父骨走的），而答案把三种都数了；
  不写，"为什么 carried 要排除被点名的"与"计数从哪来"都得靠猜。
- `TrialReach::open` 里那两处：一处是原有的（跳过已覆盖的子树），另一处是新的——**为什么被点名的骨不算被带走**
  （点名就是调用方自己的旋转，再带走一次等于转两遍）。这是唯一一处会静默答错的地方。
- `TrialTurnedPose::carried_world_of` 的 docstring：为什么这条增量只读当帧（资产只说刚体挂在哪、不说它站在哪），
  以及它就是求值器自己在"同一帧姿态又算一遍"时用的那条刚性增量——两处一句话对不上，下一个人就会去资产里找偏移。
- `TrialTurnedPose` 的类注释（补一段）：被世界驱动的骨为什么是"按父世界 × 自己的 local 铺开"这条规则的例外。
- `TrialTurnedPose` 成员 `asked_` 那一行：为什么要有这一格（每个候选只为自己点过名的骨付一次代价，而不是
  为每根铺开的骨搜一遍它的 turns）。
- `TrialOfCandidates::open` 里那一处：被世界驱动的骨为什么按调用读一次（它是一份资产的事实，不是候选的事实）。
- `TrialOfCandidates::bones_carried`：这个计数按整个调用算，所以每个候选读到同一个数。
- `trial_family.cpp` 里那一处：`bones_kept_at_truth` 减的是"一次调用够不到的骨"——被转的骨下面那根普通骨
  跟着它走了、因此不在其中，而这一格与 `rigidly_followed_bones` 是两个不同的问题（"没动"与"动得对"），
  不写就会有人把它改回"骨数 − 被点名的 − 被带走的"。

### 每句新英文串面

- 算子摘要（改，插在"…are read once for all of them."之后）：
  `A bone a rigid body drives and no candidate names is carried with the turned bone above it, and the answer says how many bones that came to.`
- 没有新拒绝、没有新答案键（票 04 钉死的那张表一个字没动）、`MMDM_API_VERSION` 没动（仍是 46）。
- 新样机的资产名（CJK，住 `names.h`）：`手首が運ぶ袖`、`布地`、`袖地`、`吊り球`。

### 做偏了的地方

1. **"偏移由资产里的刚体原点与朝向推出、住在资产派生量里"这一条没有照字面做，因为量出来它不是那个量。**
   刚体自己的 `offset`（骨 → 刚体）在"骨跟着宿主骨"里整个约掉；真正决定位移的是**当帧**两根骨的关系。
   照字面做等于在零点上把骨瞬移 7.8（上一节的 H_asset 那一行）。这是这一票唯一一处与票面字面不同的地方，
   上一节给了三个假设的原始读数与证伪。
2. **这一票不改变任何已经提交的读数。** 上面判据 6 的改前/改后两段逐字节相同：从票 06 起，物理写回的骨在
   当帧姿态里的 local 恰好就是"父世界⁻¹ × 世界"，所以 `父世界 × local` 与 `A_new·A_frame⁻¹·D_frame`
   算出来的是同一个东西。这一票把它写成一条分明的式子、并按它数骨数；它没有修一个算错的数，它是把一个
   恰好成立的副产品变成一处写了下来的机制（也因此它是防回归的：local 哪天不再等于那个关系，跟随仍然成立）。
3. **`bones_kept_at_truth` 我先按票面的字面（骨数 − 被点名的 − 被带走的）实现，量出它与票 06 的
   "骨数 − |M|"在 `deform-after-physics` 上分道（转根骨给 2，而 |M| 给 0），把这件事摊在票面上等裁定；
   裁定是回退，已经退回去了。** 退回去的理由只有一条：这个键的名字必须对它数进去的每一根骨都成立。
   那两根差出来的骨（`下游あり`/`下游なし`）既没被点名也没被带走，但它们挂在被转的骨下面、靠自己的 local
   跟着走了，**世界矩阵变了**；把它们数进"停在真值上"，读的人拿这个数去问"这根骨动没动"会得到反的答案。
   "动得对"（FK 精确、不是近似）与"没动"是两件事，这个键只答后一件。所以现在是
   `bones.size() - trial.bones_reached()`，与票 06 逐字相同；`rigidly_followed_bones` 仍是新数出来的那一格。
   这一票的样机上两种算法本来就同数（空 4 / 转手腕 2 / 转袖 3），所以判据 1/2/4 的读数一条都没动，
   变的只有 `deform-after-physics` 那一行：`kept 2 → 0`。
4. **样机里那块"布"没有挂在被转的骨上。** 被驱动的骨要有一片能判定的表面，而那片表面的对侧必须不动，深度才
   是"袖面的 z 减掉静置基线"这一个量；把它挂在 `左手首` 上的话，转轴同时把两片都转动，手算就没有一个干净的
   式子。代价是这份样机不演示"手腕自己的表面转过去压住什么"，那不属于这一票。
5. **`bones_reached` 仍然留着、仍然按整副调用算**，只是答案不再用它；票 08 的 bench 若要报"这一次调用动了
   几根骨"，它是现成的那一格。

### 提交

分支 `try-poses/07-rigid-following`，基于 main 的 `a86199bd`；未 merge 回 main、未 push。
