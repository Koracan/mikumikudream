# Qt GUI

本文件只讲环境与构建：实现看 `src/`，判据看 `tests/`，指导思想在 `docs/adr/`。

## 0. pin

Qt 的版本、arch、archives、modules 与 aqtinstall 的 commit 只有一份 —— `tools/runtime/verify_qt.py`。装用
`mise run fetch_qt`（装到仓库根的 `.local/qt`；已装且校验通过就跳过；给了 `MMDM_QT_ROOT` 就只校验那一份，不另装也不回落），Python 绑定用
`mise run fetch_pyside6`：版本就是 Qt 的 pin，ABI 必须 abi3。

pin 之外读不出来的两条：Linux 那一份多一个 `icu` 归档（那一份 Qt 链 ICU 73，发行版给的是更高的 soname）；
`qtshadertools` 只能走 aqt 的 `--modules`，构建期的 qsb 靠它。

## 1. 构建

- `MMDM_QT_ROOT` 未设或空串 = 默认按主检出的 `.local/qt` 自动定位；那里也没有就是一次没有 GUI 的构建，rc 0。
  显式指到不存在的目录、或存在但校验不过，都是 configure 红 —— 不回落，也不退化成跳过。
- `MMDM_GUI_OFF=1` 点名这一次不要 GUI。
- 开发构建与便携构建是同一扇窗 `build/mmdm_gui.exe`，包里也是这个名字。Windows 上两者都另有一个双击入口
  （`build/mmdm_launcher.exe`，包内叫 `MikuMikuDream.exe`，见 `src/launcher`）：它只把命令行原样交给窗口，以
  `CREATE_NO_WINDOW` 起它然后立刻退出，所以它自己既不带 stdout 也不带退出码。
- `mmdm_gui` 用 `src/gui/pch.h` 预编译 Qt 与标准头；该头只放系统头，不放 import 或项目头。

## 2. 跑

Windows 上 Qt 的 DLL 从 `<root>/bin` 来，所以运行前要把它放进 `PATH`（Linux 不需要）。flag 与用法文本的唯一来源
是 `--help`；窗口能做什么由算子回答 —— `build/mmdm_gui python -` 从标准输入读一段脚本。无头机器不需要显示：
`QT_QPA_PLATFORM` 为空时进程自己设 `offscreen`。

## 3. 界面语言

界面文本走 `i18n/catalog.tsv`（唯一来源；格式、回落链与两个环境变量在 `src/gui/language.cpp`），构建把它部署到
exe 同级。目录说明不了的两件：v1 不翻译 Qt 自带控件的字符串；帮助、诊断、报告与端口结论是接口文本，不进目录。
判据读界面文案一律读稳定读数（objectName / 布尔 / 键名 / 计数）或从目录读，`src/` 下的 CJK 字面量由
`scripts/lint/source_hygiene.py` 扫。

## 4. 校验

    python tools/runtime/verify_qt.py [--root <Qt 安装根>]
    python tools/runtime/verify_pyside6.py --root $MMDM_PYTHON_ROOT

不写 `--root` 就用 `$MMDM_QT_ROOT`，再没有就用自动位置。rc 0 通过、2 校验不过、3 用法错或没有 Qt；
`--self-test` 把每条反证真跑一遍。构建期由 `cmake/mmdm_qt.cmake` 调用，非 0 即
`FATAL_ERROR`。
