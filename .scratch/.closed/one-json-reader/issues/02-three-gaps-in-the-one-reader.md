# 02: 一份读法补齐三处

**What to build:** 唯一那一份读法补上三处：UTF-8 严格校验、放不进 64 位的整数按名拒绝、深度与位置合成一处判据。另外三份读法这一张不动。

**Blocked by:** 01

**Status:** resolved

- [x] "我们更严"的那几条全部被拒，且拒绝里点名位置
- [x] "我们同意"的那几条与 CPython 的结果一致
- [x] 整数不再静默退化成浮点（同一个数读进来再写出去还是那一个）
- [x] 重复键、深度、尾随字节仍被拒，措辞只有一处来源

## Comments

- 7c035e4f the one reader now validates the whole text as UTF-8 with six named clauses at the byte, refuses an integer that does not fit 64 bits by name, and computes depth, duplicate keys and line/column in one place; the twelve recorded stricter rows became judged refusals (recorded: 0).
