# 01: 前置：文本拼装搬到 core

**What to build:** 把文本拼装整个搬到最底层：缓冲、数的拼法、JSON 的转义一起走。先在原命名空间留一个别名，让所有旧写法照旧编译，这一张只含文件移动与别名。搬完 core 不再包含 io 的任何东西。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 缓冲、数的拼法、转义三样住到 core，仍是一处来源（不是在两处各留一份）
- [x] 旧命名空间留了别名，全仓照旧编译、照旧跑
- [x] core 里不再包含 io 的任何头（今天那条倒过来的包含边消失）
- [x] 没有行为变化：任何读数与答案一个字都不变

## Comments

- e919f7ce the buffer, the number spelling and the escaping moved to the bottom of the tree as one thing, with a forwarding alias left at the old path so the whole tree still compiled untouched.
