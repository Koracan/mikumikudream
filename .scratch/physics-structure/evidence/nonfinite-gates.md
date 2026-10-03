# T14：非有限数的两道闸门 —— 缝、读数、红臂（配方可复跑）

本文件是 T14 的**证据**：每一条判据的「先红 → 修好 → 转绿」原始输出、缝为什么只有这一处能到
写回那一端、以及相邻那几个洞的实测形态。命令都在仓库根跑，exe 用工作树那份。

    工作树：.dsh/wt/t14（分支 t14-nonfinite-gates）
    修前那份 exe（先红用）：.dsh/tmp/t14-prefix/mmdm.exe（= 开票时从 master 构建的那一份，先在改源码之前拷出来）
    定向：MMDM_EXE=<exe> MMDM_PROFILES_DIR=<工作树>/profiles python tests/test_77_physics_invariants.py <类名>

## 一、写回那一端的非有限闸门（判据 ①）

### 1.1 缝落在哪一处，以及为什么**只有**它能到写回那一端（四条路都实测过）

缝 = 一颗 **mode 1（physics）刚体**的静置**朝向**（PMX 刚体块里的 rotation 欧拉角）是 NaN，
位置保持有限。落在 `.dsh/wt/t14/build/test-tmp/t77-physics-invariants/nan-writeback.pmx`（夹具副本，
原资产一个字不动；`tests/fixture_bytes.py` 的 `patched_body_floats` 写进去）。夹具 =
`assets/fixtures/single-body-drop.pmx`（骨表 0 全ての親 / 1 地面 / 2 落下物；刚体 0 地面 = 模式 0、
刚体 1 落下物 = 模式 1）。

四条候选路，逐条实测（同一份夹具、同一 exe、`--frames 2`）：

| 路 | 到不到 write-back | 为什么 |
|---|---|---|
| `--corrupt_nan 1`（既有的缝：`rigid_bodies[0].origin.x = NaN`） | **不到** | 本族夹具的 body 0 是**模式 0**（骨骼驱动），end_frame 对模式 0 直接 `continue`（物理不反向写）⇒ NaN 到不了写回；而且它把刚体**位置**变成 NaN，先被探针自己那条检查拦住 |
| mode 1 刚体的**位置** NaN | 到了，但仪器先红 | 探针自己那条 `physics produced non-finite body position values` 会拒绝这一跑、`--output` 不写 ⇒ 判据判不到写回那一端（位置 NaN 还会经关节传染给所有刚体） |
| mode 1 宿主的**骨姿态** NaN（票面的第一个建议） | 只在「预滚关闭 + 无关节」那条窄路上 | 建世界时 `rb_mat = bone_pose[host] * offset` 会把 NaN 带进刚体**位置**；带关节的夹具上 NaN 经约束传给全体 ⇒ 同上被探针那条检查拦住 |
| mode 1 刚体的**朝向** NaN（本票选的缝） | **到**（且仪器不响） | 位置保持有限（`offset.getOrigin()` 是有限值，`bone_pose` 也有限），所以探针那条位置检查不响；而写回值 `body_world * inverse_offset` 的位置被 NaN 旋转乘法染成 NaN ⇒ end_frame 的**输入真的非有限** |

第 4 条能成立的关键：闸门判的是 `bone_world`（= 真正写进通道的那一个变换），**不是**只判
`body_world`。这是量出来的，不是想出来的 —— 「刚体位置有限、旋转非有限」在
`body_world * inverse_offset` 处的乘法里才变成非有限。

### 1.2 三个读数（原始输出，`--output` 的 `frames[].bones[2]` = 夹具里那根宿主骨）

    读数形状：[px,py,pz, rx,ry,rz,rw, physics_driven]

绿（闸门在，注入在）：

    [WARN] non-finite write-back refused at frame 0: model 0 '単体落下' rigid body 1 '落下物' (mode physics)
           would have written a non-finite value into bone 2 '落下物' of the pose channel -- the rigid body's
           world transform is NOT finite, and the write-back value (body * inverse offset) is NOT finite
           (both halves -- origin and rotation -- are checked). The write-back for this body is SKIPPED for
           this frame: the pose channel and bone_pose keep the finite FK pose the evaluator published, and
           physics_driven stays 0 for that bone, so the non-finite input is named here and is NOT passed
           into the channel
    f0 bones[2] = [0, 1, 0, 0, 0, 0, 1, False]      ← 有限的 FK 姿态（单位四元数、位置非零），不是物理写回
    f1 bones[2] = [0, 1, 0, 0, 0, 0, 1, False]

红臂（同一棵树、同一个二进制，只多 `$MMDM_PHYSICS_NO_WRITEBACK_GATE=1`）：

    f0 bones[2] = [0, 0, 0, 0, 0, 0, 0, True]       ← 那次非有限写回被 JSON 打印器洗成 0，physics_driven=1
    f1 bones[2] = [0, 0, 0, 0, 0, 0, 0, True]

不注入的正控（证明这颗刚体平时真的写回）：

    f0 bones[2] = [7.56990812e-06, 0.200000018, 1.91623312e-05, -5.37174526e-13, 7.14530934e-11,
                   -1.86022971e-05, 1, True]

★ 红臂那个读数是 `0` 而不是 `nan`，**因为 JSON 打印器把非有限值印成 0**
（`src/io/json_writer.cpp` 的 `json::number`：`if (!std::isfinite(value)) return "0";`）。这条是
本票最值得记住的一件事：**任何 JSON 产物里都扫不到 nan/inf**，非有限值在那一端会变成一个看起来
正常的 0 —— 所以「产物里扫不到 nan/inf」这句话对 JSON 是恒真的、没有分辨力，判据必须落在
别处（二进制 VMD 的浮点字节、或「拒绝产出」）或者落在**差分**上。这里用的是差分：
同一个二进制加一个开关，读数从「单位四元数 + physics_driven=0」变成「全 0 + physics_driven=1」。

### 1.3 先红 → 修好 → 转绿（原始输出）

先红（**改动前的树**：`.dsh/tmp/t14-prefix/mmdm.exe`，同一份测试代码）：

    $ MMDM_EXE=.dsh/tmp/t14-prefix/mmdm.exe MMDM_PROFILES_DIR=<工作树>/profiles \
          python tests/test_77_physics_invariants.py TheWriteBackEndHasANonFiniteGateTest
    test_the_gate_names_the_body_and_the_bone_it_refused ... FAIL
      AssertionError: 'non-finite write-back refused at frame' not found in "..."
    test_the_pose_channel_keeps_the_finite_fk_pose ... FAIL
      AssertionError: True is not false : 闸门放行了：这一根骨还被标成 physics_driven：[0, 0, 0, 0, 0, 0, 0, True]
    test_the_clean_run_proves_the_write_back_normally_happens ... ok
    test_the_old_seam_really_cannot_reach_the_write_back ... ok
    test_without_the_gate_the_non_finite_lands_in_the_channel ... ok
    Ran 5 tests in 0.431s   FAILED (failures=2)

（同一跑的 `--output` 是 5163 字节；装上闸门之后同一跑是 3899 字节 —— 被洗成 0 的数印出来更短，
这是洗数的又一个可见痕迹。）

转绿（改动后、同一份测试代码）：

    $ MMDM_EXE=.dsh/wt/t14/build/mmdm.exe python tests/test_77_physics_invariants.py TheWriteBackEndHasANonFiniteGateTest
    test_the_clean_run_proves_the_write_back_normally_happens ... ok
    test_the_gate_names_the_body_and_the_bone_it_refused ... ok
    test_the_old_seam_really_cannot_reach_the_write_back ... ok
    test_the_pose_channel_keeps_the_finite_fk_pose ... ok
    test_without_the_gate_the_non_finite_lands_in_the_channel ... ok
    Ran 5 tests in 0.503s   OK

### 1.4 反证三问（写回闸门）

1. **会让被测的那个数变吗？** 会。红臂那一跑与绿臂那一跑的差别就是被测的东西本身：姿态通道里
   那根骨的读数（`[0,1,0,0,0,0,1,False]` vs `[0,0,0,0,0,0,0,True]`）与 audit 里那条闸门判词。
2. **只动了被测的那一样吗？** 是。缝只改一颗刚体的**朝向**；对照读数（骨 0、骨 1、其他刚体位姿、
   步数/子步/重力/`rest data unchanged`）在两跑里不变；正控那一跑（不注入）证明同一根骨平时
   确实带 `physics_driven=1`。
3. **不写这段代码，这条判据会红吗？** 会 —— 1.3 的「先红」就是在**改动前的树**上跑的同一份判据。
   去掉的是闸门本身（env 开关 = 同一个二进制少一道门），不是仪器。
## 二、bake 求值范围的非有限闸门（判据 ②）

### 2.1 缝落在哪一处

缝 = **输入资产自己带着非有限浮点**：夹具动作 `assets/fixtures/single-body-drop.vmd` 的第一根骨键
（骨 0 全ての親、帧 0）的 `position.x` 写成 NaN（只用 `struct.pack_into` 改那 4 个字节，其余原样）。
为什么算可达：VMD 的关键帧就是 IEEE 浮点，**读侧到今天没有任何一层校验有限性**，所以一份损坏或手改的
动作会原样走到求值器里 —— 这不是一条只在测试里存在的路。

闸门落在 `bake_operator.cpp` 的 `evaluate_range`：它是 bake **唯一**一段「帧 → 姿态」的求值范围
（可见帧那一趟 + 自洽核对的两趟重放都走它）。三处调用点共用一条判词。

### 2.2 三个读数（原始输出）

    命令：mmdm bake --model assets/fixtures/single-body-drop.pmx --motion <副本> \
                 --output-dir <out> --start 0 --end 2 --ground-truth <out>/truth.jsonl

绿（闸门在）：

    rc=1   files=[]
    [FAIL] bake: the evaluation range (the baked frames) produced non-finite numbers: frame 0 bone 0 '全ての親'
           position world | frame 0 bone 1 '地面' world | frame 0 bone 2 '落下物' position rotation |
           frame 1 bone 0 '全ての親' position world -- 9 non-finite value(s) in this pass. The bake STOPS here and
           writes NO product: ... Fix the input asset (or the model/motion/profile) and bake again

红臂（同一个二进制，只多 $MMDM_BAKE_NO_NONFINITE_GATE=1）：

    rc=0   files=['manifest.json', 'single-body-drop_baked.vmd', 'truth.jsonl']
    VMD keys with non-finite floats: [('全ての親', 0), ('落下物', 0), ('落下物', 1), ('落下物', 2)]
    truth.jsonl has literal nan/inf: False  (723 字节)

不注入的正控：

    rc=0   files=['manifest.json', 'single-body-drop_baked.vmd', 'truth.jsonl']
    VMD keys with non-finite floats: []
    truth.jsonl has literal nan/inf: False  (1084 字节)

★ 两个读数要一起看：非有限值在**二进制 VMD 的浮点字节**里是真的（4 个键），而在 `--ground-truth`
的 JSON 里**一个 nan 都扫不到** —— `json::number` 把它印成了 0。同一份动作，干净那一跑的 jsonl 是
1084 字节、红臂那一跑是 723 字节：被洗成 0 的数印出来更短。所以「产物里扫描不到 nan/inf」这条
判据对 JSON 是恒真的、**没有分辨力**；有分辨力的是：① 二进制产物里的浮点（结构化判）、
② 「拒绝产出」（这一跑没有产物）、③ 同一二进制加一个开关的差分。

### 2.3 先红 → 修好 → 转绿（原始输出）

先红（改动前的树，同一份测试代码）：

    $ MMDM_EXE=.dsh/tmp/t14-prefix/mmdm.exe python tests/test_77_physics_invariants.py \
          TheEvaluationRangeHasANonFiniteGateTest
    test_the_gate_names_the_frame_and_the_bone ... FAIL
      AssertionError: 0 == 0 : 非有限的求值范围居然跑绿了：[INFO] bake: evaluated frames 0..2 ...
    test_the_refused_bake_writes_no_product ... FAIL
      AssertionError: Lists differ: [] != ['...manifest.json', '...single-body-drop_baked.vmd', '...truth.jsonl']
    test_the_clean_bake_writes_products_and_none_of_them_carries_a_non_finite_number ... ok
    test_the_red_arm_only_moved_the_injected_key ... ok
    test_without_the_gate_the_product_carries_the_non_finite_value ... ok
    Ran 5 tests in 0.350s   FAILED (failures=2)

转绿（改动后、同一份测试代码）：

    $ MMDM_EXE=.dsh/wt/t14/build/mmdm.exe python tests/test_77_physics_invariants.py \
          TheEvaluationRangeHasANonFiniteGateTest
    ... 5 条全 ok，Ran 5 tests in 0.285s   OK

### 2.4 反证三问（求值范围闸门）

1. **会让被测的那个数变吗？** 会。被测的是「产物里有没有非有限数、有没有点名」：闸门在 ⇒ rc=1、
   没有产物、判词点名 frame/bone/哪一半；去掉门 ⇒ rc=0，VMD 里 4 个键的浮点是非有限的。
2. **只动了被测的那一样吗？** 是。红臂与干净那一跑的 VMD **键表逐项相同**（同一批骨名 + 帧号，
   判据 `test_the_red_arm_only_moved_the_injected_key` 钉住这一条），只有数值不同；两跑的帧范围、
   子步、profile、预算都相同。
3. **不写这段代码，这条判据会红吗？** 会 —— 2.3 的先红就是改动前的树上跑的同一份判据。

### 2.5 为什么是拒绝，而不是「换成 0 再往下写」

产物那两侧的打印器对非有限值的反应不一样：VMD 会把 NaN 原样写成 4 个字节（下游 slerp/插值立刻变
垃圾），JSON 会把它印成 0（下游看到一个看起来正常的数）。两种都是**静默通过**。要同时守住这两侧，
只有「点名 + 拒绝产出」这一条路：没有产物，就没有任何一种洗法。
（另一条备选是「把非有限值换成上一帧/0 再写下去」，那样产物会带着一个没人知道是假的动作出门。）
## 三、相邻的洞（票据 B 段登记的）

### 3.1 `max_of` 遇 NaN 返回另一个操作数

位置：`src/physics/bullet_physics_stepper.cpp` 的 `max_of`。今天它是三目 `a > b ? a : b` ——
a 是 NaN 时返回 **b**，于是一个已经出现的非有限值会被**下一个有限操作数**悄悄擦掉。settling 那三笔账
正是这么累加的（对每一颗动态刚体逐个 `max_of`）。

缝：两个实例同一个世界（`--model <NaN 位置的副本> --model2 <干净夹具> --model2_offset 3,0,0`）。
为什么必须两个实例：一个实例时 NaN 自己跟自己比还是 NaN，看不到这个洞；两个实例时 NaN 刚体在前、
有限刚体在后，读数就被顶成有限的了。

原始读数（同一命令、同一份输入，只有 `max_of` 那一行不同）：

    改动前（.dsh/tmp/t14-prefix/mmdm.exe）：
      settling ... dynamic bodies=2 max |linear velocity|=346.288666 max |angular velocity|=1.15606654e-05 max per-step displacement=0.21744813
    改动后（.dsh/wt/t14/build/mmdm.exe）：
      settling ... dynamic bodies=2 max |linear velocity|=346.288666 max |angular velocity|=1.15606654e-05 max per-step displacement=nan

★ 同一个数在两个二进制上分别是「一个看起来正常的有限数」与「nan」：改动前那一格与**完全干净**的
两实例跑（0.21744813）逐位相同 —— 一个非有限的刚体在读数里**一点痕迹都没有**。
（两跑都是 rc=1：探针自己那条「body position 必须有限」的检查先拒了这一跑；settling 那一行照样
印在 log 里，因为它是在拒绝之前算出来的。）

### 3.2 刚体系数的非有限值（摩擦 / 恢复 / 阻尼）

位置：`build_body` 里那两条判定 —— 「被夹了吗」（`!=`）与「合法但极端吗」（`== 0.0f`）。两条都是
**比较**，而 NaN 与任何数的比较都是假 ⇒ 非有限值既不点名、也没有一句说法；阻尼那一支还会冒出
「被 Bullet 夹到 NaN」这种**错**的说法（`NaN != NaN` 为真）。（夹取本身也是比较，对 NaN 不生效。）

缝：夹具副本上把某个系数的 f32 写成 NaN（链式夹具 `chain-hang.pmx`：摩擦与恢复打在 mode 1 的
`リンク0` 上，阻尼打在 mode 0 的 `アンカー` 上 —— 后者不会把世界改发散，见 3.3）。

原始读数：

    friction（先红，rc=0）：没有任何一句点名它
    friction（转绿，rc=0）：[WARN] model 0 '鎖' rigid body 1 'リンク0': the PMX friction is NOT finite (nan) --
                              it is handed to Bullet as-is, and neither of this report's two rules can name it
                             (both are comparisons, and every comparison against a non-finite value is false),
                              so this warning is the only thing that says it out loud

    linear_damping（先红，rc=0）：[WARN] ... PMX linear damping nan is out of range and Bullet 2.76 clamps it to
                                        nan (btRigidBody::setDamping, ...). Consequence: pow(1-0, dt) = 1, ...
                                  ← 这是**错**的说法：夹取也是比较，NaN 不是被夹出来的
    linear_damping（转绿，rc=0）：[WARN] ... the PMX linear_damping is NOT finite (nan) -- it is handed to
                                        Bullet as-is, ...

### 3.3 登记缺口（本票不修，只点名）

探针 `physics_probe_operator.cpp` 的「body position 必须有限」那条拒绝发生在把 `report.warnings`
打进 log **之前**，所以一次**发散**的那跑里，所有世界警戒（包括 3.2 刚加的那条点名）都不出现在
stdout 上。实测：NaN 阻尼打在 **mode 1** 刚体上 ⇒ 世界发散（rc=1、`physics produced non-finite body
position values`）⇒ stdout 里**没有**那条点名；同一个 NaN 打在 mode 0 刚体上（不发散）⇒ 点名在。
test_77 的 `test_the_probe_drops_the_report_warnings_when_it_refuses_a_diverged_run` 钉住了这个现状
（谁把 warnings 提前打印了，它会红 —— 那时把那条判据改成「发散那一跑也点名了原因」即可）。
本票不修的理由：那属于探针的日志顺序，与「非有限闸门」无关；而这条点名在 `report.warnings` 里是
存在的（`--output` 的 `warnings` 数组里有），只是 stdout 上被那条提前返回吞掉。

### 3.4 反证三问（相邻的洞）

1. **会让被测的那个数变吗？** 会。settling 那一格从 0.21744813 变成 nan；三个系数字段从「没有一句
   点名」变成有一条点名（阻尼还从错的夹取说法变成对的说法）。
2. **只动了被测的那一样吗？** 是。同一命令的其余读数（两个速度读数、两个实例的动态刚体数、
   feasibility 两行、`rest data unchanged`、步数）逐位不变；判据 `test_the_seam_only_moved_the_field_it_names`
   逐字段比对 `--output` 里其余系数字段（质量 / 模式 / 初位 / 另外三个系数）必须逐位相同。
3. **不写这段代码，这些判据会红吗？** 会 —— 3.1/3.2 的读数就是**改动前的树**上同一份判据的原始输出
   （先红），改动后转绿。
## 四、别的路径：非有限值还能从哪里进产物 / 报告 / 姿态通道

本票的两道门只盖住两处产生者（end_frame 的写回 + bake 的求值范围）。逐条列出**没被盖住**的路径，
每条都写了它在哪、以及今天谁会拦住它（没有拦住的如实说没有）：

| 路径 | 落点 | 今天谁拦它 |
|---|---|---|
| 求值器发布姿态通道（SkeletonEvaluator::publish_pose：模型/动作里的非有限值经 FK 进通道） | core/scene.h 的 PoseChannel | **没有**（探针/GUI 那条路没有门）。bake 那一侧由求值范围闸门拒绝产出（判据 ②）；probe/GUI 没有对应判据 —— 这是本票没盖的一处 |
| refresh_bone_poses 把通道里的非有限值抄进 bone_pose | impl_->bone_pose → report_.bones | **没有**（那是「读通道」那一端；闸门盖的是「写通道」那一端）。它会把非有限值带进 report_.bones 与探针 --output 的 bones（JSON 里被印成 0） |
| place_kinematic_bodies 用非有限的 bone_pose 摆模式 0 刚体 | 世界的模式 0 刚体 | **没有**；而模式 0 **永远不回写**（end_frame 直接 continue）⇒ 它的非有限值只会出现在 feasibility 的盒快照与刚体报告里（模式 0 的量测那一侧已由零容差盒子那条判据覆盖） |
| 刚体报告本身（PhysicsBodyReport.initial_position/initial_rotation、current_body_samples） | 探针 --output 的 rigid_bodies / bodies、GUI 状态行 | **没有**：这些数会被 json::number 印成 0（静默）。它们不是「姿态通道」，本票没盖 |
| json::number 把非有限值印成 0（src/io/json_writer.cpp:114-121） | 所有 JSON 产物（探针 --output、bake --ground-truth、manifest） | **没有**（本票不碰 src/io/**）。这是「产物里扫不到 nan/inf」这句判据在 JSON 上恒真的原因 |
| bake 的收敛残差与起始姿态可行性读数 | manifest 的数 | 收敛残差那三笔已进闸门（判据 ②）；可行性的 worst_excess 靠 violating 计数（T03 已修的那一半）**点名**，worst_excess 本身可以是 0 —— 那不是静默，因为越界数已经说了 |
| 探针在发散那一支上丢掉 report.warnings（提前返回） | stdout | **没有**（见 3.3，登记不修） |
| dump_bones / eval_probe / export_abc / GUI 导出自己的求值路径 | 各自的产物 | 只经过 evaluate_range 的只有 bake；其余几条路本票没扫（票面边界只给了 bake）。如实登记为**没盖** |

## 五、墙（每一步）

    参考基线：.dsh/tmp/wall-post-t13.txt（判官的 T13 合并后参考基线，16 条用例 / 21 条产物）
    命令（**从主检出**跑，工作树里跑不算）：
      python .scratch/physics-structure/bytewall/record.py --exe .dsh/wt/t14/build/mmdm.exe \
             --check .dsh/tmp/wall-post-t13.txt --with-real --work .dsh/tmp/bytewall-t14

    第 0 步（开票时，未改任何源码）：  [CHECK] 比较 21 条产物，0 条不同；exe sha256 d4c43a175bb4
    第 1 步（写回闸门）：              [CHECK] 比较 21 条产物，0 条不同；exe sha256 befad336b8ac
    第 2 步（bake 求值范围闸门）：      [CHECK] 比较 21 条产物，0 条不同；exe sha256 c296e74a5fb2
    第 3 步（相邻的洞）：               [CHECK] 比较 21 条产物，0 条不同；exe sha256 2c4441f0716a

每一步都有 `[INFO] 基线是另一个 exe 记的（9334702fa995 vs 现在 …）—— 逐条比较仍然有效`（基线是 T13
那一份 exe 记的，exe 摘要不同是正常的）。**A 类成立**：没有一条产物动了。
