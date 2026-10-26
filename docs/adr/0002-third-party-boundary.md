# 第三方边界：读侧 nanoem、写侧自研、求值以 saba 为起点

文件进出的读侧交 nanoem 的核心库（vendored，只取 MIT 的 `nanoem/` 子目录，`NANOEM_MINIMAL` 裁到只剩这一个 target，commit 钉死）。写侧自研（`src/io/`）：「未识别字段原样保留、不重排序」这条硬要求只有自己写写出端才成立——nanoem 的写出端实测会损坏数据（PMX 2.1 软体的顶点索引宽度用错、未识别尾部被静默丢弃、`info_length != 8` 时返回成功而模型为空、头部索引宽度按对象数重算、材质 point-draw 位连带清掉 bit1~3、VMD 插值键的 48 字节填充写成 0），而且它的 API 里没有任何「未识别块原样保留」的通道。无损的载体是我们保留的输入原字节加自研写出端。

求值器（骨骼求值、IK、付与与付与親、DeformAfterPhysics、物理步进顺序）以 saba（MIT）为起点改写；saba 未 vendor、未链接、未分发，但语义来源关系在 `THIRD_PARTY_NOTICES` 单列并保留其 MIT 声明。烘焙、控制骨架与塌陷自研。

nanoem 的 `emapp/`（MPL-2.0）只作行为参考，不复制其代码：MPL 是文件级 copyleft，搬进来之后「整个项目 MIT」就不再成立。

物理内核钉死 Bullet 2.76，来源是官方 tarball、零补丁，不是 nanoem 的子模块；我们的 nanoem 构建把它的物理扩展关掉（`NANOEM_ENABLE_BULLET=OFF`），物理由自己的步进器带。

解析仍按不可信输入对待：nanoem 自带 fuzz 与 test，我们在「C 结构 ↔ 内部场景模型」这一层另做边界检查，那一层必须有测试——它是两组数据结构之间唯一的转换点。

被否掉的替代：只用 saba（一个 writer 都没有，Bullet 版本未钉，也没有针对解析器的模糊测试）；全用 nanoem 并移植 `emapp/` 的求值器（把 MPL 的文件级义务带进仓库，且它与 GPU/ImGui/sokol 深度耦合）。
