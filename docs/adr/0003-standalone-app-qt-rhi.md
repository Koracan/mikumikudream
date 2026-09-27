# 独立应用：Qt 外壳 + 自研 operator/keymap/undo 内核

MikuMikuDream 是独立应用，不自研 3D 视口的图形 API 绑定，也不长在 Blender 上。界面外壳用 Qt 6（经 aqtinstall 安装并钉死版本，动态链接以满足 LGPL），视口用 Qt 的 RHI（`QRhiWidget`），使同一份视口代码在 Windows 走 D3D11、在其他平台走 Metal/Vulkan/OpenGL，从而不依赖本机并不存在的 Vulkan SDK。"像 Blender"的实质是自研的 **operator / keymap / context / 撤销栈** 内核，而不是控件库。

## Considered Options

- **Blender fork**：GUI、Python 脚本、Rigify、Alembic 全部白送，但被 GPL 传染、永远追不上上游，且 Blender 的刚体与骨骼约束语义与 PMX 自带的求值规则（付与、付与親、IK、局部轴）是两套东西。
- **Blender 插件 + headless Blender 作 CLI**（MMDBridge 路线）：工程量小一个数量级，但物理内核就落在我们控制之外，而"忠实/可控的物理烘焙"正是本项目的存在理由。
- **自研 GPU UI**：可控但成本最高，收益不能覆盖。

## Consequences

- 撤销栈只记录编辑数据，求值结果（物理状态、蒙皮结果）永不进入撤销栈。
- 视口后端在运行时选择，不在编译期绑定。
- 范围是「从导入模型到交付给外部渲染器之前的全部步骤一站完成」：导入、动作编辑（含控制骨架）、物理烘焙、导出。GUI 的存在理由是这个工作台，不是渲染。
- 交付顺序是**先 CLI 后 GUI**：第一个里程碑是纯 CLI 的垂直切片。
