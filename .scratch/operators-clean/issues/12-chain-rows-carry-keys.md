# 12: 链的目标与开关是行

**What to build:** 行模型为每条链出两行（目标、开关），于是 `select_key`、`keypose`、`delete_key` 按行工作，用户不必学第三套删除与落键的算子。删掉某一帧的键：开关回落到 on（这一帧没有开关记录就是这个意思），目标回落到相邻键的插值。

**Blocked by:** 11

**Status:** ready-for-agent

- [ ] `row_model` 里能看见每条链的两个行，带稳定的行标识与它带键的帧
- [ ] `select_key` 能选中链行上的键；`keypose` 能用候选把链行的键落到这一帧
- [ ] `delete_key` 删掉链行一个键之后，`ik_chains` 说这一帧不再带键；开关行回落为 on
- [ ] 一次 `delete_key` 涉及多行（骨、morph、链）仍是一步撤销
- [ ] IK 没有自己的删除门：表里没有专为 IK 而存在的删键算子
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
