# 56. 依赖行随缓存跨树：交回的外来路径当场改写成本树的拼法

**状态：** 已接受（2026-10-24，第二次）。它取代本目录里同号的上一份决定（「缓存键里带构建目录」），
并**恢复** ADR-0049 的「跨工作树共享」那一半。上一份（键里带构建目录：那三样全部退掉）的读数与它
否决过的路，本文逐条重新量过，列在下面「试过什么」里。

## 决定

构建那一步的三样一起成立，缺一样就退化成二选一：

```
CCACHE_NOHASHDIR=true         键里不带构建目录（跨树命中的前提，ADR-0049）
CCACHE_BASEDIR=<这棵树的根>    树内绝对路径在命令行里先抹成相对 cwd，两棵树的命令行字面相同
启动器链：<python> tools/ccache_deps.py <ccache>
                              一次命中回放的 /showIncludes 里，落在本树之外的绝对路径改写成
                              本树里那份文件相对 cwd 的拼法
```

`CMAKE_<LANG>_COMPILER_LAUNCHER` 是分号列表，所以链是
`<python>;<repo>/tools/ccache_deps.py;<ccache>`。改写者只碰 stdout 里的依赖行：落在这棵树里的行
一个字节都不动，系统头（Windows SDK / Qt / Python）在本树树根下找不出对应尾段时也一个字节都不动，
找不出就原样保留（那条边于是与没有改写者时一样：缺一条输入 ⇒ 脏，不静默换成别的文件）。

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

## 代价

- **每次编译多一个进程**：`ccache_deps.py` 是启动器链里的一段，跑一次 Python 启动 ≈ 100 ms
  （实测：`ccache --version` 66 ms，`python ccache_deps.py ccache --version` 165 ms；本机
  `python -c pass` 75 ms）。465 个翻译单元的一次全量构建因此多付 ≈ 46 s；命中时 ccache 本身约
  20 ms，所以「新树第一次构建」的相对开销比全量构建更明显（实测那次约 100 s）。这是这份决定买下
  跨树命中付的钱，上一份决定是拿跨树命中换掉这段进程。
- **改写是有判据的猜测，不是恒等式**：它取「外来路径在本树树根下确实存在的最长尾段」。树还在、布局
  变了（比如某棵树的构建目录位置不同）时它可能找不到对应尾段，于是原样保留 —— 那条边回到「缺一条
  输入 ⇒ 脏」，与没有改写者时一样，不会静默换成另一份文件。改写者的归属判据由
  `.dsh/lab` 里那对 t1/t2 实验与真实构建的 47 330 条依赖行两侧夹住。
- `mmdm.exe` / `mmdm_gui.exe` 的字节不受影响：改写只作用于 ninja 的依赖表，不碰编译产物里的任何东西。
- 主树 → 工作树仍留 44 个 Qt 翻译单元不命中（Qt 在工作树之外，base_dir 抹不成相对形态）—— 与
  ADR-0049 记的同一件事，没有变化。
- 便携构建仍然不吃缓存：`resolve(portable=True)` 直接返回 `off`，`mise run pack` 走的就是那条路，
  打包判据里没有任何一处读 ccache。发布字节不取决于谁先编过（ADR-0049 那一半仍然成立）。

## 调试信息（将来若加）

今天两个构建配置都是 `Release`（`build/CMakeCache.txt` 与 `build/portable-build/CMakeCache.txt`
都是 `CMAKE_BUILD_TYPE:STRING=Release`），编译行是 `/DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG
-std:c++17 -MD /utf-8`，`/Zi` / `/Z7` 一个都没有 —— 所以 `/Z7` 不是这次 dep 病的候选。
**但如果将来出现带调试信息的配置（RelWithDebInfo 等），必须用 `/Z7` 而不是 `/Zi`**：`/Zi` 的调试
信息住在 PDB 里、指向构建目录，与「跨树共享的 .obj」天然冲突（命中交回的 .obj 会指向别的树的 PDB）。
只要构建不带调试信息，这一条不成立也不花钱。

## 下一步（若还要更快）

改写者那段 Python 进程是这份决定唯一的新开销，且它是纯字节搬运。要更便宜只有两种方向：把它写成
一个几十行的原生小程序（启动 ≈ 5 ms，代价是构建自己要先有它，鸡生蛋），或者让上游支持这件事
（ccache 的 issue 里「命中回放时把 base_dir 应用到 stdout」还没有；有的话这一段就可以整段删掉）。

## 射程

只改 `tools/compiler_cache.py` 的三行环境变量与启动器链、新增 `tools/ccache_deps.py`、以及
`docs/build/compiler-cache.md`、ADR-0049 与本文件。判据一个字节都不动（`tests/` 未改），
编译选项不动，产品面不动；命中率与墙钟仍然是读数，不进任何一档的红。
