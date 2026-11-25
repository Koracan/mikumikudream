# 10: ik_key 只剩开关

**What to build:** `ik_key` 的参数只剩 chain / frame / driven，goal 与 pole 退休；目标的原生值走 `motion_set_key`，世界点走 `ik_snapshot`。脚本里"放目标 + 关链"是两次写、同一格撤销。算子表换号。ADR 0008 的"三个门"改成"看链 / 写开关 / 值走 motion 键门"，ADR 0018 的开关格住处与 ADR 0016 的控制器落笔按本 spec 改写，词表的控制器轨 / 控制器键、IK/FK 匹配、IK 开关格同步；ADR 0002 引用不重开。

**Blocked by:** 07, 09

**Status:** ready-for-agent

- [ ] `ik_key` 的参数只有 chain / frame / driven；数据里没有 goal / pole
- [ ] 一个脚本用 `motion_set_key` 放目标、用 `ik_snapshot` 取当前姿势、用 `ik_key` 关链，三件事都落地且可撤销
- [ ] 算子表号换了
- [ ] ADR 0008、0018、0016 与相应词条已按新口径改写；ADR 0002 未被改动
