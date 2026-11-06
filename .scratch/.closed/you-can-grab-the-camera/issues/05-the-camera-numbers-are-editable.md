# 05: 相机那几个数是可编辑的

**What to build:** 数值入口与属性面板那一页接上：一份分量闭集（注视点三点、角度三点、距离、视场角、透视）；`preview` 只持候选（画面跟着走、不写键、不开撤销），`commit` 走与回车同一个写入口、一条撤销。对外只说数据层的语言（角度是弧度、距离是负数、视场角是整数度），给人看的那一套换算只住在窗口。

**Blocked by:** 02、03

**Status:** resolved

- [x] 每个分量都能 preview 与 commit；preview 期间撤销栈不动，commit 落一条撤销
- [x] 面板里敲数时画面跟着走，它的落笔与回车那条路是同一条
- [x] 视场角给小数被具名拒绝；面板显示度、写下去是弧度、距离的符号只在一处换算
- [x] 透视那一格同样读得出、写得下

## Comments

Implemented and merged: commit 4f926406 (merge 5c5ed490). edit_camera(component, value, phase) over one closed set in eval/camera_components, the panel writes through the same candidate and the Return's writer, the degrees/positive-distance conversion lives once in the window; criteria test_392, test_393.
