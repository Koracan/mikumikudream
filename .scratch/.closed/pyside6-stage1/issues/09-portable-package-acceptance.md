# 09: 便携包验收

**What to build:** 在一台剥掉 PATH 上 Qt 与 Python、清空 MMDM_* 的机器上，解压出来的便携包能打开菜单命令、弹出原生对话框并完成会话写入；包内 Qt 与 PySide6 是同一版本。

**Blocked by:** 01, 02, 08

**Status:** done

- [x] 包内的 mmdm_gui 能 import PySide6 并报告 6.11.2。
- [x] 包内跑一条替换了对话框的菜单命令，会话与文件结果与开发版一致。
- [x] 原生模态开着时端口与键位表让路；离屏跑不挂。
- [x] manifest 与许可含 PySide6/shiboken，包内 Qt 与 PySide6 版本一致。

## 落地

- `4f28c9f5` 加了 `tests/test_17_packaged_menu_row.py`：把包内那份 GUI 当作自己的数据根，用同一段驱动、同一个替换缝跑保存行，与开发版逐格对上——同一个对话框、同一个 `save_project`、同一份工程字节（sha256 相同，723 B）。
- 整档：在该提交上 338/338 绿；基线 `040a86e4` 的 307 例一条不少、全绿，新增 31 例全落在本批新模块（104/105/106/107/108/109/17）。本批最终主干（并入 Stage 2 的 03 之后）为 345/345，自检档 387/387，`mise run pack` 绿（354 项）。
- 净化环境（解开 zip 到仓库外、`PATH` 只留系统目录、`MMDM_*` 清空、cwd 在包外）：CLI `--version` / `--python-info`（`python home source: portable`）/ `--data-dir` 全绿；GUI 起窗口、`[PORT]` 与端口文件一致、`run_script` 答 ok；包内 exe 报 PySide6 6.11.2、`QLibraryInfo` 在包内；包内菜单行与开发版结果相同（差异为零）；原生模态把端口挡住 5.021 s、框关掉 29 ms 后被答；离屏菜单命令 1.94 s 返回、两句话、退出码 0；manifest 的 `qt.version` 与 `pyside6.version` 都是 6.11.2、`abi3`，`licenses/` 有 PySide6 与 shiboken6 两份。
- Out of Scope 逐条核过：Stage 2 那一块当时还没做（QML 菜单、`commands` 对象、`@mmdm.command`），插件面板与 Python 定义的 QML 类型、通用桥没有，`close_window` / `screenshot` / `time_*` 都还在（`close_window` 在 Stage 2 的 03 之后不再被引用），Linux 未验，外壳仍是 QML 不是 QWidget。
- 它报的三处发现都已在主干修掉：`test_108` 的裸 `hashlib.sha256`（票 07 带来，Stage 2/03 就地修）、`test_104` 在源码树里留 `__pycache__`（导入前关掉字节码写入）、六个产品已不再读的注入名还留在判据支持表里（删掉）。
