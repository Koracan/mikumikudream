# 03: Qt 部署白名单与版本校验

**What to build:** 只把**真正需要**的 Qt 运行库与插件放进包，并且钉住版本。

**Blocked by:** None (can start immediately)

**Status:** 已实施（落地记录见 Comments）

- [x] 用 `windeployqt` 取候选，但按**白名单**收：Qt6Core/Gui/Widgets/Network + `platforms/`、`styles/`、`imageformats/`、`generic/`、`tls/`、`networkinformation/`
- [x] **不收** `sqldrivers/`、translations；也不收 `dxcompiler.dll`（Qt 安装里没有它，实测）
- [x] Qt 版本（`6.11.2`）在打包时被校验，并在包内清单里记录
- [x] 断言：包里每个 Qt DLL 都能被 `dumpbin /dependents` 的传递闭包覆盖（缺一个就点名）
- [x] 反证：从白名单里删掉 `platforms/qwindows.dll` ⇒ 验收必须红

## Comments

**落地**：tools/deploy_qt.py（白名单收集 + 与 windeployqt **双向**核对 + 导入表闭包 + 「CLI 不链 Qt」的判据）、
白名单的唯一来源 tools/portable_common.py、tests/test_03_qt_whitelist.py。

**实测数字**：windeployqt --dry-run --list relative 列 14 条；我们收 14 条（4 个运行库 + 10 个插件）；
不收的有理由的 1 条（dxcompiler.dll）。

★ **实测踩到的大坑：白名单少了一个平台插件，装出来的包起不来** ★
只收 platforms/qwindows.dll 时，净化环境里的无头 GUI 直接死：
    qt.qpa.plugin: Could not find the Qt platform plugin "offscreen" in ""
    This application failed to start because no Qt platform plugin could be initialized.
    Available platform plugins are: windows.
本仓 GUI 在 QT_QPA_PLATFORM 为空时**自己**设 offscreen（src/gui/main.cpp 的票 12 决定），而票 09 的
验收正是无头出图；docs/build/qt-gui.md 第 158 行也早写了「无头自检要用的 platforms/qoffscreen.dll」。
而 windeployqt **不会列它**（它只列默认平台那一个）⇒ 白名单必须能比部署工具多，**但多出来的每一条
都要在 QT_EXTRA 里写清理由**，交叉核对要认这件事（早退条件也要扣掉它 —— 一开始没扣，于是 rc=2
却**一行 [FAIL] 都没有**，最难查的那种红）。

**判据的四处会红**：白名单里多一个没人解释的名字 / windeployqt 列了一个没处去的名字 /
删掉 platforms/qwindows.dll / 导入表闭包里出现一个既不在包里也不是系统的 DLL。

**反证的原始输出**：
    [OK ] 双向核对通过：白名单 14 条（其中 1 条由 QT_EXTRA 说明为什么 windeployqt 不列它）；
          候选里其余 1 条都在 QT_DROPPED 里有理由
    [FAIL] 白名单里的 Qt6Bogus.dll 没被 windeployqt 列出来，而且 QT_EXTRA 里也没有理由 ...
    [FAIL] windeployqt 列了 dxcompiler.dll，而它既不在白名单、也不在 QT_DROPPED 里 ...
    [OK] CLI 不链 Qt：windeployqt 明说 mmdm.exe 不是 Qt 程序（两个 exe 分开留着的理由成立）
行为那条反证（删 qoffscreen.dll ⇒ 无头 GUI 跑不起来）在 tests/test_06_portable_package.py 里。
