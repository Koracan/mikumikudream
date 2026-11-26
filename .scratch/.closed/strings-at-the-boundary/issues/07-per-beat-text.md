# 07: 每拍路径：视口装配日志与渲染器实例名

**What to build:** 视口装配每一步写的那几行读数日志、以及渲染器给每个实例起的名字，目前每一拍都拼一次，即使那一拍什么也没发生。改成：名字与日志行在需要交出时才生成，生成走构建器；聚合的字节数那几行一次写进一个缓冲，不在循环里累加。

**Blocked by:** 03

**Status:** resolved

- [x] 每一拍不再产生这些文本的分配（同一次跑内两臂的 bench 读数给出差别）
- [x] 命中分支（这一拍什么都没传）不生成实例名
- [x] 读数日志的字段与措辞与改前同一拍说的是同一件事
- [x] 验收读数不进产物

## Comments

- f9225578 (merged) the five assembly log lines, the batch identity and the instance names are each written once into one buffer at hand-over; the hit branch produces no name at all; the three unread viewport cell builders are deleted. The log lines were shown byte-identical against a base build with a temporary probe. Bench: one_call_cost cannot see this path, so a per-beat item is being added before the ticket is closed.

- 7334b5b2 added benchmarks/items/beat_cost.py, the per-beat item this ticket owed: two arms in one run (assembled / in hand), premise recorded as readings, no threshold. Readings do not separate the two binaries: the assembling arm moves less between versions than the same binary moves between runs, and the in-hand control arm drifts in the same session, so the ticket closes on the structure plus a pair of readings, not on a verdict.

- 3ffb3062 deleted instance_transform_text and instance_transform_parse with the four helpers only they used: no caller anywhere, and the last unread snprintf text builder in src/core.
