# 03: 中央 Python i18n 读取脚本

**What to build:** 任何脚本都能 import 一个中心的 i18n 模块，用与 C++ 窗口相同的 catalog 与当前语言取到同一句文本；插件可以把自已的 TSV 追加进来。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 控制端口脚本在 zh 与 en 下打印同一 key 的同一句文本；set_language 之后下一次请求用新语言。
- [ ] 回落链是当前语言 → en → key；缺 key 时返回 key 本身。
- [ ] add_catalog 能追加一份插件 TSV，键按命名空间查找；主 catalog 先查。
- [ ] choose_language 在首次选择与每次切换时把 code 写回 MMDM_UI_LANG，Python 侧与 C++ 侧永远同一个语言。
- [ ] 抽样 key 在 Python 与 C++ 两份读取器下给出同一文本。
- [ ] 新增起始帧标题与退出确认所需的 catalog 键（en/zh）。
