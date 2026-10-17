# 06: README 说清 agent 那一面怎么装

**What to build:** 两种语言的 README 各多一节，位置在「包里有什么」之后：① 把这个包带的那个客户端目录放进 PATH；② 把包里那两份文档（SKILL 与 API 说明）复制到 skill 安装位置 —— 常见位置是用户目录下的 .agents/skills/ 与工作目录下的 .agents/skills/，以各人 harness 的实际约定为准。「包里有什么」补上文档目录与那个客户端目录两行；控制端口那一节多一句指路：协议本身写在包内那份控制端口文档里。

**Blocked by:** 04

**Status:** done（2026-10-08 实施并合入 master；分支 pkgdocs/control-port，提交 8fccf0a，验收证据见文末 ## Comments）

## 验收清单

- [x] 两种语言的 README 各多一节，位置在「包里有什么」之后；两种语言的每一句都在那份界面文案目录里有各自的一列（缺一列 ⇒ 打包红，不回落英文）
- [x] 那一节说清两件事：那个客户端目录进 PATH；那两份文档复制到 skill 安装位置
- [x] 位置那句话写成「常见位置是这两个，以你 harness 的实际约定为准」，不写死一个路径
- [x] 只点那两份文档的名字（SKILL 与 API 说明），不提控制端口那份文档（SKILL 的读者不需要它）
- [x] 「包里有什么」补上文档目录与客户端目录两行
- [x] 控制端口那一节多一句指到包内那份控制端口文档（它是新的一行，不属于那三条事实的 id 集合）
- [x] README 语言范围那一族、那三条事实 id 的交叉判据、以及净化环境里那份包解出来的 README 都跟着绿
- [x] 反证：把那一句从某一种语言的列里拿掉 ⇒ 打包红并点名那种语言

## Comments

**2026-10-08 收账（tech lead）。** 实施分支 `pkgdocs/control-port`，提交 `8fccf0a`，合入 master `d2598b8`（工作树 `.dsh/wt/pkgdocs-control-port`）。

整个计划在收账那一天的整跑读数：全量档 `mise run test --tier full` = **passed 2486 / failed 0 / errored 0 / skipped 0**（elapsed 429.2s；含包判据、净化环境那几族与 `test_86` 的重复链接）；自检档 `mise run test --tier self-test` = **passed 217 / failed 0**。

**落地**：两种语言的 README 各多一节（`readme.agent.heading` / `.path` / `.skill` / `.where`），位置在「包里有什么」之后、「数据放在哪」之前；清单补 `docs/` 与 `mcp/` 两行（`readme.contents.docs` / `readme.contents.mcp`）；控制端口那一节多一句指路（`readme.control_port.doc`，**不在** `readme.control_port.note.*` 那一族里）。7 条新 key 都以整条字面量出现在 `tools/pack_portable.py` / `tools/portable_common.py` 里（`packager_readme_keys()` 的 AST 扫得到），两种语言各一列。

**`readme_control_port_ids()` 只改了一处**：`if line.strip(): found = None` → `if line.strip() and found: found = None` —— 那句指路是这一节的**引言**、排在 bullet 之前，属于这一节但不是三条事实之一；三条事实的 id 集合、`control_port_note_ids()` 的来源、`readme.control_port.note.*` 一个字节都没动。

**我复验的读数**：两种语言的 README 各自 `readme_control_port_ids()` **恰好**返回 `['loopback-only','no-authentication','not-a-security-boundary']`；新那一节在 contents（第 16 行）之后、data（第 31 行）之前；那一节只点 `SKILL.md` 与 `PYTHON-API.md`（不出现 `CONTROL-PORT.md`）；位置写的是「常见位置」（用户目录下与工作目录下的 `.agents/skills/`）并以 harness 的实际约定为准；`readme_language_problems()` 为空。
**反证**（`tests/test_15_packaged_acceptance_extended.py` 的 proof 9）：把 `readme.agent.path` 从 **zh** 那一列拿掉 ⇒ `check_readme_language_scope` rc=2，同一条 `[FAIL]` 行里**同时**点名 zh 与那条 key；复原转绿。
**跑判据前先 `mise run build`**：`test_82` 的 `CatalogReachabilityTest` 判「exe 旁边那份目录副本 == 入库那一份」，改完 `i18n/catalog.tsv` 不重建会看到一份**过期的构建产物**（不是源码问题）。
