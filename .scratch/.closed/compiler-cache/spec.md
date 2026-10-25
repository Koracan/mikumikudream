# 编译缓存：让第二棵工作树的第一次构建不再付全量

## 要解决的问题

新建一棵工作树（`.dsh/wt/…`）后的第一次 `mise run build` 是一整轮全量编译：455 个翻译单元、
在本机 14 核上约 12 分钟。同一份源码在两棵树里各编一遍，付的是同一笔钱。

搬 `build/` 不管用，原因已经量过：`build.ninja` 里 81 处绝对路径、`CMakeCache.txt` 记着源码根、
`.ninja_deps` 记着旧树的绝对头文件路径 —— 换一棵树就全数重编，而且会把产物写回旧树。
所以走内容哈希：它只问「这份预处理后的源码 + 这串编译参数见过没有」。

## 做法

`tools/cmake_driver.py` 起的那条命令链里多一层 `CMAKE_CXX_COMPILER_LAUNCHER` / `CMAKE_C_COMPILER_LAUNCHER`，
指向 ccache；开关是 `mise.toml` 的 [env] 里三格：

| 旋钮 | 默认 | 含义 |
|---|---|---|
| `MMDM_COMPILER_CACHE` | `auto` | `off` / `auto` / `ccache`。`auto` = 盘上有就用、没有就一行跳过；`ccache` = 点名，缺工具就失败（rc 10） |
| `MMDM_CCACHE_DIR` | 空 = `%LOCALAPPDATA%\mikumikudream\ccache` | 缓存目录（全机共用一份，跨树才有意义） |
| `MMDM_CCACHE` | 空 = 找 PATH | ccache 可执行文件 |

默认值是 `auto` 而不是 `off`：这台机器上不接缓存只是白付时间，而缺工具时那句跳过已经说清了取回命令；
也不选 `ccache`（点名即失败）：ccache 是可选加速器，不该让一次干净克隆因为少一个加速器就建不起来。

## 跨树命中靠的两条（少一条就是 0 命中）

```
CCACHE_BASEDIR=<这棵树的根>
CCACHE_NOHASHDIR=true
```

- `CCACHE_BASEDIR` 把树内的绝对路径在哈希输入里改写成相对 —— 两棵树的相对布局一样，键才一样。
  它的副作用是好的：`/showIncludes` 回放出来的依赖行也是相对路径，产物里不会出现别棵树的绝对路径。
- `hash_dir`（默认开）会把命令的 cwd（build 目录）以**绝对路径**算进哈希；两棵树的 build 目录不同，
  于是即使 basedir 对得上也永远不命中。实测：只给 `CCACHE_BASEDIR` 时第二棵树 miss，两条一起給才 hit。

## 不做的事

- 不搬 `build/`、不做跨树复制产物的工具。
- 不改编译选项（不把 `/Zi` 换成 `/Z7` 之类）。
- 不把命中率做成门禁：它是读数（`mise run build` 自己打一行），不是判据。
- 便携构建（`MMDM_PORTABLE_BUILD=ON`）不吃缓存：发布字节不该取决于谁先编过（见 ADR-0049）。
- 不改任何既有判据；陈旧守卫与链接确定性那几条必须原样仍绿。

## 验收

1. 同一提交、两棵不同路径的工作树：第二棵的墙钟与命中率（贴原始输出）。
2. `mise run test --tier fast` 仍绿；`--tier self-test` 里与构建/陈旧守卫有关的仍绿。
3. `ninja -t deps` 在命中构建之后仍然有内容（缓存不许把依赖图变成空的）。
4. 两份产物（一棵吃缓存、一棵不吃）字节是否相同 —— 量出来并写进 ADR。
5. `mise run pack` 的判据仍绿。

## 票

见 `issues/`。
