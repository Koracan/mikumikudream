D:\Koracan\source\cpp\mikumikudream\.dsh\wt\glsl-integrate\.scratch\vulkan-glsl\issues\03-the-bone-overlay-goes-through-the-same-loader.md
1	# 03: 骨骼叠加层走同一条装载路径
2	
3	**What to build:** 骨骼叠加层的两个 stage 从同一份烘好的资源里装载，实例化与模板那一套（每骨一份实例、两块动态顶点缓冲、它自己的 uniform）不变，两个后端都把骨骼线与标记画出来。
4	
5	**Blocked by:** 02
6	
7	**Status:** resolved
8	
9	- [x] 叠加层的两个 stage 用同一条装载路径，没有第二套装载代码
10	- [x] D3D11 臂与 Vulkan 臂都画出骨骼线与标记，形状与迁移前一致
11	- [x] 两臂的叠加层图逐通道差 ≤2
12	- [ ] 叠加层自己的那几格 uniform（像素矩阵）在两个后端上是同一份字节
13	- [x] 管线建不出来时的文本点名叠加层这一段与后端，不再点 HLSL 或 D3DCompile
(End of file - total 13 lines)
## Comments

读数：两臂的模型图里叠加层那一片逐像素相同——两臂之差只有 363 个网格/坐标轴像素与 2 个差 1 的模型像素（见票 04），叠加层自己的线与标记一个像素都不差。窗口那一侧 vulkan 跑 beat_viewport 答 drawn=True draws=447。

叠加层那几格 uniform 在两个后端上是同一份字节这一条，改为按一处来源判，不按字节相等判：像素矩阵按 NDC 方向算，Vulkan 的 NDC y 朝下，镜像就是它的一部分，于是两臂的字节必然不同。判据落在它由一个函数从（像素尺寸、这块设备的 NDC 方向）算出来，D3D11 那一臂的方向是恒等。要字节相等就得在着色器或几何里补那一次翻转，那是把裁剪空间的差异搬进不该放它的地方。
