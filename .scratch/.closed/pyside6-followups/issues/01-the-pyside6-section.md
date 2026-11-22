# 01: Python API 文档补一节 PySide6

**What to build:** `tools/api_doc_prose.md` 里 `## The two previews` 与 `## Operators` 之间多一节 `## PySide6`：
从 Python API 的脚本里怎么用 PySide6 操作这个程序的 Qt 界面。读者默认会 PySide6，只写最小场景与一个示例。

**Blocked by:** (none)

**Status:** done

- [x] 散文源加这一节；`tools/api_doc.py` 加 `API_DOC_PYSIDE6_HEADING = "## PySide6"` 并放进 `API_DOC_SECTIONS`
      （位置同上，`## Operators` 仍在最后）。
- [x] `tools/skill_doc.py` 的 `FIXED_SECTION_SUMMARIES` 给这一节一句话。少了它 SKILL 渲染会抛 `ValueError`
      （`section_summary` 没有回落）。
- [x] `docs/agents/operator-usage.md` 第 5 行那句「Python 侧怎么调住在 …：模块名、invoke_operator、参数值、四种拒绝、
      答案里的 data、两种 preview」补上窗口那一侧的 PySide6（只加几个字，不重开清单）。
- [x] 渲染核对：用 `build/mmdm_gui.exe --api-json` 的出口跑 `api_doc_text` / `api_doc_problems` 与
      `skill_doc_text` / `skill_doc_problems`，两份都为空；再比一眼渲染出来的那一节。
- [x] `mise run test --pattern 'test_34*'` 绿（它在工作树里做 portable-build + 打包，慢）。
- [x] 判据没改：这一节只活在散文源里，随包逐字节与 SKILL 指针都是现成的。如果哪条判据因此红了，改判据而不是
      改产品，并在落地里说清改了哪一条、为什么。

## 这一节要说的事实（都已核过代码与二进制，改字不改事实）

- 绑定随包走；脚本 import 到的 PySide6 用的就是这个程序内存里的那份 Qt。
- 窗口程序里只有一个 application 对象，脚本用的就是那一个；脚本跑在画图的那个线程上（`mmdm_gui python` 与
  控制端口的 `run_script` 都在主线程落地），所以 `exec()` 能等到人回答。
- 窗口是程序自己画的场景：`QQuickWindow`，不是 `QWidget`；widget 侧的查找什么都找不到，对话框要站在它上面得把它
  设成 transient parent（先 `winId()`，再 `windowHandle().setTransientParent(...)`）。
- `mmdm_dialogs` 是程序自己那几种问句，文案走 `mmdm_i18n.tr`；它已经把对话框放在场景之上，也已经在没人能回答时
  直接返回。
- headless 平台（offscreen）画同一个场景但没人看得见，模态框会永远等下去；窗口程序带脚本启动的那一趟默认就在
  offscreen（除非有人点名平台）。命令行程序里根本没有 application 对象（实测 `QApplication.instance()` 是 None）。
- 脚本返回后由 timer 交回来的回调，要走 `{{module_entry:command}}`（文档里已有这一节）。

## 文字（落这一版；只为事实或语法才改，改了在落地里写明）

````
## PySide6

The Qt bindings this program is built against travel with it, so a script imports `PySide6` and gets the program's
own Qt, not a copy of its own. The program has one application object and a script works on that one: it runs on the
thread that draws, so a modal box it opens is answered before the script goes on.

The window is the scene this program draws, a `QQuickWindow` and not a `QWidget`: the widget-side lookups find
nothing, and a dialog stands over it by naming that window its transient parent. `mmdm_dialogs` holds the question
shapes this program itself asks, worded through `mmdm_i18n.tr`; it stands them over the scene already and gives up
where nobody could answer.

```python
import mmdm
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMessageBox

scene = next((window for window in QGuiApplication.topLevelWindows() if window.isVisible()), None)
box = QMessageBox()
box.setText("Move the playhead to the start frame?")
box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
if scene is not None:
    box.winId()
    box.windowHandle().setTransientParent(scene)
if box.exec() == QMessageBox.Yes:
    mmdm.invoke_operator("set_frame", frame=mmdm.invoke_operator("state")["data"]["start_frame"])
```

A run on the headless platform draws the same scene and shows it to nobody, so a modal there waits for an answer that
never comes; the window program's python gesture starts on that platform unless one was named, and the command-line
program has no application object at all. Work a timer hands back after the script returned reaches the session
through {{module_entry:command}}.
```

散文判据照旧：围栏外不许有数字、不许有表、反引号里不许出现出口里的名字（`PySide6`、`QMessageBox` 这类不是出口里的
名字，可以写；模块名用 `{{module:mmdm}}` 这个 marker）。

## 落地

提交：`pyside6-doc-section` 上一笔 —— `tools: Python API 文档补一节 PySide6`（散文源那一节、`API_DOC_PYSIDE6_HEADING` 与 `API_DOC_SECTIONS`、`FIXED_SECTION_SUMMARIES` 那一条、`docs/agents/operator-usage.md` 第 5 行，外加下面那条判据改动）。

读数。出口 = 主 checkout 的 `build/mmdm_gui.exe --api-json`（`mmdm.api/25`、`0.1.0`、100 个算子、61 个可见），落在本工作树 `build/api.json`：

```
api problems: []
skill problems: []
```

那一节渲染在 `docs/PYTHON-API.md` 第 168-198 行；SKILL 那一行是
- `## PySide6` -> ./PYTHON-API.md:168-198, the bindings a script imports, the scene a dialog stands over, and where nobody can answer

`mise run test --tier full --pattern 'test_34*' -j 7`：`[RUN] tier=pattern jobs=1 elapsed=3.5s cases=20 pass=20 fail=0 error=0 skip=0 unknown=0`、`[STAGE] name=package ran=1 rc=0`、`[OK] tests`。票面那条命令少了 `--tier full`：`--pattern` 只收集模块、不改档位，快档不建便携版，runner 当场 `[FAIL] … the portable build is not there` 退 3。

改过的字（三处，事实或语法）：

- `gets the program's own Qt, not a copy of its own` 改成 `… rather than a second copy of it`：`its own` 的 `its` 指不到人（program 还是 script？），改成说清是「不是第二份」。
- 第一段原本是 `one application object and a script works on that one: it runs on the thread that draws`：`it` 最近的是 application object，改成说清落在画图线程上的是脚本；复核时又并成一句 `The program has one application object, and a script runs on the thread that draws`，去掉并排的两个 `a script`（事实同）。
- 末段 `through {{module_entry:command}}` 改成用反引号包住这个 marker：同一份文档里行内 marker 都在反引号里（`{{module_entry:scope}}()` 那几处），不套就是裸的 `command`。

另核过示例本身：钉死的 PySide6 6.11.2 上 `box.winId()` 之后 `windowHandle().setTransientParent(scene)` 成立，且 `QApplication.activeWindow()` 对不是 widget 的场景返回 None——「widget 侧什么都找不到」与这句话一致。

判据改了一条（产品没有为判据让路）：`tools/prose_forms.py` 的 `prose_number_problems` 现在只数两侧都不粘字母的数字串（新增 `numbers_not_part_of_a_name`）。原因是 `## PySide6` 这个标题（票面钉的）与正文里的 `PySide6`、`mmdm_i18n.tr` 各带一个数字，而它们不是这份文档报的数，是名字的一部分；「每一个数字都来自出口」这条意思不变——散文行里手写 `5000` 照样红（实测一条 `probe-prose-number` 点名那一行与那个数）。

没有推迟的东西。
