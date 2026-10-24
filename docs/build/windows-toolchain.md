# Windows 上的工具链：vcvars 只问一次，configure 只在该跑时跑

构建入口不猜 `cl.exe` / `cmake.exe` / `ninja.exe` 在哪：三个路径由 `MMDM_VCVARS` / `MMDM_CMAKE` /
`MMDM_NINJA` 给出，默认指 VS 18 Community（`tools/cmake_driver.py` 的 `DEFAULTS`，与 `mise.toml` 的
`[env]` 一起是唯一两处声明）。其余平台上没有 vcvars 这一步，三个工具从 `PATH` 上取。

## vcvars 每台机器只跑一次

`vcvars64.bat` 只 `set` 环境、自己不留进程。构建入口把它跑一次、把环境读回来：

```
cmd /c call <vcvars64.bat> >nul & set
```

读回来的那一整套按 vcvars **自己的身份**（路径 + mtime + 大小 + 缓存形状版本）为键，缓存在机器级目录：

```
%LOCALAPPDATA%\mikumikudream\toolchain-env\vcvars-<16 位摘要>.json
```

之后 configure 与 build 各是一个**普通子进程**，只带着这份环境跑 —— 所以两者仍然各有一个退出码，
「configure 失败」与「build 失败」在调用方那里不是同一件事。本机一次 vcvars 是 14–17 s，
它是空构建里最贵的那一段。

失效：升级 VS（vcvars 的 mtime 或大小变了）自动换键；要强制重读就删掉那个目录，代价是下一次慢 17 s。

## configure 什么时候跑

只有两条同时成立时才会 configure：

1. build 目录里已经有 `CMakeCache.txt` 与 `build.ninja`；
2. 这一次要传的每个 `-D` 都等于缓存里那个值（路径按 `/\`、大小写抹平后比较）。

`CMakeLists.txt` 或某个 `.cmake` 变了不用这里管：`cmake --build` 自己会重跑 configure
（`build.ninja` 里就有那条规则），重跑时用的正是缓存里这些值。任一 `-D` 对不上就一定重新 configure ——
那一跑里 GUI 开关守卫照样先跑。

## 读数

编译缓存的读数只在这一次真的跑过 ninja 边时才问 ccache（见 `docs/build/compiler-cache.md`）。

## 机器级缓存

`%LOCALAPPDATA%\mikumikudream\` 下这几份都是「删了只是下一次慢一点」：

| 文件 | 是什么 | 删掉的代价 |
|---|---|---|
| `ccache\\` | 编译缓存本体 | 下一棵树重新全量编（见 ADR-0049） |
| `toolchain-env\\vcvars-*.json` | vcvars 读回来的环境 | 下一次构建 +17 s |
| `ccache-version.json` | 启动器版本（经 mise shim 问一次要 1.2 s） | 下一次构建 +1.2 s |
| `compiler-cache-stats.json` | 上一次 ccache 读数的快照 | 下一次有编译的构建少一行命中率读数 |

落点可以用 `MMDM_MACHINE_CACHE` 挪走（判据用它把缓存关进自己的临时目录）。
