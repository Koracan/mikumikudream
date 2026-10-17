# 自研工程文件格式，永不写出 .pmm

MikuMikuDream 的工程文件是自研的文本 JSON（带 schema 版本号），外部资产（PMX/VMD/音频）以相对路径引用，不内嵌。MMD 的 `.pmm` 只作为未来的只读导入候选，排在 v1 之后，且永不写出。理由是 `.pmm` 没有公开规范。动作内嵌而不引用（20 个样本里零个 `.vmd` 路径）。体积就是无压缩的键帧记录（`tianyi-gzqs.pmm` 的 12.32 MB 里有 96.6% 是 192,129 条 62 字节记录）。头部与多个状态块里还含有必须原样搬运的未初始化内存（`3girls.pmm` 的头部躺着一个栈指针 `0x7ffdeb58`），配件段在全部 20 个样本里都无法验证。把它当内部格式，等于把项目的存亡押在别人的内存布局上。

## Consequences

- 相对路径是对 `.pmm` 的一个明确改进：工程可整体移动、可进版本控制、可被脚本读写。
- 烘焙产物是可丢弃的 sidecar 缓存，不进工程文件。
- 内部动作数据用自有格式（完整精度）；VMD 只是进出交换格式。

## 修订（2026-10-03）：工程文件里那一格重力是**输入**，不是求值的副产品

工程文件有一格重力（`scene.physics.gravity`，读写都在 `project_file` 那一层）。它原来不可信：`build_world` 把 `scene.physics.gravity` 覆写成 Profile 的重力，那一格记的于是成了「最后一次 Profile 的重力」。载入 −50、跑一帧、写回 −98，用户改过的那一格既不可信也不可编辑。

今天那一格是真正的输入。世界的重力由 `ResolvedPhysicsInputs` 持有（`gravity` / `gravity_source` 两格），`build_world` 不再写 `scene.physics.gravity`。装载过工程时，会话那一层让有效重力取工程那一格，Profile 只提供默认值。没有工程时把 Profile 的默认值记进工程状态，因为存盘写的必须是「真的用过」的那一个。导出侧同理：会话把有效重力作为 `--gravity` 交给 `bake`，manifest 的 `physics_inputs` 记有效值与 `gravity_source`。

是否改变产物语义：是（用户改过重力时）。默认值今天与 Profile 相同，所以默认那几条产物不动（字节墙 `--check` 17 条产物 0 条不同）。判据：`tests/test_20_project_file.py`（载入重力 −50 的工程 → 跑过物理 → 写回的文件里仍是 −50；红臂实测 `[0.0, -98.0, 0.0] != [0.0, -50.0, 0.0]`）与 `tests/test_65_physics_in_the_window.py`（工程里 `gravity=[0,-50,0]` 的会话与「用 −50 烘焙」逐字节相同、与「用 −98 烘焙」不同）。
