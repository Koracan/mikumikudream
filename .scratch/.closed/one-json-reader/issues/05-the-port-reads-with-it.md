# 05: 控制端口用它读

**What to build:** 控制端口线路里那一份 DOM 删掉，请求由同一份读法读；坏请求仍被拒并带位置，请求的字节上限仍按原来的判。

**Blocked by:** 02

**Status:** resolved

- [x] 第三份 DOM 类型与它的解析器删净
- [x] 坏请求仍被拒，拒绝里仍有点位（位置由同一处算出）
- [x] 请求字节上限与深度上限仍在，且与文档类读法只有一处判据
- [x] 合法请求的行为与改前一致（一次请求一条答复，字段集不变）

## Comments

- 5fb8037e the port's own DOM and parser are deleted (control_port_internal.h 506 to 218 lines); requests read through the one reader, the port keeps only its own request byte limit, and the one limit of depth is the reader's 64 -- a request 33 to 65 deep is now served.
