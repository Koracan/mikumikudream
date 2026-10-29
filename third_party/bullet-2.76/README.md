# vendored Bullet 2.76

**为什么在仓库里**：MMD 的物理语义（阻尼夹取、附加阻尼、重力约定）绑死在 Bullet 2.76 的行为上。
上游没有 2.76 的二进制包，MSVC 14.51 下也没法用它的构建系统，所以把官方源码 tarball 的
`src/` 直接 vendoring 进仓库：构建可复现、离线、不依赖网络。

**来源**（原始 tgz 只读保存在会话工作区，不进仓库）：

| 项目 | 值 |
|---|---|
| 原始文件 | `D:\Koracan\source\cpp\mikumikudream\.dsh\spike\bullet-2.76.tgz` |
| 字节数 | 6193578 |
| sha256 | `99276578f52b59a9f3873ac1f654668d81029443644796daaeecbae1618385a3` |
| 包内前缀 | `bullet-2.76/src/{LinearMath,BulletCollision,BulletDynamics}` |
| 复制进本目录 | `src/{LinearMath,BulletCollision,BulletDynamics}` + `src/{Bullet-C-Api.h,btBulletCollisionCommon.h,btBulletDynamicsCommon.h}` + `LICENSE` + `BulletLicense.txt` |

**与官方 tarball 的关系：逐字节一致，除两处登记在 `tools/verify_bullet_vendor.py` 的补丁。**
那张补丁表（`PATCHES`）一条一行为：相对路径 → 打完补丁后的 sha256 + 一行理由 + 补丁文件名；
表外的文件仍逐字节比，表内的文件必须与上游**不同**（字节若还等于上游，说明这张表已经过期，校验同样红）。

补丁本身也留在仓库里，都在官方 tarball 解出来的 `src/` 根上 `git apply -p1`，得到的字节与本目录逐字节相同 ——
这一条不是注释，是校验器每次跑都判的一步（`core.autocrlf=false` 打，否则行尾会把字节改掉）。
补丁文件与代码被同一张表钉在一起：删掉它、改坏它、或者盘上的文件不再是它产出的字节，校验都红。

第一处是 `0001-clang-cl-unary-minus.diff`（`BulletDynamics/ConstraintSolver/btSequentialImpulseConstraintSolver.cpp`）：
三个一元负号 `-x.m_appliedImpulse` 写成 `-static_cast<float>(x.m_appliedImpulse)`。实参 `btSimdScalar` 同时能转
`float` 与 `__m128`，clang 在两条内建 `operator-` 之间判二义；显式写出的正是 cl 本来就会选的那个
`float` 转换（取 lane 0 再取负）。语义零变化、cl 编出来的字节不变，所以“物理行为 = 官方 2.76”这个前提成立。

第二处是 `0002-pair-cache-hash-rebuild.diff`（`BulletCollision/BroadphaseCollision/btOverlappingPairCache.cpp`
与同目录的 `btOverlappingPairCache.h`，两个文件共 +36/−0）：加一个 `btHashedOverlappingPairCache::rebuildHashTable()`，
把哈希索引按当前那条 pair 数组重建。需要一个世界快照把 broadphase 的 contact pair 数组整条写回（配对的内容与顺序
都是世界状态），而哈希索引是那条数组的私有索引：数组一旦重排，`findPair` 与 `removeOverlappingPair` 会拿旧索引
指到别的 pair 上。它只**加**一个重建索引的出口，不改 `addOverlappingPair` / `removeOverlappingPair` / `findPair` /
`sortOverlappingPairs` / `growTables` 的一行，所以从不重排数组的那条连续路径逐字节不变。

clang 侧另一处（`btSerializer.cpp` 的 C++11 窄化）不碰字节，只在 `CMakeLists.txt` 里给 `bullet276`
这一个目标加一条 `-Wno-c++11-narrowing`，且只在编译器是 clang 系时生效；仓库级编译选项不动。

**vendoring 范围**：三个模块目录 + `src/` 根目录下的三个头文件。
根目录那几个头文件是必须的（`#include <btBulletDynamicsCommon.h>` 就是它），第一版漏了，
`Bullet-C-API.cpp` 因此报 C1083。
tarball 里的 `BulletSoftBody` / `BulletMultiThreaded` / `Extras` 刻意不 vendoring（冒烟配方只用三个模块）；
tarball 自带的构建脚本（`CMakeLists.txt` / `Makefile.am`）也不复制——注意模块目录里的 `CMakeLists.txt`
跟着源码一起被复制了过来，纯粹是原样保存，CMake 一律不 `add_subdirectory` 它们。

**怎么编进来**：见本目录的 `CMakeLists.txt`——只 glob 上面三个目录下的 `.cpp`（正好 115 个，
与冒烟配方同一集合）编成 `STATIC bullet276`，并显式设成 `MultiThreadedDLL`(/MD)。
tarball 自带的 `src/*/CMakeLists.txt` 等构建脚本**一律不使用**，我们也不 `add_subdirectory` 它们。

**许可**：见 `LICENSE`（zlib 风格）与 `BulletLicense.txt`。原样保留，未修改。

## 参考源的再生成（票 02 追加）

官方 tarball **不进 git**；它在 `.dsh` 的一次清理里被删过，于是本脚本一度成了「找不到就 FAIL」的死脚本。
现在它可以自己取回来，并且**下载完就先核 sha256**（不符就删掉半成品并红）：

```bat
mise run fetch_vendor_refs              rem 三个参考源一起取
<python> tools\verify_bullet_vendor.py --fetch     rem 只取这一份
```

tarball 落在 `<vendor 根>/bullet/bullet-2.76.tgz`（`<vendor 根>` 的解析见 `tools/vendor_refs.py`）。
上面表里那条 `.dsh\spike\bullet-2.76.tgz` 是**历史位置**（那次清理之后已经没有了）；
现在唯一的规范位置是 `<vendor 根>/bullet/`。测试流程由 `tests/test_02_vendor_verify.py` **真跑**本脚本。

（顺带更正一处旧数：本文件上面沿用的「170 个 .h」是旧数，实际 **173 个 .h**；
逐字节校验的总数是 **295 个文件**（115 个 `.cpp` + 173 个 `.h` + 7 个构建/Doxygen 文件。）
`THIRD_PARTY_NOTICES` §1 记的是对的。）
