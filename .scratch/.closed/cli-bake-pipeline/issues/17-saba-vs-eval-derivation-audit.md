# 票 17：saba ↔ src/eval 的**演绎关系审计**（只做比对，不改代码）

**Status:** ready-for-agent

## 为什么有这张票

`THIRD_PARTY_NOTICES` §5 现在把 saba 列为「**语义参考**（MIT）：未 vendor、未链接、未分发」，并**刻意没有**写「未复制代码文本」这句话。
原因是：**从没做过 `saba ↔ src/eval` 的逐行/结构比对**。所以现在的措辞**既不声称抄了、也不声称没抄**，只列了三条能确定的事实：源码树不在仓库里、没有任何 target 链接它、48 处是注释里的语义 + 行号引用（`motion_sampler.h:4`、`motion_sampler.cpp:32`、`skeleton_evaluator.cpp:3` 等）。

**这件事的性质**：MIT 的保留声明义务跟着「**软件的副本或实质部分**」走，**不只跟二进制链接走**。所以「我们到底是逐行改写（演绎作品）还是独立实现同一语义」**是一个需要证据的判断** —— 不能靠措辞回避，也不该靠措辞夸大。

## 要做什么

1. 取 `.dsh/vendor/saba`（仓库外，commit `29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332`）与我们的 `src/eval/**`（必要时含 `src/physics/**`），做**结构化比对**，至少覆盖我们引用过行号的那些文件：
   - `VMDAnimation.cpp`（贝塞尔取样 `FindBezierX`、插值曲线读取）↔ `src/eval/motion_sampler.*`；
   - 骨架求值 / IK / 付与（saba 的 `MMDModel` 一带）↔ `src/eval/skeleton_evaluator.*`；
   - 物理接缝（若 `src/physics/**` 有引用）↔ saba 的 `MMDPhysics.*`。
2. 比对维度（**每一维都要给证据，别只给结论**）：① 函数/类型/变量的**命名序列**；② **控制流结构**（循环边界、分支顺序、提前返回）；③ **常数与魔数**（1e-5、1/60、阈值、夹取范围）；④ **注释文本**是否同源（含错别字、非英文字符）；⑤ 表达式形态（等价重写 vs 逐字对应）；⑥ 文件/函数级的**规模与顺序**对应关系。
3. 结论要落到三个**可区分**的档位之一，并给出**支撑与反证两侧**的例子：
   - **A. 照抄**：能指出逐字/近逐字片段（给出片段对与相似度）；
   - **B. 改写式演绎**：结构/常数列一致但表达式重写、命名不同（给出最相似的 N 个片段对，以及明显独立的部分）；
   - **C. 独立实现**：只有接口级语义相同、实现路径不同（同样要给证据，而不是「看着不像」）。
4. 产出：一张**证据表**（saba 文件:行 ↔ 我们文件:行 / 维度 / 判定 / 相似度或差异）+ 一段结论，写进 `.scratch/cli-bake-pipeline/issues/13-third-party-notices.md` 的 **Comments**（票 13 是 notices 的 owner，本票**不改 notices 正文**）。

## 验收

- 审计报告里**每个判定都能被第三方复核**：给出可重跑的命令或脚本（放 `tools/`，例如 `tools/saba_derivation_audit.py`）；
- **必须包含反证那一侧** —— 即「哪些地方明显不是抄的」（我们独有的设计、saba 里没有的结构）；
- **允许结论是 inconclusive**：证据不足以分档就照实写，并说明缺什么证据；
- **不改任何 `src/**` 代码**、不改 `THIRD_PARTY_NOTICES` 正文（只在票 13 的 Comments 追加结论）；
- 若结论是 A 或 B，**不要**自行决定法律处置：报告给 tech lead，由他决定 notices / ADR 的措辞。

## 边界

- 只读 `.dsh/vendor/saba/**`（仓库外，**不许拷进仓库**）与 `src/**`（只读）；
- 可写：`tools/**`（你新增的审计脚本）、`.scratch/cli-bake-pipeline/issues/13-third-party-notices.md` 的 Comments 段、本票面；
- 绝对路径；用 `C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe`（不要用 `python`）。

## Comments

- 2026-09-28 建档（tech lead）：本票来自 plan §15.2 第 11 条；与票 13 里「未复制代码文本」这句**能不能写**直接相关。