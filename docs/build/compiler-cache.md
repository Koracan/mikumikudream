# 编译缓存：同一个构建目录的第二次构建不再全量

构建入口把编译交给 ccache：`CMAKE_CXX_COMPILER_LAUNCHER` / `CMAKE_C_COMPILER_LAUNCHER` 在
`mise-tasks/build.py` 里作为 configure 参数传下去。缓存按「预处理后的源码 + 编译参数 + 构建目录」做
内容哈希。

## 三格旋钮

| 变量 | 默认 | 含义 |
|---|---|---|
| `MMDM_COMPILER_CACHE` | `auto` | `off` / `auto` / `ccache` |
| `MMDM_CCACHE_DIR` | 空 = `%LOCALAPPDATA%\mikumikudream\ccache`（POSIX 上是 `$XDG_CACHE_HOME/mikumikudream/ccache`） | 缓存目录，全机共用一份 |
| `MMDM_CCACHE` | 空 = 找 `PATH` | ccache 可执行文件 |

- `auto`：盘上有 ccache 就用；没有就一行跳过（带取回命令），构建照常。
- `ccache`：点名。缺工具就不 configure、直接 rc 10。
- `off`：这一次不用。**要关一次就显式给 off，不要删构建目录**。

默认值与「为什么默认 auto」只有一份：`tools/compiler_cache.py`。

## 键里为什么有构建目录

```
CCACHE_BASEDIR=<这棵树的根>   树内的绝对路径在哈希输入里抹成相对 build 目录的形式（命令行与诊断文字不变形）
CCACHE_HASHDIR=true           键里有 cwd：一次命中只可能来自同一个构建目录
```

`CCACHE_HASHDIR` 不是性能旋钮，是正确性。一次命中交回的不只是那份 `.obj`，还有填这条记录那次编译器
写进 stdout 的东西 —— ccache 原样重播，`/showIncludes` 就在里面，而 cl 对「经 include 目录找到的头文件」
印的是**绝对路径**。于是别人的构建目录一进这个键，这份对象的依赖表记的就是那棵树的文件：

- 那棵树还在：构建悄悄读了陌生人的头文件（编得出来，但不该这样）。
- 那棵树没了（分支收掉时它一定会没）：`ninja` 手上多一条不存在的输入，那条边**每一次**构建都被判脏，
  而每一次重编又是一次命中、交回同一条记录 —— 构建不再幂等，一行业务代码都没改。

跨工作树的共享因此被退掉（ADR-0056）：每棵新工作树的第一次构建是全量，同一路径上的同一个构建目录
仍然命中 —— `build/` 的第二次构建、`build/link-probe` 的第二次 test_86 都不付编译钱。把同一棵树换一个
位置放等于全 miss。

永远不命中的还有一份：`third_party/alembic/…/Foundation.cpp` —— ccache 在里面看到 `__TIME__`，
按时间敏感处理，每个构建目录重编一次。

两条都由 `tools/compiler_cache.py` 挂到 build 那一步的环境里（起 cl 的是 ninja，挂在旁边没用）。

## 读数

`mise run build` 只在这一次真的跑过 ninja 边的时候才去问 ccache：`.ninja_log` 的 mtime 与大小没变
= 一条边都没跑，那就不问（空构建一次都不问）。问了也只问一次 —— 上一次读到的总数存在机器级快照里
（`ccache-stats.json`，见 `tools/machine_cache.py`），这一次的差就是两数相减：

```
[INFO] compiler cache: ccache 4.14.2 -> C:\Users\<you>\AppData\Local\mikumikudream\ccache | basedir <tree> | max 10G
[INFO] compiler cache: 455 requests: 0 hit / 455 miss (0.0%)
[INFO] compiler cache: no compile request this run (nothing was rebuilt)
```

它是读数，不是门禁：命中率低不判红。要手工看全局读数：`ccache --show-stats`。

## 上限与清理

缓存目录在树外，`mise run clean` 碰不到它。上限由 `CCACHE_MAXSIZE`（默认 10G，见
`tools/compiler_cache.py`）约束，满了 ccache 自己按 LRU 清。要整份丢掉：

```
ccache -C          # 只清缓存条目，保留统计
rm -rf "$LOCALAPPDATA/mikumikudream/ccache"
```

## 便携构建不吃缓存

`MMDM_PORTABLE_BUILD=ON` 时缓存自动关；此时点名 `MMDM_COMPILER_CACHE=ccache` 会被拒绝（rc 10）。
理由与量出来的数字在 ADR-0049：发布字节不该取决于谁先编过。

## 缺工具

```
mise use -g ccache@4.14.2
```

装完 `mise run build` 自动就接上了（`auto`）。
