# 06: io 迁干净

**What to build:** io 那一片迁移并加进目录表。这里是边界层，加号大多在很长的诊断句里；迁移只换拼装方式。

**Blocked by:** 02, one-json-reader/02

**Status:** resolved

- [x] io 里没有加号拼文本；进 lint 的目录表且规则绿
- [x] 读入失败与写出一致的诊断句逐字不变
- [x] 读法的三种缺口修完后的行为保持（非法字节被拒、整数溢出被拒）
- [x] IO 自检仍绿（它留在规则之外）

## Comments

- s r
- 7bf5c715 src/io is clean and entered the table; the IO self-check stays outside it for good through the one named instrument tuple, proved by the same plus being named one directory up and not inside it.
