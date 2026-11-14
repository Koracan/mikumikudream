# 10e2: `render_frame --device gpu` 回到影子前端（并经渲染器表）

**What to build:** 10e 让影子视口自己建了设备并画出了装配交下来的那批，但 `render_frame --device gpu`（**画一张 PNG**，不是视口）在影子前端上**没有那一格**：`gpu_frame.cpp` 取设备走 `session::the_offscreen_session()`，那条入口会造旧 `AppSessionHost`（连带 ControlPort 与脚本解释器），影子前端链不上，所以 10e 的显式清单里没有它。切换之后这会是**产品回退**：真有显示设备的机器上，GUI 那枚也画不出 GPU 帧。

**Blocked by:** 10e（已合并）

**Status:** ready-for-agent

- [ ] 设备来自**窗口**（`MainWindow` 手里那一台，10e 已如此），不是 `session::the_offscreen_session()`；`gpu_frame.cpp` 与 `interface_layer_renderers.cpp` 按显式清单进影子前端目标（ADR 0023 第 11 行的做法）
- [ ] `mmdm_gui_next.exe` 的渲染器表里 `render_frame.device` 有 `cpu` 与 `gpu` 两格，且 `gpu` **真的答得出**；`mmdm_next.exe`（命令行那枚）表里**只有 `cpu`**——ADR 0023 第 5 行：表里没有那一格就是具名拒绝
- [ ] **判据（不许与 CPU 光栅比）**：同一帧同一像素对，`--device gpu` 画出的 PNG 与 `--device cpu` 画出的**必须不同**，差异归到已知的两处设计差别（材质、骨骼叠加层）；把一段材质的 diffuse 改一格，GPU 那一张变、CPU 那一张不变——**这就是“材质只被 GPU 读”的证明**
- [ ] 同一枚 exe、同一输入画两次逐字节相同（字节一致承诺本身）
- [ ] **这台机器没有显示器也画得出**：10e 已经证明离屏建 D3D11 设备 + 纹理目标 + 回读可以跑（`devices=1 targets=1 pipelines=1`），所以 `--device gpu` 的“能不能画”应当问**能不能拿到 QRhi**，不是问“平台插件是不是 offscreen”。旧的 `offscreen 平台 ⇒ 没有 gpu 渲染器` 那条判定要按这个改，并用一条读数证明（离屏上 `--device gpu` 画出 PNG）
- [ ] 影子树零旧层 include；器械 `failures=0`；fast 134；full 196；旧 `mmdm_gui.exe` 仍能编能跑

## Comments

为什么单独立票：这是**产品回退**，不是“另一件事”。ADR 0023 说 gpu 成员只在链了界面层的版本里存在——影子前端就是那个版本，它必须有那一格。

为什么判据里没有“与旧那枚的 GPU 画面对比”：情形 3（拿旧行为约束新产品）。判据是“材质被读、叠加层被画、两枚渲染器必须不同、同一枚两次相同”。
