# 30: 求值与物理步进不同帧 —— deform-after-physics（C5 族）上差 1.077

**What to build:** 让「物理後変形（deform_after_physics / PMX 0x1000）」的求值次序与真实 MMD 一致。
现在有一条自检在 `deform-after-physics.pmx` 上**长期红**，而在票 21 之前**没人看得见**。

**Status:** done（2026-09-29 实施；诊断结论 + 证据 + 反证见下面的 Comments）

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

- [x] 先**诊断**，别先改：说清 1.077 是"次序错了（我们算早/算晚了一帧或一个 pass）"还是
      "我们**根本没有**做第二遍 deform"（`eval_probe` 不给 `--profile` 时用 null stepper ⇒
      "physics position" 是从哪来的？把这条链讲清楚）。→ **是次序错**；结论与证据见 Comments §0/§1/§2。
- [x] 按诊断结论修**被测行为**（`src/physics/**` / `src/eval/**` 的物理後変形路径）。→ Comments §2。
- [x] 修好之后：`deform-after-physics.pmx` 的那条自检变绿 ⇒ **必须**同时把
      `tests/test_21_eval_probe_selfchecks.py` 的 `KNOWN_RED` 里那条**删掉**
      （那张表是**双向**钉的：没登记的新红会红，登记了的红变绿也会红 —— 这正是它不腐烂的原因）。→ Comments §3。
- [x] **反证**：把修好的次序再弄坏 1 ulp / 一帧 ⇒ 那条自检与普查用例**必须红**（先红 → 还原 → 绿，三次原始输出）。→ Comments §5。
- [x] **不许放宽判据**：`mode-1/2 results reach the evaluation in the same frame` 的**含义**不许改
      （它可以更精确，但不许变成"随便一个范围内的差都算过"）。→ 判据一字未改（名字、阈值 1.0e-4、比较对象全部原样），
      只在它旁边补了一段「两边的出处」注释；**新增**的产品侧判据另立用例（Comments §7）。
- [x] 不许弄红：13 台样机的普查仍须 104 条自检**全绿**（红=0），全量用例数与 skip 基线不变。→ Comments §4/§6。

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

## Comments

**2026-09-29 实施**：分支 `impl/t30-deform-after-physics`，工作树 `.dsh/wt/t30`（基线 master = `afa8b0c`）。
下面的命令都在**工作树根**跑；`<py>` = `C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe`（3.14.6，pin 死）。
构建一律带 Qt：`MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 cmd //c "tools\build.bat"`；
全量：同上把 build 换成 test。git-bash 下必须是 `cmd //c`（`cmd /c` 会被 MSYS 吃掉参数却 rc=0）。

### 0. 诊断结论：**是 (a) 次序/时机错**

**根因一句话**：求值的**第一遍（物理之前那一遍）**把 `deform_after_physics`（0x1000）的骨**整个跳过**，
于是"发布给物理的那份骨姿态"在这根骨上是**假的**：

1. `Runtime::evaluate_pass(false)` 的两层循环都 `continue` 掉标记骨 ⇒ 它们的 `state[i].local` 保持默认**单位阵**
   （`prepare_frame()` 只重置 base/anim/append/ik 那几个字段，不重置 `local`）；
2. `update_all_globals()` 于是给出 `world = 父骨的 world`（本骨自己的静止偏移 + 动画平移全丢）；
3. `publish_pose()` 把这个 `world` 的**位置与旋转**整体写进姿态通道（模型空间）；
4. 物理侧 `BulletPhysicsStepper::Impl::refresh_bone_poses()`（每次 `begin_frame`）把通道整体当成"骨骼当前姿态"
   读进 `impl_->bone_pose` —— 模式 0 拿它摆刚体、**模式 2 拿它对位置**、`end_frame` 里 `report_.bones` 的位置
   也直接从这份缓存取；
5. 模式 2（物理演算 + ボーン位置合わせ）**只写旋转、位置留通道里的值**（`end_frame`：只有 mode 1 会
   `pose.setOrigin(...)`；与 saba 的 `DynamicAndBoneMergeMotionState::ReflectGlobalTransform()` 同义 ——
   `btGlobal[3] = global[3]`，见 `.dsh/vendor/saba/src/Saba/Model/MMD/MMDPhysics.cpp:301-314`）
   ⇒ **求值输出里那根骨的位置**被钉在父骨的位置上。

**不是 (b)**：第二遍（物理之后那一遍）一直在跑 —— `SkeletonEvaluator::evaluate()` 的第 3 步
`apply_physics_pose()` + `evaluate_pass(true)`，而且它确实重算标记骨的局部变换/世界矩阵。
**也不是**"这条自检的期望本身不成立"：它比较的两边在**起始帧**上都有明确含义（§1 的实测），修好之后逐位相等。

**「physics position 从哪来」（票面追问的那条链 —— 票面里"不给 --profile 用 null stepper"这个前提是错的）**：

* `eval_probe` **从不**用 null stepper：不给 `--profile` 时默认 `stable`（`profile_request = "stable"`），
  并且**总是** `make_bullet_physics_stepper(profile)` 建真 stepper（`bullets_a` / `bullets_b`；
  `dynamic_cast<BulletPhysicsStepper*>` 失败就直接 `fail`）；
* 判据右端 `frame.physics_bones[bone].position` = `BulletPhysicsStepper::report().bones[bone].position`
  = `impl_->bone_pose[model][bone]` 的平移分量（**场景世界**），在 `end_frame` 末尾刷新；
* 判据左端 `frame.worlds.front()[bone]` = `BonePose::world`（求值输出，场景世界、含实例变换）；
* `SkeletonEvaluator(stepper=nullptr)` 的 `NullPhysicsStepper` 只出现在 `collapse` / `fk_to_ik` / `h1`
  的**纯 FK 路径**上（`grep SkeletonEvaluator src/` 可查）：它们不跑这条自检、也没有报告可读。
  ⇒ 这条自检比较的是**真物理**的骨位置 vs 求值输出的骨位置，两个都是**同一帧**的。

**顺带（同一根因的另一面，登记在案）**：第一遍跳过标记骨坑的不只是它自己 —— 它的**子骨**、以它为
**付与源 / IK 目标**的骨在第一遍里拿到的也是那套过期（父骨位置派生）的世界变换，而通道发布的正是这些值。
所以修法收在"第一遍算**每一根**骨"，不是给那一根骨打补丁。

### 1. 复现与证据（修前）

```
$ build/mmdm.exe eval_probe --model assets/fixtures/deform-after-physics.pmx --motion assets/fixtures/deform-after-physics.vmd --frames 5
[OK]   pose channel published every frame: frames=5 bones=5 published_every_frame=yes max|pose-rest|=1.077033 at frame 0 bone '物理親あり'
[FAIL] mode-1/2 results reach the evaluation in the same frame: physics-driven bones=2 max|eval world position - physics position|=1.07703296
[FAIL] eval_probe: at least one check FAILED (see the [FAIL] lines above)
rc=1
```
（这里只摘两条；完整的 8 条见 §3 的修后输出与 §5 的反证日志。）
注意**它上面那条**：`max|pose-rest|=1.077033 at frame 0 bone '物理親あり'` —— 通道里那根骨的**位置**与它自己的
静置原点相差 **1.077033 = |(0,1,-0.4)|**，也就是**它被摆在了父骨 (0,0,0) 的位置上**（这条检查本身没坏，
它只是把"通道里的姿势"照出来）。

样机的落点（`build/mmdm.exe inspect --model assets/fixtures/deform-after-physics.pmx`）：

```
[INFO] bone[0] '全ての親'      parent=-1 deform_after_physics=no
[INFO] bone[1] '物理親あり'    parent=0  deform_after_physics=yes     <- 0x1000（本模型唯一一根）
[INFO] bone[2] '下游あり'      parent=1  deform_after_physics=no
[INFO] bone[3] '物理親なし'    parent=0  deform_after_physics=no      <- 对照骨，除标记位与 z 符号外逐字段相同
[INFO] bone[4] '下游なし'      parent=3  deform_after_physics=no
[INFO] rigid_body[1] '剛体あり' mode=physics-and-bone(2) shape=sphere bone=1 mass=1
[INFO] rigid_body[2] '剛体なし' mode=physics-and-bone(2) shape=sphere bone=3 mass=1
```

修法的影响面：把 12 台样机 + `hutao.pmx` + TDA `miku.pmx` 全查一遍 `deform_after_physics=yes` 的根数 ——
**只有 `deform-after-physics.pmx` 是 1**，其余**全部 0**（`for f in assets/fixtures/*.pmx ...; do mmdm inspect ... | grep -c ...`）。
所以本修法的行为面只落在这一台样机上（§6 的全量绿也印证了）。

逐帧世界位置（`--dump_frames`，**修前**）：

```
frame 0  flagged(0.000000, 1.000000, -0.400000)   plain(0.000000, 1.000000, 0.400000)
frame 1  flagged(0.000000, 0.000000,  0.000000)   plain(0.040000, 1.000000, 0.400000)
frame 2  flagged(0.000000, 0.000000,  0.000000)   plain(0.080000, 1.000000, 0.400000)
frame 3  flagged(0.000000, 0.000000,  0.000000)   plain(0.120000, 1.000000, 0.400000)
frame 4  flagged(0.000000, 0.000000,  0.000000)   plain(0.160000, 1.000000, 0.400000)
```

* 帧 0（起始帧）**对**：起始帧不推进物理 ⇒ 第二遍按动画重算 ⇒ `(0, 1, -0.4)`；
* 帧 ≥1 **错**：物理写回之后模式 2 的位置取通道里那个"父骨位置" ⇒ 那根骨**钉在 (0,0,0)、压根不跟动作走**，
  而同参数、只少了 0x1000 的对照骨每帧 +0.04 X。

窗口实验（`--start f --frames 1`，单帧窗口 = **那一帧自己的差**）：

```
start=0 frames=1 -> 1.07703296  (= sqrt(1.16)          = |(0, 1, -0.4)|)
start=1 frames=1 -> 1.07777549  (= sqrt(1.16 + 0.04^2))
start=3 frames=1 -> 1.08369738  (= sqrt(1.16 + 0.12^2))
start=4 frames=1 -> 1.08885261  (= sqrt(1.16 + 0.16^2))
```

差**恰好** = |本骨的动画世界位置 − 父骨世界位置|。也就是说这条红的量就是**那根骨自己的静置偏移 + 动画平移**；
而 5 帧窗口（票面那条命令）报的 `1.07703296` 正是**帧 0**（X 分量为 0）的那一份 ——
帧 ≥1 时比较的两边**读同一个（错的）通道值**，所以差是 0、那条自检**看不见**它们（见 §7）。

### 2. 修法（被测行为）

把 0x1000 的作用收回到它该管的范围：**标记只决定"第二遍（物理之后）重算哪些骨"，不决定"第一遍算不算"**。

```cpp
    void evaluate_pass(bool after_physics_pass) {
        for (BoneIndex i : order) {
            if (after_physics_pass && !after_physics[static_cast<std::size_t>(i)]) continue;
            recompute_local(static_cast<std::size_t>(i));
        }
        update_all_globals();
        for (BoneIndex i : order) {
            const std::size_t index = static_cast<std::size_t>(i);
            if (after_physics_pass && !after_physics[index]) continue;
            if (has_append(index)) { apply_append(index); recompute_local(index); update_globals_from(index); }
            if (is_ik_bone[index]) solve_ik_for(i);
        }
    }
```

* 第一遍现在算**每一根**骨 ⇒ 通道里每根骨都是**本骨自己的本帧动画姿态**；
* 第二遍（`evaluate_pass(true)`）**只**重算标记骨 —— 这些骨的局部变换是**整个**重算的
  （`has_physics_world` 那条分支只是让被物理写回的骨不被覆盖），所以「第二遍看到第一遍算好的付与/IK」
  这条既定语义（`tests/test_04_eval.py` 的 `DeformAfterPhysicsTest`）**逐位不变**（§6 里那条模块 41 条全绿）；
* 物理侧（`src/physics/**`）**一行都没改语义** —— 只在 `refresh_bone_poses()` 上补了一段"通道契约读侧"的注释。
* ★ **这条契约已经立字据（不只是留在代码注释里）**：tech lead 2026-09-29 裁决后提交 `f58c667`，写进
  `docs/adr/0009-start-frame-physics-initial-state.md` 的
  `## 修订（2026-09-28，票 30）：姿态通道的契约 —— 发布给物理的永远是**本帧动画姿态**` 一节：
  三条契约（第一遍算每一根骨 / 0x1000 只决定第二遍重算什么 / 发布给物理的位置永远是本帧动画位置）、
  **与 saba 有状态语义的差别如实登记成 C5 待真值裁决**、以及本票的影响面实测。
  本票面与那一节**互为交叉引用** —— 那条差别的登记见 §8.1（它与本节同源：都是"物理那一步看到的是本帧还是上一帧"）。

改动（`git diff --numstat`，提交前）：

```
15      0       src/eval/eval_probe_operator.cpp      # 自检旁边补"两边出自哪里"（含 null stepper 的澄清）；判据未改
57      4       src/eval/skeleton_evaluator.cpp        # ★ 本修法 + 诊断正文（写进代码注释，不只票面）
7       0       src/eval/skeleton_evaluator.h          # 通道/两遍的契约补一行（票 30 的边界）
4       0       src/physics/bullet_physics_stepper.cpp # 通道契约的读侧说明
```

### 3. 修好后变绿

```
$ build/mmdm.exe eval_probe --model assets/fixtures/deform-after-physics.pmx --motion assets/fixtures/deform-after-physics.vmd --frames 5
[OK] repeat(fresh stepper, bit-identical): samples=25 differing=0 max|d|=0
[OK] repeat(same stepper, bit-identical after rewind): samples=25 differing=0 max|d|=0 rewound=yes
[OK] rest data unchanged (Bone::origin / RigidBody::origin / Joint::origin are read-only): instances=1 bones=5 changed=0 max|d|=0 | rigid bodies=3 changed=0 max|d|=0 | joints=0 changed=0 max|d|=0
[OK] skin() bind snapshot equals the live rest data: checked=yes vertices=24 max|delta|=0 worst_vertex=-1
[OK] pose channel published every frame: frames=5 bones=5 published_every_frame=yes max|pose-rest|=0.160000 at frame 4 bone '物理親あり'
[OK] mode-0 rigid bodies follow the animated bone (displacement equality where the rigid-body offset translation is 0): asserted bodies=0 max|dbody-dbone|=0
[OK] mode-1/2 results reach the evaluation in the same frame: physics-driven bones=2 max|eval world position - physics position|=0
[OK] physics world is rewound when the frame goes backwards: rewound=yes
[OK] eval_probe: 8 checks passed (model '物理後変形', frames 0..4)
rc=0
```

修后的逐帧世界位置（同一份 dump）：

```
frame 0  flagged(0.000000, 1.000000, -0.400000)   plain(0.000000, 1.000000, 0.400000)
frame 1  flagged(0.040000, 1.000000, -0.400000)   plain(0.040000, 1.000000, 0.400000)
frame 2  flagged(0.080000, 1.000000, -0.400000)   plain(0.080000, 1.000000, 0.400000)
frame 3  flagged(0.120000, 1.000000, -0.400000)   plain(0.120000, 1.000000, 0.400000)
frame 4  flagged(0.160000, 1.000000, -0.400000)   plain(0.160000, 1.000000, 0.400000)
```

顺带：`pose channel` 那条数字从 `1.077033`（= 父骨位置与静置原点的差）回到 `0.160000`（= 动画自己的位移）。

`tests/test_21_eval_probe_selfchecks.py` 的 `KNOWN_RED` 里那条**已删掉**（现在是 `KNOWN_RED = {}`，注释里留了
"为什么删"的一句）—— 这张表两头都钉：没登记的新红会红（§5 的红就是它报的），登记过的红变绿也必须删。

### 4. 13 台样机普查（104 条自检，红 = 0）

```
$ <py> tests/run_all.py --mmdm build/mmdm.exe --pattern "test_21_eval_probe_selfchecks.py"
[INFO] eval_probe 自检普查：清单里 13 个 pmx，出报告的 13 个，逐机 check 合计 104 条，其中红 0 条（登记在案 0 条）
[INFO]   single-body-drop.pmx         motion=yes  checks=8 ok=8 红=(无)
[INFO]   single-joint-pendulum.pmx    motion=yes  checks=8 ok=8 红=(无)
[INFO]   chain-hang.pmx               motion=yes  checks=8 ok=8 红=(无)
[INFO]   single-leg-ik.pmx            motion=yes  checks=8 ok=8 红=(无)
[INFO]   append-chain.pmx             motion=yes  checks=8 ok=8 红=(无)
[INFO]   collision-pair.pmx           motion=yes  checks=8 ok=8 红=(无)
[INFO]   collision-pair.b.pmx         motion=none checks=8 ok=8 红=(无)
[INFO]   pmx21-soft-body.pmx          motion=yes  checks=8 ok=8 红=(无)
[INFO]   append-translate.pmx         motion=yes  checks=8 ok=8 红=(无)
[INFO]   deform-after-physics.pmx     motion=yes  checks=8 ok=8 红=(无)      <- 票 21 时这里是 8 条里红 1
[INFO]   sdef-skin.pmx                motion=yes  checks=8 ok=8 红=(无)
[INFO]   pendulum-tilt.pmx            motion=yes  checks=8 ok=8 红=(无)
[INFO]   pendulum-free.pmx            motion=yes  checks=8 ok=8 红=(无)
Ran 4 tests in 1.262s
OK
[SKIP-CENSUS] 跳过 0 条
```

### 5. 反证（三次原始输出：先红 → 还原 → 绿）

反证手法：把 `evaluate_pass()` 的两条过滤条件改回**旧次序**
（`if (after_physics[...] != after_physics_pass) continue;`，即第一遍又跳过标记骨），
**然后 `touch src/eval/skeleton_evaluator.cpp` 再重建**（Windows 的 `CopyFile` 保 mtime，不 touch 会重链不上 ——
测试准则里的实测坑）。三份日志：`build/logs/counterproof-red.log`（先红）、`build/logs/counterproof-green.log`（还原后绿）。

**① 先红**（`grep -n "COUNTER-PROOF" src/eval/skeleton_evaluator.cpp` 确实改回去了，build rc=0）：

```
=== (a) eval_probe on the fixture ===
[FAIL] mode-1/2 results reach the evaluation in the same frame: physics-driven bones=2 max|eval world position - physics position|=1.07703296
[FAIL] eval_probe: at least one check FAILED (see the [FAIL] lines above)
eval_probe RC=1
=== (b) test_21 ===
[INFO]   deform-after-physics.pmx     motion=yes  checks=8 ok=7 红=mode-1/2 results reach the evaluation in the same frame
FAIL: test_every_check_is_ok_or_registered_as_known_red
AssertionError: eval_probe 出现了**没有登记**的自检红：
  deform-after-physics.pmx :: mode-1/2 results reach the evaluation in the same frame（physics-driven bones=2 max|eval world position - physics position|=1.07703296）rc=1
Ran 4 tests in 1.217s
FAILED (failures=1)
test_21 RC=1
=== (c) test_30 ===
FAIL: test_the_flagged_bone_follows_its_own_animation
FAIL: test_the_two_parents_stay_mirror_images
Ran 4 tests in 0.096s
FAILED (failures=2)
test_30 RC=1
```

**② 还原**（`grep "COUNTER-PROOF"` 无输出 = 没有残留；`touch` 之后重建 rc=0）：

```
RESTORED: fix is back in place, no COUNTER-PROOF left
grep rc=1 (1 = no leftovers, good)
BUILD_RC=0
```

**③ 绿**：

```
=== (a) eval_probe on the fixture ===
[OK] mode-1/2 results reach the evaluation in the same frame: physics-driven bones=2 max|eval world position - physics position|=0
[OK] eval_probe: 8 checks passed (model '物理後変形', frames 0..4)
eval_probe RC=0
=== (b) test_21 ===
[INFO] eval_probe 自检普查：清单里 13 个 pmx，出报告的 13 个，逐机 check 合计 104 条，其中红 0 条（登记在案 0 条）
Ran 4 tests in 1.628s
OK
test_21 RC=0
=== (c) test_30 ===
Ran 4 tests in 0.155s
OK
test_30 RC=0
```

### 6. 不许弄红（全量，带 Qt）

```
$ MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 cmd //c "tools\test.bat"
Ran 794 tests in 256.152s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 794 个用例全部通过
[OK] tests
```

**794 = 790（基线）+ 4（本票新增的 `tests/test_30_deform_after_physics_frame_order.py`）；skip 仍 0 条**
（带 Qt 建的，所以 GUI 那些用例真的跑了）。点名要仍绿的模块（单独跑）：

```
test_21_eval_probe_selfchecks.py   Ran 4 tests   OK
test_11_rest_vs_pose.py            Ran 16 tests  OK
test_05_physics.py                 Ran 24 tests  OK
test_06_bake.py                    Ran 12 tests  OK
test_12_key_order.py               Ran 1 test    OK
test_04_eval.py                    Ran 41 tests  OK   # 含 DeformAfterPhysicsTest（两遍次序那条既有语义）
```

### 7. 新增用例：那条自检**看不见**帧 ≥1 的那一半（本票的额外发现）

修好之后我发现一件必须说明的事：**`eval_probe` 那条自检在帧 ≥1 上是"同源比较"** ——
求值输出的位置与物理报告的位置**都**来自姿态通道（模式 2 位置留通道），通道一起错、它就一起绿
（§1 里 `start=0 frames=5` 报的 1.07703296 是帧 0 的值，帧 1..4 各是 0）。也就是说：
**修好之前那条自检报不出"帧 ≥1 上那根骨被钉在父骨位置"**，它只在起始帧上把这件事照出来。

所以本票新建了 `tests/test_30_deform_after_physics_frame_order.py`（4 条，期望值全部来自**资产声明**，
不由被测二进制造出来）：

* `test_the_dump_actually_covers_every_frame`：正控（空集合会让下面几条真空变绿）；
* `test_the_flagged_bone_follows_its_own_animation`：**主断言** —— 0x1000 那根骨的世界位置
  = 静置原点 + 动画平移（帧 f → `(0.04f, 1, -0.4)`），逐帧；报错时点名 fixture/帧/分量/期望/实测；
* `test_the_two_parents_stay_mirror_images`：两根父骨互为 z 镜像（样机的"唯一差别是 0x1000 这一个位"）；
* `test_the_unflagged_twin_satisfies_the_same_expectation`：**同一条期望**在没开标记的那根骨上也成立
  （证明期望值不是"跟着被测实现走"的）。

这条用例的反证在 §5（`FAILED (failures=2)`）。

### 8. 没做 / 待裁决（如实登记）

1. **★ 本票唯一的待裁决项：真实 MMD 在物理那一步看到的是「本帧」还是「上一帧」的姿态（C5 真值问题）★**
   —— 它被**有意识地**登记成一条契约选择，**不是**忘了写：

   * **契约的出处**：`docs/adr/0009-start-frame-physics-initial-state.md` 的
     `## 修订（2026-09-28，票 30）：姿态通道的契约 —— 发布给物理的永远是**本帧动画姿态**` 一节
     （tech lead 2026-09-29 裁决，提交 `f58c667`；那一节里也交叉引用了本条，两边互为引用）。见上面的 §2。
   * **事实**：saba 的节点是**跨帧有状态**的 —— `UpdateNodeAnimation(false)` 同样跳过标记骨，它们的
     `m_global` 停在**上一帧第二遍**的结果上（`.dsh/vendor/saba/src/Saba/Model/MMD/PMXModel.cpp:143-200`），
     所以真实 MMD 在物理那一步看到的标记骨姿态**很可能**是"上一帧的最终姿态"。
   * **我们的选择**：发布**本帧的动画姿态**（与 ADR-0009 的起始帧要求、以及求值器"每帧重建、只依赖
     模型+动作+帧号+子步数+物理状态"的无状态设计一致：擦洗到任意帧 == 从起始帧连续跑到该帧）。
   * **为什么本票到此为止**：这条差别**不影响本票的验收**（内部接缝自洽、两边同帧、8/8 绿），
     但要**真值**才能判 —— 本票没有跑真实 MMD、没有 oracle 数字，所以**没有被裁决**；归 C5 / 真值采集。
2. **同一个真值问题的第二个面（角落：登记在案，未被任何资产命中）**：当**标记骨的付与源也是标记骨、
   且源在 `order` 里更靠后**时，第二遍读到的付与量从"本帧默认（单位）"变成"本帧第一遍算出的值" ——
   也就是说"物理那一步该看到本帧还是上一帧"这条选择也会以**付与量**的形式漏出来。
   仓库里唯一带 0x1000 的样机**没有付与**（`inspect` 里 append_parent=-1），所以没有任何用例/产物因此改变。
   tech lead 2026-09-29 裁决：**不在本票做**（无资产命中 + 要引入跨帧状态），**与第 1 条挂在同一个待裁决条目下**。
3. 本票没有动 `--corrupt_rest` / `--shift_compare` 两个反证开关，也没有改任何既有判据/阈值/golden。
4. 文件清单（`git status --short` 只应有这些）：
   `src/eval/skeleton_evaluator.{h,cpp}`、`src/eval/eval_probe_operator.cpp`、
   `src/physics/bullet_physics_stepper.cpp`、`tests/test_21_eval_probe_selfchecks.py`（只删登记）、
   `tests/test_30_deform_after_physics_frame_order.py`（新增）、本票面。
