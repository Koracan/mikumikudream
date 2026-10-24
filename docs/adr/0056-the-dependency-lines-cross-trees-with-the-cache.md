# 56. 依赖行随缓存跨树：交回的外来路径当场改写成本树的拼法

**状态：** 已被 [ADR-0058](0058-the-dependency-lines-come-from-showincludes.md) 取代（2026-10-25）。
本文记的是 cl 时代的那条路：依赖行由启动器链上的改写器搬回本树；换成 clang-cl 并把依赖通道定成
`/showIncludes` 之后，依赖行记的是拼法，改写器删掉，跨树命中不再需要第三条。以下保留原文，作为
被取代的历史。

## 决定

构建那一步的三样一起成立，缺一样就退化成二选一：

```
CCACHE_NOHASHDIR=true         键里不带构建目录（跨树命中的前提，ADR-0049）
CCACHE_BASEDIR=<这棵树的根>    树内绝对路径在命令行里先抹成相对 cwd，两棵树的命令行字面相同
启动器链：<python> -S -E tools/ccache_deps.py <ccache>
                              一次命中回放的 /showIncludes 里，落在本树之外的绝对路径改写成
                              本树里那份文件相对 cwd 的拼法
```

`CMAKE_<LANG>_COMPILER_LAUNCHER` 是分号列表，所以链是
`<python>;<repo>/tools/ccache_deps.py;<ccache>`。改写者只碰 stdout 里的依赖行：落在这棵树里的行
一个字节都不动，系统头（Windows SDK / Qt / Python）在本树树根下找不出对应尾段时也一个字节都不动，
找不出就原样保留（那条边于是与没有改写者时一样：缺一条输入 ⇒ 脏，不静默换成别的文件）。

**一条依赖行算不算本树的**：先把它解析成绝对路径（绝对的原样，相对的按 cwd —— 也就是构建
目录 —— 解析；ccache 存储侧最常见的形态就是相对 cwd 的），然后要求两件事同时成立：那份文件**存在**，
并且它的目录在本树树根之下、**不在树根之下另一层工作树里**（`.git` 标记：`.dsh/wt/<名字>/` 那些）。
不成立就走尾段归属：取这条路径最长的、在本树树根下确实存在、且不落在别的工作树里的那个尾段。
所以外来的绝对行与相对行走的是同一条路，而「在树根下」并不等于「本树的」—— 工作树就住在树根下。

## 为什么是这个形状

病根是 cl 的两种拼法，不是 ccache 的键：

| 头文件怎么找到的 | cl 印的 | 换一棵树还成立吗 |
|---|---|---|
| 经 `-I` / `-external:I` 目录（base_dir 已把目录抹成 `..\src`、`..\third_party\…`） | 目录的拼法 + 包含名，即相对 cwd | 成立（每棵树字面相同） |
| 按包含者所在目录（引号包含、同目录的头、头里的兄弟头） | **一律绝对路径** | 不成立（指向填这一条的那棵树） |

第二行是上一份 0056 里 `../../g09/third_party/bullet-2.76/…` 那三条的来源，也是这一次实测里
`h1.cpp` 的 16 行、`export_abc_operator.cpp` 的 95 行的来源。它是这份决定真正要处理的东西。

## 试过什么，读数是什么

1. **`/showIncludes` 的相对变体** —— 不存在。`cl /?`（VS18，cl 14.51）只列 `/showIncludes`；
   `/showIncludes:relative` 与 `/showIncludes:prefix=xx` 都是 `warning D9002: 忽略未知选项`，
   依赖行照旧（连印都不印）。`/FC` 是反方向（诊断用全路径）。
2. **include 目录写成相对构建目录** —— 对一半，而且已经做到了。实测（同一份 TU）：
   `-I..\ext`、`-external:I..\ext`、`-external:I..\ext /external:W0` 都印 `..\ext\leaf/deep.h`；
   写成绝对就印绝对。但**同目录的引号包含改不了**：源文件写成 `..\src\main2.cpp`、`src\main2.cpp`、
   `main2.cpp`（cwd 换到源目录）三种，`#include "local.h"` 一律印 `D:\…\A\src\local.h`。
   cl 把引号包含解析到的路径规范化成绝对，没有开关。
3. **`CCACHE_BASEDIR` 对诊断文本的语义** —— 只管命令行，不管回放。实测（两棵树 t1/t2，同一布局，
   `CCACHE_BASEDIR` 各指自己的根，`CCACHE_NOHASHDIR=true`）：t1 编译（miss）时 ccache 真的把
   `-ID:\…\t1\src` 改成 `-I..\src`、`-external:I…` 改成 `-external:I..\third_party\…`
   （`CCACHE_DEBUG` 日志里那两条 `Executing …` 是证据）；t2 取用（direct hit，
   `ccache --print-stats` 的 `direct_cache_hit` +1）时回放的仍是 **t1 的字节**：
   `D:\…\t1\src\local.h`、`D:\…\t1\third_party\…\btMinMax.h`，原样，不重写。
   `ccache -p` 全 40 项里能改变这件事的一个都没有：`base_dir` 只作用于送进编译器的命令行，
   `absolute_paths_in_stderr` 只把相对变绝对（反方向），`msvc_dep_prefix` 只决定 ccache 认不认
   那一行（本机 cl 是中文 `注意: 包含文件:`，ccache 自动认了：改一个头文件仍然 miss，两次实测），
   `depend_mode=true` 也照旧回放同一串 t1 路径。
4. **`CCACHE_NAMESPACE` + 固定的构建目录命名** —— 等价于把树放进键。实测：t1/t2 各给一个
   namespace，t2 从 hit 变成 `cache_miss`，依赖行也不再跨树。它只是上一份决定的另一种写法。
5. **ninja 侧让缺失的 dep 输入不再判脏** —— 没有这个口子。`deps = msvc` 下，`.ninja_deps` 记着的
   输入不存在就是脏（`ninja -d explain` 逐条点名 `../../g09/… is dirty`），ninja 1.13.2 没有
   「忽略缺失 dep」的开关；`-t restat` 只碰 `.ninja_log`，`-t recompact` 只压紧，`.ninja_deps`
   没有写入口。用 depfile 代替 showIncludes 也不行：cl 不写 gcc 那种 `.d`。
6. **改写回放的依赖行**（本决定选的这条）。第一版按「包含者目录 + 文件名」重算（cl 的引号包含规则），
   真实构建里只修好 135 行中的 19 行：引号包含可以带子目录（`"BulletCollision/…/btDispatcher.h"`），
   文件名不够，而「父行」本身也可能是外来的，整条链断在中间。改成按**后缀**归属：一棵树里这些路径
   相对树根的形状与别的树逐个字相同，所以取外来路径最长的、在本树树根下确实存在的那个尾段。
   同一份真实回放（`h1.cpp`，135 条依赖行）：修好 16 条 g09 路径，Windows Kits 的 37 条与 Qt 一条
   未动（本树树根下没有它们的尾段）。
7. **sccache**（用户点的方案，实测）—— 同一个病，没有更好。0.18.0 装得上
   （`mise use -g sccache@0.18.0`），VS18 的 cl 认得出：同一对 t1/t2 实验里
   `Cache hits 1 / Cache misses 1`，跨树命中成立。但命中回放的是**全部**外来绝对路径：t2 的
   /showIncludes 五行逐行都是 t1 的（连经 include 目录找到的那几条都绝对，比 ccache 更差 ——
   ccache 至少有 base_dir 把它们抹成相对）。basedirs 仍在**服务端**：`sccache --show-stats` 把
   `Base directories` 印成服务配置（由 `--start-server` 那一刻的环境决定），客户端的环境变量改不动
   它 —— ADR-0049 否掉它的理由今天仍然成立。要跨树命中 + 本树依赖表，sccache 上也得写一层同等的
   改写者，而它的路径归一化还不如 ccache 细：选 ccache。

## 读数

同一棵新工作树（`.dsh/wt/gcache`，基线 7af72d91，构建目录从零开始，缓存里全是别的树留下的条目，
其中 g09/g12 的源码树已经被删掉、只剩一个 build 目录）：

```
[INFO] compiler cache: 465 requests: 464 hit / 1 miss (99.8%)
```

- **跨树命中的证据**：这棵树此前一次编译都没跑过，所以这 464 次命中的每一次都只能来自别的树。
  1 个 miss 是 `third_party/alembic/…/Foundation.cpp`（`__TIME__`，ADR-0049 记的那一份）。
- 第一次构建的依赖表里，那 464 次命中交回的外来行被改写成本树的拼法：
  `ninja -t deps` 47 330 条依赖里落在本树之外的**外来树路径 0 条**（g09/g12 一个字符都没有），
  其余绝对路径只有 Python 头（1 210 条）—— 它们对本树与对别树是同一个文件。
- 第二次构建（原文）：`ninja: no work to do.`，并且 `[INFO] compiler cache: no compile request
  this run (nothing was rebuilt)`。判据 `test_86_deterministic_relink`：3/3 绿
  （`passed 3, failed 0`）。上一份决定里那个「每次构建重编同一条边」的现象在修复前的同一棵树上
  实测存在（`h1.cpp` 16 行、`export_abc_operator.cpp` 95 行外来依赖，每次构建都被判脏），修好之后
  同一条边安静。

**相对形态也要管（合入后在主检出上现形的那一次）。** ninja 把绝对依赖路径按构建目录折算成相对形态
存进 `.ninja_deps`，所以「外来」在文件里读出来是 `../.dsh/wt/g09/…` 而不是 `D:\…\g09\…`；而工作树就住在
树根之下（`<根>/.dsh/wt/<名字>/`），于是「解析后在本树树根下」这句话对它们也成立 —— 只按「在不在树根下」
判归属会把它们全部放过去。主检出的实测：`ninja -t deps` 里 `../.dsh/wt/g09/…` 111 条（`h1.cpp` 16 条、
`export_abc_operator.cpp` 95 条，两份对象因此每趟重编），修好之后：

FENCE
[INFO] ccache_deps: 16 include line(s) of another tree rewritten into this one
[INFO] ccache_deps: 95 include line(s) of another tree rewritten into this one
[INFO] compiler cache: 6 requests: 6 hit / 0 miss (100.0%)
FENCE

重建一次之后 `ninja -t deps`：`wt/` 一条都没有（47 329 条依赖，绝对路径 1 210 条全是 Python 头），
再跑一次 `mise run build` 是 `ninja: no work to do.`。

## 代价（每次编译都要付，故逐项量出来）

**一段进程。** 改写者是启动器链里的一段，每次编译起一次 Python。中位数（同一台机器，11 次取中位、
三轮交错取最好，`ccache --version` 为基线）：

| 这一跑 | 中位 | 相对裸 ccache | 465 个翻译单元的折算 |
|---|---|---|---|
| 裸 `ccache --version` | 67.9 ms | — | — |
| `python -c pass` | 89.3 ms | +21.4 ms | +10.0 s —— 解释器本身的底价 |
| 改写者（旧版：`re` + 普通启动） | 183.9 ms | +116.0 ms | +53.9 s |
| 改写者（旧版 + `-S -E`） | 182.7 ms | +114.8 ms | +53.4 s |
| 改写者（现在：手写切分 + `-S -E`） | 155.6 ms | **+87.7 ms** | **+40.8 s** |

两件事由此定量：**解释器启动就是这笔钱的全部**（`python -c pass` 已经 89 ms，本机 ccache 一次命中
才 68 ms），所以去掉 `re`、带 `-S -E` 只买到 ~28 ms/次（全量构建 ~13 s）；而 Python 版本**压不到
30 ms 以内**，要再低只能换承载方式（见「下一步」）。旧版与新版在自己的输入上逐字节同输出（一份含
四类行的样本，两版对比一致），差别只有下面那条真 bug。

**它坏了不许把编译拖死。** 改写只是构建链上一段前置命令，所以那段循环里任何自身异常（编码、路径形状
没想到）都退化成「把这一行原样写出去」，一条 `[WARN]` 说明一次，退出码仍是被代理那条命令的退出码：
实测把 `rewrite` 换成必抛的实现，子进程的 `hello/world` 照样输出、rc=0。最坏情况于是等于没有本文件。

**承诺只到两句：改写后的依赖行不会指向别的树，也绝不换成本树里的另一份文件。**
「依赖表一定是本树的」不是这条机制的承诺：一条引号包含的头在本树里找不出同一尾段时它原样保留，
那条边于是与没有本文件时一样（缺一条输入 ⇒ 脏，下一次构建重编那条边）。
同样地，它不做「谁引用了谁」这件事：一条行只要搬得动就搬，不判断那个头该不该出现在这份对象里。
实测这一条：一条指向别树 `src/no-such-tail.h` 的行原样保留（第一版在这里会换成一个**不存在**的
本树路径 —— 学到的外来前缀走了快路、没做存在性检查；现在快路也要 stat 目录归属，失败就回到探测，
再失败就原样保留）。

**其它代价。** 启动器链一改，ninja 看见编译命令行变了，每棵树要重建一次全部边（缓存键不变 —— ccache
只哈希 cl 的参数，链外面的东西不进键 —— 所以那一次几乎全是命中）。`mmdm.exe` / `mmdm_gui.exe` 的
字节不受影响：改写只作用于 ninja 的依赖表。主树 → 工作树仍留 44 个 Qt 翻译单元不命中（Qt 在工作树
之外，base_dir 抹不成相对形态，与 ADR-0049 记的同一件事）。便携构建仍然不吃缓存：`resolve(portable=True)`
直接返回 `off`，`mise run pack` 走的就是那条路，打包判据里没有一处读 ccache。

## 调试信息（将来若加）

今天两个构建配置都是 `Release`（`build/CMakeCache.txt` 与 `build/portable-build/CMakeCache.txt`
都是 `CMAKE_BUILD_TYPE:STRING=Release`），编译行是 `/DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG
-std:c++17 -MD /utf-8`，`/Zi` / `/Z7` 一个都没有 —— 所以 `/Z7` 不是这次 dep 病的候选。
**但如果将来出现带调试信息的配置（RelWithDebInfo 等），必须用 `/Z7` 而不是 `/Zi`**：`/Zi` 的调试
信息住在 PDB 里、指向构建目录，与「跨树共享的 .obj」天然冲突（命中交回的 .obj 会指向别的树的 PDB）。
只要构建不带调试信息，这一条不成立也不花钱。

## 下一步（若还要更快）

改写者那段 Python 进程是这份决定唯一的新开销（+87.7 ms/次，全量构建 +40.8 s），且它是纯字节搬运；Python 版本压不到 30 ms 以内（解释器启动本身就是 89 ms），所以「把它写成原生小程序」是**下一步的候选，不是可选的润色**。要更便宜只有两种方向：把它写成
一个几十行的原生小程序（启动 ≈ 5 ms，代价是构建自己要先有它，鸡生蛋），或者让上游支持这件事
（ccache 的 issue 里「命中回放时把 base_dir 应用到 stdout」还没有；有的话这一段就可以整段删掉）。

## 射程

只改 `tools/compiler_cache.py` 的三行环境变量与启动器链、新增 `tools/ccache_deps.py`、以及
`docs/build/compiler-cache.md`、ADR-0049 与本文件。判据一个字节都不动（`tests/` 未改），
编译选项不动，产品面不动；命中率与墙钟仍然是读数，不进任何一档的红。
