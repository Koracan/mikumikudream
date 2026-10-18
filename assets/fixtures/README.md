# 测试样机（自动生成，勿手改）

由 mmdm generate_fixtures --output-dir assets/fixtures 生成：幂等、确定性
（同一输入 → 逐位相同的字节）。这张表只记从**字节**读出来的事实（类型、计数、关键帧、
通道声明与冻结值）；描述性的说明不进产物、也不进这张表。

样机都是自造的极小模型（顶点几十、骨骼 ≤ 12、刚体 ≤ 6），不含任何第三方 EULA 资产，
因此可以进仓库（ADR-0005 的「模型资产不进仓库」说的是作者 EULA 的第三方资产）。

## 纪律：模型动作与相机动作**分成两个文件**（plan §21.4 第 8 条 + 票 24 的更正）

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

### 含相机段的 VMD（清单）

下表列出**所有**含非空相机段的 VMD：违规的（模型动作里带相机帧）与合法的（相机动作单独成一份）
都在这里，一眼可分。违规的那些就是「模型动作里带相机帧」的混装，它们的字节被 manifest 与
**已入库的真值 provenance** 钉着，重造会同时动 manifest 与 provenance ⇒ 本轮**登记而不重造**
（要不要重造由 tech lead 定）。**新样机不再允许这么写**：生成器会当场失败。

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

### 冻结值锚定：这 9 份是**历史负例**，不是模板（票 26）

上表里那些 model_motion 带相机段的（7 份老样机 + `ik-toggle-on.vmd` / `ik-toggle-off.vmd`）是**已知违规**，
它们的字节**不许变**，判据是**按值锚定**、不是「等于生成器的输出」：

* 它们的字节是**当时真正喂给 MMD 的字节** —— sha256 同时被 manifest 的 `pollution.frozen_sha256`
  与已入库的真值 provenance（`assets/oracle/**/provenance.json`）钉着。重造会断掉「真值 ↔ 它当时
  消费的输入」这条链；而且「相机段的**内容**是否也参与决定 MMD 的读取行为」至今**没有定论**
  （plan §21.5：`ikoff-goodcam` 实验已取消），所以连「重造不影响采集结果」这句话都不能说。
* ⇒ 票 24 修好相机键 24 字节插值块的组内字节序之后，「提交的样机 == 当前生成器的输出」这条**前提
  本身不再成立**：这 9 份与生成器输出不再逐字节相同（每份差 32 字节、**全部**落在相机 24 字节块内，
  PMX 与其余段一字未动）。判据因此改成「**提交的字节 == 登记表里的冻结值**」——漂移照样被抓，
  只是锚从「生成器输出」换成了「冻结常量」。
* ⚠️ 这 9 份**不是模板**：它们相机块里是**旧字节序**（`(x1, y1, x2, y2)`，票 24 之前的写法）。照抄它们
  的形状写新样机会写出 MMD 不认的相机段；写侧现在的正确顺序见
  `tests/test_24_camera_interp_byte_order.py`。
* **每份的原因写在它自己的登记条目里**（manifest 的 `pollution.note`）：本节只做索引，
  理由不在这一层再抄一份。
* 登记表（manifest 的 `pollution.frozen_sha256`）是**唯一活副本**：用例从它读，测试里不许再写
  一份哈希清单。

顺带钉住的一条（同样决定「真值是否还适用」）：`ik-toggle-on-nocam.vmd` / `ik-toggle-off-nocam.vmd`
**不在**冻结名单里（生成器能逐字节重现它们），但它们的字节**就是那两次采集真正消费的输入** ——
与采集当时记下的 `motion.sha256` **逐字节相同**（= manifest 里这两条各自的 `sha256`）。
真值「腿动 / 腿不动」对仓库样机适用，靠的就是这条字节同一性；生成器一旦改了 IK 段的形状，
这条同一性就会断（那时真值不再适用）⇒ 判它的是 `tests/test_28_clean_ik_truth_ingest.py` 的
`CleanIkTruthPinTest`：读已入库的 `assets/oracle/<run>/provenance.json` 里采集当时记下的
`motion.sha256`，与仓库里那份样机逐字节比 —— 正控绿，翻一位必红（反证就在同一个类里）。

另外记一笔：`camera-only.vmd` **不是**历史负例 —— 它是票 25 在票 24 修好写侧**之前**生成的（生成
时机早于写侧修复），从未被 MMD 消费过（`assets/oracle/**` 与 `.dsh/ground/**` 都搜不到它），也没有
任何真值钉它的 sha256 ⇒ 本轮**重新生成**成写侧现在的正确字节（它就是「合法用法」的样本）。

**已知违规清单**（`pollution` 非空、登记在案、按冻结值锚定）—— 值 = 冻结的 sha256
   * `assets/fixtures/single-body-drop.vmd` — 冻结 sha256 `2b453164b15c39cdf274f1aec16fe5c0de7d3f45d1483bfe9f2a1d46c29387f2`
   * `assets/fixtures/single-joint-pendulum.vmd` — 冻结 sha256 `2aa06659421b8070f52c62bfb29c9ce06808ccc2032a8cfc7ed3195b638c1f25`
   * `assets/fixtures/chain-hang.vmd` — 冻结 sha256 `6293cb57cf4986381c93fff38ad415ca6dac2877e9dee3521b1429577cb370de`
   * `assets/fixtures/single-leg-ik.vmd` — 冻结 sha256 `b8232d8c433840f145d43c23a76b4a98b285d212eb0ae7876d8eb110022a4ce7`
   * `assets/fixtures/append-chain.vmd` — 冻结 sha256 `d7db00874751b8ae0cecdaa9b84d38667d10b4347fe084116ab13feb3561e7fc`
   * `assets/fixtures/collision-pair.vmd` — 冻结 sha256 `f667e3675128d6918b14ffb0dd535ba68dc91c5a6f9aafc4412aa4df8d7c66c3`
   * `assets/fixtures/pmx21-soft-body.vmd` — 冻结 sha256 `edfbb15d7b3636e02efadaaaab9e2f2c9267dcf1afabf29e4f62128bc60d5e7d`
   * `assets/fixtures/ik-toggle-on.vmd` — 冻结 sha256 `ef6ca6894900d423e8610425ba199b57cd3df2edf1965d4976136c517f2cb90a`
   * `assets/fixtures/ik-toggle-off.vmd` — 冻结 sha256 `1c531c5b612d98ebd193f1a3800d73408a62d9bd3642090c7e25d7337d957799`

## 全部样机

| 文件 | 类型 | 服务票 | 计数 | 关键帧（bone/morph/camera/ik） |
|---|---|---|---|---|
| assets/fixtures/single-body-drop.pmx | pmx | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 1, "frames": 2, "rigid_bodies": 2, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/single-body-drop.vmd | vmd(model_motion) | 05,06 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 30], "morph": [], "camera": [0, 15, 30], "ik": [0, 30]} |
| assets/fixtures/single-joint-pendulum.pmx | pmx | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 4, "morphs": 1, "frames": 2, "rigid_bodies": 2, "joints": 1, "soft_bodies": 0} | {} |
| assets/fixtures/single-joint-pendulum.vmd | vmd(model_motion) | 05,06 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 40], "morph": [], "camera": [0, 20, 40], "ik": [0, 40]} |
| assets/fixtures/chain-hang.pmx | pmx | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 7, "morphs": 1, "frames": 2, "rigid_bodies": 6, "joints": 5, "soft_bodies": 0} | {} |
| assets/fixtures/chain-hang.vmd | vmd(model_motion) | 05,06 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 60], "morph": [], "camera": [0, 30, 60], "ik": [0, 60]} |
| assets/fixtures/single-leg-ik.pmx | pmx | 04,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 6, "morphs": 1, "frames": 2, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/single-leg-ik.vmd | vmd(model_motion) | 04,06 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 3} | {"bone": [0, 30], "morph": [], "camera": [0, 15, 30], "ik": [0, 15, 30]} |
| assets/fixtures/append-chain.pmx | pmx | 04,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 5, "morphs": 1, "frames": 2, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/append-chain.vmd | vmd(model_motion) | 04,06 | {"bone_keys": 3, "morph_keys": 0, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 20, 10], "morph": [], "camera": [0, 10, 20], "ik": [0, 20]} |
| assets/fixtures/collision-pair.pmx | pmx | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 1, "frames": 2, "rigid_bodies": 2, "joints": 2, "soft_bodies": 0} | {} |
| assets/fixtures/collision-pair.b.pmx | pmx | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 1, "frames": 2, "rigid_bodies": 2, "joints": 1, "soft_bodies": 0} | {} |
| assets/fixtures/collision-pair.vmd | vmd(model_motion) | 05,06 | {"bone_keys": 2, "morph_keys": 1, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 30], "morph": [15], "camera": [0, 15, 30], "ik": [0, 30]} |
| assets/fixtures/pmx21-soft-body.pmx | pmx | 03,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 2, "frames": 2, "rigid_bodies": 1, "joints": 0, "soft_bodies": 1} | {} |
| assets/fixtures/pmx21-soft-body.vmd | vmd(model_motion) | 03,06 | {"bone_keys": 2, "morph_keys": 1, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 30], "morph": [10], "camera": [0, 15, 30], "ik": [0, 30]} |
| assets/fixtures/append-translate.pmx | pmx | C3 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 5, "morphs": 1, "frames": 2, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/append-translate.vmd | vmd(model_motion) | C3 | {"bone_keys": 31, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/ik-toggle-on.vmd | vmd(model_motion) | 16 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 3} | {"bone": [0, 30], "morph": [], "camera": [0, 15, 30], "ik": [0, 15, 30]} |
| assets/fixtures/ik-toggle-off.vmd | vmd(model_motion) | 16 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 3} | {"bone": [0, 30], "morph": [], "camera": [0, 15, 30], "ik": [0, 15, 30]} |
| assets/fixtures/deform-after-physics.pmx | pmx | C5 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 5, "morphs": 1, "frames": 2, "rigid_bodies": 3, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/deform-after-physics.vmd | vmd(model_motion) | C5 | {"bone_keys": 124, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/sdef-skin.pmx | pmx | 14 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 1, "frames": 2, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/sdef-skin.vmd | vmd(model_motion) | 14 | {"bone_keys": 41, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/pendulum-tilt.pmx | pmx | C5 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 4, "morphs": 1, "frames": 2, "rigid_bodies": 2, "joints": 1, "soft_bodies": 0} | {} |
| assets/fixtures/pendulum-tilt.vmd | vmd(model_motion) | C5 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 0], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/pendulum-free.pmx | pmx | C5 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 4, "morphs": 1, "frames": 2, "rigid_bodies": 2, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/pendulum-free.vmd | vmd(model_motion) | C5 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 0], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/ik-toggle-on-nocam.vmd | vmd(model_motion) | 16,24 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 3} | {"bone": [0, 30], "morph": [], "camera": [], "ik": [0, 15, 30]} |
| assets/fixtures/ik-toggle-off-nocam.vmd | vmd(model_motion) | 16,24 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 3} | {"bone": [0, 30], "morph": [], "camera": [], "ik": [0, 15, 30]} |
| assets/fixtures/camera-only.vmd | vmd(camera_motion) | 03,24 | {"bone_keys": 0, "morph_keys": 0, "camera_keys": 3, "ik_keys": 0} | {"bone": [], "morph": [], "camera": [0, 15, 30], "ik": []} |
| assets/fixtures/append-keys.pmx | pmx | 19,38,39 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 5, "morphs": 1, "frames": 2, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/append-keys.vmd | vmd(model_motion) | 19,38,39 | {"bone_keys": 8, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 20, 0, 20, 0, 20, 0, 20], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/single-leg-ik-near-reach.vmd | vmd(model_motion) | 43 | {"bone_keys": 121, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/miku-leg-ik-near-reach.vmd | vmd(model_motion) | 43 | {"bone_keys": 121, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/single-leg-ik-near-reach-theta10.vmd | vmd(model_motion) | 43b | {"bone_keys": 121, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/miku-leg-ik-near-reach-theta3p75.vmd | vmd(model_motion) | 43b | {"bone_keys": 121, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/miku-leg-ik-near-reach-theta6p40.vmd | vmd(model_motion) | 43b | {"bone_keys": 121, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 119, 120], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/content-rich.pmx | pmx | 17,18,20,23,25,32,33,35,36,37 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 16, "morphs": 1, "frames": 2, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/content-rich.vmd | vmd(model_motion) | 17,18,20,23,25,32,33,35,36,37 | {"bone_keys": 119, "morph_keys": 0, "camera_keys": 0, "ik_keys": 3} | {"bone": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 20, 40, 40, 50, 60, 80, 80, 100, 100, 100, 120, 120, 140, 150, 160, 160, 180, 200, 200, 200, 220, 240, 240, 250, 250, 260, 280, 280, 300, 300, 300, 310, 310, 310, 320, 320, 340, 350, 360, 360, 380, 380, 400, 400, 400, 420, 440, 440, 450, 460, 480, 480, 480, 482, 484, 486, 488, 490, 492, 494, 496, 498, 500, 500, 500, 500, 502, 504, 506, 508, 510, 512, 514, 516, 518, 520, 520, 520, 522, 524, 526, 528, 530, 532, 534, 536, 538, 540, 540, 550, 560, 560, 580, 600, 600, 620, 620, 620, 620, 620, 620, 620, 620, 620, 620, 620, 620], "morph": [], "camera": [], "ik": [0, 300, 620]} |
| assets/fixtures/degenerate-clamp.pmx | pmx | 05,08 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 9, "morphs": 1, "frames": 2, "rigid_bodies": 7, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/degenerate-clamp.vmd | vmd(model_motion) | 05,08 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 2} | {"bone": [0, 30], "morph": [], "camera": [], "ik": [0, 30]} |
| assets/fixtures/two-key-attribution.vmd | vmd(model_motion) | 18,55 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 30], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/shrinkable-tail.vmd | vmd(model_motion) | 17,20,33,36 | {"bone_keys": 111, "morph_keys": 1, "camera_keys": 0, "ik_keys": 3} | {"bone": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 20, 40, 40, 50, 60, 80, 80, 100, 100, 100, 120, 120, 140, 150, 160, 160, 180, 200, 200, 200, 220, 240, 240, 250, 250, 260, 280, 280, 300, 300, 300, 310, 310, 310, 320, 320, 340, 350, 360, 360, 380, 380, 400, 400, 400, 420, 440, 440, 450, 460, 480, 480, 480, 482, 484, 486, 488, 490, 492, 494, 496, 498, 500, 500, 500, 500, 502, 504, 506, 508, 510, 512, 514, 516, 518, 520, 520, 520, 522, 524, 526, 528, 530, 532, 534, 536, 538, 540, 540, 550, 560, 560, 580, 600, 600, 605, 608, 620, 620], "morph": [615], "camera": [], "ik": [0, 300, 610]} |
| assets/fixtures/chain-pinned.pmx | pmx | 72 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 6, "morphs": 1, "frames": 2, "rigid_bodies": 5, "joints": 4, "soft_bodies": 0} | {} |
| assets/fixtures/chain-pinned.vmd | vmd(model_motion) | 72 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 120], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/chain-mode2-hang.pmx | pmx | 76 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 7, "morphs": 1, "frames": 2, "rigid_bodies": 6, "joints": 5, "soft_bodies": 0} | {} |
| assets/fixtures/chain-mode2-hang.vmd | vmd(model_motion) | 76 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 120], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/chain-mode1-hang.pmx | pmx | 76 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 7, "morphs": 1, "frames": 2, "rigid_bodies": 6, "joints": 5, "soft_bodies": 0} | {} |
| assets/fixtures/chain-mode1-hang.vmd | vmd(model_motion) | 76 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 120], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/append-physics-host.pmx | pmx | bake fidelity | {"vertices": 24, "indices": 72, "materials": 1, "bones": 7, "morphs": 1, "frames": 2, "rigid_bodies": 3, "joints": 1, "soft_bodies": 0} | {} |
| assets/fixtures/append-physics-host.vmd | vmd(model_motion) | bake fidelity | {"bone_keys": 62, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/two-material-faces.pmx | pmx | 149 | {"vertices": 8, "indices": 12, "materials": 2, "bones": 1, "morphs": 0, "frames": 1, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/two-material-faces.vmd | vmd(model_motion) | 149 | {"bone_keys": 1, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0], "morph": [], "camera": [], "ik": []} |
| assets/fixtures/two-material-shared-vertex.pmx | pmx | 149 | {"vertices": 6, "indices": 12, "materials": 2, "bones": 1, "morphs": 0, "frames": 1, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |
| assets/fixtures/two-material-shared-vertex.vmd | vmd(model_motion) | 149 | {"bone_keys": 1, "morph_keys": 0, "camera_keys": 0, "ik_keys": 0} | {"bone": [0], "morph": [], "camera": [], "ik": []} |

## 畸变样本（触发解析失败与警告路径）

| 文件 | 校验器期望 | 实测 |
|---|---|---|
| assets/fixtures/malformed/truncated-bone.pmx | parse-error | at byte 1477 (bones[0].name_en): needs 8 bytes but only 0 of 1477 remain (truncated?) |
| assets/fixtures/malformed/bad-bone-ref.pmx | semantic-problem | rigid_bodies[0].bone_index 200 is out of range (bone count 2) |
| assets/fixtures/malformed/width-mismatch.pmx | parse-error | at byte 2823 (soft_bodies[0].pin_vertex): needs 2 bytes but only 1 of 2824 remain (truncated?) |
| assets/fixtures/malformed/old-soft-body-width-bug.pmx | parse-error | at byte 2806 (soft_bodies[0].anchor_count): unreasonable |
| assets/fixtures/malformed/bad-vmd-counts.vmd | parse-error | at byte 517 (bone_keys[4].position): needs 4 bytes but only 1 of 518 remain (truncated?) |
