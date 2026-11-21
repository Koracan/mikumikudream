# 02: morph 有自己的单键删除门

**What to build:** 一条与骨头、镜头对称的单键删除门：给 (morph, frame)，删掉那一帧的 morph 键，其余键一个不动；删掉的是最后一条键时整条轨道随之消失。`delete_key` 的 morph 行改走这条门，不再经过"恢复历史"。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 新算子出现在表里且可见；参数是 morph 名与帧，答复说删掉了几条键、那条轨道还在不在
- [ ] 同一帧没有键时它点名拒绝（不是静默 no_op，也不是退出 0）
- [ ] 删掉最后一条键后整条 morph 轨道消失，答复说这件事发生了
- [ ] 选中一个 morph 键再 `delete_key`，结果与直接调新门逐字节相同
- [ ] 骨头与镜头那两道删除门的答复形状没有被顺手改掉
