# 编译缓存：跨工作树的第二次构建不再全量

构建入口把编译交给 ccache：`CMAKE_CXX_COMPILER_LAUNCHER` / `CMAKE_C_COMPILER_LAUNCHER` 在
`mise-tasks/build.py` 里作为 configure 参数传下去。缓存按「预处理后的源码 + 编译参数」做内容哈希，
所以它不关心这棵树在哪 —— 换一棵工作树、同一份提交，第二棵直接吃第一棵编出来的对象。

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

## 跨树命中靠的两条

```
CCACHE_BASEDIR=<这棵树的根>
CCACHE_NOHASHDIR=true
```

- `CCACHE_BASEDIR` 把树内的绝对路径在哈希输入里抹成**相对 build 目录**的形式 —— 两棵树的相对布局一样，
  键才一样。
- `hash_dir` 默认是开的，它把命令的 cwd（build 目录）以绝对路径算进哈希 ⇒ 两棵树永远不同。所以必须关。
- 天花板：GUI 的 include 指着主检出的 `.dsh/qt/**`（Qt 全机只一份）。主树里那串路径在它自己的根下、
  被抹成 `..\.dsh\qt\…`；工作树里同一份目录在树外，只好原样绝对。于是**主树 → 工作树**有 44 个
  Qt 翻译单元不命中（命中率 90%），而**工作树 → 工作树**全命中（99.8%）：同一层级的树对 Qt 用同一个形态。
- 永远不命中的还有一份：`third_party/alembic/…/Foundation.cpp` —— ccache 在里面看到 `__TIME__`，
  按时间敏感处理，每棵树重编一次。

两条都由 `tools/compiler_cache.py` 挂到 build 那一步的环境里（起 cl 的是 ninja，挂在旁边没用）。

## 读数

`mise run build` 只在这一次真的跑过 ninja 边的时候才去问 ccache：`.ninja_log` 的 mtime 与大小没变
= 一条边都没跑，那就不问（空构建一次都不问）。问了也只问一次 —— 上一次读到的总数存在机器级快照里
（`compiler-cache-stats.json`，见 `tools/machine_cache.py`），这一次的差就是两数相减：

```
[INFO] compiler cache: ccache 4.14.2 -> C:\Users\<you>\AppData\Local\mikumikudream\ccache | basedir <tree> | max 10G
[INFO] compiler cache: 455 requests: 410 hit / 45 miss (90.1%)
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
