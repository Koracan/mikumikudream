# 样机的纪律与冻结值（人工维护）

这份文件说的是**规则**与**为什么**。从字节读出来的事实（类型、计数、关键帧、通道声明与冻结值）
住在 `manifest.json`：它是登记册，记的是仓里已提交的字节，没有第二个候选值。
`tests/modules/test_54_fixture_channel_discipline.py` 拿它对着字节核对。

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
由 `tests/modules/test_54_fixture_channel_discipline.py` 独立断言（含反证：给模型动作加相机键必须红）。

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
  MMD 不认的相机段；写侧现在的正确顺序见 `tests/modules/test_19_camera_interp_byte_order.py`。
* **每份的原因写在它自己的登记条目里**（manifest 的 `pollution.note`）：本节只做索引，
  理由不在这一层再抄一份。
* 登记表（manifest 的 `pollution.frozen_sha256`）是**唯一活副本**：用例从它读，这里不另立一份哈希表
  （下面的清单由 `tests/modules/test_54_fixture_channel_discipline.py` 与 manifest 逐条比对）。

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

## 部位着色用的两份样机（`leg-through-skirt`、`shared-corner-across-parts`）

这两份样机判的是同一件事的两半：一张染色的渲染帧里，颜色按材质段分开，图上的颜色与答案里那张表逐像素同源。
一半是几何——两块面在图上各自成片，谁挡谁由字段值算得出来；另一半是分组——顶点的部位取材质，
所以颜色的一格是一个材质段。字节里另外那些东西（表示枠、刚体、关节）原样留着：
它们的字节已经提交、sha256 由 manifest 钉着，而部位着色一条都不读它们。

### `leg-through-skirt`

两个材质各管一条 `quad`。两条 `quad` 的 `normal=` 都是 `(0,0,-1)`、`winding=` 都是 `forward`，逐顶点法线
因此同向，所以图上的两块面颜色不同只可能来自着色用的那份颜色，不可能来自朝向或剔除。

| 面 | 材质 | `bone=` | `center` | `half` | 所在平面 | 四角的 (x,y) |
|---|---|---|---|---|---|---|
| 裙 | `material.skirt`（`スカート地`） | `bone.skirt` | (0,8,0) | (2,2) | z = 0 | (±2,6) (±2,10) |
| 腿 | `material.leg`（`脚`） | `bone.leg` | (0,8,0.25) | (1,0.5) | z = 0.25 | (±1,7.5) (±1,8.5) |

腿的四个角都投影在裙面内部（x ∈ [-1,1] ⊂ [-2,2]，y ∈ [7.5,8.5] ⊂ [6,10]），两条面又平行，所以站在腿那一侧看，
腿面整个落在裙面的范围里、挡在它前面：图上是两块同心的色片，小的那块在中心。
`tests/modules/test_171` 站的相机就在这一侧（`LOOK_AT`、`ROTATION`、`DISTANCE` 三个字段决定它站在哪）。
动作只动腿骨，帧 0 上它的 `position` 是零，所以渲染帧 0 时腿面仍落在它的 `center`。

图与表：`render_frame(..., part_colours=true)` 按材质段一行一色——一段走的是资产的材质顺序，两个材质就是两行
（`group` 0 与 1），行里的 `material` 是资产自己写的那个名字。颜色只有一份调色板
（`src/cpu_render/part_colours.h`）：着色器与答案里那张表读的是同一份，所以「图上多出一种颜色」与
「表里少了一行」是同一件事的两面。

### `shared-corner-across-parts`

这份样机摆的是一处共用顶点：一个顶点被两个材质的三角形同时引用。规则是这样的：顶点被多个材质共用时，
顶点侧部位取资产顺序里第一个引用它的那个材质。

结构（从字节读）：两个材质各一段索引（`material.holder` 6 个、`material.sharer` 9 个），第二段里有一条三角形
用的全是第一段的角——下标 0、2、3——于是这三个顶点同时被两个材质的三角形引用，归属是 `material.holder`。

几何（每条 `quad` 的 `normal=` 与它自己的几何法线同向，所以哪一侧是外面没有第二种读法）：

| 面 | 材质 | 角 | 所在平面 | 几何法线 |
|---|---|---|---|---|
| 菱形 | `material.holder`（`受け材質`） | (2,0,0) (0,2,0) (-2,0,0) (0,-2,0) | z = 0 | +z |
| 方片 | `material.sharer`（`共有材質`） | (-1,0,-1) (1,0,-1) (1,0,1) (-1,0,1) | y = 0 | +y |
| 三角 | `material.sharer` | 下标 0、2、3，即菱形上那三个角 | z = 0 | 与菱形同面 |

两张面互成直角、都以原点为中心，一块立着、一块躺着，所以同一张图上它们不会互相盖住。
染色帧里它仍然是两行两种颜色：颜色按材质段走，共用顶点不添第三行——共用顶点定的是「这片表面属于哪一组」，
那是资产给的事实，不是第三种颜色。
