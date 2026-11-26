# 04: eval 与 physics 与 gpu_render 迁干净

**What to build:** 这三片按同一形状迁移，并加进 lint 的目录表。其中每拍路径（渲染器、物理建世界）保持"一次写进一个缓冲、需要时才交出"。

**Blocked by:** 02, one-json-reader/04

**Status:** ready-for-agent

- [ ] 三片里没有加号拼文本；进 lint 的目录表且规则绿
- [ ] 每拍路径的分配次数不因迁移变多（同一次跑内两臂的 bench 读数留痕）
- [ ] 物理档位与建世界的警告文本说的是同一件事（条数与措辞）
- [ ] 没有引入"先 to_string 再交给另一段字符串"的中间步
