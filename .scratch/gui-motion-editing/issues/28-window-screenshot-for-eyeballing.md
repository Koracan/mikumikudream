# 28: 窗口截图接口（**给眼睛用的**，不是验收）

**What to build:** 一条最小接口：把 GUI 主窗口渲染成一张 PNG 落到盘上，用来「看起来对」地核对。
**验收仍然只有 spec 里的无头 UI 冒烟**（票 13 的 `--smoke-test`）；本票**不参与判定**。

**Status:** ready-for-agent

**Blocked by:** 13（要有可截的主窗口骨架）

## 为什么它不是验收（写进代码注释与营建文档）

像素字节依赖 **Qt 版本 / 字体 / DPI / 平台插件** ⇒ 拿 PNG 做**金值比对**必然跨机假红。按测试准则第 1 条，
一条会假红的检查比没有检查更糟（它会训练人忽略红）。所以：

* **不做、永远不做**像素级/金值比对；**不往仓库里放基线 PNG**；
* 只钉**接口本身成立**（文件写出来了、PNG 头合法、尺寸等于请求的尺寸、画面不是纯色）；
* 「看起来对不对」由人看图判断 —— 这是它存在的**唯一**目的。

## 要做的事

- [ ] `mmdm_gui --screenshot <path.png>`：建**整棵**骨架（与 `--smoke-test` **同一棵树**，不许另建一份）、
      `show()` + 事件循环跑到布局稳定、然后 `grab()` 主窗口存成 PNG，**rc=0**。
- [ ] `--screenshot-size WxH`（可选；默认给一个明确值）：截图前按它设定窗口尺寸。
- [ ] 打印可核对的一行：**绝对路径、PNG 尺寸、字节数、sha256、以及画面里的不同颜色数**（`QImage` 数一遍即可）
      和 `nonblank=true/false`。颜色数是给"是不是一片空白"用的**弱**判据，别拿它当验收。
- [ ] **失败要响亮**：输出目录不可写 / 尺寸非法（0 或负） / 截图失败 ⇒ **rc=1 并点名是哪一种**，
      **不许**留一个 0 字节或 1x1 的半成品。
- [ ] `tools/gui_screenshot.bat`：把 `<Qt>/bin` 前置到 PATH（本机 PATH 上那个 Qt 6.8.1 会**遮蔽**，
      票 12 的 `--version` 会因此 rc=1）、按 `$MMDM_QT_ROOT` 找 Qt、再调 `mmdm_gui --screenshot`。
      没有桌面会话时用 `QT_QPA_PLATFORM=offscreen`（**本机就是这种情况**）。
- [ ] 营建文档 `docs/build/qt-gui.md` 追加一节：怎么跑、PNG 落到哪（**别落到仓库根**；默认 `build/screenshots/`）、
      以及一句**「这不是验收，验收是无头冒烟」**。

## 反证（测试准则第 1 条：每条检查都要有会失败的路径）

- [ ] **接口的结构检查**（`tests/test_28_gui_screenshot.py`，新模块）：跑一次 `--screenshot` ⇒ rc=0；
      文件存在；**PNG 魔数 + IHDR 里的宽高等于请求的尺寸**（stdlib `struct` 就能读，别引第三方库）；
      报告的 sha256 与文件实际 sha256 一致。
- [ ] 反证 A：把输出指到一个**不可写**的路径 ⇒ **rc=1** 且点名"写不进去"（原始输出）。
- [ ] 反证 B：`--screenshot-size 0x0` ⇒ **rc=1** 且点名尺寸非法。
- [ ] 反证 C（**源码级**）：让实现存一张**固定尺寸**的图（或把 `grab()` 换成抓一个空 widget）
      ⇒ 上面那条"尺寸等于请求"的断言**必须红**；先红 → 还原 → 绿，三次原始输出。
- [ ] 不许弄红：`tests/test_13_gui_shell.py`（8 条）、`--version`/`--self-test` 的既有输出（302x182 那些数字有测试钉着）。

## 边界

- **拥有**：`src/gui/**`、`tools/gui_screenshot.bat`（新）、`tests/test_28_gui_screenshot.py`（新）、
  `docs/build/qt-gui.md`（只许追加）、`.scratch/gui-motion-editing/issues/28-*.md`。
- **不许碰**：`src/**` 里 `src/gui/` 以外的一切、`cmake/**`、`tools/build.bat`、`tools/test.bat`、
  `tools/fetch_qt.bat`、`tools/verify_qt.py`、`tests/run_all.py`、`tests/test_run_all_stale_guard.py`、
  `tests/test_13_gui_shell.py`、`tests/ground_truth.py`、`assets/**`、`profiles/**`、`docs/adr/**`、
  `docs/agents/**`、`AGENTS.md`、`THIRD_PARTY_NOTICES`、`licenses/**`、别人的票面。

## 备注

* 没有桌面会话**不是**障碍：`QT_QPA_PLATFORM=offscreen` 下 `grab()` 照样把控件树画进 `QPixmap`（票 13 的 `--self-test` 已经在 offscreen 下把 320x200 的窗口与 label 量出来了）。
* 有桌面会话的机器上它会抓**真窗口**，同一份实现，不需要分支。
* 截图产物**不进 git**（默认写到 `build/screenshots/`，那已在 gitignore 里）。
