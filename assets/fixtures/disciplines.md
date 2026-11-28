# 样机的纪律与冻结值（人工维护）

这份文件说的是**规则**与**为什么**。从字节读出来的事实（类型、计数、关键帧、通道声明与冻结值）
住在 `manifest.json`：它是登记册，记的是仓里已提交的字节，没有第二个候选值。
`tests/test_54_fixture_channel_discipline.py` 拿它对着字节核对。

## 纪律：模型动作与相机动作分成两个文件

**这条纪律的来由（实测，不是推断）**：`ik-toggle-off.vmd`（模型动作里带 3 键相机段）在真实
MikuMikuDance v9.32 里**照解 IK**，而 `ikoff-nocam.vmd`（只去掉那 3 键相机段，其余逐字节相同）
**遵守了 IK-off** ⇒ 非空的相机段让它**后面的段没被读到**（骨键在相机段之前，所以照常生效）。

正确解读**不是**「MMD 有个怪癖」，而是**样机生成器违反了 MMD 的用法约定**：
**相机动作与模型动作本来就是两个文件，模型动作里根本不该有相机帧**（「模型动作加相机帧
无论如何都不合理」）—— MMD 在相机段处不再往后读是**符合约定**的行为。

⇒ **一个文件里混装多个待测通道，会让「没被读到」伪装成「语义不同」**。
⇒ 样机按**待测通道**拆分，且**测某段时必须让它前面没有别的非必需段**：
   * 模型动作（`vmd_kind=model_motion`）：有骨键/形态键，**不许**有相机/光照帧；
   * 相机动作（`vmd_kind=camera_motion`）：只给相机打键，**不许**有骨/形态/IK 段
     （合法样本：`camera-only.vmd`）。

这条纪律是**可判定**的：新样机由规格写，规格显式声明自己的类（`vmd_kind`）与要测哪一段
（`measures`），内容里实际有哪几段由字节推出；声明与内容不符时生成**当场失败**。
已提交的这批字节把同一组事实登记在 manifest 的 `vmd_kind` / `tracks` / `measures` / `pollution` 里，
由 `tests/test_54_fixture_channel_discipline.py` 独立断言（含反证：给模型动作加相机键必须红）。

## 含相机段的 VMD（清单）

下表列出**所有**含非空相机段的 VMD：违规的（模型动作里带相机帧）与合法的（相机动作单独成一份）
都在这里，一眼可分。违规的那些就是「模型动作里带相机帧」的混装，它们的字节由 manifest 的
冻结值钉着，重造会动那份登记 ⇒ 登记而不重造。
**新样机不再允许这么写**：生成器会当场失败。

| 文件 | 类 | 相机段 | 被相机段挡住的段（真实 MMD 读不到） |
|---|---|---|---|
| assets/fixtures/single-body-drop.vmd | model_motion | 3 帧 [0, 15, 30] | ik 段 [0, 30] |
| assets/fixtures/single-joint-pendulum.vmd | model_motion | 3 帧 [0, 20, 40] | ik 段 [0, 40] |
| assets/fixtures/chain-hang.vmd | model_motion | 3 帧 [0, 30, 60] | ik 段 [0, 60] |
| assets/fixtures/single-leg-ik.vmd | model_motion | 3 帧 [0, 15, 30] | ik 段 [0, 15, 30] |
| assets/fixtures/append-chain.vmd | model_motion | 3 帧 [0, 10, 20] | ik 段 [0, 20] |
| assets/fixtures/collision-pair.vmd | model_motion | 3 帧 [0, 15, 30] | ik 段 [0, 30] |
| assets/fixtures/pmx21-soft-body.vmd | model_motion | 3 帧 [0, 15, 30] | ik 段 [0, 30] |
| assets/fixtures/ik-toggle-on.vmd | model_motion | 3 帧 [0, 15, 30] | ik 段 [0, 15, 30] |
| assets/fixtures/ik-toggle-off.vmd | model_motion | 3 帧 [0, 15, 30] | ik 段 [0, 15, 30] |
| assets/fixtures/camera-only.vmd | camera_motion | 3 帧 [0, 15, 30] | （相机段之后没有别的段） |

## 冻结值锚定：那 9 份是历史负例，不是模板

上表里那些 model_motion 带相机段的（7 份老样机 + `ik-toggle-on.vmd` / `ik-toggle-off.vmd`）是**已知违规**，
它们的字节**不许变**，判据是**按值锚定**、不是「等于生成器的输出」：

* 它们的字节是**当时真正喂给 MMD 的字节** —— sha256 由 manifest 的 `pollution.frozen_sha256`
  钉着。重造会把它从「当时真正喂给 MMD 的那一份」变成一份新的字节；而且「相机段的**内容**是否也参与决定 MMD 的读取行为」至今**没有定论**
  （`ikoff-goodcam` 实验已取消），所以连「重造不影响采集结果」这句话都不能说。
* 判据是「**提交的字节 == 登记表里的冻结值**」：漂移照样被抓，锚是冻结常量，不是任何人此刻的输出。
* ⚠️ 这 9 份**不是模板**：它们相机块里是**旧字节序**（`(x1, y1, x2, y2)`）。照抄它们的形状写新样机会写出
  MMD 不认的相机段；写侧现在的正确顺序见 `tests/test_19_camera_interp_byte_order.py`。
* **每份的原因写在它自己的登记条目里**（manifest 的 `pollution.note`）：本节只做索引，
  理由不在这一层再抄一份。
* 登记表（manifest 的 `pollution.frozen_sha256`）是**唯一活副本**：用例从它读，这里不另立一份哈希表
  （下面的清单由 `tests/test_54_fixture_channel_discipline.py` 与 manifest 逐条比对）。

`camera-only.vmd` **不是**历史负例：它不在冻结名单里（`pollution` 为空），没有任何冻结值钉它的
sha256 ⇒ 它只是「相机动作单独成一份」这个合法用法的样本。

## 已知违规清单

（manifest 里 `pollution` 非空、登记在案、按冻结值锚定）—— 值 = 冻结的 sha256：
   * `assets/fixtures/single-body-drop.vmd` — 冻结 sha256 `2b453164b15c39cdf274f1aec16fe5c0de7d3f45d1483bfe9f2a1d46c29387f2`
   * `assets/fixtures/single-joint-pendulum.vmd` — 冻结 sha256 `2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25`
   * `assets/fixtures/chain-hang.vmd` — 冻结 sha256 `6293cb57cf4986381c93fff38ad415ca6dac2877e9dee3521b1429577cb370de`
   * `assets/fixtures/single-leg-ik.vmd` — 冻结 sha256 `b8232d8c433840f145d43c23a76b4a98b285d212eb0ae7876d8eb110022a4ce7`
   * `assets/fixtures/append-chain.vmd` — 冻结 sha256 `d7db00874751b8ae0cecdaa9b84d38667d10b4347fe084116ab13feb3561e7fc`
   * `assets/fixtures/collision-pair.vmd` — 冻结 sha256 `f667e3675128d6918b14ffb0dd535ba68dc91c5a6f9aafc4412aa4df8d7c66c3`
   * `assets/fixtures/pmx21-soft-body.vmd` — 冻结 sha256 `edfbb15d7b3636e02efadaaaab9e2f2c9267dcf1afabf29e4f62128bc60d5e7d`
   * `assets/fixtures/ik-toggle-on.vmd` — 冻结 sha256 `ef6ca6894900d423e8610425ba199b57cd3df2edf1965d4976136c517f2cb90a`
   * `assets/fixtures/ik-toggle-off.vmd` — 冻结 sha256 `1c531c5b612d98ebd193f1a3800d73408a62d9bd3642090c7e25d7337d957799`

## 已知深度的穿透样机（`leg-through-skirt`）

这份样机造三件事：图上「两块颜色不同」只可能来自材质色、一处能按几何手算深度的裙腿穿透、
以及部位与档位要读的那几个分组。

两个材质各管一条 `quad`；两条 `quad` 的 `normal=` 都是 `(0,0,-1)`、`winding=` 都是
`forward`，逐顶点法线因此同向，两块面的颜色差只可能来自 `diffuse`。腿面整个落在裙面的范围里，
所以从法线那一侧看裙面挡着腿面，从另一侧看腿面挡着裙面。

几何（`leg-through-skirt.pmx` 的字段值，可直接从字节复算）：

| 面 | `bone=` | `center` | `half` | 所在平面 | 四角的 (x,y) |
|---|---|---|---|---|---|
| 裙 | `bone.skirt` | (0,8,0) | (2,2) | z = 0 | (±2,6) (±2,10) |
| 腿 | `bone.leg` | (0,8,0.25) | (1,0.5) | z = 0.25 | (±1,7.5) (±1,8.5) |

腿的四个角都投影在裙面内部（x ∈ [-1,1] ⊂ [-2,2]，y ∈ [7.5,8.5] ⊂ [6,10]），所以每个角到最近那个
裙三角的距离就是它到 z=0 这个平面的距离；四个角相等 ⇒ 这一对的深度就是这一个数，不是取最大值
才碰巧得到的。

动作（`leg-through-skirt.vmd`：一个骨上三个键，最后一帧 24）：`bone.leg` 的骨在原点、无父、无旋转，
骨键的 `position` 就是它那条 `quad` 的位移。

| 帧 | `bone.leg` 的 `position` | 腿面所在平面 | 腿的四个角到裙面的距离 |
|---|---|---|---|
| 0 | (0,0,0) | z = 0.25 | 0.25（就是静置姿态） |
| 12 | (0,0,0.75) | z = 1.00 | 1.00 |
| 24 | (0,0,0) | z = 0.25 | 0.25 |

⇒ 几何深度：**第 12 帧、1.00**。静置基线是 0.25，判定减掉它并在零处截断，所以第 12 帧的答案里
四个顶点各剩 **0.75**、超阈顶点数 4、最大深度 0.75、深度平方和 4 × 0.75² = 2.25；静置第 0 帧三条都是 0
（0.25 减 0.25 正好等于零，不是小于某个阈值——判定没有阈值这一格）。1.00 是几何量，0.75 与 2.25 是
减过基线之后答案报的量，两个都由上面这张表算出来。

分组（部位与档位要从字节读的那几个事实）：

* 三个表示枠：`体`（`bone.skirt`、`bone.cloth`）、`足`（`bone.leg`）、`物理`（`bone.sleeve`、
  `bone.anchor`）；`bone.loose`（未登録）不在任何枠里 ⇒ 骨侧的 unframed 组非空。
* 三个刚体：`rigid-body.ball` 挂在 `bone.cloth` 上、`mode=dynamic`（PMX 1）；`rigid-body.capsule`
  挂在 `bone.sleeve` 上、`mode=dynamic_with_bone_position`（PMX 2）；`rigid-body.plate` 挂在
  `bone.anchor` 上、`mode=static`。
* 一个关节 `joint.hinge`（hinge 型）：`rigid-body.ball`（动态）↔ `rigid-body.plate`（被动），
  而后者宿主骨 `bone.anchor` 没有任何骨键推它。
* 两条 `quad` 的骨都没有刚体 ⇒ 那一处深度不经过物理演算，第 12 帧的数因此是确定的。

## 同一部位内部的穿插（`fold-within-one-part`）

这份样机只造一件事：两片四边形互相穿过，但它们属于同一个材质。判定的部位对只在两个不同的部位之间成立，
所以这一对根本不成对——不管两片穿得多深，也不管动作把其中一片推到哪儿，它的深度都是 0。

几何（`fold-within-one-part.pmx` 的字段值，可直接从字节复算）：

| 面 | `bone=` | `center` | `right` / `up` | `half` | 所在平面 | 四角 |
|---|---|---|---|---|---|---|
| 折 | `bone.fold` | (0,0,0) | (1,1,0) / (-1,1,0) | (1,1) | z = 0 | (0,-2,0) (2,0,0) (0,2,0) (-2,0,0) |
| 交 | `bone.cross` | (0,0,0) | (1,0,1) / (-1,0,1) | (1,1) | y = 0 | (0,0,-2) (2,0,0) (0,0,2) (-2,0,0) |

两片都是以原点为中心的菱形，一样大，互成直角。每个菱形恰好有一个角落在另一面所在平面的远侧：折面的
(0,2,0) 与交面的 (0,0,-2)。这两个角的垂足都是原点，落在对面菱形内部，所以「到那个三角形的距离」与
「到那个平面的距离」是同一个数：**2.00**。

⇒ 把「同一部位内部不算」这条规则拿掉之后，这一对给出 2 个顶点、最深 2.00、深度平方和
2 × 2.00² = 8.00；规则在的时候是 0 个顶点、深度 0。两个数都从上面这张表算出来，不需要阈值。

动作（`fold-within-one-part.vmd`）：两根骨各一个键、帧 0、位置原点、无父、无旋转，所以骨键的
`position` 就是它那条 `quad` 的位移；这份样机因此整个动作都停在静置姿态，两片一直保持上表的位置。

## 跨材质共用顶点（`shared-corner-across-parts`）

这份样机判的是「一个顶点被多个材质的三角形共用时，它的部位取资产顺序里第一个引用它的那个材质」。
没有共用顶点时，一个顶点只被一个材质引用，那条规则一个字都用不上；有了它，共用那个顶点的部位归属第一次
有可观察面：它按谁的顶点去量、那份深度记在哪一对部位上。

结构（从字节读）：两个材质各一段索引（`holder` 6 个、`sharer` 9 个），第二段里有一条三角形用全是
`holder` 的顶点——下标 0、2、3——于是这三个顶点同时被两个材质的三角形引用，归属是 `holder`。

几何（每条 `quad` 的 `normal=` 与它自己的几何法线同向，所以「内侧」没有第二种读法）：

| 面 | 材质 | 角 | 所在平面 | 几何法线 | 内侧 |
|---|---|---|---|---|---|
| 菱形 | `material.holder` | (2,0,0) (0,2,0) (-2,0,0) (0,-2,0) | z = 0 | +z | z < 0 |
| 方片 | `material.sharer` | (-1,0,-1) (1,0,-1) (1,0,1) (-1,0,1) | y = 0 | +y | y < 0 |
| 三角 | `material.sharer` | 下标 0、2、3，即菱形上那三个角 | z = 0 | 与菱形同面 | z < 0 |

按归属 `holder` 量，第 **10** 帧（方片沿它自己的 +y 抬起 1，菱形不动）：

* 三个共用顶点（下标 0、2、3）归 `holder`。其中下标 3 的 (0,-2,0) 在抬起来之后的方片内侧（y = -2 < 1），垂足 (0,1,0) 落在方片中心、在方片内部 ⇒ 到那个三角形的距离 = 它到 y = 1 这个平面的距离 = **3.00**；静置那一帧同一对上的深度是 2.00，减掉之后剩 **1.00**。
* 下标 0、2 的 (±2,0,0) 同时落在两个平面上（距离 0），不是穿过。
* `sharer` 的 (±1,1,-1) 随方片抬起，它们到菱形那个 z = 0 平面的深度仍是 1.00，减去静置基线的 1.00 ⇒ 0。
* `sharer` 的 (±1,1,1) 在菱形外侧（z > 0）⇒ 不是穿过。

⇒ 第 10 帧：**一个顶点、最深 1.00、深度平方和 1.00**，归属 (受け材質, 共有材質, 下标 3, 1.00)。静置第 0 帧与动作退回的第 20 帧：三个数全是 0、归属是 null——每一处交叠都已被静置基线扣掉。

同一条「共用顶点取第一个引用它的材质」若换成「取最后一个引用它的」，下标 3 就成了 `sharer` 的顶点；那时它到另一个部位（菱形那个 z = 0 平面）的深度是 0（它的垂足是它自己、落在菱形边界上），于是同一份字节读出 **0 个顶点、归属 null**。归属在这份样机上不是一个声明，是两个不同的读数。

