# 编译缓存

Windows 和 Linux 的开发构建都通过 CMake 的 C、C++ compiler launcher 调用 sccache。便携构建不使用缓存。

| 变量 | 默认 | 含义 |
|---|---|---|
| `MMDM_COMPILER_CACHE` | `auto` | `auto` 找不到工具就跳过；`sccache` 要求可用；`off` 禁用 |
| `MMDM_SCCACHE_DIR` | 机器缓存下的 `sccache` | 本地缓存目录 |
| `MMDM_SCCACHE` | 任务 `PATH` 上的 `sccache` | sccache 可执行文件 |

`SCCACHE_BASEDIRS_GIT_ROOT=true` 让不同工作树共享对象缓存，预处理缓存仍按工作树隔离。新树首次构建即使命中也会运行预处理。Ninja 从 Clang 的原生 depfile 读取本树依赖。

命名模块接口（`.cppm`）嵌入自身与 EXTRA_EMBED 的项目文件：跨树命中的 PCM 展开模板时不再读取旧源树，系统头留在本机工具链与 Qt 里。模块接口与非 GUI 对象都可跨树共享。
`mmdm_gui` 的预编译头带构建目录路径，GUI 对象只在同一构建目录下命中；模块接口与其它对象照常跨树共享。

Windows 和 Linux 在 mise 环境中使用不同的 `SCCACHE_SERVER_PORT`，避免 WSL 端口转发把编译请求送到另一系统。可通过同名环境变量覆盖。

读取统计前先尝试独占绑定 `127.0.0.1` 上配置的端口（默认 4226）：绑定成功即没有服务在监听，直接按零请求处理，不为此启动 sccache；端口被占用、配置非法或设了 `SCCACHE_SERVER_UDS` 时照常向 sccache 查询。服务若在本次构建中启动，前后读数之差就是本次请求数。

用 `mise exec -- sccache --show-stats` 查看服务进程统计。缓存目录由服务启动时的环境决定；切换目录前用 `mise exec -- sccache --stop-server` 停止旧服务。
