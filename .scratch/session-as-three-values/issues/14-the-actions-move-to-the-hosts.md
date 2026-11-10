# 14: 界面级动作搬到宿主

**What to build:** 打开、装载、指针、导航、选行、步进、播放这些一次用户动作合成好几步调用的串，从会话搬到三个宿主，按 04 统一之后的那一份写法。

**Blocked by:** 04, 09

**Status:** ready-for-agent

- [ ] 每条动作在界面、控制口、命令行三条路上给出同一份读数（举三处可复核的例子）
- [ ] 读数：会话上这类动作方法归零
- [ ] 行为判据（拖动、播放、选行、步进、打开装载）原样绿

## 票 05b 的第二半并进来了（实测之后）

要让会话里那 8 处按名调用消失，必须先让「谁发起」那段代码离开会话。它比票面写的大：约 2500 行、18 个文件。

- `AppSession` 六个动作体：`delete_key`（105 行）、`hold_morph_weight`（110）、`camera_set_key`（50）、`edit_camera`（65）、`keypose`（80）、`collapse_controllers`（60），外加 `edit_pose`（50）
- `GizmoSession` 写入那一半：`run_keypose_op`（280）、`key_the_camera`（35）、`key_the_controller`（90）、`edit_pose_component`（100）、`run_takeover_for`（30）
- `TimelineSession::collapse_controllers` 里那一处（函数本身 500 行）
- 两张声明表（`session_decls.cpp` / `session_rows.cpp`，1978 行）指着的实现也要跟着上去，否则循环链接
- `edit_seam` 那 6 个活的缝函数跟着上去；13 个活调用点跟着各自的动作体上去

**形状只准一种**：发起写的那段代码住在会话之上；`GizmoSession` 那一半拆成「说写什么（一个值）/ 谁写 / 写完收尾」（答案文本、日志行序、`--api-json` 字节一个不许动）。不许 friend、不许回调钩子、不许「稍后再写」的挂点。

验收：会话里按名调用 8 → 1（剩 `digest`，归票 13）；`edit_seam.h` 不再被 `src/session` 下任何文件 include。

