# 13: 只读借条没有可写的一半

**What to build:** 只读那张借条上拿不到可写的会话，只读算子里那处向下转型随之消失。"只读"成为类型，不是纪律。推世界、走时间的那条不再声明只读。

**Blocked by:** 11

**Status:** landed（main `7ae29218`）。

- [x] 只读借条上没有可写的那一半
- [x] 只读算子里没有把借条转回具体会话的那一处
- [x] 推世界、走时间的那条不是只读
- [x] 一条只读调用写不出会话的改动

**技术 lead 的独立复核**：
- `ReadingContext::session` 是 `const Session&`，可写那一份只在 `InteractionContext::writable_session`。
- 编译器证据：只读算子里写 `ctx.session.note_what_this_call_did` → `has type 'const Session', but function is not marked const`；`static_cast` 到可写会话 → `casts away qualifiers`。
- `flush` 改成带写那一半（机读清单 `readonly=false`）。
