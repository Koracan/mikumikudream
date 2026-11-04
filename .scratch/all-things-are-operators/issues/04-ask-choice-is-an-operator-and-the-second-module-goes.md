# 04: `ask_choice` 成算子，第二个 Python 模块消失

**What to build:** 随包只内嵌一个 Python 模块。问人与问路径都可以从同一条模块入口调，没有窗口的那一跑里它们按名不存在。机读清单因此少一块，清单的号换一版。

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] `ask_choice(question, options)` 可按名调用；空选项与"答案不在选项里"各自具名拒绝
- [ ] 随包只有一个 Python 模块，`import mmdm_gui` 失败并说清没有这一层
- [ ] 没有窗口的那一跑里两条问人算子"不认识"，不是"拒绝"
- [ ] 机读清单里那一块消失，它的号换了一版
- [ ] 随包文本随之只剩一份模块说明
