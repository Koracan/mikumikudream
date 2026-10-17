# 04: 预滚机制与世界种子

**What to build:** 让物理世界在可见范围之前先"沉下来"：从建模静置态**缓动**（两端速度为零）到动作在起始帧的姿态，再**保持**一段等动态侧收敛；参数按 Profile 的有效值走（可用命令行覆写），计的是物理步数。预滚成为**世界种子**的一部分，所以回溯重建必须把预滚一起重放，确定性不变式照旧。同时把这一版的记账补全：manifest 记**完整有效输入集**（Profile 指纹与来源、子步、重力、起始帧、预滚两段长度与来源）、记**收敛残差**（最大线/角速度与逐帧最大位移）、并记**起始姿态可行性的两个单帧快照**（可见起始帧、预滚结束帧，口径分开：平移盒判跟随骨的关节、角盒判含物理演算＋骨位置对齐的关节）；一致性比较逐项比较上述全部。**这一票不动默认值**：验收用显式的覆写来跑。

**Blocked by:** 02, 03

**Status:** done（机制、世界种子、覆写开关、记账与两个快照、一致性比较都落地；角限位那支判据按成因拆开、起始暂态那半绿；**全量档留给 tech lead**，见 Comments）

- [x] 用显式覆写跑真资产 + 长动作：控制骨**逐位等于**纯 FK 那一跑（物理开 vs 物理关）
- [x] 含"物理演算＋骨位置对齐"的关节的角限位盒，在可见起始帧起的那几帧里越界样本数**降到 0**；贴出配对的正向控制与反证
- [x] 稳态残留**不许变多**（它是另一张票的事），实测数与"它为什么不是本票的事"写进用例
- [x] 确定性：关掉帧缓存后产物逐字节相同；回溯重建与连续跑逐位相同
- [x] 收敛诊断出现在 manifest 里（速度与位移都有），不自动延长预滚
- [x] manifest 记完整有效输入集与两个快照；一致性比较逐项比较它们（含补上它当前漏掉的起始帧），并有一条判据钉住"只在预滚长度上不同 ⇒ 判定为不一致"
- [x] **窗口里看见的 == 导出的**：无头窗口会话在起始帧的指纹与烘焙同一帧逐位相同
- [x] 参数为关闭值时，这一票落地后既有产物与摘要**逐位不变**
- [x] **关节 frame 的构造不依赖世界种子**：把预滚两段都设为 0（显式覆写）再跑一遍，关节限位那族判据**仍然绿** —— 贴出两跑对照
- [x] 角限位那支判据**按两类拆开**：**起始暂态那半**随本票落盘（可见起始帧起那几帧越界为 0），**稳态那半**（.scratch/physics-collapse/issues/07-steady-state-angular-residual.md 的那批）只在本票里被**量**并钉住"不许变多"
- [ ] 全量档绿（零失败、零跳过）—— 留给 tech lead（本票只跑快档与窄模式）

## Comments

### 0. 落地了什么

机制在 src/physics/bullet_physics_stepper.cpp（世界种子那一层）与 src/eval/skeleton_evaluator.cpp
（把它这一次的 N 交出去）；覆写开关在 src/bake/bake_operator.cpp 与 src/physics/physics_probe_operator.cpp
（**第一次调用** ticket 02 留下的 parse_preroll_override，那份解析器从此不再是死代码）；记账在
src/report/manifest.{h,cpp} 与 src/report/compose.cpp；可行性两个口径在
src/physics/physics_feasibility.{h,cpp}。

### 1. 机制：预滚是**世界种子**，不是帧域

* 世界在**建模静置态**种下：build() 在建刚体与关节之前刻意**不**把姿态通道发布进 bone_pose，
  刚体因此建在静置位形上（关节的参考位形就在那里），速度为零。预滚关闭时走的是原来那条路
  （通道姿态直接建世界），逐位不变。
* 合成姿态是 (静置态, 目标姿态, 两段长度) 的**确定纯函数**：s(t) = 3t^2 - 2t^3（两端速度为零，
  形状固定、不可传参），位置 lerp、旋转 slerp。目标姿态 = **建世界那一刻**姿态通道里的姿态
  —— 按契约，世界总是在起始帧上被种下的（bake / 时间轴 / 探针都从起始帧连续跑，回溯重建也回到
  起始帧），所以它就是"动作在起始帧的姿态"。
* 保持段控制骨**完全不动**，固定长度、不自动延长；两段都计**物理步**，步长由这一次的 N 算出来
  （PhysicsStepper::set_substeps，求值器与驱动器在建世界之前交出去 —— 否则 --substeps 4 时预滚
  会用 profile 默认的 2 去跑）。
* 没有残余：世界每次重建都从同一个种子重放，刚体是新建的（速度与力显式清零），合成姿态不读任何
  上一次运行的状态。
* **可见帧号一个都不动**，预滚从不显示；0 + 0 时连一步都不跑（与原来逐位相同的代码路径）。

### 2. 角限位那支判据：来自哪条分支、拆了什么

判据文件 tests/test_73_mode2_angular_guard.py 取自分支 impl/mode2-bone-alignment 的提交 2c874e6
（只取那个文件，**没有**取那条分支的 src 改动 —— 它是把源码注释指向 .scratch 的一句注释修订，
注释守卫不允许）。**原样留下的**：引擎口径的欧拉分解（Bullet 读转置后的元素）、两条仪器自证的
反证（"分解还原的是 M^T"与"自然行主序读法不是它"）、控制臂、余量 15 度的取值理由、真资产首帧锚点
ﾈｸﾀｲ１ = (20.153, -0.235, 1.539) 度 / 越界 19.153 度。

**拆出去的**：那份文件把整支判据当红的放着（28/4235，其中 17 个在 f0..f8、11 个在稳态）。本票按
**成因**把它拆成两半，各自跟着自己的修复走：

* **起始暂态那半随本票落盘**（test_the_start_transient_stays_inside_its_angle_boxes_with_the_preroll）：
  可见起始帧起跨过暂态窗口（f0..f8）的越界样本数 = **0**。反证
  （test_the_same_window_is_red_with_the_preroll_switched_off）：同一份资产、同一条动作、同一份 profile、
  同一条判据、同一个余量，只把预滚覆写成 0,0 ⇒ **10 个越界**、最坏 **34.540 度 @ ﾈｸﾀｲ３ 第 2 帧**，
  落在作者写下的领带链上。控制臂（起始姿态 = 静置）0 个越界、最坏 3.609 度（余量的一半以内）。
* **稳态那半归** .scratch/physics-collapse/issues/07-steady-state-angular-residual.md：本票只
  **量**它并钉住**不许变多**（test_the_steady_state_count_does_not_grow，理由写在用例里：那是另一
  张票的缺陷，这次改动不许加重）。实测（窗口 f9..f120，比票面那两个窗口更严 —— 票面的稳态样本从
  f24 起，中间 f9..f23 会漏掉恰好在里面那一个）：预滚 20,200 = **0 个**，预滚 0,0 = **2 个**
  （最坏 20.122 度 @ 左髪５ 第 17 帧）。零增长成立。
* 原文件里两条"起始帧 = 动画 FK 姿态"的断言随 ticket 03 撤销：带物理的第 0 帧**不再**是作者写下的
  姿态，所以首帧锚点改用 --physics off 那一跑（那一跑的第 0 帧就是作者写下的姿态）。

### 3. 实测：票面那两个数与今天这一版对不上（**要 tech lead 知道**）

票面写的是"17 个样本（f0..f8）、最坏 39.471 度；稳态 11 个"。在**今天这个基线**上用同一条判据、
同一个余量重测（预滚关闭）：

| 量 | 票面 | 今天实测 |
|---|---|---|
| 暂态 f0..f8 越界样本 | 17 | **10** |
| 暂态最坏 | 39.471 度 @ ﾈｸﾀｲ５ f4 | **34.540 度 @ ﾈｸﾀｲ３ f2** |
| 稳态（>f8）越界样本 | 11（全在左髪链，f24..f107） | **2**（左髪５ f17、左髪３ f49） |

原因：那两组数是 ticket 03 之前（起始帧内不推进物理）与关节 frame 修好之前量的。ticket 03 让起始帧
也推进 N 个子步 ⇒ 第 0 帧已经不是原始的作者姿态，领带链的起始不一致在这两个子步里被吸收了一部分；
判据的量因此整体移动。**判据本身没有放宽**（余量仍是 15 度、读法仍是引擎那一版）。

### 4. 预滚长度：ADR 给的 20 + 20 在真资产上**不够**（留给把默认值打开的那一票）

保持段的长度取 (20, 200) 是**实测**选的，扫描表（真资产 + lamb-long 0..120、引擎口径、15 度余量、
混合段固定 20 步；数字由 test_73 的文件头与用例打印）：

| 保持步数 | 暂态 f0..f8 | 稳态 f9..f120 | 收敛残差 max|v| |
|---|---|---|---|
| 40 | 3 | 23 | 42.7 |
| 100 | 9 | 2 | 21.3 |
| 150 | 0 | 0 | 17.3 |
| **200** | **0** | **0** | **6.69** |
| 250 | 0 | 0 | 4.53 |
| 20（ADR 默认值） | 9（最坏 46.460 度 @ しっぽ１３ f7） | 20 | 38.15 |

绿色区间是保持 ∈ [150, 250]，200 取在中间而不是边界上。**保持 20 步不够**：残余速度 38.15 单位/秒
（尾巴链还在甩），暂态 9 个、稳态 20 个 —— 也就是说 ADR-0022 里那个"各二十步"的**形状**这一票照搬，
但**长度**不能照搬：把预滚默认打开的那一票（ticket 05）请用这张表选长度，别直接用 20 + 20。
本票按硬规则**不动任何 profile 默认值**，两段都从 --preroll 走。

### 5. 记账（manifest 的三段新内容）

manifest.json 在 physics 之后多了三段（physics 与其余既有段一个字节没动）：

* physics_inputs：**完整有效输入集** —— profile 名/版本/来源指纹/origin/来源（file|builtin）、子步
  （值 + substeps_source profile|override）、重力（值 + 来源）、起始帧（值 + invocation）、预滚两段
  长度（值 + preroll_source profile|override）。它与 physics 段那几个数不是重复：**profile 的指纹是
  来源的指纹、不是数值的指纹**，所以"有效值是什么、它从哪来"只能单独记一次。
* settling：blend_steps / hold_steps / steps / dynamic_bodies / max_linear_velocity /
  max_angular_velocity / max_step_displacement。两个速度是预滚结束那一刻动态刚体的最大值，位移是
  预滚期间任何一步里动态刚体移动的最大距离。**只报不判，也绝不自动延长预滚**（steps 永远等于给的
  两段之和）。预滚关闭时它是"没跑过"（步数 0、速度 0、动态刚体数照记），不是"量到 0"。
* start_pose_feasibility：tolerance: 0 + 两个单帧快照（preroll_end = 可见起始帧推进之前那一刻、
  start_frame = 它推进完 N 个子步之后），每个快照两个口径分开：translation（两体都跟随骨的模式
  0/1 关节）与 angular（含 mode 2 的关节），各自 judged / violating / worst_excess / worst_joint /
  worst_axis。盒子**直接来自资产字节**、**零容差**；判到的关节数在用例里按 PMX 现算对账（34 / 35）。

  口径为什么必须分开报：角读法对"两体都跟随骨"那一批会给出大量假阳性（在两条臂上 231 个样本、
  最坏 31.170 度），而平移口径在含 mode 2 的关节上**没有定义**（产品只把 mode 1 的位置写回骨）。

  零容差的后果如实记：平移口径在真资产上**几乎总是**报越界（10 次迭代的求解器留下的软约束余量
  0.24~0.35 单位）—— 所以这一段的**日志**只发**一条** [WARN] bake.start_pose_infeasible（把两个快照
  两个口径的数都塞在那一行里），明细全在 manifest 里；两行 [INFO] bake: start pose feasibility ...
  是常态读数。预滚把它改善了：可见起始帧的角盒越界量最坏 **6.140 度（预滚 20,200）vs 19.440 度
  （预滚 0,0，就是作者写下的那一帧不可行）**。它**永不失败**、也**永不自动延长预滚**。

一致性比较（src/report/compose.cpp 的 same_manifest_header）：补上了 physics.start_frame
（两边都记了就必须一致；只一边记了不算矛盾 —— 不记 = 没声称，export_abc 的 manifest 就不记它），
并把 physics_inputs **逐项**比较（profile 名/版本/指纹/origin/来源、子步 + 来源、重力 + 来源、起始帧 +
来源、预滚两段 + 来源）。判据 tests/test_75_preroll.py：

* test_two_products_differing_only_in_the_preroll_length_are_inconsistent：同一模型/动作/起始帧/profile，
  只有 --preroll 0,0 vs 20,200 不同 ⇒ report --compose **rc=1**，理由点名 physics_inputs.preroll_*，
  且不写任何文件；正向控制是"把同一份 manifest 当两个来源合"必须成功。
* test_a_different_start_frame_is_compared_too：篡改 physics.start_frame 必须被点名拒绝（补上的那一项）。

### 6. 关闭值逐位不变（**贴改前/改后对照**）

改前的二进制 = 本分支 HEAD（aefef0a）那次构建，存档在 build/test-tmp/t04/mmdm-before.exe；命令与
profile 两侧完全一致：

    mmdm.exe bake --model .dsh/tda/miku.pmx --motion .dsh/lamb/lamb-long.vmd --output-dir <dir> \
      --start 0 --end 120 --physics on --profile profiles/stable.json --substeps 2

| 产物 | 改前 | 改后 |
|---|---|---|
| miku_baked.vmd | 82c13ddafb68e9d950ed971d13e91ebb65c5bed738da0d942fbab27f7269e721 | **同一个**（3040599 字节） |
| [OK] bake (...) 自检摘要行 | [OK] bake (model 'Tda式ミク・アペンド', 206 bones, frames 0..120, profile 'stable' v2, 2 substep(s), physics on) | **逐字相同** |

manifest.json **必然移动**（它是这一票要补的记账本身），实测差别**只在新增的三段**：
schema / tool / bullet / conventions / timeline / physics / inputs / outputs / operators 逐段相等，
多出来的顶层键恰好 physics_inputs / settling / start_pose_feasibility，没有键消失。
另外一条独立判据（tests/test_75_preroll.py 的 ZeroZeroLeavesTheProductsAloneTest）：同一份 profile、
一次不覆写、一次显式 --preroll 0,0 ⇒ 产物字节与自检摘要行**逐字节相同**，manifest 里动的只有
physics_inputs.preroll_source（profile -> override）与算子参数里那一项。

### 7. 关节 frame 不依赖世界种子（**贴两跑对照**）

tests/test_72_joint_limit_guard.py 新增
test_the_family_stays_green_with_both_preroll_lengths_overridden_to_zero：同一份资产、同一条动作，
一次 --preroll 0,0、一次 --preroll 20,200，两条都判（平移盒口径 + 与 frame 无关的分离量口径），
**两条都绿**：

    [T72] 两跑对照：--preroll 0,0 box 最坏 0.3084 / separation 最坏 0.4916；--preroll 20,200 box 最坏 0.3327 /
          separation 最坏 0.2155（余量 1.00 单位）

也就是说"预滚让崩坏消失"不是巧合：把种子换成起始帧姿态（旧那套"按建世界那一刻的刚体世界变换反推
frame"会在这里**碰巧**给对答案的位置）之后判据仍然绿，因为 frame 是从**资产的静置变换**构造的。

### 8. 控制骨逐位（ADR-0022 起始帧契约第 3 条）

tests/test_75_preroll.py 的 test_the_control_bones_are_bit_identical_to_the_pure_fk_run：真资产 +
lamb-long 0..120 帧，--preroll 20,200 与 --physics off 两跑的 --ground-truth 行**逐字节**比较；
"控制骨"集合由 PMX 字节算出（模式 1/2 刚体的宿主 + 它们的整棵子树 + deform_after_physics 的骨）。

    [T75] 资产 miku.pmx：206 根骨里 71 根物理碰得到，135 根控制骨
    [T75] 控制骨逐位：121 帧 × 135 根骨 = 16335 个样本，不同的 0 个

反证：物理碰得到的那批骨在两跑之间必须真的不同（用例自证），否则上面的相等只是因为物理没跑。

### 9. 确定性、窗口 == 导出、覆写开关

* tests/test_15_timeline.py 新增 test_the_preroll_is_replayed_from_every_path（profile 变体
  preroll-20-200.json 从 --profile 走 —— 窗口这条路上没有 --preroll，会话的那份 profile 就是开关）：
  顺序播放 / 关掉帧缓存 / 直接跳转 / 往回擦（重建）四条路在帧 8 上逐位相同，且往回擦确实报了
  world-rewound：

      [T15] 预滚（preroll-20-200.json）四条路：帧 8 的 fingerprint = 1183e3efaf7c3506f47fd90bbe08aad12928f21a6347f567453332e9ef5e59a1
            （顺序播放/关缓存/跳转/回溯 相同）；第 0 帧 预滚开 1183e3ef... vs 关 73fefd7f...

* tests/test_75_preroll.py 的 DeterminismTest：同一输入两次 bake 的产物与 manifest **逐位相同**；
  eval_probe（同一份含预滚的 profile）的 repeat(same stepper, bit-identical after rewind) 一行是
  samples=52 differing=0 max|d|=0 rewound=yes；反证是 --shift_compare 1 必须红。
* tests/test_65_physics_in_the_window.py 新增 PrerollFaithfulnessTest：预滚开着、取**起始帧**，
  窗口 dump 与 bake --ground-truth 同一帧**逐字节相同**；反证是换成仓库那份 profile（0 + 0）时
  窗口的骨指纹必须不同：

      [T65] 预滚（preroll-20-200.json）：起始帧 4 根骨，窗口与烘焙 --ground-truth **逐字节相同**；
            窗口 [PHYSICS] world_sha256 预滚开 0613433e... vs 默认 profile 57f2fb21...

* tests/test_05_profile.py 的 PrerollOverrideTest：--preroll 7,3 在探针的两条通道里都读得到
  （值、preroll_source=override、run.preroll_steps=10、stepper_steps = steps + 10），且**不改 profile 名**；
  覆写真的进到世界里（跑 40 步预滚那一跑的最后一帧与不跑时不同）；写错的形式
  （20、20,、,、7,-1、1,2,3）点名拒绝，退出码 1；--physics off 时 --preroll 是"没有效果"的旗标
  （退出码 2，按 src/core/flag_scope.cpp 那条纪律）。

### 10. 跑了什么

* 窄跑（快档，全部失败 0 / 跳过 0）：test_73_mode2_angular_guard.py 8、test_75_preroll.py 18、
  test_72_joint_limit_guard.py 9、test_05_profile.py 28、test_15_timeline.py 33、
  test_65_physics_in_the_window.py 27。
* **整档快档**（最后一版测试文件、构建最新）：

      [INFO] tier=fast jobs=8 pattern=test_*.py 耗时=133.3s
      [RESULT] 通过 1608，失败 0，出错 0，跳过 13，未判定 0

  那 13 条跳过全部是**便携构建产物不在**那一类前置（test_03_qt_whitelist 4、test_04_crt_app_local 1、
  test_06_portable_package 6、test_69_strings_point_at_real_things 2）—— 与 ticket 02 记的是同一类，
  **没有一条 GUI 跳过**（`mmdm_gui.exe` 在场、GUI 模块 rc=0；环境变量 MMDM_QT_AUTO / QT_QPA_PLATFORM /
  MMDM_GUI_EXE 都设了）。第一次整档跑出 1 条失败（test_06_bake 的内置默认 vs 具名 profile 比较），
  重锚之后 0 失败 —— 理由见正文那些重锚条目。
* **全量档没跑**（tech lead 串行化，避免负载下的假红）：这一条的验收留给他。

### 11. 没做 / 留给别的票

* **ticket 05（把预滚默认打开）**：请用第 4 节那张表选长度，不要直接照搬 20 + 20；本票按硬规则没动
  任何 profile 默认值。
* **物理崩坏 07（稳态角残留）**：它原来是 tests/test_73_mode2_angular_guard.py 整支判据的"红"，现在
  那份文件只判起始暂态那半并**量**稳态那半。而且实测：预滚 20,200 那一跑的稳态越界样本是 **0 个**
  —— 也就是说那条稳态残留是在"旧起始语义"下量的，预滚打开后不复现。07 的判据怎么重锚由 tech lead
  定（本票没有替它做决定，只把数放在这里）。
* 收敛诊断**不进任何判据**、也不自动延长预滚（那是 ADR-0022 的明确选择）。
