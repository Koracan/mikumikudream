# 07: ABC 导出

**What to build:** 交付一条与 VMD 平行的、面向外部渲染器的通路：逐帧的最终几何。

**Blocked by:** 05

**Status:** done（t07a/t07a4：写出器 + 真资产绕向闭环；t07b：`export_abc` 接场景/物理 + manifest +
外部读取器验收；t07b1 顺手查出并修掉 t04 的**蒙皮缺陷** —— 见第二段一节）

- [x] 逐帧蒙皮顶点被导出为外部软件可读的 ABC
      （`export_abc`：逐帧求值 + 物理 → `evaluate().skin()` → `write_poly_mesh_abc()`）
- [x] 不含相机轨道（VMD 的相机段照读但不写进 ABC）
- [x] 帧率与采样率来自场景的仿真设置，并与 manifest 记录一致
      （ABC 均匀 TimeSampling `1/30 s`；`timeline.fps: 30` 写进 manifest，Blender 侧就从它设 `scene.render.fps`）
- [x] 用外部读取器（无头 Blender 导入）验证帧数与顶点位置在容差内一致
      （合成体：5 采样 @30fps、最大误差 （数字按政策移除）；真模型 `那份第三方模型见证` 静置姿态：单采样、最大误差 （数字按政策移除）；
      多帧：`chain-hang` 11 采样 4.999e-10、`single-body-drop` 11 采样 4.999e-09、
      `那份第三方模型见证` + 真动作 10 采样 （数字按政策移除）；反例：同一份 ABC 放进 24fps 场景 → （数字按政策移除） 且 （数量按政策移除）断言 FAIL）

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
直接读 `那份第三方模型见证` 原始字节（完全不经 nanoem）算「面顺序的右手定则法线 · 该面顶点法线均值」：
**23739/23944 = 0.9914 同向**（翻过来 205/23944 = 0.0086）。
而写 ABC 的 `(x, y, -z)` 是一个**镜像**（det = −1）：镜像把「右手定则朝外」翻成「右手定则朝内」，
这**正好**就是 Alembic 的 `faceIndices` 约定（「从外面看顺时针」）。所以同一串索引**原样搬过去就对了**，
再翻一次等于把模型写成里外颠倒 —— 第一版就是在这里把镜像数了两遍。

Blender 侧（外部读取器）的 A/B，真模型 `那份第三方模型见证`（（数量按政策移除） / （数量按政策移除）、单采样静置姿态）：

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

**实测（`那份第三方模型见证`，只读样本，不进仓库）**：（数量按政策移除） / （数字按政策移除） 三角面 / 单采样 @30fps / ABC （数字按政策移除） B。

| 项 | 实测 |
|---|---|
| Blender 导入 | 对象名 `那份第三方模型见证`，（数量按政策移除） / （数量按政策移除） / 全三角形，fps 30 |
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
（附「真数字在票面 Comments」的指引；`MMDM_WITNESS_MODEL_PMX` 可强制指定）—— skip 不是证据。
用例断言：schema/2、`source_model`、`frame_count == 1`、法线随行且是真资产数据
（长度实测 `[0.988270, 1.0]`，判「都在 [0.9,1.1] 且 ≥99% 落在 1±1e-2」）、
`abc_face_indices == face_indices`（原样透传）、Ogawa 头、规模 > 1000。

**顺手抓到的真 bug**：期望 JSON 的 `source_model` 原先没做 JSON 转义，Windows 反斜杠路径会让
期望 JSON 变成**非法 JSON**（`Invalid \escape`）—— 走正向斜杠路径的 Blender A/B 发现不了，
是新用例（`os.path.join` 给出反斜杠）抓出来的。已加 `json_quote()`。

**2026-09-28 第二段（t07b）** · 分支 `t07-abc`（先把集成分支并进来：`git merge impl/cli-bake-pipeline` → fast-forward 到 `96f84b0`）
· 提交 `f2d8e3a`（t07b1：修蒙皮）、`1ca3d9f`（t07b2：算子 + 外部读取器验收通路）、`dc183c9`（t07b3：样机版资产锚点）；
本节所在的那次提交只改本文件与 `plan.md` §7 的 7 行（不含任何代码，所以 `dc183c9` 上跑过的验收对最终树同样成立）。
**2026-09-28 追加**：票 02 样机返工后的回归 —— `212d0d8`（锚点升级成真断言 + 量级注释刷新）、`80a9cb5`（先并 `impl/cli-bake-pipeline`，拿到定稿样机），细节见下面第八节。

### 一、查出的缺陷：t04 的蒙皮少了一次 bind 逆（tech lead 2026-09-28 授权改 `src/eval`）

**现象**：真资产静置姿态下，`export_abc` 的顶点与 PMX 文件里的原始顶点**完全不同**。

**根因（参考实现逐字可查）**：MMD/PMX 的蒙皮矩阵是 `骨骼世界矩阵 × bind 姿态的逆`：

```
saba/src/Saba/Model/MMD/PMXModel.cpp:289   m_transforms[i] = nodes[i]->GetGlobalTransform() * nodes[i]->GetInverseInitTransform();
saba/src/Saba/Model/MMD/MMDNode.cpp:111    m_inverseInit = glm::inverse(m_global);   // 静置姿态
// PMXModel.cpp:1000+ 用 m_transforms 蒙皮；顶点是模型空间。
```

而 `SkeletonEvaluator::skin()` 把**绝对**世界矩阵直接交给 `eval/skinning.cpp` —— 少乘了一次 bind 逆。

**量化（那份第三方模型见证 静置姿态，导出顶点 vs PMX 原始顶点，（数量按政策移除））**：

| | 精确相同 | ≤1e-5 | 最大偏差 | 平均偏差 |
|---|---|---|---|---|
| 修之前 | 0 / 18609 (0.00%) | 0 (0.00%) | **17.5075** | 12.76 |
| 修之后 | 16177 / 18609 (86.93%) | 17021 (91.47%) | **0.0217592** | 3.09e-4 |

偏差形状指向根因：最坏顶点 14155 的偏移 `(1.7486, -0.8472, 17.5075)` 与骨 `hattassel_0_1` 的静置世界平移
`(1.74859, -0.847167, 17.5218)` 一致（差 0.014 是 BDEF 多骨混合的加权平均）。

**为什么一路全绿（三条路都抓不住）**：
1. t04 的蒙皮用例是**自证**的 —— 期望值按同一个错误公式手算，测试顶点又正好落在骨骼原点上；
2. Blender 往返的期望 JSON 由**同一份数据**生成（只有写出器/坐标/绕向那条通路被验到）；
3. 绕向判据对「保定向的形变」不敏感 —— 爆炸后的网格绕向一致比例仍有 0.9823。

**修法（`f2d8e3a`）**：
1. `skin()`：`蒙皮矩阵 = mat4_mul(pose.world, mat4_inverse_rigid(bind_world))`；
2. **bind 原点在第一次 `evaluate()` 时抓一份只读快照**（`bind_origins_`）：物理把 `Bone::origin` 当回写通道
   （`physics_stepper_impl.h` 的模式 1 写回），不抓快照的话物理位移会在蒙皮矩阵里被自己抵消 ——
   实测第 0 帧会凭空多出 **0.0955** 的假差异（抓快照后 `f0-phys` vs `f0-nophys` 从 0.0955 变成 0.0000）；
3. `tests/test_04_eval.py` 的蒙皮用例改成**独立手算**（先减骨骼原点、再转、再加回来），顶点分两组
   （落在骨骼原点 / 离开原点，4 → 8 个），并加一条反证断言「落在骨骼原点上的顶点、绕该骨旋转时一步都不该动」。

**反证**（把 `skin()` 临时改回旧公式重跑）：`SkinningTest` 3 个失败；新锚点用例报
`exact 0/18609 (0.00%), <=1e-5 0/18609 (0.00%), max 17.5075` → FAIL。

**残差 0.0218 的归因（不是蒙皮）**：逐骨比对静置世界矩阵与 bind —— **只有左腿 IK 链的 12 根骨**偏离：
`左足 / 左ひざ / 左足首 / 左つま先 / 左足先EX` 及其 `D` 骨，最大 `0.021615`（`左ひざ`/`左ひざD`，旋转偏差 `0.004269`），
右腿 ≤1.9e-3，其余 238 根骨 <1e-5。即 t04 的 IK 求解器在静置姿态下也会解一次
（与 MMD 的求解器不同是 t04 自己写下的差异）。

### 二、`export_abc` 算子（`1ca3d9f`）

```
mmdm export_abc --model <pmx> --output <abc>
                 [--motion <vmd>] [--profile <name|path>] [--substeps <N>]
                 [--start <f>] [--end <f>] [--manifest <json>]
                 [--expected-file <json>] [--object-name <name>]
```

- 逐帧：`SkeletonEvaluator::evaluate()`（动画 → 付与/付与親 → IK → 物理 → 蒙皮，票 04）+ `make_bullet_physics_stepper`
  （票 05）**自己接线**（不依赖别人的算子）→ `evaluate().skin()` → `write_poly_mesh_abc()`。
- **面索引原样透传**：`ModelInstance::indices`（PMX 原生顺序）直接塞 `AbcMeshSpec::face_indices`，不再逐面反转。
- 均匀 30fps 的 TimeSampling、无相机、无 Xform；采样 i 的时间是 `i/30 s`，属于时间轴帧 `start + i`。
- manifest（plan §6.1）：inputs（model/motion，sha256 + 字节数）、outputs（mesh_abc + expected_vertices）、
  profile 三元组（name/version/sha256）、substeps、gravity、bullet 2.76/276、conventions、**`timeline.fps: 30`**。
  没有 `--profile` 时物理不推进，physics 段写**明确的标记三元组**：`profile_name="none"`、
  `profile_sha256=sha256("none")`（`140bedbf…4fdfe`）、`profile_version=1`、`gravity=[0,0,0]`（不伪造某份 profile 的摘要）。
- 默认 `--manifest` = `<output 去扩展名>.manifest.json`（与产物同目录，多份导出不互相覆盖）。
- 期望 JSON（`mmdm-abc-export-expected/1`）：逐帧 Blender 侧顶点 + `abc_face_indices` + 绕向判据口径。
  **只有静置姿态（无动作无物理）那份带资产法线**；动画/物理那份明确写 `winding_check="none"` + 理由。

### 三、验收证据（本机实跑）

1. **Blender 5.2.1 无头往返**（`cmd //c tools\blender_abc_check.bat cases`，rc=0；场景 fps 取自 **manifest.timeline.fps**）：

| # | 用例 | 对象 / 采样 | 帧范围 | 逐帧逐顶点最大误差 | 绕向 |
|---|---|---|---|---|---|
| 1 | `abc_selftest` 合成体（t07a 回归） | selftest_mesh / 5 | `[0,4]` | 4.977e-09 | outward 24/24，体积 +7.307170 |
| 2 | `chain-hang`（物理 0..10） | chain-hang / 11 | `[0,10]` | **4.999e-10** | 跳过（动画帧） |
| 3 | `single-body-drop`（物理 0..10） | single-body-drop / 11 | `[0,10]` | **4.999e-09** | 跳过（动画帧） |
| （数字按政策移除） | `那份第三方模型见证` 静置（单采样） | 那份第三方模型见证 / 1 | 静态（场景 `[（数字按政策移除）]`） | （数字按政策移除） | **（比率数字按政策移除） = （数字按政策移除）** |
| （数字按政策移除） | `那份第三方模型见证` + `那份第三方烘焙见证` （帧域按政策移除）（物理） | 那份第三方模型见证 / 10 | `[（数字按政策移除）]` | **（数字按政策移除）** | 跳过（动画帧） |
| （数字按政策移除） | **反证**：同一份动画 ABC 放进 24fps 场景 | 那份第三方模型见证 / 10 | `[（数字按政策移除）]`（覆盖不到 （数量按政策移除）采样） | **（数字按政策移除）** | 跳过（动画帧） |

   第 6 行是「这个检查会失败」的证据：4 条断言 FAIL（`frame count`、`fps == expected`、逐帧误差、
   采样对齐 `[0,1,2,3,5,6,7,8]`），Blender 退出码 3 —— **ABC 里没有 fps 字段，manifest 是唯一来源**（§6.1 硬要求 4）。
   绕向只在静置/单采样那份上判（资产法线是静置姿态的事实）；动画/物理那份由期望 JSON 明确写 `winding_check="none"` + 理由，
   脚本据此跳过并把它记成一条**通过的**检查（不是「忘记检查」）。

2. **物理确实进了产物**（同一命令只差 `--profile stable --substeps 2`）：

| 资产 | 帧 0 | 最坏帧 | 逐帧最大差 | ABC sha256（不给 / 给） |
|---|---|---|---|---|
| `chain-hang`（5 体链）0..10 | **0.000000** | 帧 3 = **0.381996** | 0, 0.0897, 0.2715, 0.382, 0.3053, 0.2432, 0.2028, 0.1779, 0.163, 0.154, 0.1486 | `61647058…` / `dbbea872…` |
| `那份第三方模型见证` + 真动作 （帧域按政策移除） | **（数字按政策移除）** | 帧 9 = **（数字按政策移除），头发区） | 0, （数字按政策移除）, （数字按政策移除）, （数字按政策移除）, （数字按政策移除）, （数字按政策移除）, （数字按政策移除）, （数字按政策移除）, （数字按政策移除）, （数字按政策移除） | `（摘要值按政策移除）…` / `（摘要值按政策移除）…` |

   帧 0 相同是**这一版集成的形态**（见「偏离」第 2 条），不是「物理没生效」：ABC 逐位不同、后面每帧都在拉大。

3. **确定性**：`tools/check_determinism.py --workdir … --no-ignore-json-fields -- mmdm export_abc --model 那份第三方模型见证
   --motion 那份第三方烘焙见证 --start 0 --end 9 --profile stable --substeps 2 --output x.abc --manifest x.manifest.json
   --expected-file x.json` → `[OK] deterministic: 3 file(s) identical (0 exempted field note(s))`，rc=0：
   `x.abc 7b30fa5eca277082…`、`x.json 10702ccd4fa133de…`、`x.manifest.json c220c613b4c2bfeb…`（两个独立目录、逐文件逐位）。
   （顺带：这里的 `x.abc` 与验收用例第 5 行那次**是同一串 sha256** —— 同一条命令在不同目录里也逐位相同。）

4. **全量测试**：`Ran 212 tests` / `OK` / `[OK] 212 个用例全部通过`（集成基线 199 + `tests/test_07_export_abc.py` 12 + `test_04_eval` 新增 1）。

5. **从版本库 checkout 出来的树复跑**（plan §7）：`git worktree add --detach .dsh/t07b-verify dc183c9` + `cmd //c tools\test.bat`
   → configure + 全量编译 + `Ran 212 tests in 35.4s` / `OK` / `[OK] tests`，退出码 0； 另在 `1ca3d9f` 上跑过一次 `Ran 211 tests` / OK。

6. **锚点（本票最有价值的一条）**：静置姿态的导出顶点 == **资产（PMX）的原始顶点**，不经过我们自己的任何一环：
   - `tests/test_07_export_abc.py::WitnessModelExportAbcTest::test_rest_pose_export_matches_the_raw_asset_vertices`
     （那份第三方模型见证：exact 86.93%、≤1e-5 91.47%、max （数字按政策移除），残差全部是上面那 （数量按政策移除） IK 骨）；
   - `…::ExportAbcFixtureTest::test_rest_pose_vertices_are_exact_on_the_fixture`
     （样机 single-body-drop：BDEF1/BDEF2 顶点 **max |d| = 0.000e+00（逐位相同，16 个）**，BDEF4 恰好 1.1 倍 ——
     样机自己的权重问题，见第六节）；
   - 顺带：`export_abc` 的期望 JSON 与 **`dump_bones --vertices`**（另一个算子）逐帧逐顶点 `max |d| = 0.000e+00`。

### 四、偏离与取舍

1. **改了 `src/eval`**（票面边界原本是「不得改」）：tech lead 2026-09-28 明确授权（诊断与证据由本票给出，
   修法与跨票用例改动同批）。改动只有蒙皮相关：`skin()`、`bind_origins_`、`skinning.h` 的契约注释、
   `tests/test_04_eval.py` 的蒙皮用例。**`dump_bones --vertices` 的输出跟着变了**（它用的是同一条 `skin()`），
   t04/t06 的 owner 需要知道这一点。
2. **物理比求值晚一帧**：物理结果由 `end_frame` 写回 `scene` 的 `Bone::origin`，而本帧的求值运行时是在**那之前**建的
   → 帧 0 给/不给 `--profile` 的顶点完全相同；`--start == --end` 的单采样导出**看不出物理**。
   要改得动 t04 的求值顺序（本票不改），如实记下。
3. **物理的旋转没进顶点**：求值器不消费 `BulletPhysicsStepper::report().bones` 的旋转（票 04/05 之间留的缝），
   所以模式 2 的「旋转取物理、位置保持骨骼自己的」在本产物里只体现了位置。这不是本票能补的，如实记下。
4. **`--profile` 必须解析到文件**：manifest 的三元组要 `profile_name + version + sha256`，内置兜底 profile 没有文件可摘要
   → 明确报错退出（`--profile no/such.json` → rc≠0 + `[FAIL] … does not exist`），而不是写一个假摘要。
5. `--substeps` 在没有 `--profile` 时只被记录 + 一条 `[WARN]`（物理不推进，它没有效果）。
6. 内存：写出器要一次性拿到全部采样（12 B/顶点）→ >3200 万顶点样本 `[WARN]`、>2.5 亿直接 `[FAIL]`（不给 OOM 的机会）。
   真资产全片（那份第三方模型见证 （数量按政策移除） ≈ （体积数字按政策移除） 采样）没跑完整验收，只跑了 （数量按政策移除）；上限是静态判据不是实测。
7. 相机轨：VMD 的相机段照读（`[INFO] … camera keyframes N: not exported`）但不写进 ABC（plan §11：ABC 不带相机）。

### 五、未取得硬证据 / 已知缺口

1. **外部读取器只有 Blender 一侧**：ABC 的时间轴/采样数是 Blender 读的，比对目标是「PMX 原始顶点」（我们自己的读侧），
   没有第三方 Alembic 工具（`abcls`/`abcread`）或真实 MMD 的第二次独立读取（票 09 的 oracle 通路未执行）。
2. **残差 0.0218 的归因**来自「逐骨比对静置世界矩阵 vs bind」（12 根左腿 IK 骨），是归因证据，
   不是「MMD 本该如此」的规范证据；t04 的 IK 求解器与 MMD 不同本身是 t04 记下的差异。
3. **SDEF 仍按 BDEF2 语义**（t04 的已知缺口），本票没动。
4. 「物理进产物」只证明了**有差异**（0.382 / 1.617）与确定性，没有与 MMD 的真实物理结果对过（需要票 09 的 oracle）。
5. 最终态只有**一条**蒙皮实现（tech lead 要求，绕行已删）；「旧公式会失败」这条反证只在会话内做过一次
   （数字记在上面），仓库里留下的是那条会失败的锚点用例。

### 六、顺手抓到的第二个缺陷（不是本票的地盘；票 02 已修，2026-09-28 复查通过）

`src/fixtures/fixture_specs.cpp:185-187` 的 `make_tube()`（BDEF4 分支，逐字）：

```cpp
v.skinning.bone_weight[k] = 0.4f - 0.1f * float(k);   // k = 0..3 -> 0.4 / 0.3 / 0.2 / 0.1
v.skinning.bone_weight[3] += 0.1f;  // 权重和为 1    <- 源码的注释就写在这里；实际 bone_weight[3] = 0.2，和 = 1.1
```

实测（single-body-drop.pmx 静置姿态，导出 vs PMX 原始顶点）：BDEF1/BDEF2 顶点 `max |d| = 0.000e+00`，
BDEF4 顶点（每 3 个一个）**恰好 1.100000 倍**（`max |ratio - 1.1| = 1.29e-07`），偏差方向沿顶点自身 = 纯缩放。
后果：样机里 1/3 的顶点在**任何**逐帧产物里都是原始顶点的 1.1 倍（t05 的物理、t06 的 bake、本票的 ABC 都受影响；
不影响「有差异/单调/确定性」这类性质断言，但会影响任何与资产原始顶点对齐的断言）。
MMD/saba 的 BDEF4 同样不归一化（`saba PMXModel.cpp:1025+` 的 `outPos = Σ w_i · M_i · p`），
所以**结论不是「我们错了」**，是**样机数据与它自己的注释不一致** —— 通知 t02 的 owner。
`tests/test_07_export_abc.py` 当时把这条钉成「BDEF4 恰好 1.1 倍」，并写明「样机改成和 = 1 后这条会失败、提醒删掉说明」。
**票 02 的返工正是这么做的**（其「5 件事」的第 ② 项：BDEF4 权重和改回 1；定稿样机 sha `f9934b4`、再合并后
`assets/fixtures/manifest.json` 的 sha256 = `76d73a34…8f32`）—— 那条用例果然按预期红了一次，本节第八条记录升级结果。

### 七、教训（第四次同类事故）

「看起来通过了，但被验的不是那个东西」已经第四次出现（① 票 02 的校验器与写入器共享假设；
② 票 07a 的合成网格面顺序与实现共享错误信念；③ 票 07b 的期望 JSON 由被测代码自己生成；
④ t04 的蒙皮期望值按错的公式手算）。本票的收口是那条**资产锚点**：
「静置姿态的导出顶点必须等于 PMX 原始顶点」—— 它不经过我们的求值/蒙皮/写出任何一环，
所以 t04 那个 100% 顶点被挪走的缺陷一跑就现形（0% vs 91.47%）。
建议写进 plan §7：**每个产物都要有一条对着资产/规范（而不是对着我们自己生成的期望）的锚点断言**。

### 八、票 02 样机返工后的回归（2026-09-28，定稿样机 `f9934b4` / manifest sha256 `76d73a34…8f32`）

动手前先 `git merge impl/cli-bake-pipeline`（合并提交 `80a9cb5`），并核过两件事：`assets/fixtures/manifest.json` 的
sha256 就是上面那串、`single-body-drop` 的 purpose 写的是「地面刚体（模式 0，随根骨刚性平移、在**骨架参照系**内静止）」
（全文里 `静态地面` 出现 0 次）。**在旧样机上标定的数字全部作废**，下面是在定稿样机上重新标的结果。

**本票只有 1 条用例因返工而红**（票 02 的清单第 11 条），已按「(b) 类：断言修正后的正确行为」处理，不是删掉也不是放宽：

| | 返工前（旧样机） | 返工后（定稿样机） |
|---|---|---|
| `test_rest_pose_vertices_are_exact_on_the_fixture` 断言的 | BDEF1/2 逐位相同 **+ BDEF4 恰好 1.1 倍** | **两组都等于 PMX 原始顶点** |
| BDEF1/BDEF2 顶点（16/24） | `max |d| = 0.000e+00` | `max |d| = 0.000e+00`（不变） |
| BDEF4 顶点（8/24） | `1.100000` 倍（`max |ratio-1.1| = 1.29e-07`） | `max |d| = 1.5e-08`、`max |ratio-1| = 8e-08`（阈值 1e-5） |
| 覆盖的样机 | 只有 `single-body-drop` | **`single-body-drop` + `chain-hang` 各一遍** |

- 那句「因为票 02 的哪一项修正」写在用例 docstring 里：**第 ② 项「BDEF4 权重和改回 1」**。
  原来那半条 1.1 倍断言的是**样机缺陷留下的观测**（绿灯站在缺陷上），缺陷修掉后它必然红 ——
  现在换成「导出 == 资产」，并**保留 BDEF4 这一组单独判**（将来权重和或 BDEF4 蒙皮任一处回归都会立刻现形）。
- 顺带按返工刷新了 chain-hang 物理那条用例注释里的量级（**第 ③/④ 项**：铰链类型字节 6 -> 5、刚度从 X 轴挪到受载的 Y 轴 20000）：
  帧 0 = **0.0815737**、全程 worst 帧 3 = **0.293744**（票 11 当时记的是 0.089731 / 0.383692）。
  三条断言是量级不变式（帧 0 > 0、< 0.2、且 < worst，worst > 0.05），**没有放宽**，只是注释里的数字更新了。

**票 11 的那条双轨观测（不像我的文件，`tests/test_11_rest_vs_pose.py:419`，本票一个字没动）**：
它原来是「残差 0.028284 > 1e-4 就 skip」—— 现在自己变成真断言并通过，实测打印
`[INFO] fixture rest-pose skinning residual (BDEF4 weight sum 1.1): max error = 0.000000`（16 个用例全绿）。
它自己的标题/打印串里还留着「weight sum 1.1」的措辞，那是它的 owner 的事。

**Blender 门槛在定稿样机上重跑**（`cmd /c tools\blender_abc_check.bat cases`，串行、rc=0）：

| 用例 | 返工前 | 返工后（定稿样机） |
|---|---|---|
| `chain-hang`（11 采样，物理） | 4.999e-10 | **4.948e-10** |
| `single-body-drop`（11 采样，物理） | 4.999e-09 | **4.975e-10** |
| `那份第三方模型见证` 静置（1 采样） | （数字按政策移除） / 绕向 （数字按政策移除） | （数字按政策移除） / 绕向 **（数字按政策移除）**（不变） |
| `那份第三方模型见证` + 真动作 （帧域按政策移除）（物理） | （数字按政策移除） | （数字按政策移除）（不变） |
| 24fps 反证（必须 FAIL） | 1.598e+00 / 4 条断言 FAIL | 1.598e+00 / 4 条断言 FAIL（不变） |

**全量测试**：`Ran 309 tests`，本票的 12 条全绿；树里另有 12 条红，全部落在**别人的票**上
（`test_05_physics.py` 6、`test_05_profile.py` 1、`test_06_bake.py` 1、`test_08_h1.py` 3、`test_08_h2.py` 1）——
正是票 02 清单里第 8/9/10 条那类「名字把缺陷写成性质」的用例，各自 owner 认领（本票没有动它们）。

**从版本库 checkout 出来的树**：`git worktree add --detach .dsh/t07b-verify 80a9cb5` → configure + 全量编译 →
`tests/test_07_export_abc.py` **12/12 OK**，四个锚点数字与作者树逐位相同（BDEF4 `1.5e-08` / `8e-08`、
chain-hang 帧 0 `（数字按政策移除）`、worst `（数字按政策移除）`、那份第三方模型见证 `（数字按政策移除）`）。
（这一轮**没有**在 checkout 树上跑 `tools/test.bat` 的全量：树里还带着别人那 12 条红，跑出来是噪音，不是本票的证据。）



### reanchor-after-t18：本票的复核（2026-09-28）

* 断言一条没改：`tests/test_07_abc.py` / `tests/test_07_export_abc.py` 的判据都是
  **形状/逐位/比例**（绕向比例、BDEF1/2 逐位、两次运行 sha256 相同、帧数/顶点数、锚点逐位），
  没有把"最差值"钉成数字。
* 只更新了 `test_physics_actually_changed_the_artifact` 注释里的实测值：chain-hang 的 VMD 带非默认曲线 ⇒
  票 18 之后 `worst 0.293744` → **0.28705**（帧 0 的 `0.0815737` 逐位未变）。三条断言是量级不变式
  （帧 0 < 0.2、帧 0 不是最大、worst > 0.05），没有被放宽。该用例本来就会打印
  `[INFO] chain-hang physics vs none: …`，数字可核对。
* 静置姿态锚点实测 `exact 86.93% / <=1e-5 91.47% / max 0.0217592`（注释写 91.5% / 0.0218）：
  静置姿态不经过 VMD 插值 ⇒ 票 18 碰不到它，实测逐位未变。
