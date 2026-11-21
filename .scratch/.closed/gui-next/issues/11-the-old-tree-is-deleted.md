# 11: 收尾：删旧树，改回正名

**What to build:** 纯改名、零逻辑：删掉旧 GUI 目录、把新树改回正名、把链接目标与产物改回正名、把测试入口点名 GUI 的缺省值指回正名，全仓对 `next` 的命中归零（临时目录与票面除外）。改完之后的行为由它在改名前跑过的那一份读数与那一组截图作证。

**Blocked by:** 10

**Status:** done（读数在下面；一处分歧见「包追上了它装的那扇窗」）

- [x] 旧 GUI 目录删除，新树占据正名路径
- [x] 链接目标与产物改回正名，测试入口的缺省值指回正名
- [x] 全仓 `next` 命中归零（临时目录与票面除外）
- [x] 这一票的差异里没有任何逻辑改动（只有路径与名字）
- [x] 改名前最后一次七步交互与判据读数留在票面里

工作树 `.dsh/wt/r2/g11`，分支 `gui-next/11-the-old-tree-is-deleted`，基线 main `83fe3ef6`。
证据目录：改名前 `.dsh/scratch/gui-next/round2/g11-before/`，改名后 `…/g11-after/`。

## tech lead 补的约束（2026-11-17，票 10 与 hash 分支合并之后）

- **改名前先把读数收齐并进票面**：七步（两套 exe 各一遍，`EXITCODE`）、`--api-json`（改名前的逐字节拷贝与 sha256）、`--picture --canvas 756x543` 两例 sha256、`api-compare` 四行、`--self-test` rc、`hang_rate 5 3`、快档/full/`pack` 的条目数与字节数。改名之后**没有旧 exe 可比**，所以这些必须在改名前落进票面。
- **算子表是唯一的对外承诺**：`--api-json` 除了「前端名字/产物名」这类必然跟着改的字段，其余必须与改名前逐字节相同；`mmdm.api/*` 的号**不动**（形状没变，只是文件改了名）。把改名前后的 `--api-json` 差异逐行列出并解释每一条。
- **改名之后必须仍然**：视口像素逐字节等于基线（`7e45e55a…` / `8ad0c1cb…`，各 1,232,225 B）、七步 `EXITCODE: 0 (0x0)`、`--self-test` rc=0、`hang_rate 5 3` 0/5、`mise run test --tier fast` 与 `--tier full` 绿、`mise run lint` 绿。
- **`mise run pack` 里只能有一份 GUI**：`build/dist` 的条目数与字节数要与改名前一致（现在 261 条目 / 37,872,894 B，只有一份 GUI）。
- 符号仍留在 `mmdm::gui`；只有链接目标与产物带过 `next`，改名就是把它们收回去。`CMakeLists.txt`、`cmake/mmdm_qt.cmake`、`docs/build/qt-gui.md`、`tests/test_70_run_all_stale_guard.py`（它点名了两棵树）都在射程内。
- 「全仓 `next` 命中归零」的口径：`.scratch/**`（票面与证据）与 `docs/adr/**`（历史决定里提到「新树」的地方按需改，但 ADR 记的是当时的事实，不许为了消词去篡改）除外。

## 改名前（同一棵树上两套 exe 都在）

| 读数 | `build/mmdm_gui.exe`（旧 QWidget 树） | `build/mmdm_gui_next.exe`（新 QML 树） |
|---|---|---|
| 七步（真窗口，控制端口） | `EXITCODE: 0 (0x0)` | `EXITCODE: 0 (0x0)` |
| 窗口自己的 `screenshot` | `seven-old/window.png` 174,131 B | `seven-next/window.png` 374,638 B |
| `--api-json` | 189,216 B / 1882 行 / sha256 `421fc46916d07eb953e5aff0f5e6c01e0528f82e39a32e7a8c6a789a3157538c` | 189,195 B / 1882 行 / sha256 `8954ab1f746fe38d59b014ee42fc6b469190caa8d87a5292c05f981e799b21aa` |
| `--picture` 两例 | 旧树没有 `--canvas`：它自己的 offscreen 画布就是 756x543，`empty 7e45e55a…` / `posed 8ad0c1cb…`，各 1,232,225 B | `--canvas 756x543`：同上两条 sha256 与字节数，逐字节相同 |
| `--self-test` | rc=0（没有 publish 那一行：旧树没有投影发布） | rc=0；`[OK] gui publish: quiet_us=48 one_call_us=82 ten_calls_us=62` |
| `hang_rate.py <exe> 5 3` | 0/5（每轮 26 次调用全应答） | 0/5（同） |

- `api-compare` 四行（两套 exe）：`operators: old=114 new=114` / `missing in the new front end: 0` / `only in the new front end: 0` / `declared differently: 0`。
- 两套 `--api-json` 之间**只差一行**（`refresh_widgets` 的 `summary`：`re-read every widget of this window from the session and answer how many it refreshed` → `force one publish of this window and answer how many it has made`）。`api-compare` 不看 `summary`，所以它读的是 0；这一行是这一轮早先就有的差，不是这一票造成的。
- `mise run test --tier fast`：`cases=93 passed=93 failed=0`；`--tier full`：`cases=155 passed=155 failed=0`。
- `mise run pack`：261 entries、37,872,897 B、zip sha256 `b4a293f9…0af3b9`。（tech lead 记的 37,872,894 差 3 B；同一份清单、同一份构建，我这台机器上连续两次都是这个数。）

## 改名后（只剩 `build/mmdm_gui.exe`，sha256 `b5009ef899c2f300a7e76ea7a6d0e4fd44d114111e4d57bdef52501fc020c914`）

| 判据 | 读数 |
|---|---|
| 七步（真窗口） | `EXITCODE: 0 (0x0)`；`seven/window.png` 375,394 B |
| `--picture --canvas 756x543` | `empty 7e45e55a100c46d6dc4408f715aa05228283a73896e3ff5fec783780b3b18af7` 1,232,225 B；`posed 8ad0c1cb2379595a40c4d65d02e2713982223a48651cccf62d8a896b6977a1a8` 1,232,225 B —— 与基线逐字节相同 |
| `--api-json` | 189,195 B，sha256 `8954ab1f746fe38d59b014ee42fc6b469190caa8d87a5292c05f981e799b21aa` |
| `--self-test` | rc=0；`[OK] gui publish: quiet_us=48 one_call_us=84 ten_calls_us=59`；`[OK] gui self-test: no unpublished difference after 8 calls …` |
| `hang_rate.py build/mmdm_gui.exe 5 3` | 0/5（每轮 26 次调用全应答） |
| `mise run test --tier fast` | `cases=93 passed=93 failed=0` |
| `mise run test --tier full` | `cases=155 passed=155 failed=0` |
| `mise run lint` | 绿（rc=0） |
| `mise run pack` | 299 entries、36,060,309 B、zip sha256 `2ed7f8d3…46cbf82`；包内只有一份 GUI（`MikuMikuDream.exe`） |

`--api-json` 改名前后的差异：**零行**。改名后那份与改名前「新树」那份逐字节相同（`cmp` 通过），`schema` 仍是 `mmdm.api/3`，`version` 仍是 `0.1.0`，114 条算子一条不多一条不少。跟着产物名走的字串只出现在 `--help` / `--version` / 两条错误判词里（`mmdm_gui_next …` → `mmdm_gui …`，见 `git diff main` 的 `src/gui/main.cpp` 与 `src/gui/window.cpp`），不进算子表。

## 包追上了它装的那扇窗（这一票唯一的越界，写明给 tech lead 裁）

`mise run pack` 在改名后第一次跑就红，红在包内验收而不是在改名上：

```
[FAIL] the smoke test of the packaged window came back red (rc=1):
[FAIL] qt: qrc:/qml/Main.qml:4:1: module "QtQuick.Dialogs" is not installed
[FAIL] qt: qrc:/qml/Main.qml:3:1: module "QtQuick.Layouts" is not installed
```

原因是：包里那一枚 GUI 从「QWidget 那扇窗」换成了「QML 那扇窗」，而 Qt 清单从来没装过 QML 那扇窗要用的
QML 模块（以前它从不是包的入口点）。这不是逻辑改动，但它确实不是改名，所以我把它单独列出来：

- `tools/portable_common.py` 与 `tools/deploy_qt.py`（打包清单，票 01 的文件）：
  - `QT_QML_MODULES` 补 `QtQuick/Layouts`、`QtQuick/Dialogs`、`QtQuick/Dialogs/quickimpl`、`Qt/labs/folderlistmodel`；
  - 新增 `QT_QML_MODULE_SUBDIRS`：`QtQuick.Dialogs` 的实现文件住在 `quickimpl/qml/` 与 `quickimpl/qml/+Fusion/`，
    不在模块根目录里（别的样式目录 +Imagine/+Material/+Universal 不收，这一扇窗设的是 Fusion）；
  - `QT_DLL_WHITELIST` / `QT_QML_RUNTIME_DLLS` 补 `Qt6QuickLayouts`、`Qt6QuickDialogs2`、`Qt6QuickDialogs2Utils`、
    `Qt6QuickDialogs2QuickImpl`、`Qt6LabsFolderListModel`；去掉 `Qt6Widgets` 与 `styles/qmodernwindowsstyle`；
  - `QT_EXTRA` 里两条「windeployqt 不列是因为包里的 GUI 还是 QWidget 那扇窗」的旧说法改成现在的事实
    （windeployqt 看不见编进 exe 资源里的 QML）；`QT_DROPPED` 补 `Qt6QuickShapes.dll` 一条并写清为什么不需要它
    （包里唯一 import 它的 `Qt6QuickShapesDesignHelpers.dll` 本来就不收，Shapes 那个 QML 模块也不收）；
  - `tools/deploy_qt.py` 的 `qml_module_files` 拆成「一个目录收一份」+ 按 `QT_QML_MODULE_SUBDIRS` 加收子目录（10 行）。

`build/dist` 的清单因此对不上「261 条目 / 37,872,894 B」，逐条如下（`g11-after/manifest-diff.txt`）：

- **同名同大小 255 份**（这 255 份的输入在这一票里一个字节都没动；改名前那份 zip 被我自己的第二次 `pack` 覆盖了，
  所以字节层只剩下面 4 份的逐条解释与这 255 份的「大小相等」）。
- **同名、字节数变了 4 份**：
  - `MikuMikuDream.exe` 7,548,416 → 7,651,840：包里那枚 GUI 从旧树那枚换成新树那枚（就是 `build/mmdm_gui.exe`，git 里它本来叫 `mmdm_gui_next.exe`）。
  - `docs/PYTHON-API-INTERNAL.md` 34,008 → 33,987（−21 B）：整份差异只有一行，即 `refresh_widgets` 的 `summary`。
    用两份 `--api-json` 各渲染一遍验证过（`g11-after/doc-diff.txt`：34,008 / 33,987，diff 一行）。
  - `licenses/Qt-SOURCE-OFFER.txt` 3,884 → 4,306：那份清单跟着 `QT_DLL_WHITELIST` 走。
  - `manifest.json` 112,529 → 130,672：它逐条写包内文件与来源。
- **少了 2 份**：`Qt6Widgets.dll`（6,497,080）、`styles/qmodernwindowsstyle.dll`（240,440）——QWidget 那扇窗带走的
  Qt Widgets 运行库与它的样式插件。实测：在删之前那份 198 条的清单上，唯一 import `Qt6Widgets.dll` 的就是那枚样式插件，
  其余 197 份一个都不碰它；删完之后的 236 条清单里一枚都没有（`g11-after/widgets-need.py`，两次都跑过）。
- **多了 40 份**：QML 窗口真正 import 的三处模块 + 它们导进来的 5 枚 DLL ——
  `Qt6QuickLayouts`、`Qt6QuickDialogs2`、`Qt6QuickDialogs2Utils`、`Qt6QuickDialogs2QuickImpl`、`Qt6LabsFolderListModel`；
  `qml/QtQuick/Layouts/`（qmldir + 插件）、`qml/QtQuick/Dialogs/`（qmldir + 插件）、
  `qml/QtQuick/Dialogs/quickimpl/`（qmldir + 插件 + `qml/` 17 份 + `qml/+Fusion/` 10 份）、
  `qml/Qt/labs/folderlistmodel/`（qmldir + 插件）。这 40 份的来源与理由在 `manifest.json` 里逐条写着。

另外：`in-house 的导入闭包`我也自己量了一遍（包里 236 份 Qt 文件，逐枚 `dumpbin /dependents`），
没有任何一枚 Qt/qml 导入不在包里（`g11-after/closure.py`）。包内验收（`pack_portable.py` 的整窗冒烟）读
`[OK] the packaged window builds its widget tree (18 of 18 key widgets, 4 menu(s), languages en,zh)`。

## 差异审计（这一票到底改了什么）

- `.scratch/gui-next/issues/11-the-old-tree-is-deleted.md` 这一份：本页。
- `src/`：`main:src/gui/**`（57 份）删除；`main:src/gui_next/**`（80 份）搬到 `src/gui/`。逐份比对
  （`g11-after/rename-proof.py`：把改名前那份的 `gui_next/` 换成 `gui/`、`mmdm_gui_next` 换成 `mmdm_gui` 再比字节）：
  **39 份逐字节相同 + 40 份只差这两处名字 = 79/80**；唯一超出这两处的是 `src/gui/CMakeLists.txt`（61 行，见下）。
  `src/operators`、`src/core`、`src/session`、`src/gpu_render`、`src/host` 的 `git diff main` 为空。
- `src/gui/CMakeLists.txt`（相对改名前那份 `gui_next/CMakeLists.txt` 只多这两件事）：
  - 删掉 `if(MMDM_PORTABLE_BUILD) return()`：正名之后这一份**就是**产品那扇窗，留着它便携包里一份 GUI 都没有。
  - 把被删旧树 CMakeLists 的 i18n 目录与 python_scripts 目录两段部署搬进来：不搬的话开发版窗口读不到
    `<exe>/i18n/catalog.tsv`、菜单行指向的脚本不在数据根里（这两段一行未改，连注释一起搬的）。
- `CMakeLists.txt`：删一行 `add_subdirectory(src/gui_next)`。
- `cmake/mmdm_qt.cmake`：`[INFO] GUI 开启：mmdm_gui 与 mmdm_gui_next 链接 …` → `[INFO] GUI 开启：mmdm_gui 链接 …`。
- `docs/build/qt-gui.md`：5 处路径/名字（`build/mmdm_gui_next.exe` → `build/mmdm_gui.exe`、`src/gui_next/qml/` → `src/gui/qml/`、
  「开发构建建两份 GUI」那句改成「一份」、`--mmdm_gui build/mmdm_gui_next.exe` 的例子改成 `--mmdm_gui <exe>`，
  另 `QRhiWidget::Api` → `QQuickRhiItem`：旧树带走之后 `src/gui/viewport.cpp` 是后者）。
- `tests/test_35_link_determinism_flag.py`：`EXTRA_LINKED_EXES` 里删掉 `mmdm_gui_next.exe` 一条（没有这个 dev target 了）。
  判据内容一个字没改。
- `tests/test_70_run_all_stale_guard.py`：**没动** —— 它只点名 `src/gui` 一处，改名后那一处仍然成立（它没有点两棵树）。
- `tools/portable_common.py`、`tools/deploy_qt.py`：见上一节。

`mise.toml` 与 `mise-tasks/` 一个字都不用改：`MMDM_GUI_EXE` 缺省本来就是 `build/mmdm_gui.exe`，
截图路径本来就是 `build/screenshots/mmdm_gui.png`，`mise-tasks/test.py` 的 `--mmdm_gui` 缺省也是它。

`next` 命中：`grep -rn 'gui_next|GUI_NEXT|mmdm_gui_next'` 在 `.scratch/**` 之外**一条都没有**
（`docs/adr/**` 里本来也一条没有，所以没有需要「按需改」的 ADR 记录）。

## 机械工作

- `git rm -r src/gui` + `git mv src/gui_next src/gui`，然后 41 份源文件里只做两次替换：
  `#include "gui_next/…"` → `#include "gui/…"`、`mmdm_gui_next` → `mmdm_gui`（含 `--help` / `--version` / 两条判词的产物名）。
- CMake 目标 `mmdm_gui_next` → `mmdm_gui`、变量 `MMDM_GUI_NEXT_*` → `MMDM_GUI_*`、
  Qt 资源名 `mmdm_gui_next_qml` → `mmdm_gui_qml`（这份资源用的是 `qt_add_resources` + `PREFIX "/qml"`，
  没有 `qt_add_qml_module` 的 URI，所以 QML 加载路径 `qrc:/qml/Main.qml` 不受影响；改完第一步就开了真窗口验证）。

## 有意为之（读数里能看见、但不是缺陷）

- 七步与 `--self-test` 里的耗时读数（`quiet_us` 等）两次不同：那是 CPU 采样，不是判据。
- 包内 `MikuMikuDream.exe` 与开发版 `build/mmdm_gui.exe` 同源不同字节（便携构建另一次链接），与改名前那对的关系一样。
