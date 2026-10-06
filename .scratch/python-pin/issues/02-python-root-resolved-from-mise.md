# 02: 默认的 CPython 前缀由 mise 解析（不再把 `C:\Users\korac\…` 写进被跟踪的配置）

**What to build:** `mise.toml` 里 `MMDM_PYTHON_ROOT` 的**默认值**不再是某个用户的绝对路径：不显式给值时，前缀由 mise 解析出来的那个解释器决定。产物：干净环境下 `mise run build` 与 `mise run test`（快档 + **一次全量档**）都绿，且 pin 的牙还在。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] `mise.toml`：`MMDM_PYTHON_ROOT = "${MMDM_PYTHON_ROOT:-}"` —— **键仍在原处**（`tests/test_02_python_pin.py:208-218` 钉着"默认前缀只准声明在 `mise.toml` 的 `[env]`，别处只许读"）；显式给值仍然优先（`test_tools_mise_build.py` / `test_tools_mise_test.py` 的假仓库臂靠它）
- [ ] 推导只放**一处**：`tools/pinned_python.py`（`mise-tasks/build.py:137` 与 `mise-tasks/test.py:192` 都 import 它）。根为空时取**跑这个任务的解释器**的前缀（`[tools] python = "3.14"` 保证它就是 mise 那份；实测 `mise exec -- python -c "import sys;print(sys.executable)"` ⇒ `…\mise\installs\python\3.14.7\python.exe`），并把"根是从哪解析来的"写进它现有的判词里
- [ ] pin 的牙不许掉：显式给一个**别系列**的前缀 ⇒ 仍红（`tools/verify_python_pin.py` 的 `PIN_SERIES = "3.14"` 一个字符不动）；`[tools] python` 的规格改成别的系列 ⇒ `test_02_python_pin.py` 仍红
- [ ] `tests/test_02_python_pin.py` 的**有意同步**（它现在的名字与断言是"默认前缀只声明一次"）⇒ 改成"默认是**推导**的、不是一个机器路径"，逐条在票面点名
- [ ] 验收：**干净环境**（`env -u MMDM_PYTHON_ROOT`）下 `mise run build` 绿 + 快档绿 + **一次全量档**绿（打包族消费这份 DLL / home，结果是它判的）
- [ ] 验收：受影响的模块单独跑并贴 `[RESULT]`：`test_02_python_pin`、`test_01_python_home`、`test_02_python_embed`、`test_tools_mise_build`、`test_tools_mise_test`、`test_86_deterministic_relink`
- [ ] 反证（每条贴原始输出）：① 把推导改成"问环境里排第一的 `python`"⇒ 必须能在**干净 PATH 顺序**下被看出差别（这正是下面"否掉的路线"里实测到的那种错法）；② 显式别系列前缀 ⇒ 红；③ `[tools] python` 改成 3.13 ⇒ `test_02_python_pin` 红
- [ ] 票面记**有意接受的后果**：dev build 烘的 `MMDM_PYTHON_HOME` 与抄到 exe 旁的 `python3*.dll` 会跟着换前缀（`src/cli/CMakeLists.txt:22-43`、`src/gui/CMakeLists.txt:58-61`）
- [ ] 票面记**换缓存**：`test_86_deterministic_relink.py` 从 CMake cache 里读 `MMDM_PYTHON_ROOT` ⇒ 换前缀后**旧的 `build/` 缓存**会让它读到旧值；要么清 configure，要么在验收里说明

## 为什么

现状：`mise.toml` 的 `[env]` 里写死 `C:\Users\korac\AppData\Local\Programs\Python\Python314` —— 那是**机器 + 用户**相关的路径，躺在**被跟踪**的配置里；它与 `[tools] python = "3.14"` 是同一条约束的两份声明。`.scratch/python-pin/issues/01-pin-is-a-series.md` 已经决定契约是**系列**（`PIN_SERIES = "3.14"`），所以"具体哪一份 3.14 安装"本来就不该由配置钉死。

顺带：本票落地后，跑测试的那个解释器变成 mise 的 3.14.7，于是 `test_01_python_home` 的 staged `Lib/` 少掉 `Lib/test`（11067 → 1837 文件），那一条从 74.4s 掉到 ~19s 量级 ⇒ 快档地板约 −5~7s。**这是副作用，不是本票的理由**。

## 试过并否掉的路线：在 `mise.toml` 里用模板解析（原始证据）

- ✅ **`[env]` 的 Tera 模板能用**，`${VAR:-{{ … }}}` 嵌套也能用，且**显式环境变量优先**：`T = "${PROBE_UNSET:-{{ exec(command='python probe.py') }}"` ⇒ 不给 `PROBE_UNSET` 时模板生效（`rc=0`）；给了 ⇒ `export T='explicit-value'`。
- ❌ **`exec('mise where python')` 会挂住**：mise 为了回答这个问题要渲染配置，等于 mise 在自己的渲染期里再调一次 mise。实测 >8 分钟不返回；杀掉时盘上那份配置还停在 T4 那一条，并留下两个僵住的 `mise.exe`。**这条路线直接排除。**
- ❌ **`exec('python …')` 看到的是 mise 启动前的进程环境**（mise 文档原话："`exec()` observes the process environment"）。在本机它解析到 `C:\Users\korac\AppData\Local\Programs\Python\Python314` —— **正是本票要删掉的那条路径**。对照实测：`mise env` 的 PATH 里 mise 的 3.14.7 排在 `Programs\Python\Python314` **前面**，`mise exec -- python -c "import sys;print(sys.executable)"` 也解析到 `…\mise\installs\python\3.14.7\python.exe`。
- ⚠️ Windows 上 `exec()` 的输出第一行是 cmd.exe 的 `Active code page: 65001`，值必须 `{{ … | trim | split(pat="\n") | last }}` 才干净（TOML 与 Tera 的引号嵌套很容易写坏 —— 试的时候写坏过两次）。

**结论**：模板路线**问不到 mise**（它能问到的只是"环境里恰好排第一的那个 `python`"），所以推导必须放在 mise 自己会解析的地方 —— 任务的 `sys.executable`。

## 边界

- 不动 `tools/verify_python_pin.py` 的 `PIN_SERIES`；不动 `cmake/mmdm_python.cmake` 的断言；**不换系列**。
- 不碰打包那条线（便携包用官方 embeddable 归档，见 `tools/python_embed.py`），也不碰 `tools/fetch_python_embed.py` / `MMDM_PYTHON_EMBED_ZIP`。
- `.scratch/python-pin/issues/01-*.md` 里点名的 `tools/build.bat:70` 与 `tools/test.bat` **今天都不存在**（核过：MISSING；`cmake/mmdm_python.cmake` 与 `tools/verify_python_pin.py` 在）：那条票的入口描述是迁移到 mise **之前**的历史，本票只沿用它"契约是系列"的决定。
