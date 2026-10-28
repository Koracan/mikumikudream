# 02: GPU 渲染器单独一个文件夹

**What to build:** 把视口那一半里"画像素"的代码搬进 `src/gpu_render/`，让它有一个自己的名字与自己的边界；它不是一个新的 target。

**Why:** 用户原话："GPU 渲染器提取成一个单独的文件夹，它现在散落在 src\gui 里"；[ADR-0023](../../../docs/adr/0023-render-and-assembly.md) 里"RHI 绘制那一半住进 `src/gpu_render/`"那一条。

**Status:** resolved

- [x] `src/gpu_render/` 建起来，装上 `gpu_frame.{h,cpp}`、`render_core.{h,cpp}`、`texture_table.{h,cpp}`、`viewport_rhi.{h,cpp}`、`interface_layer_renderers.cpp`
- [x] `src/gui/CMakeLists.txt` 用**显式清单**把新文件夹的源文件加进 `mmdm_gui`：不新建 target、不调 `mmdm_register_module`（那会把 Qt 推进 `mmdm.exe` 的链接闭包）
- [x] `viewport_rhi.h` 不再 include `<QRhiWidget>`：请求里的后端换成渲染器自己的枚举，`QRhiWidget::Api` 到它的映射留在 `viewport.cpp` 那一侧
- [x] `test_151` 里写死的两个路径常量跟到新位置，其余三条断言（只编进一个 target / 只有一个 target 链接工具链 / 只有它读那个头）不变
- [x] `test_133` 那条"`/src/gui/` 的编译单元必须带 Qt include"扩到 `/src/gpu_render/`；`mmdm.exe` 的闭包里仍然一个 `qt6*` 都没有
- [x] `docs/build/qt-gui.md` 补一节说这个文件夹装什么、以及"文件夹不是 target"这件事
- [x] 不搬：`platform_plugin.*`、`interface_layer_operators.*`、`interface_layer_image_decoder.cpp`、`screenshot.*` 与整个窗口/控件那一层

## 评论

这一票不画一行新东西，可判的产物只有构建图与那两条判据。最容易踩的是三处：`src/gui` 的 GLOB 不递归（搬进子文件夹会静默不编译）、`mmdm_register_module` 会把 Qt 送进无界面那一版、静态库一旦声明 `Qt6::Gui` 就让"只有一个 target 链接工具链"变假。
