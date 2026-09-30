# 01: 运行时相对 exe 定位 Python 家目录

**What to build:** 让 exe 在被拷到任何目录后都能找到**自己旁边**的 Python 运行时，而不是去找构建机上那个路径。

**Blocked by:** None (can start immediately)

**Status:** 已实施（票 01；落地记录见下面的 Comments）

- [ ] 运行期先按 exe 所在目录找运行时（`<exe 旁>/python/`），找到就用它
- [ ] 找不到时**回退**到编译期写死的 `MMDM_PYTHON_HOME`（只对开发机有效），并在回退时给出可见提示
- [ ] 两条路都找到了但**版本不一致**时报错，而不是挑一个
- [ ] 断言：把构建产物拷到一个干净目录、连同一个最小运行时，它能起来并 `import` 到标准库
- [ ] 反证：把 exe 旁的运行时改名 ⇒ 必须**报错并点名找过哪些路径**（不是静默回退到构建机路径）
- [ ] 反证：把两侧版本改成不一致 ⇒ 必须红

## Comments

**Status:** 已实施（票 01）。

### 落地了什么（逐条对票面）

| 票面条目 | 落地 |
|---|---|
| 运行期先按 exe 所在目录找 `<exe 旁>/python/`，找到就用它 | `src/runtime/runtime_home.cpp` 的 `resolve_python_runtime()`（唯一实现，CLI 与 GUI 共用） |
| 找不到时回退到编译期 `MMDM_PYTHON_HOME`，并给出可见提示 | 同一函数：`source=baked` + 一条 `[WARN]`，点名那条路径与"只有装了那份 Python 的机器上才成立" |
| 两条都找到了但版本不一致时报错 | 期望的 ABI 取自**编译期那一侧目录里的文件名**（`python3XX.dll`）；不符就是红，话里带两侧的 ABI |
| 断言：拷到干净目录 + 最小运行时，能起来并 `import` 到标准库 | `tests/test_01_python_home.py::test_a_clean_directory_with_a_minimal_runtime_imports_the_stdlib` |
| 反证：把 exe 旁的运行时改名 ⇒ 报错并点名找过哪些路径 | 同文件 `test_a_broken_runtime_next_to_the_exe_is_red_by_name`（把 `python/` 只留一个不像运行时的文件） |
| 反证：两侧版本不一致 ⇒ 红 | 同文件 `test_an_abi_mismatch_next_to_the_exe_is_red`（把包里的 `python314*` 改成 `python313*`） |

### 实测踩到、并记进注释的两个坑（都会让"解压即用"静默失效）

1. ★ **`/DELAYLOAD:python314.dll` 根本链接不过** ★ —— 直觉上它正是"运行期才决定 home"该用的手段，实测：

   ```
   LINK : fatal error LNK1194: 无法延迟加载"python314.dll"，原因在于数据符号"__imp_PyExc_RuntimeError"的导入；
   链接时不使用 /DELAYLOAD:python314.dll
   ```

   原因：`/DELAYLOAD` 只适用于**函数**导入，而 CPython 的 C-API 里有一大批**数据符号**（`PyExc_*` / `Py_True` / `Py_None`），
   而 `src/cli/embedded_python.cpp` 确实要用 `PyExc_RuntimeError`。**后果（钉住了包的布局）**：`python3XX.dll` 必须在
   **进程启动时**就能被加载器找到 ⇒ 它放在 **exe 旁边**；子目录 `python/` 里放标准库与 `python3XX._pth`。

2. ★ **设了 `config.home` 就会绕过 `._pth`** ★ —— 官方 embeddable 包是 `python3XX._pth` 布局（标准库在 `python3XX.zip` 里）。
   在 embeddable 前缀上只设 `config.home`，CPython 会转而去找 `<home>/Lib`、`<home>/../Lib` 那套 stock 布局 ⇒ `sys.path` 为空 ⇒
   初始化死在 `Failed to import encodings module`。**三条实测（同一份 embeddable 包 3.14.6、同一个 exe）**：

   | 做法 | 结果 |
   |---|---|
   | 只设 `config.home` | `sys.path = []`，`Failed to import encodings module` |
   | 只追加 `module_search_paths`（不 `PyConfig_Read`） | `error reading frozen getpath.py` |
   | `config.home` + `PyConfig_Read()` + 按官方语义追加 `._pth` 里的行 | `sys.path = [<home>/python314.zip, <home>]`，`import json` 可用，rc=0 |

   落地在 `src/cli/embedded_python.cpp` 的 `prepare_python_config()`（与 CPython 自己的 `Py_Main` 同序）。
   这条注释是刻意写长的：**它是"看起来该这么写、其实不行"的地方**。

### 会失败的路（先红 → 修好 → 转绿）

反证用的是**源码级**改动 + 重建（`docs/agents/test-disciplines.md` 的工具坑：Windows 的 `CopyFile` 保留 mtime，
复制回去**不会**触发重链 ⇒ 每次都重新 build 过）。

**反证 A：`pth_file_for()` 少写主版本那一段（`python314._pth` → `python14._pth`）**

改动：`out += abi.substr(0, dot); out += abi.substr(dot + 1);` → 只留 `out += abi.substr(dot + 1);`

先红（原始输出，节选）：

```
FAIL: test_the_pth_contents_take_effect_over_the_stock_paths
AssertionError: 0 == 0 : ._pth 指向了不存在的地方，标准库却还是被找到了（说明 ._pth 没生效）：
Ran 8 tests in 55.606s
FAILED (failures=1)
```

修好（把那一行还原）+ 重建之后：

```
Ran 8 tests in 56.545s
OK
```

★ 这条反证的价值在于它**逼出了一条真的判据** ★：第一版的判据（"干净目录里能 import 到 json"）在这次改动下
**照样绿** —— 因为 exe 旁边那一份是 stock 布局（有 `Lib/`），`config.home` 顺手就把它找到了，于是 `._pth` 那句是死代码。
这就是 `docs/agents/test-disciplines.md` 说的"守卫空转"。补的判据是：**把 `._pth` 指向一个不存在的目录 ⇒ 标准库必须找不到**
（`test_the_pth_contents_take_effect_over_the_stock_paths`），它才真的钉住"`._pth` 的内容进了 `sys.path`"。

**反证 B（第 ④ 条）：把 `._pth` 改名成另一个 ABI**

`python314._pth` → `python313._pth` ⇒ `test_the_pth_file_is_named_after_the_abi` 绿（它判的是"名字按 ABI 算"这条行为）；
把它与 `python314.dll` 一起改成 313（= ABI 不符）⇒ `test_an_abi_mismatch_next_to_the_exe_is_red` **红**，话里同时点名 `3.13` 与 `3.14`。

### 记两个"测量"里得到的旁证

- 把**完整的本机 Python 前缀**拷进测试目录是 402 MB / 数十秒（实测：8 条用例 47~56 秒，其中绝大部分是那次拷贝）。
  本用例接受了这个代价，理由是"取材的那一份在盘上、而且就是 pin 的那一份"（不引入新的下载依赖）；换更省的取材是票 02 的活。
- 本票**没有**为"C++ 侧触到 `PyConfig`"而把 `<Python.h>` 带进 `src/cli/embedded_python.h`：那会连带 `object.h` 的 `slots` 宏，
  与 Qt 的 moc 生成物冲突（实测 `error C2059: 语法错误: ";"`）。头文件里只做 `struct PyConfig;` 前向声明，指针传参。
