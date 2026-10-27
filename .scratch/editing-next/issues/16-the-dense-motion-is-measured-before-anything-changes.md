# 16: 先量满帧动作，再谈改哪一行

**What to build:** 造一份每轨每帧一键的动作，跑一次 `one_beat_occupancy`，把四个相位与上传账的读数留下。本票不改产品代码。

**Blocked by:** 无

**Status:** ready-for-agent

- [ ] 用 `tools/mmd_harness/scale_motion.py` 造出每轨每帧一键的动作，键总数与生成参数由读数点名
- [ ] 同一份动作跑 `one_beat_occupancy`，四个相位的读出与上传账一起落进 `build/bench-results/`
- [ ] 再跑一次同一份动作：键总数与相位调用次数逐格相同（样本可复现，不是一次性的）
- [ ] 报告里点名"每拍的哪几笔与键总数成正比"——不是猜，由两档键数的同一次跑内两臂之差给出
- [ ] 产品一个字节没改：本票只加读数与样本

## 今天的样子

现成的满帧样本是 206 轨 × 73 键 = 15038 键（`tools/mmd_harness/scale_motion.py:23-24`，与真动作 lamb-long 同量级），把 `keys_per_track` 提到 `span+1` 就是每轨每帧一键。目标"一拍 ≤ 25 ms"只写在 `benchmarks/one_beat_occupancy.py` 的 docstring 里，只记不判。

## 判不了什么

- 本票不判"卡不卡"：时长只进 bench，"不卡"由 19 那三条计数判据回答。
- 哪一相位最贵是本票的产出，不是它的前提——所以本票不预设答案。
