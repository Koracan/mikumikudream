# 06: 收口：全仓只有一份读法

**What to build:** 把"只有一份"钉住：案例集进默认档或既定的那一档，跑全树确认没有第二处解析逻辑，删掉只被旧读法用到的辅助。

**Blocked by:** 03, 04, 05

**Status:** resolved

- [x] 三种 DOM 类型、扫描器与它们的私有辅助都不在了
- [x] 案例集在选定的一档里跑，一条命令能复现
- [x] 没有第二处直接做 JSON 词法的代码

## Comments

- c47bea04 sealed: the truncated-head brace skipper, the dead py_json lexer and the CLI's read-a-cell-by-needle are gone, the write side's UTF-8 judgement now comes from the reader (json::text_is_utf8), and the greps that say there is no second lexing are a reading, not a test.
