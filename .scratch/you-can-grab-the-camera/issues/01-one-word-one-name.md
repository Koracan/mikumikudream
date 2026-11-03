# 01: 一个词一个名字

**What to build:** 把两个相机与那条移动视角的算子的名字一次对准，不夹带任何行为变化。那条算子改名为 `move_view`（它的语义是"移动我此刻正在看的那台"）；"对齐"手势整个退休——它的菜单行、能力行、文案与它读的那条路一起消失，因为"取消附着"就是它；会话相机在代码与词表里改名为场景相机，它的读数格跟着改名。改完这一跑里没有一处还叫旧名字，快档全绿。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 算子面只剩 `move_view`，手势闭集是轨道 / 平移 / 推拉三档；叫旧名字的调用具名拒绝
- [x] "对齐"那条菜单行、能力行与它的文案都不在了，View 那组菜单少一行
- [x] 代码与读数里旧的那个名字一处不剩，词表与 ADR 用新名字
- [x] 快档全绿；为改名而改的判据只换名字，没有丢判点

## Comments

Implemented and merged: commit f8c96382 (merge c155092b). move_camera -> move_view, the align gesture retired, session camera -> scene camera; operator table + window paths + i18n followed.
