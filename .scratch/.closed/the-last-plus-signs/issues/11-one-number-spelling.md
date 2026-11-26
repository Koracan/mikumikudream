# 11: 三份数的拼法收成一份

**What to build:** eval 自己那份格式化、样机与规格解析的那两份，都改用唯一那一处；确实需要不同拼法的地方（给格子看的定点小数）写明它是另一种拼法并只留一份。

**Blocked by:** 04

**Status:** resolved

- [x] 全仓只有一份"数怎么变成字"；例外只有一处且写明了理由
- [x] 同一批数拼出来的文本与改前逐字一致
- [x] 样机与规格解析不再各自 snprintf
- [x] 没有为兼容留下的同名函数

## Comments

- o n
- f0e667d7 one number spelling: the mockups and the spec parser go through the one place, with a single named second spelling for the values no JSON number can carry; 5,994,002 doubles spell the same text as the old %.9g.
