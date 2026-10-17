# 05: 会话命令逐条成节，SKILL 的索引跟着长

**What to build:** 包内那份 API 文档里，会话命令那一半改成与算子同形：每条命令一个标题、一句介绍、一张参数表（参数 / 它什么意思 / 接受哪些取值），不收参数的写「无参数」，「每个参数都必填、都收值」在节前说一次；顺序取声明顺序；旧的那两张总表消失。SKILL 里的行号索引继续机械地一节一行，于是它跟着长，摘要对会话命令也取自出口。

**Blocked by:** None (can start immediately)

**Status:** done（2026-10-08 实施并合入 master；分支 pkgdocs/control-port，提交 986260d，验收证据见文末 ## Comments）

## 验收清单

- [x] 每条会话命令一节；标题就是命令名；那一句介绍取自出口的同一条摘要
- [x] 每节一张三列表（参数 / 它什么意思 / 接受哪些取值），取值是闭集时逐个列出，否则写「任意值」
- [x] 不收参数的命令写「无参数」（与算子那一族逐字一致）
- [x] 「都必填、都收值」那一句只在节前说一次
- [x] 节的顺序就是声明顺序；旧的命令总表与逐参数表消失
- [x] SKILL 的索引机械地一节一行（会话命令那一族也各占一行），摘要仍取自出口
- [x] 渲染与判据共用一份形状，双向对死命令集合、每条的参数名、每条那一句摘要、以及逐参数的意思与合法取值
- [x] 包内文档那几族与 SKILL 指针那几族仍全绿；反证：把文档里某一节挪走 ⇒ 指针判据红
- [x] 产物字节零变化

## Comments

**2026-10-08 收账（tech lead）。** 实施分支 `pkgdocs/control-port`，提交 `986260d`，合入 master `96e468b`（工作树 `.dsh/wt/pkgdocs-control-port`）。

整个计划在收账那一天的整跑读数：全量档 `mise run test --tier full` = **passed 2486 / failed 0 / errored 0 / skipped 0**（elapsed 429.2s；含包判据、净化环境那几族与 `test_86` 的重复链接）；自检档 `mise run test --tier self-test` = **passed 217 / failed 0**。

**落地**：会话命令那一半与算子同形 —— 每条一个 `### <命令名>` + 出口那一句 summary（逐字）+ 三列表（parameter / what it means / values it takes），不收参数写 `(no parameters)`（与算子那一族**同一个常量**），「都必填、都收值」在这一族第一个 `### ` 之前只说一次；旧那两张总表删掉。

**`dump_bones` 那一处（一个名字两处都用）**：一节的身份改成（组，标题，它自己那一段区间）；`skill_doc.section_summary(payload, heading, group)` 按组取摘要。反证（实施者跑的）：把生成器改成按标题字符串查表（组盲）再渲染 ⇒ `skill-summary-drift` 红并点名 `### dump_bones` under `## Session commands`。

**我复验的读数**：`api_doc_problems()==[]`、`skill_doc_problems()==[]`、同一份出口渲染两次逐字节相同、恒 LF；文档 43 节 == SKILL 43 条指针；`## Session commands` 的区间 49-190（覆盖它下面那些小节）；两条 `### dump_bones` 指针各取各的摘要（`:118-124` 命令 / `:272-290` 算子）；旧两张表（`| command | parameters | …` 与 `| command | parameter | …`）0 命中；`(no parameters)` 8 处（7 条命令 + 算子 dump_bones）。
**体积**：`docs/SKILL.md` 58 → 76 行、5649 → 7456 字节（指针 25 → 43）；`docs/PYTHON-API.md` 486 → 581 行。

**一处越界（已裁决）**：`tests/test_84b_packaged_api_doc.py` 11 行 —— 那条判据按「名字 ∈ 可见算子」筛 `### ` 指针，而会话命令那一族也有 `### dump_bones`，不改成按组读必红。`tests/test_15_packaged_acceptance_extended.py` 一行没改（它按 `## Session commands` 的区间切出来交给 `api_doc_session_commands()`，仍然读得回）。
