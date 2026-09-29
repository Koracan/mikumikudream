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
- 真值样本（**只读**，不得写入）：`D:\Koracan\source\cpp\mikumikudream\（已移除的本机第三方见证现场）`（数字按政策移除））、
  `…\（已移除的本机第三方见证现场）`、`…\（已移除的本机第三方见证现场）`。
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
- 资产匹配度：`那份第三方动作见证` 只命中 那份第三方模型见证 （比率数字按政策移除） 骨；`那份第三方烘焙见证` （比率数字按政策移除） 全命中且逐帧稠密 → **票 06 的端到端比对优先用它**，或明确限定在交集上。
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
| `abc_selftest` | 07 | `--output`, `--expected-file`, `--model`（可选）, `--flip-winding`（可选，反证用） | 自检用：写一个合成网格的 ABC + 期望顶点 JSON（专供无头 Blender 往返比对，不是用户功能，但名称同样稳定）。`--model <pmx>`（t07a4 加）读真模型写**静置姿态**的单采样 ABC，用来在真资产上验绕向与坐标；`--flip-winding 1`（t07a4 加）**故意把绕向弄反**，专供 A/B 反证 —— 没有它就无法证明「这个检查会失败」。两者默认关，老调用逐字不变。 |
| `report` | 08 | `--artifacts`, `--output` | H1 不变量统计与判定（+ 09 的 H2 结果） |

- **`physics_probe`（票 05）与 `eval_probe`（票 11）是自检算子，不进上面的公开算子表**：
  它们的存在只为让 CLI 缝上可断言（刚体三模式/样机自检、求值幂等自检），**随时可改名/合并**，
  不构成兼容性承诺。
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
- **`--start` 的语义是「从这里开始模拟」，不是「截取」**（`dump_bones` / `bake` / `export_abc` 同一个意思）：
  物理世界在 `--start` 那一帧**重建**（历史与速度都从零起），动画按 `--start` 那一帧正常取样。
  **实测（当前样机，`impl/cli-bake-pipeline @ 5c28264`）**：`single-joint-pendulum` **烘 0..40 与烘 10..40**，
  重叠区间（帧 10..40）世界矩阵最大差 **0.959323049**；同一对实验把物理关掉（`--physics off`）差是 **0**
  —— 也就是说这 0.959 **全部**来自"物理世界在 `--start` 那一帧重建"。
  更直接的一条：`bake --start 10 --end 40` 的帧 10 与 `bake --start 10 --end 10` 的帧 10 **逐位相同**（worst = 0）。
  （早先记过的 **39.23** 是**票 02 样机返工之前**的单摆读数 —— 那时单摆没有静态锚点、整体自由落体，
  两段的差就是"落体距离"；返工后样机有锚点，同一个实验只剩 0.959，**结论不变**。）
  ⇒ 想"截取"一段动画，请 `0..end` 烘完再切（或对产物做后处理），**别用 `--start` 截**；
  对"从某帧起重开一局模拟"它才是对的工具。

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
- **遗留风险**：
    - ① **面绕向（结论已被真资产推翻并改正两次，2026-09-28）——最终口径见下，不要只看第一版**：
    **最终口径**：内部 PMX 的顶点顺序在 `(x,y,z)` 数值读法下**右手定则朝外**（真资产实测 0.9914）；
    写 ABC 时的 `abc = (x, y, -z)` 是一个 **det = −1 的镜像**，镜像把「朝外」翻成「朝内」，
    这**正好等于** Alembic 的 `faceIndices` 约定（「从外面看顺时针」）。
    ⇒ **索引原样透传即可，写出器不要再翻、t07b 也不要翻。** 翻一次就是把模型写成里外颠倒。
    另外：**Blender 的 Alembic 导入端自己会反转每个 loop**（真模型上 `blender [530,529,528] == reverse(abc [528,529,530])`，23944/23944 面成立），
    所以「在 Blender 里看到的面顺序」比文件里的多一次反转 —— 数数的时候别把它算进去。
    **数字（那份第三方模型见证：（数量按政策移除） / （数字按政策移除） 三角面，单采样静置姿态，`tools/blender_abc_check.bat`）**：
    原样透传 → 绕向一致 **23739/23944 = 0.9914**、rc 0；`--flip-winding 1`（故意翻回去）→ **205/23944 = 0.0086**、检查 FAIL、Blender rc 3。
    逐顶点最大绝对误差 **5.000e-08**。合成闭合体那条路径的落盘字节**逐字节未变**，所以 `outward 24/24`、体积 `+7.307170`、误差 `4.9768e-09` 继续成立。
    **tech lead 独立复现（2026-09-28，在集成分支上，非作者树）**：同一对数字被我用**自己的调用方式**重跑出来 ——
    `abc_selftest --model 那份第三方模型见证` → `blender_abc_check.bat`：透传 **rc （数字按政策移除）**、`--flip-winding 1` **rc （数字按政策移除）**；
    逐顶点最大误差 **5.000e-08**、18609 顶点 / 23944 面、`blender [530,529,528] == reverse(abc [528,529,530])`。
    （顺带一句给自己的教训：我第一次跑这条时**自己的调用方式错了两次** —— MSYS 会把 `cmd //c "..."` 里的路径参数改形，
    以及 `cmd ... | tail` 之后 `$?` 拿的是 `tail` 的退出码。**验证工具本身也会骗人**，这就是为什么"换个执行者/换个调用方式复现一次"值得做。）
    **教训（比结论本身更值钱）**：t07a 第一版得出的是**相反**的结论（「必须多翻一次」），而且它当时的合成网格也「验证」了它 ——
    因为**那块网格的面顺序是按同一个错误信念手写的**，两边一起错就互相抵消。这是**自证**：
    **由实现者自己造的测试数据，会把实现者的错误假设一起造进去。** 换成真资产（不许自己造）+ 你要求的 A/B 反证，结论立刻塌了。
    ⇒ 以后凡是「方向/顺序/单位/坐标系」这类约定，**用真资产验，并且必须有一个"故意弄反"的反证数字**；自己造的几何不能当唯一证据。
  - ② ABC **没有标准的蒙皮权重 schema**，票面只要求「逐帧蒙皮顶点」，所以只导出逐帧 `P`，不导出权重（要权重需另开决策）——仍然有效。
  - ③ **ABC 文件里没有 fps 字段**（t07a 实测）：Blender 的时间→帧换算用**当前场景的 fps**。同样 5 个 1/30s 采样，在默认 24fps 场景里只覆盖到帧 [0,3]，设成 30 才得到 [0,4]。**消费方必须自己把场景 fps 设成 manifest 记录的 30**；这条对票 08/09 与任何外部消费方都适用（已同步更正 `recon/abc-recon.md` §3.2）。
## 12. 票 04 的独立 oracle（已交付，证据：`.dsh/vendor/saba-harness/README.md`）

用 **saba（另一份独立的 MMD 求值实现，MIT）** 跑同样的 PMX+VMD，dump 逐帧骨骼世界矩阵，与我们的 `dump_bones` 按 `(frame, bone)` 比容差。

- **坐标系**：saba 内部右手系（逐层 `InvZ`），`G_saba = D·G_mmd·D`（`D = diag(1,1,-1,1)`），oracle 输出前做 `mm = D·G·D` 回到 MMD 左手系。
  证据：关 IK 后 **250/250** 根骨骼的世界矩阵平移列精确等于 PMX 坐标（max 1.9e-7，旋转误差 0）；根骨恒等式在 495 个关键帧上旋转误差 **0**；两次运行逐字节相同。
- **容差纪律（重要，别照抄别的票的 1e-5）**：saba 的 VMD 贝塞尔反解用 `e=1e-5` 二分（`VMDAnimation.cpp:77-99`），**即使落在关键帧上平移也有 ~4e-4 残差**。所以票 04 对 oracle 的比对用 `--tol 1e-3`，**IK 链骨骼必须排除或放宽**（saba 的 IK 解算细节与 MMD 不同：镜像空间轴限位、Decompose/SolvePlane）。
- 工具：`.dsh/vendor/saba-harness/saba_dump.exe` + `compare_bone_dumps.py --shift <帧偏移> --tol 1e-3 [--exclude-bone '左ひざ*'] [--key bone|idx] [--layout dx]`。
  该工具已自测：同一份自比 → 0/129750 超差；故意错位 1 帧 → 122809 超差报 FAIL；换成另一份动作 → 125213 超差报 FAIL（即它会真的失败，不是永远绿）。
- 实跑基线：那份第三方模型见证 + 那份第三方动作见证 → （数量按政策移除） × （数量按政策移除），VMD 骨名命中 **（比率数字按政策移除）**；那份第三方烘焙见证 → **（比率数字按政策移除）** 命中。
- **骨数 250 vs mmd_tools 的 294 已查明**：差的那 44 根是 mmd_tools 自造的 dummy 骨（`name_j == ""`），不是解析漏读（见 §4.1）。票 03 的 inspect 也报 250。
- saba 的 `MMDPhysics.cpp` **对着我们 vendored 的 Bullet 2.76 能编过（0 error）** —— 这是对 vendoring 的独立交叉验证，也为票 05 以后接「真实物理 oracle」留了路。
### 10.3 VMD 骨名匹配的是 PMX 的**原名（日语名）**，不是英语名（想当然会翻车）

证据：
- saba 的 `VMDAnimation.cpp:200` 是按 `node->GetName()` 建立 `nodeCtrlMap` 来匹配的，而 saba 的节点名来自 PMX 的原名；
- 实测反证：票 02 第一批样机 VMD 用的是 `name_en`（`parent`/`anchor`/`root`/`cloth`/`pivot`/`leg_ik`），oracle 跑出来 `vmd_matched_bones=0`，**动作被静默全丢**，它只能临时把 saba 节点名改写成英语名才拿到基线；
- mmd_tools 侧同样按 `pose_bone.mmd_bone.name_j`（日语）对齐（见 `recon/blender-recon.md`）。

后果：**样机与烘焙产物的 VMD 骨名必须写原名**；读侧匹配不到骨骼的轨道要如实反映（不能表现成「没有动作」）。

另一条同源的坑：**CP932 的 15 字节截断必须落在字符边界**。CP932 一个汉字是 2 字节，`std::string::resize(15)` 会把最后一个字符切一半，产出**非法 CP932**（正是我们读侧 `is_valid_cp932` 会警告的字节）。

## 13. 集成时抓到的一次跨票缺陷（留痕：这就是为什么要做集成检查）

**现象**：合并 `t03a` 后，票 03 之前在一边被 skip 的 fixtures 对账用例**真的跑起来并失败**：
`nanoem consumed only 2927 of 2944 bytes … pmx21-soft-body.pmx`。

**根因（tech lead 实测钉死）**：票 02 的 PMX 写侧 `src/io/pmx_file.cpp` 在软体段把 `material_index` **硬编码写成 4 字节**，而同一个文件头部声明的是 `material_index_size = 1`。
**文件自相不一致** → nanoem 按 1 字节读 → 整段软体错位（2 个 anchor、2 个 pinned 全丢，`cluster_count` 读成 50331648、`aero_model` 读成 -1）。

**决定性实验**：只把头部那一个字节（offset 13）从 1 改成 4，别的字节一个不动 → nanoem 把文件一字节不剩读完，软体字段与 spec 逐字段一致（`group=1 mask=0xffff cluster=3 mass=1.0 margin=0.01 anchors=2 pinned=2`）。

**修复（票 02 `039a002`）**：索引宽度按头部声明写（走 `w.index(...)`）+ 全写侧同类审计（列出 20 处字段）+ **校验器不再共享写侧假设**（按头部声明解析并强制 `offset == length`）+ **两个负向样机**证明校验器会真的失败（`malformed/width-mismatch.pmx`、`malformed/old-soft-body-width-bug.pmx`）。

**教训（两条）**：
1. 「校验器」如果和「写入器」共享同一套假设，它永远抓不到写入器的错。要它 **独立**（按规范/按文件自述解析），且**必须有负向用例证明它会失败**。
2. 票 03「nanoem 读到的字节数 != 文件长度就拒绝」这条策略**第一次真跑就抓出了别人的静默数据损坏**；当时若为了「让测试变绿」而弱化它，这个 bug 会一直躺在仓库里。
### 6.1 manifest 模式（tech lead 冻结，2026-09-28；票 08 实现，票 06/07 写入，票 09 消费）

每次烘焙在其输出目录写一份 `manifest.json`，`schema` 字段为 `mmdm.manifest/1`：

```json
{
  "schema": "mmdm.manifest/1",
  "tool":        { "name": "MikuMikuDream", "version": "0.1.0", "build_kind": "Release" },
  "bullet":      { "version": "2.76", "bt_bullet_version": 276 },
  "conventions": {
    "coordinate_system": "mmd",
    "handedness": "left", "up_axis": "y",
    "unit": "mmd_unit_8cm",
    "fps": 30
  },
  "timeline":    { "fps": 30, "start": 0, "end": 518, "frames": 519 },
  "physics":     { "profile_name": "stable", "profile_version": 1,
                   "profile_sha256": "...", "substeps": 2,
                   "gravity": [0, -98, 0] },
  "inputs":      [ { "role": "model", "path": "...", "sha256": "...", "bytes": 1276754 } ],
  "outputs":     [ { "role": "baked_motion", "path": "...", "sha256": "...", "bytes": 0 } ],
  "operators":   [ { "name": "bake", "params": { "model": "...", "profile": "stable" } } ]
}
```

**硬要求**
1. **确定性**：manifest **不得**包含墙钟时间、随机数或随机器变化的内容 ——
   「同一输入 + 同一二进制连跑两次 → manifest 与全部产物逐位相同」就是票 08 的验收断言本身。
   需要给人看的时间戳时用**可选**参数 `--stamp` 加 `generated_at_utc`，且该字段**默认不参与**确定性比较。
2. **hash**：一律 sha256（小写十六进制）+ 字节数；inputs 与 outputs 都要。
3. **足以复现**：只有 profile **名字**不够 —— `profile_name` + `profile_version` + `profile_sha256` 三者齐全才算（profile 是文件，文件会变）。
4. **足以还原时间轴**：`timeline.fps` 必须显式写出。**ABC 文件里没有 fps 字段**（票 07 实测），外部消费方（Blender 等）必须靠 manifest 里的 30 才能把采样时间换算回帧。
5. **机器可读**：字段名与上面一致；票 09 直接消费它。
6. 路径统一用**正斜杠**；保证跨机器比较时不变。
## 14. 三次同类事故之后的纪律：**每个「生成物」都要有一个锚点断言**

同一个失败模式在本里程碑出现了**三次**，全都长成"看起来通过了，但被验的根本不是那个东西"：

| 事故 | 谁和谁共享了错误假设 | 表面现象 |
|---|---|---|
| 票 02 的 PMX 校验器 | 校验器与写入器共享"索引宽度"假设 | 校验器永远绿，直到 nanoem 拒绝该文件 |
| 票 07a 的面绕向 | 合成测试网格的面顺序与实现共享同一个错误信念 | 合成体 outward 24/24，真资产一测就塌（0.9914 vs 0.0086） |
| 票 04 的蒙皮（票 07b 查出） | `skin()` 少了 bind 逆矩阵；**期望 JSON 由同一个求值器生成** | Blender 往返 5e-08 全绿，而 18609/18609 顶点平均被挪了 12.76 单位 |

共同点：**验证链的输入来自被测代码自己**。所以：

1. **每条"生成物"都必须有一个直接对齐"资产/规范"的锚点断言**，不经过我们自己的任何一环：
   - 蒙皮顶点 → 对齐 **PMX 原始顶点**（静置姿态下必须逐顶点相等）；
   - 写出的 VMD → 对齐 **mmd_tools 的读入**（外部读取器）；
   - 写出的 ABC → 对齐 **Blender 的读入**；
   - 读入的 VMD 插值 → 对齐 **mmd_tools 的布局**（票 10 就是这么抓出 saba 与 nanoem 同错）。
2. **"我们生成一份期望、再拿我们的产物去比它"只能证明自洽，不能证明正确**。凡是这类往返，必须另配一条锚点断言。
3. **保定向的形变骗得过绕向判据**：绕向/法线类判据只对"镜像"敏感，对"整体平移/缩放"不敏感 —— 别指望它兜住别的错。
4. 反面推论：**一个能同时被"对的实现"和"错的实现"通过的外部往返，是零信息量的**。
## 15. 未结清的杂项（**交接清单：下一段工作从这里接**）

> 本节在 2026-09-28 深夜按实际进展**重写过一次**：已完成项保留结论与落点（便于追溯），未结清项按「谁能动 / 缺什么」组织。

### 15.1 已结清（保留落点，便于追溯）

| 事项 | 落点与结论 |
|---|---|
| 票 09 合成基线重生成 | 已完成**两代**：`285eed8b…`（票 10/11 后）→ **`c927da2f…`**（票 18 曲线归属修复后）。`tests/test_09_oracle.py` 补了 `BASELINE_SHA256` 断言（原先**没有字面 sha256**，只钉派生数字）|
| 票 02 返工 + 02c | 已完成。根因是**模型内容不完整**（MMD 9.32 要求 ≥1 形态 + 一个 `表情` 枠），**不是写侧编码缺陷**（mmd_tools 独立导出的同形状文件也崩）⇒ 见 §20。新样机 manifest sha256 = **`4bda8ad7b43340bc0b737f3d9975d7fbc596fe5387a1779f67617396f5959eac`** |
| saba 的 NOTICES 归属 | 已裁决并落地（票 13，`b568efc`）：`THIRD_PARTY_NOTICES` §5「saba — MIT（语义参考）」，ADR-0005 加第二修订段 |
| t08b（H1 统计 + 真 manifest 端到端） | 已完成；H2 的 `NOT_EXECUTED` 显示口径已实现并被用例钉住 |
| `Bone` 的朝向 | 已由**票 11 的姿态通道**正式解决（rest/pose 分离），此条消解 |
| 票 09 的真实 MMD 采集 | **已部分完成**：4 份骨骼级 + 7 份顶点级真值已入库（`assets/oracle/`），`status.json` 的 `collected` 已翻 true。仍未执行的是 H2 的**默认路径**（`assets/oracle/oracle.jsonl` 不存在 ⇒ 不带 `--oracle` 仍 rc=3；这是**正确状态**，第三方 那份第三方模型见证 数据不可入库）|
| 帧相位（§16） | 已由真实数据部分裁决：**相位一致、不是差一帧**；分歧只在帧 0（见 15.2 第 3 条）|
| saba 适用域（§17） | 已更正：真条件是「**插值不参与求值**」或「**两种读法同解**」，**不是**「默认曲线就没事」（实测全默认曲线后 saba 仍差 0.1139 / 0.0363）|
| H1 适用域（§19） | 已裁决并落地：`--h1-mode stability|replay`；`replay` 下那两条判据显示为 **`NOT_APPLICABLE`（不是 PASS）** 且仍如实列出观测值 |

### 15.2 未结清项

**A. 缺一份资产就能验证的（资源正在准备，见 `.dsh/ground/collect/`）**

1. **C3 付与的「平移」语义** —— ★ **已判（2026-09-28，recon2 对账）**：真值 `append-translate`（帧 （帧域按政策移除））里 `付与親` +9.0、`移動付与子1`（率 1.0）**+9.0**、`移動付与子2`（率 0.5）**+4.5**、`対照` 0（恒等式 max|c1−p| = 4.77e-07、max|c2−0.5p| = 2.38e-07）；子1/子2 的父骨**是 `全ての親`**（独立解析），VMD 只有 `付与親` 一条稠密轨 ⇒ 位移**只能**来自 移動付与。**⇒ MMD 传「动画平移」，saba 对、我们错（我们这一侧子1/子2 全程不动，与真值差 9.（数字按政策移除））。** 票面 = `C3-append-translate-semantics.md`（含落点与翻盘条件）。**联动：bake 的付与逆变换必须把动画平移一起减掉 ⇒ 要回写 ADR-（数字按政策移除）。**（原「inconclusive」的前提只在 那份第三方模型见证 上成立。）  <- 从 6e5c（数字按政策移除）^ 恢复
2. **C5 `deform_after_physics` 的次序** —— ★ **已判（2026-09-28，recon2 对账）**，★★ **tech lead 同日裁决：延后（deferred）** —— 机制重写需一份带**机器可读物理开关**记录的新采集 + 一组「位置也动」的对照；重新开票条件见票 C5 的 Comments；**不阻塞**任何已完成项，只挡住求值器顺序里那一步：真值 `deform-after-physics` 里标记**确实**改了两遍的输出，但差的通道是**旋转**不是位置 —— `物理親あり` 位置恒 = 静置 (0,1,−0.4)、旋转 **8.0042° → 8.6353°**（轴 ≈ (−0.710,0.004,0.704)）；`物理親なし` 位置恒 = 静置 (0,1,+0.4)、旋转 ≈ 0；两对的位置差恒为 **0.800000**（= z 镜像基线，**不随帧变**）。★ 两根父骨的**动画平移（+0.04/帧）在真值里完全没被用上**（x 全程 0），而 `下游なし` 自己的 2°/帧旋转动画照常生效。我们这一侧（票面 §4.2 口径 `--substeps 2`）两对都错，且错法不同（`物理親あり` 掉到原点 (0,0,0)、`物理親なし` 跟着动画）⇒ **§1 那套「发布静置位姿」的机制解释不了真值**。票面 = `C5-deform-after-physics-ordering.md`（含「37.30° 是 substeps 1 的旧数字」这条口径警告）。  <- 从 6e5c783^ 恢复
3. **帧 0 的物理初值口径** —— 已升级成更硬的结论：MMD 帧 0 的物理状态是**采集历史量**（`single-body-drop` 真值帧 0 **已落地静置** y=（数字按政策移除）；那份第三方模型见证 那份帧 0 却**接近动画姿态**）。⇒ ① **采集流程必须写死**「先 reset 物理 → 播到第 （数量按政策移除） → 再导」；② **我们是否把帧 0 改成从动画姿态起步仍是未决的语义选择**（我们现在含 （数量按政策移除）子步、初值在建模位置）。**裁决前不许把任一侧写成普遍口径。**
4. **SDEF（票 14）** —— ★ **已判（2026-09-28，recon2 对账）**：真值 `sdef-skin` 里 v21（BDEF2 0.5/0.5）与 v22（SDEF 0.5/0.5）的世界坐标差 |v21−v22| 逐帧增长：f0/f1 = 0 → f15 **9.963e-03** → f29 **3.853e-02** → f40 **7.163e-02**，方向从 (+0.934,+0.358,0)@f15 转到 (+0.707,+0.707,0)@f31（肘 90°）。**票面 §1 引的那条公式（saba/mmd_tools，含 saba 读入时的 `rw / R0' / cr0` 变换）复现真值 v22 到 4.77e-08 ⇒ 公式是对的**；我们按 BDEF2 求值 ⇒ `|v21−v22| = 0`（实测 41 帧全 0）⇒ **我们错的就是那一项本身，同量级同方向。** 另：`buffer` 下标 ≡ PMX 顶点号（24×24 全排列扫描的唯一最优 + 全量复现 1.353e-07）。票面 = `14-sdef-real-spherical-deform.md`。  <- 从 6e5c783^ 恢复
5. **`single-joint-pendulum` 的定性分歧** —— ★ **已判（2026-09-28，recon2 的分离实验）**：两份样机**逐字节同一份 VMD**（sha256 `3c7c89eb…`，296 B），唯一差别是 `pendulum-tilt` 多一个 P2P 关节（`pendulum-free` 无关节；刚体/骨完全同）。真值：**`pendulum-free` 的 `棒` 确实在掉**（y −17138.912 → −19503.389，Δ = −2364.477；x/z 与旋转全程不变）⇒ **MMD 在这个模型上确实推进物理**；而 `pendulum-tilt` 的 `棒` **完全冻结**（41 帧里 max |p(f)−p(0)| = 6.0e-08、自身旋转偏差 0.000000°、相对支点偏移 (0.5,−0.053771,0) 恒定到 6e-08 ⇒ **刚性连接**，且带一个 **0.053771 的静态约束违反**），`支点` 两边都完全不动。⇒ **结论：MMD 在这条 P2P 关节上没推进/被冻结**（不是「物理没开」，也不是我们的锚点/限位语义）；「是锁死、还是该刚体在导出期间休眠/不被步进」本数据集分不出来。**注意两份自由落体的帧 0 都带巨大的历史速度**（free 的帧 0 初速已 −57.371/帧 = −1721 单位/s，隐含 a ≈ −80.2 单位/s²）⇒ 这条与第 3 条（帧 0 是采集历史量）同源，free 不能拿来做定量比较，只能做定性。  <- 从 6e5c783^ 恢复




6. **★ VMD 的「表示/IK」段是否被 MMD 理会 ★**（§21）：真值显示 **MMD 在帧 0..30 每帧都解 IK**，而我们的 VMD 写着帧 0..14 与帧 30 `enabled=0`。
   **若 MMD 忽略该段 ⇒ ADR-0004 的 bake 机制（帧 0 打 IK-off 键）在 MMD 里失效**：加载烘出的 VMD 时 MMD 会重新解 IK **覆盖我们烘进去的 FK 取值**，而**两边都不报错**。这是核心功能的承重假设，而现有全部 bake 验收都在我们实现内部，**测不到它**。
   ⇒ 采集三份对照（我们写的 all-on、我们写的 all-off、**MMD 自己保存的 IK-off VMD**）；结论矩阵见 §21。**结论出来前不许把「bake 已验收」当成「IK 在 MMD 里真的被关掉了」。**
7. **IK 开关语义**（第 6 条的另一半）：`single-leg-ik` 上「双方都在解」的 15..29 窗口里，我们的 IK 解与真值**一致**（位置 ≤0.0041、旋转 ≤0.733°）；分歧全在「我们按轨关、MMD 照解」的 0..14 与帧 30（旋转最大 180°）⇒ 与第 6 条一并裁决，**不许只凭这一份就改读/写侧**。

**C. 工具与文档（不影响正确性，但会误导人）**

8. **`tools/build.bat` 在构建失败后仍打印 `[OK] …mmdm.exe`**（因为旧 exe 还在）⇒ 会让人把「构建失败 + 旧产物」读成「构建成功」。（`tests/run_all.py` 的陈旧守卫**正确地**拒绝了运行，这条守住了。）正在修，要求配**能红**的用例。
9. **`src/io/README.md:106`** 的控制点公式（`(x/127, (107−y)/107)`、y 反着存）与**读写两侧代码都不符**（真值支持「不反转」，否则默认曲线就不是线性）⇒ 先实测判定，**只改对的那一侧**。
10. **样机生成器给非 IK 骨写了 inert IK 轨**（§21 实测：`全ての親` / `親`）—— **已知、无害、将来清理**（现在不动：会改已定稿样机与 manifest）。真实 MMD 产物 `那份第三方动作见证` 的 IK 段是 **（数量按政策移除）**。
11. **`saba ↔ src/eval` 的逐行/结构比对从未做过** ⇒ 票 13 的 §5 刻意既不声称抄了、也不声称没抄。要收口只能做那次比对（建议票号 `17-saba-vs-eval-derivation-audit`）。

**D. 已知局限（写清楚，防止被当成「已验证」）**

12. **H2 三条判据对「单帧大错、整体幅度对」完全不敏感**：主频修好前 amplitude 比值仍是 1.00048 PASS，而同一根骨逐帧最大平移差 **4.85 单位**。（同类：`decay_tau` 在「不会停的运动」上不可测 —— §19 适用域。）
13. **「哪个子步数 N 最接近 MMD」不能普遍化**：那份第三方模型见证 上最接近 **N=4**、`single-body-drop` 上最接近 **N=2**（差别来自初值）⇒ **不许写进 CONTEXT**。
14. **重力 −98 只有一处证据**（那份第三方模型见证 的 （数量按政策移除）自由落体窗口，−97.82…−98.16）；`single-body-drop` 没有自由落体段、**反解不出 g**。
15. **顶点级真值的使用须知**（已写进 `assets/oracle/README.md`）：**世界位移 ≠ 形态偏移** —— 只有**单骨权重 w=1** 的顶点才逐位相等；多骨权重会被混合**缩放甚至反向**（实测 4 骨权重 0.4/0.3/0.2/0.1 的顶点：偏移 −0.05 → 世界位移 **+0.04**，且系数随骨姿态变、**不是常数**）。蒙皮方程已按真值验证到 **4.27e-08**：`world = Σ w_i·(M_i^cur·M_i^rest⁻¹)·(v_rest + w_morph·offset)`。
16. **我们的 CLI 没有「设形态权重」的入口** ⇒ 顶点级对账必须用 `w_morph=0` 的那几份真值。
## 16. 帧相位：一条**没有 oracle 的语义决定**（票 11 提出，必须显式记账）

票 11 把「逐帧姿态」与「静置数据」分开之后，`evaluate()` 的顺序固定为：
**发布姿态 → 物理（含本帧自己的子步）→ 吃回**。由此产生一个语义决定：

> **帧 k 的产物包含帧 k 自己的子步**（帧 0 也有物理差异，实测 ~0.0816；对照 worst 0.3837 在第 2 帧）。

**这条相位是票 11 定的，没有 MMD/saba 的逐帧 oracle 仲裁**（saba 侧是无物理替身）。它改变了票 06/07b 的帧 0 语义，并且让原先两条「帧 0 应当没有物理差异」的断言作废 —— 那两条断言的其实是票 05「物理写回晚一帧」的**偏离**，不是语义。

记账要求：
1. 这条假设要在 `CONTEXT.md`/票面可见（票 11 已写词表）；
2. **唯一的仲裁途径是 H2 的真实 MMD 数据**（票 09）：若将来采到真实数据，「帧 0 是否有物理位移」是一个**可判定**的问句，届时用它来定这条相位 —— 在此之前不许假装它已被验证。
3. 相关的未证清单（票 11 自己列的，保留原样）：严格位移等式只在刚体偏移平移 = 0 时成立；旋转驱动模式 0 无独立 oracle；幂等只覆盖同二进制/同输入/同起始帧；两个反证只证明检查器会失败；帧回退重建世界只在样机上验过（真资产未跑两次重跑）。

**另有一条待真实数据仲裁的语义分歧（票 06 量出，票 12 明确不动它）**：旋转插值我们用 **slerp**，Blender 是「四元数分量各自贝塞尔 + Nlerp」。
`那份第三方动作见证` 相邻键之间旋转动辄 >（角度数字按政策移除），两种做法的差被放到最大（Blender 重放该源文件 （数字按政策移除）,（数字按政策移除） 超差、worst （数字按政策移除））。
**这可能是"两个近似之差"，不是 bug** —— MMD 本身怎么算没有 oracle 仲裁。它与帧相位一样，属于"只有真实 MMD 数据能定"的清单。
## 17. saba 作为 oracle 的**适用域**（票 10 + 票 12 的合并结论；票 09 的链必须按此设限）

**saba 与 nanoem 犯了同一个 VMD 插值块下标错**（saba `VMDAnimation.cpp:20-29` 只读前 16 字节、`:447-450` 传 `&m_interpolation[0..3]`；nanoem 读完前 16 字节就 `skip(48)`）。
票 10 把我们的读侧改成**真实布局**（块起点 0/16/32/48、块内 stride 4；独立核对 `mmd_tools` 的 `vmd/importer.py:498/547`）之后：

| 动作类型 | saba 是否仍是对齐的 oracle | 实测 |
|---|---|---|
| 线性/默认曲线（稠密样机） | **是** | 排除对照组 86 根骨后 **0/85,116 超差 / 2.57e-06** |
| 非默认曲线的真实动作 | **否** | `那份第三方动作见证` 帧 （数字按政策移除） 超差、最大 （数字按政策移除）** |

> **更正（2026-09-28，实测推翻了我先前的概括）：saba 的有效条件是「插值不参与求值」或「两种读法读到同一组曲线」，不是「默认曲线就没事」。**

> 我曾把条件写成「saba 只在线性/默认曲线的动作上是有效 oracle」。**这是错的**：把 append-chain / chain-hang 的曲线**全换成默认曲线**（逐字节其余不动）后，saba 仍差 **0.1139 / 0.0363** —— 因为默认块 `(20,20,107,107)` 里平移 Z 与旋转的 **x1 位是填充字节**，saba 照样读成 0。

> 另外：本节表里「线性/默认曲线 0/85,116 超差 / 2.57e-06」那一行其实是 **Blender 对照**的结果，被转记到了 saba 名下（已更正）。

> **正确用法（票 04 的 4 条对账已照此改）**：给 saba 喂「**两种读法同解**」的输入（例如每键都一样的 dual_read_block，或每帧都有键的稠密轨道），并把原封动作留作**负控**（断言它在 saba 上必须差得远，实测 0.2401）。

推论：票 09 的 H2 若要拿 saba 当替身（合成基线），必须**同时**声明曲线的默认性；对真实 MMD 数据则不受此限（MMD 本身是正确的仲裁者）。

> **追加适用域（2026-09-28，C3 真值判定连带发现）：含「平移付与」且付与親带动画平移的模型上，saba 也不是有效 oracle。**
> 原因（读码，**未跑 saba harness**，见票 C3 的未证项 ③）：saba 的付与平移源取自 `GetTranslate()` ⇒ `m_translate`，而 VMD 动画写的是**另一个字段** `m_animTranslate`（`MMDNode.h:39/48`、`VMDAnimation.cpp:121/164/171`；只有 `MorphBone` 写 `m_translate`，`PMXModel.cpp:1306`）⇒ **saba 的平移付与源只含形态位移，不含动画平移**。
> 真值（`append-translate` 样机）判的是 **MMD ≠ saba ≠ 我们（改前）**：MMD 传 **动画平移**（子1 +9.0、子2 +4.5、対照 0），我们与 saba 都只传形态位移。
> ⇒ 措辞更正：本节及票面里"**saba 的口径对**"这句话**不成立**，正确说法是"**MMD 与 saba 在这条语义上不同，saba 在此处不是有效 oracle**"。

## 18. 票 12 的教训：**票面前提也可能错**
票 12 的票面写着"真资产上已复现（键序不单调 → 取错区间）"，实施者用硬证据推翻：
`nanoem` 对骨键/形态键/表示枠键都按帧号 `qsort`（`nanoem.c:5322/5354/5480`），读侧给出的轨道**永远是升序**（366 骨轨 + 62 形态轨无一条非单调）；合成反例（文件序 0,20,10）在**修前二进制**下也给排序解 6.0。

因此：① 该缺陷在当前读侧**不可达**；② 修复仍保留，但理由是「**对未记录的上游实现细节的隐式依赖**」而非"线上 bug"，且**单调轨道逐字节不变**（五份 dump sha256 全同）；③ 票 06 那条"稀疏动作分歧归因于键序"**已被推翻** —— 真正的分歧源是 slerp vs Nlerp（见 §16）。④ **连带更正（我自己的错，记此以防重犯）**：我曾把"122,731 → 113,443"归因于票 10 的读法改变；票 06 在定稿树上并排复测证明**不是** —— 113,443 是 `dump_bones`（**不带物理**）、122,731 是 `bake --ground-truth`（**带物理**），两者**口径不同**；公平对照下烘焙产物与源动作只差 **134/129,750 = 0.1%**。**我在没做并排复测的情况下传播了一条归因** —— 这正是本文件反复要求别人不要做的事。

纪律：**票面是假设，不是事实**。实施者推翻票面前提时，要（a）给出可复现的硬证据，（b）**改票面而不是留着一个已知为假的前提**。
## 19. H1 的**适用域**问题（最终验收时发现，必须记账；建议开票）

在最终干净检出上对**旗舰路径**（`那份第三方模型见证` + 真实动作 `那份第三方动作见证`，（帧域按政策移除），物理开）跑 `report --artifacts`：

```
H1 verdict = FAIL  (7 条判据)
  finite_samples             PASS  0          <= 0
  displacement_bounded       PASS  7.9484828  <= 83.29
  velocity_bounded           PASS  70.6042715 <= 98
  energy_bounded             PASS  44954.4514 <= 2540258
  final_velocity_converged   FAIL  69.6230323 <= 0.5     <- worst 右足首 @ frame 9
  penetration_bounded        PASS  0.799908459 <= 1.0
  penetration_not_persistent FAIL  21 帧      <= 10
```

**这不是烘焙的缺陷**（同一产物的自洽性 1.19e-07；H1 在这里是拿烘出的 VMD 做空物理重放）。它的含义是：**这两条判据（「末段会停」「穿透不持续」）是「物理稳定性」判据，而真实舞蹈动作按定义就是不会停的。** 把 H1 无差别地套到任意动画的 manifest 上，正常产品也会显示 `H1 FAIL` —— 使用者会误以为产品坏了。

交接要点：
1. **需要区分模式**：建议加 `--h1-mode stability|replay`（或让这两条判据只在"被物理驱动的骨骼"上生效），并在报告文本里写明"本条判据不适用于动画重放"；**不允许**为了让真实动作变绿而放宽阈值；
2. `penetration_not_persistent = （数量按政策移除）` **单独看是需要查的**：那份第三方模型见证 有 （数量按政策移除）**零厚度**方块刚体（票 05 报的 `R_sway_*`），持续穿透可能来自它们、也可能是真实模型的重叠 —— 在没查清之前**不许**当成"已知无害"；
3. 在解决之前，`report --artifacts` 对真实动作必须**如实**显示 FAIL（本文件的一贯纪律：宁可红着说清楚，不要绿着骗自己）。

> **本节数字已在票 18（插值曲线归属改为右端点）之后重锚**：重锚前为 7.71 / 50.68 / 35477 / 37.39 / 0.8136。**结论不变**（仍是「物理稳定性判据不适用于动画重放」）；另：21 帧那一对在重锚后唯一为 **带避/L_belt_1_1**（21 帧），而 下半身/L_belt_0_1 降到 15 —— 旧表里两对并列 21，取 max 只是随手挑一条。

## 20. 样机让真实 MMD 崩溃的根因（已用 A/B 定死，**不是写侧的错**）

**现象**：`assets/fixtures/*.pmx` 里除 `collision-pair.pmx` / `collision-pair.b.pmx` 之外，在真实 MikuMikuDance v9.32 x64 里载入即崩
（版本对话框 → 模型信息框 → 点确定 → 几秒无响应、低 CPU → 退出）；`pmx21-soft-body.pmx` 被版本拒（另一类：MMD 只读 2.0）。
**返工前的旧样机分类完全相同** ⇒ 不是票 02 返工引入的。

**排查过程（每一步都带反证）**：

1. 我先猜「头部声明宽度 ≠ 数据写入宽度」⇒ **被证伪**：独立严格解析器（只按声明宽度读 + 必须恰好停在 EOF + 每个索引 < 段元素个数）对 8 份样机全部 EOF 精确、零错误；同一解析器对 `那份第三方模型见证` / `初音ミク.pmx` / `巡音ルカ.pmx` 三份**真实模型**同样 EOF 精确 ⇒ 布局信念被 MMD 接受过的文件验证过。`collision-pair.pmx` 只有 （数量按政策移除）却声明 （体积数字按政策移除）索引**也能载入** ⇒「过宽」无关。
2. 实测反向对照：**崩的那份把顶点索引宽度 2→1 仍崩、能载入的那份把 4→2 仍能载入** ⇒ 宽度**彻底**排除；**MMD 几乎不占 CPU** ⇒ 我猜的「骨层级自指 → 死循环」**也排除**。
3. 全字段对差（覆盖每个字段）：**「组内全一致、组间不同」只有 17 条，全是同一件事** —— 崩的 5 份 `n_morphs = 0` 且只有 `Root` 一个表示枠；能载入的 2 份 `n_morphs = 1` 且有 `Root` + `表情`（`表情` 元素数 = 形态数）。语义审计（骨自指/成环、付与环、IK 目标自指、刚体、关节字节 4/5、形态 offset、**NaN/Inf**、重名、空枠、材质面数之和）**8 份零红旗**。
4. **决定性的 A/B（实测）**：
   - `append-chain__fix-morphframe.pmx`（**只补 1 个顶点形态 + 1 个 `表情` 枠，其余一字节不动**）→ **可载入**；
   - `single-leg-ik__fix-morphframe.pmx`（同上，带 IK）→ **可载入**；
   - `reexport-append-chain.pmx`（**mmd_tools 4.5.14 导入→原样导出**，独立实现，同样是 0 形态 + 只有 Root）→ **也崩**。

**结论（要说准）**：**我们的 PMX 写侧没有写错**（格式合法、字段自洽、布局被真实模型验证过、零语义红旗）。错的是**样机作为「给 MMD 用的模型」不完整**：
**MMD 9.32 要求模型至少有 （数量按政策移除）形态 + 一个 `表情` 表示枠**（真实模型无一例外：那份第三方模型见证 （数量按政策移除）/13 枠、初音ミク （比率数字按政策移除）、巡音ルカ （比率数字按政策移除），且第 （数量按政策移除）枠必叫 `表情`）。
**两个独立实现（我们与 mmd_tools）产出同一种崩溃形状** ⇒ 这条约束在**模型内容**层面，不在编码层面。

**因此硬性规定**：`assets/fixtures/**` 里每一份模型都必须带 **≥1 个形态**与**一个 `表情` 表示枠**；采集前**必须先在真实 MMD 里载入一次**（它是唯一裁决者）。

**这条教训值得单列**：我们的读侧（nanoem）与**另一个独立实现**（mmd_tools）**都接受了**这批文件，而唯一真正的裁决者（MMD）拒绝了 ——
**「多个独立实现都接受」仍然不是「目标实现接受」**。凡是我们自己定义、自己消费、只被自己的验证链覆盖的格式，必须有一个**外部消费者**锚点（PMX→MMD、VMD→MMD/mmd_tools、ABC→Alembic/Blender）。

## 21. VMD 的「表示/IK」段：bake 是对的，但**它依赖的一条假设被真值动摇了**

起因：票 19 的作者记账时留了一条未核实的观察 ——「采集侧 inert IK 轨（drop/pendulum/chain-hang 的 VMD 各有一条给**非 IK 骨**写的开关轨）来源未核」。我自己把 VMD 的「表示/IK」段解出来核了（**注意**：VMD 的 count 是**分段交错**的，不是 6 个 count 连在一起 —— 我第一版解析器就栽在这里）：

```
single-body-drop.vmd   IK 段 2 帧：帧 0 可见=1 [('全ての親', 1)]，帧 30 [('全ての親', 0)]   ← 非 IK 骨，inert
append-chain.vmd       IK 段 2 帧：帧 0 [('親', 1)]，帧 20 [('親', 0)]                      ← 非 IK 骨，inert
single-leg-ik.vmd      IK 段 3 帧：帧 0 [('左足ＩＫ', 0)]，帧 15 [('左足ＩＫ', 1)]，帧 30 [('左足ＩＫ', 0)]  ← 正确
那份第三方动作见证（真实 MMD 产物）IK 段 **（数量按政策移除）**                                                      ← 真实世界根本不用这个段
```

⇒ ① inert 轨来自**样机生成器**（`src/fixtures/fixture_specs.cpp`），MMD 与我们都不理它，所以**无害但错的**；② 真实舞蹈动作**不带这个段**。

**bake 的输出是对的**（实测 那两份第三方见证 （数量按政策移除））：

```
那份第三方烘焙见证  IK 段 （数量按政策移除）：帧 0 可见=1 [('左足ＩＫ', 0), ('左つま先ＩＫ', 0), ('右足ＩＫ', 0), ('右つま先ＩＫ', 0)]
```
即**正好是模型的 4 根 IK 骨、全部 enabled=0**，而且 `bake_operator.cpp:701` 会在源动作带 IK 键时**替换**它们并告警 ⇒ ADR-0004 的「帧 0 打 IK-off 键」在**写侧**是正确实现的。

### ★ 但是：真值显示 MMD **没有理会**这个段 ★（这一条会动摇 ADR-0004 的机制）

`single-leg-ik` 的真值实测（票 19）：MMD 在 **帧 0..30 每一帧都在解 IK**，而我们的 VMD 明确写着帧 0..14 与帧 30 `enabled=0`；我们**照着轨办事**，这就产生了 0..14 与帧 30 的巨大分歧（旋转最大 180°）。

**如果 MMD 真的忽略 VMD 的 IK 开关轨，那么 ADR-0004 的 bake 机制（帧 0 打 IK-off 键让 MMD 停止解 IK）在 MMD 里是失效的** ——
加载我们烘出的 VMD 时，MMD 会**重新解 IK 并覆盖我们烘进去的 FK 取值**，而**两边都不报错**。这是里程碑核心功能的一条**承重假设**。

**必须在下结论前排除的替代解释**（否则会把「我们写这个段写错」误判成「MMD 忽略这个段」）：
1. 名字匹配口径（MMD 是否用**显示名**而非 PMX 原名匹配）；
2. 段格式细节（`visible` 字节语义、每帧一条 vs 每条一个 entry、名字的 CP932 截断）；
3. **MMD 自己写的 VMD 长什么样** —— 这是决定性对照。

**因此采集方案必须加第三种对照**（见 `.dsh/ground/collect/`）：让用户在 **MMD 的 UI 里**给 `左足ＩＫ` 打一个 IK-off 键并**由 MMD 自己保存**一份 VMD，然后把这份 VMD 解出字节、与我们写的那份**逐字段对比**。三种输入的结论组合：

| 我们自己写的 all-off VMD | MMD 自己保存的 IK-off VMD | 结论 |
|---|---|---|
| MMD 仍解 IK | MMD 仍解 IK | **MMD 忽略该段** ⇒ ADR-0004 的 bake 必须换机制（**必须开票并重新设计**） |
| MMD 仍解 IK | MMD 停止解 IK | **我们写这个段写错了** ⇒ 修写侧（`src/io/vmd_file.cpp` 或生成它的地方） |
| MMD 停止解 IK | MMD 停止解 IK | 真值那次测量的前提有问题（例如 `single-leg-ik.pmx` 的 IK 骨名/显示名不一致）⇒ 回头查样机 |

**在结论出来之前**：不许把「bake 已验收」当成「在 MMD 里 IK 真的被关掉了」；也不许据此改 ADR-0004（要么证据、要么共存两种可能）。

### 21.1 真值结果（2026-09-28 夜，用户在真实 MMD v9.32 采，9 份）—— **结论被改写**

| 数据集 | 输入文件的形状 | 真值里 `左ひざ`/`左足首` |
|---|---|---|
| `ik-toggle-on`（我们写，全 on） | 2 骨键 + **cams=3** + 3 条 IK 项 | **随帧移动**（0.6111）= MMD 在解 IK |
| `ik-toggle-off`（我们写，全 off） | 同上，只差 IK 位 | **随帧移动**（0.6111）= MMD 在解 IK |
| `ik-toggle-mmd-authored`（MMD 自存） | 1 骨键 + **1 形态键** + **cams=0** + **1 条 IK 项** | **一动不动** = IK 被关掉 |

**两条硬事实**：

1. **`on` 与 `off` 的 `oracle.jsonl` 逐字节完全相同**（186 行 = 31 帧 × 6 骨，`cmp` 无差异）。两个只差 IK 开关位的文件，MMD 给出**一个字都不差**的输出 ⇒ **我们写的 IK 段对 MMD 的读数完全没有影响**。
2. MMD 自存那一跑里，`左足ＩＫ` 移动 **0.4031**，**恰好等于帧 30 那个键的位移模长** `√(0.1² + 0.3² + 0.25²) = 0.4031` ⇒ 那一跑的场景里**确实带着动作**（不是"什么都没动所以看不出"），而腿不动 ⇒ **IK-off 生效了**。

⇒ **改写 §21 的结论**：不是「MMD 忽略这个段」，而是「**这个段有用（MMD 自己那份生效），但 MMD 没有读到我们写的那一份**」。
原 §21 决策表落在**第二行**（「我们写这个段写错了」），但**病灶还没定位**。

### 21.2 两个嫌疑（都已缩小到可分离）

| 嫌疑 | 证据 |
|---|---|
| **相机段**：我们样机的 VMD 带 **（数量按政策移除）相机键**（`cams=3`）；而 **MMD 自存的、`bake` 的输出、真实 MMD 产物 `那份第三方动作见证` 全是 `cams=0`** | MMD 可能在相机段处停下/拒绝继续读，于是后面的 IK 段从未被解析；这能**同时解释** on/off 两份（都没被读到 ⇒ 都退回默认 on ⇒ 结果逐字节相同）|
| **多余的 IK 项**：我们写 **3 条**（帧 0/15/30），MMD 自己那份只有 **1 条** | 若 MMD 对「同一条链出现多次」的处理与我们假设的不同 |

**重要**：`bake` 的输出形状 = **cams=0 + 1 帧 N 项（N = 模型 IK 骨数，全 `enabled=0`）** ⇒ 与 MMD 自己那份的形状**一致**。所以若元凶是相机段，**bake 是安全的**。
这条必须实测，不能推断 —— 见 21.3。

### 21.3 追加采集（4 份，`.dsh/ground/collect2/`）—— 每份只改一处，已逐字节验证

| 数据集 | 相对 `ik-toggle-off.vmd` 只改了什么 | cams | IK 项 |
|---|---|---|---|
| `ikoff-nocam` | **只去掉相机段** | 3 → 0 | 3（全 off）|
| `ikoff-oneentry` | **只留帧 0 那一条 IK 项** | 3 | 3 → 1 |
| `ikon-nocam` | 来自 `ik-toggle-on.vmd`，只去掉相机段（**运动对照**，腿必须动）| 0 | 3（全 on）|
| `ikoff-bakeshape` | **去掉相机段 + 只留帧 0 一条** = **与 bake 输出形状完全一致** | 0 | 1 |

判定：`ikoff-nocam` 不动 + `ikon-nocam` 动 ⇒ **相机段是元凶**（且 `bake` 因为 `cams=0` 而安全，再用 `ikoff-bakeshape` 落实）；`ikoff-bakeshape` 若**动** ⇒ **ADR-0004 的 bake 机制在 MMD 里不成立，必须换机制**（最高优先级）。

**记账纪律**：`ik-toggle-on` 与 `ik-toggle-off` 那两份真值**逐字节相同** ⇒ 它们的"信息量"只有一份，**不许当成两次独立确认**。

### 21.4 追加 4+1 份的结果（2026-09-28 夜）—— **元凶是相机段；bake 的形状在真实 MMD 里成立**

判别量：`左ひざ`/`左足首` 随帧变化 = MMD 在解 IK；不动 = IK 被关掉。（`左足ＩＫ` 自己也列出，用来确认"场景里到底有没有动作"。）

| 数据集 | 只改了什么 | cams | IK 项 | 左足ＩＫ | 左ひざ | 判定 |
|---|---|---|---|---|---|---|
| `ik-toggle-off`（上轮） | — | 3 | 3（off） | 0.4031 | **0.6111** | 段没被读到 |
| **`ikoff-nocam`** | **只去掉相机段** | **0** | 3（off） | 0.4031 | **0.0000** | ★ **段被读到了** ★ |
| `ikoff-oneentry` | 只留 1 条 IK 项 | 3 | 1（off） | 0.4031 | 0.6111 | 多项**不是**元凶 |
| `ikon-nocam` | 只去掉相机段（on） | 0 | 3（on） | 0.4031 | 0.6111 | 运动对照 ✓ |
| **`ikoff-bakeshape`** | 去相机段 + 只留帧 0 一条 | **0** | 1（off） | 0.4031 | **0.0000** | ★★ **bake 的形状被遵守** ★★ |
| `ikoff-authored-reload` | MMD 自存那份重新载入 | 0 | 1（off） | **0.0000** | 0.0000 | **空实验**（见下） |

**结论**：

1. **元凶是相机段**：`ikoff-nocam` 与 `ik-toggle-off` **只差那 183 字节的相机段**，结果从"照解 IK"翻成"遵守 IK-off" ⇒ **我们的 3 条相机键让 MMD 读不到其后的 IK 段**（骨键在相机段**之前**，所以骨键照常生效 —— 这解释了为什么"动作生效但 IK 开关不生效"）。
2. **多余的 IK 项不是元凶**（`ikoff-oneentry` 仍被无视）。
3. ★★ **`ikoff-bakeshape` 被遵守 ⇒ `bake` 的输出形状（`cams=0` + 1 帧 N 项 `enabled=0`）在真实 MikuMikuDance 里成立 ⇒ ADR-0004 的「帧 0 打 IK-off 键」机制**经真实 MMD 验证可用** ★★ —— 这是本里程碑核心功能第一次在目标应用里被验证（此前全部验收都在我们实现内部）。
4. **`ikoff-authored-reload` 是空实验，必须如实记账**：MMD 自己导出的那份 238 字节文件里**没有 `左足ＩＫ` 的键**（只有 `全ての親` 1 键 + 1 形态键 + 帧 0 的 IK-off 项）⇒ 重新载入后**整个场景什么都不动**（连 `左足ＩＫ` 都是 0.0000）⇒ **它无法判别 IK 段**。顺带的收获：**不能把「MMD 的保存动作」当作场景的忠实副本**（它把动作丢了）。
   上一轮那份 `ik-toggle-mmd-authored` 由用户说明为「**界面里调 IK off 后直接采集**」⇒ 它证明的是「**UI 里的 IK 开关被遵守**」，不是「文件里的段被遵守」。
5. ⇒ **修正票 16 的范围**：**我们的求值器语义没错** —— 我们本来就按轨办事（`test_04` 的 `test_vmd_ik_keys_are_honoured` 也覆盖了），而且 IK **解算器**在双方都在解的 15..29 窗口上与真值一致（位置 ≤0.0041、旋转 ≤0.733°）。错的是**样机生成器把相机段写进了模型动作文件**，使 MMD 读不到后面的 IK 段。
6. ⇒ **新问题（票 24）**：是「**任何**非空相机段都会让 MMD 停止解析后面的段」还是「**我们写的相机段**格式有问题」？后者会直接影响「导出相机动作」这个产品能力。实验：请用户在 MMD 里保存一份**相机动作** VMD 交回来，与我们的相机段**逐字节对比**。
7. **影响面（必须重述的旧结论）**：`single-leg-ik.vmd` 与本轮 6 份采集都带相机段 ⇒ 一切关于「MMD 照不照 IK 轨办事」的说法都要改述为「**MMD 没读到我们这份文件里的 IK 段**」；而「IK 解算器与 MMD 一致」那条**不受影响**（那一窗口双方都在解）。
8. **教训**：样机生成器把两种**互相污染**的测试内容塞进了同一个文件（相机段 + IK 段）。**一个文件里混装多个待测通道，会让"没被读到"伪装成"语义不同"** —— 这一条比单个 bug 值钱。

### 21.5 更正（用户裁决）：这不是 MMD 的怪癖，**是我们违反了 MMD 的使用约定**

用户指出：**在 MMD 里相机动作与模型动作本来就是分开的两回事，模型动作文件里不该有相机帧**（原话：「模型动作加相机帧无论如何都不合理」）。tech lead 确认这条成立，并据此**改写 §21.4 的解读**：

- §21.4 的**事实**不变（去掉相机段后 MMD 就读到了 IK 段；`ikoff-bakeshape` 被遵守）——那是实测。
- **解读改变**：MMD 在相机段处不再往后读，**是符合约定的行为**，不是需要绕过的怪癖；**根因是样机生成器把相机段写进了模型动作文件**。
- ⇒ **`ikoff-goodcam`（把相机插值字节换成 MMD 那份）不再需要采集**：它想区分「相机段的内容是否决定 MMD 是否继续解析」，而既然我们**根本不该写相机帧**，这个问题对本里程碑无影响。**已取消，不占用用户时间。**
- ⇒ **`ikoff-bakeshape` 被遵守这件事，恰好与约定自洽**：它 `cams=0`（我们 `bake` 的输出本来就不带相机段）⇒ 「模型动作必须是相机free」这一条规则**同时解释了全部观测**：

```
cams=0 + IK off  ->  MMD 遵守   (ikoff-nocam, ikoff-bakeshape, ikon-nocam)
cams>0 + 任何 IK  ->  不读到 IK 段  (ik-toggle-on/off, ikoff-oneentry)   <- 违反约定，MMD 停在相机段
```

**行动**（见票 20/2025-09-28 的追加与 `.scratch/cli-bake-pipeline/issues/` 里的样机卫生票）：

1. **样机生成器不再往模型动作 VMD 里写相机键**（既有 7 份的字节**不动**：它们的 sha256 被 manifest 与已入库 provenance 钉着，重造代价大）。
2. **不变量用例**：**`bone_keys` 非空 ⇒ `camera_keys` 必须为空**（反之亦然）；由生成器的显式声明驱动，不靠文件名约定；既有 7 份登记为**已知违规**并列出名字。
3. 若要保留相机段覆盖，做成**camera-only** 的 VMD（那才是合法用法）。

**仍然未解决、但不阻塞本里程碑的一条**（票 24 改为**延后**）：我们的相机插值块与真实 MMD 相机动作**不一致**：

```
MMD 自产相机动作（5 键，全部默认插值）：每条曲线的 4 字节 = 14 6b 14 6b   (20, 107, 20, 107)
我们写：                           每条曲线的 4 字节 = 14 14 6b 6b   (20, 20, 107, 107)
```
两种读法未能区分：① **布局不同**（我们的 `(x1,y1,x2,y2)` vs MMD 的实际字节序）；② **默认曲线不同**（MMD 的相机默认是缓入缓出，我们是线性）。
**定案实验（1 分钟，留待相机导出成为功能时再做）**：在 MMD 的**相机**插值面板里把某一条曲线（例如 X）调成一个**极端不对称**的形状、其余保持默认、保存相机动作交回来 ⇒ 从"哪 4 个字节变了"同时读出**6 条曲线的顺序**与**组内字节序**。
本里程碑**不导出相机动作**（§11：票面无相机轨），所以这条**不阻塞**；但它是产品级兼容性，必须记账，不许当成已验证。

#### 21.5.1 相机字节序的证据链（2026-09-28 更正：不要用"两份相机动作的 diff"）

**用户更正**：`cam-authored.vmd`（5 键，帧 0,15,7,26,30）与 `cam-authored-2.vmd`（2 键，帧 0,20）**不是同一套相机动作**（不同场景导出）⇒ 我先前"按键位对齐比较两份"的做法**无意义**，已作废该论证。

**结论不变，但证据链换成下面两条**：

1. **组内字节序 = `(x1, x2, y1, y2)`**，依据：
   - **mmd_tools 两条独立代码路径**（本机安装）：导出侧 `core/vmd/exporter.py::__exportCameraAnimation` 打成 `[x1, x2, y1, y2]`（`ix[0][0], ix[1][0], ix[0][1], ix[1][1]`）；导入侧 `core/vmd/importer.py:716` 解包为 `interp[i:i+4:2] + interp[i+1:i+4:2]`（取字节 0,2,1,3）。
   - **MMD 自己的默认块 + 「默认是线性补偿」**（用户陈述）：`cam-authored.vmd` **5 个键的 6 组全是 `14 6b 14 6b`**；线性要求 x1 == y1 且 x2 == y2（mmd_tools 判定线性的条件，其规范值就是 `[20,20,107,107]`）。把 `(20,107,20,107)` 解成 x1=y1=20、x2=y2=107 的**只有** `(x1,x2,y1,y2)`；另一种读法会得到 P1=(20,107)、P2=(20,107) 的 S 形，与「默认是线性」矛盾。
2. **组序 = X, Y, Z, 旋转, 距离, FOV**，依据：**`cam-authored-2.vmd` 那一个键内部**的观察 —— 用户只动了 X，该键里只有**第 0 组**非默认（`00 7f 7f 00`），其余 5 组都是默认。这是**键内**比较，与"两份不是同一套动作"无关 ⇒ 有效。

**必须记账的限制**：`00 7f 7f 00` **交换中间两字节后是同一字节串（回文）** ⇒ 它对组内字节序**没有判别力**，不许拿它当字节序的证据。

**仍未由 MMD 直接验证的部分**（可选补采，1 分钟，**不阻塞**）：若要"由 MMD 自己"而不仅是由 mmd_tools 钉住字节序，需在**同一场景**里把某条曲线调成**非对称**（两组控制点取值不同、字节串非回文）后导出，再看哪 4 个字节变。本里程碑不导出相机动作 ⇒ 记为**未验证**，不做也行。

