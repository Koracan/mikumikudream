# 04: 算子 API 拆成叶子库，环消失

**What to build:** 把算子 API（算子声明、注册表、退出码映射、那几句唯一的拒绝文案）拆成一个不依赖任何实现库的叶子库；实现库（求值、会话、烘焙、导出、装配、物理、报告、fixtures）只依赖它。于是"谁依赖注册表"在库图里看得见，今天那条"求值与会话引用注册表、而注册表又链它们"的隐藏环消失。

同时回答一个具体问题：今天为了"静态初始化注册不被链接器裁掉"给每个模块库加的整档链接，还承担不承担正确性？要么删，要么在注释里说清它现在只为别的什么服务。

**Blocked by:** 02（清单先立起来，链接行的角色才看得清）

**Status:** done

- [x] 叶子库存在，且它一个实现库都不链；实现库对它的依赖是单向的
- [x] 库图里不再有"实现库 → 注册表、注册表 → 实现库"的双向边
- [x] 整档链接的去留在票面写清理由；若保留，说明它现在服务于什么，而不是"不加就少算子"
- [x] 行为零变化：机读出口与帮助逐字节不变
- [x] 快速档全绿

## Comments

### 选了 A：mmdm_operators 自己就是那个叶子库（没有第十个目录）

三条理由，都不是口味：

1. **链接行读起来就是那句话**：每个实现库写的是 `target_link_libraries(mmdm_eval PUBLIC ... mmdm_operators)`，即"这一层链算子 API"。B 的两套目标会让同一个目录里两个名字读起来像"实现那个库 / API 那个库"，而真正的区分是**装不装实现**，不是多一行 CMake。
2. **拆完之后"装着算子实现的库"这种东西不存在了**：每条实现回到拥有它的模块，于是不变式 (ii) 的后半句（"那几个实现库都不链装着算子实现的库"）由**构造**保证 —— 没有那样一个库可链，也不需要一条纪律盯着。
3. **B 省不掉那次搬文件**：`session_state` / `session_decls` / `content_digest` 三个的**符号**被会话库与界面层读；只要它们还住在一个"实现库"里，`mmdm_session` 就得链那个库 —— 那正是 (ii) 要禁的那条边。所以 B 也得把这三样搬走，剩下的差别只是多一个 target 与一条没人需要的历史。

### 叶子库最后的链接行

写下来的那一行（`src/operators/CMakeLists.txt`）：

```
target_link_libraries(mmdm_operators PUBLIC mmdm_core)
```

构建图算出来的那一句（`build/build.ninja`，静态库没有链接步，CMake 把依赖写在 `||` 后面，那一串是**传递**闭包）：

```
build src\operators\mmdm_operators.lib: CXX_STATIC_LIBRARY_LINKER__mmdm_operators_Release src\operators\CMakeFiles\mmdm_operators.dir\registry.cpp.obj || src\core\mmdm_core.lib
```

只剩 `mmdm_core` 的理由是两条事实，不是习惯：`registry.cpp` 用 `core/switch.h` 那张唯一的拼法表（开关那一类值），`interaction_context.h` 把 `core/scene.h` 的 `Scene` **借**进上下文。这两样都在 core；core 也不链回来（它 include 算子层的头，但一条库边都不指过来），所以没有环。

叶子装的东西也因此只剩一个翻译单元：`src/operators/` 下现在是 `registry.cpp` 与它那五个头（registry / interaction_context / session_actions / progress / export_report）。

### 叶子库的构建图证据（验收 2）

`ninja -t inputs mmdm_operators`（原文，17 行；去掉树前缀）：

```
.
src\operators\registry.cpp
src\operators\CMakeFiles\mmdm_operators.dir\registry.cpp.obj
src\operators\mmdm_operators.lib
src\core\app_paths.cpp              src\core\CMakeFiles\mmdm_core.dir\app_paths.cpp.obj
src\core\flag_scope.cpp             src\core\CMakeFiles\mmdm_core.dir\flag_scope.cpp.obj
src\core\instance_transform.cpp     src\core\CMakeFiles\mmdm_core.dir\instance_transform.cpp.obj
src\core\scene_types.cpp            src\core\CMakeFiles\mmdm_core.dir\scene_types.cpp.obj
src\core\sha256.cpp                 src\core\CMakeFiles\mmdm_core.dir\sha256.cpp.obj
src\core\switch.cpp                 src\core\CMakeFiles\mmdm_core.dir\switch.cpp.obj
src\core\mmdm_core.lib
```

点名结论：`src/eval`、`src/session`、`src/bake`、`src/export`、`src/physics`、`src/report`、`src/fixtures` 一格都没有（`grep -c` 命中 0）；除去 core 那六个 TU，它的输入只有它自己。

`ninja -t deps` 那一侧同样：`registry.cpp.obj` 有 36 条依赖，属于本仓 `src/` 的只有 5 条 —— `src/core/scene.h`、`src/core/switch.h`、`src/operators/interaction_context.h`、`src/operators/registry.h`、`src/operators/session_actions.h`（其余是 MSVC 的系统头）。

### 双向边消失的证据（验收 3）

每个库那一句 `||` 后面的那一串（= 它链接的库，传递闭包）在拆完之后是这样（`build.ninja` 原文，只留 `src/` 与第三方）：

| 库 | 它链接的库 |
| --- | --- |
| `mmdm_operators`（叶子） | `mmdm_core` |
| `mmdm_core` | （无） |
| `mmdm_io` | core, **operators**, nanoem |
| `mmdm_eval` | core, io, **operators**, physics, bullet276, nanoem |
| `mmdm_physics` | core, io, **operators**, bullet276, nanoem |
| `mmdm_report` | core, eval, io, **operators**, physics, bullet276, nanoem |
| `mmdm_bake` | core, eval, io, **operators**, physics, report, bullet276, nanoem |
| `mmdm_export` | core, eval, io, **operators**, physics, report, Alembic, bullet276, Imath, nanoem |
| `mmdm_fixtures` | core, io, **operators**, nanoem |
| `mmdm_runtime` | core, **operators**, bullet276 |
| `mmdm_session` | core, eval, io, **operators**, physics, report, bullet276, nanoem |
| `mmdm_control` | core, eval, io, **operators**, physics, report, session, bullet276, nanoem |
| `mmdm_registration` | 每一个模块 + **operators** |

两句话由此是构建图的事实：

* **叶子只认识 core**（第一、二行）—— 它一条指向实现库的边都没有；
* **求值与会话都链着叶子**（`mmdm_eval` / `mmdm_session` 那两行里的 `operators`）—— 04 之前这两行里**没有**这条边，它们的 `registry.h` 只到最终链接时才靠符号凑齐（"库图里那条边根本不存在"），而 `mmdm_operators` 反过来链 `mmdm_eval mmdm_physics`。今天只剩一个方向。

### 整档链接的处置：四处全删（cli / gui / t32 / t122）

02 已经证明它不承担正确性：四圈 `/WHOLEARCHIVE` 去掉后 445 份快照逐字节相同、四组判据全绿。参考链现在住在清单里（模块表 → 每个模块的清单 → 每一条算子的工厂），于是"哪条算子被链进来"由编译期与链接期决定，不由链接器的裁剪开关决定。**四处一条都不留**：留一条没人解释的链接选项，比删掉它更危险 —— 新判据 `tests/test_143` 判"零条"，并有一条反证（给一条链接边塞回 `/WHOLEARCHIVE` 必须红并点名那条边）。

四处的现状：`src/cli/CMakeLists.txt` 与 `src/gui/CMakeLists.txt` 里那两圈 `foreach(lib IN LISTS ...)` 整段删掉（注释留下"为什么现在不需要"）；`src/operators/CMakeLists.txt` 里 t32 与 t122 那两圈同样删掉。

### 搬了哪些文件

| 从 | 到 | 为什么 |
| --- | --- | --- |
| `src/operators/version_operator.cpp`、`operator_list.{h,cpp}` | `src/runtime/` | 它报的是**这一份安装自己的事实**（版本 / 编译器 / Bullet），与数据根、Python 家目录同住一个模块；模块表那一行由 `operators` 换成 `runtime`（清单函数 `runtime_operators()`） |
| `src/operators/physics_selftest_operator.cpp` | `src/physics/` | 它解析 `--profile` 用的那一份解析器（`resolve_physics_profile`）住在这一层；physics 的清单从 1 条变 2 条 |
| `src/operators/content_digest.{h,cpp}`、`content_digest_operator.cpp` | `src/session/` | 那三份字节只有会话给得出来（`DigestSources` 的唯一实现就在这一层，`digest_sources.cpp`）；session 的清单从 27 条变 28 条 |
| `src/operators/session_decls.{h,cpp}` | `src/session/` | 它说的是**会话**的形状，读者是会话库自己与界面层 |
| `src/operators/session_state.{h,cpp}` | `src/session/` | 同上（那份有类型的来源 + 唯一那个序列化点） |
| `src/operators/registry.h` 里那三条工厂声明 | 删掉 | `make_version_operator` / `make_motion_set_key_operator` / `make_motion_delete_key_operator` 的实现都搬到了别的模块（后两条本来就被 eval 的清单自己声明）；叶子头留着它们就是一份**错**的副本 |

模块表仍然是**九行**，只是 `operators` 换成了 `runtime`（bake, eval, export, fixtures, io, physics, report, runtime, session）；声明仍 49 条、装成 48 条算子 —— `--api-json` 与帮助逐字节不变就是这条的证据。

### 跟着事实改了的既有判据（判的还是同一件事）

* `test_124`（`TABLE`）、`test_126`（`FAMILY_TABLE` / `STATE_TABLE`）、`test_131`（`DECLARATION`）、`test_135`（`TABLE`）：路径 `src/operators/*` → `src/session/*`。
* `test_123`：器械的 `#include` 与 `DECLARATION` 路径同上；**器械的链接行**从 `mmdm_operators` 改成 `mmdm_session`（它链的仍是一个**不链 Qt** 的库、仍是"一个不起窗口的宿主读得到这份形状"那条链接期证据）。
* `test_32`：`#include "session/session_decls.h"`。
* `test_flag_scope_sinks_into_operators`：physics_selftest 那一份声明搬到 `src/physics/`。
* `test_111`（`machinery_pairs`）：公共结构那片扫面从"src/physics 下全部 .h/.cpp"改成"**不交出算子声明**的那些"。理由：physics_selftest 的声明搬进 `src/physics` 之后，它当然会说"这一跑是哪个模式的一跑"（模式是那条算子的事实），而这条判据判的是两条预览共用的那套结构。分开的判据是**内容**（有没有交出 `make_*_operator` 或这一模块的清单），不是文件名；正控（`test_141` 点名三份必须在扫面上）保证排除没有把机械那一半吞掉（实测排除的正好是 `operator_list.{h,cpp}` 与两条 `*_operator.cpp`，扫面上还有 19 份）。
* `test_85` 的 `EXTRA_LINKED_EXES` 里 `session_state_shape_test` 那一条说明跟着改（它现在链会话库）；`tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 按 `ninja -t inputs` + `-t deps` 的**事实**重算（只有 `session_state_shape_test` 那一列多了 `session` 与 `report`，其余格不变）。
* 三处散文：`docs/adr/0007` 里 physics_selftest 的路径、`src/core/flag_scope.h` 与 `tests/test_91` 里那两处路径/位置说明、搬走的五个文件里"为什么住算子层"的几段（现在住会话那一层，留着就是错的副本）。

### 新判据 tests/test_143_the_operator_api_is_a_leaf.py

只读构建图与链接行（`build.ninja` 里每一句 `build`、`ninja -t inputs`、`ninja -t deps`）与叶子自己那一份 CMakeLists 的**声明行**，不读 docs、不读散文。12 条用例分三组：

* **叶子那一半**：链接行只有 core（写下来的那一行 + 算出来的那一行都判）、构建输入里一格实现目录都没有（正控：`registry.cpp` 与 core 那些源真的在输入里）、装着的目标文件只有 `registry.cpp.obj`；
* **单向那一半**：`src/` 下每一个库目标要么是叶子自己、要么在"它为什么链叶子"那张表里（双向判：多一个没人写下的库也红）；**反证**：把叶子从 `mmdm_eval` 那一行抽掉 ⇒ 红并点名 `mmdm_eval`；让 `mmdm_core` 链回来 ⇒ 红并点名"环"；空图 ⇒ 红（不是"没问题"）；
* **整档链接那一半**：`/WHOLEARCHIVE` 零条；**反证**：给一条链接边塞回它 ⇒ 红并点名那条边，判词要求"说清它现在为别的什么服务"。

**反证（真的做了，形态如下）**：在 `src/operators/CMakeLists.txt` 末尾临时加

```
target_link_libraries(mmdm_operators PUBLIC mmdm_eval)
```

`mise run build` 绿（CMake 允许静态库之间成环，它把其中一条边从生成的顺序依赖里拿掉），然后 `mise run test --no-build --pattern 'test_143*'`：**12 例里 5 例红**，其中叶子那一组报的是

```
[FAIL] ...TheOperatorApiIsALeafTest.test_01_the_leaf_links_only_core: the operator API library links ['third_party\\bullet-2.76\\bullet276.lib', 'third_party\\nanoem\\vendor-nanoem\\nanoem.lib']; the only library it may link is src\core\mmdm_core.lib (the line the build graph computed is [...])
[FAIL] ...test_02_the_leaf_build_graph_holds_no_implementation_directory: the build graph of the operator API library reaches outside src/operators and src/core: [...]
[FAIL] ...test_04_a_leaf_that_links_an_implementation_library_is_red_and_named: the computed link line of the leaf is not green
[FAIL] ...EveryLibraryDependsOnTheLeafTest.test_01_every_implementation_library_links_the_leaf: src\session\mmdm_session.lib does not link the operator API library (...) -- the operator declarations it uses would then only be resolved when the final executable happens to pull that library in
counts: cases=12 passed=7 failed=5 errored=0 skipped=0 unknown=0 => not green
```

**点名 `mmdm_eval` 的那一句来自"写下来的那一行"**（生成的那一行在成环时少了一条边，只剩它的连带物），单跑那一个判定函数的原文：

```
declared: ['src\\core\\mmdm_core.lib', 'src\\eval\\mmdm_eval.lib']
RED: the operator API library links an implementation library: ['src\\eval\\mmdm_eval.lib'] (the line ...src\operators\CMakeLists.txt declares is ['src\\core\\mmdm_core.lib', 'src\\eval\\mmdm_eval.lib'])
RED: the operator API library links ['src\\eval\\mmdm_eval.lib']; the only library it may link is src\core\mmdm_core.lib (...)
```

恢复之后 `mise run build` 绿、`test_143` **12/12 绿**，而且 `build/mmdm.exe` 的 sha256 与注入之前**逐位相同**（`9c02dd47…`）—— 那次注入是一次纯粹的回程。

### 快照（验收 4）

```
bash .dsh/operator-registration/snapshot.sh build/mmdm.exe .dsh/operator-registration/snap/04
-> 445
diff -r .../snap/base .../snap/04
-> （无输出）
```

445 份基线里包括 `--api-json`（与基线的 sha256 一致）、`--help`、`--version`、未知算子、48 条算子的两套帮助与"多给一个参数"的拒绝：**逐字节相同**。算子一条不少（`--api-json` 报的仍是 48 条）。

### 快速档读数（验收 6）

`mise run test -j 14`（全档快速档，不是子集）：

- 读数：`build/test-results/20261017T185214Z-fast-j14.txt`（同名 `.jsonl`）—— **cases=2831 / passed=2831 / failed=0 / errored=0 / skipped=0 / unknown=0，绿**；这一趟读的树是干净的（`dirty=no`，`ea44024a` —— 而这条提交只是把这份读数记进票面，产品那一半逐字节相同），exe-sha256 = `8817c422197e8b2a7d478141d65808fa53eafa661a254b873d8cd70d64128c20`。
- 同一份 exe 字节上另一趟（`20261017T184843Z-fast-j14.txt`，`dirty=yes` —— 那份树里差的正是本票的面与这份读数本身）读数相同：2831/2831 绿。
- 2831 = 上一票的 2819 + 本票新判据的那 12 条。
