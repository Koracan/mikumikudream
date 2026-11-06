# 08: 常驻拍归宿主

**What to build:** 装配、推世界、交接都在宿主那一侧，窗口只收画面。逐帧那条路不再持会话，"不可见也照样有画面"仍然成立。

**Blocked by:** None (can start immediately)

**Status:** landed（main `1b8ae32a`）。

- [x] 装配、推世界、交接都不在窗口那一侧发生
- [x] 窗口一拍都不自己装配，只收已经装好的那一批
- [x] 两份预览的差别仍只剩推不推世界
- [x] 窗口不可见、无窗的一跑照样有画面
- [x] 控件的刷新仍然不与那一拍互相代劳

**技术 lead 的独立复核**：
- 装配 / 推世界 / 交接搬进 `control/resident_beat.*`，`src/gui/` 一处不剩（grep）。
- 窗口不可见那一跑照样装配与交接（`assembly 9 / hand_over 9 / drawn 0`）。
