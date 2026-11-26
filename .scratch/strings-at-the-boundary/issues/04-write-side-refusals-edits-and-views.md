# 04: 算子写侧：编辑数据与视图写两族的拒绝文本

**What to build:** 这两个族的每一次拒绝走文本构建器；名字清单（含"还有 N 个没列出"那几句）不再在循环里累加字符串，改为写进同一个缓冲一次交出。落成之后这两族是"拒绝怎么写"的样板。

**Blocked by:** 03

**Status:** resolved

- [x] 这两族里不再有加号拼拒绝文本，也不再在循环里累加清单
- [x] 同一批拒绝调用的条件、退出码、答复字段集与改前一致
- [x] 清单的截断规则（列出几个、还剩几个）与改前一致
- [x] 答复形状自检仍然干净

## Comments

- 38aedf6d every refusal in the two families is one builder expression; the name lists write into the caller is buffer and are handed over once. Two string bridges in edit_writes_internal.h (bone_name_list, morph_name_list) survive only until ticket 05 and ticket 06b move their callers.
