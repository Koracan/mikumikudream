# 09: 模型站在原处

**What to build:** 每个模型 `add_model` 之后用 `set_model_transform` 写回它在 `.pmm` 里的平移与旋转，场景顺序保持文件里的顺序。

**Blocked by:** 05, 07

**Status:** ready-for-agent

- [ ] 手拼的 .pmm 里两个模型各在不同位置，导入后存工程，每个实例的 `transform` 是文件里的值
- [ ] 旋转按四元数落地，符号与文件一致
- [ ] 顺序与文件一致
- [ ] 单个模型变换写失败时跳过它并点名，余下继续
