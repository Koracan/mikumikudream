# 编译缓存：换一棵树不必全量重编，同一个构建目录的第二次构建是空的

构建入口把编译交给 ccache：`CMAKE_CXX_COMPILER_LAUNCHER` / `CMAKE_C_COMPILER_LAUNCHER` 在
`mise-tasks/build.py` 里作为 configure 参数传下去。缓存按「预处理后的源码 + 编译参数」做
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

## 跨树命中靠三样

```
CCACHE_NOHASHDIR=true         键里不带 cwd（构建目录），跨工作树的命中才可能
CCACHE_BASEDIR=<这棵树的根>    树内的绝对路径在命令行里先抹成相对 cwd：两棵树的命令行字面相同
启动器链 <python> tools/ccache_deps.py <ccache>
                              命中回放里落在本树之外的依赖行改写成本树里那份文件的相对拼法
```

一次命中交回的不只是那份 `.obj`，还有填这条记录那次编译器写进 stdout 的东西 —— ccache 原样重播，
`/showIncludes` 就在里面。cl 的拼法有两类：经 `-I` / `-external:I` 目录找到的头文件印目录的拼法
（base_dir 已把目录抹成 `..\src`、`..\third_party\…`，于是每棵树字面相同），而**按包含者所在目录
找到的头文件一律印绝对路径**（引号包含、同目录的头、头里的兄弟头；`/showIncludes:relative` 是
D9002 未知选项，没有开关）。第二类在每棵树里都不同，回放到别的树里就指向那棵树：

- 那棵树还在：构建悄悄读了陌生人的头文件（编得出来，但不该这样）。
- 那棵树没了（分支收掉时它一定会没）：`ninja` 手上多一条不存在的输入，那条边**每一次**构建都被判脏。

外来的依赖行有绝对与相对两种形态（ninja 把绝对路径按构建目录折算成相对存进 `.ninja_deps`），而工作树
就住在树根之下（`<根>/.dsh/wt/<名字>/`），所以「在树根下」并不等于「本树的」—— 改写者对两种形态走同一
条路：先解析成本树的绝对路径，要求那份文件存在、且目录不落在另一层工作树里，否则按尾段搬回本树。

所以第三样：`tools/ccache_deps.py` 在缓存边界上把那一类行搬回本树 —— 归属按「外来路径在本树树根下
最长的、确实存在的尾段」（同一份源码的同一个布局，逐字相同），找不到就原样保留，于是最坏情况与没有
它时一样（那条边脏），不会静默换成别的文件。落在这棵树里的行、系统头（Windows SDK / Qt / Python）
一个字节都不动。

实测（新工作树首次构建，缓存里全是别的树留下的条目，其中两棵树的源码已经删掉）：465 请求 464 命中
（99.8%），`ninja -t deps` 47 330 条依赖里外来树路径 0 条，第二趟 `ninja: no work to do.`，
`test_86` 3/3 绿。代价是每次编译多一个进程（实测 +87.7 ms/次，465 个翻译单元的全量构建 ≈ +41 s；解释器启动就是这笔钱
的全部，所以链上带 -S -E、源码里不用 re，仍压不到 30 ms 以内）。它坏了不许把编译拖死：自身任何
异常都退化成原样透传，退出码仍是 ccache 的。
数字与试过什么见 ADR-0056。

同一路径上的同一个构建目录仍然命中 —— `build/` 的第二次构建、`build/link-probe` 的第二次 test_86
都不付编译钱。把同一棵树换一个位置放也命中。

永远不命中的还有一份：`third_party/alembic/…/Foundation.cpp` —— ccache 在里面看到 `__TIME__`，
按时间敏感处理，每个构建目录重编一次。

三样都由 `tools/compiler_cache.py` 挂到 build 那一步的环境与启动器上（起 cl 的是 ninja，挂在旁边没用）。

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
