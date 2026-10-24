# 02 把启动器接进唯一的构建入口

Status: resolved
Type: task

## 问题

落点只有一处：`tools/cmake_driver.py` 起的那条命令链。`CMAKE_CXX_COMPILER_LAUNCHER` 由
`mise-tasks/build.py` 作为 configure 参数传下去；开关声明在 `mise.toml` 的 [env]。

## 验收

- `mise run build` 打一行说明这一次用不用缓存、用哪个、目录在哪。
- 建完打一行这一次构建自己的读数（请求 / 命中 / 未命中 / 命中率）。
- 点名要缓存而工具不在盘上：rc 10，判词带「找过哪里 + 取回命令」。
- `auto` 而工具不在盘上：一行跳过，构建照常，rc 0。
- 便携构建不吃缓存（ADR-0049）：`auto` 自动关，点名 `ccache` 则 rc 10。

## Answer

实现在 `0997a722`：新增 `tools/compiler_cache.py`（开关解析、启动器、环境、读数各一份），
`tools/cmake_driver.py` 的 `Toolchain.run` 多一个 `env`（`CCACHE_*` 必须挂在建那一步，
因为起 cl 的是 ninja），`mise-tasks/build.py` 接线并多一个退出码 10。
