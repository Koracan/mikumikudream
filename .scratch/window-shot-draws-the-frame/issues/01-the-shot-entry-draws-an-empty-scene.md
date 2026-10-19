# 01: viewport_render --shot 画出的是空场景（窗口拿空装配盖掉了数据路径那一批）

**What to build:** 让 `mmdm_gui.exe viewport_render --model ... --motion ... --shot <png>` 在真窗口上写出**它当帧画的那一帧**，而不是只有清屏色的空图。

**证据（渲染系统那一批的票 05 在实现时测的，未修）**

- 同一条命令、同一模型：`--shot` 写出的 PNG 只有一种颜色（报告行 `colors=1`，唯一颜色就是清屏色），同一模型走 `window_probe --shot` 拍的整窗图是画得出来的（`colors=245`，两块材质色各上万像素）。
- 不是 `QRhiWidget::grabFramebuffer` 抓错了帧：Qt 那个函数会先 `q->render(cb)` 再 `readBackTexture`，抓到的正是那次重画的帧。
- 真实成因链（临时埋点实测，已撤）：第一帧 `drawn=2`、`scene_instances=2`；之后每帧 `drawn=0`、`scene_instances=0`、`identity=''`。即 `MainWindow::the_viewport_pixels_moved()` -> `show_the_session_now()` -> `session_.assemble_viewport()` 在**没有会话**时交出一份空装配，`hand_over_session_scene(ViewportScene{})` 把数据路径那一批盖掉。`viewport_render` 只调 `set_scene`，没有把这一批送进会话。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] 真窗口上 `viewport_render --shot` 的 PNG 里模型像素数大于零，且与同一次跑里 `window_probe --shot` 那张整窗图里模型占视口高度的比例对得上（容差写清，同一次跑内两臂之差，不比存盘基线）
- [ ] 离屏平台上仍是既有口径：具名拒绝且不留 PNG（那一条判据不许因为这次改动变松）
- [ ] 反证：把空装配盖回去（或让入口不再把这一批送进会话），第一条判据必须红并点名图里没有模型像素
- [ ] 判据仍走产品自己的前端（窗口那一跑的结构化读数与盘上产物），不新开内部接缝

**为什么单独记一票：** 它不属于渲染系统那八张票的任何一张（票 05 只抽核心、不改行为；票 06 只加 gpu 成员与背景色），而是那条既有入口自己的缺陷。
