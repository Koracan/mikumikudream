# 独立应用：Qt 外壳 + 自研 operator/keymap/undo 内核

本仓是独立应用：不自研图形 API 绑定，也不以 Blender 为基础。外壳用 Qt 6（钉死版本、动态链接以满足 LGPL），视口用 Qt RHI（`QRhiWidget`）——同一份视口代码在 Windows 走 D3D11、其他平台走 Metal/Vulkan/OpenGL，后端在运行时选、不在编译期绑定。「像 Blender」的实质是自研的 operator / keymap / context / 撤销栈 内核，控件库只提供控件。

范围是「从导入模型到交付给外部渲染器之前的全部步骤一站完成」：导入、动作编辑（含控制骨架）、物理烘焙、导出；渲染不在其中，那是消费者的事。

撤销栈只记编辑数据，求值结果（物理状态、蒙皮结果）永不进撤销栈。

被否掉的替代：Blender fork（GPL 传染、永远追不上上游，而且 Blender 的刚体与约束语义与 PMX 自带的求值规则是两套东西）；Blender 插件加无头 Blender 当 CLI（物理内核就落在我们控制之外，而可控的物理烘焙正是本项目的存在理由）；自研 GPU UI（成本最高，收益不覆盖）。
