# 第三方：读 nanoem、写自研、求值从 saba 来

文件进出的读侧交 nanoem 的核心库（vendored，只取 MIT 的 `nanoem/` 子目录，`NANOEM_MINIMAL` 裁到只剩这一个 target）。写侧自研：「未识别字段原样保留、不重排序」只有自研写出端才成立——nanoem 的写出端会损坏数据。

求值器（骨骼求值、IK、付与与付与親、DeformAfterPhysics）以 saba（MIT）为起点改写；saba 未 vendor、未链接、未分发，语义来源关系在 `THIRD_PARTY_NOTICES` 单列并保留其 MIT 声明。物理内核是官方 tarball 的 Bullet 2.76，不是 nanoem 的子模块，构建把它的物理扩展关掉。解析按不可信输入对待，两组数据结构之间的那层转换另做边界检查。`emapp/` 是 MPL-2.0 且没有被 vendor，只作行为参考——MPL 是文件级 copyleft，搬进来「整个项目 MIT」就不再成立。

被否掉的替代：只用 saba（没有 writer，Bullet 未钉，也没有解析器的模糊测试）；全用 nanoem 并移植 `emapp/` 的求值器（把 MPL 的文件级义务带进仓库，且它与 GPU/ImGui/sokol 深度耦合）。
