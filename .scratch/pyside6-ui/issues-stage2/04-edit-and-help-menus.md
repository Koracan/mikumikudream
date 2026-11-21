# 04: Edit / Help 菜单

**What to build:** Edit 的撤销、重做、写键、起始帧，以及 Help 的用法、关于，都变成静态 QML 行；撤销/重做按历史变灰，起始帧仍弹 Stage 1 的整数框，Help 仍显示原来的文字。

**Blocked by:** 02, 03

**Status:** ready-for-agent

- [ ] Undo/Redo 行在历史空/满时 enabled 正确，触发后历史移动。
- [ ] Keypose 行把当前帧的姿势写成键，与旧行一致。
- [ ] 起始帧行走 `commands`，弹整数框，写入 `start_frame`。
- [ ] Help 的 Usage/About 行显示与旧行相同的文字。
- [ ] 六行的 label 与快捷键由翻译 pass 填，切换语言后更新。
