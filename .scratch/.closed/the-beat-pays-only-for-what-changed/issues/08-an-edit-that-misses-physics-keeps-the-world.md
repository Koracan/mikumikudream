# 08: 没碰到物理的编辑留住世界

**What to build:** 一次编辑碰没碰物理由一次闭包判定：宿主骨及其祖先、被驱动形态、键与当前世界的关系。没碰到就保留世界并 republish，碰到才重建与预滚。实时与导出两条路走同一份判定，而不是各写一套。

**Blocked by:** 06, 01

**Status:** resolved

- [ ] 编辑非宿主骨：这一帧的世界重建次数不涨、预滚步数不涨、`rewinds` 不涨，而画面与摘要跟"从起始帧连续跑到该帧"逐位相同。
- [ ] 编辑宿主骨：仍完整重建，逐位相同（既有"物理相关编辑仍重建"那一臂口径不改）。
- [ ] 编辑落在世界不在的那一帧：不重建，只重算与 republish；世界站到那一帧之后才续走。
- [ ] "触到/没触到"两格之和等于编辑次数，且两格都非 0（01 的起点是另一格恒 0）。
- [ ] 反证：把闭包退成"永远触到"（注入），第一条必红。

## 判不了什么

闭包只认宿主骨、祖先、被驱动形态这三种牵连；两个模型的刚体互相碰撞导致的一侧改动影响另一侧，没有证明。导出逐位一致只在既有样机上证明。

## Report

分支 `bp-physics`，提交 `feat: ticket 08 -- an edit that misses physics keeps the world`，它坐在 `main` 的
`9f102824` 上（本票期间 main 前进过两次，两次都 merge 了进来：`4bc94c96`、`9f102824`；第二次带进来的
`15` 动过 `timeline.h` / `timeline_gesture.cpp` / `timeline_run.cpp`，合并没有冲突）。

跑过的命令与原样读数：

```
mise run build                                        -> [OK] ...\build\mmdm.exe
mise run test --tier fast --no-build -j 4 --pattern   -> cases=535 passed=535 failed=0 errored=0 skipped=0 unknown=0 => green
mise run lint                                         -> rc=0
```

那条 pattern 是本票四条加上读数面/世界面/导出面的既有消费者：`03 05 06 08 103 107 11 111 114 117 119 121 141
143 15 17 172 239 248 265 27 279 280 29 290 291 292 303 304 311–326 333–348 63 65 70 72–80`。

### 判据落在哪一格读数上

- 编辑非宿主骨（`tests/test_344_an_edit_that_misses_physics.py`）：改 `先端`（第 3 根，名下没有刚体，也没有
  宿主骨在它之下）→ `touched=0 untouched=1 rewinds=0`，`report_builds.bodies=2`（这份资产一共 2 个刚体）
  → 世界只建起来一次，编辑那一帧到下一帧 `steps` 222→232 每帧 +2（子步数），没有跳掉一整段预滚；第 4、5 帧
  的姿态水印与第 5 帧的内容摘要与"从起始帧连续跑到该帧"逐位相同（`aa1e322602fe5dcd`）。
- 编辑宿主骨（同一条）：改 `支点`（第 1 根，刚体挂在它上面）→ `touched=1 untouched=0 rewinds=1`、
  `world_builds=2`、`step_jump=2`（整段预滚重跑），第 5 帧摘要 `ce91db7154d1fe01` 与连续臂相同。
- 宿主骨之上的祖先（`tests/test_346_the_bones_above_the_hosts.py`）：改 `全ての親`（第 0 根，宿主骨的祖先）
  → `touched=1 untouched=0 rewinds=1 world_builds=2`，第 5 帧摘要 `5929ec9175a2c6d4` 与连续臂相同。
- 编辑落在世界不在的那一帧（`tests/test_345_an_edit_on_a_frame_the_world_is_not_on.py`）：站在第 3 帧把键写在
  第 7 帧 → `touched=0 untouched=1 rewinds=0 world_builds=1`，`steps` 每帧 +2 一路走到第 5 帧
  （222/224/226/228/230/232，没有一跳）；世界已经走过的那几帧（0..3）与"没有这次编辑"那一臂逐位相同；世界站着
  的那一帧被重算并重新发布，它的五格画面字节（骨、世界、局部、顶点、法线）与"这个键从一开始就写进动作"那一臂
  逐位相同。
- 两格之和等于编辑次数、且两格都非 0：`{'the non-host edit': (0, 1), 'the host edit': (1, 0), 'the run that was
  asked for no edit': (0, 0)}`（每臂之和等于它自己的编辑数）。
- 反证（`test_344`）：注入 `$MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD=1` → `touched=1 untouched=0 rewinds=1
  world_builds=2`（干净臂 `0/1/0/1`），红里点名"两格读 touched=1 untouched=0，期望 0 与 1（这次编辑点的是一根
  没有刚体的骨，碰不到任何物理）"、"rewinds"、"world was built"；两臂每一帧的姿态水印与第 5 帧摘要逐位相同
  （`aa1e322602fe5dcd`），产品自打 `[WARN] timeline: $MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD=1 is injected ...
  TEST INJECTION ...` 一行。

### 改过的既有判据

- `tests/test_316_the_world_invalidation_is_counted.py`。原来判：两格是"逐帧"记的，任何一次求值里
  `touched + untouched` 等于那一轮的求值次数、`untouched` 恒 0。改成判：两格记的是"这次编辑碰没碰到物理"，
  一臂一次编辑一格，没有编辑的一次运行两格都是 0。为什么不是弱化：原来那条口径按定义已经为假（`untouched`
  按定义恒 0，正是这一票要改掉的那一格），新的 D 臂比原来更硬——把 `untouched` 涂成 3 的读数必红，并点名两格
  与"这次运行被要求做 0 次编辑"。
- `tests/test_103_world_start_points.py` 与 `tests/test_111_one_world_machinery_two_policies.py` 的编辑臂。原来
  选第 0 根骨（`操作中心`）改它的 `py`。那根骨名下没有刚体、也没有宿主骨挂在它下面，于是"物理没被碰到"的
  编辑今天留住世界、不再把世界从起始帧重来——而这两条判的都是"同一帧重跑"那条世界判定。改成选第 11 根骨
  （`上半身`，刚体挂在它上面）改它的 `rz`（那根骨在资产里不允许平移，实测 `py` 被产品按名字拒绝）。为什么不是
  弱化：仍然是一次真写的编辑、一个撤销事务，仍然要求"编辑之后 == 从该帧起跑的会话"且" != 导出那一臂"，两臂
  读数 `6f4e427d65e2decc` / `983ee33580257fef`，削弱臂 `1d8e69ae465086ab` 仍然与它们都不同。

### 与票面不符的地方

- 票面把落点写成 `timeline_edit.cpp` / `timeline_gesture.cpp` / `edit_seam.*` / `timeline.cpp` /
  `timeline_run.cpp`。判定按票面落在物理层（`BulletPhysicsStepper::Impl::the_edit_reaches_the_world`，与
  `build_the_host_index()` 同处），会话侧只问一次。判据要一个"无头也能做一次真编辑"的入口，而 `timeline dump`
  原来只会写一个"这一帧动过"的记号，所以新加了产品参数 `timeline_dump --edit-key <at>:<key>:<bone>:<x,y,z>`：
  它把这一次编辑走同一处写回缝（`TimelineSession::write_the_asked_edit` 调 `apply_edit_request`），在这一次运行
  第一次站到 `at` 时落地，落在这一帧的内容摘要被点名之前；读数里新加一格 `edit_key`。scrub 那条"WROTE EDIT
  DATA"的判词在被要求做编辑时让路（打一行 INFO），否则这个参数一进去就被它自己拒掉。
- 为了点名"世界站着的那一帧被重新发布之后的摘要"，`TimelineSession::go_to` 里写 `frames_` 的那一段被抽成
  `note_the_frame_as_reached()`，由 `recompute_the_range` 在留住世界、重新发布之后也叫一次——否则那一帧的内容
  摘要没法点名（`frames_` 被这一次编辑清空，没有第二处会写回它）。手势那条重新发布的路一个字节都没改
  （`test_103`/`test_111` 的 `before` 与 main 逐位相同：`80e4e92e0c95ade1` / `92cd34153d31424a` /
  `9c890cd64b48064c`）。
- 票面说"两格之和等于编辑次数"，落地时把"说不出自己点了什么的那一次编辑按碰得到算"写进闭包：装一份动作、换
  profile、增删一份模型这类调用没有编辑可言，它们必须照旧丢掉世界。没有这一条，产品会在装动作的那一次上留住
  世界、把它之后所有帧的物理字节改掉（改形前先撞上了：`test_103`/`test_111` 的 `before` 变了）。

### 判不了什么

- 两个模型的刚体互相碰撞、一侧的改动经由接触影响另一侧：闭包只认这一份模型自己的宿主骨，这一条没有证明。
- 被驱动形态那条牵连（组形态递归）只在实现里成立，没有判据：样机里没有"形态驱动宿主骨"的资产。
- 导出逐位一致只在既有样机上证明（单关节摆）。真实资产（miku + lamb）上这一票只判了"编辑之后的世界字节与
  同一帧起跑的会话一致"这类结构读数，没有逐位比连续臂。

### 风险

- 闭包答"碰不到"时世界留住，而世界的写回是上一帧的：这一步之后到世界真正走到新键的那一帧之间，读到的物理
  是"新编辑 + 旧写回"。判据里世界走到新键之后每一帧都与连续臂逐位相同，但这中间那一段的性质只有`test_345`
  的 C 臂（世界走过的帧不变）与 E 臂（站着的那一帧的五格画面是新的）在守。
- 每一次编辑都多问一次闭包（一次夹具查找 + 一次向祖先的走），代价与骨数成正比；没有量它。
