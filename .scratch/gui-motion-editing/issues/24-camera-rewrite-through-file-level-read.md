# 24: camera_dump --rewrite 从 io::read_vmd_file 起手 —— 真实采集的整文件逐字节复现

**What to build:** 让相机重写路径也走「文件级读入」，把票 23 之后**仅剩的两条与键顺序无关的损失**补掉，
使**真实采集**的整文件 `cmp` 成为可能，并把 `tests/test_04c_camera.py` 里那条 `assertNotEqual` 的降级断言升级成 `assertEqual`。

**Status:** resolved

**Blocked by:** None（票 23 已落地：`io::read_vmd_file` / `parse_vmd_bytes` / `VmdFile::self_shadow_keys` 都在）

**背景（票 23 的交接）**：票 23 之后，`.dsh/ground/collect2/cam-authored.vmd` 的**整文件读→写已经逐字节相同**
（416 字节，sha256 `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063`，相机键顺序
`0,15,7,26,30` 原样保留）。但**相机算子**（`src/eval/camera_dump_operator.cpp` 的 `--rewrite`）走的还是
内部动作模型那条路，于是仍然少两份东西：

1. 模型名字段里 **NUL 之后的残串**（例如 `on Data`）—— 内部动作模型不装；
2. **灯光段**（32 字节）与**自阴影段**（13 字节）—— 内部模型里没有，写出去就没了（净少 37 字节 = 32 + 13 − 两个段计数 8）。

票 23 已经把这两样都做进 `io::VmdFile` 了，所以这一票是**接线**，不是重新发明。

## 要做的事

- [x] `camera_dump --rewrite` 改成从 `io::read_vmd_file` 起手（写侧仍是唯一的 `io::write_vmd`），
      相机段的改写只动相机键，其余段与字节原样带过。
- [x] 正向验收：`.dsh/ground/collect2/cam-authored.vmd` 与 `cam-authored-2.vmd` 经 `--rewrite` 后
      **整文件 `cmp` 相同**（真值现场走 `tests/ground_truth.py`，不在本机就按票 01 的 skip 契约：
      原因 + 全部候选 + 取回命令）。给出字节数与 sha256。
- [x] 把 `tests/test_04c_camera.py` 的降级断言升级成**整文件 `assertEqual`**；注释里写明这条限制是**怎么被撤掉的**
      （票 23 的键顺序 + 本票的两段与残串）。
- [x] **反证**：把「原样带过灯光/自阴影段」拆掉（或把模型名残串清零）⇒ 升级后的 `assertEqual` **必须红**
      （先红 → 还原 → 绿）。
- [x] 不许弄红：`tests/test_04c_camera.py` 既有 18 条、`test_23_vmd_key_order.py` 9 条、
      `test_io_vmd_curve_semantics.py`、`test_12_key_order.py`，以及所有 bake/collapse 的逐字节验收。

## 边界

- **拥有**：`src/eval/camera_dump_operator.cpp`、`src/eval/camera.{h,cpp}`（仅当确有必要）、
  `src/eval/motion_sampler.{h,cpp}`（**只许追加**）、`tests/test_04c_camera.py`、`tests/**`（新建）,
  `.scratch/gui-motion-editing/issues/24-*.md`。
- **不许碰**：`src/io/**`（票 23 刚交付；若要改，先在报告里说明为什么必须）、`src/cli/**`、`src/operators/**`、
  `src/bake/**`、`src/physics/**`、`src/report/**`、`src/gui/**`、`src/core/scene.h`、`cmake/**`、
  `tools/**`、`scripts/**`、`assets/**`、`profiles/**`、`docs/adr/**`、`tests/run_all.py`、`tests/ground_truth.py`。

## Comments

**状态：待验收的完成版**（实现 + 用例 + 反证都在，见下）。分支 `impl/t24-camera-file-level`，基线 `076031a`。

### 改法（只在 `src/eval/camera_dump_operator.cpp`；`src/io/**` 一个字节都没动）

1. `--rewrite` 改成从 `io::read_vmd_file` 起手（写侧仍是唯一的 `io::write_vmd`）：文件级读进来之后
   `io::VmdFile out_file = rewrite_source;`，**只**把 `camera_keys` 换成内部求值模型改写出来的那些，
   其余段（模型名字段含 NUL 之后的残串、灯光段、自阴影段、表示枠段、版本）原样带过。
   相机段仍然从**内部动作模型**改写 —— 那正是本算子要验证的那条往返；若连相机键也原样拷回去，
   这个算子就只剩「复制文件」，相机段的往返断言会退化成恒真（自证不算证据）。
2. 守卫加严：除了原来的内部模型三个 track，还看**文件级**的 bone/morph/ik 三个段（那份视图才是
   「原样带过」的东西）。混装文件照旧 rc=1 + 点名 camera-only。
3. 新增一条**自检**（与 `src/io` 读侧自检同一条纪律）：把文件级模型自己重编码一遍，与改写后的重编码
   逐字节比；不是恒等就点名首差偏移（`camera_dump.rewrite_camera_section_not_identity`），绝不静默换字节。
   会红的路：相机键的投影字节不是 0/1（内部模型那边是 `bool`，字节 2 会被写成 1）。

### 正向验收（真资产，整文件 `cmp`）

| 文件 | 字节 | sha256 | `--rewrite` 之后 |
|---|---|---|---|
| `collect2/cam-authored.vmd` | 416 | `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063` | 416 字节、同 sha256、`cmp` 无输出 rc=0 |
| `collect2/cam-authored-2.vmd` | 233 | `f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55` | 233 字节、同 sha256、`cmp` 无输出 rc=0 |

（改之前：416 → 379、233 → 196，各少 37 字节 = 模型名残串 7 + 灯光段 32 + 自阴影段 13 − 两个段计数 8。）

### 用例升级（`tests/test_04c_camera.py` 18 → 19 条）

* `test_real_mmd_unsorted_camera_keys_are_handed_back_in_file_order`：降级断言（`assertNotEqual` +
  手工拼出「去掉那两条差别之后的剩余字节」）**撤销**，换成整文件 `assertEqual`；docstring 写清这条限制
  是**怎么**被一步步撤掉的（票 23 的键顺序 → 票 24 的模型名残串 + 灯光/自阴影两段）。
* `test_real_mmd_camera_section_round_trips_byte_for_byte`（cam-authored-2）：同样升级成整文件 `assertEqual`，
  并把「这份产物确实带残串 + 1 条灯光 + 1 条自阴影」留成**前提**断言（否则这条用例抓不到东西）。
* 新增 `test_the_rewrite_names_a_camera_byte_the_internal_motion_cannot_carry`：投影字节 = 2 的负例
  （必须点名 + 首差偏移）；正控是相机-only 样机那条（`assertNotIn`，改写恒等 ⇒ 不许报）。

### 反证（先红 → 还原 → 绿，源码级）

把 `out_file.light_keys.clear(); out_file.self_shadow_keys.clear();` 插在 `io::VmdFile out_file = rewrite_source;`
之后（= 拆掉「灯光/自阴影原样带过」）⇒ 重建 ⇒ `test_04c_camera.py`：

* **红**：`Ran 19 tests / FAILED (failures=2)` —— cam-authored-2 的尾段断言与 cam-authored 的**整文件
  `assertEqual`**（源 416 / 写回 379 字节，两个 sha256 都贴在报错里）；新守卫用例与另外 16 条仍绿
  （它判的是另一个性质，分工正确）。
* 还原（源文件 sha256 回到 `8537a486f3704f48942c9210b986cbabe6ed964911a3e416a341f323511f610e`）+ `touch`
  + 重建 ⇒ **绿**：`Ran 19 tests / OK`。

### 不许弄红（逐条）

`test_04c_camera.py` 19 条、`test_23_vmd_key_order.py` 9 条、`test_io_vmd_curve_semantics.py` 5 条、
`test_12_key_order.py` 1 条、`test_24_camera_interp_byte_order.py` 8 条、`test_06_bake.py` 12 条、
`test_10_whole_motion_fold.py` 25 条、`test_08_*.py` 93 条：**全绿、0 条 skip**。
全量（带 Qt）：`Ran 791 tests / OK / [SKIP-CENSUS] 0 条`（基线 790 + 本票新增 1）。

### 已知边界 / 没证到的（要报的）

* **VMD 0001 与「尾部有多余字节」这两类输入根本走不到 `--rewrite`**：它们在上一步 `load_motion_file`
  （nanoem 解析 + 消费字节数校验）就已经被点名拒绝了。实测（本票的原始输出）：
  把相机样机的签名字节 `'2'` 改成 `'1'` ⇒ `[FAIL] cannot read motion '...': nanoem rejected the motion:
  NANOEM_STATUS_ERROR_INVALID_SIGNATURE (100)`、rc=1、不产出文件；给样机尾部加 4 个 0 字节 ⇒
  `[FAIL] ... nanoem consumed only 257 of 261 bytes: the declared keyframe counts do not add up to the file size
  (the rest would be silently dropped), so we refuse the file`、rc=1、不产出文件。两条在票 24 之前就是这样，
  本票没动它们（这条失败分支在 `load_motion_file` 那一步，位置在 `--rewrite` 之前）。
* 因此 `--rewrite` 里新增的 `io::read_vmd_file` 失败分支（`cannot read motion ... at the file level`）
  **我没能构造出会走到它的输入** —— 它是防守性的（文件级读入失败绝不静默退回内部动作模型那条路），
  这条分支**没有实测证据**。
* **投影字节不是 0/1 / 同一帧两个相机键**这类"内部模型装不下"的文件：改写**不是**恒等，本票选择
  **点名**（`camera_dump.rewrite_camera_section_not_identity` + 首差偏移）而不是拒绝，也不静默换字节。
* `--rewrite` 现在把输入读两遍（nanoem 一遍 + 文件级一遍）。
