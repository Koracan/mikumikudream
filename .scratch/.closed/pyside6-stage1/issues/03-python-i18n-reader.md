# 03: 中央 Python i18n 读取脚本

**What to build:** 任何脚本都能 import 一个中心的 i18n 模块，用与 C++ 窗口相同的 catalog 与当前语言取到同一句文本；插件可以把自已的 TSV 追加进来。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 控制端口脚本在 zh 与 en 下打印同一 key 的同一句文本；set_language 之后下一次请求用新语言。
- [x] 回落链是当前语言 → en → key；缺 key 时返回 key 本身。
- [x] add_catalog 能追加一份插件 TSV，键按命名空间查找；主 catalog 先查。
- [x] choose_language 在首次选择与每次切换时把 code 写回 MMDM_UI_LANG，Python 侧与 C++ 侧永远同一个语言。
- [x] 抽样 key 在 Python 与 C++ 两份读取器下给出同一文本。
- [x] 新增起始帧标题与退出确认所需的 catalog 键（en/zh）。

## 落地

- `f7463ad4`：`src/python_scripts/mmdm_i18n.py` 提供 `tr(key)` 与 `add_catalog(path)`；TSV 规则与 `src/gui/language.cpp` 逐条相同（三列、`#` 注释、空行忽略、key 字符集、语言码 2–5 位 a–z、空值跳过、重复取先、整文件按换行切所以 CRLF 值原样保留）。
- 目录路径与语言只有一个解析者：C++ 那一处解析出目录后写回 `MMDM_I18N_CATALOG`，语言在首次选择（系统区域）与每次 `choose_language` 时写回 `MMDM_UI_LANG`；Python 只读这两个环境变量，不重造「exe 旁 i18n/catalog.tsv」的规则。Windows 上 `os.environ` 是快照，所以 `tr` 读之前 `os.reload_environ()`（实测每次约 96 µs）。
- 抽样比对：37 个 key × 两种语言、0 处不一致（32 条 `action.*` 标签从 `capability_table` 读、4 个 `menu.*` 标题从 `set_language` 读、`window.title` 从 `window` 读）。
- 缺口（当时记录）：`dialog.*` 没有脚本可达的 C++ 出口，所以那一段没有逐字比对。票 08 之后这些 key 的读者只剩 Python 一侧，这个缺口随之消失。
- 新键：`dialog.edit-start-frame.title` 与 `dialog.quit.title/question/save/discard/cancel`（en/zh）；顺手把两行 `dialog.number_*` 放回 (key, lang) 顺序。
