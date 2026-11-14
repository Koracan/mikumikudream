# 11f: 删除之后的四笔小账

**What to build:** 11c 删掉旧三层之后留下的四笔账。都小，但每一条都是“现在没人看得见、以后有人被绊”的那种。

**Blocked by:** 11c（已合并）

**Status:** ready-for-agent

- [ ] **一行活代码印着死路径**：`src/operators_next/project_file_json.cpp:282` 的拒绝理由写着 `in src/session/project_file_json.cpp checks`——那份文件 11c 删了。改成不点路径的说法（或点现在真正做这件事的地方）。**这会动产品的字节**，所以：改前改后各跑一次那一条拒绝，贴两句原文；`--api-json` 不受影响（那是句 runtime 文本）。
- [ ] **把模板换回具体类型**：`src/eval/motion_edit.h` 的 `take_all_into` 现在是按构造认元素的模板（11e 的退让，因为 `TheEdits`/`TheEditThisCall` 当时还在冻结的旧头里）。11c 之后那两个类型没了，模板该换回具体类型——**合同写进类型，让编译器看着**。
- [ ] **收窄的 grep 换成宽的**：`git grep -n '#include "session/\|#include "operators/\|#include "render/'` 的射程从 `-- src` 扩到 `src tests tools scripts benchmarks`（11c 报告：`tests/probes/probe.h` 那行就是 `-- src` 漏掉的，靠编译器才抓到）。**先把这条 grep 现在跑一遍贴出来**（应当是空），再决定要不要把它写成一条判据。
- [ ] **`text_spelling` 不是唯一一份**：11c 报告说改后仍有 **8 处本地同名实现**。逐处看：是同一件事的第二份（→ 删掉，用 `io/text_spelling`），还是不同产物的不同拼法（→ 留，并在报告里写清为什么不同）。**这是判断活，不是清理活**——判错的代价是产品文本变了。

## 判据

- [ ] 上面四条各一条提交（第一条会动产品文本，单独一条）。
- [ ] `--api-json` 72 / 111 与改动前逐字节相同（第一条只动一句 runtime 拒绝文本，不该动表）。
- [ ] 器械 `steps=483 failures=0`；fast 134；**self-test 383**；full 196；pack 绿。
- [ ] 同一枚 exe 同输入两次输出逐字节相同。

## Comments

为什么 11f 存在：11c 的判据 5 是“diff 里除删除没有第三样东西”，所以它**故意**把这三笔留在了门外。这条规矩救了审阅成本，代价是需要一张跟随票——**这就是那张票**。
