# 04: eval 与 physics 与 gpu_render 迁干净

**What to build:** 这三片按同一形状迁移，并加进 lint 的目录表。其中每拍路径（渲染器、物理建世界）保持"一次写进一个缓冲、需要时才交出"。

**Blocked by:** 02, one-json-reader/04

**Status:** resolved

- [x] 三片里没有加号拼文本；进 lint 的目录表且规则绿
- [x] 每拍路径的分配次数不因迁移变多（同一次跑内两臂的 bench 读数留痕）
- [x] 物理档位与建世界的警告文本说的是同一件事（条数与措辞）
- [x] 没有引入"先 to_string 再交给另一段字符串"的中间步

## Comments

- s r
- a8c92a0a src/eval, src/physics and src/gpu_render are clean (228 sites), all three entered the rule's table, the physics world-build warnings are byte-identical by blob, and eval's own number formatting is gone.
