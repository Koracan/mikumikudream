# 01: 身份类型去字符串

**What to build:** 行身份那一格"组"从哨兵词变成闭集，形态类别只编码一处（不再号与标签各写一遍）；身份成为零字符串、可平凡拷贝的类型。拼法与解析仍是唯一那两份函数，只是先不改变谁在用文本。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 身份里不再有字符串；组的那一档是闭集，加一档时没答的渲染处编译不过
- [x] 拼法对同一批输入与改前逐字一致（含模型行的 model:3、后续模型的前缀、未分组、控制器组、形态类别、相机、骨与形态的号）
- [x] 解析接受同一批文本、拒绝同一批文本，拒绝仍能点出句法
- [x] 旧的文本载体（行模型的父子、选择集）仍然编译、仍然工作

## Comments

- fbe40fd6 a row identity is four numbers with no string, the group cell is the closed set RowGroup, the morph category is encoded once, and the spelling and the parse produce byte-identical text against the pre-change binary.
