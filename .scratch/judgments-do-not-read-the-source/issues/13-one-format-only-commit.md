D:\Koracan\source\cpp\mikumikudream\.scratch\judgments-do-not-read-the-source\issues\13-one-format-only-commit.md
1	# 13: 一笔只含格式化的提交
2	
3	**What to build:** 对 `src/` 全树跑一次只含格式化的提交，不夹任何语义改动。它排在最后：清账已完成、并行的回归修复分支已合入。提交之后快档与自检档的 verdict 与提交之前同绿。
4	
5	**Blocked by:** 12，以及并行进行中的视口上传账本回归修复分支合入
6	
7	**Status:** ready-for-agent
8	
9	- [ ] 这一笔提交里没有语义改动：审查看得出来每一处差异都是排版
10	- [ ] 提交之后快档与自检档 verdict 与提交之前逐项相同（自检档那条既有红属于另一件事，不算在这里）
11	- [ ] 报告里贴两档的结果文件路径
12	- [ ] 预提交钩子正常跑过，没有用 `--no-verify`
13	- [ ] 没有把任何测试日志带进提交
(End of file - total 13 lines)


## Comments

接手时的现状：`src/` 全树仍未格式化；但凡是本轮被改到过的 src 文件已经被 pre-commit 钩子整份重排过（03 号票是第一个碰 src/ 的提交，它的提交里能看到整份重排）。`.clang-format` 在本轮加了一条 `BreakStringLiterals: false`（LLVM 默认会把长字符串字面量劈成两段，那会让「同一句话只写一处」那类判据看不见句子、也会改写一条面向用户的文本的拼法）。落这一笔之前先把全树 `clang-format -i --style=file` 跑一次看有没有新的红，再分两条提交（只格式化 / 其余）。
