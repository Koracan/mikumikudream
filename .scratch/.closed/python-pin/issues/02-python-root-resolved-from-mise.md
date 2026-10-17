# 02: 默认的 CPython 前缀由 mise 解析（不再把 `C:\Users\korac\…` 写进被跟踪的配置）

**What to build:** `mise.toml` 里 `MMDM_PYTHON_ROOT` 的默认值不再是某个用户的绝对路径，而是 **mise 自己解析出来的那份工具 python**。这是一行配置的事，**不需要改任何代码**。

**Blocked by:** None

**Status:** ready-for-agent

## 那一行（已在仓库外的干净目录实测过，原始输出见下）

```toml
[env]
MMDM_PYTHON_ROOT = { value = "${MMDM_PYTHON_ROOT:-{{ tools.python.path }}}", tools = true }
```

- `tools = true` 是 mise 的「**这个值在工具解析之后再求值**」（文档 `docs/environments/index.md` 的 "Resolve values after tools"）：只有这样模板才能看到 `{{ tools.<tool>.path }}` 这个上下文。不加它，模板只能看到 mise 启动**之前**的进程环境 —— 下面"否掉的路线"里那条错法就是这么来的。
- `{{ tools.python }}` 实测渲染成 `{"path": "C:\\Users\\korac\\AppData\\Local\\mise\\installs\\python\\3.14.7", "version": "3.14.7"}`，所以 `path` 就是前缀本身（**Windows 上没有 `/bin`**，不要拼后缀）。
- 值的形式是 `{ value = … , tools = true }`；`{ path = …, tools = true }` 是 `env._.path` **指令**（往 PATH 里加目录）的写法 —— 两者不是一回事。
- `MISE_PYTHON_HOME` **不存在**：实测 `mise env` 一个 `MISE_*` 都不导出（`grep -c '^export MISE_'` = 0），写成 `{{ env.MISE_PYTHON_HOME }}` 只会渲染成空。

## 实测原始输出（`C:/Users/korac/AppData/Local/Temp/mise_root_probe`，**仓库外**，避免父目录的 mise.toml 干扰）

- 不显式给值：`export MMDM_PYTHON_ROOT='C:\Users\korac\AppData\Local\mise\installs\python\3.14.7'`，`rc=0` —— 单个反斜杠，CMake 的 `IS_DIRECTORY` 直接用。
- 显式给值：`MMDM_PYTHON_ROOT=C:/explicit/probe` ⇒ `export MMDM_PYTHON_ROOT='C:/explicit/probe'` —— **显式仍然优先**（`test_tools_mise_build.py` / `test_tools_mise_test.py` 的假仓库臂靠它）。

## 验收

- [ ] `mise.toml` 只改这一行；**代码一行不动**（`tools/pinned_python.py`、`mise-tasks/build.py`、`mise-tasks/test.py` 继续从环境变量读根）
- [ ] **干净环境**（`env -u MMDM_PYTHON_ROOT`）下：`mise run build` 绿；`mise run test` 快档绿；**一次全量档绿**（打包族消费这份 DLL / home，结果是它判的）
- [ ] 贴这几个模块的 `[RESULT]`：`test_02_python_pin`、`test_01_python_home`、`test_02_python_embed`、`test_tools_mise_build`、`test_tools_mise_test`、`test_86_deterministic_relink`
- [ ] `tools/check_portable.py::declared_python_root`（`:52-67`）对**新写法**要有意处理（判官交叉检查发现，原始症状：它按 `startswith("MMDM_PYTHON_ROOT = ") and ":-" in text` 去解析，得到的是 `{{ tools.python.path }}}", tools = true` 这种垃圾碎片）。它只被 `local_needles()`（`:70-72`）用，消费者在**全量档/打包线**：`tests/test_06_portable_package.py:455`（`test_proof_2`）与 `check_portable.py:1681`（`--self-test` 反证②，取 `[0]`）。新写法下"会被烘进去的路径"来自**环境**（`tools/portable_common.py:424` 已经在收 `$MMDM_PYTHON_ROOT`）⇒ 默认值不再是路径时，要么沿用环境那份、要么明说拿不到，**不许悄悄少一根针**；实测 `local_needles()` 里全是真路径、`test_06_portable_package.py:456` 那条断言仍过（贴 `python -c` 原始输出）
- [ ] `tests/test_02_python_pin.py:208-218` 的**有意同步**：它的正则 `^MMDM_PYTHON_ROOT = ` 对新写法**仍然匹配**（值从裸字符串变成 map 不影响），但断言现在是"默认前缀只声明一次" ⇒ 加一条"默认是 `{{ tools.python.path }}` 推导的、`mise.toml` 里不出现机器路径（`C:\Users\` 之类）"
- [ ] 反证（每条贴原始输出）：① 显式给一个**别系列**前缀 ⇒ `mise run build` 红（`tools/verify_python_pin.py` 的 `PIN_SERIES = "3.14"` 一个字符不动）；② `[tools] python` 的规格改成别的系列 ⇒ `test_02_python_pin` 红；③ 把 `tools = true` **去掉** ⇒ 值必须变空/变错（证明这一条不是碰巧，也把"为什么必须 `tools = true`"钉在票上）
- [ ] 票面记**有意接受的后果**：dev build 烘的 `MMDM_PYTHON_HOME` 与抄到 exe 旁的 `python3*.dll` 会跟着换前缀（`src/cli/CMakeLists.txt:22-43`、`src/gui/CMakeLists.txt:58-61`）
- [ ] 票面记**换缓存**：`test_86_deterministic_relink.py` 从 CMake cache 读 `MMDM_PYTHON_ROOT` ⇒ 换前缀后旧 `build/` 缓存会让它读到旧值；要么清 configure，要么在验收里说明
- [ ] 票面记**新失败模式**（比旧行为好，但要写明）：工具 python 没装时 mise 在渲染期就报错，而不是悄悄回落到一条写死的路径

## 为什么

现状：`mise.toml` 的 `[env]` 里写死 `C:\Users\korac\AppData\Local\Programs\Python\Python314` —— 那是**机器 + 用户**相关的路径，躺在**被跟踪**的配置里；它与 `[tools] python = "3.14"` 是同一条约束的两份声明。`.scratch/python-pin/issues/01-pin-is-a-series.md` 已经决定契约是**系列**（`PIN_SERIES = "3.14"`），所以"具体哪一份 3.14 安装"本来就不该由配置钉死。改完之后"仓库用的 python"只有**一处**来源：mise 的 `[tools] python`。

顺带：跑测试的那个解释器变成 mise 的 3.14.7 ⇒ `test_01_python_home` 的 staged `Lib/` 少掉 `Lib/test`（11067 → 1837 文件），那一条从 74.4s 掉到 ~19s 量级 ⇒ 快档地板约 −5~7s。**这是副作用，不是本票的理由。**

## 试过并否掉的路线（原始证据，别再走一遍）

- ❌ `{{ exec(command='mise where python') }}` **会挂住**：mise 为了回答要渲染配置，等于 mise 在自己的渲染期里再调一次 mise。实测 >8 分钟不返回，杀掉时盘上那份配置还停在那一条，并留下两个僵住的 `mise.exe`。
- ❌ `{{ exec(command='python …') }}` **问到的是错的那一份**：不加 `tools = true` 时 `exec()` 看到的是 mise 启动前的进程环境（文档原话："`exec()` observes the process environment"），本机因此解析到 `…\Programs\Python\Python314` —— 正是本票要删掉的那条路径。对照：`mise env` 的 PATH 里 mise 的 3.14.7 排在它前面，`mise exec -- python -c "import sys;print(sys.executable)"` 也解析到 `…\mise\installs\python\3.14.7\python.exe`。
- ⚠️ Windows 上 `exec()` 的输出第一行是 cmd.exe 的 `Active code page: 65001`，值必须 `| trim | split(pat="\n") | last` 才干净（TOML/Tera 的引号嵌套很容易写坏 —— 试的时候写坏过两次）。**用 `tools.python.path` 就没有这个问题。**

## 边界

- 不动 `tools/verify_python_pin.py` 的 `PIN_SERIES`；不动 `cmake/mmdm_python.cmake` 的断言；**不换系列**。
- 不碰打包那条线（便携包用官方 embeddable 归档，见 `tools/python_embed.py`），也不碰 `tools/fetch_python_embed.py` / `MMDM_PYTHON_EMBED_ZIP`。
- `.scratch/python-pin/issues/01-*.md` 里点名的 `tools/build.bat:70` 与 `tools/test.bat` **今天都不存在**（核过：MISSING；`cmake/mmdm_python.cmake` 与 `tools/verify_python_pin.py` 在）：那条票的入口描述是迁移到 mise **之前**的历史，本票只沿用它"契约是系列"的决定。
## Comments

### 判官复验（开工后交叉检查 + 子代理交付后的独立复验）

**1. 送进实现之前补的那条范围（`tools/check_portable.py`）我复验了，实现还差一步：针的来源不能只读环境。**

子代理把 `declared_python_root()` 改成直接读 `os.environ["MMDM_PYTHON_ROOT"]`。判官实测：**环境里没有这个变量时，针集里一根 CPython 前缀都没有**，而那份开发构建确实烘了一条前缀 ——

```
# 子代理的工作树，环境里没有该变量（= 有人直接 `python tests/run_all.py`，不走 mise）
env MMDM_PYTHON_ROOT = None
needles = 10 | python-ish needles = []
declared_python_root() = None

# 同一个工作树的开发构建确实烘了：
[INFO] baked MMDM_PYTHON_HOME: C:/Users/korac/AppData/Local/mise/installs/python/3.14.7
MMDM_PYTHON_ROOT:UNINITIALIZED=C:\Users\korac\AppData\Local\mise\installs\python\3.14.7   # build/CMakeCache.txt
```

这正是被删掉的那个注释承诺过的东西（"判据不能只依赖环境变量：跑测试的人可能没设 `MMDM_PYTHON_ROOT`，而**默认值**照样会被烘进 exe"），而今天没有判据会因此变红（`test_06_portable_package:456` 靠 `LOCALAPPDATA` 里的 "AppData" 仍然过）⇒ 已退回子代理，要求：来源优先取**开发构建真正烘进去的那份**（`build/CMakeCache.txt` 的 `MMDM_PYTHON_ROOT`，或 dev exe 的 `--python-info` 里 `baked MMDM_PYTHON_HOME`；`tests/test_86_deterministic_relink.py:108-109` 已在用前者），其次环境变量，再次 `None`；并补一条反证：`env -u MMDM_PYTHON_ROOT` 下 `local_needles()` 必须仍含那份前缀。

**2. 嵌套工作树会继承主检出那条声明（判官独立复验，这就是子代理把工作树挪出仓库的原因）。**

```
# 临时一对目录：父 [env] MMDM_PYTHON_ROOT = "OUTER-PLAIN"，子 = "${MMDM_PYTHON_ROOT:-INNER-DEFAULT}"
child dir, parent config present: ['export CHILD_ONLY=c', 'export MMDM_PYTHON_ROOT=OUTER-PLAIN', 'export PARENT_ONLY=p']
child dir, parent [env] emptied:   ['export CHILD_ONLY=c', 'export MMDM_PYTHON_ROOT=INNER-DEFAULT', 'export PARENT_ONLY=p']
```

子配置**确实被读**（`CHILD_ONLY` 在两种情形下都在）；但 `${VAR:-…}` 读的是**环境**，而 mise 已经把父那份的值放进环境了 ⇒ 父赢。含义有两层：

- 这条只在 **master 还是旧字面量**时才是问题：master 一旦落地新写法，父那行解析出来的就是 mise 那份，嵌套工作树自愈（值相同）。所以**本票的核心证据必须在"没有父配置"的地方测**（子代理就是这么做的：工作树 `D:/Koracan/source/cpp/mmdm-wt-pp02`）。
- **把工作树挪出仓库不是通用解法**：`tests/test_28_gui_screenshot.py` import `dsh_root` 并用 `candidates(..., anchor=ROOT)` / `main_checkout(ROOT)` 走 `.dsh` 祖先链 —— 工作树在仓库外时主检出那条候选整条消失（子代理实测一条红，在原布局下该模块 19/19 绿）。日常仍应把工作树放在 `.dsh/wt/`。

**3. 票面要求记的三条，逐条落到实测（子代理回报，判官核过关键读数）：**

- **有意接受的后果**：dev build 烘的 `MMDM_PYTHON_HOME` 与抄到 exe 旁的 `python3*.dll` 跟着换前缀 —— 实测新值 `C:/Users/korac/AppData/Local/mise/installs/python/3.14.7`（`--python-info` 的 `baked MMDM_PYTHON_HOME` 与 `build/CMakeCache.txt` 两处一致），不再是 `…\Programs\Python\Python314`。
- **换缓存**：`test_86_deterministic_relink` 从 CMake cache 读 `MMDM_PYTHON_ROOT` ⇒ 换前缀后必须清 configure（子代理在新工作树里是全新 configure，已避开；主检出收尾时注意）。
- **新失败模式**：显式给错/给不存在的前缀 ⇒ 构建在 pin 前置就红并点名（`rc=5`，`[FAIL] the pinned CPython was not found …`），不再回落到写死的路径。
