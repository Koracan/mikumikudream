# Qt 外壳，实质是自研 operator/keymap/undo 内核

本仓是独立应用：不自研图形 API 绑定。外壳用 Qt 6（钉死版本、动态链接以满足 LGPL），视口走 Qt RHI——同一份视口代码在 Windows 走 D3D11、其他平台走 Metal/Vulkan/OpenGL，后端运行时选。「像 Blender」的实质是自研的 operator / keymap / context / 撤销栈 内核，控件库只提供控件。

范围是从导入模型到交付给外部渲染器之前的全部步骤：导入、动作编辑（含控制器）、物理烘焙、导出；渲染不在其中。撤销栈只记编辑数据，求值结果与物理状态永不进栈。

被否掉的替代：Blender fork（GPL 传染、永远追不上上游，且它的刚体与约束语义与 PMX 自带的求值规则是两套东西）；Blender 插件加无头 Blender 当 CLI（物理内核落在我们控制之外，而可控的物理烘焙正是本项目的存在理由）；自研 GPU UI（成本最高，收益不覆盖）。
