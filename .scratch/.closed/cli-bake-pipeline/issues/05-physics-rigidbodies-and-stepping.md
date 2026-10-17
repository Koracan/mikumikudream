# 05: 物理：刚体、关节与固定步长仿真

**What to build:** 让模型自带的刚体与关节真的跑起来，并且每次跑出的结果完全一样。

**Blocked by:** 03

**Status:** done

- [x] 刚体（静态、动态、动态且与骨骼合并三种模式）与关节从模型读入，装进场景级共享的物理世界
- [x] 步长恒为 1/(30·N)，N 来自物理 profile；时间用整数帧号与子步号表示，绝不做浮点累加
- [x] 永远不让求解器自己累加时间：逐子步显式推进，传入的时间恰好等于固定步长
- [x] 三种刚体模式的行为区分正确
- [x] 物理骨骼把结果回写形变骨架
- [x] 链式下垂样机在若干帧后稳定，且明显低于初始姿态
- [x] 多模型碰撞对样机：两个模型实例的刚体在同一物理世界里互相碰撞
- [x] 越界参数被夹取并记录警告，且**警告必须说明后果**
- [x] 合法但极端的值原样透传，且在报告中可见
- [x] 附加阻尼是显式参数而不是引擎默认值（引擎默认是关闭的）：它的 factor 与两个速度阈值都从 profile 读取
- [x] profile 的说明里记录「附加阻尼与子步数 N 不可复合」这一事实
- [x] 同一输入连跑两次，物理结果逐位相同
- [x] 物理 profile 是具名文件：步长、子步数、求解器迭代数、休眠阈值、附加阻尼都从它读取
## Comments

**分支** `t05-physics`（worktree `.dsh/wt/t05`），基线 `aae96c1`（票 04/05 的冻结接口），
中途按 tech lead 要求并入集成分支 `impl/cli-bake-pipeline` 并**重取全部数字**。

**提交**

- `245849c` t05a: 具名物理 profile + 单一 Bullet 世界（刚体三模式 / 关节 / 定步长）
- `1ee78d9` t05b: physics_probe 自检算子 + 票 05 验收测试（24 + 21 条）
- `fe0fdc1` merge `impl/cli-bake-pipeline`（并完重测；票 03 之前那条 pmx21-soft-body 失败已被集成分支带绿）
- `f91daad` t05c: 把物理接缝接进 `dump_bones`（tech lead 授权只改 `src/eval` 两处）

**验收命令与实测结果**

```
cmd //c tools\test.bat            -> [OK] 204 个用例全部通过
                                     其中票 05：test_05_physics 24 条 + test_05_profile 21 条 + test_05_eval_seam 6 条
                                     票 03/04/06..10 的用例全部保持绿（含 saba oracle 对账）

确定性（同输入跨进程两次，JSON 输出 sha256 逐位相同）
  chain-hang / single-body-drop / single-joint-pendulum / collision-pair(+offset -0.85) /
  collision-demo / chain-clean / pendulum-static / clamp / extremes  -> 全部 identical=True
  那份第三方模型见证（（数量按政策移除） / （数字按政策移除））                            -> identical=True

干净检出复验（plan §7）
  git worktree prune && git worktree add --detach ../verify-t05 f91daad   # = .dsh/wt/verify-t05
    -> HEAD f91daad9f25a2bec26337e925d6f1cac5c75631c（git status 干净）
       tools\build.bat -> [OK] D:\...\.dsh\wt\verify-t05\build\mmdm.exe
       tools\test.bat  -> Ran 204 tests in 56.5s, OK（含票 05 的 51 条与全部 oracle 对账）
```

**逐条验收（数字都是实测，profile = `profiles/stable.json`，N=2）**

1. **三种刚体模式区分正确**（`physics_probe --synthetic three-modes`，90 帧）
   - 模式 0 `follow-bone`：刚体与宿主骨骼全程 (0,1,0) / 初始朝向（差 < 1e-6）；
   - 模式 1 `physics`：刚体落到 (0.7546, 0.200001, 0.1548)，骨骼位置逐位跟随（< 1e-5），
     骨骼朝向 = 物理朝向 × 初始偏移的逆（x 分量 -0.2588 = -sin15°）；
   - 模式 2 `physics-and-bone`：刚体同样落地，但骨骼位置仍停在动画给的 (-0.8, 1, 0)（差 < 1e-4），只吃朝向。
2. **链式下垂稳定且明显低于初始姿态**（`chain-hang.pmx`，240 帧）：5 节末帧 y =
   1.8170 / 1.4897 / 1.1467 / 0.7958 / 0.4858（初始 1.85 / 1.55 / 1.25 / 0.95 / 0.65，节节更低）；
   末 60 帧每节位置跨度 ≤ 0.037、平均 |v| ≤ 0.11、峰值 |v| ≤ 2.15（自由落体同期是 500+）；相邻节距全程 0.29..0.39。
   **它不会收敛到静止**：进入周期 120 帧的粘滑极限环。原因是样机参数病态 —— 弹簧刚度给在 **X 轴**上
   （[100,0,0] / [10,0,0]），竖直载荷只能靠 ±0.01 的线限位承担（实测节距 0.327..0.351 而非 0.30）。
   合成对照 `chain-clean`（刚度给在受载的 Y 轴）同样挂着但仍是 0.1..0.56 的极限环；「真的会停」
   由落体样机钉住（末 30 帧 |v| ≤ 2.4e-5、位置跨度 0、接触 manifold=1）。
3. **单关节摆会摆且衰减**：合成 `pendulum-static`（静态支点 + 动态方块，P2P）极值 |x| =
   0.4711 → 0.3756 → 0.2965 → 0.2290 → 0.1893 → 0.1642 → 0.1473 → 0.1354（严格递减），
   同侧极值间隔 15/15/14/14/14/13 帧，与解析周期 2π√(I/(mgd)) = 0.455 s = 13.7 帧同量级；
   支点距离 0.50066..0.56655（初始瞬态）、60 帧后偏差 ≤ 0.0028；|ω| 峰值 18.74；全程有限。
   样机 `single-joint-pendulum.pmx` **摆不起来**：两个刚体都没有静态锚点、也没有初始力矩，P2P 只是把它们钉在一起
   → 整体自由落体（150 帧后 y = -1207.9），相对角速度 ≤ 3.5e-3（噪声级）。这是样机参数问题，
   已在 `tests/test_05_physics.py::PendulumTest::test_fixture_pendulum_holds_the_joint_but_has_nothing_to_swing_about`
   里钉成一条测试，免得以后误判成实现 bug。
4. **多模型碰撞对互相影响**
   - 合成 `collision-demo`（同一模型两个实例，初始就重叠）：两球末帧 x = **-1.76442 / 2.01442**（初始 0 / 0.25，
     各自被推开 1.76 以上），跨实例接触出现 5 帧、峰值 1 manifold；对照（`--instances 1`，只有一半模型）
     x 恒为 0.000000000、跨实例接触 0 帧。
   - 样机 `collision-pair.pmx` + `collision-pair.b.pmx`：**出厂位置永远碰不到** —— 两块方块相距 1.0 且各自被关节锁死，
     唯一的跨实例接触是两个被放在同一位置的模式 0 锚点球（90 帧都有接触，所以「同一世界」可证，但轨迹不受影响：
     B 的方块与「只有 B」逐点相同，差 < 1e-4）。把 B 整体平移 -0.85（`--model2_offset`）之后真的撞上：
     B 的方块末帧与「只有 B、同样平移 -0.85」的对照差 **0.8157**（第 45 帧 0.5494），跨实例接触 3 帧；
     反过来 A 的方块也被撞出 **0.0029** 的位移（A 单独跑时是 0）。两条都写进了测试：谁改样机谁会被提醒。
5. **越界夹取 + 警告说明后果**：4 条 [WARN]，全部引用 `btRigidBody.cpp:149-153` 并写出后果。
   夹取结果：角 2 → 1、线 1.5 → 1、线 -0.5 → 0、角 -1 → 0（`damping_clamped=true`）。
   直接物理后果：线阻尼夹到 1 的球全程停在 (0.9, 1, 0)、|v| 恒为 0；同一场景里夹到 0 的球照常落到 y=0.2
   （说明不是场景本身没重力）。反向自证：断言 `effective != file`；不夹取时两者相等，测试立刻红。
   **一处与票面措辞的有意偏离**：票面举例说「角速度将恒为 0，它永远无法旋转，只能平移」。实测更准确的说法是
   「每步开头角速度被清零 → 不能自转 / 滚动 / 滑行；但**单步内**的接触冲量仍能转动物体」——
   一个 30° 倾斜、角阻尼被夹到 1 的方块照样会倒平（末帧 x 分量 0.000，max|ω| 30.67 与对照组相同）。
   警告文本按实测写，并把这条限制写进文本本身（`still tips flat`）。
6. **极端值原样透传且可见**：friction=0 / restitution=0 / 阻尼 0.9999、0.99 / 动态刚体质量 0 都原样交给 Bullet
   （`file == effective`），报告里点名并给后果（含 `pow(1-0.9999, 1/60) = 0.8577`、`pow(1-0.99, 1/60) = 0.9261`
   这样的具体数字）；`那份第三方模型见证` （数量按政策移除）刚体逐根 `file == effective`（除 （数量按政策移除）被夹取的角阻尼），共 （数量按政策移除）极端项。
7. **附加阻尼是显式参数**：`enabled` / `factor` / 两个阈值都进了 `btRigidBodyConstructionInfo`；
   行为证据 —— 落体末 30 帧残余速度：enabled=true **2.375e-05** vs false **1.135e-04**（4.8 倍），位置都是 0.2。
   反向自证：字段被忽略时两边逐位相同，那条断言会红。
8. **「附加阻尼与 N 不可复合」**写进了 `profiles/stable.json` 的 `notes` 与 `profiles/README.md`：
   `btRigidBody.cpp:159-213` 的低速死区是**每步**乘一次 factor，而不是 `pow(factor, dt)`，
   所以同一帧里 N 越大判定并相乘的次数越多；同段还有两条用 damping 当阈值的隐含规则也是每步一次。
   反过来纯阻尼 `v *= pow(1-d, dt)` 可以精确复合。
9. **逐位可复现**：见上面的 sha256 列表（9 个场景 + 真实资产）。
10. **具名 profile**：`profiles/stable.json`（schema / name / version 齐全；plan §6.1 的 manifest 要记
    `profile_name` + `profile_version` + `profile_sha256`，三者都能从文件直接得到）。

**profile 字段 → Bullet 2.76 成员 → 引擎默认值**（完整表在 `profiles/README.md`，这里给审计用的一份）

| profile 字段 | 落到哪个成员 / 调用 | 引擎默认值 |
| --- | --- | --- |
| `gravity` | `btDiscreteDynamicsWorld::setGravity` | (0, -10, 0) |
| `solver.iterations` | `btContactSolverInfo::m_numIterations` | 10 |
| `solver.split_impulse` | `m_splitImpulse` | false |
| `solver.split_impulse_penetration_threshold` | `m_splitImpulsePenetrationThreshold` | -0.02 |
| `erp` / `erp2` | `m_erp` / `m_erp2` | 0.2 / 0.1 |
| `sleeping.linear_threshold` | `btRigidBodyConstructionInfo::m_linearSleepingThreshold` | 0.8 |
| `sleeping.angular_threshold_deg` | `m_angularSleepingThreshold`（换算成弧度） | 1.0 rad/s |
| `sleeping.disable_deactivation` | `btCollisionObject::setActivationState(DISABLE_DEACTIVATION)` | 不设置（Bullet 会自动休眠） |
| `additional_damping.enabled` | `m_additionalDamping` | **false** |
| `additional_damping.factor` | `m_additionalDampingFactor` | 0.005 |
| `additional_damping.linear_threshold_sqr` | `m_additionalLinearDampingThresholdSqr` | 0.01 |
| `additional_damping.angular_threshold_sqr` | `m_additionalAngularDampingThresholdSqr` | 0.01 |
| `frame_rate` / `substeps` | 本票的驱动循环（不是 Bullet 的）：`dt = 1/(frame_rate*N)` | 引擎里没有；MMD 是 30 fps |
| `joints.disable_collisions_between_linked_bodies` | `btDiscreteDynamicsWorld::addConstraint(c, true)` | `addConstraint` 第二个参数默认 false |
| （刚体自身的阻尼） | `m_linearDamping` / `m_angularDamping`，越界被 `setDamping` 夹到 [0,1] | 0 / 0 |
| （刚体自身的摩擦 / 弹性） | `m_friction` / `m_restitution` | 0.5 / 0 |

另外：`m_additionalAngularDampingFactor` 在 2.76 里是死代码（`applyDamping` 只用 `m_additionalDampingFactor`）。
这些默认值都是从源码里读出来的（不是从文档），README 里逐行列了引用位置。

**每个字段「真的生效」的行为证据**（不是只读进结构体）

- `gravity`：-98 与 -9.8 时落体第 10 帧 y = **0.1877 vs 0.4297**；自由落体 2 秒末速度 **192.06** ≈ 98×2。
- `solver.iterations`：10 vs 50 时悬挂链末节 y = **0.4858 vs 0.6031**（迭代越多、约束越硬）。
- `erp`：0.2 vs 0.8 时落体第 6 帧 y = **0.1531 vs 0.4711**。
- `additional_damping.enabled`：残余速度 **2.375e-05 vs 1.135e-04**（见上）。
- `sleeping.disable_deactivation` + `sleeping.linear_threshold`：允许休眠后静止球在第 **77** 帧被 Bullet 判为休眠
  （此后 |v| 严格 0）；把阈值放宽到 1.0 提前到第 **66** 帧。
- `substeps`：1 / 2 / 4 时步数 = 帧数 × N、`dt_text = 1/(30*N)` 且 `step_seconds = 1/(30N)`；
  链条末节 y = **0.2029 / 0.4858 / 0.5845**（N 真的改变物理结果，不只是计数器）。
- 其余字段（`split_impulse` / `erp2` / `joints.*`）都按 profile 传给了 Bullet，但**没有取得可观察差异**，
  见下面的「没取得硬证据」清单。

**每个字段的取值理由**：`gravity` / `frame_rate` / `substeps` / `sleeping` / `additional_damping.enabled`
取 MMD 既有实现的取向（saba `MMDPhysics.cpp`：`setDamping` 直取、`setSleepingThresholds(0.01, radians(0.1))`、
`DISABLE_DEACTIVATION`、`m_additionalDamping = true`）；`iterations` / `erp` / `erp2` /
`split_impulse_penetration_threshold` / `factor` / 两个阈值取 Bullet 2.76 的引擎默认值，但**显式写出来**，
不再依赖引擎。

**偏离、与票面措辞不同的地方、以及已知问题**

1. `src/io/pmx_file.h:216-223` 的 `PmxJointType` 与 PMX 规范差一格（把 Slider 写成 5、Hinge 写成 6；规范是 4、5）。
   票 02 的样机因此带错类型字节：`collision-pair.pmx` 的 "スライダー" 是 5（读成 hinge）、
   `collision-pair.b.pmx` 的 "コーンツイスト" 是 3（对）、`chain-hang.pmx` 的 "ヒンジ" 是 6，
   而 nanoem 会把 6 归一成 -1 → 票 03 的「类型字节原样保留」在 6 上不成立。
   我按**原始字节 0..5**（规范语义）分派，所以样机里那几个错字节落到了别的关节类型上；
   越界/缺失一律 [WARN] 并退回「6DOF 弹簧 + 文件限位」。建议修 `PmxJointType` 并重生成样机（票 02 的地盘）。
2. 票 03 的读取器警告 `joint.type_not_evaluated`（`src/io/pmx_reader.cpp:732-757`）声称非 6DOF 关节
   「没有任何效果」—— 在票 05 之后已经过时（1..5 都有映射）。建议改成「本层只读，效果由物理层决定」。
3. `src/core/scene.h` 里胶囊 `size.y` 的注释是「半高」，而 Bullet 的 `btCapsuleShape(radius, height)` 的
   `height` 是**两个半球心之间的圆柱段长**。我照 saba（`MMDPhysics.cpp:522`）原样传，**没有 ×2**。
   这一条写进票内，以免以后被人当成 bug 再改一次。
4. `Bone` 只有 `origin`、没有朝向字段，所以模式 1/2 的**朝向**回写无处可放：本票把位置写进 `Bone::origin`，
   朝向通过 `src/physics/physics_stepper_impl.h` 的 `bone_poses()`（model / bone / name / position /
   rotation / physics_driven）暴露给票 06。要不要给 `scene.h` 加旋转字段，请 tech lead 定（那是 04/05 的冻结文件）。
5. `那份第三方模型见证` 有 （数量按政策移除）**零厚度**方块刚体（`R_sway_*`，size.z = 0）：照 saba 原样建（退化盒子）并 [WARN]
   说明后果（该轴惯量 0、退化凸体接触不可靠）—— 没有悄悄丢刚体，也没有偷偷加 epsilon。
   另外 6 根角阻尼 2.0 的真实刚体触发了夹取警告（真实资产证据）。
6. **物理接缝（t05c，tech lead 授权只改 `src/eval` 两处）**：`dump_bones` 给了 `--profile` 才推进物理；
   不给仍是票 04 的纯 FK/IK 契约（NullPhysicsStepper + 那条警告），所以票 04 的 oracle 对账测试保持绿。
   证据（`chain-hang.pmx` + `chain-hang.vmd`，0..60 帧）：427 个样本里 **300 个**与纯 FK 不同，
   最大矩阵元差 **0.382**，末帧逐骨平移差 リンク0 0.033 → リンク1 0.060 → リンク2 0.103 →
   リンク3 0.154 → リンク4 **0.164**。
   反向自证已实测：把接缝改回传 `nullptr` 之后 `tests/test_05_eval_seam.py` 有 **3 条立刻红**
   （`test_profile_really_advances_physics`、`test_physics_matrices_differ_from_the_animated_pose`、
   `test_model_without_rigid_bodies_is_unaffected`），恢复后 6 条全绿。
   给 profile 时 `--substeps` 必须落在 `substeps.allowed` 里（否则 [FAIL] + 非零退出）；
   profile 读不进来时 [FAIL] + 非零退出 + **不产出半个输出文件**。
7. `physics_probe` 是**自检算子**，不是 plan §5 的公开算子名（避免与冻结名称冲突）。它支持 6 个合成场景
   （three-modes / clamp / extremes / chain-clean / pendulum-static / collision-demo）+ 真实 PMX，
   输出逐帧刚体（位置 / 四元数 / 线速度 / 角速度 / 是否休眠）、骨骼姿态、接触统计（同模型 / 跨模型、
   全程峰值与出现帧数）、警告与极端值清单的 JSON（不含绝对路径，所以 sha256 可以跨 checkout 比对）。

**没取得硬证据的部分（如实列出）**

- 「`stable` 这套参数比别的组合更稳」：只测了少数样机与几个旋钮（iterations / erp / additional damping /
  split impulse），**没有做参数扫描**。
- `solver.split_impulse` 与 `erp2`：在我测的场景里开/关没有可观察差异（悬挂链没有接触；落体的穿地由 erp 主导，
  erp2 只在开 split impulse 时用得上），只有「按 profile 传下去了」这一层证据。
- `joints.disable_collisions_between_linked_bodies`：样机里没有「被关节连着又互相重叠」的刚体对，
  没有可观察差异（代码上确实传了 `true`）。
- 关节类型 1..5 的**参数语义**（轴与限位方向）没有和 MMD 对照验证：只做到「按类型给对应约束 + 明确 [WARN]
  + 不退化成静默错误」。
- 逐位确定性的证据是「同一二进制、同一输入、跨进程两次的 JSON 输出 sha256 相同」（float `%.9g` 往返），
  不含跨编译器 / 跨平台复现。
- 模式 1/2 的**朝向**回写只有 `bone_poses()` 这一条出口（`scene.h` 没有旋转字段，见偏离 4），
  所以「回写形变骨架」在数据模型层面只完成了位置那一半。

## Comments（t05d：按票 02 的样机返工重标定 7 条测试）

**样机定稿**：集成分支 `f9934b4`（`assets/fixtures/manifest.json` sha256 =
`76d73a344c6141e2ca43b52b6893f721fbe65330a2ddf3e0fbff4def70158f32`），本分支已 `git merge impl/cli-bake-pipeline`。
**上一节 Comments 里所有基于旧样机的数字作废**（链条极限环、`|y1-y0| < 0.25`、平移 −0.85 才撞上、
「单摆没有可绕之物」等都是旧样机的读数）。本节的数字全部是**定稿样机上重测**的。

**本段只改测试，没有改物理代码**：`src/physics/**`、`profiles/**`、`src/eval` 的接缝都没动
（接缝那 6 条测试在定稿样机上仍然全绿）。

### 7 条逐条：分类 + 换成什么 + 因为票 02 的哪一项修正

| 测试（旧名 → 新名） | 类 | 换成什么 | 因为票 02 的哪一项 |
|---|---|---|---|
| `ChainHangTest.test_joint_types_are_reported_and_unknown_ones_warn` → `test_joint_types_are_all_in_range_with_no_fallback_warning` | (b) | 断言字节全在 0..5、第一根是 `hinge`(5)、四根 `spring-6dof` 是原生能力不标近似、`type byte is unavailable` 警告为 0 | ③ `PmxJointType` 差一格（旧样机的 ヒンジ 字节 6 会被 nanoem 归一成 −1） |
| `ChainHangTest.test_links_hang_and_droop_instead_of_falling` → `test_links_droop_monotonically_down_the_chain` | (a) | 形状断言：逐节下垂单调变深（0.030/0.036/0.116/0.203/0.253）+ 每节 < 0.40 + 全程 y 在 `[y0-0.35, y0+0.05]` | ④ chain-hang 弹簧刚度从 X 轴挪到受载的 Y 轴（旧上界 0.25 卡在 0.25337 上） |
| `ChainHangTest.test_late_window_is_slow_and_positionally_stable` → `test_late_window_positions_are_frozen` | (a)+(b) | 判据改成末 60 帧位置范围 < 1e-6（实测 0.000000），速度读数只作参考量打印（0.15..0.52） | ④ 同上：位置精确静止，而弹簧的速度读数按构造不为 0 |
| `SubstepsTest.test_substeps_really_change_the_result` | (a) | 三次运行两两不同 + 下垂随 N 单调变浅（0.561/0.253/0.002）+ 相对差 > 0.5；不再用数量级阈值 | ④ 同上（下垂量小了一个量级，旧阈值 0.1 失效） |
| `CollisionAcrossInstancesTest.test_shipped_fixture_pair_is_in_one_world_but_the_blocks_cannot_reach_each_other`（名字就写着缺陷） | (b) | **删除**，换成 `test_pair_blocks_collide_at_the_factory_position`：出厂即碰撞 | ④ B 的方块 1.0 → 0.20（出厂重叠 0.10） |
| `CollisionAcrossInstancesTest.test_offset_pair_of_blocks_really_collides` → `test_separating_the_pair_removes_the_interaction` | (b) | 反向对照：把 B 平移 +0.85 分开后跨实例接触归零、两边轨迹与各自单独跑逐位一致 | ④ 同上（「平移 −0.85 才撞上」的前提没了） |
| `PendulumTest.test_fixture_pendulum_holds_the_joint_but_has_nothing_to_swing_about` → `test_fixture_pendulum_swings_around_its_static_pivot` | (b) | 断言摆得起来：支点模式 0 不动、摆长 0.4265~0.4432、23 次变向、平均半周期 6.55 帧、全程 y∈[0.5589, 0.6666]、振幅 0.2808 → 0.1478 衰减 | ④ 单摆加了静态支点刚体 + 一个 P2P（`先端` 不再挂刚体） |

### 定稿样机上的实测数字（t05d 复验）

```
chain-hang（240 帧，N=2）
  下垂逐节 = 0.03023 / 0.03578 / 0.11601 / 0.20337 / 0.25337（单调变深）
  末 60 帧位置范围 = 0.000000000（每一节；旧样机是 0.0366 的粘滑极限环）
  末 60 帧速度读数（只作参考）= 0.1500 / 0.5167 / 0.3667 / 0.1813 / 0.1813
  关节 = [hinge(5, 近似), spring-6dof(0) x4]；警告 1 条（hinge 映射是近似的），0 条 type byte 不可用

chain-hang 子步数对照（120 帧，末节下垂）
  N=1 0.56139 / N=2 0.25337 / N=4 0.00205 -> 两两不同且单调变浅（相对差 (0.561-0.002)/0.561 = 99.6%）

single-joint-pendulum（150 帧）
  刚体 = 支点(follow-bone) + 棒(physics)；先端 只有骨
  变向 23 次；平均同侧间隔 6.55 帧（解析半周期 6.35）；摆长 0.426540..0.443154（解析 0.424264，最大拉伸 4.4%）
  棒 y ∈ [0.5589, 0.6666]（支点 y=1，绕点摆）；振幅 0.2808 -> 0.1478

collision-pair（90 帧）
  出厂即碰撞：跨实例流形峰值 2、90/90 帧都有跨实例接触；A 的方块被推离初始位 0.04826（单独跑逐位不动）
  B 的方块相对「只有 B」最大偏移 0.04826
  反向对照（B 平移 +0.85 分开）：跨实例接触 0（峰值 0），A 的方块与单独跑差 0.000000000、
  B 的方块与「只有 B 同样平移 +0.85」差 6.7e-08（浮点级）
```

### 未取得硬证据 / 需要说明的地方

- 链条「会停」这条只能用**位置**证：Bullet 2.76 的 6DOF 弹簧把弹簧实现成「目标速度 = (fps/迭代数)·刚度·位移」
  的电机，位置精确静止时速度读数仍不为 0（定稿 chain-hang 末节 0.18、合成 chain-clean 0.10..0.56）。
  所以 `test_late_window_positions_are_frozen` 里的速度只进参考量、不进断言 —— 与票 02 的结论一致。
- `SubstepsTest` 的「子步越细越硬」是**实测方向**（N=1/2/4 = 0.561/0.253/0.002），不是从 Bullet 源码推出来的
  解析结论；要更强的保证需要做参数扫描（本票没做，见上一节）。
- 单摆的平均半周期 6.55 帧与解析 6.35 帧差 3%，来源是 P2P 的 4.4% 最大拉伸（约束没有完全刚性）+ 半隐式积分。
- 反向对照里 B 的方块与平移对照差 6.7e-08 而不是精确 0：`--model2_offset` 只改实例的初始变换，两条运行路径的
  浮点结合顺序略有不同；阈值取 1e-6。

**验证**：`tests.test_05_physics` + `tests.test_05_profile` + `tests.test_05_eval_seam` = **51 条全绿**
（定稿样机 + 集成分支并入之后）。

### reanchor-after-t18：本票的复核（2026-09-28）

* 断言**一条没改**：`tests/test_05_eval_seam.py` 与 `tests/test_05_physics.py` 的用例全部是
  **性质/量级**断言（单调递增、间距带、上界、逐位相同），不是快照。
* `tests/test_05_physics.py` **根本不读 VMD**（合成场景口径），票 18 只改 VMD 插值曲线的归属 ⇒
  碰不到它；实测该文件全绿，注释里的实测值不需要动。
* `test_05_eval_seam.py::test_physics_matrices_differ_from_the_animated_pose` 的注释里记着链节滞后
  `リンク0..4 = 0.0914 / 0.2383 / 0.4429 / 0.5962 / 0.7654` 与静止间距带 `0.2613..0.3568`（票 11 的数）。
  chain-hang 的 VMD 带非默认曲线 ⇒ 票 18 之后实测变成
  **0.1030 / 0.2909 / 0.5260 / 0.7484 / 0.9317**、间距 **0.3008..0.3953**。注释已按新值 + 原因更新，
  三条性质断言（沿链单调递增 / 末节 > 0.05 / 间距带 0.2..0.45）不变，**没有任何上界被放宽**。
