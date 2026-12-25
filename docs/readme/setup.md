# 配置环境

## 前置要求

### 所有平台

我们使用 mise 管理环境、运行任务。从[官方网站](https://mise.jdx.dev/installing-mise.html)安装。

### Windows

需要 Visual Studio 2022 或更新版本（“生成工具”版就够，不必是完整 IDE），勾上“使用 C++ 的桌面开发”工作负载。你可以从[官方网站](https://visualstudio.microsoft.com)下载，或者使用 winget：

```powershell
winget install Microsoft.VisualStudio.BuildTools --force --override "--wait --passive --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 --add Microsoft.VisualStudio.Component.Windows11SDK.26100" # 根据你的系统，可能要把 Windows11SDK 改成 Windows10SDK
```

### Linux

```sh
sudo apt install build-essential libicu-dev \
    libglib2.0-0 libfontconfig1 libfreetype6 libxkbcommon-x11-0 libxcb-cursor0 \
    libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
    libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 libgl1
```

## 其他依赖

使用 mise task 一键补齐：

```sh
mise trust
mise run setup
```

mise 会在任务开始前自动装好 `mise.toml` 钉住的工具；`mise run setup` 保留已有的 `core.hooksPath`，否则把它设成仓库自带的 `scripts/githooks`（不在 git 仓库里只跳过，不阻断），再依次取回 embed CPython、pip wheel、PySide6 wheel 与 Qt。想先看会跑什么，用 `mise run --dry-run setup`。

完成配置后，从仓库用 `mise run` 运行任务，单独运行脚本用 `mise exec -- python 脚本路径`。只要不再改写工具搜索顺序，仓库就信任 mise 提供的 `PATH`：钉住的工具先于 shim。此约定不适用于普通终端直接启动的进程。

两份外部资产（`tda/miku.pmx` 与 `lamb/lamb-long.vmd`）不能自动取回：`mise run fetch_tda_lamb` 打印要访问的网站（lamb 的下载密码在视频说明里），你把两个 .zip 放进 `.local/` 后按提示确认，它负责解包与改名。
