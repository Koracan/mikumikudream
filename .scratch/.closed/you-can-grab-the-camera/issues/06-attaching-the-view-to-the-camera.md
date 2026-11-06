# 06: 视角附着到相机

**What to build:** 一格会话状态与它那一行菜单：附着之后视口用的就是场景相机这一帧的取景，中键、Shift 加中键、滚轮分别写角度、注视点、距离（中键只绕自己的注视点转；手势与相机的对应关系照 ADR 0044），俯仰与距离的夹取不生效；那些手势持候选、回车落键；附着时相机图形不画也不点；关掉附着就回到编辑器相机，取景不跳。导出面与无头跑一格不动。

**Blocked by:** 03

**Status:** resolved

- [x] 打开附着后视口画的是场景相机；菜单那一行的勾选态读会话那一格
- [x] 附着时三格手势各写一个数，画面立刻跟着走，撤销栈要到回车才动
- [x] 把一台取景在夹取边界之外的相机挂上去再拖，一个数都没被夹到那条边界
- [x] 附着时视锥与注视点不画、点不中；关掉之后回到编辑器相机且取景不跳
- [x] 同一次跑里，附着前后渲染帧与无头读数那一台相机逐位相同

## Comments

Implemented and merged: commit d00b0c72, 943cca87 (merge 5c9da3f8). one session cell attaches the view; while attached the three gestures write the scene camera (no clamp), Return lands the key, the gizmo is not drawn or picked, detaching keeps the picture; criteria test_394, test_395.
