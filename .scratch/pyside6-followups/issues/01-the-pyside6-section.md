# 01: Python API 文档补一节 PySide6

**What to build:** `tools/api_doc_prose.md` 里 `## The two previews` 与 `## Operators` 之间多一节 `## PySide6`：
从 Python API 的脚本里怎么用 PySide6 操作这个程序的 Qt 界面。读者默认会 PySide6，只写最小场景与一个示例。

**Blocked by:** (none)

**Status:** open

- [ ] 散文源加这一节；`tools/api_doc.py` 加 `API_DOC_PYSIDE6_HEADING = "## PySide6"` 并放进 `API_DOC_SECTIONS`
      （位置同上，`## Operators` 仍在最后）。
- [ ] `tools/skill_doc.py` 的 `FIXED_SECTION_SUMMARIES` 给这一节一句话。少了它 SKILL 渲染会抛 `ValueError`
      （`section_summary` 没有回落）。
- [ ] `docs/agents/operator-usage.md` 第 5 行那句「Python 侧怎么调住在 …：模块名、invoke_operator、参数值、四种拒绝、
      答案里的 data、两种 preview」补上窗口那一侧的 PySide6（只加几个字，不重开清单）。
- [ ] 渲染核对：用 `build/mmdm_gui.exe --api-json` 的出口跑 `api_doc_text` / `api_doc_problems` 与
      `skill_doc_text` / `skill_doc_problems`，两份都为空；再比一眼渲染出来的那一节。
- [ ] `mise run test --pattern 'test_34*'` 绿（它在工作树里做 portable-build + 打包，慢）。
- [ ] 判据没改：这一节只活在散文源里，随包逐字节与 SKILL 指针都是现成的。如果哪条判据因此红了，改判据而不是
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

（做完填：提交、读数、改过的字）
