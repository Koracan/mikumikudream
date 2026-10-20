# 17: 窗口程序起不来平台插件时要自己报一句并退出，不许挂在一个消息框上

**What to build:** `mmdm_gui.exe` 在 `QT_QPA_PLATFORM` 指着一个起不来的平台时，今天走的是 Qt 自己的致命路径：它弹一个原生消息框（标题 `mmdm_gui`，正文 "This application failed to start because no Qt platform plugin could be initialized..."）然后**等人点确定**。两个后果：一、用户双击一个装坏的版本时看到的是一个要人手动关掉的框，不是一句解释；二、测试机器上任何重定向了 stdout/stderr 的子进程都看不见控制台，于是那个框一直等下去，整块判据永远不结束（运行器的停滞检测 360 秒后把 30 条判据记成未判定，整跑没有判词）。

改成：建 Qt 应用之前先看 `QT_QPA_PLATFORM`（以及插件目录里有没有对应的 `q<name>.dll`），认不出就自己打一句（英文，点名它要的平台与它找过的目录）并以非零码退出，绝不进 Qt 的致命路径。命令行那一半与窗口那一半用同一句话。

**Blocked by:** 无

**Status:** done（分支 `fix/the-window-program-refuses-a-broken-platform`；读数见下面的 Comments）

- [x] 反证：`QT_QPA_PLATFORM=no-such-platform-at-all` 下窗口程序立即退出（非零）并打出那句话，不出现任何窗口；把 stdout/stderr 重定向到管道也一样
- [x] 正控：正常平台下窗口程序照旧起来；`--api-json` 那一半的读数一个字节不变
- [x] `tests/test_128_two_python_exports.py` 里那条对照臂按新行为恢复：它读产品自己那句话（原来读的是"起不来"这件事，而那是 Qt 的致命路径，不是产品的行为）
- [x] 射程写清：它判的是"装坏的版本给出一句解释并退出"，不判 Qt 内部

## Comments

分支 fix/the-window-program-refuses-a-broken-platform（工作树 .dsh/wt/j18，未提交）。改动与读数如下。

### 0. 改了什么

- src/gui/platform_plugin.{h,cpp}（新）：platform_plugin_refusal() 读 QT_QPA_PLATFORM，按 Qt 自己的语法拆
  名字[:选项][;名字[:选项]…]，在 Qt 会找的目录里找 q<name>.dll —— QT_QPA_PLATFORM_PLUGIN_PATH 原样
  （QFactoryLoader 的 extra search path）、exe 目录 /platforms、QT_PLUGIN_PATH 每条 /platforms、
  QLibraryInfo::PluginsPath /platforms。一个都没找到就交回那一句话。
  use_offscreen_unless_overridden_or_stop() 是无头入口在建 QApplication 之前的那一句：没点名就先选 offscreen，
  再把同一句话交给 say_platform_refusal()；窗口那条路（runWindow）自己问同一句话并把退出码返回。
- src/gui/entry_commands.cpp / window_launch.cpp / window_probe.cpp / gizmo_cli.cpp：无头入口改呼上面那一句
  （gizmo 那两份手抄的 qputenv("QT_QPA_PLATFORM","offscreen") 一并收进同一处）；runWindow 在 plan_control_port()
  之前问平台，于是「拒绝了就什么都没做」照 ADR-0024 成立。
- 退出码复用既有的 2（kExitRefused，"it was refused: nothing was done"，ADR-0024）。没有新增码，所以 --help、
  api 文档、doc 侧那张退出码表一个字节没动；tests/test_84_api_json_exit.py 未改。
- tests/test_128_two_python_exports.py：对照臂按原来那条注恢复，读产品自己那句话（rc=2、点名平台、stdout 里没有
  [OK] gui smoke）；ledger 原来就记着这一跑 5 次窗口冷启，恢复后 window_cold_starts=5/5。
- tests/test_06_portable_package.py 的 proof_6 一行未改（删 platforms/qoffscreen.dll、等 rc != 0 与 "offscreen"）。

### 1. 反证：便携包（MikuMikuDream.exe，净化环境，cwd 在包外）

platforms/qoffscreen.dll 删掉，--smoke-test，stdout/stderr 在管道上（原始行）：

    === 2-missing-plugin-pipe | argv=['--smoke-test'] env.QT_QPA_PLATFORM=None | rc=2 elapsed=0.108s
      stdout[0:300]=''
      stderr[0:700]="[FAIL] the window program cannot start the Qt platform 'offscreen' (QT_QPA_PLATFORM): no platform plugin directory it searched has qoffscreen.dll (searched: C:\\Users\\korac\\AppData\\Local\\Temp\\t17-pkg-bkbh835k\\pkg\\platforms; C:\\Users\\korac\\AppData\\Local\\Temp\\t17-pkg-bkbh835k\\pkg\\plugins\\platforms); nothing was done\n"

同一件事，stdout/stderr 各自落在文件上（build/t17-err-3-missing-plugin-files.txt）：

    === 3-missing-plugin-files | argv=['--smoke-test'] env.QT_QPA_PLATFORM=None | rc=2 elapsed=0.126s
      stdout[0:300]=''
      stderr[0:700]="[FAIL] the window program cannot start the Qt platform 'offscreen' (QT_QPA_PLATFORM): no platform plugin directory it searched has qoffscreen.dll (searched: …\\pkg\\platforms; …\\pkg\\plugins\\platforms); nothing was done\n"

同一份包里点名一个不存在的平台：

    === 5-blind-platform-pipe | argv=['--smoke-test'] env.QT_QPA_PLATFORM='no-such-platform-at-all' | rc=2 elapsed=0.147s
      stdout[0:300]=''
      stderr[0:700]="[FAIL] the window program cannot start the Qt platform 'no-such-platform-at-all' (QT_QPA_PLATFORM): no platform plugin directory it searched has qno-such-platform-at-all.dll (…); nothing was done\n"

开发版（build/mmdm_gui.exe）同样三条：--smoke-test 下盲平台 rc=2 用时 0.084s（管道）/ 0.094s（文件）；
无参数的窗口那条路（双击的形状）在盲平台下 rc=2 用时 0.078s、stdout 为空。q<name>.dll 的两种 Qt 写法都试过：
"no-such-platform-at-all:fontengine=freetype" => rc=2 并点名 'no-such-platform-at-all'；
"no-such-platform-at-all;offscreen" => rc=0（第二个名字的插件在，照旧起来）；
"no-such-platform-at-all;also-missing" => rc=2 并同时点名两个名字。

### 2. 正控

    === 1-plugin-present-pipe | argv=['--smoke-test'] env.QT_QPA_PLATFORM=None | rc=0 elapsed=0.971s
      stdout='[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=15/15 …'

    === C-offscreen-smoke | argv=['--smoke-test'] QT_QPA_PLATFORM='offscreen' | rc=0 elapsed=0.989s
    === D-empty-smoke     | argv=['--smoke-test'] QT_QPA_PLATFORM=None         | rc=0 elapsed=1.022s
    === E-api-blind       | argv=['--api-json']   QT_QPA_PLATFORM='no-such-platform-at-all' | rc=0 elapsed=0.151s
    === F-api-offscreen   | argv=['--api-json']   QT_QPA_PLATFORM='offscreen'                | rc=0 elapsed=0.078s
    E.stdout == F.stdout => True（逐字节相同；--help / --version 也不建 QApplication，同样不问这一格）

### 3. 判据读数（原始行）

mise run test --no-build -j 4 --pattern test_06_portable_package.py --tier full

    [INFO] tier=pattern jobs=4 pattern=test_06_portable_package.py elapsed=83.4s perf=0
    [RESULT] passed 37, failed 0, errored 0, skipped 0, unknown 0
    [CASE] …test_proof_6_the_acceptance_is_not_blind_to_a_missing_plugin status=pass elapsed=0.487s
    [CASE] …test_proof_8_the_window_path_criterion_really_runs_the_binary status=pass elapsed=0.448s
    （读数：build/test-results/20261020T122657Z-pattern-j4.txt）

mise run test --no-build --pattern test_128_two_python_exports.py -j 1

    [INFO] tier=pattern jobs=1 pattern=test_128_two_python_exports.py elapsed=2.9s perf=0
    [RESULT] passed 30, failed 0, errored 0, skipped 0, unknown 0
    （读数：build/test-results/20261020T122714Z-pattern-j1.txt）

mise run test --no-build -j 6

    [INFO] tier=fast jobs=6 pattern=test_*.py elapsed=334.7s perf=1
    [RESULT] passed 2976, failed 0, errored 0, skipped 0, unknown 0
    （读数：build/test-results/20261020T123306Z-fast-j6.txt；perf=1 是既有的 test_02_vendor_verify 66.9s，
    主检出最近三份快档读数里同样有它）

mise run test --no-build --tier self-test -j 6

    [INFO] tier=self-test jobs=6 pattern=test_*.py elapsed=208.3s perf=0
    [RESULT] passed 442, failed 0, errored 0, skipped 0, unknown 0
    （读数：build/test-results/20261020T123702Z-self-test-j6.txt）

### 4. 射程与边界

- 它判的只有一件事：QT_QPA_PLATFORM 点名的平台，在 Qt 会搜的那几个目录里有没有 q<name>.dll。它不判 Qt 内部，
  也不判那个 DLL 能不能真的初始化 —— 一个坏掉的 qoffscreen.dll 仍会走到 Qt 那条路上（不在本票射程内）。
- 目录列表是 Qt 自己那几条（QT_QPA_PLATFORM_PLUGIN_PATH、exe 目录、QT_PLUGIN_PATH、QLibraryInfo 的插件目录）；
  便携包里 QLibraryInfo 自报的是包内 pkg\plugins，不是构建机的 Qt，所以删掉包里的 qoffscreen.dll 就是真的「找不到」。
- 空 QT_QPA_PLATFORM：无头入口按老规矩先选 offscreen，再看它是否在盘上；窗口那条路（双击）看的是 Qt 自己的
  缺省平台 windows。装好的版本行为一个字节不变；装坏的版本双击得到一句解释并以 2 退出，不再是一个等人点的框。
- 那句话是一行英文，点名的平台逐字出现（判据 grep 'offscreen'），并把找过的目录一条条列出来；命令行那一半与
  窗口那一半用的是同一处措辞（say_platform_refusal）。

### 5. 双击装坏的版本

用户双击一个 platforms 目录不全的安装：不再出现标题为 MikuMikuDream 的模态框「This application failed to start
because no Qt platform plugin could be initialized…」并一直等人点确定；程序在 0.2 秒内自己退出（码 2），stderr 上
是一行英文，点名它要起的平台（缺省是 windows）与它找过的每个目录。mmdm_gui.exe 是 console 子系统，双击会开一个
控制台窗口；进程退出时那个窗口随之关闭，所以这句话在终端里、在带日志的启动器里、在测试机器的管道/文件里可读。
