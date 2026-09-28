# 24: camera_dump --rewrite 从 io::read_vmd_file 起手 —— 真实采集的整文件逐字节复现

**What to build:** 让相机重写路径也走「文件级读入」，把票 23 之后**仅剩的两条与键顺序无关的损失**补掉，
使**真实采集**的整文件 `cmp` 成为可能，并把 `tests/test_04c_camera.py` 里那条 `assertNotEqual` 的降级断言升级成 `assertEqual`。

**Status:** ready-for-agent

**Blocked by:** None（票 23 已落地：`io::read_vmd_file` / `parse_vmd_bytes` / `VmdFile::self_shadow_keys` 都在）

**背景（票 23 的交接）**：票 23 之后，`.dsh/ground/collect2/cam-authored.vmd` 的**整文件读→写已经逐字节相同**
（416 字节，sha256 `63d71f8498328b3601057d551db55a716c6eb653d8195310dc7aaad67419b063`，相机键顺序
`0,15,7,26,30` 原样保留）。但**相机算子**（`src/eval/camera_dump_operator.cpp` 的 `--rewrite`）走的还是
内部动作模型那条路，于是仍然少两份东西：

1. 模型名字段里 **NUL 之后的残串**（例如 `on Data`）—— 内部动作模型不装；
2. **灯光段**（32 字节）与**自阴影段**（13 字节）—— 内部模型里没有，写出去就没了（净少 37 字节 = 32 + 13 − 两个段计数 8）。

票 23 已经把这两样都做进 `io::VmdFile` 了，所以这一票是**接线**，不是重新发明。

## 要做的事

- [ ] `camera_dump --rewrite` 改成从 `io::read_vmd_file` 起手（写侧仍是唯一的 `io::write_vmd`），
      相机段的改写只动相机键，其余段与字节原样带过。
- [ ] 正向验收：`.dsh/ground/collect2/cam-authored.vmd` 与 `cam-authored-2.vmd` 经 `--rewrite` 后
      **整文件 `cmp` 相同**（真值现场走 `tests/ground_truth.py`，不在本机就按票 01 的 skip 契约：
      原因 + 全部候选 + 取回命令）。给出字节数与 sha256。
- [ ] 把 `tests/test_04c_camera.py` 的降级断言升级成**整文件 `assertEqual`**；注释里写明这条限制是**怎么被撤掉的**
      （票 23 的键顺序 + 本票的两段与残串）。
- [ ] **反证**：把「原样带过灯光/自阴影段」拆掉（或把模型名残串清零）⇒ 升级后的 `assertEqual` **必须红**
      （先红 → 还原 → 绿）。
- [ ] 不许弄红：`tests/test_04c_camera.py` 既有 18 条、`test_23_vmd_key_order.py` 9 条、
      `test_io_vmd_curve_semantics.py`、`test_12_key_order.py`，以及所有 bake/collapse 的逐字节验收。

## 边界

- **拥有**：`src/eval/camera_dump_operator.cpp`、`src/eval/camera.{h,cpp}`（仅当确有必要）、
  `src/eval/motion_sampler.{h,cpp}`（**只许追加**）、`tests/test_04c_camera.py`、`tests/**`（新建）,
  `.scratch/gui-motion-editing/issues/24-*.md`。
- **不许碰**：`src/io/**`（票 23 刚交付；若要改，先在报告里说明为什么必须）、`src/cli/**`、`src/operators/**`、
  `src/bake/**`、`src/physics/**`、`src/report/**`、`src/gui/**`、`src/core/scene.h`、`cmake/**`、
  `tools/**`、`scripts/**`、`assets/**`、`profiles/**`、`docs/adr/**`、`tests/run_all.py`、`tests/ground_truth.py`。
