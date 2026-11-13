# 10e: 视口重新画起来（RHI 那一半）

**What to build:** 影子界面层的视口今天是个占位——它不持有绘图设备，所以 `--smoke-test` 少的那一行（`released devices=0`）不是漏印，而是**它确实什么都没持有**。这一票把真正的视口画回来：`src/gui_next` 里写 RHI 视口，把存储里装配好的那一批（`ViewportScene`）上传、画到控件上。

**Blocked by:** 10b4b（影子窗口与 36 条界面算子）

**Status:** ready-for-agent

- [ ] 视口控件在 `src/gui_next/`：`gpu_render/` 那一层**照用**（它只吃批，不吃会话），`src/gui/viewport.cpp`（597 行）的**行为**重写，不 cp
- [ ] 批从哪来：`the_derived_store()` 的装配那一槽（10b1），站点那一对像素从 `view.gesture().site` 读
- [ ] `phase_ledger.h`（旧层唯一的计时帮手，`viewport.cpp` 只引它一处）要么搬进 `host_next`/`operators_next`，要么用新的记账替掉——**不许 include 旧层**
- [ ] `--smoke-test` 那一行回到与旧那枚逐字相同（`released devices=N targets=M pipelines=P static_geometry_uploads=Q`），N/M/P/Q 由真实设备与真实管线算出
- [ ] **判据（这一条最要紧）**：同一帧、同一视口像素对，界面层画出来的那一帧与 `render_frame`（CPU 光栅）画出来的那一帧在内容上一致——贴两边的读数（像素差的中位数与最大差，或一张对比摘要），并说明为什么允许差异（抗锯齿、纹理过滤、色彩空间）
- [ ] 设备释放那一行在退出时打出，且 `targets`/`pipelines` 非零（证明真建过）
- [ ] 影子树零旧层 include；器械 `failures=0`；fast 134 绿；full 196 绿

## Comments

为什么单独立一票：切换（10c）不能用一个占位视口去切——那等于把 GPU 画面弄丢。这一票绿之前，10c 的“切换”不许做。

判据为什么拿 CPU 光栅比：`render_frame` 画的是同一批、同一相机、同一帧，而它已经在 06b 里被证明是值的函数（两次画出同一份字节）。两条路画同一批，差异应当只在光栅化与过滤上——**这比“看起来对”硬得多**。
