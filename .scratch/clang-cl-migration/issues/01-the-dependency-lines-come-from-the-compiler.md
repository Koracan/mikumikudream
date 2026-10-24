# 01 依赖行只由编译器给，本仓不再改写

**要建的**：`clang-cl` 编一份源码时，交给 ninja 的依赖行走 `/showIncludes` 通道 ——
生成的构建规则里 `deps = msvc`、命令行里有 `/showIncludes`、没有 depfile 那一行、
也没有 `-clang:-MD` 系列。于是缓存跨树命中时回放出来的依赖行在两棵树里字面相同，
本仓不需要任何改写。这里只换通道，**不换编译器**：`cl` 走的就是这条通道，所以这一步在
今天的编译器上也是同一份规则。

注入落在一个新的构建描述片段 + CMake 的 `CMAKE_PROJECT_INCLUDE` 钩子；同一片段里必须有
configure 期的断言：格式是 msvc 且 flags 含 showIncludes，否则 `FATAL_ERROR`。

**Blocked by:** 无（可以立刻开始）

**Status:** ready-for-agent

- [ ] 真构建（缓存关）生成的规则里，每个编译规则都是 `deps = msvc` + `/showIncludes`，`-clang:-MD/-MT/-MF` 残留 0 条。
- [ ] 新工作树构建后 `ninja -t deps` 里落在本树之外的仓库路径 0 条；第二次构建打印 `ninja: no work to do.`。
- [ ] 把那 6 行注入临时指向一个空脚本，configure 以点名的 `FATAL_ERROR` 失败（不是构建成功而缓存归零）。
- [ ] `mise run build` 在今天的 `cl` 上仍然绿，且 `ccache` 的 `Cacheable` 读数与改动前同量级。
- [ ] 改一个被引用的头文件，相关的那条边重建（依赖表不是空的）。
