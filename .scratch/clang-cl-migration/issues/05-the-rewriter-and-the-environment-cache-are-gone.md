# 05 删掉改写器与环境捕获

**要建的**：仓库里不再有那两段自造件。依赖行改写器整个文件、编译缓存模块里的启动器链与
描述 `cl` 的那半版本字符串、编译器环境捕获（连同它的机器级快照与形状版本号）全部消失；
钉住它们的判据同一次提交里改成编译器无关（只保留开关与启动器本身的行为断言）。
三份 ADR 落位：编译器换源与动机、依赖行交给 `/showIncludes`（取代关于改写的那份）、
环境捕获退出构建（修订关于 vcvars 缓存的那份）；关于编译缓存的那份只做行内修订（跨树命中
的三条条件降为两条）。词汇表新开一份「构建与工具链」域。

**Blocked by:** 04

**Status:** done（分支 clang-05-deletions；基于 fa279d32；读数见 Comments）

- [x] 依赖行改写器与它的判据、常量、启动器链接线全部不存在（grep 不到名字）。
- [x] 启动器链只剩缓存工具本身；两次构建的 `mise run build` 读数里不再有改写行数。
- [x] `ninja -t deps` 里落在本树之外的仓库路径仍然 0 条，第二次构建仍然 `ninja: no work to do.`。
- [x] 两份直接断言启动器形状的判据改成编译器无关，且仍然绿。
- [x] 三份 ADR 在 `docs/adr/` 落位并进 `summary.md`；被取代/被修订的那两份在头部标明。
- [x] 词汇表新域落位，四条词条各只写一份、且不含实现细节。
- [x] `mise run test --tier fast` 绿。

## Comments

**落地**（五个提交）

- `d195523d` `cache: the launcher chain is ccache itself`：删 `tools/ccache_deps.py`（238 行）、
  `DEP_SHIM`、`Selection.chain()` 与启动器链的 python 前置；`cmake_flags()` 直接给 ccache 本体；
  文件头三条 rationale 收成两条并说明第三条为什么不再需要；`KNOWN_GOOD` 改成随编译器无关的一句；
  `CMakeLists.txt` 里 clangd 那句不再点 vcvars。
- `e375f055` `tests: the launcher criterion judges the launcher, not its shape`：`test_tools_mise_build.py`
  只断言「有缓存时 CMAKE_*_COMPILER_LAUNCHER 就是 ccache 本体、off 时是空串」；`test_144` 的
  `compiler_environment()` docstring 改成当场解析的两个变量。`tests/test_tools_mise_test.py` 在
  fa279d32 上并不 import `compiler_cache`、也不断言启动器形状，所以没有可改的格子，未动。
- `82c99c8f` `saba: the harness build asks the toolchain for its compiler`：`build()` 加
  `toolchain.compiler_args()`（与构建入口同一份解析），缺编译器的判词改成 clang-cl；README 去掉
  vcvars 那一步。
- `666a164d` `docs: three ADRs for the compiler, the dependency channel and the environment`：
  0057/0058/0059 落位、0049 行内修订、0050/0056 头部修订、summary 索引、两份构建文档。
- `e1cbb96e` `docs: a build and toolchain glossary domain`：`docs/glossary/build-toolchain.md`
  四词 + `GLOSSARY-MAP.md` 的 Contexts 与 Relationships。

**验收读数**（本机 14 逻辑核；`CMAKE_BUILD_PARALLEL_LEVEL=14`，测试一律 `-j 14`）

1. 删除与 grep。命令与结果：

```
$ git grep -n -iE 'ccache_deps|DEP_SHIM' -- . ':!docs/adr' ':!.scratch'
(0 hits)
$ git grep -n -i 'MMDM_VCVARS' -- . ':!.scratch'
(0 hits)
$ git grep -n -i 'vcvars' -- tools/saba_harness/README.md tools/verify_saba_harness.py \
    docs/agents/windows-pitfalls.md tests/test_144_the_internal_headers_are_guarded.py \
    tests/test_tools_mise_build.py tests/test_tools_mise_test.py docs/build \
    tools/compiler_cache.py CMakeLists.txt
(0 hits)
```

仓库里还剩的 `vcvars` 只在三类地方：`docs/adr/` 的「被取代/被修订」历史（0050 的原文、0057/0059 的
动机段、summary 的索引句）、`src/` 的六条 `#error` 字符串、以及 `tools/cmake_driver.py` /
`tools/deploy_crt.py` 各一句解释。后两者与 `src/` 都在本票边界之外（禁止改），未动。

2. 启动器只剩缓存工具本身。`mise run build` 的 configure 写出的原文：

```
$ grep -E '^CMAKE_(C|CXX)_COMPILER_LAUNCHER:' build/CMakeCache.txt
CMAKE_CXX_COMPILER_LAUNCHER:UNINITIALIZED=C:\Users\korac\AppData\Local\mise\installs\ccache\4.14.2\ccache.EXE
CMAKE_C_COMPILER_LAUNCHER:UNINITIALIZED=C:\Users\korac\AppData\Local\mise\installs\ccache\4.14.2\ccache.EXE
```

生成的 ninja 命令里 ccache 后面直接就是 clang-cl，中间没有第二段：

```
$ ninja -C build -t commands | grep -m1 'flag_scope.cpp.obj'
C:\Users\korac\AppData\Local\mise\installs\ccache\4.14.2\ccache.EXE C:\Users\korac\AppData\Local\mise\shims\clang-cl.exe  /nologo -TP ...
```

三次构建的日志里 `ccache_deps` / `rewritten into` / `include line` 都是 0 行（第一次全量；
第二次空构建；第三次删掉一个 .obj 之后）：

```
$ grep -n 'ccache_deps\|rewritten into\|include line' /tmp/t05-build-1.log /tmp/t05-build-2.log /tmp/t05-build-3.log
0 hits
```

3. 依赖表与跨树命中：

```
$ ninja -C build -t deps | wc -l
101379
$ ninja -C build -t deps | grep -c Koracan
0
$ ninja -C build -t deps | grep -cE '\.\./.*/\.dsh/wt/'
0
```

第一次构建（这棵树此前没有构建目录，缓存由别的树暖过）：

```
[INFO] compiler cache: 465 requests: 464 hit / 1 miss (99.8%)
```

第二次：

```
[0/2] Re-checking globbed directories...
ninja: no work to do.
[INFO] compiler cache: no compile request this run (nothing was rebuilt)
```

删掉 `build/src/core/CMakeFiles/mmdm_core.dir/flag_scope.cpp.obj` 再构建：

```
[INFO] compiler cache: 1 requests: 1 hit / 0 miss (100.0%)
```

同一份缓存（`CCACHE_DIR=%LOCALAPPDATA%\mikumikudream\ccache`）：`unsupported_compiler_option 0`，
`direct_cache_hit 2442`。

4. 判据与档位：

```
tests/test_tools_mise_build.py: cases=29 passed=29 failed=0 => green
tests/test_tools_mise_test.py: cases=23 passed=23 failed=0 => green
mise run test --tier fast -j 14: cases=1540 passed=1540 failed=0 errored=0 => green
mise run test --tier self-test -j 14: cases=319 passed=319 failed=0 errored=0 => green
```

（fast 档第一次跑被两处旧现场判红：`test_26` 因为 recipe README 改了但没 redeploy，`test_85` 因为
CMakeLists 比 build.ninja 新；`verify_saba_harness.py --deploy` + `mise run build` 之后两条各自重跑绿。
整档重跑又在无关的 `test_174` 上抖了一次，单跑绿；最后整档 1540/1540。）

5. `mise run saba_harness_build` 修好之后真跑：

```
-- The CXX compiler identification is Clang 23.1.4 with MSVC-like command-line
[25/25] Linking CXX executable saba_dump.exe
[OK] build passed (rc=0): D:\Koracan\source\cpp\mikumikudream\.dsh\vendor\saba-harness\saba_dump.exe
```

修之前同一命令红：cmake 选了 PATH 上的 cl，`fatal error C1083: 无法打开包括文件: "string"`
（`-DCMAKE_C_COMPILER / CXX_COMPILER` 与四个工具都缺席）。

6. 记录：三份新 ADR 与 summary 索引落位；0049 的状态句与「三条→两条」是行内修订；0050 头部标明被 0059
修订、0056 头部标明被 0058 取代；`docs/build/compiler-cache.md` 按改写器不存在重写跨树段（保留
NOHASHDIR/BASEDIR 与便携构建不吃缓存），`docs/build/windows-toolchain.md` 补一句指向 0058；
词汇表新域四条词各只写一份，map 加 Contexts 与两条 Relationships。对照 spec 的「记录」一节没有缺项。
