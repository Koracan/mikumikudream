# Setup

## Prerequisites

### All platforms

We use mise to manage environment and run tasks. Install it from the [official website](https://mise.jdx.dev/installing-mise.html).

### Windows

Install [Visual Studio](https://visualstudio.microsoft.com) 2022 or newer (the Build Tools edition is enough, this does not need the full IDE) and select the "Desktop development with C++" workload.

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

You can check the setup plan by `mise run setup --plan`.
