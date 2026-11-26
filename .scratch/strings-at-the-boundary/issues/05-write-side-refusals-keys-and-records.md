# 05: 算子写侧：键写与记录写两族的拒绝文本

**What to build:** 键写与记录写这两族按同一形状迁移：拒绝与"这一帧有哪些记录"的清单都经构建器写。这两族的拒绝里点名了行身份、帧号、上一条与下一条记录，正好覆盖数、名字、可选值三种写法。

**Blocked by:** 03

**Status:** resolved

- [x] 这两族里不再有加号拼拒绝文本
- [x] 点名行身份、帧号、最近记录的那几句仍然点同一批东西
- [x] 拒绝条件与退出码不变；答复形状自检干净

## Comments

- 6edd10fa every refusal in the two families is one builder expression, and the "which records stand on this frame" lists are written into one buffer. Prose is literal() only; every number is integer(). A probe over 36 reachable refusals answered byte for byte the same under the old and the new binary.
