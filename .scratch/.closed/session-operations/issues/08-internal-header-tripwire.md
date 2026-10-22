# 08: 内部头的守卫（加固）

**What to build:** 会话库的内部头在任何外部翻译单元里被 include 就编译不过，错误里说清「只有哪一层才能 include 它」。它守的是已经收口的口子不再复发，不是主防线。

**Blocked by:** None（可以立刻开始）

**Status:** landed

- [x] 每个内部头都带守卫；宏只在会话库自己编译时定义
- [x] 见证翻译单元一对：白名单头必须编过、内部头必须编不过（反证：去掉守卫之后必须变成编过并让判据红）
- [x] 判据自己说出射程：它不判「界面层有没有私有能力」（那由能力清单判），也不判 include 根是否收窄

## Comments

### 做了什么

1. `src/session/` 那四个内部头（`app_session_internal.h` / `gizmo_session_internal.h` /
   `project_file_internal.h` / `timeline_internal.h`）各在**最前面**（include guard 之外，于是每次都过
   一遍）加了三行：

   ```cpp
   #if !defined(MMDM_SESSION_LIBRARY)
   #error "session/<那份头的名字> is internal to the session library: only the session library may include it"
   #endif
   ```

   那句 `#error` 点名两件事：**哪一层**（会话库）与**什么动作**（include 它）。
2. `src/session/CMakeLists.txt`：`target_compile_definitions(mmdm_session PRIVATE MMDM_SESSION_LIBRARY)`，
   形状与既有那一格 `MMDM_VERSION` 相同，PRIVATE —— 它不进任何**链接**本层的翻译单元，所以"谁能
   include 内部头"由那一行编译命令行说，不由注释说。
3. 见证一对：`tests/witness_whitelist_header.cpp`（include `session/app_session.h` 并用它一格声明）、
   `tests/witness_internal_header.cpp`（include `session/app_session_internal.h` 并用它一格声明）。
   两份都**不进默认构建**（内部头那一份必须编不过）：没有新 CMake target，于是也没有新产物 ——
   `tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 一格都不用动（那张表按构建图逐格判等）。
4. 判据 `tests/test_144_the_internal_headers_are_guarded.py`（快档 rest 组，12 条用例，一个块，
   实测 30.7 s —— 快档一块的目标是 60 s，所以不划块）：
   - 从 `build/compile_commands.json` 取**会话库自己那一条**编译命令，只换源文件与产物落点
     （`/Fo` `/Fd`），于是见证拿到的是同一套 include 路径与宏；
   - 一对见证三格：白名单头**不带**宏必须编过 / 内部头**不带**宏必须编不过且诊断点名会话库 /
     内部头**带**宏必须编过；
   - **集合由 glob 说**：`src/session/*_internal.h` 每一份都跑上面那两臂（红里点名那一份）；
     空集（一份都没扫到）红；
   - **宏的定义面**：`compile_commands.json` 里 `src/session` 的每一条命令都带它、别的一条都不带（双向）；
   - 射程写在模块 docstring 里：不判「界面层有没有私有能力」（票 09 的能力清单），不判 include 根
     是否收窄（spec 的 Out of Scope 6），只判 `src/session` 这一层已经收口的口子。

### 反证怎么跑的（都真的跑过，读数如下）

- **影子头**（判据自己每跑都跑这一臂）：把 `app_session_internal.h` 的守卫那三行拿掉，写进
  `build/test-tmp/t144-internal-header-guard/shadow/session/`，让 `-I` 先命中它 ⇒ 内部头那一臂
  **编得过**，同一个判定函数给出 `session/app_session_internal.h compiles in a translation unit that does
  not define MMDM_SESSION_LIBRARY` ⇒ 红并点名。对照臂（真那份头、同一条命令、同一个宏取值）仍然编不过，
  所以那一臂的绿只来自"守卫被拿掉"。
- **真把守卫从产品里拿掉**（注入 + 从副本还原，没有用 `git checkout --`）：
  `INJECTED: removed 3 guard lines from src/session/app_session_internal.h` 之后跑三条相关用例 ⇒ 4 条红：
  `test_02_the_internal_header_does_not_compile...`（点名 `session/app_session_internal.h`）、
  `test_01_every_internal_header_refuses...`（`(header='session/app_session_internal.h')`）、
  `test_04_a_failure_that_names_no_layer...`（它的对照臂喂的是同一份真诊断）、影子头那一臂
  （`the guard could not be removed ... this counter-proof would have no reading`）。
  白名单臂与带宏臂照旧绿 —— 被注入的那一格才动。从
  `build/test-tmp/t144-internal-header-guard/injected/app_session_internal.h.orig` 还原后全绿。
- **新加一个没带守卫的内部头**（`src/session/probe_without_guard_internal.h`，跑完就删）⇒ glob 那一臂
  **只**对那一份红：`(header='session/probe_without_guard_internal.h')`。这就是"集合由 glob 说"那一句
  会失败的那条路。
- **同一个判定函数喂坏输入**：一段 C2065 诊断（编不过，但一个字都没说会话库）必须红；一份"编得过"的
  读数必须红；空的编译表必须红；给库外某条命令加上那个宏、给库里某条命令去掉它，都必须红并点名那一条。

### 验收

- `CMAKE_BUILD_PARALLEL_LEVEL=5 mise run build`：绿（`[OK] ...\build\mmdm.exe`）。
- `mise run test --no-build -j 5`（整个快档）：
  `counts: cases=2858 passed=2858 failed=0 errored=0 skipped=0 unknown=0 => green`
  （读数 `build/test-results/20261018T061735Z-fast-j5.txt`；本模块 `cases=12 blocks=1 ... rc=0
  elapsed=30.7s`，整跑只有一条 `[PERF] run work=...` 那种提示行，没有按块的 perf）。
- 改动落在测试机器那一半（新增一条判据模块），所以额外窄跑了会扫到我这份源码的两条自检档判据：
  `mise run test --tier self-test --no-build -j 5 --pattern 'test_140*.py|test_scratch*.py'` ⇒
  `passed 23, failed 0`（"判据不许读钟"与"临时文件只有一个落点"两条都不红）。

### 按纪律做的判断

- **vcvars 整个模块只跑一次**：实测这台机器上一次 `call vcvars64.bat` 要 **13 s**（`tools/cmake_driver.py`
  那句注释里写的是"约 1 秒"，那是过期了的副本 —— 相邻缺陷，不在本票范围内，只记在这里）。逐份见证各包一次
  vcvars 会让这个模块自己变成近三分钟的块，所以 `compiler_environment()` 用**同一个实现**
  （`cmake_driver` 的 `wrap`：一行 `call "<vcvars>" >nul & <命令>`）只问它一次"你装出来的环境是什么样"
  （在同一层里跑一次 `set`），之后每份见证拿那一份环境直接起编译器 —— 拿到的仍是工具链自己装出来的
  INCLUDE / LIB / PATH，不是手抄的路径。
- **见证 TU 不进默认构建** ⇒ 不新增 target ⇒ 不新增产物 ⇒ 产物清单不用同步。它们不是"没人要的文件"：
  路径与用法写在两份 TU 的头注释里，判据是它们唯一的调用者。
- **判据只要求诊断点名两个事实**（`session library` 与 `include`），不判整句措辞：换一种写法照样绿，
  只要它还说得出"哪一层"与"什么动作"。这两个常数在模块顶部各只有一处。
- **一份真正的红不许被吃掉**：告警 / 编译失败 / 读不到编译表，全部走断言红（点名缺了什么、该跑哪一条命令），
  没有一条走"跳过"或"这一次判不了"。
- 相邻观察（**没有修**，留给别的票）：`tools/cmake_driver.py` 头注释里"vcvars 约 1 秒"与实测 13 s 对不上；
  另外 CLI / 控制端口 / 界面层 / 物理那几层各自也有 `*_internal.h`，本票的守卫只落在会话库这一层
  （各有各的票，没有顺手扩）。
