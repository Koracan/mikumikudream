# 自研工程文件格式，永不写出 .pmm

MikuMikuDream 的工程文件是自研的文本 JSON（带 schema 版本号），外部资产（PMX/VMD/音频）以**相对路径引用**、不内嵌。MMD 的 `.pmm` 只作为未来的**只读导入**候选，排在 v1 之后，且永不写出。理由：`.pmm` 没有公开规范；动作是内嵌的而不是引用的（20 个样本里零个 `.vmd` 路径）；体积就是无压缩的键帧记录（`tianyi-gzqs.pmm` 的 12.32 MB 里有 96.6% 是 192,129 条 62 字节记录）；头部与多个状态块里含有必须原样搬运的**未初始化内存**（`3girls.pmm` 的头部躺着一个栈指针 `0x7ffdeb58`）；配件段在全部 20 个样本里都无法验证。把它当内部格式，等于把项目的存亡押在别人的内存布局上。

## Consequences

- 相对路径是对 `.pmm` 的一个明确改进：工程可整体移动、可进版本控制、可被脚本读写。
- 烘焙产物是可丢弃的 sidecar 缓存，不进工程文件。
- 内部动作数据用自有格式（完整精度）；VMD 只是进出交换格式。

## 修订（2026-10-03）：工程文件里那一格重力是**输入**，不是求值的副产品

工程文件有一格重力（存：`src/session/timeline.cpp:1532`；读：`:751`）。它原来**不可信**：`build_world` 把 `scene.physics.gravity` 覆写成 Profile 的重力，于是那一格记的是「最后一次 Profile 的重力」—— 载入 −50、跑一帧、写回 −98；用户改过的那一格既不可信也不可编辑。

今天那一格是**真正的输入**：世界的重力由 `ResolvedPhysicsInputs` 持有（`src/physics/physics_inputs.h:95-98` 的 `gravity` / `gravity_source`），`build_world` 不再写 `scene.physics.gravity`（`src/physics/bullet_physics_stepper.cpp:298-302`）；装载过工程时，有效重力就取工程那一格、Profile 只提供默认值（`src/session/timeline.cpp:980-994`）；没有工程时把 Profile 的默认值记进工程状态，因为存盘写的必须是「真的用过」的那一个（`src/session/timeline.cpp:990-994`）。导出侧同理：会话把有效重力作为 `--gravity` 交给 `bake`（`src/session/app_session.cpp:1417-1421`），manifest 的 `physics_inputs` 记有效值与 `gravity_source`（`src/bake/bake_operator.cpp:1193-1198`）。

**是否改变产物语义：是**（用户改过重力时）—— 默认值今天与 Profile 相同，所以默认那几条产物不动（字节墙 `--check` 17 条产物 0 条不同）。判据：`tests/test_20_project_file.py`（载入重力 −50 的工程 → 跑过物理 → 写回的文件里仍是 −50；红臂实测 `[0.0, -98.0, 0.0] != [0.0, -50.0, 0.0]`）与 `tests/test_65_physics_in_the_window.py`（工程里 `gravity=[0,-50,0]` 的会话与「用 −50 烘焙」逐字节相同、与「用 −98 烘焙」不同）。
