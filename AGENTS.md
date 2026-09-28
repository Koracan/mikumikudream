# AGENTS.md

MikuMikuDream: MikuMikuDance 的编辑、预览、烘焙管线，GUI + CLI。

## 两条硬规矩（**验收依据**，不是建议）

### 1. 每个守护检查都必须有一条**会失败的路径**

任何"检查 / 校验 / 守卫 / 闸门 / 断言"（测试用例、校验脚本、configure 期的断言、文档钉、
provenance 门、不变量断言）交付时都必须成对给出：

* **正控**：正常输入下它绿（不许"永远在报错"）；
* **反证**：把被判定的东西**故意弄坏**（改掉一个 pin 的字符、改掉一个字节、指错路径、删掉输入、
  翻一个绕向），它必须**红**，且红的时候**点名**它在判什么、期望什么、实际拿到什么。

报告里贴**三次原始输出**：先红 → 修好 → 转绿。「我没试过它会不会失败」= 这条检查没有交付；
一条不会失败的检查与"没有检查"在证据价值上等价（同一个失败模式在本仓库出现过三次，见
`.scratch/cli-bake-pipeline/plan.md` §14）。**自证不算证据**：由被测实现自己造的期望值会把错误假设
一起造进去 —— 期望值必须来自**资产 / 规范 / 上游**。

### 2. 跳过用例必须打印**原因**与**它找过的所有路径**

用例因为环境缺东西而 skip（干净克隆、真值现场或 vendor 参考源没取回来）时，理由里必须有：

* **缺的是哪一个具体文件 / 目录**（不许只说"环境不满足"）；
* **它找过的全部候选路径**（按查找顺序，标明哪个存在、哪个不存在）；
* **怎么补回来**（取回命令，例如 `cmd //c "tools\\fetch_vendor_refs.bat"`）。

**强制机制**：`tests/run_all.py` 的 `[SKIP-CENSUS]` 每次跑完**逐条**打印 skip 的用例名与理由 ——
"没人看见的 skip"不存在。定位与"跳过 vs 红"的分界只有两份实现：`tests/ground_truth.py`（真值现场）、
`tools/vendor_refs.py`（vendor 参考源）。判据：

* 现场 / 参考源**整体不在本机** ⇒ **skip**（但必须带上面三样）；
* **显式指定了却不在**（`$MMDM_GROUND_DIR` / `$MMDM_VENDOR_DIR` 指空）⇒ **红**；
* 现场在、而这次要用的**具体文件**不在 ⇒ **红**（真值现场）；
  vendor 参考源按"那一份参考源在不在"判 —— 缺一份就为那一份 skip，仍然进 `[SKIP-CENSUS]`。

skip 数只许减不许增（当前基线 **0** 条：本机所有用例都真的跑了）。此前那 5 条全部因为
**saba oracle harness 不在本机** —— 它的配方与取回脚本现在进了 git（票 26），取回：
`cmd //c "tools\fetch_saba_harness.bat"`，校验：`<python> tools/verify_saba_harness.py`。
唯一仍可能 skip 的是**仓库外档** `tests/test_out_of_tree_hutao_oracle.py`（它要第三方模型 hutao.pmx，
按 ADR-0005 不进仓库），以及还没取回 harness 的机器上那 4 条 saba 交叉验证用例。

## Agent skills

### Issue tracker

Issues live as markdown files under `.scratch/<feature>/` in this repo. See `docs/agents/issue-tracker.md`.

### Domain docs

Single-context: `CONTEXT.md` + `docs/adr/` at the repo root. See `docs/agents/domain.md`.
