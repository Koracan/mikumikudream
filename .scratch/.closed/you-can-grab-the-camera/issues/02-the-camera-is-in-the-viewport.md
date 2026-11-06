# 02: 相机在视口里存在

**What to build:** 场景相机成为视口里看得见、点得中的东西。大纲视图里点相机那一行就选中它：骨那一组清空、读数说出选中是相机、属性面板出现相机那一页（注视点、角度、距离、视场角、透视）。视口里画出它的视锥与注视点圆点，点那个圆点也选中它；选中时整块是橙、未选中偏暗。选中之后 `g` 与 `r` 找得到它，拖动本身是下一张票。

**Blocked by:** 01

**Status:** resolved

- [x] 点相机行之后读数说选中是相机、骨那一组空了
- [x] 视口里画出了视锥与注视点；点注视点选中相机，点偏了不选
- [x] 选中与未选中两档颜色看得出来；画多大与点得多大是同一处
- [x] 属性面板在选中相机时显示那五个数，且读的是这一帧的取景

## Comments

Implemented and merged: commit 41e3a5e9 (merge 604da6df). the scene camera is a selection cell (selected_camera), the frustum and gaze dot draw and pick on one size declaration, the properties panel gained a read-only camera page; criteria test_387, test_388.
