
# 票 07 前置侦察：Alembic（ABC）导出可行性实测报告

- 侦察时间：2026-09-28（MSVC 19.51 / cmake 4.3.1-msvc1 / ninja / Blender 5.2.1 LTS）
- 工作目录：`D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\abc-recon\`（全部产物都在这里；**未触碰任何 tracked 文件**，`.dsh` 命中 `.gitignore:1`，已用 `git check-ignore -v` 验证）
- 一句话结论：**官方 Alembic SDK 在本机工具链下可构建出静态库（29 s / 104 TU），写出的 ABC 能被 Blender 5.2.1 无头导入且逐帧顶点位置与预期吻合到 float32 精度（最大绝对误差 ~5e-7）；许可证是 BSD-3-Clause（不是 MPL-2.0），可直接进 MIT 发布物；推荐用官方 SDK，不自研书写器。**

（以下命令均为本机实测原样；日志摘录里的 `D:\...` 是为控制篇幅做的省略。）

---

## 0. 产物清单（全部可复现）

`table`
| 路径 | 说明 |
| --- | --- |
| `D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\abc-recon\alembic\` | Alembic 源码 clone（1.8.12 / master HEAD） |
| `...\abc-recon\imath\` | Imath v3.2.1（唯一外部依赖） |
| `...\abc-recon\build-imath.bat` / `build-alembic.bat` | 配置+构建+安装脚本（vcvars64 + cmake + ninja） |
| `...\abc-recon\build-writer.bat` | 用 cl.exe 编译并运行最小 ABC 书写器 |
| `...\abc-recon\src\abc_write_min.cpp` | 最小书写器：OXform 逐帧平移 + OPolyMesh（25 顶点/16 四边形/5 采样） |
| `...\abc-recon\src\blender_check.py` | Blender 无头导入 + 逐帧顶点比对 |
| `...\abc-recon\run-blender.bat` / `run-faceset.bat` | 两次验收（无 faceset / 有 faceset） |
| `...\abc-recon\dist\` | 安装结果：include（Alembic+Imath 头，1.8 MB）、lib（38 MB） |
| `...\abc-recon\out\` | min.abc(4,119 B)、min_fs.abc(4,646 B)、expected*.json、blender_report*.json |
| `...\abc-recon\build-*.log` | 各步骤原始日志 |
`/table`

---

## 1. 官方 SDK：tag/commit、许可证、依赖与开关、源码规模

### 1.1 版本

`bash`
cd /d/Koracan/source/cpp/mikumikudream/.dsh/vendor/abc-recon
git clone https://github.com/alembic/alembic.git alembic
cd alembic && git log -1 --format='%H %ci %d' && git describe --tags
git tag --sort=-creatordate | head -4
for t in 1.8.12 1.8.11 1.8.10; do echo "TAG=$t COMMIT=$(git rev-list -n1 $t) DATE=$(git log -1 --format=%ci $t)"; done
`/bash`

日志摘录：

`text`
2d54c7c2c3ba4dd9f30215c9663f0ea1aa8fd2a5 2026-09-16 20:26:54 -0700  (HEAD -> master, origin/master, origin/HEAD)
1.8.12-2-g2d54c7c
1.8.12 / 1.8.11 / 1.8.10 / 1.8.9
TAG=1.8.12 COMMIT=6f59e4d0c9012c67e242da510b31d96504db8e01 DATE=2026-07-01 18:34:38 -0700
TAG=1.8.11 COMMIT=015287ec3ddce773073c835035541c425b8d34fd DATE=2026-03-20 16:20:16 -0700
TAG=1.8.10 COMMIT=c254caf2705ebf5271408dd37a091aa379258a38 DATE=2025-11-17 14:07:53 -0800
`/text`

- **最新稳定 tag = 1.8.12，commit 6f59e4d0c9012c67e242da510b31d96504db8e01（2026-07-01）**；CMakeLists.txt 里 `PROJECT(Alembic VERSION 1.8.12)`。
- master HEAD = 2d54c7c2c3ba4dd9f30215c9663f0ea1aa8fd2a5（2026-09-16，1.8.12-2-g2d54c7c）。本次实测用的就是 master（比 1.8.12 多 2 个提交）；落地时建议 pin 到 1.8.12。

### 1.2 许可证 = BSD-3-Clause（**不是** MPL-2.0）

`bash`
head -8 alembic/LICENSE.txt                  # 1.8.10+ 带 SPDX 行
git show 1.8.8:LICENSE.txt | sed -n '1,14p'   # 1.8.8 无 SPDX 行，正文同为 BSD-3
git show b7a7f142:LICENSE.txt | head -8       # 2009 首个公开版已是 BSD-3
git log --oneline --follow -- LICENSE.txt | head -3
grep -rli "mozilla public" alembic/ | head    # -> 无输出
`/bash`

日志摘录：

`text`
SPDX-License-Identifier: BSD 3-Clause

TM & (c) 2009-2015 Lucasfilm Entertainment Company Ltd. or Lucasfilm Ltd.
All rights reserved.
...
Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:
* Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice, ... in the documentation and/or other materials provided with the distribution.
* Neither the name of Industrial Light & Magic nor the names of its contributors may be used to endorse ...
(grep -rli "mozilla public" alembic/  => 无输出)
`/text`

- **结论：Alembic 自 2009 首个公开版到 1.8.12 全程都是 3-clause BSD**；SPDX 行是 1.8.10 才补上的（commit 8d9f6cdd，2025-11-13）。
- "MPL-2.0" 在本仓库找不到任何依据（无 MPL 文本/头/SPDX 标识）。
- THIRD-PARTY.txt：ALEMBIC ATTACHMENT A（ILM 免责声明）＋ 一段 Boost 声明，但文件自己写明"仓库里其实没有 Boost 代码，保留是历史原因"。

### 1.3 依赖与真实开关名：Imath 是硬依赖（且**没有**开关）；HDF5/Arnold/PrMan/Maya/Python 全可关

`bash`
grep -n -i -E 'option\(|HDF5|USE_IMATH|BUILD_LIBS|WITH_TESTS' alembic/CMakeLists.txt
grep -rn 'ALEMBIC_USE_IMATH' alembic/ | head          # -> 空：该开关不存在
sed -n '195,230p' alembic/CMakeLists.txt             # Imath 段
grep -n 'Imath' alembic/lib/Alembic/CMakeLists.txt
`/bash`

日志摘录（真实开关名与默认值）：

`text`
57: OPTION(USE_ARNOLD "Include Arnold stuff" OFF)
58: OPTION(USE_BINARIES "Include binaries" ON)
59: OPTION(USE_EXAMPLES "Include examples" OFF)
60: OPTION(USE_HDF5 "Include HDF5 stuff" OFF)
61: OPTION(USE_MAYA ...) 62: OPTION(USE_PRMAN ...) 63: OPTION(USE_PYALEMBIC ...) 64: OPTION(USE_STATIC_BOOST ...)
66: OPTION(USE_TESTS "Include Alembic tests" ON)
67: OPTION(ALEMBIC_BUILD_LIBS "Build library, if off use external alembic libs" ON)
68: OPTION(ALEMBIC_SHARED_LIBS "Build shared libraries" ON)
CMAKE_MINIMUM_REQUIRED(VERSION 3.29)
207: # Imath, first look to see if we are bulding it with the source
208: IF (TARGET Imath::Imath)
211:     FIND_PACKAGE(Imath)
lib/Alembic/CMakeLists.txt:73:     Imath::Imath        # LINK_PUBLIC
(grep -rn "ALEMBIC_USE_IMATH" alembic/  => 无输出)
`/text`

- **Imath 关不掉**：公共头直接 include Imath，并且 LINK_PUBLIC Imath::Imath。任务清单里的 `-DALEMBIC_USE_IMATH` **不存在**（全仓库 grep 零命中）。
- **HDF5 默认就 OFF**：只有 `-DUSE_HDF5=ON` 才会 `FIND_PACKAGE(ZLIB REQUIRED)` 并编译 AbcCoreHDF5；Ogawa 是内建后端，不需要额外库。
- `ALEMBIC_BUILD_LIBS` 默认 ON（=自己编 lib），默认值可用；`USE_TESTS`/`USE_BINARIES` 默认 ON，要显式关掉省时间。
- 实测链接面：书写器只需 `Alembic.lib` + `Imath-3_2.lib`，**不需要 zlib / boost / HDF5 / Python**（见 §2.2 命令行，链接一次通过）。
- 依赖自身：Imath v3.2.1，BSD-3-Clause（Copyright Contributors to the OpenEXR Project），本次构建只用到 Threads。

### 1.4 源码规模

`bash`
cd alembic && git ls-files | wc -l
git ls-files | sed 's/.*\.//' | sort | uniq -c | sort -rn | head -4
for d in Util AbcCoreAbstract AbcCoreOgawa Abc AbcGeom Ogawa AbcCoreFactory AbcCoreLayer AbcCollection AbcMaterial; do   echo "$d $(cat lib/Alembic/$d/*.cpp lib/Alembic/$d/*.h 2>/dev/null | wc -l)"; done
cat lib/Alembic/*/*.cpp lib/Alembic/*/*.h | wc -l ; du -sh alembic
`/bash`

`text`
802 个 tracked 文件（326 .cpp / 253 .h / 73 .py / 46 .abc 测试数据 / 53 .txt）
Util 3019 | AbcCoreAbstract 5593 | AbcCoreOgawa 8496 | Abc 9384 | AbcGeom 18029 | Ogawa 2785
AbcCoreFactory 394 | AbcCoreLayer 1578 | AbcCollection 605 | AbcMaterial 2845
lib/Alembic/*/*.cpp+*.h = 63,701 行（不含各 Tests 子目录；含 Tests 为 89,402 行）；工作树 25 MB
`/text`

---

## 2. 实测：本机工具链构建静态库（只要 Ogawa + PolyMesh/Xform）

### 2.1 先静态编译安装 Imath（唯一前置依赖）

`bat`
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
set "CMAKE=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe"
set "PATH=C:\Program Files\Microsoft Visual Studio\18\Community\Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja;%PATH%"
set ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\abc-recon
"%CMAKE%" -S "%ROOT%\imath" -B "%ROOT%\build-imath" -G Ninja -DCMAKE_BUILD_TYPE=Release ^
  -DCMAKE_INSTALL_PREFIX="%ROOT%\dist" -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF ^
  -DIMATH_INSTALL=ON -DPYTHON=OFF -DPYBIND11=OFF
"%CMAKE%" --build "%ROOT%\build-imath" --parallel
"%CMAKE%" --install "%ROOT%\build-imath"
`/bat`

`text`
C:\Program Files\...\Tools\MSVC\14.51.36231\bin\Hostx64\x64\cl.exe
cmake version 4.3.1-msvc1
-- The C compiler identification is MSVC 19.51.36248.0
-- Configure Imath 3.2.1, library API version: 30.3.2.1
-- clang-format not found.
-- Configuring done (5.4s) ; -- Installing: ...\dist\include\Imath\ImathVec.h ; DONE_IMATH
(ninja: 6 edges, wall 1.8 s)
`/text`

### 2.2 Alembic 静态库 —— **成功**

确切 configure 命令（build-alembic.bat 原文）：

`bat`
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars64.bat" >nul
set "CMAKE=C:\...\CMake\CMake\bin\cmake.exe"
set "PATH=C:\...\CMake\Ninja;%PATH%"
set ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\abc-recon
"%CMAKE%" -S "%ROOT%\alembic" -B "%ROOT%\build-alembic" -G Ninja ^
 -DCMAKE_BUILD_TYPE=Release ^
 -DCMAKE_CXX_STANDARD=17 ^
 -DCMAKE_INSTALL_PREFIX="%ROOT%\dist" ^
 -DALEMBIC_SHARED_LIBS=OFF ^
 -DALEMBIC_BUILD_LIBS=ON ^
 -DUSE_TESTS=OFF -DUSE_BINARIES=OFF -DUSE_EXAMPLES=OFF -DUSE_HDF5=OFF ^
 -DUSE_ARNOLD=OFF -DUSE_MAYA=OFF -DUSE_PRMAN=OFF -DUSE_PYALEMBIC=OFF ^
 -DImath_DIR="%ROOT%\dist\lib\cmake\Imath"
"%CMAKE%" --build "%ROOT%\build-alembic" --parallel
"%CMAKE%" --install "%ROOT%\build-alembic"
`/bat`

结果日志摘录：

`text`
-- Found Threads: TRUE
   * Alembic Configuration              ===
   * USE_ARNOLD                         OFF
   * USE_BINARIES                       OFF
   * USE_EXAMPLES                       OFF
   * USE_HDF5                           OFF
   * USE_MAYA / USE_PRMAN / USE_PYALEMBIC   OFF
   * USE_TESTS                          OFF
   * ALEMBIC_SHARED_LIBS                OFF
   * ALEMBIC_DEBUG_WARNINGS_AS_ERRORS   ON
   * DOCS_PATH                          OFF
[8/104] Building CXX object lib\Alembic\CMakeFiles\Alembic.dir\AbcCoreAbstract\Foundation.cpp.obj
[104/104] Linking CXX static library lib\Alembic\Alembic.lib
-- Installing: ...\dist\lib\Alembic.lib
-- Installing: ...\dist\include\Alembic\AbcGeom\...
DONE_ALEMBIC
`/text`

构建成本（ninja 的 .ninja_log 实测）：

| 目标 | 边数 | 墙钟 | CPU 累计 |
| --- | --- | --- | --- |
| Imath 3.2.1 静态 | 6 | 1.8 s | 3.9 s |
| Alembic 1.8.12 静态（104 TU） | 104 | **29.3 s** | 439 s ≈ 7.3 CPU-min |

产物（含体积）：

`text`
dist\lib\Alembic.lib          39,295,006 B   Release /MD, C++17；1.8.10+ 已把 Abc/AbcGeom/AbcCoreOgawa/Ogawa 合并为单库
dist\lib\Imath-3_2.lib           495,232 B
dist\include\Alembic\... + dist\include\Imath\...   （头文件共 1.8 MB）
dist\ 总计 40 MB
`/text`

**票 07 接入用的确切路径**：

- include：`D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\abc-recon\dist\include`（`#include <Alembic/AbcGeom/All.h>`、`#include <Alembic/AbcCoreOgawa/ReadWrite.h>`、`#include <Imath/ImathVec.h>`）
- lib：\...\dist\lib\Alembic.lib\、\...\dist\lib\Imath-3_2.lib\
- cmake 包：\...\dist\lib\cmake\Alembic\AlembicConfig.cmake\、\...\dist\lib\cmake\Imath\ImathConfig.cmake\（可 find_package(CONFIG)）

**最小失败面**（构建本身没失败，但踩到 4 个硬拦路的点）：

1. `AbcCoreAbstract::TimeSamplingType` 的签名是 `(uint32_t numSamplesPerCycle, chrono_t timePerCycle)`；参数顺序写反**不报错**，只在运行期抛 `Invalid Time Sampling Type, time per cycle: 5 samples per cycle: 0`。
2. 采样时间必须落在**一个 cycle 内**：5 帧@24fps 要写 `TimeSamplingType(5, 5.0/24.0)`（timePerCycle = 整个周期长度），采样时间向量长度必须等于 numSamplesPerCycle；否则抛 `Cyclic samples provided are greater than the time per cycle. Expected: 0.0416667 Found: 0.166667` 或 `Incorrect number of time samples specified, expected 1, got: 5`。
3. `WriteArchive` 必须写全限定名 `Alembic::AbcCoreOgawa::WriteArchive()`（`#include <Alembic/AbcCoreOgawa/ReadWrite.h>` 即可；All.h 也会带入）。
4. 异常一旦逃出 main，MSVC 下 stdout 缓冲会丢，日志看起来"什么都没发生"；书写器里要 catch 并打印。另：同一 exe 路径刚被 bat 覆盖时不要在 MSYS bash 里直接跑（会拿到 exit 127），统一 `cmd //c xxx.bat`。
5. 真正的唯一外部依赖是 Imath：不想编 Imath 的话失败面是 `FIND_PACKAGE(Imath)` 找不到 → `Imath::Imath` 目标缺失 → lib/Alembic/CMakeLists.txt 的 TARGET_LINK_LIBRARIES 报错。要补的是"多编一个 Imath 静态库"，不是改 Alembic 开关（没有可用开关）。

---

## 3. 实测：写最小 ABC → Blender 5.2.1 无头导入比对（票 07 验收路径预演）

### 3.1 书写器

src\abc_write_min.cpp：`AbcCoreOgawa::WriteArchive` + 根 `OXform("root")`（逐帧平移）+ 子 `OPolyMesh("mesh")`（5x5=25 顶点、16 个四边形、5 个采样@24fps、逐帧正弦起伏）；可选创建 `faceset "partA"`（前 8 个面）。内部坐标按"MMD 左手 Y-up"给定，落盘前做 `abc = (x, y, -z)`（见 §6）。

编译 + 运行（build-writer.bat）：

`bat`
cl /nologo /std:c++17 /EHsc /MD /O2 /W3 /I "%ROOT%\dist\include" "%ROOT%\src\abc_write_min.cpp" ^
   /Fe:abc_write_min.exe /link "%ROOT%\dist\lib\Alembic.lib" "%ROOT%\dist\lib\Imath-3_2.lib"
abc_write_min.exe "%ROOT%\out\min.abc" "%ROOT%\out\expected.json"
`/bat`

`text`
STEP 3 archive open
STEP 4 timesampling idx=1 nts=2
STEP 5 objects
STEP 6 frame 0 set ... STEP 6 frame 4 set
STEP 7 frames done ; STEP 8 json written
wrote ...\out\min.abc and ...\out\expected.json (5 samples, 25 verts, 16 faces)
`/text`

产物：out\min.abc = 4,119 B；含 faceset 的 out\min_fs.abc = 4,646 B。

### 3.2 Blender 无头导入

`bat`
set BL=D:\Koracan\Blender\Blender\blender-5.2.1-windows-x64\blender.exe
"%BL%" -b --factory-startup --python-exit-code 3 --python "%ROOT%\src\blender_check.py" -- ^
   "%ROOT%\out\min.abc" "%ROOT%\out\expected.json" "%ROOT%\out\blender_report.json"
`/bat`

`text`
Blender 5.2.1 LTS (hash 9e2066aef7ef built 2026-08-25 02:38:20)
Alembic import D:\...\out\min.abc took 0.61 ms
Alembic import took 0.66 ms
BLENDER_EXIT=0
`/text`

导入结果（out\blender_report.json；脚本用 depsgraph + evaluated_get 逐帧取世界坐标）：

`text`
operator_result      ['FINISHED']
frame_range          [0, 4]      fps 24      frame_current 0
mesh object          'root' (type MESH, parent None)    <- Xform 与 mesh 合并成一个对象
n_verts_data 25      n_polys_data 16     poly_vertex_counts [4]   (四边形)
modifiers            [['MeshSequenceCache','MESH_SEQUENCE_CACHE']]  <- 逐帧采样靠它驱动
materials            []               (无 faceset 变体)
per_frame:
  frame 0  nverts 25  match_sample 0  max_abs_diff 4.98e-07  objT [0.00, 0.00, 0.00]  v0 [-0.2, -0.2, 0.0]
  frame 1  nverts 25  match_sample 1  max_abs_diff 4.88e-07  objT [0.02, 0.03, 0.01]  v0 [-0.18, -0.17, 0.105106]
  frame 2  nverts 25  match_sample 2  max_abs_diff 4.94e-07  objT [0.04, 0.06, 0.02]
  frame 3  nverts 25  match_sample 3  max_abs_diff 4.75e-07  objT [0.06, 0.09, 0.03]
  frame 4  nverts 25  match_sample 4  max_abs_diff 4.90e-07  objT [0.08, 0.12, 0.04]
`/text`

**结论（硬证据）**：

- 采样数 5、逐帧 25 顶点、16 个四边形，全部原样读回；**5/5 帧自动匹配到对应采样，最大绝对误差 ~5e-7**（float32 量级，即逐位对上）。
- Xform 逐帧平移也读进 Blender 对象矩阵：写入 (0.02f, 0.01f, -0.03f) → Blender 读出 (0.02f, 0.03f, 0.01f)，与 §6 公式一致。
- 时间到帧：采样时间 0, 1/24 … 4/24 且场景 24fps → Blender frame_start..end = [0, 4]（**5.2 从 0 开始，不是 1**），fps=24 与文件一致。
  > **更正（2026-09-28，票 07 实测，tech lead 记录）**：上面那句「fps=24 与文件一致」是**巧合**。
  > **ABC 文件里根本没有 fps 字段** —— Blender 的时间→帧换算用的是**当前场景的 fps**。
  > 实测：同样 5 个 1/30s 的采样，在默认 24fps 的场景里只覆盖到帧 **[0,3]**；把 `scene.render.fps` 设成 30 才得到 **[0,4]**。
  > 后果：消费方**必须**自己把场景 fps 设成 manifest 里记录的 30，否则整条时间轴会被换算错（票 08/09 与任何外部消费方都适用）。
- 票 07 的验收脚本可以照抄这条路径：`blender -b --python-exit-code N --python check.py -- file.abc expected.json report.json` + 逐帧 evaluated_get 比对；blender_check.py 里的 match_sample 自动帧对齐能区分"帧偏一帧"和"顶点错位"。

---

## 4. 许可与分发（对照 ADR-0005「MIT 发布 + 分发二进制」）

事实：

- Alembic = **BSD-3-Clause**（LICENSE.txt；SPDX 行 1.8.10+；正文自 2009 未变），附加 THIRD-PARTY.txt 的 "ALEMBIC ATTACHMENT A" 免责声明与一段"实际无 Boost 代码"的 Boost 声明。
- Imath = **BSD-3-Clause**（LICENSE.md，OpenEXR Project）。
- 全链路无 copyleft（无 MPL/LGPL）。Blender 只作为**被调用的外部工具**，GPL-2.0-or-later 的 Blender 不链接进产物，也不由我们分发，无传染问题。

结论：

1. **完全可接受，零风险**：BSD-3 允许静态链接进闭源/MIT 产物，只要求"二进制分发时随文档/材料复制版权声明、条款与免责声明"。做法：把 alembic\LICENSE.txt（含 Attachment A 段落）+ imath\LICENSE.md 原文与版权行放进 THIRD_PARTY_NOTICES 即可，**不需要**开源我们的源码、也不需要提供可重链接目标文件。
2. 条款 3（不得用 ILM/Sony 名号背书）：NOTICES 里不要声称背书即可。
3. **"MPL-2.0"这个前提本身是错的**，所以"文件级 copyleft 对动态/静态链接的边界"对 Alembic 不适用。若假设某候选库真是 MPL-2.0：MPL 是文件级 copyleft，静态链接进 MIT 二进制需按 §3.2/§3.3 提供被覆盖文件的源码并允许替换/重链接，会与"仅 MIT 发布"冲突 —— 但这不是 Alembic 的情况；对其它候选库请单独核 SPDX，不要把这条当通用结论。
4. 工程建议：vendoring 时记录 pin（alembic 1.8.12 @ 6f59e4d；Imath v3.2.1 @ fbcfb98）+ 两份许可证文件哈希进 NOTICES，并把本目录的 build-imath.bat / build-alembic.bat 一并存档以便重编。

---

## 5. 替代路线评估：自研 ABC/Ogawa 子集书写器？

成本量化（来自 §1.4 的真实代码量）：仅"Ogawa 容器 + 属性/元数据层"就由现成代码承担 Ogawa 2,785 行 + AbcCoreOgawa 8,496 行 = **11.3k 行**（还没算 Abc 9.4k / AbcGeom 18k / AbcCoreAbstract 5.6k）。

自研要自己实现的：

- Ogawa 容器：stream header（magic/version）、连续数据流 append + 索引、采样索引表、压缩路径；
- .abc 元数据层：`+Alembic`/`+Alembic/Abc` 层级与 capsule、`meta` 里的 schema/schemaObjTitle、abcversion 等 —— **名字/层级错一个字符，官方 reader 就找不到 schema，Blender 静默变成空对象**；
- AbcGeom 子集：Xform（translate/rotate/scale 或 matrix 属性序列）+ PolyMesh（P、faceIndices、faceCounts，可选 N/uv/faceset）+ TimeSampling（cyclic/acyclic 的索引与采样时间编码）。

LOC 与风险：最小可用子集约 **1,500–3,000 行新代码**，风险集中在"写错不报错、只在别人那里读不出来"的元数据字符串与 capsule 层级上；没有官方 writer 做对拍，Blender 的失败模式是"空对象"这种零诊断输出。后续还要覆盖 cyclic/acyclic、非均匀帧率、faceset、UV/法线，维护面积会持续增长。

**"更轻的宽松许可 ABC 写出库"调研结论：不存在。** 能写 ABC 的实现只有官方 alembic（BSD-3）；pyalembic、OpenUSD 的 Alembic 插件、Houdini/Maya/Arnold 插件、AbcCoreOgawa 本身都直接链官方库。没有 BSD/MIT 的第三方轻量写出器。

推荐（明确）：**用官方 SDK（§2 的静态库）**。

- 成本：29 s 构建（7.3 CPU-min）、40 MB 开发树、一个 BSD-3 静态库进 vendor。
- 收益：Ogawa/AbcGeom 正确性由官方代码与测试背书；后续要 UV/法线/更多 schema/更高版本兼容时零成本扩展。
- 备选（若将来发现 ABC 与"固定拓扑 + 变 P"的模型太别扭）：USD（Apache-2.0，Blender 可导入）或 glTF（生态宽松、Blender import 成熟）。但票 07 明确要求 ABC，换格式属于**与验收标准冲突**的决定，必须显式改票/走 ADR，不能由实现者私改。
- **不推荐自研书写器**：唯一看似省事的理由（避免一个 39 MB 静态库）已被实测否定（构建 30 s、BSD-3、NOTICES 只需一行文本），而风险恰好落在最难诊断的地方。

---

## 6. Blender 侧接受度：faceset / 逐帧采样 / 坐标系

### 6.1 坐标系（源码 + 实测双证）

Blender 5.2.1 源码（raw.githubusercontent.com/blender/blender/v5.2.1/...）：

- source/blender/io/alembic/intern/abc_axis_conversion.h：

`cpp`
BLI_INLINE void copy_zup_from_yup(float zup[3], const float yup[3])   // 导入：顶点/法线/平移
{ const float old_yup1 = yup[1]; zup[0] = yup[0]; zup[1] = -yup[2]; zup[2] = old_yup1; }
BLI_INLINE void copy_yup_from_zup(float yup[3], const float zup[3])   // 导出：相反方向
{ const float old_zup1 = zup[1]; yup[0] = zup[0]; yup[1] = zup[2]; yup[2] = -old_zup1; }
`/cpp`

- abc_reader_mesh.cc:158,187（顶点）、195,343,363（法线）都走 copy_zup_from_yup；
- abc_reader_object.cc:349：Xform 矩阵走 `copy_m44_axis_swap(r_mat, r_mat, ABC_ZUP_FROM_YUP)`；abc_axis_conversion.cc 里平移用同一套 copy_zup_from_yup，**scale 只做 y/z 互换不取负**，旋转用 ROT_MODE_XZY 欧拉重排（源码自带 TODO：忽略 shear/非均匀缩放 → 别在 ABC 里放复杂父级矩阵，把旋转烘焙进顶点或限制为轴对齐旋转更稳）；
- abc_axis_conversion.h 顶部注释：这些变换是硬编码的，因为"Alembic is almost exclusively used in Y-up software" → **ABC 约定 Y-up，Blender 导入端没有 UI 开关**。

导出侧要做的具体变换（实测验证）：

`cpp`
// 内部 MMD 左手 Y-up（+X 右、+Y 上、+Z 朝屏幕里） -> ABC（右手 Y-up，+Z 朝观察者）
inline Abc::V3f mmd_to_abc(float x, float y, float z) { return Abc::V3f(x, y, -z); }
// Xform 平移同规则：xs.setTranslation(Abc::V3d(tx, ty, -tz));
// 读回 ABC -> 内部：
inline void abc_to_mmd(const Imath::V3f& a, float* out) { out[0] = a.x; out[1] = a.y; out[2] = -a.z; }
`/cpp`

为什么是 -z：Blender = copy_zup_from_yup(abc) = (abc.x, -abc.z, abc.y)；取 abc = (x, y, -z) 得 **Blender = (x_mmd, z_mmd, y_mmd)**：

| MMD 内部轴 | Blender 显示轴 | 视觉含义 |
| --- | --- | --- |
| +X（右） | +X | 右 |
| +Y（上） | +Z | 上 |
| +Z（朝屏幕里） | +Y | 朝屏幕里（远离观察者） |

即"MMD 里看到的样子"在 Blender 前视图里同向不镜像；因为 MMD 是左手系而 ABC 是右手系，**必须镜像一个轴**（这里取 z → -z），这正是 ADR-0008"只在导出侧转换"要落的那一处。反例：照抄 abc=(x,y,z) 时 Blender 得到 (x,-z,y)，模型会前后翻转（朝观察者）。

实测核对数字：out\expected.json 的期望值就是用 (abc.x, -abc.z, abc.y) + xform 预先算的，Blender 读回后逐帧逐顶点最大绝对误差 ~5e-7（见 §3.2）→ 变换公式与 Blender 实现完全一致。

### 6.2 逐帧采样

- 时间→帧用**场景 fps**换算；set_frame_range=True 时 Blender 把场景帧区间设为文件时间范围（实测 5 采样 → [0,4]）。
- 网格以 MeshSequenceCache modifier 挂在对象上逐帧取值（实测 modifiers=[['MeshSequenceCache','MESH_SEQUENCE_CACHE']]），所以"逐帧蒙皮顶点"天然契合：**固定拓扑 + 变 P**。
- 拓扑可变（reader 有 for_topology_check 路径），但固定拓扑性能/稳定性最好；票 07 本就是固定拓扑。
- cyclic 采样（TimeSamplingType(N, N/fps)）实测通过；acyclic/非均匀帧率未测。

### 6.3 faceset 的期望

源码 abc_reader_mesh.cc：

`cpp`
915: void AbcMeshReader::assign_facesets_to_material_indices(...)
922:   if (face_sets.empty()) { return; }                       // 没有 faceset 就直接返回，什么都不做
928:   for (const std::string &grp_name : face_sets) { r_mat_map[grp_name] = ++current_mat; ...
944:     const Int32ArraySamplePtr group_faces = face_sample.getFaces();
955:     material_indices[pos] = assigned_mat - 1;
960: void AbcMeshReader::readFaceSetsSample(...) { ...; utils::assign_materials(bmain, m_object, mat_map); }
`/cpp`

- **faceset 不是必需**：无 faceset 时直接 return；实测无 faceset 的 min.abc 导入后 materials = []，25 顶点/16 面正常（poly_vertex_counts=[4]）。
- **有 faceset 时被当作材质槽**：实测带 faceset "partA"（前 8 面）的 min_fs.abc → Blender materials = ['partA']；面索引写进 material_index（每个 faceset 一个槽，第 1 个 faceset 落槽 0，与默认值相同 → 单 faceset 时 material_index 全 0 属正常）。在 Alembic 命名空间层面，IFaceSet 还被 alembic_capi.cc:379 IFaceSet::matches 识别为独立对象类型。
- 对票 07 的实操建议：蒙皮顶点导出**不要依赖 faceset**（它只影响材质分配）；将来若要按材质分组，再补 faceset，并把"faceset → 0 基材质槽"写进导入侧文档。

---

## 7. 残留风险 / 没有硬证据的点

1. **面绕向与法线方向未实测**：本侦察只比对顶点位置，且测试网格是平面栅格（法线方向无判别力）。由于 MMD→ABC 必须镜像一个轴（det = -1），建议票 07 用非对称闭合体（立方体/球）核验 Blender 里 polygon.normal 是否朝外，必要时同时反转面绕向 —— 需要 ADR-0008 的补充决策。
2. **带旋转的 Xform 未实测**（源码显示 XZY 欧拉重排 + 忽略 shear）；建议把旋转烘焙进顶点，或只允许绕 Y（内部）轴的旋转。
3. **acyclic / 非均匀帧率**未实测（只验证了 cyclic 均匀采样）。
4. **UV / 顶点法线 / 蒙皮权重**未做：ABC 没有标准"蒙皮权重"schema；若票 07 只要"每帧变形后的顶点位置"则本路径已足够，若还要权重本身需另议（通常塞 arbGeomParams，Blender 不读）。
5. 未测 HDF5 后端（USE_HDF5=ON 需 zlib）与 DLL 形态 —— 票 07 只需静态 + Ogawa。

---

## 8. 给票 07 的一句话实现建议

用官方 SDK（Alembic 1.8.12 + Imath 3.2.1，BSD-3-Clause，静态，仅 Ogawa），按 §2.2 的 configure 命令产出静态库；导出侧只做一处坐标变换 abc = (x, y, -z)（Xform 平移同规则），用 OPolyMesh + TimeSamplingType(N, N/fps) 写固定拓扑的逐帧 P；验收用 §3.2 的无头 Blender 脚本比对逐帧顶点（预期误差 <1e-6）。许可证只需把两份 BSD-3 文本放进 THIRD_PARTY_NOTICES。