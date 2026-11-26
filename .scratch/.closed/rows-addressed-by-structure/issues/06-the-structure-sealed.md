# 06: 收口：身份文本只剩三个边

**What to build:** 删掉仍然以身份文本流动的字段与所有非边界的解析调用点，确认文本只出现在算子的参数、算子的答案、以及 QML 的那一角色。

**Blocked by:** 03, 05

**Status:** resolved

- [x] 身份文本字段删净；非边界的解析调用点为零
- [x] 拼法与解析各只留一份，且只由边界调用
- [x] 同一场景的读数身份文本逐字不变；按文本寻址、写键、删键仍落在同一行
- [x] 没有为旧写法留下的别名或兼容分支

## Comments

- bd224e32 the last identity-text field (CurveReading::row) is a structure and the free spelling function folded into RowIdentity::text(); five parse sites remain, all on the three edges.
- fe000666 the regression ticket 03 introduced is fixed: the marked rows keep the order the selection gave them.
