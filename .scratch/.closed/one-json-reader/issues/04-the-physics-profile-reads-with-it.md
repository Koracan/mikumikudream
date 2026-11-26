# 04: 物理档位用它读

**What to build:** 物理档位那一份 DOM 删掉，档位文件由同一份读法读；档位的拒绝仍点名字段与取值。

**Blocked by:** 02

**Status:** resolved

- [x] 第二份 DOM 类型与它的解析器删净
- [x] 非法档位仍被拒，拒绝点名的字段路径与改前一致
- [x] 同一份合法档位读入后给出的档位与改前一致（档位名、来源、各个数）

## Comments

- 779dcd96 the physics profile's own DOM and parser are deleted; the profile reads through the one reader and keeps its field vocabulary, with every refusal sentence identical except the four the new strictness newly refuses (raw non-UTF-8, 64-bit overflow, duplicate keys, lone surrogate).
