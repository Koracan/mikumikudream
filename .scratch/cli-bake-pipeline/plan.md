# 实施计划：纯 CLI 烘焙管线（第一个里程碑）

**Status:** active
**Owner:** tech lead（orchestrate 会话）
**基准提交:** `df5ec65`（master，干净）

本文件是派发任务用的**冻结契约**：仓库布局、构建配方、算子表、CLI 约定、模块所有权。任何 ticket 的实施者都不得擅自改动这里的约定；需要改动的，回问 tech lead。

## 1. 分支与 worktree

- 集成分支：`impl/cli-bake-pipeline`（从 master 拉出）。master 不动。
- 每条票一个分支 `t<NN>-<slug>`，worktree 落在
  `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t<NN>`（`.dsh` 被忽略，不污染主工作树）。
- 依赖顺序：01 → 02 → 03 → {04, 05} → {06, 07} → 08 → 09。同层的票各占一个 worktree 并行。
- 票完成 = 在自己的分支上提交，并报告分支名与 commit sha。
- 每票完成时，**在自己的分支里**更新自己那张票文件：`**Status:** done`，并在文末 `## Comments` 追加一段：分支名、commit sha、验收命令与实测结果、与 plan 的偏离。不同票是不同文件，不会冲突。

## 2. 冻结的仓库布局

```
CMakeLists.txt                 顶层（t01 拥有）
cmake/                         构建辅助（t01 拥有）
tools/build.bat                一条命令构建（t01 拥有）
tools/test.bat                 构建 + 跑全部测试（t01 拥有）
third_party/bullet-2.76/       vendored Bullet 源码 + LICENSE（t01 拥有）
profiles/stable.json           具名物理 profile（t05 拥有）
assets/fixtures/               生成的测试样机，进仓库（t02 拥有）
tests/run_all.py               测试入口，按 glob 收集 tests/test_*.py（t01 拥有）
tests/test_<NN>_*.py           每票自己的 CLI 缝测试（各自拥有）
scripts/                       手工/离线脚本（09 的 oracle 采集等）
src/core/                      场景模型、时间轴、物理 profile 类型、数学（t03 拥有布局，t05 补 profile 类型）
src/io/                        PMX/VMD 读写（写侧 t02，读侧 t03）
src/operators/                 算子注册表（t01 拥有）
src/eval/                      形变骨架求值：动画 → 付与 → IK（t04 拥有）
src/physics/                   Bullet 胶水、固定步长推进（t05 拥有）
src/bake/                      塌陷为纯 FK + 写出 VMD（t06 拥有）
src/export/                    ABC 写出（t07 拥有）
src/report/                    manifest 与报告（t08 拥有）
src/fixtures/                  样机生成器（t02 拥有）
src/cli/                       main.cpp、参数解析、CPython 嵌入（t01 拥有）
docs/adr/                      ADR
```

**分层契约（票 02/03/05/06 必须遵守）**

- `src/io/`：**文件级**模型与读写（PMX/VMD 的字节 ↔ 结构体）。不依赖内部场景模型。
  - 写侧（`pmx_file.*`、`vmd_file.*` 的 writer）归票 02；读侧归票 03（可复用同一批文件级结构体）。
  - VMD 骨名是 **CP932 固定 15 字节**：按字节截断，不是按字符。
- `src/core/`：**内部场景模型**（模型实例、骨骼、刚体、关节、形态、动作轨道、物理 profile 类型）与两边的转换函数。归票 03；票 05 往里加 profile 类型。
- 因此 `src/io/` 与 `src/core/` 是**多票共有目录**：它们的 `CMakeLists.txt` 用
  `file(GLOB CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")` 收源文件，**不要让第二张票去编辑它**。

**CMake 注册约定（避免并行分支互相冲突）**：顶层 `CMakeLists.txt` 对每个模块目录做存在性检查后 `add_subdirectory`：

```cmake
foreach(module core io eval physics bake export report fixtures)
  if(EXISTS ${CMAKE_CURRENT_SOURCE_DIR}/src/${module}/CMakeLists.txt)
    add_subdirectory(src/${module})
  endif()
endforeach()
```

每个模块目录的 `CMakeLists.txt` 自己 `add_library(mmdm_<module> ...)` 并
`set_property(GLOBAL APPEND PROPERTY MMDM_MODULE_LIBS mmdm_<module>)`。
顶层在 `add_subdirectory(src/cli)` 之前把该属性取到普通变量 `MMDM_MODULE_LIBS`，
`src/cli/CMakeLists.txt` 用它链接 `mmdm` 可执行文件。
**因此：不要碰别人的目录，也不要碰顶层 `CMakeLists.txt`。**

## 3. 构建配方（本会话已实测通过）

- VS Community 2026 / 18.7，工具集 MSVC 14.51.36231，`vcvars64.bat` 在
  `C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat`
- cmake 4.3.1 与 ninja 1.13.2 只存在于 VS 目录内，不在 PATH：
  `…\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe`
  `…\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe`
- Windows SDK 在 `D:\Windows Kits\10\`（10.0.22621 / 10.0.26100）。cmake 在 vcvars 环境里能自行找到。
- 已实测可用的配置命令：
  `cmake -S . -B build -G Ninja -DCMAKE_MAKE_PROGRAM=<ninja> -DCMAKE_BUILD_TYPE=Release`
  然后 `cmake --build build`。cmake 报 `MSVC 19.51.36248.0`。
- `cmake_minimum_required(VERSION 3.20)`——**cmake 4.x 硬性拒绝 < 3.5**。
- 运行时库**显式**指定：`set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")`，
  并且每个 target 都设 `MSVC_RUNTIME_LIBRARY "MultiThreadedDLL"`（Bullet 也是）。
  理由：`cl` 不给 `/M` 默认 `/MT`，与 `/MD` 混链会报一屏 `LNK2038`。
- Bullet 编译选项照搬冒烟配方：`/EHsc /O2 /W0 /DNDEBUG /DWIN32 /D_WINDOWS /D_CRT_SECURE_NO_WARNINGS`，
  加上 `CMAKE_MSVC_RUNTIME_LIBRARY`；头文件路径 `third_party/bullet-2.76/src`。
- `tools\build.bat` 与 `tools\test.bat` 必须用 `%~dp0` 定位仓库根，能在任意 worktree 里跑。
- `build/` 加进 `.gitignore`。

## 4. 环境事实（写死，别重新发现）

- Python：**不要用 `python`**（PATH 上是坏的 mise shim），用
  `C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe`（3.14.6，带 `libs/python314.lib` 与 `include`，可嵌入）。
- 子进程环境为空：`$TEMP`/`%TEMP%` 不可靠；所有脚本用**绝对路径**，禁止写进仓库外的临时目录里再引用。
- Bullet 2.76 源码（未打补丁的 2.76 官方 tarball，已实测零补丁编过 MSVC 14.51）在
  `D:\Koracan\source\cpp\mikumikudream\.dsh\spike\bullet-2.76\src\{LinearMath,BulletCollision,BulletDynamics}`
  ——worktree 里没有 `.dsh`，从**这个绝对路径只读复制**到 `third_party/bullet-2.76/`。
- **mmd_tools 已装在 Blender 5.2.1**（用户提供）：`C:\Users\korac\AppData\Roaming\Blender Foundation\Blender\5.2\extensions\blender_org\mmd_tools`，Blender 可执行文件 `D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe`。票 06/07 的端到端验收走 `blender --background --python <script>`。
- 真值样本（**只读**，不得写入）：`D:\Koracan\source\cpp\mikumikudream\.dsh\ground\hutao\hutao.pmx`（1.27 MB，159 刚体）、
  `…\.dsh\ground\tok.vmd`、`…\.dsh\ground\tok-baked-hutao.vmd`。
- 参考实现（只读，抄语义不抄许可）：`D:\Koracan\source\cpp\mmdbridge\src\MikuMikuFormats`（CC0 的 PMX/VMD 读写）、
  `D:\Koracan\source\cpp\mmdbridge\externals\mmdtools_vmd_importer.py`。
- Bullet 冒烟结论：`setDamping` 在 2.76 就把 [0,1] 之外的值夹到边界（`btRigidBody.cpp:149-153`，实测 2.0 → 1.0）；
  `applyDamping` 的四条规则在 `btRigidBody.cpp:159-213`；附加阻尼有低速死区、**不可复合**。

### 4.1 无头 Blender 事实（来自 `.dsh/vendor/blender-recon.md`，票 06/07 直接用，别重新发现）

- Blender 5.2.1 + mmd_tools v4.5.14 **后台可用**；模块名 `bl_ext.blender_org.mmd_tools`，算子仍是 `bpy.ops.mmd_tools.*`。
- **不要用 `--factory-startup`**（扩展不启用，属性访问不报错、调用才 AttributeError）。用 `--background`；脚本内以 `"bl_ext.blender_org.mmd_tools" in bpy.context.preferences.addons` 自检并按需 enable。
- 可用命令骨架：`blender.exe --background --python <script> -- --pmx … --vmd … --out …`
- **骨名用 `pose_bone.mmd_bone.name_j`，过滤空值**（294 骨里 44 根是 mmd_tools 自造 dummy）；不要用 Blender 骨名（138 根被改名，如 `足.L` ← `左足`）。
- 帧对齐：VMD 帧 → Blender 帧默认 +1（`importer.py:501`），导入前 `frame_set(0)` 可 1:1。
- **判定必须带容差**（1e-6 级浮点噪声会掀翻 digest）：现成脚本 `compare_pose_jsonl.py --shift -1 --tol 1e-5`；导出端 `dump_bone_world_matrices.py`。
- 资产匹配度：`tok.vmd` 只命中 hutao 108/366 骨；`tok-baked-hutao.vmd` 239/239 全命中且逐帧稠密 → **票 06 的端到端比对优先用它**，或明确限定在交集上。
- Blender 的 IK 解算器与 MMD 不同（`ik_loop_factor` 默认 5 → `1.40 -> 200` 次迭代），腿/足 IK 链要么留宽容差、要么排除。
- ABC：`bpy.ops.wm.alembic_export/import` 后台可用；5.2 **没有** `apply_modifiers`/`always_add_cache` 参数（硬传 TypeError），按 `get_rna_type().properties` 过滤。

### 4.1b 模块接入的现成机制（票 05+ 直接用，票 01 交付）

- `cmake/mmdm_common.cmake` 提供 `mmdm_apply_common_settings(<target>)` 与 `mmdm_register_module(<name>)`：
  后者做 `add_library` + 加入 `MMDM_MODULE_LIBS`，前者统一加 C++17 / `/utf-8` / `/MD` / 警告级别。
- **算子自注册靠静态初始化期 `add_operator`，静态库会丢没被引用的目标文件**，所以 CLI 对所有模块库用 `/WHOLEARCHIVE`。
  在自己的模块里 `add_operator` 即可生效，**不需要**改 `src/operators/registry.h`。
- `.bat` 文件必须**纯 ASCII + CRLF**（cmd 解析 LF/UTF-8 中文注释会崩）；`vcvars64.bat` 退出时可能留非零 errorlevel，
  判定编译器不要看 errorlevel，用 `where cl.exe`。
- vendored Bullet 的 `src/` 根下 3 个头文件（`Bullet-C-Api.h`、`btBulletCollisionCommon.h`、`btBulletDynamicsCommon.h`）是必需的；
  `third_party/bullet-2.76/.gitattributes` 里的 `* -text` 也是必需的（否则 autocrlf 破坏逐字节校验）。
  逐字节校验脚本：`tools/verify_bullet_vendor.py`（295 文件全一致）。

### 4.2 第三方库的运行时库陷阱（实测）

nanoem 的核心库在本工具链下能编（侦察证据：`.dsh/vendor/nanoem`，`nanoem.lib`，`cl: 命令行 warning D9025 : 正在重写"/MD"(用"/MT")`）。
**它的构建脚本自己塞 `/MT`，会覆盖我们的 `/MD`** —— 这正是 handoff 里 `LNK2038` 的成因。
任何 vendored 第三方库都必须**在 add_subdirectory 之后强制**：

```cmake
set_property(TARGET <t> PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
```

并且构建后用 `dumpbin /directives`（或链接是否报 LNK2038）验证，不能只看 configure 输出。

## 5. 算子表（名称即兼容性承诺，冻结）

| 算子 | 票 | 参数 | 产物/效果 |
|---|---|---|---|
| `version` | 01 | 无 | 打印工具版本与链接进来的 Bullet 版本 |
| `physics_selftest` | 01 | `--profile`, `--substeps` | 单刚体下落 + 阻尼夹取断言，逐条打印 OK/FAIL |
| `generate_fixtures` | 02 | `--output-dir` | 生成整套样机与一个畸变文件 |
| `inspect` | 03 | `--model`, `--motion`, `--format text\|json` | dump 场景结构（实例/骨骼/刚体/关节/形态/轨道计数与名称），含警告列表 |
| `dump_bones` | 04 | `--model`, `--motion`, `--start`, `--end`, `--output`, `--format json\|csv` | 逐帧骨骼世界矩阵 |
| `bake` | 06 | `--model`, `--motion`, `--output-dir`, `--profile`, `--substeps`, `--start`, `--end` | 每实例一份 VMD + manifest |
| `export_abc` | 07 | `--model`, `--motion`, `--output`, `--profile`, `--substeps`, `--start`, `--end` | 逐帧蒙皮顶点 ABC（无相机） |
| `abc_selftest` | 07 | `--output`, `--expected-file` | 自检用：写一个合成网格的 ABC + 期望顶点 JSON（专供无头 Blender 往返比对，不是用户功能，但名称同样稳定） |
| `report` | 08 | `--artifacts`, `--output` | H1 不变量统计与判定（+ 09 的 H2 结果） |

- 算子区分 `invoke`（需要交互上下文）与 `execute`（纯参数）——ADR-0007。无头 CLI 只走 `execute`。
- 日志格式统一：`[OK] …` / `[FAIL] …` / `[WARN] …` / `[INFO] …`，一行一条，供 CLI 缝断言。
- 所有产物路径、profile 名、子步数 N、Bullet 版本、工具版本进 manifest（票 08）。

## 6. CLI 约定

```
mmdm --version                       # 等价 version 算子
mmdm <operator> [--key value ...]    # 直接跑 execute
mmdm -b --python script.py [-- args…]  # 批处理：嵌入 CPython 跑脚本
```

- 退出码：0 成功；非 0 表示失败（脚本里的异常/断言失败 → 非 0）。
- 嵌入 CPython：`find_package(Python3 COMPONENTS Development REQUIRED)`，
  运行时用编译期写死的 `home`（= `Python3_ROOT_DIR`）构造 `PyConfig`，允许 `MMDM_PYTHON_HOME` 覆盖。
- Python 侧暴露一个最小 `mmdm` 模块：`invoke_operator(name, **params)` 与 `execute_operator(name, **params)`，
  返回 dict（含 `ok`/`log`/产物路径），失败抛异常。

## 7. 测试缝约定（唯一的缝：CLI）

- 测试是 Python 脚本，**只**通过 subprocess 跑 `mmdm`，断言退出码、stdout/stderr 与产物文件。
- 每个票新增 `tests/test_<NN>_<slug>.py`，里面用 `unittest`；`tests/run_all.py` 用 glob 收集它们。
- 断言优先用**性质**（有界、单调、逐位相同、逐字段一致），不用快照固化我们自己的 bug。
- 跑测试：`cmd //c tools\test.bat`，或 `<python> tests/run_all.py --mmdm <path to mmdm.exe>`。
- **逐字节 / 语义无损 / 「未识别字段原样保留」这类断言，必须在「从版本库 checkout 出来的树」上做**，不能在作者的工作树里做
  （作者的树里躺着的是他复制/生成时的字节，不是提交里的字节）。已知踩点：`core.autocrlf=true` + 后补的 `.gitattributes`，
  会让 vendored Bullet 的 21 个文件在提交里变成 LF（`btRaycastVehicle.h`：tarball 5877B/236 CRLF → blob 5641B/0 CRLF）。
  验收方式：`git worktree add --detach <临时目录> <sha>` 之后在那里跑断言。

## 8. 每票的落点

| 票 | 分支 | 拥有路径 |
|---|---|---|
| 01 | `t01-build-cli` | `CMakeLists.txt`, `cmake/`, `tools/`, `third_party/bullet-2.76/`, `src/operators/`, `src/cli/`, `tests/run_all.py`, `tests/test_01_*`, `.gitignore` |
| 02 | `t02-fixtures` | `src/fixtures/`, `src/io/`（写侧）, `assets/fixtures/`, `tests/test_02_*` |
| 03 | `t03-io-scene` | `src/core/`, `src/io/`（读侧） |
| 04 | `t04-eval` | `src/eval/` |
| 05 | `t05-physics` | `src/physics/`, `profiles/` |
| 06 | `t06-bake-vmd` | `src/bake/` |
| 07 | `t07-abc` | `src/export/` |
| 08 | `t08-manifest-report` | `src/report/` |
| 09 | `t09-oracle-h2` | `scripts/`, `docs/`（oracle 刷新流程） |

## 9. 已识别的风险

1. **ADR-0002 的 IO 栈（nanoem）**：可行性尚未在本工具链下验证（recon 中）。若不成立，退路是自研 PMX/VMD 读写，并**明确写出与 ADR-0002 的冲突**、改 ADR。
2. **票 06/07 的无头 Blender 端到端验收**：mmd_tools 已装在 Blender 5.2.1 的用户扩展目录（见 §4）；能否在 `--background` 下导入 PMX + 应用 VMD 由侦察报告（`.dsh/vendor/blender-recon.md`）给结论。无论如何，另有一条不依赖 Blender 的替代证据：「用我们自己的读取路径 + 纯 FK 重放，与 dump-bones 逐帧比对」。
3. **票 09 的 oracle 采集**需要真实 MMD 的 GUI 会话，本会话只能交付采集脚本 + 文档 + H2 比较器，采集本身标为未执行。
4. 中文注释/日志用 UTF-8 无 BOM；`cl` 需要 `/utf-8`，否则中文常量会按 GBK 解释。
## 10. 后续票的关键事实（tech lead 从参考实现里核过的，别重新发现）

### 求值顺序（票 04）
saba 的权威顺序在 `.dsh/vendor/saba/src/Saba/Model/MMD/MMDModel.cpp:156-170`：
`morph → UpdateNodeAnimation(false)[付与/付与親/IK] → 物理 → UpdateNodeAnimation(true)[物理之后变形]`。
与票 04 的「动画 → 付与/付与親 → IK → 物理 → 蒙皮」一致；`DeformAfterPhysics` 标记决定骨骼走前半段还是后半段。
**注意 saba 内部是右手系（到处 `InvZ`，把 z 取反）**：我们是 MMD 左手系（ADR-0008），改写成自己的求值时**必须剥掉这些 `InvZ`**，别连坐标系一起抄。

### 刚体三模式与参数（票 05）
`.dsh/vendor/saba/src/Saba/Model/MMD/MMDPhysics.cpp:505-621`：
- 模式 0 `Static`：质量为 0、`CF_KINEMATIC_OBJECT`、由骨骼驱动（`KinematicMotionState`）。
- 模式 1 `Dynamic`：`DynamicMotionState`（物理反过来驱动骨骼）。
- 模式 2 `DynamicAndBoneMerge`：`DynamicAndBoneMergeMotionState`（物理结果与骨骼位置合并）。
- 形状：球（半径）、盒（**半长**）、胶囊（半径 + 高度）。
- 参数直取：`linearDamping = translateDimmer`、`angularDamping = rotateDimmer`、`restitution = repulsion`、`friction = friction`、`m_additionalDamping = true`。
- 刚体初始变换：`rbMat = (translate * rotMat)`，其中 `rotMat = Ry * Rx * Rz`（即先 Z 后 X 后 Y 作用到向量上）；`offset = inverse(骨骼全局变换) * rbMat`。
- saba 还设了 `setSleepingThresholds(0.01, radians(0.1))` 与 `DISABLE_DEACTIVATION` —— 我们的 `stable` profile 要**显式**决定这两项（票 05 的 profile 字段），不要靠"和 saba 一样"。

### 附加阻尼（票 05）
Bullet 2.76 的 `applyDamping` 四条规则在 `btRigidBody.cpp:159-213`；附加阻尼的 factor 与两个速度阈值必须显式落进 profile（引擎默认是关闭的），并在 profile 的说明里写清「附加阻尼与子步数 N **不可复合**，纯阻尼可复合」。`setDamping` 的夹取在 `btRigidBody.cpp:149-153`。

### 端到端比对的容差（票 06/07）
无头 Blender 侧用 `.dsh/vendor/blender-recon/compare_pose_jsonl.py --shift -1 --tol 1e-5`（已实测 0/294 超差）；
骨名一律用 `pose_bone.mmd_bone.name_j` 并过滤空值；IK 链（腿/足）Blender 与 MMD 解算器不同，要么排除要么留宽容差。
### 10.1 Bullet 2.76 的引擎默认值（票 05 必须显式覆盖的清单，已从 vendored 源码核过）

`third_party/bullet-2.76/src/BulletDynamics/Dynamics/btRigidBody.h`：

| 字段 | 引擎默认 | 为什么必须显式落 profile |
|---|---|---|
| `m_additionalDamping` | `false` | 引擎默认**关闭**附加阻尼，而这套低速死区正是「MMD 的头发会停下来」的机制 |
| `m_additionalDampingFactor` | `0.005` | 吃默认值就等于参数藏在引擎里，profile 不再能解释结果 |
| `m_additionalLinearDampingThresholdSqr` | `0.01` | 低速死区阈值，**与子步数 N 不可复合**（子步越细判定越频繁） |
| `m_additionalAngularDampingThresholdSqr` | `0.01` | 同上 |
| `m_linearSleepingThreshold` | `0.8` | saba 用 `0.01`；我们自己的 `stable` 要显式定 |
| `m_angularSleepingThreshold` | `1.0` | saba 用 `radians(0.1)`；同上 |

对照：saba 在 `MMDPhysics.cpp:489/607` 设 `setSleepingThresholds(0.01f, radians(0.1f))` + `DISABLE_DEACTIVATION`、`m_additionalDamping = true`（`:603`）。
**saba 的世界推进是 `stepSimulation(time, m_maxSubStepCount, 1/60)`（`MMDPhysics.cpp:146`）—— 让 Bullet 自己按 maxSubSteps 累加时间**，
这正是 ADR-0001/本 spec 明令禁止的：我们必须**逐子步显式** `stepSimulation(dt, 1, dt)`，传进去的时间恰好等于固定步长。这一条是「同样输入逐位相同」的前提，票 05 的测试要盯住。
## 11. ABC 导出（票 07）已定事项 —— 证据：`.scratch/cli-bake-pipeline/recon/abc-recon.md`

- **用官方 Alembic SDK，不自研写出器**：Alembic **1.8.12（BSD-3-Clause，不是 MPL）** + **Imath 3.2.1（BSD-3）**，vendored 静态链接。
  实测：104 个编译单元 / 墙钟 29 s，`Alembic.lib` ~39 MB；**Imath 是硬依赖且没有可关闭的开关**。
  开关：`-DALEMBIC_SHARED_LIBS=OFF -DALEMBIC_BUILD_LIBS=ON -DUSE_TESTS=OFF -DUSE_BINARIES=OFF -DUSE_EXAMPLES=OFF -DUSE_HDF5=OFF -DUSE_ARNOLD=OFF -DUSE_MAYA=OFF -DUSE_PRMAN=OFF -DUSE_PYALEMBIC=OFF`。
  许可结论：BSD-3 允许静态链接进 MIT 二进制，只需把 `alembic/LICENSE.txt`（含 THIRD-PARTY 的 ALEMBIC ATTACHMENT A）与 `imath/LICENSE.md` 原文放进 `THIRD_PARTY_NOTICES`（ADR-0005）。
- **坐标变换只在导出侧做**（ADR-0008）：Blender 的 `copy_zup_from_yup` 是 `(x, -z, y)` 硬编码，所以**我们写进 ABC 的是 `abc = (x, y, -z)`**（Xform 平移同规则）。
  带旋转的姿势**把旋转烘焙进顶点**，不写旋转 Xform（Blender 侧旋转用 XZY 欧拉重排且有忽略 shear 的 TODO，是雷区）。
- **帧率**：30fps 整数帧 → ABC 均匀 TimeSampling `1/30`，与 manifest 记录一致（票面无相机轨，ABC 不带相机）。
- **faceset 可选**：有则映射成 Blender 材质槽（0 基）；本里程碑不导出材质。
- **遗留风险（票 07 必须实测收口）**：① det=-1 镜像下的**面绕向/法线方向**（用非对称闭合体验证，必要时同时反转绕向）；② ABC **没有标准的蒙皮权重 schema**，票面只要求「逐帧蒙皮顶点」，所以只导出逐帧 `P`，不导出权重（要权重需另开决策）。
