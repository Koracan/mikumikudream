# 07: 曲线编辑的其余手势

**What to build:** Linear、Copy/Paste、All 与步进箭头补齐：Linear 写 MMD 的线性曲线，Copy/Paste 在键之间搬四数，All 一次写这条键的全部通道，步进箭头每按一次直接写一次键；已经相同的写答复 `no_op`。

**Blocked by:** 06

**Status:** ready-for-agent

- [ ] Linear 把当前通道写成 `(20,20,107,107)`；已经线性时不产生第二格
- [ ] Copy/Paste 在两条键之间搬四个数，读回答复一致，`undo` 一次
- [ ] All 勾上时四条/六条通道一起变，仍只一次键写与一格撤销
- [ ] 步进箭头每按一次改一个数并落一次键；Linear/Paste/步进不留下挂着的候选
- [ ] 表里仍没有只改曲线的编辑数据入口，窗口没有第二个编辑数据写入口
