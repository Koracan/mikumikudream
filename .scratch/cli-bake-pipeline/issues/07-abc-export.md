# 07: ABC 导出

**What to build:** 交付一条与 VMD 平行的、面向外部渲染器的通路：逐帧的最终几何。

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] 逐帧蒙皮顶点被导出为外部软件可读的 ABC
- [ ] 不含相机轨道（相机走 VMD 相机轨道）
- [ ] 帧率与采样率来自场景的仿真设置，并与 manifest 记录一致
- [ ] 用外部读取器（无头 Blender 导入）验证帧数与顶点位置在容差内一致
