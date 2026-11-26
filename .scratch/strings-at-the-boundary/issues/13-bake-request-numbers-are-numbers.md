# 13: 烘焙请求的数不再是文本

**What to build:** 导出交给烘焙的那份请求把种子帧、窗口两端、子步、预滚、重力都存成文本，烘焙再把它们解析回来，各自配一句解析失败的拒绝。改成类型化字段，未给用 optional：导出侧不再把数变成文本，烘焙侧不再有那几句解析拒绝。产物文档里那几格仍然是文本，因为那里本来就是文档。

**Blocked by:** 01

**Status:** resolved

- [x] 请求里的帧号、子步、预滚、重力是数，不是文本
- [x] 烘焙侧的解析失败那几句消失；同一个非法子步仍然被拒，拒绝点的是同一条约束
- [x] 产物文档里那几格的内容与改前一致
- [x] 重力向量只有一份拼法，且与读数里向量那一份是同一个写入函数

## Comments

- 5c4c4ba5 the request carries optional typed fields; the five parse-failure sentences are gone and the value refusals are unchanged. The product document is byte-identical before and after (vmd and manifest compared), its cells now spelled by json::integer. Gravity is spelled once, by io::vec3_text. The now-dead parse_preroll_override went to ticket 08.
