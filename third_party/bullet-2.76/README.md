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

**为什么一行都不打补丁**：这套 2.76 源码在本工具链下（VS 18 / MSVC 14.51）已实测零补丁编过并跑通冒烟
（`.dsh\spike\build.bat`：115 个 .cpp → `bullet276.lib` → `smoke.exe`）。一旦开始打补丁，
“物理行为 = 官方 2.76” 这个前提就没了，而我们后面全靠它当物理真值。
逐字节一致性由 `tools/verify_bullet_vendor.py` 校验（对着上面的 tgz 比 115 个 .cpp + 170 个 .h）。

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
