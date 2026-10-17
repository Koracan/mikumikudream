# 02: 测试样机生成器

**What to build:** 一条命令生成整套极小测试样机（模型 + 动作），后续所有票的回归测试都建立在它们之上。样机由代码写死，因此可以进仓库、可以随代码演进。

**Blocked by:** 01

**Status:** done

- [x] 一条命令生成全部样机，产物放在仓库内可版本化的位置
- [x] 样机集合：单刚体下落、单关节摆动、链式下垂、单条腿 IK、付与链、多模型碰撞对
- [x] 每个样机能被我们自己的读取路径读回，且骨骼层级、刚体、关节、付与、顶点数与写入时逐字段一致
- [x] 另有一个字段级畸变文件，用于触发解析失败与警告路径
- [x] 每个样机的用途在其文件头的说明里写清楚

## Comments

**分支:** `t02-fixtures`（4 个提交，每个都是一个绿点）

- `t02a` `0965002` —— `src/io/` 文件级结构体 + VMD 写侧（真实贝塞尔四条曲线、CP932 15 字节按字节截断、整数帧）+ 自检程序
- `t02b` `26c7504` —— PMX 写侧（2.0/2.1，含软体段）+ `src/fixtures/probe.*` 独立字节校验器
- `t02c` `87d5029` —— 7 类样机 + 3 份畸变样本 + `generate_fixtures` 算子（写后自校验）
- `t02d` `4110b43` —— `assets/fixtures/` 落盘（含 manifest.json 与 README 表格）、`.gitattributes`、`tests/test_02_fixtures.py`

**验收命令与实测结果**（全部在 `.dsh/wt/t02` 里跑的）：

```
cmd /c tools\test.bat                     -> TEST=0, Ran 19 tests, OK（票 01 的 11 个 + 本票 8 个）
build\mmdm_io_selftest.exe <dir>          -> 65 OK, 0 FAIL（VMD 58 + PMX 7，含截断/确定性/语义检查）
build\mmdm.exe generate_fixtures --output-dir assets/fixtures
                                          -> 19 行 [OK]，0 行 [FAIL]
diff -r <dir-a> <dir-b>                   -> 干净（两次生成逐位相同）
```

- 样机清单（每个 PMX 的用途同时写在它的 comment 字段、manifest.json 与 assets/fixtures/README.md）：
  `single-body-drop`（3 骨骼/2 刚体）、`single-joint-pendulum`（4/2/1 关节）、`chain-hang`（7/6/5 关节）、
  `single-leg-ik`（6/0，IK + 角度限制）、`append-chain`（5/0，旋转付与 0.6 + 位置付与 0.35 + 超长骨名截断）、
  `collision-pair`（两份 PMX + 一份 VMD，2+2 刚体）、`pmx21-soft-body`（2.1：软体 + Flip + Impulse + 2 个追加 UV）。
- 畸变样本：`malformed/truncated-bone.pmx`（骨骼段中间截断）、`malformed/bad-bone-ref.pmx`（刚体指向不存在的骨骼）、
  `malformed/bad-vmd-counts.vmd`（键数与字节不符）。三者都由校验器按预期拒绝并给出理由（不是崩溃）。
- 分层契约：`src/io/` 只有文件级结构体（不依赖内部场景模型），VMD 结构体注释里明确写了 ADR-0004 的边界。

**与 plan 的偏离：**

1. plan §5 的算子表里 `generate_fixtures` 只有 `--output-dir`；本票严格遵守，没有加参数。
   为达成「畸变文件必须被字节解析器报错」这条验收，畸变样本在**同一条命令里**生成并当场断言（打印
   `[OK] malformed/... rejected as expected: <理由>`），因此不需要额外的算子或参数。
2. 顺手在 `assets/fixtures/.gitattributes` 里把 `*.pmx` / `*.vmd` 标成 `binary`（`-text`），`manifest.json`/`README.md` 标 `-text`：
   `core.autocrlf=true` 会在入库/checkout 时改字节，票 03 拿 manifest 的 sha256 对账就会全错。
   该文件只作用于 `assets/fixtures/` 目录，没有碰顶层 `.gitattributes`（不存在）或 `.gitignore`。
3. 校验器落在 `src/fixtures/probe.*`（本票自己的目录），`src/io/selftest/` 里的自检程序链接它；
   这样写侧与校验侧是两套独立实现，且没有第二份解析器副本。
4. 写侧**不写** SDEF/QDEF 蒙皮与材质形态（type 8）：写侧报错而不是静默降级；票 03 的读侧需要时再补。

**字节布局的实证**（写在 `src/io/README.md`）：

- 真实模型 `（已移除的本机第三方见证现场）`（（体积数字按政策移除） / （数量按政策移除））按本票的 PMX 布局从字节 0 走到末尾 `（比率数字按政策移除） OK`；
- 真实 MMD 产物 `（已移除的本机第三方见证现场）`（（数字按政策移除） 个骨骼键）用于实证 （体积数字按政策移除）插值块布局：默认曲线按本票的 4x（数量按政策移除）公式逐字节复现。


**从版本库 checkout 出来的树上的复验**（`core.autocrlf=true`，二进制产物最容易被它改掉）：

```
git worktree add --detach <abs> 4110b43
cd <abs> && cmd /c tools\test.bat        -> TEST=0, Ran 19 tests, OK
cd <abs> && build\mmdm_io_selftest.exe   -> 65 OK, 0 FAIL
for f in assets/fixtures/**; do git cat-file blob HEAD:$f | cmp - $f; done
                                          -> 18/18 BLOB-OK（checkout 出来的字节与提交里的 blob 完全一致）
python: manifest.json 的 15 条 sha256 与 checkout 出来的文件 -> 0 mismatches
```

证明 `.gitattributes` 的 `-text` 起了作用：`*.pmx` / `*.vmd` 入库与 checkout 都没有换行转换，
票 03 可以放心拿 manifest.json 的 sha256 对账。


### 补丁 1：软体段索引宽度缺陷（集成期由票 03 抓到，已修）

**症状**：`pmx21-soft-body.pmx` 对第三方解析器来说是坏的 —— nanoem「consumed only 2927 of 2944」。
**根因**：写侧在 `put_soft_body` 里把软体的 `material_index` 硬编码成 4 字节，而头部声明
`material_index_size = 1`（文件自相矛盾）。
**修复**（`1057d4a`，本票分支）：

- `src/io/pmx_file.cpp:279` 改为 `w.index(body.material_index, w.setting.material_index_size, ...)`。
- **同类审计**（写侧所有变宽索引字段，全部走 `w.index(...)` + 头部声明的宽度）：
  - 顶点蒙皮骨骼索引 `pmx_file.cpp:77/80/81/86`（BDEF1/2/4）
  - 材质纹理/toon 索引 `108/109/115`
  - 骨骼 parent/tail/付与親/IK 目标/IK 链接 `126/130/135/145/151`
  - 形态索引 `172`(group)、`179`(vertex)、`186`(bone)、`198`(uv)、`205`(flip)、`212`(impulse)
  - 显示枠元素 `232`(骨)、`234`(形态)
  - 刚体骨 `242`、关节两端刚体 `261/262`、软体 `material_index` 279、软体 anchor `315/316`、pinned `321`
  - 面索引 `370`、头部宽度字段本身 `349`
  - `texture_index_size=1` 而材质只引用 1 个纹理是**正常的**，未改。
- **校验器不再共享写侧假设**：`src/fixtures/probe.cpp` 的软体 `material_index` 也改成按头部声明解析，
  并且解析结束强制 `offset == length`（读完必须刚好到文件尾）。
- **负向样机（回归锁）**，两者都必须被校验器拒绝（已实测）：
  - `malformed/width-mismatch.pmx`：头部把 `material_index_size` 声明成 4、字段只写 1 字节 →
    `at byte 2940 (soft_bodies[0].pin_vertex): needs 2 bytes but only 1 of 2941 remain`；
  - `malformed/old-soft-body-width-bug.pmx`：**修复前的缺陷形状**（声明 1 字节、实际写 4 字节）→
    `at byte 2923 (soft_bodies[0].anchor_count): unreasonable`。
  后者就是「校验器真的会失败」的证明：同样的字节形状在修复后必然报错，不会再永远绿。
- **端到端交叉验证**（用票 03 树里的 `mmdm inspect`，底层是 nanoem）：
  - 旧文件（`4110b43`）：`[FAIL] ... nanoem consumed only 2927 of 2944 bytes`（复现集成期的失败）
  - 新文件（`1057d4a`）：读完 2941 字节，`soft_bodies[0]` = `material 0, group 1, mask 65535, cluster_count 3,
    total_mass 1, margin 0.01, anchor_count 2, pinned_vertex_count 2`，与 spec 逐字段一致；
    并按票 03 的要求发出 `pmx21.soft_body` / `pmx21.flip_morph` / `pmx21.impulse_morph` 三条警告。

### 补丁 2：相机轨与 IK 开关键（票 03 的实测缺口）

- **每一份 VMD 现在都有 3 个相机关键帧**（帧 0 / 中间帧 / 末帧，按 fixture 的末帧取中：30 帧的样机是 0/15/30，
  60 帧的是 0/30/60）。位置与旋转都随帧变化；中段键用**非默认**距离 `-40.0` 与视野角 `45`；
  相机键的 24 字节插值块（6 条曲线 x 4 字节，与骨骼的 64 字节滑动块结构不同）在多个通道上非默认值。
  被断言的具体是 `collision-pair.vmd`：帧号 `[0, 15, 30]`、距离 `-40.0`、视野角 `45`、插值块 != 默认块。
- **帧 0 的 IK 关闭键**：`single-leg-ik.vmd` 是「帧 0 关 → 帧 15 开 → 帧 30 关」（正是票 06 烘焙要写的形状）；
  其余每份 VMD 也都有 IK 键（帧 0 开 + 末帧关）。
- `manifest.json` 的每份 VMD 条目新增 `key_frames`（bone/morph/camera/ik 的帧号列表），
  `assets/fixtures/README.md` 的表格也多了「关键帧」一列 —— 读侧可以直接对帧号列表断言。
- 测试 `tests/test_02_fixtures.py` 用 **Python 直接按字节**解析 VMD 的相机/IK 段做逐字段断言
  （不经过 C++ 校验器），并校验解析结束时恰好读完文件。

**本补丁之后的验收（`1057d4a`）**：

```
cmd /c tools\test.bat                  -> TEST=0, Ran 22 tests, OK
mmdm generate_fixtures --output-dir assets/fixtures -> 21 行 [OK]，0 行 [FAIL]
git worktree add --detach <abs> 1057d4a && 在那棵树里：
  cmd /c tools\test.bat                -> Ran 22 tests, OK
  build\mmdm_io_selftest.exe           -> 65 OK, 0 FAIL
  git cat-file blob HEAD:<f> | cmp - <f> -> 20 个二进制产物 0 mismatch（core.autocrlf=true）
  manifest.json 的 sha256 对账            -> 0 mismatch（15 个条目前缀 + 5 份畸变）
```


## Comments（返工 t02b：把样机修到「能验它承诺的事」，2026-xx 集成期）

**分支** `t02b-fixture-rework`（基于 `impl/cli-bake-pipeline` 的 `19426ef`）。
**段**：`16d8e12`（代码 + 全部样机与 manifest 重生成）、一次票面/措辞修正提交（`f.purpose` 改准 +
  本文件：manifest.json 的 sha256 从 `3cefd791…` 推到 `76d73a34…`，因为 purpose 既进 PMX 注释也进 manifest/README）。
  段 sha 见 `git log --oneline`。

派单来源：plan §15.2 的票 02 三条返工项 + tech lead 追加的 ①（single-body-drop 把集成测试弄红）。

### 修前 / 修后实测（全部是本机实测，命令写在每段里）

| 项 | 修前 | 修后 |
|---|---|---|
| ① H1 `final_velocity_converged`（single-body-drop，bake 0..30 + report） | **FAIL** 末段相对速度 **18.8965045**（阈值 0.5） | **PASS** **0.000723282785** |
| ① H1 `final_segment_peak_absolute_speed`（绝对口径） | 19.9668814 | **0.701074007**（> 0.5，整机仍在绝对空间里动） |
| ① H1 `max_displacement` | **FAIL** 7.63817052（阈值 5） | **PASS** 0.699999988 |
| ① H1 其余判据 | 5/7 通过 | **7/7 通过**（max_pen 0.0251668841、persist 0） |
| ① 静置姿态对照（`bake` 不带 --motion，0..40） | 末段 2.91e-05（票 08b 记录） | **1.85326513e-05**，PASS |
| ② BDEF4 静置蒙皮残差（`dump_bones --vertices` vs PMX 原始顶点，7 份样机） | max **0.028284** / mean **0.008047**（= 0.1·\|p\|） | max **2e-08** / mean **0** |
| ③ chain-hang 铰链类型字节 | **6**（nanoem 归一成 −1；票 03「类型字节原样保留」在 6 上不成立） | **5**（hinge，规范内） |
| ③ collision-pair 滑块类型字节 | 5（规范是 4） | **4**（slider） |
| ③ `[WARN] … type byte is unavailable` | chain-hang 上 1 条 | **0 条**（关节字节全落在 0..5） |
| ④ single-joint-pendulum：150 帧末位置 | 整体落到 y = **−1207.9161**，"摆"压根没摆（rod-tip 夹角全程 0.00022 rad） | 摆得起来：23 次变向、摆长 0.4265~0.4432（解析 0.424264）、半周期 **6~7 帧**（解析周期 12.7）、振幅 0.2808→0.1884 衰减 |
| ④ collision-pair：两块中心距 / 跨实例流形 | **1.0000**（出厂碰不到，票 05 得把 B 平移 −0.85 才撞上）/ 流形只来自两个锚球 | **0.2000**（重叠 0.10）⇒ 出厂即碰撞：`peak_cross_model_manifolds` **2**、A 的方块被推开 **0.044** |
| ④ chain-hang：末 60 帧位置范围 / 平均速度 | **0.0366**（リンク1，粘滑极限环，永不静止）/ 平均 0.11、峰值 2.15 单位/帧 | 位置范围 **0.000000**（精确静止），下垂 **0.030~0.253** |
| manifest.json sha256 | `2f415986f7e37439f52addd2479cf14e3c97f5f5ea3e365958b236ee78ea57d8` | `76d73a344c6141e2ca43b52b6893f721fbe65330a2ddf3e0fbff4def70158f32` |

**15 份 fixture 里 14 份字节变了**（BDEF4 权重改到所有 make_tube 产出的顶点上），唯一没变的是
`collision-pair.vmd`、`append-chain.vmd` 等未改动作的 VMD；`single-body-drop.vmd` 是唯一动作重写的。

### ① 的处置说明（这里有一条**数学上**的硬约束，请先看这段）

H1 的「会停」判据是**相对根骨**的：`relative = |(p[f-1] - p[f]) + (root[f] - root[f-1])| * fps`。
由此可直接推出：只要某个刚体在**绝对空间**里静止，它的相对速度就**恰好等于**根骨速度。所以
「相对末段速度 < 0.5」与「绝对末段峰值 > 0.5」同时成立，**只能**在整机（含地面）一起刚体平移时发生 ——
「地面在世界里绝对静止」这件事与票 08b 的这一对断言不可能共存。

**口径（tech lead 裁定要求记账）**：这个样机的地面**不是**"在世界系里静止"，而是"与根骨刚性绑定、
**在骨架参照系内静止**"。这两句话在物理上不是一回事，而这条区别恰好就是这个样机与这条判据要表达的东西 ——
所以 `f.purpose` 与 `notes` 里都按后者写，不许读成"世界系里不动"。

因此"地面静止"落地成两条**构造**事实（不是物理的巧合，也不是物理读错姿态）：
1. 地面骨 `地面` 是 `全ての親` 的直接子骨、局部原点恰好 `(0,0,0)` ⇒ `ground_bone_world ≡ root_world`
   是恒等式；地面刚体的偏移是常量 ⇒ 地面刚体的世界变换 = `root_world * 常量`。
2. 动作只有平移分量（旋转是单位四元数）⇒ 平台永不倾斜。

方向与量级的实测（同一 bake 0..30 + report）：

| 动作 | 末段相对速度 | 绝对末段峰值 | 结果 |
|---|---|---|---|
| 原样：(0,−1,0.5) + 30° 旋转 | 18.8965 | 19.9669 | FAIL（原缺陷） |
| 去掉旋转、整机下移 (0,−1,0.5) | 1.5598 | 2.4774 | FAIL：平台一边下移一边"跑掉"，落体每帧丢接触再追上来（5 帧极限环） |
| 纯水平滑动 1.2（球） | 1.3925 | 1.8398 | FAIL：球先滑后滚，无滑动之后摩擦力消失，永远停在 v_center = (2/7)·V_平台（实测比值 0.286） |
| 纯水平滑动 0.8（立方体） | 0.9974 | 1.3852 | FAIL：接触反复"重新落座"，末帧抖到 0.997 |
| **竖直向上 0.7（线性）** | **0.000723** | **0.701074** | **PASS（七条全绿）** |

竖直向上能成立的原因：地面朝落体走，接触始终受压，落体落上去就被托住；绝对末段速度 0.70 就是整机的
平移速度。**未能做到 > 1 的绝对末段速度**：实测 `y ≥ 0.85` 时落体被平台顶飞，末段相对速度回到 1.4~1.6
（FAIL），`y ≤ 0.8` 才稳 —— 窗口是 [0.55, 0.8]，取 **0.70**（绝对侧 40% 余量、相对侧 690× 余量）。
首版试过缓入曲线让落体先砸在近乎静止的地面上（穿透深度读数能到 0.195），但收敛直接没了
（末段相对速度 1.6~2.3），所以最终用默认（线性）曲线。

### ④ 的处置说明

* **single-joint-pendulum**：原样机是"两个动态刚体用 P2P 互相钉住、没有支点、没有初速" ⇒ 整体自由落体。
  现在 `支点` 是模式 0 的静态球刚体（质量 0），**一个** P2P 把 `棒` 钉在它上面，摆线从 45° 静止释放。
  末端骨 `先端` **不再挂刚体**（作为 `棒` 的子骨刚性跟随）—— 这是"单摆"而不是双摆，周期有解析对照。
* **collision-pair**：B 的方块 1.0 → 0.20；B 的锥形关节帧也从"缺省 (0,0,0)"改成落在方块中心
  （修前 B 的方块其实会绕着模型原点摆下去，实测落到 y = −1.02）。
* **chain-hang**：刚度 100 从 X 轴挪到**受载的 Y 轴**（20000，与合成的 `chain-clean` 同量级），
  平移限位 ±0.01 → ±0.05，角度刚度 10 只在 X → 100 三轴，质量 0.5 → 0.1。
  注意：`chain-clean` 合成场景已经证明这套参数会让**位置**精确静止，但 Bullet 2.76 的 6DOF 弹簧
  用"目标速度 = (fps/迭代数)·刚度·位移"实现，静止时**报告出来的速度读数不为 0**（chain-clean 自己
  末 60 帧平均速度 0.10~0.56 而位置范围恰好 0.000000）。所以"收敛"这条只能用**位置范围**证，
  不能用速度读数证 —— 见下面的红条清单第 2 条。

### 我打破了别的票的测试：11 条（**都没有改它们的测试**，按你的要求只给清单）

同一个 commit 前基线（`19426ef`）本来就是 11 条红（全部来自票 08 的 H1/H2/e2e，都是 ① 造成的）。
修完之后那 11 条**全绿**，另外 **11 条新的红**，逐条分类：

**（a）"旧数字过期"—— 断言钉的是被修掉的那个缺陷/旧读数，语义没变**

1. `test_05_physics.ChainHangTest.test_joint_types_are_reported_and_unknown_ones_warn`
   —— 它断言"恰好 1 根关节的类型字节认不出（−1）"。③ 修好之后字节是 5（规范内），未知 0 根。**这正是本票要修的东西**。
2. `test_05_physics.ChainHangTest.test_late_window_is_slow_and_positionally_stable`
   —— `sum(vs)/len(vs) < 0.3` 用**速度读数**当收敛代理；新形状下位置范围是 0.000000 而速度读数 0.5167。
   这是 Bullet 2.76 6DOF 弹簧的已知读数（合成的 `chain-clean` 同样 0.563）。**建议票 05 改成断言末段位置范围**。
3. `test_05_physics.ChainHangTest.test_links_hang_and_droop_instead_of_falling`
   —— `|y1−y0| < 0.25`，新下垂 0.25337（5 个关节 x 0.05 限位）。旧数字来自粘滑极限环，不是设计意图。
4. `test_05_profile.SubstepsTest.test_substeps_really_change_the_result`
   —— `finals[n][4] > 0.1`，实测 0.0886（子步数仍然改变结果，只是幅度小了）。
5. `test_06_bake.TestBakeOutputs.test_physics_profile_changes_the_artifact`
   —— 它断言"给 profile 与不给烘出的 VMD 在帧 40 不同"（单摆 0..40）；现在帧 6 就不同了，帧 40 反而相同。
   物理与空实现仍然**必须不同**（这条判据还成立），只是最早分歧点前移。
6. `test_08_h1.H1ThresholdControlsTest.test_converge_limit`
   —— `--converge-limit 0.01` 不再能判红（末段 0.000723 < 0.01）。**这是 ① 修好的直接后果**。
7. `test_08_h1.H1ThresholdControlsTest.test_persistent_penetration`
   —— `--penetration-tolerance 0.001 --persistent-frames 2` 不再判红：最长连续穿透帧 3 → **2**（= 限位，判 PASS）。
   落地穿透从 0.1789 变成 0.0252（整机向上平移让相对冲击更软：平台迎上来，不是逃走）。

**（b）"样机修好后原来的断言前提不再成立"（如实说明，我没有删掉任何一条）**

8. `test_05_physics.CollisionAcrossInstancesTest.test_offset_pair_of_blocks_really_collides`
   —— 它的前提是"出厂碰不到，把 B 平移 −0.85 才撞上"；现在出厂就重叠，再平移 −0.85 反而推远了。
   这条要改成**直接验出厂位置的碰撞**（实测跨实例流形 2、A 被推开 0.044，比原来的 0.0029 强 15 倍）。
9. `test_05_physics.CollisionAcrossInstancesTest.test_shipped_fixture_pair_is_in_one_world_but_the_blocks_cannot_reach_each_other`
   —— 名字里就写着"碰不到"：它断言的正是本票要修的缺陷（A 的方块被推开 0.0257 > 1e-4）。
10. `test_05_physics.PendulumTest.test_fixture_pendulum_holds_the_joint_but_has_nothing_to_swing_about`
    —— 它按名字取 `先端` 的刚体；单摆改造后 `先端` 只有骨、没有刚体（`body_of` 直接报错）。
    **这条测试的整个存在理由（"这个样机没有支点、摆不起来"）已经被修掉了**，建议整条删除或改写成
    「单摆会摆、周期 ≈ 12.7 帧、振幅衰减」。
11. `test_07_export_abc.ExportAbcFixtureTest.test_rest_pose_vertices_are_exact_on_the_fixture`
    —— 它断言的观测是"样机的 BDEF4 顶点恰好是原始顶点的 1.1 倍"（`max(scaled) ≈ 0.1`）。
    ② 修好之后这个倍数不存在了（实测 0）。**这条锚点下一层（"导出顶点 == 资产原始顶点"）现在是绿的**，
    但"1.1 倍"那半条必须删掉，否则它会一直红。

**票 11 的测试全部保持绿**，包括 `test_rest_pose_skinning_on_the_fixtures_observes_the_bdef4_weight_sum`
—— 它在注释里就写了"样机改好之后这条会自己变绿（阈值 1e-4）"，现在它从 skip 变成真的断言并通过。
票 11 里那条"地面刚体跟着宿主骨动"（`bone_delta > 0.5`）也仍然成立。

### 偏离与未证项（tech lead 裁定：以下四条**留在票面记账**，不许静默丢弃）

* **已知偏离 1／末段速度的量级**：① 的目标是"末段速度回到 1e-5 量级"，实测 **7.2e-04**（阈值 0.5）。
  限制来自"移动平台"这件事本身：整机平移被离散化（帧间位置差是 0.7/30 的浮点结果），
  落体与地面的接触还有 ~2e-4 量级的抖动。量级上比阈值低 690 倍，但**不是** 1e-5。
* **已知偏离 2／绝对末段峰值只能到 0.70**：< 0.8 是这份样机的稳定性上限（`y ≥ 0.85` 时落体被上升的
  平台顶飞、相对速度回到 1.4~1.6 判红，上面表里有实测）。所以从"相对 vs 绝对"这条对照里
  **看不出"高速整机"的情形**；把绝对速度推到 1 以上与"收敛"在这份样机上互斥。
* **已知取舍 3／碰撞对"出厂重叠 0.10"是人为的出厂状态**：真实资产不会出厂自穿透。它换来的是
  "跨实例碰撞在帧 0 就发生"这条可断言的构造（跨实例流形 2、A 被推开 0.044）。
  如果票 05 更希望"出厂刚好接触、靠初速撞上"，那需要 PMX 2.1 的初始速度（本样机没有），请再派。
* **已知未证 4／没有 MMD 真机 oracle**：4 份样机改动后的物理性质只在**本工程的 Bullet 2.76 +
  stable profile** 下验过；H2 仍是 NOT_EXECUTED。

## Comments（返工 t02c：样机缺「形态 + 表情枠」，真实 MMD 载入即崩；2026-xx 集成期）

### 现象（用户实测，不是我跑的）

用户在真实 MikuMikuDance 9.32 里逐个载入 `assets/fixtures/*.pmx`：

| 样机 | 用户实测 |
|---|---|
| `collision-pair.pmx` / `collision-pair.b.pmx` | **能载入** |
| `append-chain` / `chain-hang` / `single-body-drop` / `single-joint-pendulum` / `single-leg-ik` | **点击载入 → 模型信息对话框出现 → 点确定 → 几秒无响应 → 退出** |
| `pmx21-soft-body.pmx` | 弹「PMXファイルのバージョンは2.0しか読み込めません」，点确定**无变化、不崩** |

诊断用的关键现场证据（同样由用户/上级提供）：崩溃发生在**模型信息对话框之后**，也就是版本检查与模型信息段都读过去了，
崩在「建模型」阶段；`pmx21` 是**另一类**原因（版本 2.1 被拒），不要混进崩溃组。

### 排查过程与结论：**不是写侧的编码缺陷**

写了一个**独立的严格 PMX 解析器**（`tools/pmx_strict_parser.py`，纯 Python，不依赖 nanoem / 不依赖本仓库 C++）：
只按头部声明的宽度逐段读，要求 ① 解析结束位置**恰好等于**文件长度、② 每个索引 < 对应段元素个数（含交叉引用）、
③ 计数字段与实际元素个数一致，并对每个宽度槽位按 1/2/4 各试一遍。

结论（**本机实测**）：

* 8 份样机**全部** EOF 精确、引用全在范围内、零错误 —— 即**没有任何一处「声明宽度 ≠ 写入宽度」**。
  `append-chain.pmx` 里**唯一**依赖 `vertexIndexSize` 的字段就是那 72 个面索引（它没有形态、没有软体），
  字节逐字节核过：偏移 1291 起是 `00 00 01 00 0c 00 …`（= 0, 1, 12…，小端 u16），完全正确。
* 「过宽/不按需最小」被证伪：`collision-pair.pmx` 只有 24 顶点却声明 **4** 字节顶点索引（比崩的那 5 份更“过宽”），它是**能载入**的。
* 同一个解析器在 **3 份真实模型**上同样 EOF 精确：`那份第三方模型见证` （比率数字按政策移除）、`初音ミク.pmx` （比率数字按政策移除）、
  `巡音ルカ.pmx` 3139933/3139933。所以「解析器与写侧共享同一个错误信念」的风险很低 —— 布局本身被 MMD 接受过的文件验证过。
* **全字段对差**（`tools/pmx_field_diff.py --cross`，dump 覆盖每一个字段）：
  「崩的 5 份组内全一致、能载入的 2 份组内全一致、两组不同」的字段**只有 17 条，而且全部是同一件事**：
  `n_morphs` 0 vs 1、`n_frames` 1 vs 2，其余 15 条是 `morph0.*` 与 `frame1.*`（表情枠）的展开。
  **除这 17 条外没有任何其它组间差异**（顶点/面/材质/骨/刚体/关节/六个宽度全一样）。
* **语义审计**（`tools/pmx_field_diff.py --audit`：骨 parent 自指/成环、根骨 parent=-1、付与链成环、IK 自指、
  刚体/关节索引与数值、关节 type∈0..5、形态 offset 越界、NaN/Inf、重名、空表示枠、材质面数之和、纹理索引）
  **8 份全部零红旗**。
* 旁证：三份真实模型无一例外都有形态，且第 2 个表示枠一定是 `表情`、**元素数恰好等于形态数**
  （那份第三方模型见证 （比率数字按政策移除）、初音ミク （比率数字按政策移除）、巡音ルカ （比率数字按政策移除））；崩的那 5 份是整套样机里**唯一**「（数量按政策移除） + 只有 Root 一个枠」的。

### 根因（由用户实测确认）

**MMD 9.32 要求模型至少有 ≥1 个形态 + 一个 `表情` 表示枠。** 这不是编码缺陷，是**模型内容不完整** ——
作为「给 MMD 用的模型」，一份没有形态、也没有表情枠的 PMX 是残的。

用户的判定性实测（**用户跑的**）：

```
append-chain__fix-morphframe.pmx     可载入   （只补 1 个顶点形态 + 1 个 表情 枠，其余一字节不动）
single-leg-ik__fix-morphframe.pmx    可载入   （同上，带 IK）
reexport-append-chain.pmx            崩      （无头 Blender 5.2.1 + mmd_tools 4.5.14 导入→原样导出，
                                               **独立实现**，同样写成 0 形态 + 只有 Root 一个枠）
```

两个**独立实现**（我们与 mmd_tools）产出同一种崩溃形状，所以这条约束在**模型内容**层面而不是编码层面。

### 修法

`src/fixtures/fixture_specs.cpp`：

1. `add_root_frame(model, with_exp)` 泛化：表情枠按 `model.morphs` **逐个登记**，于是「元素数 == 形态数」是构造性的
   （调用前必须已经 push 完形态；`collision-pair` 与 `pmx21-soft-body` 的调用顺序已相应调整）。
2. 新增 `add_test_vertex_morph()`：**有意义**的顶点形态「`テスト押上`」（10 字节 CP932，可被 VMD 引用）——
   顶点 0 沿 +Y 抬 0.05、顶点 5 沿 -Y 压 0.05。它同时是「顶点形态在真实 MMD 里怎么表现」的锚点，不是为过 MMD 塞的空壳。
3. 5 份原本没有形态的样机改成 `add_test_vertex_morph(m); add_root_frame(m, true);`，并在 `notes` 里记账。
4. `pmx21-soft-body.pmx` **保持 2.1**（它是刻意的版本负例），只把表情枠的元素数补成 == 形态数（2 个：フリップ/インパルス）。
5. `malformed/**` 的**非法性**不变（它们仍然刻意不合法，生成器仍然断言它们被拒）。

修后 manifest 的变化（**本机实测**，预期之内）：

```
5 份样机：counts.morphs 0 -> 1, counts.frames 1 -> 2（含 pmx21-soft-body 的 frames 元素数 1 -> 2）
文件字节：append-chain 1953->2042, chain-hang 3236->3325, single-body-drop 2061->2150,
          single-joint-pendulum 2187->2276, single-leg-ik 1965->2054, pmx21-soft-body 2941->2944
collision-pair.pmx / collision-pair.b.pmx / 全部 .vmd：**逐字节未变**（它们本来就有形态 + 表情枠）
```

### 我打破了别的票的测试：**0 条**

改完样机后本机跑全套：**314 用例全绿**（`Ran 314 tests / OK`）。

基线（同一个二进制、样机还是旧的）本来只有 1 条红：`test_02_fixtures.FixtureGenerationTest.test_committed_assets_match_the_current_code`
—— 那是「落盘样机 == 当前代码生成」的确定性断言，重新生成后自动转绿。

**为什么会 0 条**（值得记一笔）：票 03 的两条计数断言（`test_03_inspect.py:88/299`）读的是
`manifest.json` 里的 `counts`/`expected`，而不是硬编码数字，所以样机数字一变它们自动跟着走；
票 05/06/07b/08 的判据钉的是物理/几何**形状**与相对量，不依赖形态数与表示枠数。
（对照：t02b 返工时打破了 11 条 —— 那次的改动动到了物理构造本身，这次的改动是纯增量的「补一段 MMD 要求的元数据」。）

### 回归防线（不需要 MMD、进得了 CI）

`tests/test_02_fixtures.py::TestStrictPmxSelfConsistency` 增到 6 条：

1. 8 份样机都能被严格解析器**读到 EOF 恰好**、引用全在范围内；
2. 每个**被用到**的宽度槽位，只改头部那一个字节必须**读不通**（这条才等价于「声明宽度 == 写入宽度」）；
3. 负例：内存里把 `append-chain.pmx` 头部第 11 字节 2→4（数据不动）必须被拒；
4. 生成器的 `malformed/width-mismatch.pmx`、`old-soft-body-width-bug.pmx` 必须被拒；
5. **`test_every_fixture_has_a_morph_and_an_expression_frame`** —— 每份样机必须有 ≥1 形态、
   **恰好一个** `表情` 枠、且表情枠元素数 == 形态数（这次事故的形状有了回归防线）；
6. `test_morphs_are_not_empty_shells_and_their_indices_are_in_range` —— 形态不能是空壳。

第 5 条的负例证据（**本机实测**）：对 `.dsh/ground/old-fixtures/`（用户实测就是崩的那批，返工前字节）跑同一条断言：

```
FAIL append-chain / chain-hang / single-body-drop / single-joint-pendulum / single-leg-ik   (morphs=0, 表情=MISSING)
FAIL pmx21-soft-body                                                                       (morphs=2, 表情=1)
PASS collision-pair / collision-pair.b                                                     (morphs=1, 表情=1)
=> 6 红 / 2 绿，与用户实测的「6 崩 / 2 可载入」**完全同构**
```

### 记账：哪些数字是实测的、哪些是别人给的

* **我本机实测**（可用票面里的命令复现）：8 份样机与 3 份真实模型的 EOF 精确性与引用范围；全字段对差的 17 条；
  语义审计的零红旗；修前/修后文件字节数；修后 manifest 的 counts；314 用例全绿；上面那条 6 红/2 绿的负例；
  严格解析器对 `malformed/*` 的拒绝理由原文。
* **用户/上级给的**（我没有 MMD，无法复核）：MMD 9.32 的崩溃形态（「模型信息对话框之后、几秒无响应、退出」）、
  `pmx21` 的日文报错原文、以及三份候选文件的实测结果（`fix-morphframe` 两份可载入、`reexport-append-chain` 崩）。
  这三条是**本票根因的唯一直接证据**，我按原样转记。
* **对不上的数字照实写**：我这边**没有**任何一个实测值等于 `39.23`；本票涉及的实测数字只有文件字节数、
  counts（形态/表示枠/顶点/面/骨/刚体/关节）、314 用例、以及上面那条 6/2 的红绿分布。
  `39.23` 若出自别的票（物理/求值读数）不在本票范围内；如果上级手里有它的出处，请补进对应票面，我不改别人的票。
* **仍未做**：真机 MMD 复核（我没有 MMD）。修后的 8 份样机**尚未**再经用户载入确认 —— 建议把 `assets/fixtures/*.pmx`
  再走一遍那次实测作为最终验收；`pmx21-soft-body.pmx` 预期仍然弹版本框（那是刻意的）。
