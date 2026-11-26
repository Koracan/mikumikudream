# 14: 口的两处：算子名查表与"没给"哨兵

**What to build:** 两件小事：算子名查表目前为了按视图查而先造一个字符串（每次调用付一次分配）；三处拿字面 None 判"没有给"。前者改成按视图查、零分配；后者改用"这个参数给了没有"的那一个读法，哨兵字符串从内部逻辑里消失（对脚本的拼法不变）。

**Blocked by:** 01

**Status:** resolved

- [x] 按名解析一次算子不再分配
- [x] 内部不再出现与 None 字面的比较，而"没给"与"给了空"仍然分得开
- [x] 脚本侧写 None 与不写这个参数，行为与改前一致

## Comments

- 24e25cef Registry::find takes a string_view over a transparently-compared table, so no lookup allocates; values.cpp reads the given-ness flag instead of the word None. The two remaining literal comparisons live in key_writes.cpp and record_writes.cpp (ticket 05 files) and are applied there.
