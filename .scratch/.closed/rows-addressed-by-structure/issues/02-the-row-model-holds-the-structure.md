# 02: 行模型持结构

**What to build:** 行模型的父子关系与顶级行改成结构，按结构查行；祖先链与成员判定改成按结构查一张表，不再用身份文本建映射。读数与选择行为一个字不变。

**Blocked by:** 01

**Status:** resolved

- [x] 父子与顶级行是结构；按文本查行只在边界上发生
- [x] 祖先链不再是"先建 map<文本,行> 再按文本走"（同一次跑内两臂的 bench 读数留痕）
- [x] 结构读数里的身份文本逐字不变；行序、折叠、过滤的结果不变
- [x] 按身份文本选择仍然落到同一行

## Comments

- 98936738 parents and roots are identities, a structure-keyed table answers every lookup, and the ancestor walk no longer builds a map<string,int> from identity text: the last-row arm of row_ancestry went 24.00us to 7.50us.
