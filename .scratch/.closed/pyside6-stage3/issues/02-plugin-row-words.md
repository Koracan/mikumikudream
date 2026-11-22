# 02: 插件行的文字与切语言

**What to build:** 插件用自己的 TSV 说话：`host.add_catalog(path)` 把文件追加进 `mmdm_i18n`，行的 text 由宿主用 `tr(label)` 写。语言一发布，窗口在跑完自己那次翻译 pass 之后调 `plugins.retranslate()`，插件行按 label 重写。插件行不住在 `mmdm_action_*` 命名空间里，所以窗口的 pass 不会改它。

**Blocked by:** 01

**Status:** done

- [x] 插件的 catalog 有两三种语言，行的文字按当前语言落
- [x] `set_language` 之后插件行文字跟着变，不需要重启
- [x] 插件行在窗口自己的翻译 pass 之后仍然是插件写的那句（不被 app catalog 覆盖）
- [x] 插件没有对应语言的条目时回落到英文，与主体同一套规则
- [x] 插件 catalog 缺失或格式坏时该插件仍然加载，行文字回落到 label 原文

## 落地

读数（`mise run test --tier fast -j 4 --pattern 'test_121*'`，2026-11-22）：

- `test_121`：5 cases 全绿，1 次窗口启动。同一台窗口 zh（启动）→ en → zh 两次 `set_language`，行文字 `插件行` / `Plugin Row` / `插件行`。
- label 与 app catalog 的 key 同名（`action.import_pmx`）的行：zh/en 下分别显示 `导入 PMX 模型` / `Import PMX Model`，与同一进程里 `mmdm_i18n.tr` 的答复一致；该行不是 `QQuickAction`。
- 只有 en 条目的 key 在 zh 下读回 `English Only Row`；把 `MMDM_UI_LANG` 临时改成 `fr` 后 `tr` 读回英文 `Plugin Row`，app 的 key 同样回英文。
- catalog 缺失：stderr `plugin 'missing_catalog': catalog '…absent.tsv' was not read: [Errno 2] No such file or directory: …`；格式坏（UTF-16 字节、没有可用行）：同一句带 `… has no usable row`。两个插件都还在，行文字是 label 原文。
- 回归：`test_120` 9 cases 全绿。

决定：

- `mmdm_i18n.add_catalog` 对没有一条可用行的表抛 `ValueError`，让“格式坏”与“文件缺失”走同一条 catch；`_table` 仍逐行跳过坏行，因为 app 的主表也用它，不能让整份读失败。
- catalog 失败只写 stderr，不走 `mmdm.command`，所以不占状态行、也不打断 `register`；行照常创建，`tr(label)` 读不到就返回 key 本身。
- 行的 text 在插入时与 `retranslate()` 里都只从 `tr(label)` 来。label 与 app key 同名时按 `tr` 的既有次序由主表先答，插件不能改窗口自己的文案。
- `PluginApi` 多记一个插件名，只给 catalog 失败那句 stderr 用；加载失败改点名目录留给下一票。
