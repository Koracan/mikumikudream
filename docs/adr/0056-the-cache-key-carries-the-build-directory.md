# 56. 编译缓存的键里带构建目录：一次命中不许把另一棵树的 /showIncludes 交回来

**状态：** 已接受（2026-10-24）。它作废的是 ADR-0049 的「跨工作树共享」那一半，缓存本身仍然成立。

## 决定

构建那一步的环境里给 `CCACHE_HASHDIR=true`（ccache 自己的默认值，这里写死，免得一份 `ccache.conf`
把幂等悄悄换掉），不再给 `CCACHE_NOHASHDIR`。`CCACHE_BASEDIR=<这棵树的根>` 留着 —— 它让树内的绝对
路径在哈希输入与命令行里先抹成相对，诊断文字因此不随树根变化。命中率这个读数、`off` / `auto` /
`ccache` 三档、便携构建不吃缓存，一样都不动。

## 为什么

ccache 的一次命中交回的不只是那份 `.obj`，还有填这一条那次编译器写进 stdout 的东西 —— 原样重播
（`Reading embedded entry #0 <stdout> (21185 bytes)`）。cl 的 `/showIncludes` 就在里面，而 cl 给
「经 include 目录找到的头文件」印的是绝对路径：`-external:I` 下的 Bullet 子头文件、构建目录里生成的
`.cpp` 里那句 `#include`，都是。于是命中的那棵树的名字就进了这份对象的依赖表。

实测（一棵新的工作树 `.dsh/wt/g86`，缓存里填着别的工作树留下的条目）：

```
ninja explain: ../../g12/build/generated/cjk-literals/cjk_literal_table.h is dirty
ninja explain: ../../g09/third_party/bullet-2.76/src/LinearMath/btVector3.h is dirty
ninja explain: ../../g09/third_party/bullet-2.76/src/LinearMath/btMinMax.h is dirty
```

`ninja -t deps` 里对应的是 `../../g09/third_party/…`（ninja 把绝对路径折成相对 build 目录的形状）。
那棵树已经不在了 —— 分支收掉时它一定会没。缺一条输入就是脏，于是那条边每一次构建都被判重编，而每
一次重编又是一次命中、交回同一条记录：构建不再幂等，一行业务代码都没改。ADR-0049 那句「命中时回放
/showIncludes，依赖图没被抹掉」只在「填这一条的那棵树还在」时成立，而那不是构建能保证的事。

## 被否决的

- **只把绝对路径改成相对**：试过。把 `-external:I` 换成普通的相对 `-I` 之后，同一个 TU 的 16 行子头
  文件仍然印绝对路径 —— cl 对经 include 目录找到的头文件一律展开成绝对路径。生成目录里那份 `.cpp`
  的 `#include` 同理。这条路不存在。
- **清掉 `.ninja_deps` 里的坏记录**：没有这个接口（`-t restat` 只碰 `.ninja_log`，`-t recompact` 只
  压紧），删掉整份就得全量重编，而重编又命回同一条记录 —— 循环原样回来。
- **给每棵树一个 `CCACHE_NAMESPACE`**：与把 cwd 放进键等价，还多一样要记住的隐藏状态（ADR-0049 拒绝
  sccache 用的正是这条理由）。
- **构建时关掉编译器的依赖**：头文件改了不重编，用幂等换回来一个错误的增量。
- **在启动器与 ninja 之间加一层改路径的过滤器**：每次编译多一个进程，还要一个「哪一段是树根」的启发
  式才能把外来路径搬回本树。为一个本可以不存在的键多养一段代码，不划算。
- **修 test_86**：它判的是构建，第二次构建真的只该重链。

## 后果

- 跨工作树的命中没有了：每棵新工作树的第一次构建回到全量（ADR-0049 表里 101 s 那一行不再出现）。
  命中率是读数不是判据（ADR-0037），幂等是判据（test_86），这一条按主从关系排。
- 同一个路径上的同一个构建目录仍然吃缓存：`build/` 的第二次构建、`build/link-probe` 的第二次
  test_86，都还是命中。
- 把同一棵树换一个位置放，等于全 miss（cwd 进了键）。
- 依赖表从此只记本树的文件；`ninja -t deps` 里不会再出现别的树。

## 射程

只改 `tools/compiler_cache.py` 的环境变量与它自己的说明。判据、编译选项、产品面、命中率的读数口径
都不动。
