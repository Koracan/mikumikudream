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
