D:\Koracan\source\cpp\mikumikudream\.dsh\wt\glsl-integrate\.scratch\vulkan-glsl\issues\04-the-model-and-its-material.md
1	# 04: 模型的两个 stage 搬完，蒙皮与材质照旧
2	
3	**What to build:** 模型那一对着色器（顶点阶段自己蒙皮、片元阶段读材质段）改吃同一份烘好的资源。四格管线（剔除/不剔除 × 不透明/半透明）都建得出来，D3D11 上画出与迁移前同样的模型，Vulkan 上也出图（差异留到下一张票收口）。
4	
5	**Blocked by:** 02
6	
7	**Status:** resolved
8	
9	- [x] 蒙皮（BDEF1 / BDEF2 / BDEF4 / SDEF 与形态）在顶点阶段照旧，顶点流与 CPU 那一侧同一份算式
10	- [x] 形态偏移表仍走 RGBA32F 纹理与 texelFetch，不改成缓冲
11	- [x] 材质段（漫反射、不透明度、环境色、高光、toon、球面、alpha test、两种混合）在 D3D11 臂上出图，观感不变
12	- [x] 四格管线都建得出来；半透明那一格仍是不写深度、开混合
13	- [x] 拿不到贴图时那一段仍画 1x1 品红，读数里仍有那几行
14	- [x] 顶点输出与片元输入对得上：位置语义那一格不在片元的输入里
15	- [x] Vulkan 臂上也能出图（这一张不要求两臂一致）
(End of file - total 15 lines)
## Comments

读数：改吃烘好的包之后，D3D11 臂的 702x643 模型图与迁移前逐字节相同（1354969 字节 sha256 f47adea578ab539806a828b4eb5d881f1aff95ea88edd1c669d47c4df20e2ede，0/451386 像素有差），四格管线都建得出来，半透明那一格仍是不写深度、开混合。

Vulkan 臂的同一批：sha256 513c037a…，与 D3D11 臂差 365 个像素，其中 363 个是网格/坐标轴的线（见票 02），另外 2 个各差 1 个通道单位——那是生成 HLSL 把 normalize(vec3(0.35, 0.80, -0.45)) 在双精度里折叠一次的结果，与迁移前的推算一致，肉眼不可见。模型与材质本身两臂逐像素相同。
