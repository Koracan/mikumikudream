# Setup

## Prerequisites

### All platforms

We use mise to manage environment and run tasks. Install it from the [official website](https://mise.jdx.dev/installing-mise.html).

### Windows

Install Visual Studio 2022 or newer (the Build Tools edition is enough, this does not need the full IDE) and select the "Desktop development with C++" workload. You can download it from the [official website](https://visualstudio.microsoft.com) or by winget:

```powershell
winget install Microsoft.VisualStudio.BuildTools --force --override "--wait --passive --add Microsoft.VisualStudio.Component.VC.Tools.x86.x64 --add Microsoft.VisualStudio.Component.Windows11SDK.26100" # Depending on your system, you might need to change Windows11SDK to Windows10SDK
```

### Linux

```sh
sudo apt install build-essential libicu-dev \
    libglib2.0-0 libfontconfig1 libfreetype6 libxkbcommon-x11-0 libxcb-cursor0 \
    libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 \
    libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 libgl1
```

## Other dependencies

```sh
mise trust
mise run setup
```

mise auto-installs the tools `mise.toml` pins before the task starts; `mise run setup` keeps an existing `core.hooksPath` and otherwise sets it to the repository's own `scripts/githooks` (outside a git repository it skips this without blocking), then fetches the embeddable CPython, the pip wheel, the PySide6 wheels and Qt in that order. `mise run --dry-run setup` prints the steps without running them.

After finishing the setup, run tasks from the repo using `mise run`, and run individual scripts with `mise exec -- python <script_path>`. As long as you don’t change the tool search order, the repo trusts the `PATH` provided by mise: pinned tools come before shims. This rule doesn’t apply to processes started directly from a regular terminal.

Two external assets (`tda/miku.pmx` and `lamb/lamb-long.vmd`) cannot be fetched automatically: `mise run fetch_tda_lamb` prints the pages to visit (the lamb download password is in a video description); put the two .zip files in `.local/` as it asks, and it unpacks and renames them.
