# 40: export 规则下往回拖一次播放头，世界就重建一次并把 pre-roll 又跑一遍

**What to build:** 让 export 规则的往回移动不再每次都付 profile 的 pre-roll（blend 20 + hold 200，共 220 步）。

**Evidence（票 38 的 frame_cost，miku.pmx + lamb-long.vmd，帧 10）**：

    export    播放头 300→0     89.8 ms
    real-time 播放头 300→0      1.6 ms
    世界重建、无 pre-roll       2.5 ms（reset_physics 之后在 real-time 走一帧）
    profiles/stable.json        preroll.blend_steps 20 + hold_steps 200 = 220 步

220 步 × 约 0.4 ms ≈ 88 ms，与 89.8 ms 同量级。但这是**间接的账**：先 profile 再改（票 38 的教训）。
拿一份 pre-roll 为 0 的同名 profile 再量一次 export 300→0，差多少就是 pre-roll 那一刀。

**Where:** `src/operators/world.cpp` 的 `the_world_is_seeded_for` 与 `the_world_is_built_again`，
`src/physics/bullet_physics_stepper.cpp` 的 `set_seed_preroll` 与 `request_rebuild`。

## 要回答的问题

1. 89.8 ms 里 pre-roll 占多少（pre-roll 为 0 的 profile 量一次就知道）。
2. 起点那一帧的种子世界能不能留一份快照，重建时恢复它而不是再跑 220 步；能，省下的是哪几格，留它要多少字节。
3. 往回拖到有快照的帧（例如 500→450）与拖到没有快照的帧（→0）差多少 —— 这决定「拖动播放头」在 export 规则下的预算该怎么写。

## 判据

- [ ] `frame_cost` 的 playhead.300->0_us.export 落进一个 33.3 ms 的播放帧，或者票面说清为什么落不进。
- [ ] `frame_cost` 的 playhead.300->0_us.real-time 与拆解表不变（物理的结果一个字节都不许动）。
- [ ] 若走快照那条路：快照的身份与它恢复出来的世界逐字节相同（同一份可执行文件内）。

## 不许碰

physics 的语义与结果、`set_frame` 的拒绝语义、算子表。
