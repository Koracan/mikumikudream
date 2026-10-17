# 02: 世界有两个起点，分界只划在一处

**What to build:** 世界的推进有两种起点，而这条分界只划在**物理步进器的入口一处**：**导出预览**从起始帧连续跑到你那一帧（走完预滚）；**实时预览**从**当前状态**继续迭代，**切帧（含向后）也不重置初态**。与之冲突的那几处既有守卫**收窄适用范围**（只对导出预览成立），**不是被翻掉**——它们写下来的时候，还没有实时预览这回事。

**Blocked by:** None（可以立刻开始）

**Status:** done（分支 `pcc/02-world-start`；分界落在哪一处、实时那条路上向后切帧与编辑各做什么、量到的读数、两条反证的红与绿都在文末 `## Comments`）

- [x] 实时预览里向后切帧**不重建**世界：既有那句"向后即重置"的 WARN 在那条路上不再出现，且世界真的接着走（读数从一次真跑里取，不读源码）
- [x] 实时预览里改编辑数据**不作废**世界
- [x] 导出预览里既有的一切**逐位不变**："任意帧 == 从起始帧连续跑到该帧"、预滚作为世界种子的一部分、撤销后派生量统一重算，全部照旧
- [x] 分界只在**一处**判定（不是三处各判一次），且那一处能说出"现在走的是哪一条"
- [x] 反证：把实时那条路改回"向后即重置"，实时那条判据必须红；把导出那条路改成"从当前状态续"，导出那条判据必须红
- [x] 红线：产物逐字节不变、编辑语义不变、可复现性不变（导出那条路上的既有判据全绿）
- [x] 本票**不实现**实时预览本身（常驻循环、模式那一格、切模式那条会话命令）——那是另一族

## Comments

### 分界在哪一处

`world_start_point_for()`（`src/gui/timeline.cpp`）是**唯一**一处比较预览名字的地方：它把 `"export"` /
`"real-time"` 变成 `WorldStartPoint`（`src/core/physics_stepper.h`）。入口（`src/gui/timeline_cli.cpp` 里
`--preview` 那一段）用它把不认识的名字**点名拒绝**（rc=2、什么都不做）；会话在 `open()` 里用它判**一次**，
答案存进 `TimelineSession`，之后只被读，谁都不再比较名字。

读那个答案的地方：`seek_world`（向后擦那一条）、`refresh_after_edit`（世界作不作废）、`go_to` 的帧缓存
取舍与 `frame_mismatch` 那条不变式、以及物理步进器的入口（`make_bullet_physics_stepper(profile, world_start)`）。
步进器自己的 `begin_frame` 只读那一格：它把三条重建判据里的**第一条**（"帧号倒回去了"）收窄到导出那条路，
另外两条（世界输入水印换了、同一帧号再来而世界已经走过）两条路都还在。

那一个答案从真跑里读得出来：`timeline_dump` 的 JSON 多了 `preview`（**问了什么**）与 `world_start`
（**答了什么**，`start-frame` / `current-state`）；每条请求多了 `evaluations`（累计求值数，两次读数相减
就是这条请求自己跑了几帧）；run 级多了 `warn_codes`（这一跑发出过哪几条**具名**警告——判"某条警告在不在"
读的是名字，不是那句话的措辞）。

### 实时预览在两个动作上做什么

- **向后切帧**：不重建世界、`rewinds_` 不动、不发 `timeline.rewind_not_reported` 那条 WARN；只对目标帧做
  **一次**求值，世界带着此刻的状态继续（同一个帧号给出的字节因此与导出那条路不同）。帧缓存这条路上一格都
  不问它（帧号不再决定字节），`frame_mismatch` 那条"同一帧两次必须逐位相同"的不变式也只对导出那条路成立。
- **编辑之后**：世界**留在原地**（不置 `world_frame_ = -1`），只把"求值器手里那份结果还算数"作废 ⇒ 下一次
  求值同一帧会真的重算（不会把编辑前的姿态交回去）；`cache_.clear()` / `frames_.clear()` 与活范围重算照旧。
  边界如实写：编辑之后世界被重建的那一下来自步进器自己那条"同一帧号再来"的判据（两条路都在），本票判的是
  **这条路有没有把世界送回起始帧重放**。

### 量到的读数（真跑；miku.pmx 206 骨 / 25164 顶点 + lamb-long.vmd 15037 键，`--scrub 40,3`）

导出那条路（`--preview export` 与不带 `--preview` 的那一跑逐条读数相同）：

```
[INFO] timeline: frame=40 cache=miss key=40 world=-1->40 rewound=no  physics_advanced=yes fingerprint=b52b09fac92e5111 evaluations=41
[INFO] timeline: frame=3  cache=miss key=3  world=40->3  rewound=yes physics_advanced=yes fingerprint=309217421f660c05 evaluations=45
[INFO] timeline: physics world rewinds=1 evaluations=45 cache hits=0 misses=2 size=2
[OK] gui timeline dump: ... requests=2 evaluations=45 cache_hits=0 cache_misses=2 rewinds=1 ...
```

实时那条路（`--preview real-time`，同一串请求）：

```
[INFO] timeline: frame=40 cache=off key=0 world=-1->40 rewound=no  physics_advanced=yes fingerprint=b52b09fac92e5111 evaluations=41
[INFO] timeline: frame=3  cache=off key=0 world=40->3  rewound=no  physics_advanced=yes fingerprint=a3f7b24410eb4248 evaluations=42
[INFO] timeline: physics world rewinds=0 evaluations=42 cache hits=0 misses=0 size=0
[OK] gui timeline dump: ... requests=2 evaluations=42 cache_hits=0 cache_misses=0 rewinds=0 ...
```

差的都是形状：`rewinds` 1→0、`rewound` yes→no、最后那条请求自己跑了几帧 4→1、帧 3 的字节
`30921742…`→`a3f7b244…`（第一段逐位相同：`b52b09fa…`），那条 WARN 一格都没出现。

编辑那条路（脚本入口，同一串会话命令：`select_bone(0)` / `set_frame(20)` / `dump_bones` /
`edit_pose("py", 1.0)` / `dump_bones`，读数是那两份骨矩阵文件的 sha256）：

```
实时（起始帧 0） : before=92cd34153d31424a after=644cc93b95f04c55
导出（起始帧 0） : before=92cd34153d31424a after=21fe17e11d508a53
导出（起始帧 20）: before=f0b03c8282fc927a after=644cc93b95f04c55
```

判法：改之前两条路逐字节相同（控制组）；三条臂改之后都与改之前不同（编辑**看得见**）；实时那一条与"起始帧
= 20 的导出"那一条**逐字节相同** ⇒ 这次编辑之后世界停在原地，没有被送回起始帧重放。

### 反证（本地改坏 ⇒ 红 ⇒ 还原，两次都真的跑了）

1. 把 `world_start_point_for("real-time")` 改成返回 `StartFrame`（实时那条路退化成"向后即重置"）：新模块
   5 条红（`rewinds` 0→1、`evaluations` 差 1→4、两臂字节相同、编辑那条路的 `after` 与导出的相同）。
2. 把它反过来（`"export"` 返回 `CurrentState`，导出那条路"从当前状态续"）：5 条红（导出那一条不重建、
   缺省那一跑跟着红、两臂字节相同）。
3. 把 WARN 那条收窄摘掉（`was_backwards && owned_stepper_ != nullptr`）：`warn_codes` 里真的出现
   `timeline.rewind_not_reported` ⇒ 那一条红（第一版判据用日志子串量它，量不到 —— 那条守卫当时是空的，
   换成读名字之后才真的会红）。

### 红线

- 产物字节：判据只读（timeline dump 的 JSON 与骨矩阵 JSONL 都落在 `build/test-tmp/`），一个交付字节都没动。
- 导出预览逐位不变：用**主检出那份改动前的二进制**（`<main checkout>/build/mmdm_gui.exe`，Oct 9 03:12）
  与这份改动后的 `--preview export` 跑同一串请求（miku + lamb，`--scrub 40,3`），两边逐条读数（指纹、
  `rewinds`、`evaluations`、world 帧号、cache、编辑摘要）完全相同，只多了三格新读数与一行新日志。
- 编辑语义/可复现性：既有模块（test_15 / test_17 / test_18 / test_77 / test_89 / test_90 …）在快档里全绿。
- 新增开销：`--preview` 多一行帮助 ⇒ test_87 的冷启预算 524→535（11 个不接这一层的入口各多一次
  "没声明这个名字"的拒绝探针）、test_90 187→192（四条入口的帮助里多了这一行，每个名字都要真跑一次）。
