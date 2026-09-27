# 07: ABC 导出

**What to build:** 交付一条与 VMD 平行的、面向外部渲染器的通路：逐帧的最终几何。

**Blocked by:** 05

**Status:** in-progress（第一段 t07a 已交付；第二段 t07b 接场景/物理）

- [ ] 逐帧蒙皮顶点被导出为外部软件可读的 ABC
- [ ] 不含相机轨道（相机走 VMD 相机轨道）
- [ ] 帧率与采样率来自场景的仿真设置，并与 manifest 记录一致
- [ ] 用外部读取器（无头 Blender 导入）验证帧数与顶点位置在容差内一致

## Comments

**2026-09-28 第一段（t07a）** · 分支 `t07-abc`（基于 `4e55f42`）· 提交 `a62074e`（vendoring + 写出器 + 自检算子 + 验收脚本）、`fc22ed6`（绕向规则做成公共 helper + CLI 缝断言）

这一段**故意不接场景/物理**，先把「写出器 + 外部读取器验收通路」立起来（`export_abc` 算子留给第二段 t07b）。

### 交付

- **vendoring**：`third_party/alembic/`（tag `1.8.12` @ `6f59e4d0c9012c67e242da510b31d96504db8e01`，275 文件）、
  `third_party/imath/`（tag `v3.2.1` @ `fbcfb9833fe78277299080e8700fcf749a468bb0`，56 文件）。
  两份 `.gitattributes`（`* -text`）**先于 `git add`** 落盘；提交后 `git ls-files --eol` 全部是
  `i/lf w/lf attr/-text`（票 01 的 autocrlf 归一化坑没有重演）。两个目录各有 README.md：
  上游 URL/tag/commit、逐项复制与排除清单、确切 configure 开关、许可与 THIRD_PARTY_NOTICES 需要的原文段落。
- **CMake 接入**（`src/export/CMakeLists.txt`，vendored 的 CMakeLists 一个字没改）：照 recon §2.2 的开关
  `add_subdirectory` 进来（`USE_TESTS/BINARIES/EXAMPLES/HDF5/ARNOLD/MAYA/PRMAN/PYALEMBIC=OFF`、
  `ALEMBIC_SHARED_LIBS=OFF`、`ALEMBIC_BUILD_LIBS=ON`、`QUIET=ON`），并在之后**强制**
  `set_property(TARGET Alembic|Imath PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")`（plan §4.2）。
- **`src/export/abc_file.h/.cpp`**：`write_poly_mesh_abc()` —— Ogawa、均匀 TimeSampling `1/fps`、
  只写逐帧 `P`（固定拓扑）、**不写相机、不写 Xform**；失败给明确错误串并删掉半截产物；
  同一输入两次写出逐位相同。头文件写清了 `abc = (x, y, -z)` 与面绕向两条约定，
  `abc_face_indices_from_internal()` 把绕向规则做成可断言的公共 helper。
- **算子 `abc_selftest --output --expected-file`**（plan §5）：26 顶点 / 24 四边形的**非对称闭合**合成网格
  （3×3×3 表面 + 剪切），5 帧 @30fps，逐帧位移含沿 z 的分量；同时 dump Blender 侧期望顶点 JSON
  与真正落盘的 `abc_face_indices`。
- **`tests/test_07_abc.py`**：6 个用例，只经 subprocess 跑 `mmdm`，**不依赖 Blender**
  （含「两次写出逐位相同」「Ogawa 魔数/版本头」「闭合体有向边两两配对」「abc_face_indices 是内部面顺序的逐面反转」）。
- **`tests/blender/abc_check.py` + `tools/blender_abc_check.bat`**：外部读取器验收，离线人工跑，
  不进 `tools/test.bat`。

### 验收证据（本机实跑）

1. **逐字节**：`tools/verify_alembic_vendor.py`
   - 作者树：`alembic ref 275 / vendor 275，manifest sha256 1071653cd733dc421a18780b82b41a67dd812ddc129819bd7d4015614ecee33a`；
     `imath ref 56 / vendor 56，manifest sha256 b6f8f4f635bc01965a6cd48407a01a44c901ff48d2c2984a5a46ad03996769df`。
   - **从版本库 checkout 出来的树**（plan §7）：`git worktree add --detach .dsh/wt/t07-final fc22ed6` 之后跑同一脚本
     → 同样的 manifest sha256，`VERDICT : 逐字节一致，未打补丁`。
   （第一次用的目录名 `.dsh/wt/verify-t07a` 与 tech lead 的一次性验证路径撞名，被对方的 `rm -rf` 清掉；
   同一份证据已在 `.dsh/wt/t07-final` 完整重做。）
2. **干净检出上的全量构建 + 全部测试**：`.dsh/wt/t07-final` 里 `cmd //c tools\test.bat`
   → configure → 237 步编译 → `Ran 25 tests in 2.663s` / `OK` / `[OK] 25 个用例全部通过` / `[OK] tests`，
   退出码 0（链接没有任何 LNK2038）。
3. **运行时库**：`build.ninja` 里 231 条 `FLAGS` 全部含 `-MD`、整个构建图 `/MT` 出现 0 次
   （Alembic 的 TU 实测 `FLAGS = /DWIN32 /D_WINDOWS /EHsc /EHsc /O2 /Ob2 /DNDEBUG -std:c++17 -MD`）；
   `mmdm.exe`（863 KB）把 `Alembic.lib` 一次性链进来，**全程没有 LNK2038**。
4. **算子**：`mmdm abc_selftest --output … --expected-file …` rc=0
   → `[INFO] abc_selftest: 26 verts / 24 faces / 5 frames @30fps object=selftest_mesh`；
   产物 3513 B，头 8 字节 `4f 67 61 77 61 ff 00 01`（Ogawa + version 1）。
   失败面：写到不存在的目录 → rc=1 + `[FAIL] write_poly_mesh_abc(…): Alembic threw: … Could not open file`
   且不留下半截文件；缺参数 → rc=2。
5. **Blender 5.2.1 无头往返**（`cmd //c tools\blender_abc_check.bat`，作者树与 `t07-final` 检出各跑一次，rc=0）：

   | 项 | 实测 |
   |---|---|
   | 帧范围 / fps | `[0, 4]` / 30（5 个采样，帧 0..4 全部落在同一序号采样上） |
   | 顶点 / 面 | 26 顶点 / 24 四边形，面顶点数一致 |
   | **逐帧逐顶点最大绝对误差** | **4.977e-09**（容差 1e-5） |
   | **面绕向** | **outward 24/24，右手定则体积 +7.307170**（法线朝外） |
   | loop 顺序 | Blender `[3, 4, 1, 0]` = reverse(ABC faceIndices `[0, 1, 4, 3]`) |

### §11 遗留风险①（det = -1 镜像下的面绕向）—— 结案

坐标那一步是对的：写 `abc = (x, y, -z)`，Blender 显示 `(x, z, y)`，逐顶点误差 5e-9。
但**绕向必须额外反转一次**，否则法线整体朝内：

- **ABC/Alembic 的 `faceIndices` 约定是「从外面看顺时针」**（右手定则朝内）；内部 MMD/PMX 约定相反
  （依据：mmd_tools 导入 PMX 时顶点做 `Vector(pv.co).xzy`、面顺序原样拷贝，模型法线朝外）。
- Blender 的 Alembic 导入端**自己还会再反转一次**每个 loop：实测
  `blender polygon.vertices == reverse(faceIndices)`（24/24 面全中）。
- 两种写法实测：**不反转** → Blender 侧 outward **0/24**、右手定则体积 **−7.289834**（朝内）；
  **反转** → outward **24/24**、体积 **+7.307170**（朝外）。

因此 `write_poly_mesh_abc()` 内部逐面反转索引（`abc_face_indices_from_internal()`），
输入口径统一为「内部/PMX 约定」；**t07b 从场景模型拿面时不要再翻转第二次**。

### 与 plan / recon / 任务描述的偏离

1. **报告位置**：任务描述里的 `.scratch/cli-bake-pipeline/recon/abc-recon.md` 与 plan §11 在 t07 worktree
   （`4e55f42`）里都不存在（那时还没并 plan）。实际依据是主仓库
   `D:\…\mikumikudream\.scratch\cli-bake-pipeline\plan.md` §11 与 `.dsh/vendor/abc-recon/README.md`（即 abc-recon 正文）。
2. **ABC 文件里没有 fps 字段**：Blender 的时间→帧换算用**当前场景的 fps**。实测 5 个 1/30 s 的采样
   在默认 24fps 场景里只覆盖到帧 `[0, 3]`；把 `scene.render.fps` 先设成 30 才得到 `[0, 4]`。
   recon §3.2 报「fps 24 与文件一致」是巧合（文件恰好也是 24fps）。→ `tests/blender/abc_check.py` 导入前显式设 fps。
   **票 08 的 manifest 必须承载 fps 这一条"消费方还原时间轴"所需的充分信息。**
3. **Imath 只能 `add_subdirectory`**（静态构建没有 install 前缀），由此不得不 `IMATH_INSTALL=ON`（默认值）
   来满足 Alembic 的 `export(TARGETS)` 检查，并补一个 INTERFACE 头文件根（Alembic 的
   `#include <Imath/half.h>` 是安装布局写法，子项目形态只导出 `…/src/Imath`）。
   两条 configure 报错原文与细节见 `third_party/imath/README.md`。
4. `AbcMeshSpec` 比票面草案多一个 `object_name`；面拓扑用 `face_vertex_counts` + `face_indices`
   展平形式（任意 n 边形，不再单列三角形/四边形）。
5. `third_party/imath/README.md` 覆盖了上游同名文件（vendored 目录根只能有一个 README.md，
   `tools/verify_alembic_vendor.py` 的参考清单里因此不含上游 README.md）。
6. 验收脚本用 `tests/blender/abc_check.py`（不用 recon 里的 `blender_check.py`）：多了 fps 预设、
   闭合体绕向判定、以及「Blender loop == reverse(ABC faceIndices)」的断言。

### 第二段（t07b）待做

`export_abc` 算子（场景/物理 → 逐帧蒙皮顶点 → 本写出器）、与 manifest 的 fps/路径记录对齐、
并确认内部场景模型给出的面顺序确实是「内部/PMX 约定」（`abc_face_indices_from_internal()` 的位置要跟着它走）。
验收仍以**外部读取器往返**为硬门槛，不用自研读侧自证。
