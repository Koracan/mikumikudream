D:\Koracan\source\cpp\mikumikudream\.scratch\judgments-do-not-read-the-source\issues\04-cjk-literals-are-counted-at-build-time.md
1	# 04: CJK 字面量：构建期出表、器械自报、与 allowlist 单向对账
2	
3	**What to build:** 现有那条「`src/` 下的字符串字面量不许带 CJK」不再由判据读源码。构建期一步扫 `src/` 生成字面量表并编进器械；器械运行期把这张表自报成机读行；判据只做两件事：读自报、与既有 allowlist 单向对账（没被覆盖的字面量红；条目变空不判——见 Comments）。扫描器降级为事实生产者，它那套有边界说明的启发式（跳字符字面量与 raw string、剥注释、缺引号停在行尾）逐字保留。它自己的单元用例改成喂样本字符串，不再读真源码。
4	
5	**Blocked by:** 02
6	
7	**Status:** done
8	
9	- [ ] 判据不再打开 `src/` 下任何文件；真源码只被构建步骤读到
10	- [ ] allowlist 的内容一字不动（清理属于另一件事）
11	- [ ] 只判一个方向：没被覆盖的字面量红；条目变空不是缺陷（CJK 越少越好，条目以后还要删）
12	- [ ] 反证：往一处源码加一条 CJK 字面量 → 红并点名；把一条 allowlist 条目对应的字面量删掉 → 绿（口径更正，见 Comments）；把一条条目删掉而字面量还在 → 红并点名
13	- [ ] 扫描器的边界（字符字面量、raw string、缺引号）仍有用例盯着，且这些用例只喂字符串
14	- [ ] 构建期生成失败时构建失败并点名，而不是静默出空表
(End of file - total 14 lines)

## Comments

口径更正（用户，2026-10）：allowlist 只做单向。CJK 越少越好，条目以后还要删，所以「条目对不上扫描结果」不许判红——那正是我们想要的方向。判据保留的只有一条：扫到的每个 CJK 字面量都必须被覆盖（候选 ⊆ 白名单）。实现落在 tests/test_94_cjk_literals.py；一份读回来短了的表仍要走「这一次判不了」，不许因为表空了而变绿。
