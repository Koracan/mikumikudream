# 物理 profile

物理 profile 是具名文件：一份产物的可复现性靠它记下来的那一份说话。随仓库发布的 `profiles/stable.json` 也是
`--profile` 的默认值。字段名、取值域与「缺一格就拒绝」的严格性在 `src/core/physics_profile.h` 与
`src/physics/physics_profile_load.cpp`；每一格落到 Bullet 的哪个成员在
`src/physics/bullet_physics_stepper_assembly.cpp`；预滚那四格与重力这一格的语义在
`docs/glossary/physics-time.md`。重力不在档位里，它是文档那一格，profile 写了这一键只是一次导入，所以它是
唯一可以不写的字段。本文只记这三处读不出来的东西。

## `--profile` 怎么找

值既可以是名字也可以是路径：

- 带路径分隔符 = 路径，必须是存在的文件：拼错不许退回内置默认。
- `$MMDM_PROFILES_DIR/<name>.json`。
- `<exe 目录>/../profiles/<name>.json` —— 于是从 `build/` 里跑也找得到仓库根的那一份。
- 只有 `builtin` / `stable` / `builtin-mmd` 落到编译进来的那一份（数值与 `stable.json` 相同）。别的名字找不到就
  按名字拒绝：一次跑的结果只能由真的读过的那份文件解释。

`none` 不是 profile，那是「这个会话不跑物理」。

## 不归 profile 管的两件

- 每个 PMX 刚体自己的阻尼（`linear_damping` / `angular_damping`）是资产作者的决定，profile 不替他选。越界值被
  Bullet 夹到 [0,1]，每夹一次发一条写明后果的 `[WARN]`。
- `m_additionalAngularDampingFactor`：2.76 的 `applyDamping` 根本不读它，所以 profile 里没有这一格。

## 为什么 stable 是这几个数

数值读 `stable.json`，这里只记读不出来的：

- 全部显式写下来，不吃 Bullet 的引擎默认值：引擎默认是别人随时会改的副本，写在这里才是我们的。
- 重力、30fps、N=2（dt = 1/60）是 MMD 的约定，所以与 MMD 自己的物理频率一致。
- 关掉休眠：MMD/saba 的口径是物理骨永远活着，否则链条与头发在低速时卡住不动。两个阈值仍取 saba 的值 —— 谁把
  休眠打开，它们立刻决定结果。
- `split_impulse = false`：实测 true/false 在现有样机上没有可测差异，没有证据就不偏离引擎默认。
- `joints.disable_collisions_between_linked_bodies = true`：`chain-hang` 的锚点球与第一节胶囊在初始姿态已经
  互相穿透，让被关节连起来的刚体继续互撞会把链条推到抖且不收敛。它会改变结果，所以进 profile 而不是藏进代码。

## 改 profile / 改 `--substeps`

`--substeps` 只能取 `substeps.allowed` 里的值：子步数决定离散化，随便取会让结果无法与任何已记录的读数比较。
它也不与附加阻尼复合 —— 低速死区那一支每步乘一次 `additional_damping.factor`（不是 `pow(factor, dt)`），N 越大
同一帧被命中的次数越多；只有纯阻尼那一支走 `pow(1-d, dt)`，可精确复合。
