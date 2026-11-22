# 06: open_motion 说出它装的 IK 键

**What to build:** `open_motion` 早就在装 IK 键，摘要却只说骨骼与表情，答复的 data 也没有计数。把摘要改成三种键，并在 data 里加 `ik_keys`，与 `bone_keys` / `morph_keys` 并列。行为不动，只把已经发生的事说出来。

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] 一份只有一条 IK 记录（帧 100）的 VMD，`open_motion` 的答复里 `ik_keys` 是 1
- [ ] 同一份文件里骨骼键与表情键的计数不变
- [ ] 摘要与文档都写明 IK 键会落地
- [ ] `--api-json` 的 data 声明含 `ik_keys`
