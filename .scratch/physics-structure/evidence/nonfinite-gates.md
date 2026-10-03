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
