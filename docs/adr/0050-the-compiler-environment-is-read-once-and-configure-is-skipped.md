# 50. 编译器环境每台机器只问一次 vcvars，configure 只在该跑时跑

**状态：** 已接受（2026-10-24）。其中「vcvars 只跑一次、把环境读回来按身份缓存」那一半已被 [ADR-0059](0059-the-compiler-environment-is-resolved-not-captured.md) 修订（编译器环境退出构建）；「configure 只在该跑时跑」那一半仍然成立。

ADR-0049 之后，新建工作树的第一次构建从 240 s 变成 92 s（455 条边 454 命中），但**空构建**
（一条编译都不做）仍然要 45–47 s。拆开看，那 45 s 里几乎没有编译：`vcvars64.bat` 单次 14 s，
构建入口每次跑三遍（探 `cl.exe`、configure、`cmake --build` 各一遍）≈ 42 s；每遍都要为它起一个
`cmd` 并等它把 150 个环境变量 `set` 完，而这三次的答案每次都一样。

## 决定

1. **vcvars 只跑一次，把环境读回来。** `cmd /c call <vcvars> >nul & set` 的输出按 vcvars 自己的身份
   （路径 + mtime + 大小 + 缓存形状版本）为键，缓存在 `%LOCALAPPDATA%\mikumikudream\toolchain-env\`；
   之后 configure 与 build 各是一个普通子进程，只带着这份环境跑。两者仍是两个进程、两个退出码 ——
   「configure 失败」与「build 失败」在调用方那里不是同一件事。
2. **configure 只在它该跑时跑。** build 目录里已经有 `CMakeCache.txt` 与 `build.ninja`、且这一次要传的
   每个 `-D` 都等于缓存里那个值（路径按分隔符与大小写抹平后比较）时跳过；`CMakeLists.txt` / `.cmake`
   变了不归这里管 —— `cmake --build` 自己会重跑 configure，重跑时用的就是缓存里这些值。任一 `-D` 对不上
   就一定 configure，那一跑里 GUI 开关守卫照旧先跑。
3. **读数只在这一次真跑过边时才问。** `.ninja_log` 的 mtime 与大小没变 = 一条边都没跑，那就不问 ccache；
   要问也只问一次，上一次读到的总数存在机器级快照里（`ccache-stats.json`）。
4. **启动器版本按启动器自己的身份缓存**（`ccache --version` 经 mise 的 shim 要 1.1 s，真二进制 0.11 s）。

每条代价都可逆：机器级缓存那几份删掉只是下一次慢一点（vcvars 17 s、版本探测 1.1 s）。

## 读数（本机，14 逻辑核，安静）

| 场景 | 改前 | 改后 |
|---|---|---|
| 空构建（已建好的树，一条编译都不做） | 45–47 s | 5–6.5 s（两批共 10 跑，中位 5.9 s；同一份代码的极差就有 1.3 s） |
| 新建工作树（缓存已由主树暖过，454/455 命中） | 92 s | 62 s（其中 ninja 的边 29.6 s，其余是新树的 configure） |
| 单次 vcvars（谁问都一样） | 14.0 s × 3/构建 | 17.1 s，每台机器一次 |
| 读回的环境（缓存命中） | — | 0.001 s（17.1 s 只在换 VS 时付） |
| `ccache --print-stats` 每次构建问几次 | 2 次 × 1.42 s | 0 次（空构建）/ 1 次（有编译） |
| `ccache --version` | 1.13 s 每次构建 | 0.001 s |
| 增量 `cmake --build`（已捕获的环境） | 15.6 s | 0.61–0.67 s |

剩下这 5.6 s 是谁（同一台机器量的）：`mise run` 自己 ~3.8 s（用 `python -c "print(1)"` 的假任务量出来的
下限；`mise exec -- true` 是 1.55 s），构建入口 ~1.3 s —— 其中 `cmake --build` 0.6 s（含 0.4 s 的
`CONFIGURE_DEPENDS` glob 复检）、pin 校验 0.3 s、其余 0.4 s。

## 为什么不让入口再去啃那 3.8 s

- 把 pin 校验搬进进程、把 Qt 自动解析换成读缓存里的值、缓存 pin 结果 —— 各值 0.2–0.3 s，落在噪声里
  （同一份代码连跑五次的极差就有 1.3 s），而每一条都要在「判据只有一份实现」上开一个口子。不做。
- 去掉 `CONFIGURE_DEPENDS` 能省 0.4 s 的 glob 复检，代价是新增的 `.cpp` 会悄悄不进构建 —— 而现在
  configure 是会被跳过的，那就更容易被忘掉。不做。
- mise 的启动与任务机械不在本仓手里。

## 没做的另一条路：把 vcvars 收成一次但不缓存

那仍然是每次构建 17 s（空构建 ~21 s），而缓存一份读回来的环境只多十行。要缓存就必须有键，
键就是 vcvars 自己的身份 —— 升级 VS 自动换键，不需要人去作废什么。

## 后果

- 机器级缓存目录现在有四个住客（`ccache/`、`toolchain-env/`、`ccache-version.json`、
  `ccache-stats.json`），落点可用 `MMDM_MACHINE_CACHE` 挪走；判据用它把缓存关进临时目录。
- configure 不再是每次构建都发生的事：它的失败码（rc 2）只出现在「-D 变了」或「第一次构建」那两种跑里。
- 判据：`tests/test_tools_mise_build.py` 多两格 —— `toolchain-environment`（同一棵假树跑两次构建，
  假 vcvars 只被调用一次）与 `configure-skip`（缓存里齐了的 -D 不再 configure；有一个对不上就一定 configure）。
- `tests/test_144`` 不再自己解析 vcvars 的输出：它要的那份环境就是 `Toolchain.environment()`。
- 文档：`docs/build/windows-toolchain.md`。
