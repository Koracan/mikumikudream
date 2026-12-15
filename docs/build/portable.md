# 便携包

## 打包

    mise run pack

`mise run pack` 依次做便携构建、普通 Python 安装与归档；只构建不归档用 `mise run portable-build`。产物落在
`build/dist/`（被 `.gitignore` 覆盖）：

    MikuMikuDream-<版本>-<平台>-portable\              包目录，解压即用
    MikuMikuDream-<版本>-<平台>-portable.<扩展名>      单根归档，根里只有同名目录

发布工作流手动触发：输入的 `v<版本>` 必须等于顶层 `CMakeLists.txt` 的 `project(... VERSION ...)`；Windows 与
Linux 各自出便携包与最小包（见 `minimal.md`）、各跑 `full` 与 `self-test` 两档，两边都绿才把归档挂到同名
GitHub Release。Linux 固定在 `ubuntu-24.04`：归档承诺的 glibc 与 ICU 底线就是那一档。

## 布局理由

Windows 包根放三个程序与 VC++ 运行库；Qt 动态库与插件在 `lib/`，应用插件在 `plugins/`，QML 在 `qml/`，
CPython 整个在 `python/`（含两个 `python3XX.dll` 与 `python.exe`），钉住的 pip 解包在 `python_vendor/`；
`qt.conf` 两个平台都写，指向 `lib/` 与 `qml/`。

Windows 加载器默认从 exe 旁边找库，所以便携构建的两个 exe 在应用清单里声明对 `lib` 与 `python` 两个私有程序集的
依赖，加载器改去同名目录里解析那批文件名；两份 `<目录>.manifest` 逐条列出可从该目录解析的名字，依赖两侧都不写
`processorArchitecture`（写一侧就 14001）。这两个目录名是承重的：改它要同时改便携构建的依赖声明与打包器生成的
两份清单。构建树里没有这两个目录，所以那两份便携 exe 在构建树里起不来，出口读数从装好的包目录里取。

数据落点：解到可写位置时数据在 exe 旁；不可写位置（Program Files、只读介质）落到
`%LOCALAPPDATA%\MikuMikuDream`，同时发一条可见的 `[WARN]`，rc 仍是 0。`mmdm.exe --data-dir` 打印模式、数据根
与四个子目录；逃生口是 `$MMDM_DATA_DIR` 与 `$MMDM_DATA_MODE`。

## 验收

`mise run test --tier full` 在包外净化环境验证真实归档：把归档解到仓库外，剥掉 `PATH` 上的 Qt / Python，
清空所有 `MMDM_*`，cwd 定在包外，再验 CLI、GUI、Python 绑定、stub 解释器、窗口路径、控制端口与无窗口宿主。

## 平台义务

- 取回：Qt、PySide6 / shiboken6、CPython 都固定版本并核对校验；Qt 与绑定版本一致。
- Qt 与 PySide6 / shiboken6：LGPL-3.0-only，许可正文与源码获取途径随包。
- CPython：embeddable 3.14，身份是它自己的 sha256；包内解释器关掉用户站，不 import 机器上装的东西。
- pip：钉住官方 wheel（文件名、大小与 sha256 在 `tools/runtime/pip_wheels.py`），取回时核对哈希，解包为
  `python_vendor/` 并核对入口与许可文件；MIT，正文与 `pip/_vendor` 自带组件的许可随包，`mmdm pip` 只用这一份。
- VC++ 运行库：Windows app-local 部署（取自 `VC\redist`，不许修改），全包每个名字恰好一份；没有安装器，换
  工具链要重新取一份并重跑打包与验收。Linux 不塞运行库，由发行版提供。
- Linux 底线：glibc、libstdc++、libxcb-*、libxkbcommon-x11、libxcb-cursor0、fontconfig/freetype、libGL，以及
  ICU 74（nanoem 用系统那份；Qt 自带 ICU 73 随包走，两条 ABI 互不相干）。
