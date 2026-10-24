# 04 工具链当场解析，构建不再捕捉编译器环境

**要建的**：`mise run build` 在一个没有 `vcvars` 的环境里能从头构建出 `build/mmdm.exe`：
编译器是 `PATH` 上的 `clang-cl`，MSVC 与 SDK 的五个值由 `vswhere` 与一条注册表查询当场解析
（不缓存），缺任何一个都在 configure 之前点名失败。机器级快照目录、缓存形状版本号、
构建入口的 `vcvars` 旋钮一起消失。编译器与 CMake/ninja 的版本声明进 `[tools]`，
编译器 maj.min 与声明不符只打一行 `[WARN]`。产品侧只有一处身份字符串从"MSVC"改成如实自称。
自检档里测"只读一次 vcvars"的那一格删掉。

**Blocked by:** 01, 02, 03

**Status:** ready-for-agent

- [ ] `MMDM_VCVARS` 指向不存在的路径时，`mise run build` 仍然成功（这个旋钮已经不存在，设了也不生效）。
- [ ] 首次构建之后机器级缓存目录里不再出现环境快照那一份。
- [ ] 五个值里缺一个（例如把工具目录指向不存在的路径）时，configure 之前以点名的方式失败。
- [ ] 编译器版本自报为 clang，且产品里查版本的那条路径报出的不是 "MSVC"。
- [ ] `mise run test --tier fast` 绿；`--tier self-test` 绿（`toolchain-environment` 那一格已删）。
- [ ] 便携构建（`MMDM_PORTABLE_BUILD=ON`）在同一份改动下仍然构建通过。
