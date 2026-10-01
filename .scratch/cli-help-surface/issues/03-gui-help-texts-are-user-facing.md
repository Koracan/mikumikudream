# 03: GUI 的用法文本重写成用户语言

**What to build:** GUI 的帮助与窗口「用法」面板的文本改成用户语言，删掉票号、测试注入开关与内部文件名；窗口面板与 stdout 仍然逐字节一致；关于文本里那句指向文档的许可承诺删掉。

**Blocked by:** 01

**Status:** done

- [x] GUI 的帮助与窗口「用法」面板的文本重写成用户语言，删掉内部引用（票号、测试注入用的环境变量、内部头文件名）
      —— `src/gui/usage_text.cpp` + `timeline_cli.cpp` / `gizmo_cli.cpp` / `viewport_cli.cpp` 的用法文本重写；`$MMDM_VIEWPORT_CORRUPT_VERTEX`、`$MMDM_TIMELINE_CACHE_CORRUPT`、`$MMDM_TIMELINE_TIME_BASE`、`$MMDM_TIMELINE_WRITE_EDIT`、`$MMDM_EXPORT_PROGRESS`、`$MMDM_FILE_DIALOG_ANSWERS`、`$MMDM_RHI_BACKEND` 一律不出现在帮助里（它们仍在代码里，只是不再是帮助的一部分）。
- [x] 窗口「用法」面板的文本与 GUI 帮助的 stdout **逐字节相等**（既有判据保留，必须绿）—— `test_67_help_is_visible` 全绿。
- [x] 关于文本里那句「许可信息记在文档里」的承诺删掉 —— **这一句在本票之前就已经不在了**（上一张字符串票已把它换成 `licenses/Qt-SOURCE-OFFER.txt`）：本票复核了 `src/gui/app_session.cpp` 与渲染出来的关于载荷，它点名的路径全部在包里、且没有一句指向 `docs/`。本票另删掉关于文本里的 ADR 编号与内部函数名（`state_text()`）引用。
- [x] GUI 侧断言按规则处置：判措辞的删；判**产品事实**（截图默认尺寸）的留下，并确认那条事实由唯一来源读值判定，与帮助文本无关 —— `test_28_gui_screenshot` 的 `DEFAULT_WIDTH/HEIGHT` 改成从 `src/gui/screenshot.h` 的 `kDefaultScreenshotWidth/Height` 读值，帮助文本不再被当那条事实的载体；`test_14` 的注入开关 needle、`test_62` 的「要真窗口」、`test_64` 的「不是判据」这类措辞 needle 删掉（flag / op 名保留）。
- [x] 反证：让面板文本与 stdout 差一个字节 ⇒ 面板一致性那条必须红（原始输出见票 04）。

## 为什么

GUI 的帮助是同一件事的第二个前端，用户在那里读到内部术语一样是负担；而"面板与 stdout 是同一份来源"是这个仓库已经成立的性质，重写不许打破它。

## Comments

- 行数与字节数（`wc -lc`，同一量法）：GUI 帮助 168 行 / 18124 字节 → 49 行 / 11506 字节。
- 帮助里现在出现的 `$MMDM_RHI_BACKEND` 也一并删了：它原本就被标着"测试/反证用"，`--rhi <name>` 是用户那一路。
- 窗口探针（`--window-probe`）那一批 op 的**名字与语法**全部保留（`trigger:` / `open-model:` / `export-baked-vmd:<path>` / `dump-bones:<path>` / `view-mouse:*` …）：那是接口，不是过程说明；删掉的是「这一票做了什么、哪条测试钉着它、实测漂移多少」。
- 逐条证据（快照 sha256、三条反证原始输出、三类判据原始输出、全量输出行、计数账）记在 04 的 Comments 里，不在这里复制一份。
