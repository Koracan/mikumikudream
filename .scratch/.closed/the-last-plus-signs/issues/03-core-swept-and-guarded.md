# 03: core 迁干净，规则覆盖它

**What to build:** core 里剩下的加号拼装与它自己那份数的拼法迁到唯一那一处；把 core 加进 lint 的目录表，同一提交里完成。

**Blocked by:** 02

**Status:** resolved

- [x] core 里没有加号拼文本，也没有第二份"数怎么变成字"
- [x] core 进 lint 的目录表；规则跑全树绿
- [x] 读数的措辞与改前说的是同一件事
- [x] 人为写一处违规能被点名到行（反证留着）

## Comments

- s r
- 3b484665 src/core is clean of plus-assembled text and of its own number spelling; the one number spelling is the only to_chars left in that layer, and the directory entered the rule's table in the same commit (red proof: one plus named with its line).
