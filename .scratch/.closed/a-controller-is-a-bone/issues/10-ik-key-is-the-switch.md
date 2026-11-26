# 10: ik_key 只剩开关

**What to build:** `ik_key` 的参数只剩 chain / frame / driven，goal 与 pole 退休；目标的原生值走 `motion_set_key`，世界点走 `ik_snapshot`。脚本里"放目标 + 关链"是两次写、同一格撤销。算子表换号。ADR 0008 的"三个门"改成"看链 / 写开关 / 值走 motion 键门"，ADR 0018 的开关格住处与 ADR 0016 的控制器落笔按本 spec 改写，词表的控制器轨 / 控制器键、IK/FK 匹配、IK 开关格同步；ADR 0002 引用不重开。

**Blocked by:** 07, 09

**Status:** done (19b88a59)

- [x] `ik_key` 的参数只有 chain / frame / driven；数据里没有 goal / pole
- [x] 一个脚本用 `motion_set_key` 放目标、用 `ik_snapshot` 取当前姿势、用 `ik_key` 关链，三件事都落地且可撤销
- [x] 算子表号换了
- [x] ADR 0008、0018、0016 与相应词条已按新口径改写；ADR 0002 未被改动

## Comments

19b88a59 落地（合并提交 9449928a），fast 564/564、self-test 400/400。表号 `mmdm.api/35`。`ik_key` 只剩 chain / frame / driven（`model` 是本族那格寻址，不是链的一格），数据里没有 goal / pole。

lead 独立验收：三个动作各落一次——`motion_set_key(name=left_arm_ik, frame=5)`、`ik_snapshot(chain, frame=8)`、`ik_key(chain, frame=12, driven=false)` 之后 `goal_keys [5, 8]`、`switch_keys [12]`、12 帧 `driven False`;三次 undo 逐格退回 `([5,8],[]) → ([5],[]) → ([],[])`，三次 redo 全回来;不带 `driven` 的调用清掉那一帧（`cleared true`）。ADR 0002 的 `git diff` 为空。

文档按新口径重写（不是补记）：0008 把两个写门与"值走键门"写清，并把开关轨的两条既有口径写下来（一条记录保持到下一条、第一条记录之前的帧读第一条、清掉记录后空轨与无轨读起来一样）;0018 的开关格住在目标上;0016 加了控制器落笔（覆盖装的是键空间的数，落下的是一格原生值）;词表的控制器轨/控制器键、IK 开关格、手势覆盖同步。

`test_95`（ik_key 写 goal/pole）整份删除，主语已不存在。顺带修好了 `benchmarks/items/one_call_cost.py` 的 `bone=`（与我在主干上的同一处修改逐字相同，合并无冲突）。
