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

**状态：待验收的完成版**（tech lead 的三条裁决已落地，见最后一节）。分支 `impl/t24-camera-file-level`，
基线 `076031a`；第一笔 `ded905d`（技术负责人已合进 master `22d1a89`），本节对应其后的那一笔新提交。

### 改法（只在 `src/eval/camera_dump_operator.cpp`；`src/io/**` 一个字节都没动）

1. `--rewrite` 改成从 `io::read_vmd_file` 起手（写侧仍是唯一的 `io::write_vmd`）：文件级读进来之后
   `io::VmdFile rewrite_output = rewrite_source;`，**只**把 `camera_keys` 换成内部求值模型改写出来的那些，
   其余段（模型名字段含 NUL 之后的残串、灯光段、自阴影段、表示枠段、版本）原样带过。
   相机段仍然从**内部动作模型**改写 —— 若连相机键也原样拷回，这个算子就只剩「复制文件」，这条往返断言会
   退化成**恒真**（自证不算证据）。
2. 守卫加严：除了原来的内部模型三个 track，还看**文件级**的 bone/morph/ik 三个段（那份视图才是「原样带过」
   的东西）。混装文件照旧 rc=1 + 点名 camera-only。
3. **自检 = rc=1 拒绝**（技术负责人裁决 ①）：把「文件级模型自己重编码」与「改写后的重编码」逐字节比，
   不是恒等 ⇒ rc=1 + 点名首差偏移（`camera_dump.rewrite_camera_section_not_identity`），**不留任何产物**
   （判据放在写出任何产物**之前** ⇒ 连 `--output` 的 JSONL 也不写）。判据与 `collapse.source_not_reproducible`
   同一形状：「要么原样带过、要么点名拒绝，不许静默改字节」。会红的路：相机键的投影字节不是 0/1
   （内部模型那边是 bool）、或同一帧两个相机键。
4. 代码注释里**如实登记**（技术负责人裁决 ②）：`io::read_vmd_file` 失败那条分支**今天从 CLI 走不到** ——
   VMD 0001 与「尾部有多余字节 / 段计数与文件大小对不上」都在上一步 `load_motion_file`（nanoem 的解析 +
   消费字节数校验）先被点名拒绝。它是防守性的（文件级读入失败绝不静默退回内部动作模型那条路），
   **没有实测证据**，不写跨边界的单测去凑覆盖率。

### 正向验收（真资产，整文件 `cmp`）

| 文件 | 字节 | sha256 | `--rewrite` 之后 |
|---|---|---|---|
| `collect2/cam-authored.vmd` | 416 | `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063` | 416 字节、同 sha256、`cmp` 无输出 rc=0 |
| `collect2/cam-authored-2.vmd` | 233 | `f060b2e3195af399212295158be020c6507275100e3a91eac175db9344afbc55` | 233 字节、同 sha256、`cmp` 无输出 rc=0 |

（改之前：416 → 379、233 → 196，各少 37 字节 = 模型名残串 7 + 灯光段 32 + 自阴影段 13 − 两个段计数 8。
把自检改成 rc=1 之后这两份真资产**仍然成功** —— 「装不下」的拒绝没有扩成「一律拒绝」。）

### 用例升级（`tests/test_04c_camera.py` 18 → 19 条）

* `test_real_mmd_unsorted_camera_keys_are_handed_back_in_file_order`：降级断言（`assertNotEqual` +
  手工拼出「去掉那两条差别之后的剩余字节」）**撤销**，换成整文件 `assertEqual`；docstring 写清这条限制
  是**怎么**被一步步撤掉的（票 23 的键顺序 → 票 24 的模型名残串 + 灯光/自阴影两段）。
* `test_real_mmd_camera_section_round_trips_byte_for_byte`（cam-authored-2）：同样升级成整文件 `assertEqual`，
  并把「这份产物确实带残串 + 1 条灯光 + 1 条自阴影」留成**前提**断言（否则这条用例抓不到东西）。
* `test_the_rewrite_refuses_a_camera_byte_the_internal_motion_cannot_carry`（新）：投影字节 = 2 ⇒ 断言
  rc=1 + 点名 + **首差 byte 122** + `--rewrite` 产物**与** `--output` 的 JSONL 都不存在；正控是相机-only
  样机那条（`assertNotIn` ⇒ 改写恒等的文件仍成功，守卫不许退化成"一律拒绝"）。

### 反证 A（先红 → 还原 → 绿，源码级）：拆掉「灯光/自阴影原样带过」

把 `out_file.light_keys.clear(); out_file.self_shadow_keys.clear();` 插在 `io::VmdFile out_file = rewrite_source;`
之后（= 拆掉「原样带过」）⇒ 重建 ⇒ `test_04c_camera.py`：

* **红**：`Ran 19 tests / FAILED (failures=2)` —— cam-authored-2 的尾段断言与 cam-authored 的**整文件
  `assertEqual`**（源 416 / 写回 379 字节，两个 sha256 都贴在报错里）；新增的守卫用例与另外 16 条仍绿。
* 还原（源文件 sha256 回到 `8537a486f3704f48942c9210b986cbabe6ed964911a3e416a341f323511f610e`）+ `touch`
  + 重建 ⇒ **绿**：`Ran 19 tests / OK`。

### 反证 B（先红 → 还原 → 绿，源码级）：把「拒绝」改回「照常产出」（裁决 ① 的反证）

把 `return fail(refusal);` 换成 `result.log.push_back(log_line(LogLevel::Warn, refusal));` ⇒ 重建 ⇒
`test_04c_camera.py`：

* **红**：`Ran 19 tests / FAILED (failures=1)` —— `test_the_rewrite_refuses_a_camera_byte_the_internal_motion_cannot_carry`
  报 `AssertionError: 0 != 1`，日志里同时能看到 `[WARN] camera_dump.rewrite_camera_section_not_identity ...
  first difference is at byte 122` 与**两个产物都写出来了**（`[INFO] rewrote 3 camera keyframes ...`）——
  正是被禁的「静默改字节照常产出」那一格。
* 还原（源文件 sha256 回到 `f1a57b2d4fd75b553176c4be6e38a8a55896804741468462318bde39d2ce6e3b`）+ `touch` + 重建
  ⇒ **绿**：`Ran 19 tests / OK`。

★ 口径（2026-09-30 追记）★ 上面那个还原值（`src/eval/camera_dump_operator.cpp`）是**当时的检出字节**（CRLF 时代）：**历史转抄、不是判据**。
这类字节今天由 ADR-0016 的**逐路径行尾规则**决定；同一份内容在不同 `core.autocrlf` 下检出的字节不同 —— 这正是行尾政策那一轮要消灭的那件事，所以这种 raw 值**既复算不出来、也不该拿来当判据**（要按字节判它，先给它一条规则）。

### 不许弄红（逐条）

`test_04c_camera.py` 19 条、`test_23_vmd_key_order.py` 9 条、`test_io_vmd_curve_semantics.py` 5 条、
`test_12_key_order.py` 1 条、`test_24_camera_interp_byte_order.py` 8 条、`test_06_bake.py` 12 条、
`test_10_whole_motion_fold.py` 25 条、`test_08_*.py` 93 条：**全绿、0 条 skip**。
全量（带 Qt，`MMDM_QT_ROOT=.../6.11.2/msvc2022_64`）：`Ran 791 tests / OK / [SKIP-CENSUS] 0 条`（基线 790 + 新增 1）。

### 已知边界 / 没证到的（要报的）

* `io::read_vmd_file` 失败那条分支**从 CLI 不可达**（见「改法」第 4 条）：VMD 0001 与「尾部多余字节」
  都在上一步被 nanoem 先拒（实测输出：`NANOEM_STATUS_ERROR_INVALID_SIGNATURE (100)`、
  `nanoem consumed only 257 of 261 bytes`）。**如实登记 ≠ 漏项**；不写跨边界的单测。
* 「内部模型装不下」的相机字节：**点名拒绝**（rc=1 + 首差偏移 + 不留产物），不照常产出、也不静默改字节。
* `--rewrite` 现在把输入读两遍（nanoem 一遍 + 文件级一遍），**没有性能基准**（技术负责人裁决 ③：收下）。

## Rulings（tech lead，落地记录）

① 「改写不是恒等」那条自检**改成 rc=1 拒绝**（WARN + 照常产出落在「静默改字节」那一格，被本仓规矩禁止）；
② `io::read_vmd_file` 失败那条走不到的分支**只做披露**（代码注释 + 票面），不许伸进 `src/io` 写跨边界单测；
③ 输入读两遍、无性能基准：收下，写进票面。
另外确认：**相机段仍走内部模型**是对的（否则往返断言退化成恒真 = 自证）；`src/io/**` 一个字节没动。
