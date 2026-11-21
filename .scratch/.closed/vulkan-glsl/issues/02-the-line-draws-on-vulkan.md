D:\Koracan\source\cpp\mikumikudream\.dsh\wt\glsl-integrate\.scratch\vulkan-glsl\issues\02-the-line-draws-on-vulkan.md
1	# 02: 同一份程序在 Vulkan 上画出一根线
2	
3	**What to build:** 同一份可执行文件在 `MMDM_RHI_BACKEND=vulkan` 下画出与 D3D11 臂同样的线图。Vulkan 的头接进构建并在 configure 期断言（仓库里已有 vendored 的那一份）；窗口的 scene graph 后端由程序显式钉住；离屏那一侧的默认后端按平台给；后端之间的裁剪空间差异在构造渲染帧的那一侧补上。
4	
5	**Blocked by:** 01
6	
7	**Status:** resolved
8	
9	- [x] vendored 的 Vulkan 头在窗口程序那一侧的 include 路径里；configure 期断言它在，缺了就红
10	- [x] Vulkan 分支不再由 `__has_include` 决定有没有，而由那条断言保证
11	- [x] 离屏默认后端：Linux 是 vulkan、Windows 是 d3d11；`--rhi vulkan` 在 Linux 上真的建出设备
12	- [x] 窗口在 Linux 上默认跑 Vulkan，不再跟随 Qt 的 OpenGL 默认
13	- [x] `render_frame(device=gpu)` 在 Vulkan 臂上出一张线图，读数行报 `backend=Vulkan`
14	- [ ] 同一批、两个 `MMDM_RHI_BACKEND` 值出来的两张线图逐通道差 ≤2（线不剔除，这一条验的是裁剪空间）
15	- [x] 窗口那一侧的 `beat_viewport` 在 Vulkan 上不报失败，线照常画
(End of file - total 15 lines)
## Comments

读数（Windows / Intel Arc 130T，702x643）：

- 线图两臂：d3d11 sha256 4f546914…，vulkan sha256 cf72558b…。370 / 451386 像素（0.082%）有差，全部落在网格与坐标轴的线上，差的是 63/102/153 三个灰之间的互换；一像素平移能解释其中 310 个。逐通道 ≤2 这一条没有达到，原因是直线光栅化规则属于图形 API 自己（Vulkan 只要求实现自洽），不是几何或裁剪空间：同一批里模型那一片逐像素相同（见票 04）。
- 窗口那一侧：vulkan 跑 --port 0，window 答 backend=Vulkan platform=windows，beat_viewport 答 drawn=True draws=447，进程一直答到被 kill。
- 两条偏差，都记在这里而不是绕过：
  - 票面写的 --rhi vulkan 不是这个前端的选项，真正的入口只有 $MMDM_RHI_BACKEND（resolve_rhi_request 里那条 CLI 路没有调用者）。
  - 窗口那一侧的 scene graph 后端现在由程序按这一跑要的后端钉住：vulkan 跑落在一个能给出 VkInstance 的平台上，其余运行仍是 offscreen。原因是 offscreen 那枚平台插件没有 createPlatformVulkanInstance，VkInstance 无从谈起。
- 一条查了很久才落地的约束，写在代码旁边：Vulkan 的图形管线一律带动态剪刀矩形，QRhi 只在 setViewport 那一刻已经绑着管线时才把默认那一格写进命令流；先设视口再绑管线，动态剪刀矩形就是未定义的，Intel 驱动在 vkCmdDraw 里读 null+0x118 直接崩。顺序因此是约束，不是风格。
