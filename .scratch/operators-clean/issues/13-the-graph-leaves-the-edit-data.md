# 13: 约束图搬出编辑数据

**What to build:** 模型值里不再有约束图这一段文本，工程文件里也没有对应成员；读一份仍带着这个字段的工程被点名拒绝，不静默丢弃。`build_controllers`、`build_ik_graph`、`ik_graph`、`controller_value`、`set_controller_value` 全部消失——它们各自那点职责已经在 `ik_chains` / `ik_key` / `ik_collapse` 里。凡是拒绝语把用户指向那两条 build 的，一并改写成指向新的门。

**Blocked by:** 10、12

**Status:** ready-for-agent

- [ ] `--api-json` 里不再有那五个名字；工程文件写出去之后不含图字段
- [ ] 读一份带图字段的旧工程：点名拒绝，说的是"图现在是派生的"，并指出是哪个模型
- [ ] 从零开始的一条链能走完"看 → 写 → 折"三步，全程没有"建图"这个动作
- [ ] 折链、接管、写值都不依赖任何先前的 build 调用；冷启动一样能跑
- [ ] 那些把用户指向 build 的拒绝语已经改写；表里不再有它们
- [ ] 算子表版本号已加一；包内 PYTHON-API 里 IK 与控制器那一节整体由表重渲染
