# 编译缓存

构建把编译交给 ccache：`mise-tasks/build.py` 把 `CMAKE_CXX_COMPILER_LAUNCHER` / `CMAKE_C_COMPILER_LAUNCHER` 作为 configure 参数传下去，键是「预处理后的源码 + 编译参数」。同一个构建目录的第二次构建是空的，换一棵树也不必全量重编。

## 0. 三个旋钮

| 变量 | 默认 | 含义 |
|---|---|---|
| `MMDM_COMPILER_CACHE` | `auto` | `off` / `auto` / `ccache` |
| `MMDM_CCACHE_DIR` | 空 = `%LOCALAPPDATA%\mikumikudream\ccache`（POSIX 是 `$XDG_CACHE_HOME/mikumikudream/ccache`） | 缓存目录，全机共用一份 |
| `MMDM_CCACHE` | 空 = 在 `PATH` 上找 | ccache 本体 |

`auto` 盘上没有就跳过一行（带取回命令），构建照常；`ccache` 点名，缺工具不 configure、直接 rc 10；`off` 关这一次 —— 关一次给 `off`，不要删构建目录。默认值与理由只有一份：`tools/toolchain/compiler_cache.py`。

## 1. 跨树命中靠两样

    CCACHE_NOHASHDIR=true           键里不带构建目录
    CCACHE_BASEDIR=<这棵树的根>      命令行里的绝对路径先抹成相对 cwd，两棵树的命令行字面相同

一次命中交回的不只是那份 `.obj`，还有填这条记录时编译器写下的依赖行；base_dir 让那些行也跟着相对，回放就落回本树。两样都由 `tools/toolchain/compiler_cache.py` 挂到起 clang-cl 的那一步上（起它的是 ninja，挂在旁边没用）。

## 2. 读数

只在这一次真跑过边的时候问 ccache（`.ninja_log` 的 mtime 与大小没变就不问），把这一次的差打出来：

    [INFO] compiler cache: 465 requests: 464 hit / 1 miss (99.8%)

它是读数不是门禁，命中率低不判红。全局读数：`ccache --show-stats`。

## 3. 上限、清理、例外

- 缓存目录在树外，`mise run clean` 碰不到它；上限 `CCACHE_MAXSIZE`（默认 10G），满了 ccache 自己按 LRU 清。整份丢掉：`ccache -C`，或删掉那个目录。
- 便携构建不吃缓存：发布字节不该取决于谁先编过。此时点名 `MMDM_COMPILER_CACHE=ccache` 被拒绝（rc 10）。
- 缺工具：`mise use -g ccache@4.14.2`，装完 `auto` 自动接上。
