# 39: 世界的 key 每读一次就重算一遍

**What to build:** 把世界的 key（物理骨集，加上投在它上面的求值摘要）从「每次读都重算」改成「按 value 与资产缓存」，于是同一帧、同一份 value 的第二次读只付一个比较。

**Evidence（票 38 的 frame_cost 拆解表，miku.pmx + lamb-long.vmd，帧 10，7 轮 × 21 次）**：

    physics on、同一帧（世界命中，0 substep、0 次求值）    世界读数 93.7 µs（real-time）/ 124.7 µs（export）
    换一帧（2 substeps）                                   世界读数 1186 µs，其中 identity 93.7–124.7
    同一帧的那次 set_frame 一共                           106.5 µs，其中 93.7 µs 是这一格

也就是说：同一帧的一次 set_frame 有 88% 花在把同一份 value、同一份资产、同一份物理输入**重新**算成同一个摘要上；换帧时它是 8%。

**Where:** `src/operators/world.cpp` 的 `the_world_key_of`（它每次读都调 `the_physical_bone_set` 与
`the_evaluation_the_world_reads`），`src/operators/world_key.cpp`。

**为什么它可以直接修:** 那两半都是值。物理骨集由 value 自己的图与资产决定，求值摘要由骨、IK、morph、
controller 四条轨与文档自己的图决定；两者都随 `edit.identity()` 与资产 key 走。`DerivedStore` 里已经有
一排这个形状的槽（timeline_end、row_model、controller_graph 都是「按 value 的 identity 与资产 key 缓存一格」），
这一格是同一个形状，不是一种新的缓存。

## 要回答的问题

1. 那 94–125 µs 在两半之间怎么分（骨集的一趟走 vs 四条轨的摘要与 merkle）。
2. 缓存键要哪几格才既够又不多：`edit.identity()` 与资产的文件身份够不够（物理输入那一半已经在解决的账里）。
3. 缓存命中以后，命中路径剩下的那几十微秒里还有多少是可省的。

## 判据

- [ ] `frame_cost` 的表里 world identity 那一行降到命中路径的量级，残差那一格跟着解释得清。
- [ ] 同一帧的 set_frame 从 106.5 µs 降到门加命中的量级（十几 µs）。
- [ ] value、资产或物理输入变了以后世界仍然重算：缓存答的是同一份 value，不是「最近算过」。
- [ ] `frame_cost` 的物理加写回折叠那一行在改动前后同量级（物理的结果一个字节都不许动）。

## 不许碰

physics 的语义与结果、`set_frame` 的拒绝语义、算子表。
