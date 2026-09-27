# 07: ABC 导出

**What to build:** 交付一条与 VMD 平行的、面向外部渲染器的通路：逐帧的最终几何。

**Blocked by:** 05

**Status:** in-progress（t07a + t07a4 已交付：写出器、真模型静置姿态、绕向在真资产上闭环；
第二段 t07b 接场景/物理 —— 仍然 Blocked by 05，集成基线上还没有 `src/eval`/`src/physics`）

- [ ] 逐帧蒙皮顶点被导出为外部软件可读的 ABC
- [ ] 不含相机轨道（相机走 VMD 相机轨道）
- [ ] 帧率与采样率来自场景的仿真设置，并与 manifest 记录一致
- [x] 用外部读取器（无头 Blender 导入）验证帧数与顶点位置在容差内一致
      （合成体：5 采样 @30fps、最大误差 4.977e-09；真模型 `hutao.pmx`：静置姿态单采样、最大误差 5.000e-08）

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
  与真正落盘的 `abc_face_indices`。（t07a4 另加两个**可选**参数 `--model` / `--flip-winding`，
  见下面 t07a4 一节；老调用逐字不变。）
- **`tests/test_07_abc.py`**：6 个用例，只经 subprocess 跑 `mmdm`，**不依赖 Blender**
  （含「两次写出逐位相同」「Ogawa 魔数/版本头」「闭合体有向边两两配对」「`abc_face_indices` 是内部面顺序的
  原样透传」——最后这条的**方向**在 t07a4 被真模型纠正，见 §11）。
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

### §11 遗留风险①（det = -1 镜像下的面绕向）

坐标那一步是对的：写 `abc = (x, y, -z)`，Blender 显示 `(x, z, y)`，逐顶点误差 5e-9。

**⚠️ t07a 第一版的结论「绕向必须额外反转一次」是错的，已在 t07a4 用真模型改正**（下面保留原推理，
因为它正是错误来源：那一步推理在「不同坐标系下谈同向」时把镜像数了两遍）。

**t07a 第一版（错）**：以为「内部 MMD/PMX = 从外面看逆时针、ABC = 从外面看顺时针」，
所以写出器逐面反转一次；合成闭合体当时也报「不反转 → outward 0/24、体积 −7.289834；
反转 → outward 24/24、体积 +7.307170」，看起来证据很硬。**但那是自证**：那块合成网格的面顺序
是我按同一个（错误）信念造的，两者一起错就抵消了。

**t07a4（对）**：真资产的事实是**内部（PMX）的面顺序在 `(x,y,z)` 数值读法下右手定则朝外** ——
直接读 `hutao.pmx` 原始字节（完全不经 nanoem）算「面顺序的右手定则法线 · 该面顶点法线均值」：
**23739/23944 = 0.9914 同向**（翻过来 205/23944 = 0.0086）。
而写 ABC 的 `(x, y, -z)` 是一个**镜像**（det = −1）：镜像把「右手定则朝外」翻成「右手定则朝内」，
这**正好**就是 Alembic 的 `faceIndices` 约定（「从外面看顺时针」）。所以同一串索引**原样搬过去就对了**，
再翻一次等于把模型写成里外颠倒 —— 第一版就是在这里把镜像数了两遍。

Blender 侧（外部读取器）的 A/B，真模型 `hutao.pmx`（18609 顶点 / 23944 面、单采样静置姿态）：

| 写法 | Blender 侧「面几何法线 · 资产法线」同向 | 结论 |
|---|---|---|
| **原样透传（现在的做法）** | **23739/23944 = 0.9914** | 全部检查通过、rc=0 |
| `--flip-winding 1`（故意翻回去） | **205/23944 = 0.0086** | 该检查 **FAIL、Blender 退出码 3** |

两个数字正好互补（23944 − 205 = 23739），阈值取 0.95。判据是**资产接地**的：真人模型是开片
（头发/衣摆），体积与「外向」无定义，但 PMX 自带逐顶点法线，所以用「按绕向算的几何法线 ·
该面顶点法线均值」逐面判，且**在 Blender 读回的网格上算**（不在 C++ 里自证）。
退化面（面积近零/法线为零）单独计数、不进比例：实测 **0** 个。

副作用：`abc_selftest` 的合成网格也改成「原样给出」（原先是先自己翻一次再让写出器翻回来），
两次反转抵消，所以**合成用例落盘的 ABC 字节一个字节都没变**（`cmp` 对比改动前后产物：
identical），t07a 的那些数字（4.977e-09、outward 24/24、+7.307170）全部原样成立，
变的只是「口径」和 `abc_face_indices == face_indices` 这条断言。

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

### t07a4：真模型静置姿态 + 资产接地的绕向 A/B（tech lead 2026-09-28 批准动 plan §5 参数表）

**为什么加这一段**：合成闭合体只能证「我们自洽」，证不了「我们的约定和真资产一致」——
上面 §11 的翻车就是活例。所以给 `abc_selftest` 加两个**可选**参数（向后兼容：
`--output`/`--expected-file` 的老调用逐字不变，老的两条命令在改动后原样复跑通过）：

- `--model <pmx>`：读真模型 → 写**静置姿态**（单采样，所有帧都是未形变顶点）的 ABC + 期望 JSON。
  **不做动画/物理映射**（那是 t07b）。
- `--flip-winding 1`：**反证开关**，故意写相反的绕向。一个不会失败的检查不是证据（票 02 的教训）。
- 期望 JSON 升到 `mmdm-abc-selftest-expected/2`：多一份 **PMX 逐顶点法线**（换成 Blender 侧坐标
  `(x, z, y)`），让外部读取器拿它当绕向真值（不往 ABC 里写 `N`）。

**实测（`hutao.pmx`，只读样本，不进仓库）**：18609 顶点 / 23944 三角面 / 单采样 @30fps / ABC 607397 B。

| 项 | 实测 |
|---|---|
| Blender 导入 | 对象名 `hutao`，18609 顶点 / 23944 面 / 全三角形，fps 30 |
| **逐顶点最大绝对误差** | **5.000e-08**（容差 1e-5） |
| 帧范围 | 文件只有 1 个采样 → Blender 按静态物体处理（不建 MeshSequenceCache、场景范围保持默认 `[1,250]`），脚本因此不判帧范围、只在当前帧比对那一个采样 |
| **绕向一致比例（原样透传）** | **23739/23944 = 0.9914**（退化面 0），全部检查通过、rc=0 |
| **绕向一致比例（`--flip-winding 1`）** | **205/23944 = 0.0086**，该检查 **FAIL**、Blender rc=3 |
| Blender loop vs ABC | `blender [530, 529, 528]` = `reverse(abc [528, 529, 530])`（导入端确实反转 loop，真模型 23944/23944 面） |

**为什么是「单采样」**：静置姿态本来就没有动画；而且实测「3 个完全相同的采样」与「1 个采样」
在 Blender 里表现**完全一样**（都当静态、都不设帧范围），所以不写无意义的重复采样。
多采样路径由合成模式（5 帧、逐帧不同）覆盖。
（顺带确定：ABC 文件里确实有 3 个逐帧采样 —— 用 vendored Alembic 写了个 20 行的读侧探针
`build/abc_probe.cpp`（**不进仓库**）打印 schema/TimeSampling/逐采样 positions，确认写出器没问题，
是 Blender 端的静态化行为。）

**CLI 缝用例** `RealModelRestPoseTest`：样本缺失时 **skip 并打印明确理由**
（附「真数字在票面 Comments」的指引；`MMDM_HUTAO_PMX` 可强制指定）—— skip 不是证据。
用例断言：schema/2、`source_model`、`frame_count == 1`、法线随行且是真资产数据
（长度实测 `[0.988270, 1.0]`，判「都在 [0.9,1.1] 且 ≥99% 落在 1±1e-2」）、
`abc_face_indices == face_indices`（原样透传）、Ogawa 头、规模 > 1000。

**顺手抓到的真 bug**：期望 JSON 的 `source_model` 原先没做 JSON 转义，Windows 反斜杠路径会让
期望 JSON 变成**非法 JSON**（`Invalid \escape`）—— 走正向斜杠路径的 Blender A/B 发现不了，
是新用例（`os.path.join` 给出反斜杠）抓出来的。已加 `json_quote()`。

### 第二段（t07b）待做

`export_abc` 算子（场景/物理 → 逐帧蒙皮顶点 → 本写出器）、与 manifest 的 fps/路径记录对齐。
**面顺序**：从场景模型拿到的 `indices` 就是 PMX 原生顺序（`src/io/pmx_reader.cpp` 的 `convert_indices()`
是原样 `assign`），**原样塞进 `AbcMeshSpec.face_indices` 即可**；不要因为「ABC 是顺时针」再翻一次
（t07a 的翻车原因，见 §11）。验收仍以**外部读取器往返**为硬门槛，不用自研读侧自证。
