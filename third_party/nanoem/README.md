# vendored nanoem（只有 MIT 的 `nanoem/` 子目录）

MikuMikuDream 的**读侧**（PMX / PMD / VMD 的字节 → 结构）用 nanoem 的核心库，写侧自研。
依据：ADR-0002 的「修订（2026-09-28）：IO 的**读侧**交 nanoem，**写侧**改为自研」。

## 上游

| 项 | 值 |
|---|---|
| URL | https://github.com/hkrn/nanoem |
| commit | `30acffaa29f5d2eb9e997d69418f2e4b97b5894f`（钉死） |
| 许可证 | MIT（`LICENSE.MIT`） |

## 复制了什么

上游路径 `nanoem/<rel>` → 本地 `third_party/nanoem/vendor/nanoem/<rel>`，**逐字节**（63 个文件）：
`nanoem.c` / `nanoem.h` / `nanoem_p.h` / `khash.h` / `version.c.in` / `CMakeLists.txt` /
`ext/**`（含 `mutable.c`、`converter.c`、`document.c`、`json.c`、`mbwc.c`、`parson/**` 与 NMD 用的 `motion*`）、
`proto/**`、`fuzz/**`、`test/**`。
另外从上游仓库根复制了两份许可证：`LICENSE.MIT`、`LICENSE.md`。

## 排除了什么，以及为什么

- `emapp/`、`sapp/`、`sandbox/`、`win32/`、`glfw/`、`rust/`、`docs/`、`macos/`：与本项目无关，且 `emapp/` 是
  **MPL-2.0**（`LICENSE.MPL` 未复制进本仓库）。MPL 是文件级 copyleft，搬进来「整个项目 MIT」就不成立。
  ADR-0002 明确：`emapp/` **只作行为参考，不复制其代码**。
- 上游**仓库根** `CMakeLists.txt` / `cmake/**`：它们会把 `emapp/sapp/...` 一起拉进来。我们用
  `cmake/nanoem_glue.cmake` 提供 `nanoem/` 子目录真正需要的几个父作用域函数，其它不要。

## 构建接入

顶层 `CMakeLists.txt` 只 `add_subdirectory(third_party/bullet-2.76)`（票 01 拥有，票 03 不改它），
因此由 `src/io/CMakeLists.txt` 里 `add_subdirectory(${CMAKE_SOURCE_DIR}/third_party/nanoem)` 接入。

**确切 configure 开关**（本工具链实测可用）：

```
-DNANOEM_MINIMAL=ON -DNANOEM_ENABLE_BULLET=OFF -DNANOEM_ENABLE_NMD=OFF
```

- `NANOEM_MINIMAL=ON`：只构建 nanoem 库本身。
- `NANOEM_ENABLE_BULLET=OFF`：**必需**。`NANOEM_MINIMAL` 默认 ON 时上游**仍会**构建 bullet 物理扩展，
  而它用 `find_path(BULLET_INCLUDE_DIR ... NO_DEFAULT_PATH)` 只在上游自己的 `dependencies/bullet3` 里找，
  在我们的树上必然 `NOTFOUND` —— 这是本工具链下**唯一**的真失败面。
- `NANOEM_ENABLE_NMD=OFF`：NMD 动作格式才需要 protobuf-c；VMD 读写在 `nanoem.c` 里，不受影响。
- 另外关掉：`NANOEM_ENABLE_QT`、`NANOEM_ENABLE_ICU`、`NANOEM_ENABLE_OPENMP`、`NANOEM_ENABLE_LTO`、
  `NANOEM_ENABLE_FUZZER`、`NANOEM_ENABLE_TEST`。
- 另外打开（默认值，显式写出）：`NANOEM_ENABLE_MUTABLE`、`NANOEM_ENABLE_DOCUMENT`、`NANOEM_ENABLE_JSON`。
  Win32 的 CP932↔UTF-16 转换（`ext/mbwc.c`，VMD 骨名要用）是 `WIN32` 分支自动带的。

**为什么不用它自带的 install**：`install()` 只写在 `vendor/nanoem/CMakeLists.txt` 的
`if(BUILD_SHARED_LIBS)` 里（上游 `nanoem/CMakeLists.txt:155-166`），静态构建**没有任何 install 规则**，
所以只能 `add_subdirectory`，不能 `find_package`。

**运行时库陷阱**：上游 `nanoem_cmake_bootstrap` 在 MSVC 下会把 `/MD` 替换成 `/MT`（并塞 `/MP`、`/EHsc`、`/W3`）。
我们用 `cmake/nanoem_glue.cmake` 里的最小替身把这类 flag 操作挡在第三方目录作用域里，并且在
`add_subdirectory` **之后**对每个 nanoem target 强制
`set_property(TARGET <t> PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")`。
判据不是 configure 输出，而是**链接终产品时没有 `LNK2038`**（plan §4.2）。

**version.c**：上游用 `configure_file(version.c.in ... @ONLY)` 生成 `nanoemGetVersionString()`，
模板里只有 `@NANOEM_VERSION_GIT@` 一个变量，我们在包装里设成钉死的 commit sha。

**语言**：顶层 `project()` 只声明了 `CXX`，nanoem 是 C 库，所以包装里显式 `enable_language(C)`、
`set(CMAKE_C_STANDARD 99)`（顶层 `CMakeLists.txt` 不动）。

## 两个接口疣

1. `nanoemUnicodeStringFactoryCreateEXT`（`ext/mbwc.c:344`）**没有任何随库头文件声明它**——
   调用方（`src/io/`）必须自己 `extern`。
2. 静态构建没有 install 规则（同上），只能 `add_subdirectory`。

## 逐字节证明

上游 worktree 所在机器的 `core.autocrlf=true`，所以**工作树里的字节不是提交里的字节**。
我们的 `.gitattributes` 第一行就是 `* -text`，保证复制进来的字节在提交/检出时不被换行归一化。

校验（默认源目录 `D:/Koracan/source/cpp/mikumikudream/.dsh/vendor/nanoem`）：

```
C:/Users/korac/AppData/Local/Programs/Python/Python314/python.exe tools/verify_nanoem_vendor.py
```

它把 `git archive 30acffaa... nanoem LICENSE.MIT LICENSE.md` 的**字节**与本地 `vendor/nanoem/` 逐个对比
（`PROVENANCE.txt` 里另有整份文件清单与 sha256）。

## 参考源的再生成（票 02 追加）

参考源 clone **不进 git**（`.dsh` 已 gitignore），默认按 `tools/vendor_refs.py` 的定位规则找：
`$MMDM_VENDOR_DIR` > `<anchor>/.dsh/vendor` > 从 anchor 往上找 `<p>/.dsh/vendor`。

```bat
cmd //c "tools\fetch_vendor_refs.bat"             rem 三个参考源一起取
<python> tools\verify_nanoem_vendor.py --fetch    rem 只取这一份
```

`--fetch` 会 clone 上游并**核对 pin 的 commit 确实在 clone 里**（不符当场红），随后照常做逐字节比对。
测试流程里由 `tests/test_02_vendor_verify.py` **真跑**本脚本（参考源不在盘上时按票 01 的 skip 契约
skip，理由带取回命令与找过的所有候选路径）。细节见 `docs/build/vendor-refs.md`。
