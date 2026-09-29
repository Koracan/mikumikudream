# 31: 折叠的正确性边界 —— 模型自带的 IK 把影响链**之外的骨**转起来时，纯 FK 产物复现不出源姿态

**What to build:** 把「整段折叠成纯 FK」的**前置条件**变成**点名说出来的拒绝**（或按结论把折叠范围放宽），
不许让它以"自检数字"的形式留成一条难懂的失败。

**Status:** resolved（实施者 2026-09-29；见文末 Answer）

**Blocked by:** None

**发现于**：票 25。**以前不可达**（真资产在 collapse 的基线那一步就被拒），票 25 让真采集
（`那份第三方动作见证`）能整段进塌陷之后，这一条第一次露出来。

## 现象（原始证据）

用**腿链**（`--chain 左足,左ひざ --end 左足首`）在 那份第三方模型见证（（数量按政策移除））+ `（已移除的本机第三方见证现场）` 上跑 collapse：

```
collapse 的**自检**拒绝：max_position_error = 0.875 MMD 单位 / rotation 0.574 rad
全部落在：左足首 / 左つま先 / 左足首D / 左足先EX
```

臂链（`左腕,左ひじ / end 左手首`）没有这条 —— **那份第三方模型见证 没有手臂 IK**。

## 机理（票 25 给出的解释，判据本身没放宽）

那份第三方模型见证 自带的 `左つま先ＩＫ` 会旋转**我们这条链之外**的骨；而整段折叠只写我们链上的**链节骨**，
于是消费者重放纯 FK 产物时**复现不出源姿态**。

⇒ **折叠正确性的前提是**：「与影响集相交的**模型自带 IK** 的关节集 ⊆ 我们的链节集」。

## 要做的事

- [x] 先**说清**：把这条前提写成代码里的**可判定条件**（哪些骨会被模型自带 IK 转到、是否 ⊆ 链节集），
      并在不满足时给出**点名的拒绝**：哪几个 IK 骨、各自转到哪些链外的骨、为什么折叠复现不出源姿态、
      以及**用户能怎么办**（换链 / 把那些骨并进链 / 明确接受差异）。
      **现在只有一个数字（0.875 / 0.574）**，那不足以让人知道该怎么做 —— 这是本票的核心。
- [x] 然后**裁决级的选择**（两条都做，或选一条并说明）—— **选了 (a)**；**(b) 没做**（体积/等价论证见 Answer 的「等裁决」，请 tech lead 裁）：
      (a) **点名拒绝**（保守、诚实；推荐作为最低要求）；
      (b) **放宽折叠范围**（把那些 IK 的链节并进折叠、或对它们做同样的接管处理）——
          这会让产物体积变大，且要重新论证"纯 FK 等价"，属于产品决定，**先报我**再动手。
- [x] **不许**把判据放宽（折叠的自检阈值、collapse 的基线检查都不许动）。
- [x] **反证**：把 (a) 的条件判定去掉 ⇒ 那条用例必须红；把 (b)（若做了）的范围改回窄的 ⇒ 也必须红。
      先红 → 还原 → 绿，三次原始输出。⚠️ 源码级反证记得 `touch` 再重建。
- [x] 真资产那条腿链路径要能从命令行走到（像票 25 那样给命令与 rc）；`那份第三方动作见证` / 那份第三方模型见证 走 `tests/ground_truth.py` 定位。
- [x] 不许弄红：全量（带 Qt）`Ran ≥816 + 你新增` / `OK` / `[SKIP-CENSUS] 0 条`；
      `test_25_interleaved_tracks.py`、`test_08b_*`、`test_10_whole_motion_fold.py`、`test_23_vmd_key_order.py` 全绿。

## 边界

- **拥有**：`src/eval/collapse_operator.cpp`、`src/eval/internal_ik.*`（若判定条件要用它的图）、
  `tests/**`（优先新建）、`.scratch/gui-motion-editing/issues/31-*.md`。
- **不许碰**：`src/io/**`（票 23/25 刚交付）、`src/cli/**`、`src/operators/**`、`src/bake/**`、
  `src/physics/**`、`src/report/**`、`src/gui/**`、`src/core/scene.h`、
  `src/eval/` 里上面没列的文件、`cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、`scripts/**`、
  `assets/**`（**一个字节都不许改**）、`profiles/**`、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`、
  `tests/run_all.py`、`tests/test_run_all_stale_guard.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、
  `THIRD_PARTY_NOTICES`、`licenses/**`、别人的票面。

## 为什么不能烂在票 25 里

票 25 的交付是"交错轨道能逐字节往返"，它把这条**顺手**抓出来了 —— 但它**不是**票 25 的主题，
而且它是 **`collapse`（ADR-0004/0010 那条主线功能）的正确性边界**：用户拿真实模型 + 真实动作
做整段折叠时会撞上它，而现在的反馈只有一个数字。这类边界要么被**说清楚**，要么被**修掉**，
不能以"自检失败"的形式留在那里。

## Answer（实施者 2026-09-29；分支 `impl/t31-fold-boundary`，基线 master = `e6f8817`）

### 一句话交付

把「折叠正确性的前提」写成**可判定的条件**，不满足就给出**点名的拒绝**：
**谁**（哪个模型自带 IK 骨）、**转到谁**（链外的骨名 + 被拖下水的骨名）、**为什么**纯 FK 复现不出、
**能怎么办**（把那些骨并进链 / 换链；并说明为什么没有「明确接受差异」这个开关）。
**选的是 (a) 点名拒绝**；(b) 放宽折叠范围**没做**（产品决定，见下面「等裁决」）。

### 怎么判、判据来自哪份数据（票面第 1 条要求的「可判定条件」）

判据一句话：**与影响集相交的模型自带 IK 的关节集 ⊆ 我们的链节集。**

| 量 | 来自哪份数据 | 怎么算 |
|---|---|---|
| 模型自带 IK 的**关节集** `joints(b)` | PMX 的 IK 定义（`ik.target` / `ik.joint_limits` / `ik.enabled`），经 `io/pmx_reader` 读进 `core/scene.h` 的 `BoneIk` | `joints(b)={ik.joint_limits[k].bone}` —— 这才是求值器 `solve_link` **真正旋转**的骨（`skeleton_evaluator.cpp` 的 `chain.links`），**不是**它自己的 target |
| 我们的**影响集** `affected` | 约束图（`--bindings` 那份 `.ikgraph`） | `ik_constraint_affected_bones(skeleton, graph.constraints)` = 链节的子树（**唯一**实现，票 08 就在用） |
| **相交** | 上面两份 | `ik.target ∈ affected` 或 `∃ j ∈ joints(b): j ∈ affected` —— 与 collapse 自己的 `conflicting_ik`（决定「谁要整段让位」）**同一个判定**，不是第二份判据 |
| **真的相交** | VMD 表示枠的 IK 开关，经 `motion_sampler.h` 的 `SampledMotion::ik_enabled`（没有记录的骨默认 1 = 开） | `b` 至少在一帧 `[0..max_frame]` 上开着；整段关着的 IK 一个骨都没转过 ⇒ **豁免**（不豁免会把本来能逐帧复现的产物弄红） |
| **链节集** | 同一份约束图 | `⋃ constraints[*].links[*].bone` |

拒绝发生在**解算 / 写盘之前**：rc=1、不留产物、也不再走到自检那一步（所以用户拿到的是话，不是数字）。

### 点名的拒绝长什么样（真资产，原始输出）

命令（`那份第三方动作见证` / 那份第三方模型见证 都按票 01 的契约经 `tests/ground_truth.py` 定位；这里给的是它解析出的路径）：

```
build/mmdm.exe fk_to_ik  --model （已移除的本机第三方见证现场） --motion （已移除的本机第三方见证现场） \
    --chain 左足,左ひざ --end 左足首 --bindings narrow.ikgraph        # rc=0
build/mmdm.exe ik_takeover --model （已移除的本机第三方见证现场） --motion （已移除的本机第三方见证现场） \
    --bindings narrow.ikgraph --frames all                            # rc=0
build/mmdm.exe collapse --model （已移除的本机第三方见证现场） --motion （已移除的本机第三方见证现场） \
    --output narrow.vmd --bindings narrow.ikgraph                     # rc=1（本票之后）
```

拒绝文本（stdout 一行 `[FAIL]`，另有一行 `[WARN] collapse.fold_boundary.ik` 给机器读；这里节选）：

```
[FAIL] collapse.fold_boundary: the model's own IK drives bones OUTSIDE the chain this graph folds, so a PURE FK
product cannot reproduce the source pose. 1 IK bone(s) intersect the chain but rotate bones the fold never writes:
'左つま先ＩＫ' (index 8) rotates outside the chain ['左足首' (index 98)] and drags ['左足首' (index 98),
'左つま先' (index 99),'左足首D' (index 248),'左足先EX' (index 249)] which no key can carry. WHY: collapse folds
the model's own IK away by switching it OFF over the whole motion [0..518] and writing each chain link's anim
rotation, but keys are written ONLY for the chain links ['左足' (index 96),'左ひざ' (index 97)] -- the rotation
those IK bones applied to the bones named above lands in NO key a pure FK consumer can read, so a consumer
replaying this file drifts exactly there (that is the deviation the self check used to report as bare numbers).
WHAT TO DO: (1) fold those bones too -- add every bone in the rotates-outside-the-chain list to --chain (root to
tip), move --end to a descendant of the last link, re-run fk_to_ik so the graph matches the model, then collapse
again; (2) pick a chain the model's own IK does not drive outside of (the arm chain of a model with no arm IK is
the common case); (3) there is deliberately NO 'accept the difference' switch: a product that cannot reproduce
the source pose is not handed out, and the self check would refuse it anyway (its tolerance is not a knob).
[WARN] collapse.fold_boundary.ik: bone='左つま先ＩＫ' (index 8) target='左つま先' (index 99)
rotates_outside_the_chain=['左足首' (index 98)] cannot_reproduce=['左足首' (index 98),'左つま先' (index 99),
'左足首D' (index 248),'左足先EX' (index 249)] -- the fold switches this IK off over the whole motion but
writes keys only for the chain links
```

判「被拖下水的骨」= 链外关节的**骨架子树**（唯一实现 `ik_constraint_affected_bones`）**+ 付与闭包**
（付与子不在骨架子树上，但没有开关、消费者也会跟着漂：那份第三方模型见证 的 `左足首D` `append_parent=左足首(98)`、
它的子树 `左足先EX`）。所以点到的四个名字与票 25 实测的漂移面**逐字相同**：
`左足首` / `左つま先` / `左足首D` / `左足先EX`。

### 「别把好的也一起拒了」（同一份资产上的对照）

| 跑法（同 `那份第三方模型见证` + `那份第三方动作见证`，各 `--frames all`） | rc | 产物 | 自检 max pos / max rot |
|---|---|---|---|
| 腿链 `左足,左ひざ / end 左足首`（前提不满足） | **1** | 无（`.partial` 也删了） | —— 变成点名的话 |
| **臂链** `左腕,左ひじ / end 左手首`（那份第三方模型见证 没有手臂 IK） | （数字按政策移除） | （体积数字按政策移除） | （数字按政策移除）.（数字按政策移除） |
| **并进链** `左足,左ひざ,左足首 / end 左つま先`（「能怎么办」第 1 条） | 0 | （体积数字按政策移除）字节 | （数字按政策移除）/（数字按政策移除） |

臂链那一格与票 25 在**改动前**量到的数字**逐位相同**（（体积数字按政策移除）字节 /（数字按政策移除）/（数字按政策移除））⇒ 这条判定对
「本来就没问题」的路径**没有**副作用。第三格证明「把 `左足首` 并进链」不是安慰话：同一份模型+动作，
只改 `--chain/--end` 就能整段折叠且自检过。

### 精确性（「真的相交」那条豁免，也有正反两面）

| 样机（`single-leg-ik.pmx`，链 `hip` —— IK 的关节 `knee` 在链外） | 动作里的 IK 状态 | rc | 结果 |
|---|---|---|---|
| `single-leg-ik.vmd` | 有帧开着 | 1 | 点名 `左足ＩＫ` 旋转 `左ひざ` |
| `ik-toggle-off-nocam.vmd` | **整段关着** | **0** | `collapse.fold_boundary.skip` 如实说出来；自检 0 / 0 |
| `single-leg-ik.vmd`，**不带接管**的图 | —— | 0 | `collapse.takeover: frames=0`，产物逐字节 = 源文件 |

### 反证（三次原始输出；票面第 4 条）

**① 把条件判定去掉**（`if (!violations.empty())` → `if (false && ...)`，`touch` + 重建）：

* **红**：`tests/test_31_fold_boundary.py` 3 条红（`Ran 9 tests ... FAILED (failures=3)`）：
  `test_a_live_model_ik_whose_joint_is_outside_the_chain_is_refused_by_name`、
  `test_the_refusal_is_not_the_self_check_numbers`、
  `test_the_narrow_leg_chain_is_refused_by_name_on_the_witness`。
  输出**退回今天的状态**：`[FAIL] collapse.selfcheck_failed: ... up to （数字按政策移除） MMD units / （数字按政策移除） rad`
  （样机上两个误差数，均按政策移除），只在**数字**上。
* **还原**（改回 + `touch` + 重建）：`Ran 9 tests / OK`。
* **绿**：见全量套件那一节。

**② 把「真的相交」那条豁免去掉**（临时改 `bool live = true`）⇒ 只有
`test_an_ik_that_the_source_never_switches_on_does_not_trigger_the_condition` 红
（`FAILED (failures=1)`）⇒ 还原 ⇒ `Ran 9 tests / OK`。

**③ 把条件放宽成「所有模型自带 IK 的关节都要在链上」（不看是否相交）** ⇒
`test_the_arm_chain_on_the_same_assets_still_succeeds` 与
`test_appending_the_driven_bone_to_the_chain_makes_it_fold` 两条红（`failures=2`）⇒ 还原 ⇒ 全绿。
⇒ 「不许把好的也一起拒了」这条也有牙。

### 判据一个字都没放宽

* 折叠自检阈值仍是 `1e-4 / 1e-4`（`kSelfCheckPositionTolerance` / `kSelfCheckRotationTolerance` 未改；
  新用例 `test_the_self_check_tolerance_is_unchanged` 把渲染出来的
  `tolerance 9.99999975e-05 / 9.99999975e-05` 钉住）；
* 基线检查仍是「重编码 vs 源文件**原始字节**」（那一行没动，`collapse.baseline` 照旧）；
* 本票在 `collapse_operator.cpp` 里**只增不改**：`git diff --numstat` = `+192 / -0`。

### 等裁决：(b) 放宽折叠范围 —— **没做**（按票面「先报我」）

如果选 (b)（把链外关节自动并进折叠范围、对它们做同样的接管处理），代价与要重新论证的东西：

* **体积（真资产实测，不是估算）**：多一个稠密链节 = （数量按政策移除） × （体积数字按政策移除） ≈ **（体积数字按政策移除）**；那份第三方模型见证 腿链那一格
  实测是 3 链节（体积数字按政策移除）字节 vs 2 链节（体积数字按政策移除）字节 = **+（体积数字按政策移除）字节**（其中 51 字节是帧 0 那条 IK-off
  记录段；`（数量按政策移除）× 111 + 51 =（体积数字按政策移除）` 逐字节对上）。相对源文件 +（比率数字按政策移除）。全身多条链会线性叠加。
* **纯 FK 等价怎么重新证**：机制上仍然成立（写的还是每根骨的**总局部旋转**，重放时模型自带 IK 被关），
  但**语义**会变：约束图 `--chain` 不再是「折叠会动哪些骨」的完整清单 —— 折叠会去写用户**没点名**的骨。
  ADR-0004/0010 的「塌陷 = 把求值结果固化为纯 FK」不受影响，受影响的是**工程图的语义**
  （`ik_constraint_affected_bones` 这个「影响集 = 链节子树」的唯一定义会被破：它不再覆盖折叠真正写过的骨）。
  另外自检的对账范围仍要扩到那些骨（否则又回到「数字里看不见」）。
* **为什么不如 (a)**：(a) 不偷偷改用户的链、不改工程图语义，而且**给的是可操作的路**
  （上面的第三格已经证明它真的能走通）。要选 (b) 的理由只能是「用户经常撞上、每次都改链太烦」，
  那需要产品侧的判断。

### 没做成 / 没证到（如实登记）

1. **(b) 没做** —— 已裁决为**有意识的非目标**（tech lead，2026-09-29；见文末「裁决记录」）。
2. **「模型 IK 开着但整段零旋转」这种巧合**：静态前提会拒（关节在链外、IK 全程开着，但目标恰好一直在
   末端上 ⇒ `ik_rotate` 恒为单位 ⇒ 其实不漂）。豁免只做到「整段开着/关着」这一层；逐帧判定
   `ik_rotate` 是否为单位要等解算之后（那是「先判定再解算」的反面），本票没做。真资产上不可达
   （那份第三方动作见证 下确有旋转）。
3. **付与闭包只跟了 `append`（付与）**；物理驱动的骨（`deform_after_physics`）不在内 —— 本算子
   本来就不步进物理（求值器第一条警告就是 `eval.physics_not_advanced`），链上物理是票 06/30 的账。
4. 没在 Blender + mmd_tools 上重跑「并进链」那份产物（票 10 的外部真值链在本票边界之外；
   本票的对照是自检 + 逐帧对账）。
5. `--pmx_ik_fold off`（票 08 的逐帧让位）那条路**同样**受这条前提约束（它也只写链节键），
   拒绝文本没为它单写一段 —— 同一句话覆盖两条路。

## 裁决记录（tech lead，2026-09-29；本票 8d63058 已并入 master = f431885）

### (b) 放宽折叠范围 = **有意识的非目标**（不做）

tech lead 裁决要点（按重要性）：

1. **(b) 会破掉那个唯一定义。** collapse 的契约是「折叠**你点名的链** + 它的影响集」；(b) 会让它**写入用户
   没点名的骨** —— 那是**契约**变化，不是实现细节。这正是本仓库一贯拒绝的那类「顺手多做一点」。
2. **代价是实测的、真实线性的**：那份第三方模型见证 腿链 3 链节 **（数字按政策移除） B** vs 2 链节 **（数字按政策移除） B** =
   **+（体积数字按政策移除）字节（+（比率数字按政策移除））**，全身多条链线性叠加。为一个「用户把链起窄了」的场景，让所有产物体积涨同样的比例，不划算。
3. **(a) 是可操作的，而且已被证明可操作**：拒绝的话点名了要并进哪些骨；「并进链」那条路实测
   **rc=0 /（体积数字按政策移除）B / 自检（数字按政策移除）/（数字按政策移除）** ⇒ **用户没有被卡住**，他被指了一条已验证的路。

**一手数据（将来真要重开这个话题时用它，不是估算）**：

```
+（体积数字按政策移除）= （数量按政策移除）x 111 + 51
  （数量按政策移除）x 111 = （体积数字按政策移除）   新增骨键（output bone_keys - source bone_keys = 新增数，每键 111 字节）
             + 51      帧 0 那条 IK-off 记录段（2 根 IK 骨）
  （数字按政策移除）（产物） - （数字按政策移除）（源 那份第三方动作见证）= （数字按政策移除） = （数字按政策移除） + 51   ⇒ 逐字节对上
```

### 设计意图（别让它只活在代码里）

**故意没有「接受差异」开关**：静默交出一份复现不出源姿态的纯 FK 产物，正是本仓库一路在拒绝的东西；
「拒绝 + 告诉人怎么办」永远优于「照做但结果不对」。（tech lead 明确赞赏这一条。）

### tech lead 全部收下的三条披露（**不用补**）

1. 「IK 全程开着但恰好整段零旋转」会被静态前提拒（豁免只做到整段开/关这一层）—— 真资产上不可达。
   **tech lead 收下，不用补。**
2. 付与闭包只跟 `append`（付与）、不含物理驱动骨（本算子不步进物理）。**tech lead 收下，不用补。**
3. 没在 Blender + mmd_tools 上重跑「并进链」产物（票 10 的外部真值链在本票边界之外）。
   **tech lead 收下，不用补。**

### 结论

交付面维持 **(a) 点名拒绝**；(b) 登记为**有意识的非目标**。重开条件 = 上面那条一手数据被推翻
（体积/契约代价变了，或用户侧证据表明「起窄链」是高频路径）。


## 票 56c：值的类别化 + 判据重跑（本轮，追加）

★ 本票面里那份**被移除的第三方见证**的读数（体量 / 样本数 / 结构统计 / 它的摘要）已按同一口径换成
**类别占位符**（`（体积数字按政策移除）` / `（数量按政策移除）` / `（摘要值按政策移除）` / `（数字按政策移除）`），
**结论与关系一个字没改**。被移除的见证不在树里，所以本节原引的原始输出里那些数字**不可再生**。

★ 证据没有消失：同一条判据改在**库内**样机上复跑，下面贴的是**本轮的新原始输出**（类别版）★

`test_31_fold_boundary` 本机复跑：`Ran 6 tests` / `OK` / `[SKIP-CENSUS] 0 条`
（拒绝/并进链两条路都在库内样机上判；体量与自检数按政策移除）。
