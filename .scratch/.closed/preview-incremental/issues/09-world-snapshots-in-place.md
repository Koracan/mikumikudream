# 09: 世界快照与就地恢复

**What to build:** 导出预览后退不再重建世界：世界对象整场留在内存里，每若干帧取一份快照（刚体变换、速度、力、激活状态、约束冲量与步进器自己的账），后退时恢复最近的那份快照再只重放尾段。必须换世界的时刻（换物理 profile、换模型或刚体、换起始帧）仍然显式重建并退回从起始帧重放。

划定与证据见 0032。

**参考实现:** 分支 `proto-c10`（`0feb479e`）里有一份真跑过的原型：快照结构、探针臂、控制臂与归因臂都在里面，21 个样机的读数就是它跑出来的。它是参考，不是依赖——`.dsh` 下的工作树会被清掉，分支本身留在 git 里。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [x] 从第 100 帧退到第 90 帧再回到第 100 帧：重放的帧数等于快照间隔而不是 100，且骨世界矩阵与"从起始帧连续跑到 100"逐位相同
- [x] 带非零冲量接触点的样机（单摆、钉住链、物理写回、两模型碰撞对）上同样逐位相同——这四类正是"销毁重建"那条路会不同的场景
- [x] 恢复世界变换之后重算世界空间逆惯量张量；少这一步时单摆的尾段会偏
- [x] 世界自己的账进读数（构建摘要、步数、子步、这一帧走没走），快照路径与连续重放逐格相同
- [x] 换物理 profile 或换模型之后，世界仍然显式重建，读数里看得到那一次重建
- [x] 不给任何新开关时，默认路径的逐位结果与今天相同
- [x] 反证：把恢复后的逆惯量张量留着不重算，第二条必红；把快照里的一个刚体速度改 1e-3，第一条必红

## 判不了什么

不判"销毁重建"那条路——它在带活动接触的场景里做不到，0032 已给出归因；不判内存常驻一份世界的代价；不判超过两个模型或更长尾段的规模。

## Report

### 落地形态

世界对象整场留在内存里。`BulletPhysicsStepper::Impl` 每 10 帧把"这一帧结束时的世界"存一份（ring，最多 64 份），
后退时取严格早于目标帧的最新那一份放回去、只重放 `快照帧+1 .. 目标帧`。必须换世界的时刻仍然显式重建：世界
输入的水位变了（profile / 起始帧 / 模型或刚体都进这一格）就是 `world-inputs-changed`；够不着任何一份快照
（退到起始帧永远属于这一条，起始帧之前没有世界）就是 `no-snapshot`。

快照的字段（`src/core/physics_snapshot.h`）：刚体的世界变换（basis 9 个数 + origin，不经四元数来回）、插值变换、
线/角速度、插值速度、总力/力矩、重力、激活状态与去激活时刻、摩擦、弹性、阻尼、休眠阈值、CCD、hit fraction、
follow-bone 刚体的 motion state；约束的 applied impulse；**接触流形**的每个接触点与 `m_index1a`；broadphase 自己
那几格账；**姿态通道**（这一帧写回的那一份）；stepper 自己的 `bone_pose` / driven 标志 / steps / steps_at_frame_begin /
frame。恢复之后重算世界空间逆惯量张量（`updateInertiaTensor`）。

两处比 proto-c10 多出来的字段是量出来的，不是推的：
- **接触流形**：只放回刚体不放回流形，单摆的尾段当场不同（第 81 帧就不同）。放回流形（`clearManifold` +
  `addManifoldPoint`，都是 2.76 的公开出口，世界是同一棵树，pair 还在）之后逐位相同。0032 说的"没有写回出口"
  指的是新世界一个流形都没有、灌不进去；留在内存里的世界有流形对象，写回点上的数字是可行的。
- **`m_index1a`**：求解器从哪个点开始走由它决定，不写回时 tda 的 miku 在重放的第一帧就偏。

### 逐条对验收点

1. **100 → 90 → 100，重放尾段而不是帧深**：`--scrub 95,90,100`（单摆，`--end 120`）⇒ 90 那一请求
   `world_restored_frame=80 world_replayed=10`，100 那一请求 `world_replayed=0 world_restored_frame=-1`（向前走，
   不恢复）且这一段的 evaluations 差是 10；整趟 evaluations 116，关掉快照那一条是 197。快照间隔 10 由
   `world_snapshot_interval` 那一格自报。见 `tests/test_290_a_rewind_replays_the_tail.py`。
2. **骨世界矩阵逐位相同**：`--digest 100`（点名摘要里的 `world_sha256` 是骨世界矩阵）与 `--scrub 100` 逐位相同；
   姿态水印也相同。四类接触样机 + 两模型碰撞对（产品自己存盘 + 一段文本拼出第二份模型，不新增样机字节）
   全部相同。见 `tests/test_291_the_four_contact_scenarios_rewind.py`。
3. **逆惯量张量重算**：`$MMDM_PHYSICS_NO_INERTIA_UPDATE=1` 下同一条后退被产品自己发现（见下"兜底"），读数点名
   `snapshot-mismatch`、`rewinds=1`、`world_replayed=0` —— 第一条判据的那三格红；这一格红了之后兜底把世界
   从起始帧重建，所以骨矩阵仍然等于直接擦过去的帧。
4. **世界自己的账**：每请求新增 `world_inputs_digest`（构建摘要）、`world_steps`、`world_steps_at_frame_begin`、
   `world_substeps`，加上原有的 `physics_advanced`（这一帧走没走）；一趟新增 `world_inputs_digest`、`world_substeps`、
   `world_snapshots`、`world_snapshot_interval`、`world_restores`、`world_restored_frame`、`world_replayed_frames`；
   每请求新增 `world_restored_frame`、`world_replayed`（这次恢复/这次重放了几帧）。快照路径与连续重放逐格相同
   （test_290 逐格比）。
5. **换 profile / 换模型仍显式重建**：世界输入水位那条规则唯一（`wanted_world_inputs_digest != built_inputs_digest`），
   `$MMDM_TIMELINE_INJECT_WORLD_INPUT=profile-identity`（换 profile 身份）与 `=gravity`（换重力）两条都点名
   `world-inputs-changed`、`rewinds=1`，之前那几帧与对照臂逐位相同。换起始帧走同一条规则：起始帧现在是
   构建摘要的一部分（预滚是世界的种子），所以 real-time → export 的切换点名 `world-inputs-changed`（test_115 判）。
6. **默认路径逐位不变**：四个样机的向前跑（`--scrub 100 --digest 100`）在改动前后 `named_digests` 与每条请求的
   姿态水印逐位相同（改动前先跑一遍存下来比对）。快照只在 `end_frame` 之后读世界，不写世界。
7. **两条反证**：见下原始红输出。

### 兜底：快照这条路自证不过时把世界丢掉

量出来的事实：**不是每个世界都能被精确放回去**。tda 的 miku 在 `--scrub 40,3` 上，快照恢复之后第 3 帧就与
"从起始帧跑到第 3 帧"不同（前两帧相同）；换到没有接触的世界上就相同。原因是接触 pair 的生命周期
（pair cache 的内容与清理节奏、broadphase 的延迟更新账）不在可写回的出口里——它比"几个点的冲量"更深一层。
0032 明确否掉了"自己写一套接触生命周期"，Bullet 又是零补丁钉死的，所以这条路在这个仓里做不完整。

于是产品这一侧加了一条兜底，而不是把"任意帧 == 从起始帧跑到该帧"这条性质留在坏掉的状态里：重放过的每一帧都
记一笔"这一帧第一次算出来时的姿态水印"；后退放回快照之后逐帧比，第一次对不上就把世界整个丢掉、从起始帧重跑
一遍（一次），并在读数里点名 `snapshot-mismatch`。于是：

- 四个样机 + 两模型碰撞对：自证通过，走快照那条路（`world_replayed` 就是尾段）。
- tda 的 miku：自证不过，走兜底（`snapshot-mismatch`），字节与今天逐位相同；代价是比今天多跑一段尾段。
  `test_111` 判的就是这条世界走的是哪一条、以及两条都点名。

这条兜底是这一票唯一一处"判据在产物里"的地方，理由写在 `note_the_replayed_frame` 上：没有它，miku 这类世界
会在后退之后交出一份与第一次不同的帧，而那是 ADR 0001 的"任意帧 == 从起始帧连续跑到该帧"当场破掉。

### 改形的既有判据（清单与理由）

| 判据 | 原来判什么 | 改成判什么 | 为什么不是弱化 |
|---|---|---|---|
| `tests/test_15_timeline.py` `test_same_frame_from_three_paths_is_bit_identical` | 后退那一次 `rewound=真`、`rewinds>=1` | `rewound=假`、`rewinds=0`、`world_restored_frame=0`、`world_replayed=目标帧号`（尾段）且 `<= world_snapshot_interval` | 三条 frame_cells 的逐位相等一个字没动；换掉的是"世界被丢掉"这件已经不存在的实现事实，换成"世界被放回了哪一份快照、重放了几帧"这件新的事实 |
| `tests/test_77_rewind_and_the_layer.py` | 往回溯那一次 `world_rewound` 旗为真、`rewinds>=1` | `world_restored_frame>=0`、`restored+replayed=目标帧`、`replayed<=interval`、`rewinds=0`；纯向前那一臂 `restored=-1/replayed=0` | 这个模块判的是"世界自己说得出这一次后退是什么"；旗换成了更细的三格，且"两臂必须不同"没动 |
| `tests/test_111_one_world_machinery_two_policies.py` `TheFrameRewoundJudgmentTest` | `frame-rewound` 理由 + `rewinds>=1` + evaluations 回到 0..target，并用 `frame-rewound` 注入做反证 | `TheSnapshotRewindTest`：这一次后退走的是两条点名路里的哪一条（`none` 留在快照 / `snapshot-mismatch`、`no-snapshot` 重建），两条各自的账对得上；字节仍等于直接擦过去那一帧；`--world-snapshots=off` 那一臂把旧行为原样放回作对照 | `frame-rewound` 这条理由在产品里不存在了（后退不再丢世界），留下它就是把一条永远绿的注入当判据。换形后判的是同一件事的新答案，且"重建这一半还活着"仍由 `world-inputs-changed` / `same-frame-rerun` 两条注入判着；`no-snapshot` 的注入反证搬到 test_292（它要在够不着快照的回退上才看得见） |
| `tests/test_103_world_start_points.py` 实时那一臂 | 实时预览没有把"世界带着上一段的历史继续跑"报成故障（`timeline.rewind_not_reported`） | 实时预览 `world_restored_frame=-1`、`world_replayed=0`、`world_snapshots=0` | 那条警告今天没有产出者（两个来源收成了一处），留下一句空判据没有意义；换成判同一件事的产品读数：这条预览既不恢复也不重放，也不留它用不上的快照 |
| `tests/switch_reset_support.py` `REASONS` | `("frame-rewound", ...)` | `("no-snapshot", "snapshot-mismatch", "world-inputs-changed", "same-frame-rerun")` | 这是理由的闭集本身，跟着产品换名字 |
| `tests/test_141_the_sources_say_it.py` 的一句注释 | 三个理由的旧名字 | 新名字 | 注释是副本，名字错了就改 |

没有动：`test_77_world_advance.py`、`test_75_preroll.py`（走 `eval_probe`，那边仍读 `report().world_rewound`）、
`test_119*`、`test_107*`（重放帧数与 `evaluations` 的差分都不判等帧深）。

### 原始红输出（两条反证）

```
$ MMDM_PHYSICS_NO_INERTIA_UPDATE=1 build/mmdm.exe timeline_dump --model assets/fixtures/single-joint-pendulum.pmx \
    --motion assets/fixtures/single-joint-pendulum.vmd --end 120 --no-frame-cache --scrub 95,90,100 --digest 100
[T290] ... 90 那一请求 world_rebuild_reason=snapshot-mismatch rewinds=1 world_replayed=0
[WARN] timeline: the world snapshot could not be put back exactly (frame 81 no longer carries the bytes it had the
       first time): the physics world is discarded and this seek is run again from the start frame (0), once

$ MMDM_PHYSICS_SNAPSHOT_NUDGE=1 build/mmdm.exe timeline_dump ... 同上
[WARN] timeline: the world snapshot could not be put back exactly (frame 81 ...): ... once
（读数同上：snapshot-mismatch / rewinds=1 / world_replayed=0）
```

不用兜底时的原始红（量"放回去的世界对不对"这一步用的臂）：同一份快照在 `MMDM_PHYSICS_NO_INERTIA_UPDATE=1` 下
`--scrub 95,81` 的姿态水印 `2981e79338cb5e20`，控制臂 `d7f1f1c02b5f12a5`；`MMDM_PHYSICS_SNAPSHOT_NUDGE=1` 下
`76523923fc260e50`（都是红）。

### 世界账那几格长什么样

```
timeline dump: wrote '...json' (...) | ... rewinds=0 ... | world_inputs=0xb07c3789e441fdd8 world_substeps=2
  world_snapshots=11 world_snapshot_interval=10 world_restores=1 world_restored_frame=80 world_replayed=10

每请求（后退那一格）：
  "frame": 90, "world_frame_before": 95, "world_frame_after": 90,
  "world_restored_frame": 80, "world_replayed": 10,
  "world_inputs_digest": "0xb07c3789e441fdd8", "world_steps": 402, "world_steps_at_frame_begin": 400,
  "world_substeps": 2, "physics_advanced": true, "world_rebuild_reason": "none", "rewound": false
```

### 跨票契约（票 06 要读的两格）

- **世界在哪一帧**：`state` 的 `world_frame` 一格照旧；世界自己那一份在 `PhysicsWorldReadings::world_frame`
  （`readings()`），每请求现在也在 `world_frame_before` / `world_frame_after` 里。后退之后它可靠：快照把
  `steps` / `steps_at_frame_begin` / `frame` 一起放回去，所以 `world_steps` 与连续重放逐格相同。
- **世界陈旧**：`world_results_stale_` 仍然只有产品自己读，**没有一格出口**（这一票没有动它）。票 06 要用它，
  得自己在 `SessionStateCells` 上开一格；这里只提醒：它和 `world_frame` 是两件事（编辑之后世界还站在那一帧，
  但结果已经旧了）。

### 收尾的验收（本机，14 逻辑核，`-j 7`）

```
mise run build                                          -> [OK] build/mmdm.exe
mise run test --tier fast --pattern 'test_1*' --no-build -> 797 passed, 0 failed, 7 skipped
mise run test --tier fast -j 7                           -> 2174 passed, 0 failed, 0 skipped
```

### 判不了什么（票面之外补的）

- 不判"popcount 兜底会不会掩盖一次不精确的恢复"：它会，那正是它的用途；能判的只有"兜底被触发并点名了"。
- 不判 tda miku 上快照那条路的收益：那条世界走兜底，所以它在后退上比今天更慢（多跑一段尾段）。这一票的收益
  只在自证通过的世界（四个样机 + 两模型碰撞对）上成立。
- 不判每帧记一笔姿态水印的代价（它给所有"世界留快照"的跑加了一次骨遍历的哈希）；墙钟不进判据，这一格记在
  bench 的射程里，本票没做。
