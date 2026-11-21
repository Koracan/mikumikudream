D:\Koracan\source\cpp\mikumikudream\.dsh\wt\glsl-integrate\.scratch\vulkan-glsl\issues\01-the-build-bakes-the-shaders-and-the-line-draws.md
1	# 01: 构建期烘着色器，线的两个 stage 先走这条路
2	
3	**What to build:** 视口里由 GPU 渲染器画出来的网格、坐标轴与手柄（线的两个 stage）改吃构建期烘好的 `.qsb`：构建期把 qsb 接进来并把这两个 stage 烘成 SPIR-V 与 HLSL 50 两份，运行期从 exe 的资源里装载。Windows 上 D3D11 的画面照旧，拿不到着色器时是具名拒绝而不是空画面。这次决定写进 ADR。
4	
5	**Blocked by:** None (can start immediately)
6	
7	**Status:** resolved
8	
9	- [x] configure 期能拿到 Qt 的 ShaderTools；缺它时 configure 红，不退化成"没有着色器的那一版"
10	- [x] 线的两个 stage 由一份 GLSL 源烘成 `.qsb`，文件里同时有 SPIR-V 与 HLSL 50 两个变体（qsb 默认只出 SPIR-V，必须显式列）
11	- [x] `.qsb` 编进窗口程序的资源，运行期按资源名装载；资源缺失或变体对不上时是具名拒绝，文本点名哪一段着色器、哪个后端
12	- [x] `render_frame(device=gpu)` 在 D3D11 臂上出一张含网格与坐标轴的 PNG，读数里没有失败行
13	- [x] 手柄那一层（像素坐标的线，同一对着色器、另一份 uniform）也在同一张图上，位置与迁移前一致
14	- [x] 相机那一份矩阵按 `row_major` 走：CPU 交上来的字节不转置，图上不出现翻转或错位
15	- [x] 窗口那一侧的 `beat_viewport` 在 D3D11 上不报失败，线照常画
16	- [x] 运行期依赖不多一项（qsb 只在构建期用）
17	- [x] ADR 一条 + `docs/adr/summary.md` 一行
(End of file - total 17 lines)
## Comments

读数（Windows / Intel Arc 130T，同一份 exe 的 D3D11 臂，702x643，.dsh/tda/miku.pmx 第 0 帧）：

- 画面 1354969 字节 sha256 f47adea578ab539806a828b4eb5d881f1aff95ea88edd1c669d47c4df20e2ede，与迁移前逐字节相同（0/451386 像素有差）。
- 两个 stage 的包各带 SPIR-V 100 与 HLSL 50 两个变体；缺资源与缺变体各有一句具名拒绝，两句都点名 wire.vert / wire.frag。
- 依赖表 21 项不变，exe 旁边没有 .qsb。
