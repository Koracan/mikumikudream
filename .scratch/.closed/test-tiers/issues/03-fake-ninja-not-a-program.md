# 假工具链里的 ninja.exe 不许交给系统加载器（自检档弹「不支持的 16 位应用程序」）

Status: resolved（代码已改并跑绿；待提交）

## 症状

`mise run test --tier self-test` 跑到 `tests/test_tools_mise_test.py` 时桌面弹出一个模态框：标题
「不支持的 16 位应用程序」，正文点名
`\?\C:\Users\<user>\AppData\Local\Temp\mmdm-mise-test\stale-nobuild\bin\ninja.exe`。

## 根因

- 夹具 `tests/test_tools_mise_test.py` 的 `make_fake_repo()` 往 `bin/ninja.exe`（与 `bin/cl.exe`）
  写的是文本文件，`entry_env()` 把 `MMDM_NINJA` 指向它。这条链里它们只需要**在盘上**（工具链那一眼）。
- `TestNoBuildDoesNotEatTheGuardTest` 故意用**真 runner**（stub 不判陈旧，问它等于没问），而真
  runner 的陈旧守卫要问构建图：`tests/run_all.py` 的 `check_stale_binary()` → `BuildGraph._run()`
  → `subprocess.run([$MMDM_NINJA, "-C", <build>, "-t", "inputs", "mmdm.exe"])`。
- 于是那份文本被交给 Windows 加载器：Wow64 层拒收（Application 日志 / 提供程序
  `Wow64 Emulation Layer` / ID 1109，正文与弹框逐字相同）并弹出模态框；此时才由 `subprocess`
  拿到 `OSError WinError 216`。
- 每次整跑恰好两次 spawn（stale-nobuild 与 fresh-nobuild 各一次），历史上每次跑到该模块的整跑
  都在事件日志里留下两条（17:11 / 17:18 / 17:23 / 17:26 / 17:35 / 18:13 各一对）。
- 同类副作用 `b50f301` 已经修过一次（假的 `python.exe` 被真的去起，整跑挂在那儿等人点确定）。

## 修法

1. `tests/run_all.py`：新增 `can_be_started()`（Windows 上「能起」= 有 MZ 映像头，**或**是
   `.cmd/.bat` 脚本 —— 脚本不是映像但 Windows 的 `CreateProcess` 会拿 cmd 去读它，所以两者都
   放行），`BuildGraph._run()` 在起 ninja 之前先判这一眼；不是能起的程序就**点名拒绝**、记进
   `tried`，守卫照旧落到 conservative 判词。理由与 `tools/pinned_python.py` 的
   `is_a_windows_image()` 同源（那边判解释器，这边判 ninja）。
2. 夹具：`tests/test_tools_mise_test.py` 与 `tests/test_tools_mise_build.py` 里那两份假
   `ninja.exe`/`cl.exe` 的内容改成自述句，并写明它们只被「在盘上」那一眼消费、谁都不许起它们。

## 判据

- 反证：`tests/test_run_all_stale_guard.py` 的
  `PerBinaryStaleGuardTest.test_a_ninja_that_is_not_a_program_is_refused_by_name_and_never_started`
  —— 判词必须点名 `not a program that can be started`，且**不许**出现加载器那句
  `cannot run it` / `WinError`（出现即「真的交给了加载器」= 弹框）。
- 正控：同模块 `PerBinaryStaleGuardTest.test_a_cmd_fake_ninja_is_still_started_because_cmd_can_run_scripts`
  —— `.cmd` 替身照旧被起、照旧走 graph 模式（否则整条构建图家族会被这一判一起拒掉）。
- `tests/test_tools_mise_test.py` 那两条用真 runner 的用例各补两句：同一条性质在这里当场判着
  （陈旧臂判 `[FAIL]` 判词，对照臂判结果文件头部的 `stale =` 行）。

## 证据

- 红（改 `tests/run_all.py` 之前、新判据先落地）：
  `AssertionError: 'not a program that can be started' not found in '...build graph tried: ...ninja.exe -C ... -t inputs mmdm.exe | cannot run it: [WinError 216] 该版本的 %1 与你运行的 Windows 版本不兼容...'`
- 绿（改之后）：`python tests/test_tools_mise_test.py` → `Ran 32 tests ... OK`；
  `python tests/test_run_all_stale_guard.py` → `Ran 25 tests ... OK`；
  `mise run test --tier self-test --no-build` → `[RESULT] passed 198, failed 0`，
  结果文件 `build/test-results/20261006T104935Z-self-test-j8.txt`（新增两条用例各 `status=pass`）。
- 事件日志：整档前后 `Wow64 Emulation Layer` 事件计数 51 → 51（改之前每次跑到该模块 +2）。
- 修好之后夹具那条链的原话（`[FAIL]` 判词里点名拒绝，不再有加载器的 `WinError 216`）：
  `graph_status=unavailable cannot run ninja (ninja is not a program that can be started: ...\bin\ninja.exe (it has neither a Windows image header nor a .cmd/.bat body; it is refused here instead of being started, because handing it to the system loader puts a modal dialog in the middle of an unattended run))`

## Comments

- 待提交：四个文件（`tests/run_all.py` + 三个判据/夹具文件）。
- 同一个地雷在 `tests/test_tools_mise_build.py` 里也存在（今天没触发：那条链只把 ninja 的路径当
  `-DCMAKE_MAKE_PROGRAM` 交给假 cmake，没人起它）；它的夹具注释与本修法一起改齐。
