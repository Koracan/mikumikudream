# B 全目标在 clang-cl 下的失败清单

缓存关掉、编译器换成 clang-cl 之后，把仓库的全部目标各编一遍。结论是一句话：两条编译边编不过，都在
vendored Bullet 2.76；把这两处按各自的修法处理之后，其余全部边（含 30 条链接）0 失败，全部产物在盘上。
一处是 flag 能修，一处要改源码（有语义零变化的写法），没有一处配置问题，也没有任何一处需要改变行为才能过。

基线 `34e51788`，工作树 `.dsh/wt/t02`（分支 `clang-02-sweep`）。

## 起构建的条件

工具与路径照 `.dsh/lab/clang-novcvars-real/configureE.log` 抄，不跑 vcvars：

- PATH 只有这几段：`C:\Windows\System32`、`C:\Windows`、clang 23.1.4 的 `Library\bin`、VS 18 自带
  cmake 的 `CMake\bin` 与 `Ninja`、python 3.14.7 及其 `Scripts`。
- 工具链只给两条环境变量：`VCToolsInstallDir=<VS>\VC\Tools\MSVC\14.51.36231`、
  `LIB=<MSVC>\lib\x64;D:\Windows Kits\10\Lib\10.0.26100.0\ucrt\x64;D:\Windows Kits\10\Lib\10.0.26100.0\um\x64`。
  没有 `INCLUDE`，没有 `VCINSTALLDIR`/`WindowsSdkDir`。
- configure 参数（除 `-B` 与两个开关外逐字相同）：

```
-G Ninja -DCMAKE_MAKE_PROGRAM=<VS>\...\Ninja\ninja.exe -DCMAKE_BUILD_TYPE=Release
-DPython3_ROOT_DIR=<python 3.14.7> -DMMDM_PYTHON_ROOT=<python 3.14.7>
-DMMDM_QT_ROOT=<Qt 根或空> -DMMDM_PORTABLE_BUILD=<OFF|ON>
-DCMAKE_C_COMPILER_LAUNCHER= -DCMAKE_CXX_COMPILER_LAUNCHER=
-DCMAKE_C_COMPILER=clang-cl -DCMAKE_CXX_COMPILER=clang-cl
-DCMAKE_AR=<MSVC>\bin\Hostx64\x64\lib.exe -DCMAKE_LINKER=<MSVC>\bin\Hostx64\x64\link.exe
-DCMAKE_RC_COMPILER=D:/Windows Kits/10/bin/10.0.26100.0/x64/rc.exe
-DCMAKE_MT=D:/Windows Kits/10/bin/10.0.26100.0/x64/mt.exe
```

- 缓存关掉：两个 `*_COMPILER_LAUNCHER` 传空，PATH 上也没有 ccache。
- 每种配置一个新 build 目录，都在这棵树里（`.dsh/lab/clang-sweep/build-*`）；`ninja -k 0 -j 7`，
  `CMAKE_BUILD_PARALLEL_LEVEL=7`。
- 驱动脚本在工作树的 `.dsh/lab/clang-sweep/`（`.dsh` 被 gitignore，不入库）：`sweep.py` 负责配好那份环境再起
  cmake，`parse.py`/`condense.py` 读日志。
- 每个配置要跑两遍才有完整读数。第一遍 `-k 0` 只会撞到第一道墙：`bullet276.lib` 缺，等它的 20 条（无 GUI 是 18 条）
  链接边一条都没跑。第二遍把两个坏 TU 用带修法的副本编出目标文件（`third_party/` 一个字节没动，副本在
  `.dsh/lab/clang-sweep/probe/`），再用一份把那两条边换成空操作的 `probe.ninja`，让这 20 条链接边跑起来。
  第二遍的读数是"除了这两处，还有没有别的失败"。

CMake 给 clang-cl 写的是 depfile 通道（`deps = gcc` + `-clang:-MD -clang:-MT -clang:-MF`），那是票 01 的事；
这一轮它照常工作，不算失败。

## 每种配置的读数

| 配置 | configure | 边数 | 第一遍尝试 / 编过 | 失败边 | 第二遍 | 产物 |
|---|---|---|---|---|---|---|
| 默认（MMDM_QT_AUTO=1 自找） | rc 0，17.8 s | 498 | 477 / 475 | 2 | 22 条边 rc 0 | 30/30 在盘上 |
| MMDM_GUI_OFF=1 | rc 0，28.3 s | 449 | 430 / 428 | 2 | 20 条边 rc 0 | 28/28 在盘上 |
| 便携（MMDM_PORTABLE_BUILD=ON） | rc 0，17.6 s | 498 | 477 / 475 | 2 | 22 条边 rc 0 | 30/30 在盘上 |
| mmdm_gui 单独点名 | rc 0，15.6 s | 450 | 437 / 435 | 2 | 未跑 | 未链接 |

498 条边的构成：465 条编译边、30 条链接边（19 个静态库 + 11 个可执行）、2 条生成命令（i18n 目录拷贝、
cjk 字面量扫描）、1 条 ninja 自己的 glob 复核。450 那条是 `--target mmdm_gui` 的闭包（不含测试可执行）。

- 默认配置：Qt 由 `python tools/verify_qt.py --print-auto-root` 自找，rc 0，打印
  `D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64`；configure 里那句
  `[OK] the Qt check passed` 与 `GUI 开启` 都在。
- 无 GUI：`MMDM_GUI_OFF=1` 在 configure 层就是 `-DMMDM_QT_ROOT=`（空），日志那句是
  `[INFO] 跳过 GUI：未设置 MMDM_QT_ROOT`。目标集合比默认配置少两个：`mmdm_gui`、`window_entries_report`。
- 便携：`-DMMDM_PORTABLE_BUILD=ON`，目标集合与默认配置逐字相同。
- mmdm_gui 点名：新 build 目录，`cmake --build <dir> --target mmdm_gui`。它自己的 43 条编译边全过；链接没到，
  因为 `bullet276.lib` 缺。失败集合与默认配置逐字相同（同一 2 个 TU、同样 22 条 error），见下节。

默认配置的目标与编译边数（便携同形）：

| 目标 | 编译边 | 产物 | 状态 |
|---|---|---|---|
| nanoem | 8 | 静态库 | 在盘上 |
| bullet276 | 115 | 静态库 | 在盘上（第二遍之后） |
| Alembic | 103 | 静态库 | 在盘上 |
| Imath | 5 | 静态库 | 在盘上 |
| mmdm_core | 6 | 静态库 | 在盘上 |
| mmdm_io | 9 | 静态库 | 在盘上 |
| mmdm_physics | 10 | 静态库 | 在盘上 |
| mmdm_render | 5 | 静态库 | 在盘上 |
| mmdm_report | 9 | 静态库 | 在盘上 |
| mmdm_eval | 27 | 静态库 | 在盘上 |
| mmdm_export | 4 | 静态库 | 在盘上 |
| mmdm_fixtures | 17 | 静态库 | 在盘上 |
| mmdm_operators | 1 | 静态库 | 在盘上 |
| mmdm_registration | 1 | 静态库 | 在盘上 |
| mmdm_runtime | 4 | 静态库 | 在盘上 |
| mmdm_session | 45 | 静态库 | 在盘上 |
| mmdm_bake | 2 | 静态库 | 在盘上 |
| mmdm_control | 7 | 静态库 | 在盘上 |
| mmdm_cpu_render | 7 | 静态库 | 在盘上 |
| mmdm | 10 | exe | 在盘上 |
| mmdm_gui | 43 | exe | 在盘上 |
| mmdm_io_selftest | 2 | exe | 在盘上 |
| cjk_literals_test | 2 | exe | 在盘上 |
| motion_edit_invoke_identity_test | 4 | exe | 在盘上 |
| motion_sampler_key_order_test | 1 | exe | 在盘上 |
| operator_answer_carries_data_test | 9 | exe | 在盘上 |
| operators_install_test | 4 | exe | 在盘上 |
| same_frame_beat_test | 1 | exe | 在盘上 |
| session_state_shape_test | 1 | exe | 在盘上 |
| window_entries_report | 3 | exe | 在盘上 |

## 失败清单

两种失败在三份配置里逐字相同，只出现在 `third_party/bullet-2.76` 的两个 TU。

### 1. `third_party/bullet-2.76/src/LinearMath/btSerializer.cpp` — flag 能修

19 条 error，全在 `unsigned char` 的静态初始化列表里（负数常量表达式），行 2、212、214、215、263、264、265。
前 3 条原文：

```
btSerializer.cpp(2,25): error: constant expression evaluates to -79 which cannot be narrowed to type 'unsigned char' [-Wc++11-narrowing]
btSerializer.cpp(212,1): error: constant expression evaluates to -128 which cannot be narrowed to type 'unsigned char' [-Wc++11-narrowing]
btSerializer.cpp(212,33): error: constant expression evaluates to -128 which cannot be narrowed to type 'unsigned char' [-Wc++11-narrowing]
```

最小改法：给 `bullet276` 这一个目标加一条 `/clang:-Wno-c++11-narrowing`。实测同一份命令行加这个 flag 后
该 TU 编过（rc=0，0 error；clang 写法 `-Wno-c++11-narrowing` 与 CMake 侧要用的 `/clang:-` 前缀写法都试过，
两种都 rc=0）。注意它是 error 不是 warning，bullet 目标上已经有的 `/W0` 压不住它；
`/D_CRT_SECURE_NO_WARNINGS` 也无关。

### 2. `third_party/bullet-2.76/src/BulletDynamics/ConstraintSolver/btSequentialImpulseConstraintSolver.cpp` — 要改源码（语义零变化）

3 条 error，就是 3 处，都在 `internalApplyImpulse(linear, angular, -x.m_appliedImpulse)` 的第三个实参上
（行 542、601、617）。前 3 条原文：

```
btSequentialImpulseConstraintSolver.cpp(542,145): error: use of overloaded operator '-' is ambiguous (operand type 'btSimdScalar')
btSequentialImpulseConstraintSolver.cpp(601,154): error: use of overloaded operator '-' is ambiguous (operand type 'btSimdScalar')
btSequentialImpulseConstraintSolver.cpp(617,131): error: use of overloaded operator '-' is ambiguous (operand type 'btSimdScalar')
```

成因：`btSimdScalar` 是 `struct`（`btSolverBody.h`），同时有 `operator __m128()` 与 `operator float()`，
且这个头只定义了二元 `operator+`/`operator*`，没有 `operator-`；于是 `-x` 在内建 `operator-(float)` 与
内建向量 `operator-` 之间二义。这是 error，`-W` 一类抑制不了。

最小改法：把 3 处写成 `-(float)x.m_appliedImpulse`。

语义：零变化。MSVC 实际走的是 `operator-(float)` 那条（把 lane 0 取负、再经 `btSimdScalar(float)`
广播），实测（`cl 14.51`，lanes `{1,2,3,4}`）得到 `{-1,-1,-1,-1}`；`-(float)x` 交出去的正是 lane 0 取负后的
那个 float，逐位相同。反过来，写成逐 lane 取负（`btSimdScalar(0.f) - x` 或 `_mm_sub_ps`）会改行为：
非均匀 lane 时结果不同。

实测：把 3 处换成 `-(float)` 的副本编过（rc=0）。代价是动 vendored 树 ⇒ 要动
`tools/verify_bullet_vendor.py` 那份字节钉，属于票 03 的边界。

### 配置问题

0 处。三份 configure 全 rc 0（Qt 判据过、GUI 开关如声明、vendored Alembic/Imath/nanoem 全找到），
`/utf-8`、`/EHsc`、`-std:c++17`、`/MD`、`/Zc:*` 一条抱怨都没有（三份日志里 unknown argument /
argument unused 均为 0），30 条链接边一条失败都没有（无 LNK 错误）。

## 有没有需要改变行为才能过的

没有。唯一带语义风险的是上面第 2 处，而它有一个与今天逐位相同的写法；写成另一种同样"能过"的写法才会
改行为。所以这次迁移不在这里停。

## 产品代码在 clang 下的 warning

成因是仓库不传 `/W`：产品的编译行是
`/DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG -std:c++17 -MD /utf-8`，没有 `/W`，cl 于是按 `/W1`，
clang 默认比它爱说话。bullet276 是唯一带 `/W0` 的目标（115 条编译边），nanoem 与 Alembic 没有。

| 配置 | `src/` 行数 | `src/` 去重处 | `third_party/` 行数 | `third_party/` 去重处 |
|---|---|---|---|---|
| 默认 | 90 | 75 | 9 | 7 |
| 无 GUI | 66 | 53 | 9 | 7 |
| 便携 | 90 | 75 | 9 | 7 |
| mmdm_gui 点名 | 79 | 68 | 9 | 7 |

去重按 `文件:行:列`。默认配置那 90 行的构成：`getenv` 弃用 78、`fopen` 4、`_wfopen` 3、`strerror` 2、
格式化截断 1、`-Wformat` 1、`-Wswitch` 1。`third_party/` 那 9 行全是 nanoem 的 `strncpy` 弃用
（`ext/converter.c` 3 处 + `nanoem_p.h` 4 处，去重 7）。

弃用通知之外的三条值得单列（都不是 error）：

```
src/eval/motion_edit.cpp(262,5): warning: 'snprintf' will always be truncated; specified size is 256, but format string expands to at least 262 [-Wformat-truncation]
src/gui/entry_commands.cpp(108,17): warning: format specifies type 'int' but the argument has type 'qsizetype' (aka 'long long') [-Wformat]
src/gui/viewport.cpp(31,13): warning: enumeration values 'TranslateYZ', 'TranslateZX', and 'TranslateXY' not handled in switch [-Wswitch]
```

## 与 A-judgement.md 已有读数不一致的地方

1. 范围不同，所以计数不可直接比：A 只走到 `mmdm_report` 闭包的 194 条边；这里是三份配置、30 个目标、
   465 条编译边 + 30 条链接边。
2. bullet 的 error 条数：A 记 23（20 条 narrowing + 3 条二义），这里 22（19 + 3）。差异在 narrowing
   那一条的计数，同一 TU 同一批行；本次按 clang 实际打印的 error 行数计。
3. 产品 warning：A 记 `src/` 16 行 / 去重 10 处、`third_party/` 9 行。这次整仓读数是 `src/` 90 行 / 75 处、
   `third_party/` 9 行 / 7 处。`third_party` 那 9 行两边一致；`src/` 的差是口径（闭包 vs 全仓），不是回归。
4. A 没有测的部分，这次都有读数：GUI 侧（`mmdm_gui` 43 条编译边 + 链接）、11 个可执行（含 `mmdm` 与 `mmdm_gui`）、
   Alembic/Imath/nanoem 全量、30 条链接边 —— 全部 0 失败。A 那句"其它 vendored 树与 Qt GUI 侧未测，这是最大的未知"现在可以销掉。
5. A 说"产品源码约 1 处改动（`version_operator` 的编译器自称）"。那是行为面（报告里的字符串），不是编译门槛：
   本次没有任何 `src/` 文件需要改才能编过。
6. 通道那件事不在本票范围内，读数与 A 一致：CMake 给 clang-cl 写的仍是 depfile 通道（`deps = gcc` +
   `-clang:-MD/-MT/-MF`），本次没有动它。

## 原始读数

`logs/` 下这八份是这次留下的（全量日志在工作树的 `.dsh/lab/clang-sweep/`，太大不入库）：

- `i-sweep-gui.txt`：默认配置那遍的命令行、环境、边数、2 处失败的完整诊断、每一行 warning。
- `i-sweep-nogui.txt`：`MMDM_GUI_OFF=1` 同上。
- `i-sweep-portable.txt`：便携配置同上。
- `i-sweep-mmdm_gui-target.txt`：`--target mmdm_gui` 同上。
- `i-sweep-gui-links.txt` / `i-sweep-nogui-links.txt` / `i-sweep-portable-links.txt`：第二遍（链接边）的完整输出，
  三份都 rc 0。
- `i-unary-minus.txt`：`btSimdScalar` 上那个一元负号在 cl 与 clang-cl 下各是什么，含复现用的最小源码。

复现（工作树里，`.dsh` 目录不入库）：

```
python .dsh/lab/clang-sweep/sweep.py configure gui            # 或 nogui / portable
python .dsh/lab/clang-sweep/sweep.py build gui <log> -- -k 0 -j 7
python .dsh/lab/clang-sweep/probe.py build-gui               # 两个坏 TU 的修法副本
python .dsh/lab/clang-sweep/probe_ninja.py build-gui btSerializer btSequentialImpulseConstraintSolver
python .dsh/lab/clang-sweep/sweep.py probe-build gui <log> -- -k 0 -j 7
```
