# 02: motion 三个算子按名字读写

**What to build:** `motion_key`、`motion_set_key`、`motion_delete_key` 只认一个名字：名字是骨就读写骨键，名字是计划里的控制器就读写控制器轨；参数里没有 kind，数据里也没有 kind，两种主体的数据同形（控制器也带 interpolation）。生成链的控制器名不得与模型里的骨同名：命中就整侧拒绝并点名。名字既不是骨也不是计划里的控制器时，拒绝里把两种可能都点名。`ik_key` 的 goal / pole 这一票仍可用，下一票才收口。这一票换算子表号。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] `motion_set_key(name=控制器)`、`motion_key`、`motion_delete_key` 三个调用对控制器轨道往返一致；同一组调用对骨键仍和今天一样
- [ ] 三个算子的参数与数据里没有 kind 字段；骨与控制器读出来的键字段集合相同
- [ ] 一个与生成链控制器同名的骨存在时，那条链在 `ik_chains` 里被具名拒绝；`motion_set_key` 对这个名字写的是骨键
- [ ] 一个既不是骨也不是计划控制器的名字被拒绝，拒绝里同时点名"不是这个模型的骨"和"不是它的链计划里的控制器"
- [ ] 算子表号换了
