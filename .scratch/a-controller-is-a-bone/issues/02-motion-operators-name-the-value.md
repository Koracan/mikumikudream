# 02: motion 三个算子按名字读写

**What to build:** `motion_key`、`motion_set_key`、`motion_delete_key` 只认一个名字：名字是骨就读写骨键，名字是计划里的控制器就读写控制器轨；参数里没有 kind，数据里也没有 kind，两种主体的数据同形（控制器也带 interpolation）。生成链的控制器名不得与模型里的骨同名：命中就整侧拒绝并点名。名字既不是骨也不是计划里的控制器时，拒绝里把两种可能都点名。`ik_key` 的 goal / pole 这一票仍可用，下一票才收口。这一票换算子表号。

**Blocked by:** 01

**Status:** done (0b264c27)

- [x] `motion_set_key(name=控制器)`、`motion_key`、`motion_delete_key` 三个调用对控制器轨道往返一致；同一组调用对骨键仍和今天一样
- [x] 三个算子的参数与数据里没有 kind 字段；骨与控制器读出来的键字段集合相同
- [x] 一个与生成链控制器同名的骨存在时，那条链在 `ik_chains` 里被具名拒绝；`motion_set_key` 对这个名字写的是骨键
- [x] 一个既不是骨也不是计划控制器的名字被拒绝，拒绝里同时点名"不是这个模型的骨"和"不是它的链计划里的控制器"
- [x] 算子表号换了

## Comments

0b264c27 落地（合并提交 f5b57bc7），fast 档 556/556。`locate_controller` 从匿名命名空间搬出来，成了按名字读写的唯一判定；写门是一门两岔：骨那一岔原样（固定轴、可动位、PMX IK 写门都只在骨上），控制器那岔写它自己的轨道，同一个 `BoneKeyframe`、同一套曲线校验。

四份同名碰撞的读数（lead 独立跑）：`ik_chains.refused` 点名 `left: 'left_arm_ik' is a bone of this model and also where this chain's goal controller would stand`，那条侧从 `generated` 里消失，`motion_set_key(name='left_arm_ik')` 写的是骨键（`evidence.bone_keys` 为 1，生成侧 `goal_keys` 仍是空）；一个既不是骨也不是控制器的名字，两种可能都在拒绝里；骨与控制器读回的字段集合逐字相同，没有 kind；表号 `mmdm.api/33`。

删除控制器最后一条键时整条轨随之离场（骨轨的旧行为不变，仍是空轨留着）。理由：控制器存在与否由计划说，不由轨道说。

`test_101` 里写工程的那一行是被 05 删 `ik_collapse` 时一起带走的，这一票补回；不是 05 的产品缺陷，是它的收尾少了一行。
