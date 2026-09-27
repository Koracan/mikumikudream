# IO 用 nanoem，求值用 saba，烘焙与控制骨架自研

文件进出交给 nanoem 的核心库（`nanoem/`，MIT；`NANOEM_MINIMAL` 可把它裁到只构建这一个 target，无 Qt，`fuzz/` 与 `test/` 齐备）：它读写 PMX / PMD / VMD / PMM / VPD / NMD，并把 Bullet 2.76 连同 `cmake/bullet-2.76.diff` 一并钉死。求值器（骨骼求值、IK、付与/付与親、DeformAfterPhysics、物理步进顺序）以 saba（MIT）为起点改写。烘焙、控制骨架与塌陷由我们自己实现。nanoem 的 `emapp/`（MPL-2.0，116k LOC，绑 GPU/ImGui/sokol）**只作为行为参考，不复制其代码**——MPL 是文件级 copyleft，搬进来之后"整个项目 MIT"就不再成立。

## Considered Options

- **只用 saba**：MIT 且求值器紧凑，但一个 writer 都没有（PMX/VMD/PMM 全要自己写），Bullet 版本未钉，也没有针对解析器的模糊测试。
- **全用 nanoem，包括移植 emapp 的求值器与烘焙命令**：省下写求值器的工作，但把 MPL 的文件级义务引入仓库，且 emapp 与 GPU/ImGui/sokol 深度耦合。

## Consequences

- 依赖新增 protobuf-c（BSD-2）。
- 需要一层 `nanoem` 的 C 结构 ↔ 内部场景模型的转换，并且这一层必须有测试：它是两个世界之间唯一的接缝。
- saba 的 PMX 解析器不再是主读取路径（读取交给 nanoem），因此已确认的 `PMXFile.cpp:205` 越界写只在保留该解析器时才有影响；我们吸收 saba 的主要目的是求值相关的代码（`MMDIkSolver`、`PMXModel` 的付与与变形顺序）。
- 解析仍按不可信输入对待：nanoem 自带 fuzz 与 test，我们在转换层另做边界检查。
