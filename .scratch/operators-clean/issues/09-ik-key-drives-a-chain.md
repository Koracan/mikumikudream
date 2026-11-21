# 09: 开关一条链的 IK

**What to build:** 新算子 `ik_key` 的第一半：`ik_key(chain, frame, driven=true|false)` —— 写这一帧这条链的 IK 开关，这就是"接管这一帧"的意思。`ik_takeover` 随之消失（它今天只被脚本调到，那个"交互入口"的说法是过期的；机器里没有别的调用者，`takeover_subject_of` 更是今天就没有人用）。

**Blocked by:** 08（链要能被名字寻址）

**Status:** ready-for-agent

- [ ] 一条没开 IK 的链，在某一帧写 `driven=true` 之后，答复与 `ik_chains` 都说这一帧驱动
- [ ] 同一帧再写 `driven=true` 得到 `no_op`，编辑数据逐字节不变，撤销不动
- [ ] 写 `driven=false` 之后这一帧不再被驱动；导出预览与实时预览下行为一致
- [ ] 一次调用是一步撤销；撤销之后开关回到写之前
- [ ] `ik_takeover` 从表里消失，调它得到"没有这个名字"
- [ ] 只写开关不动任何骨键：写完之后那根骨的键与写之前逐字节相同
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
