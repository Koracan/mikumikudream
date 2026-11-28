# 01: dump_bones 进对外承诺，表号加一

**What to build:** `dump_bones` 从内部提为对外承诺：`--api-json` 里它的 `visible` 变成 true，包内 Python API 文档因此多一条；`mmdm.api/*` 的号加一——这一轮只加这一次，覆盖本轮全部可见形状改动，包括后面几张票新增的条目、`render_frame` 的新参数与那一格新参数类型。这一票不改变任何行为。

**为什么它是真事：** 后面每一张票都要读这张表，而号是唯一能说"形状变了"的东西，它一轮只能加一次，所以先落。而 `dump_bones` 已经是脚本作者唯一真正用得上的出口，藏着它，每个人就都去自己解析一遍资产。

**Blocked by:** 无（可以立刻开始）

**Status:** ready-for-agent

- [ ] `--api-json` 里 `dump_bones` 的 `visible` 是 true，`schema` 的号变了；本轮收尾再看一次，号只变过这一次。
- [ ] 包内 Python API 文档多出这一条，它的散文与 `--api-json` 的声明同源，不手抄。
- [ ] data-drift 自检绿；没有界面层那一版里表照旧完整。
- [ ] 反证：把 `visible` 改回 false 重新取表，判据必须红并点名是哪一条不见了。
