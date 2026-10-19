# 样机的纪律与冻结值（人工维护，不由 generate_fixtures 生成）

这份文件说的是**规则**与**为什么**；`README.md` 只记从字节读出来的事实（类型、计数、关键帧、
通道声明与冻结值）。两份都由 `tests/test_fixture_channel_discipline.py` 核对：纪律的句子必须还在，
表里的每一行必须与该份样机的字节一致。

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

这条纪律是**可判定**的：每个 `Fixture` 显式声明自己的类（`vmd_kind`）与要测哪一段
（`measures`），`tracks_of()` 从实际内容推出本份含哪些段；违反时 `generate_fixtures`
**当场失败**。manifest 逐条记着 `vmd_kind` / `tracks` / `measures` / `pollution`，
由 `tests/test_fixture_channel_discipline.py` 独立断言（含反证：给模型动作加相机键必须红）。

## 含相机段的 VMD（清单）

下表列出**所有**含非空相机段的 VMD：违规的（模型动作里带相机帧）与合法的（相机动作单独成一份）
都在这里，一眼可分。违规的那些就是「模型动作里带相机帧」的混装，它们的字节被 manifest 与
**已入库的真值 provenance** 钉着，重造会同时动 manifest 与 provenance ⇒ 登记而不重造。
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

* 它们的字节是**当时真正喂给 MMD 的字节** —— sha256 同时被 manifest 的 `pollution.frozen_sha256`
  与已入库的真值 provenance（`assets/oracle/**/provenance.json`）钉着。重造会断掉「真值 ↔ 它当时
  消费的输入」这条链；而且「相机段的**内容**是否也参与决定 MMD 的读取行为」至今**没有定论**
  （`ikoff-goodcam` 实验已取消），所以连「重造不影响采集结果」这句话都不能说。
* ⇒ 写侧修好相机键 24 字节插值块的组内字节序之后，「提交的样机 == 当前生成器的输出」这条**前提
  本身不再成立**：这 9 份与生成器输出不再逐字节相同（每份差 32 字节、**全部**落在相机 24 字节块内，
  PMX 与其余段一字未动）。判据因此改成「**提交的字节 == 登记表里的冻结值**」——漂移照样被抓，
  只是锚从「生成器输出」换成了「冻结常量」。
* ⚠️ 这 9 份**不是模板**：它们相机块里是**旧字节序**（`(x1, y1, x2, y2)`，写侧修复之前的写法）。照抄它们
  的形状写新样机会写出 MMD 不认的相机段；写侧现在的正确顺序见
  `tests/test_24_camera_interp_byte_order.py`。
* **每份的原因写在它自己的登记条目里**（manifest 的 `pollution.note`）：本节只做索引，
  理由不在这一层再抄一份。
* 登记表（manifest 的 `pollution.frozen_sha256`）是**唯一活副本**：用例从它读，这里不另立一份哈希表
  （下面的清单由 `tests/test_fixture_channel_discipline.py` 与 manifest 逐条比对）。

顺带钉住的一条（同样决定「真值是否还适用」）：`ik-toggle-on-nocam.vmd` / `ik-toggle-off-nocam.vmd`
**不在**冻结名单里（生成器能逐字节重现它们），但它们的字节**就是那两次采集真正消费的输入** ——
与采集当时记下的 `motion.sha256` **逐字节相同**（= manifest 里这两条各自的 `sha256`）。
真值「腿动 / 腿不动」对仓库样机适用，靠的就是这条字节同一性；生成器一旦改了 IK 段的形状，
这条同一性就会断（那时真值不再适用）⇒ 判它的是 `tests/test_28_clean_ik_truth_ingest.py` 的
`CleanIkTruthPinTest`：读已入库的 `assets/oracle/<run>/provenance.json` 里采集当时记下的
`motion.sha256`，与仓库里那份样机逐字节比 —— 正控绿，翻一位必红（反证就在同一个类里）。

`camera-only.vmd` **不是**历史负例：它是写侧修复**之前**生成的，从未被 MMD 消费过
（`assets/oracle/**` 与 `.dsh/ground/**` 都搜不到它），也没有任何真值钉它的 sha256
⇒ 它按写侧现在的正确字节重新生成（它就是「合法用法」的样本）。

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
