# 02: 插件行的文字与切语言

**What to build:** 插件用自己的 TSV 说话：`host.add_catalog(path)` 把文件追加进 `mmdm_i18n`，行的 text 由宿主用 `tr(label)` 写。语言一发布，窗口在跑完自己那次翻译 pass 之后调 `plugins.retranslate()`，插件行按 label 重写。插件行不住在 `mmdm_action_*` 命名空间里，所以窗口的 pass 不会改它。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 插件的 catalog 有两三种语言，行的文字按当前语言落
- [ ] `set_language` 之后插件行文字跟着变，不需要重启
- [ ] 插件行在窗口自己的翻译 pass 之后仍然是插件写的那句（不被 app catalog 覆盖）
- [ ] 插件没有对应语言的条目时回落到英文，与主体同一套规则
- [ ] 插件 catalog 缺失或格式坏时该插件仍然加载，行文字回落到 label 原文
