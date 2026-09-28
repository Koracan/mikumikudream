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

## 修订（2026-09-28）：IO 的**读侧**交 nanoem，**写侧**改为自研

**触发这条修订的新事实**（本机实测，证据：`.scratch/cli-bake-pipeline/recon/nanoem-recon.md`）：

- nanoem 核心库在 MSVC 14.51 / cmake 4.3.1 下**能编**：`-DNANOEM_MINIMAL=ON -DNANOEM_ENABLE_BULLET=OFF`
  （`NANOEM_MINIMAL` 默认 ON 仍会构建 bullet 物理扩展，那是**唯一**真失败面：`BULLET_INCLUDE_DIR NOTFOUND`）。
  产物 9~12 个 C 文件、`nanoem.lib` 1.93~2.20 MiB，MIT，commit 钉死 `30acffaa29f5d2eb9e997d69418f2e4b97b5894f`。
  protobuf-c **只被 NMD 需要**（`-DNANOEM_ENABLE_NMD=OFF` 可去掉）；VMD 读写在 `nanoem.c` 里，不受它影响。
- **读侧可信**：真实资产 `test.pmx`（9631 B / 140 骨骼 / 30 形态 / 9 标签）读→写往返 **0 字节差异**；
  骨骼 flag 按 raw u16 读写（`nanoem.c:1855` / `mutable.c:4323`）所以未用位保留；软体的 anchor/pinned 读得对。
- **写侧不满足「语义无损」这条硬要求**，且不是小瑕疵：
  - **PMX 2.1 软体写出会损坏数据**：读 anchor 顶点索引用 `vertex_index_size`（`nanoem.c:3228`），写却用 `rigid_body_index_size`（`mutable.c:7692`）。
    实测：nanoem 写出的文件被 nanoem 自己读回来时 `pinnedVertexIndices` 从 1 变 0。真·软体模型恰好是「顶点多 + 刚体少」，几乎必踩。
  - 未识别尾部数据**静默丢弃**：`nanoem.c:4856` 丢弃了 `nanoemModelParsePMX` 的返回值，使该函数内部以 `nanoemBufferIsEnd` 结尾的检查成为死代码。
  - `info_length != 8` 时**返回成功但模型为空**（`nanoem.c:4843-4857`）→ 静默全量数据丢失。
  - 写出时头部索引宽度**按对象数重算**（`mutable.c:8750-8755`）→ 非最小索引宽度的文件不逐字节保真。
  - 材质 point-draw 位会连带清掉 bit1/2/3（`nanoem.c:1682-1689`）。
  - VMD 插值键的 48 字节填充被写成 0（`mutable.c:540-547`）。
  - **API 里没有任何「未识别块原样保留」通道**（没有 raw chunk / opaque blob 访问器）。

**决定：原文「文件进出交给 nanoem 的核心库」收窄为只覆盖读侧。**

- **读**（PMX / PMD / VMD 的字节 → 结构）：交 nanoem，vendored 且钉死 commit，只取 MIT 的 `nanoem/` 子目录。
- **写**（结构 → 字节）：由我们自研（`src/io/` 写侧）。「未识别字段原样保留、不重排序」这条要求，只有自己写写出端才成立。
- **无损的载体**是我们自己保留的**输入原字节** + 自研写出端，不指望 nanoem 提供。
- 接入时已知的接口疣（写进票 03 的约束）：Win32 的 `nanoemUnicodeStringFactoryCreateEXT`（`ext/mbwc.c:344`）**没有任何随库头文件声明它**，要自己 extern；
  静态构建**没有 install 规则**（`install()` 只在 `if(BUILD_SHARED_LIBS)` 里，`nanoem/CMakeLists.txt:155-166`），只能 `add_subdirectory`；
  nanoem 自己的构建会塞 `/MT` 覆盖我们的 `/MD`，必须在 `add_subdirectory` 之后**强制** `MSVC_RUNTIME_LIBRARY "MultiThreadedDLL"` 并用链接有无 `LNK2038` 验证。

**未变的部分**：求值器以 saba 为起点改写、烘焙/塌陷/控制骨架自研、`emapp/` 只作行为参考不复制（MPL 的文件级 copyleft 义务因此不进仓库）。

（2026-09-28 补记：上面这句「**求值器以 saba 为起点改写**」在许可上是**有后果**的 ——
saba 虽然未 vendor、未链接、未分发，但求值器与它的语义来源关系已在 `THIRD_PARTY_NOTICES` §5 单列，
并保留其 MIT 声明。理由、边界与「**未做逐行比对**」这一未收口项见 ADR-0005 的**第二个**修订段
「修订（2026-09-28，之二）」。）

