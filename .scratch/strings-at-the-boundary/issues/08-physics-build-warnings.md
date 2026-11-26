# 08: 物理建世界：警告的去重身份与文本

**What to build:** "已经说过一次"那条去重键目前是拼好的字符串，逐刚体、逐关节、逐条检查都拼一次。改成（报警类别 enum、模型号、刚体或关节号）的结构做键，文本只在第一次要交出去时由构建器写；报警类别带名字表，与 enum 对账。

**Blocked by:** 03

**Status:** resolved

- [x] 去重键不再含拼好的字符串，类别由 enum 说
- [x] 同一份模型仍然给出同样的一批警告（条数与文本说的是同一件事）
- [x] 建世界时不再逐条拼可能被丢弃的字符串
- [x] 报警类别加一个值时没答的那处编译不过

## Comments

- 2887a54c the de-duplication key is (WarningKind, model, body-or-joint) in src/physics/physics_warning.h, with the name table checked against kCount by a static_assert, and a sentence is only written after the key was inserted. A harness over a four-body three-joint world produced the same sixteen warnings in the same order before and after; the only delta is the one number spelling replacing six-decimal std::to_string. The now-dead parse_preroll_override went too, once ticket 13 was merged under it.
