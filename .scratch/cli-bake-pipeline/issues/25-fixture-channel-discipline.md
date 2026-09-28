# 25: 样机通道纪律 —— 模型动作不许带相机帧（含 MMD 用法约定）

**Status:** done（2026-09-28；分支 `fix-fixture-channel-mixing`，提交 `50b7dc1` / `2197c65` / `ca7361a`）

## 为什么开这一票

`ik-toggle-on.vmd` 与 `ik-toggle-off.vmd` 两份**真值逐字节相同**（186 行），而它们的区别只在 IK 段的 3 个 `enabled` 字节。单变量对照坐实了因果：

| 变体 | 相机段 | IK 段 | MMD 里 左ひざ 的位移 |
|---|---|---|---|
| `ik-toggle-off` | 3 键（183 字节）| 3 条全 off | **0.6111**（没读到 IK 段）|
| `ikoff-nocam` | **0** | 3 条全 off | **0.0000**（遵守了）|
| `ikoff-oneentry` | 3 键 | 1 条 off | 0.6111（同样没读到）|
| `ikon-nocam` | **0** | 3 条全 on | 移动（双向可控）|
| `ikoff-bakeshape` | **0** | 帧 0 一组 off | **静止 ⇒ bake 的输出形状被 MMD 遵守** |

⇒ **用户裁决**：在 MMD 里相机动作与模型动作**本来就是两个文件**，**模型动作里不该有相机帧**；MMD 在相机段处不再往后读**是符合约定的行为，不是需要绕过的怪癖**。根因是**样机生成器把相机段写进了模型动作文件**。

## 做了什么

1. **生成器改造**：`Fixture` 显式声明类（`VmdKind`: `model_motion` / `camera_motion`）与要测的段（`measures`）；`tracks_of()` 从实际内容推段清单；违反约定（模型动作带相机/光照段、相机动作带骨/形态/IK 段、声明要测的段前面有非空非必需段）⇒ `generate_fixtures` **当场失败**，除非该份登记在 `known_pollution` 里（只允许历史负例）。**相机轨默认不再写进模型动作**（只有 7 份历史样机显式开 `legacy_camera_violation`）。
2. **新增 3 份样机**：
   - `assets/fixtures/ik-toggle-on-nocam.vmd` `996e163ece356f12e553fe6303ce300c3ac7fd267ae63328a1dda7c3270b3a5c`
   - `assets/fixtures/ik-toggle-off-nocam.vmd` `aabae791aaf44fdc0e8ef2e80a8670988ac76c6f7ac801a3872ecda81707d4ea`
   - `assets/fixtures/camera-only.vmd`（合法用法正例：骨/形态/IK 段全空、相机 3 键；**注意**：它由票 25 生成于票 24 修好**之前**，后来按票 26 重新生成过 ⇒ 见票 26）
   - ★ 两份 `-nocam` 与 **MMD 实际消费过**的采集成品**逐字节相同**（`.dsh/ground/collect2/ikon-nocam/ikon-nocam.vmd`、`ikoff-nocam/ikoff-nocam.vmd`）⇒ 那两份真值**直接适用于仓库样机**。
3. **能红用例** `tests/test_fixture_channel_discipline.py`（13 条）：判据由 manifest 的 `vmd_kind`/`tracks`/`measures`/`pollution` 驱动（**无文件名特判**），另有一条**只看字节**的两方向不变量（`bone_keys` 非空 ⇒ `camera_keys` 必空，反之亦然）。反证：给模型动作加 1 条相机键 ⇒ 红；撤掉某份的违规登记 ⇒ 红。
4. **`tests/test_03_motion.py` 前提纠正**（一次性授权，只改那一个方法 + 私有 helper）：该断言原本假设「**每份** VMD 都有骨键」—— **那是错的前提**（合法的 VMD 可以只有相机段）。改为按类分派：模型动作逐键对账插值块真实布局（原强度不变）；相机动作改判「相机段有键 + 骨/形态/IK 段全空」；类的判据**从字节推**并与 manifest **交叉断言**（否则生成器贴错标签就能骗过校验者）；走相机分支的集合必须**恰好**等于声明为相机动作的集合。**分类：(b) 前提本身错了**，不是「数字过期」。

## 取舍：既有 9 份带相机段的 VMD **登记而不重造**

`single-body-drop.vmd` / `single-joint-pendulum.vmd` / `chain-hang.vmd` / `single-leg-ik.vmd` / `append-chain.vmd` / `collision-pair.vmd` / `pmx21-soft-body.vmd`（7 份老样机）+ `ik-toggle-on.vmd` / `ik-toggle-off.vmd`（票 16 那对）。
理由：它们的 sha256 被 manifest 与**已入库的真值 provenance** 钉着，而**重造会使「真值 ↔ 它当时消费的输入」这条链失效**；且我们不能声称相机块对采集结果无影响（相机段**存在**已被证明会改变读取行为）。⇒ 只登记为**已知违规/历史负例**，sha256 冻结。**新样机不再允许这么写**（生成器当场失败）。

## 未证项

- `camera-only.vmd` 是我们**写侧**产出的相机动作，**尚未喂给真实 MMD** ⇒ 「我们新写的相机段现在被 MMD 认了」**没有实测**（只有字节与 MMD/mmd_tools 一致，见票 24）。
- 既有 9 份的「MMD 读不到其后的段」这一因果来自票 16 的对账，**没有被本轮改动重新验证**，只是把因果固化成不变量。
- 生成器的「当场失败」只覆盖 `Fixture` 路径；`make_malformed()` 手搓的畸变样本不走这条路（它们本来就该是坏的）。
