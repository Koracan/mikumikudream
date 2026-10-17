# CPython 的来源：pin 是系列，前缀由 mise 解析

**Status:** ready-for-agent

## Problem Statement

本仓"用哪个 CPython"今天有**两处**声明：

- `mise.toml` 的 `[tools] python = "3.14"`：mise 给任务的那个解释器。
- `mise.toml` 的 `[env] MMDM_PYTHON_ROOT`：默认值是 `C:\Users\korac\AppData\Local\Programs\Python\Python314` —— 一条**机器 + 用户**相关的绝对路径，躺在**被跟踪**的配置里。

第二处不只给测试用。它同时决定三件事：**构建**烘进 exe 的 `MMDM_PYTHON_HOME`（`src/cli/CMakeLists.txt:22-43`、`src/gui/CMakeLists.txt:58-61`，里面找不到 `python3*.dll` 就 `FATAL_ERROR`）、**抄到 exe 旁边的那几份 DLL**、以及**跑整份 suite 的解释器**（`mise-tasks/test.py:192` 用 `pinned_python.check()`，它的缺省根就是 `tools/pinned_python.py:46` 读的这个变量）。三者跟着同一条写死的路径走。

`.scratch/python-pin/issues/01-pin-is-a-series.md` 已经决定：契约是**系列**（`PIN_SERIES = "3.14"`），patch 随便。既然任何一份 3.14 安装都合格，"具体哪一份"就不该由配置钉死 —— 钉死它只带来两件事：换一台机器 / 换一个用户要改**被跟踪**的文件；以及"仓库用的 python"永远有两个可能不同的答案（PATH 上是 mise 的 3.14.7，构建烘的是另一份）。

实测两份前缀都是完整可链接的安装（`libs/python314.lib`、`python3.dll`、`python314.dll`、`Lib/`、`include/` 齐全），差别只在体量：`Programs\...\Python314` 的 `Lib/` 11067 个文件，mise 那份 1837 个 —— 差的**全部**是 CPython 自己的测试套件 `Lib/test`（两棵 `Lib` 的顶层项 192 vs 191，唯一的差就是 `test`）。

## Solution

`mise.toml` 改**一行**，默认值由 mise 自己解析：

```toml
[env]
MMDM_PYTHON_ROOT = { value = "${MMDM_PYTHON_ROOT:-{{ tools.python.path }}}", tools = true }
```

- `tools = true` 是 mise 的"**这个值在工具解析之后再求值**"（文档 `docs/environments/index.md` 的 "Resolve values after tools"）。不加它，模板看到的是 mise 启动**之前**的进程环境。
- 显式给 `MMDM_PYTHON_ROOT` 仍然优先 —— 假仓库那两条判据（`test_tools_mise_build.py` / `test_tools_mise_test.py` 用各自的 `PYTHON_PREFIX` 驱动入口）靠这条。
- **零代码改动**：`tools/pinned_python.py`、`mise-tasks/build.py`、`mise-tasks/test.py` 继续从环境变量读根。

## User Stories

1. 作为新克隆这个仓库的人，我想让 `mise run build` / `mise run test` 在我不改任何被跟踪文件的前提下直接能跑，这样"这仓库用哪个 python"不是我必须先猜的事。
2. 作为审阅者，我想让"仓库用的 python"只有**一处**来源（mise 的 `[tools] python`），这样两份声明不会各自漂。
3. 作为维护 pin 的人，我想让这条改动**不放松**任何仍然要钉的东西（系列、ABI 系列、架构），因为"前缀从哪来"与"契约是什么"是两件事。
4. 作为跑测试的人，我想让整份 suite 的解释器就是 mise 给的那份，这样"PATH 上的 python"与"构建烘进去的 python"不再可能是两个 patch。
5. 作为维护构建的人，我想让"工具 python 没装"在渲染期就报错并点名，而不是悄悄回落到一条写死的路径。
6. 作为写判据的人，我想让 `mise.toml` 里那条声明仍然**被断言**（键还在、默认值不再是一个机器路径），这样这次的意图有牙。
7. 作为审阅者，我想让"试过并否掉的路线"（`exec('mise …')` 会挂住、`exec('python …')` 看到的是启动前的环境）留在票面与 spec 里，这样下一个人不会再走一遍。
8. 作为在同一台机器上跑别的 checkout 的人，我想让这次只动 `mise.toml` 一行与一条判据，这样别的 feature 的结论不会被牵连。
9. 作为未来的自己，我想让这次**有意接受的后果**写下来（dev build 烘的 home 与抄到 exe 旁的 DLL 会跟着换），这样它不会被当成"免费的一行"。

## Implementation Decisions

- 默认值的**来源**是 mise 的工具解析（`{{ tools.python.path }}`）—— 不是 shell（`exec`）、不是代码里的推导、也不是 `MISE_*` 变量（实测 mise 一个 `MISE_*` 都不导出）。
- 值写成 map（`{ value = …, tools = true }`）而不是裸字符串：`tools = true` 是这次改动的**全部机制**，它必须挂在同一个值上。`env._.path` 的 `{ path = … }` 形式是往 PATH 加目录，不是这个用途。
- **键留在原处**：`tests/test_02_python_pin.py:208-218` 钉着"默认前缀只准声明在 `mise.toml` 的 `[env]`，别处只许读"；它的正则 `^MMDM_PYTHON_ROOT = ` 对新写法仍然匹配（值从裸字符串变 map 不影响），要**有意**补上"默认是推导的、不出现机器路径"。
- **"声明的默认值"这根针没有了**：`tools/check_portable.py::declared_python_root` 今天去 `mise.toml` 里解析那条声明的默认值，当作"包里不许出现构建机路径"的针之一（`local_needles()`），消费者是 `tests/test_06_portable_package.py:455` 与 `check_portable.py --self-test` 的反证②。新写法下默认值不再是路径 ⇒ 这根针改由**环境**提供（`tools/portable_common.py:424` 已经在收 `$MMDM_PYTHON_ROOT`），并且**不许**在拿不到的时候悄悄少一根针。这是本 spec 唯一一处"改一行会波及全量档"的地方，必须有意处理。
- **不动** `tools/verify_python_pin.py` 的 `PIN_SERIES`；不动 `cmake/mmdm_python.cmake` 的断言；不换系列。
- **有意接受的后果**：dev build 烘的 `MMDM_PYTHON_HOME` 与抄到 exe 旁的 `python3*.dll` 跟着换前缀（打包族判据在判这件事，所以验收含一次全量档）。
- **新的失败模式**（比今天好，但要写明）：工具 python 不在盘上时 mise 在渲染期就报错，而不是回落到一条写死的路径。
- **缓存**：`test_86_deterministic_relink.py` 从 CMake cache 读 `MMDM_PYTHON_ROOT` ⇒ 换前缀后旧的 `build/` 缓存会让它读到旧值；要么清 configure，要么在回报里说明。
- **ADR 不需要动**：这是工具链来源的口径（与票 01 同样的理由：不改产品语义，也不改"便携构建不烘机器路径"那条 —— 那条仍由便携打包线保证）。
- 顺带收益（**不是**本 spec 的理由）：suite 从此跑在 mise 的 3.14.7 上 ⇒ `test_01_python_home` staged 的 `Lib/` 少掉 `Lib/test` ⇒ 快档地板约 −5~7s。

## Testing Decisions

- **三条缝**：
  1. **真 mise + 真构建**：`env -u MMDM_PYTHON_ROOT mise run build`（configure 阶段的 pin 校验必须过），以及 `mise env` 里那个值本身。
  2. **既有判据**：`tests/test_02_python_pin.py`（声明的形状 + 系列）。
  3. **受影响的模块**：`test_01_python_home`、`test_02_python_embed`、`test_tools_mise_build`、`test_tools_mise_test`、`test_86_deterministic_relink`。
- **反证（每条都要能红，并贴原始输出）**：① 显式给一个**别系列**前缀 ⇒ 构建红；② 把 `tools = true` 去掉 ⇒ 值变空/变错（证明机制不是碰巧）；③ `[tools] python` 的规格改成别的系列 ⇒ `test_02_python_pin` 红。
- **限制（诚实写出来）**：假仓库那套夹具**测不到** mise 的工具解析 —— 判据只能钉"声明还在、默认不再是一个机器路径"，真正的证明是干净环境下的真构建与整跑，所以本 spec 的验收以"跑"为主。

## Out of Scope

- 打包那条线：便携包随附的是官方 embeddable 归档（`tools/python_embed.py`）；`tools/fetch_python_embed.*` 与 `MMDM_PYTHON_EMBED_ZIP` 不动。
- `PIN_SERIES` 本身、以及"顺手把系列换个号"：票 01 已定，本 spec 一个字不动。
- 在代码里推导前缀（例如让 `tools/pinned_python.py` 回落到 `sys.executable`）：模板路线既然成立，就不引入第二处实现。
- 给 `MMDM_PYTHON_ROOT` 改名或把整族 `MMDM_*` 变量重排。
- 别的 feature 票面里仍按旧口径写的 pin 说法（票 01 的评论点过名）：本 spec 只记着，不收编。
- 清理 `.scratch/python-pin/issues/01-*.md` 里已不存在的入口（`tools/build.bat` / `tools/test.bat`）的表述 —— 按 issue-tracker 的规矩"resolved 的票只用来记历史，不要拿它当决策依据"。

## Further Notes

- **实测（仓库外的干净目录，避免父目录 `mise.toml` 干扰）**：不显式给值 ⇒ `export MMDM_PYTHON_ROOT='C:\Users\korac\AppData\Local\mise\installs\python\3.14.7'`（单个反斜杠，CMake 直接用）；显式给值 ⇒ `export MMDM_PYTHON_ROOT='C:/explicit/probe'`。`{{ tools.python }}` 渲染成 `{"path": "…\\mise\\installs\\python\\3.14.7", "version": "3.14.7"}`。
- **试过并否掉的路线**：`{{ exec(command='mise where python') }}` 会挂住（mise 在自己渲染期里再调一次 mise，>8 分钟不返回，留下两个僵住的 `mise.exe`）；`{{ exec(command='python …') }}` 在**不加** `tools = true` 时看到的是 mise 启动前的进程环境 ⇒ 解析到 `…\Programs\Python\Python314`，正是要删的那条；Windows 上 `exec()` 输出的第一行是 cmd.exe 的 `Active code page: 65001`，要 `| trim | split(pat="\n") | last` 才干净（TOML/Tera 的引号嵌套很容易写坏）。
- **`MISE_PYTHON_HOME` 不存在**：实测 `mise env` 一个 `MISE_*` 都不导出。想拿工具路径只有 `{{ tools.<tool>.path }}` 这一条（且必须在 `tools = true` 之下）。
- **票单**：01（pin = 系列，已并进 master）；02（本 spec 的落地票：默认前缀由 mise 解析）。
- **嵌套工作树会继承主检出的那条声明**（判官实测）：仓库内的工作树会加载父目录的 `mise.toml`，而 `${VAR:-…}` 读的是**环境** —— 父那份一旦进了环境，子的默认值就不生效。这条只在 master 还是旧字面量时才是问题（master 落地后父那份解析出来就是同一个值，自愈），但含义是：**本票的"值"与"构建"证据必须在没有父配置的地方测**；而把工作树挪出仓库**不是通用解法**（`tests/test_28_gui_screenshot.py` 依赖 `.dsh` 祖先链，会被打断）。
