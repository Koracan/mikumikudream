# 01 选型：哪一层缓存，第二棵树到底命不命中

Status: resolved
Type: research

## 问题

给 MSVC 接内容哈希缓存，ccache 还是 sccache？判定的唯一标准是「两棵不同路径的工作树，
第二棵的冷构建命中率与墙钟」。先做单 TU 探针，再决定要不要花一整轮构建。

## 探针（.dsh/spike/cc/probe*.py，一次性，已消费掉）

同一份源码放在两棵不同绝对路径的假树里，用与真实构建同形的命令行（`/TP /showIncludes
/O2 /Ob2 /DNDEBUG /FS /utf-8`）各编一次，看第二次算命中还是 miss。

## Answer

**ccache 4.14.2**，两条环境变量成对：`CCACHE_BASEDIR=<树根>` + `CCACHE_NOHASHDIR=true`。

探针结论（每条都能复现）：

| 配置 | 第二棵树 | 说明 |
|---|---|---|
| ccache，只给 `CCACHE_BASEDIR` | miss | `hash_dir` 默认开：命令的 cwd（build 目录）以绝对路径进哈希 |
| ccache，只关 `hash_dir` | miss | 源头在 `D:\…\a\main.cpp` 与 `…\b\main.cpp` 之间不同 |
| ccache，两条一起 | **hit** | 且 `/showIncludes` 回放出来的依赖行是本树的相对路径 |
| ccache，改头文件后重编 | miss（正确） | 头文件在 manifest 里，不会给出陈旧 `.obj` |
| sccache 0.18.0，服务端注册两个 `basedirs` 之后 | miss | `basedirs` 由服务启动那一刻的环境决定，换客户端的环境不改变已在跑的服务 |

真正的构建（不是探针）上的读数见 04 与 ADR-0049：主树空缓存 272 s / 2.0%；新工作树（缓存只由主树暖过）
141 s / 90.1%；新工作树（缓存由上一棵工作树暖过）101 s / 99.8%；缓存关 240 s。
