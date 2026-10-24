# 编译缓存：换一棵树不必全量重编，同一个构建目录的第二次构建是空的

构建入口把编译交给 ccache：`CMAKE_CXX_COMPILER_LAUNCHER` / `CMAKE_C_COMPILER_LAUNCHER` 在
`mise-tasks/build.py` 里作为 configure 参数传下去，值就是 ccache 本体。缓存按「预处理后的源码 +
编译参数」做内容哈希。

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

## 跨树命中靠两样

```
CCACHE_NOHASHDIR=true         键里不带 cwd（构建目录），跨工作树的命中才可能
CCACHE_BASEDIR=<这棵树的根>    树内的绝对路径在命令行里先抹成相对 cwd：两棵树的命令行字面相同
```

一次命中交回的不只是那份 `.obj`，还有填这条记录那次编译器写下的依赖行；ccache 原样重播，
`/showIncludes` 就在里面。clang 记的是「打开这个头时用的拼法」：base_dir 把命令行里的 `-I` 与
源文件抹成相对 cwd，依赖行于是也跟着相对，两棵树字面相同，命中回放天然落回本树。

以前这里还有第三样：启动器链上套一段改依赖行拼法的 Python，把 cl 印成绝对路径的那几条依赖行
搬回本树。换成 clang-cl 之后它不再需要，整段删掉了 —— 依赖行记的是拼法，回放本来就落在本树。
理由与读数见 ADR-0058。

实测（新工作树首次构建，缓存里全是别的树留下的条目，其中两棵树的源码已经删掉）：465 请求 464 命中
（99.8%），`ninja -t deps` 里外来树路径 0 条，第二趟 `ninja: no work to do.`，
`test_86` 3/3 绿。

同一路径上的同一个构建目录仍然命中 —— `build/` 的第二次构建、`build/link-probe` 的第二次 test_86
都不付编译钱。把同一棵树换一个位置放也命中。

永远不命中的还有一份：`third_party/alembic/…/Foundation.cpp` —— ccache 在里面看到 `__TIME__`，
按时间敏感处理，每个构建目录重编一次。

两样都由 `tools/compiler_cache.py` 挂到 build 那一步的环境与启动器上（起 clang-cl 的是 ninja，
挂在旁边没用）。

## 读数

`mise run build` 只在这一次真的跑过 ninja 边的时候才去问 ccache：`.ninja_log` 的 mtime 与大小没变
= 一条边都没跑，那就不问（空构建一次都不问）。问了也只问一次 —— 上一次读到的总数存在机器级快照里
（`ccache-stats.json`，见 `tools/machine_cache.py`），这一次的差就是两数相减：

```
[INFO] compiler cache: ccache 4.14.2 -> C:\Users\<you>\AppData\Local\mikumikudream\ccache | basedir <tree> | max 10G
[INFO] compiler cache: 465 requests: 464 hit / 1 miss (99.8%)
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
