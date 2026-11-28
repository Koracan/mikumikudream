# 物理 profile

物理 profile 是**具名文件**：步长/子步数/求解器迭代/睡眠阈值/附加阻尼从这里读，不吃 Bullet 的引擎默认值
（plan §10.1 的清单）。预滚那四格在这里只是默认：工程文件可以整份覆写（见下表 `preroll` 那两行）。`profiles/stable.json` 是随仓库发布的具名 profile，也是 `--profile` 的默认值。

## 定位顺序（`--profile` 的值既可以是名字也可以是路径）

| 顺序 | 规则 | 命中时的日志 |
|---|---|---|
| ① | 值本身是一个**存在的文件路径** | `[INFO] physics profile: <绝对路径>` |
| ② | `$MMDM_PROFILES_DIR/<name>.json` | `[INFO] physics profile: <$MMDM_PROFILES_DIR>/<name>.json` |
| ③ | `<mmdm.exe 所在目录>/../profiles/<name>.json` | `[INFO] physics profile: <该路径>`（从 build/ 里跑就是仓库根的 profiles/） |
| ④ | 内置默认（编译进来的常量，数值与 stable.json 相同） | `[WARN] … using the built-in default, NOT a named profile …` |

③ 让「从别的目录、用绝对路径调 mmdm.exe」也能找到仓库里的 profiles/；② 给打包/测试用。
④ 一定会发 `[WARN]`：结果只能由二进制解释，不能由仓库里的具名文件解释。

profile 文件是**严格**的：下面每个字段都必须出现（缺一个就报错退出，不许静默吃默认值），未知的键会发
`[WARN]`（提示拼写错误）。字段名的拼写就是契约。唯一的例外是 `gravity`：它不是档位的参数，而是**导入**
（见下表），可以整格不写。

profile 里没有散文：每个字段都只装数值或标识，说明写在本文档里。

## 字段 → Bullet 2.76 成员 → 引擎默认值

| stable.json 里的字段 | Bullet 2.76 的成员 / 调用 | 引擎默认 | 说明 |
|---|---|---|---|
| `frame_rate` | 无（我们自己算 dt） | — | 时间轴帧率，30fps（`docs/glossary/physics-time.md`）。dt = 1/(frame_rate × N) |
| `substeps.default` / `substeps.allowed` | 无（我们自己算 dt） | — | 每帧子步数 N。每子步调 `stepSimulation(dt, 1, dt)`，dt = 1/(30N) |
| `gravity` | `btDiscreteDynamicsWorld::setGravity` | `(0,-9.8,0)`（Bullet） | **不是档位自己的参数**：重力是文档（工程文件）里那一格，MMD 单位下是 `(0,-98,0)`（1 单位 ≈ 8cm，按它的单位写成 9.8×10）。档位文件写了这一键，就是换到它时把这份设置导入文档那一格（一道写门、一格、一步；与文档已有那一格相同时不落步）；没写就是不动文档那一格，工程文件自带的那一格也从不被覆盖 |
| `solver.iterations` | `btContactSolverInfo::m_numIterations` | `10` | 顺序冲量求解器的迭代次数 |
| `solver.split_impulse` | `btContactSolverInfo::m_splitImpulse` | `false` | 分裂冲量：把「穿透修正」从速度里分出来，接触更稳、不会因为 Baumgarte 项弹跳 |
| `solver.split_impulse_penetration_threshold` | `btContactSolverInfo::m_splitImpulsePenetrationThreshold` | `-0.02` | 只有穿透深度小于这个值才用分裂冲量 |
| `erp` | `btContactSolverInfo::m_erp` | `0.2` | Baumgarte 系数 |
| `erp2` | `btContactSolverInfo::m_erp2` | `0.1` | 分裂冲量那条路用的 ERP |
| `sleeping.linear_threshold` | `btRigidBodyConstructionInfo::m_linearSleepingThreshold` → `btRigidBody::m_linearSleepingThreshold` | `0.8` | 休眠的线速度阈值（saba 用 0.01） |
| `sleeping.angular_threshold_deg` | `m_angularSleepingThreshold`（弧度，profile 里写**度**便于人读） | `1.0`（弧度） | 休眠的角速度阈值（saba 用 radians(0.1)） |
| `sleeping.disable_deactivation` | `btCollisionObject::setActivationState(DISABLE_DEACTIVATION)` | 未设置（会休眠；`gDeactivationTime=2s`） | MMD/saba 关掉休眠：不让刚体在低速时被冻结（否则链条/头发会「卡住不动」） |
| `additional_damping.enabled` | `m_additionalDamping` | `false` | **引擎默认是关闭的**，而这套低速死区正是「MMD 的头发会停下来」的机制 |
| `additional_damping.factor` | `m_additionalDampingFactor` | `0.005` | 低速时每步把速度乘这个数（每步一次 → 与 N 不可复合） |
| `additional_damping.linear_threshold_sqr` | `m_additionalLinearDampingThresholdSqr` | `0.01` | 线速度平方的低速死区阈值 |
| `additional_damping.angular_threshold_sqr` | `m_additionalAngularDampingThresholdSqr` | `0.01` | 角速度平方的低速死区阈值 |
| `joints.disable_collisions_between_linked_bodies` | `btDiscreteDynamicsWorld::addConstraint(c, disableCollisionsBetweenLinkedBodies)` | `false` | 由关节连起来的两个刚体要不要互相碰撞。**这一项会改变结果**，所以也必须显式（见下） |
| `preroll.seed` | 无（同上） | — | 预滚的起点（这里是**默认**，工程那一格可以整份覆写），三个名字之一：`rest`（每份模型站在自己文件里的原点，骨全在静置）、`stance`（整份静置被这份模型的参照系搬一遍——承载站位的**Master 骨**在起始帧的姿态乘它在静置的逆，Master 骨按名字认标准骨架那一根，没有就取根骨，连根骨都没有则参照系是单位）、`start_frame_pose`（直接种在起始帧的姿态上，只有保持段）。必填；它是**这一个**名字，不认识的拼法按名字拒绝 |
| `preroll.blend_steps` / `preroll.hold_steps` | 无（世界**初始化**的过程，不是 Bullet 参数） | — | 可见范围之前先"沉下来"的两段长度，单位是**物理步**（不是帧）：混合（起点 → 动作在起始帧的姿态）+ 保持（控制骨完全不动）。`0` + `0` 表示关闭；起点是 `start_frame_pose` 时混合步数按零读（没有可扫的东西）。这里写的是**默认**：工程文件那一格写了，生效值就是工程那一份，来源记作 `document` |
| `preroll.curve_x1` / `_y1` / `_x2` / `_y2` | 无（同上） | — | 混合段里进度怎么走（同样是默认，工程那一格可以整份覆写）：与键的插值曲线**同一种表示**（四个 0..127 的整数）、**同一个求值器**。四个都是必填的整数，缺一个就按名字拒绝；`53, 0, 74, 127` 是仓储里那一条的取值（两端速度为零、缓入缓出），而它与其它取值一样只改速度形状、不改路径（逐骨的直线与最短弧）与保持段。`0` + `0` 时它不参与 |

引擎里还有两个**没有被 profile 覆盖**、但会参与 `applyDamping` 的成员，一并说明：

- `m_additionalAngularDampingFactor`（默认 `0.01`）：2.76 的 `applyDamping` **根本没用它**
  （用的是 `m_additionalDampingFactor`），是个死字段 —— 所以 profile 里没有它。
- `m_linearDamping`/`m_angularDamping` 本身不属于 profile：它们是**每个 PMX 刚体自己的值**
  （`RigidBody::linear_damping`/`angular_damping`），profile 不能替资产作者决定。
  越界值由 `btRigidBody::setDamping` 夹到 [0,1]（`btRigidBody.cpp:149-153`），我们每夹一次发一条
  **写明后果**的 `[WARN]`。
- 合法性判定（`applyDamping` 的第 3/4 条规则）把 `m_linearDamping`/`m_angularDamping` 当成速度阈值用：
  `|v| < linear_damping` 时额外每步减 0.005（或直接清零）。所以「阻尼 = 1.0」既让速度每步归零，
  又让这条规则永远触发。

## 为什么 stable 这套参数

- **gravity / frame_rate / substeps**：MMD 约定（-98 重力——这一格属于文档，档位只是把它导进去、30fps、N=2 即 dt=1/60，等于 MMD 自己的物理频率）。
- **additional_damping 打开、factor/阈值取引擎默认值**：MMD 的实现是「打开附加阻尼、数值吃引擎默认」；
  打开是必须的（引擎默认是关的），数值我们显式抄下来而不是藏在引擎里。
- **sleeping = (0.01, 0.1°, 关掉休眠)**：与 saba/MMD 一致。关掉休眠后这两个阈值只在
  `WANTS_DEACTIVATION` 那条路上有意义（我们要的是「物理骨骼永远活着」），但**仍然显式写出来**：
  一旦有人把 `disable_deactivation` 改成 false，阈值立刻决定结果。
- **solver = (10 迭代, split_impulse=false, 阈值 -0.02, erp 0.2, erp2 0.1)**：全部是 Bullet 2.76 的引擎默认值，
  但都**显式写出来**。为什么不用 split_impulse=true：本票实测 true/false 在现有样机上**没有可测差异**
  （单刚体下落的落点/末速、链条的落点都相同到打印精度）——没有证据就不偏离引擎默认。
  `erp2` 只有 split_impulse 打开时才被用。
- **joints.disable_collisions_between_linked_bodies = true**：`chain-hang` 的锚点球与第一节胶囊在初始姿态
  就已经互相穿透，若让被关节连起来的两个刚体继续互相碰撞，BTH 会把它们互相推开（实测链条抖动、位置不收敛）。
  关掉「被关节连起来的刚体之间的碰撞」是 Bullet 给这种情形准备的开关；它与 saba 的做法不同
  （saba 用默认 false），是会改变结果的语义，所以进 profile 而不是藏进代码。

## 改 profile / 改 --substeps 的注意

- `--substeps` 必须是 `substeps.allowed` 里的值（1/2/4）：子步数决定物理离散化，随便取值会让结果无法与
  任何已记录的结果比较。要别的值就改 profile（改了要连同 manifest 一起记）。
- 附加阻尼与子步数 N **不可复合**：btRigidBody::applyDamping 的低速死区那一支每步把速度乘一次
  `additional_damping.factor`（不是 `pow(factor, dt)`），所以同一帧里 N 越大、死区被命中的次数越多，
  一帧的减速结果随 N 改变；纯阻尼走 `pow(1-d, dt)`，才可精确复合。所以 `--substeps 1` 与 `--substeps 2`
  的逐帧结果本来就不该相同；相同的是「模拟的总时长」。
