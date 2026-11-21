# 02: 同一份程序在 Vulkan 上画出一根线

**What to build:** 同一份可执行文件在 `MMDM_RHI_BACKEND=vulkan` 下画出与 D3D11 臂同样的线图。Vulkan 的头接进构建并在 configure 期断言（仓库里已有 vendored 的那一份）；窗口的 scene graph 后端由程序显式钉住；离屏那一侧的默认后端按平台给；后端之间的裁剪空间差异在构造渲染帧的那一侧补上。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] vendored 的 Vulkan 头在窗口程序那一侧的 include 路径里；configure 期断言它在，缺了就红
- [ ] Vulkan 分支不再由 `__has_include` 决定有没有，而由那条断言保证
- [ ] 离屏默认后端：Linux 是 vulkan、Windows 是 d3d11；`--rhi vulkan` 在 Linux 上真的建出设备
- [ ] 窗口在 Linux 上默认跑 Vulkan，不再跟随 Qt 的 OpenGL 默认
- [ ] `render_frame(device=gpu)` 在 Vulkan 臂上出一张线图，读数行报 `backend=Vulkan`
- [ ] 同一批、两个 `MMDM_RHI_BACKEND` 值出来的两张线图逐通道差 ≤2（线不剔除，这一条验的是裁剪空间）
- [ ] 窗口那一侧的 `beat_viewport` 在 Vulkan 上不报失败，线照常画
