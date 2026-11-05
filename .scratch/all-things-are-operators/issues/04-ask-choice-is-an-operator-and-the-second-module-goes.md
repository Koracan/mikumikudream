# 04: `ask_choice` 成算子，第二个 Python 模块消失

**What to build:** 随包只内嵌一个 Python 模块。问人与问路径都可以从同一条模块入口调，没有窗口的那一跑里它们按名不存在。机读清单因此少一块，清单的号换一版。

**Blocked by:** 03

**Status:** landed（main `db2567e7` + `759037c1`）。

- [x] `ask_choice(question, options)` 可按名调用；空选项与"答案不在选项里"各自具名拒绝
- [x] 随包只有一个 Python 模块，`import mmdm_gui` 失败并说清没有这一层
- [x] 没有窗口的那一跑里两条问人算子"不认识"，不是"拒绝"
- [x] 机读清单里那一块消失，它的号换了一版
- [x] 随包文本随之只剩一份模块说明

**技术 lead 的独立复核**：
- `pack` 的文档对账由红转绿（zip `ab96557f…`），三份文档逐字节对账。
- **用户当场改了一条决定**：两个问人算子改 `Internal`、`## Operators` 里专门介绍它们的两段删掉（`759037c1`）；包内 `docs/PYTHON-API.md` 里这两个名字零命中，`pack` 仍绿。
- 无窗口那一跑两条都 `unknown operator`。
