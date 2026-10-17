# 便携打包：解压即用的 .zip

**Status:** ready-for-agent

## Problem Statement

我想要一个**解压即用**的发布物：把 zip 解到任何目录，双击 exe 就能用——目标机器上**没装 Qt、没装 Python、没装 VC++ 运行库**。

现在做不到，而且原因不止"没写打包脚本"：

- 仓库里**没有任何 `install()` 规则、没有 CPack**，只有 `build/` 里的构建产物；
- **两个 exe 里都编译进了构建机的绝对路径**——实测 `MMDM_PYTHON_HOME = C:/Users/korac/AppData/Local/Programs/Python/Python314`。拷到别的机器上，它会去找一个不存在的目录，而这不是"打包时多拷一个文件"能修的；
- 嵌入的 CPython 现在指向**本机安装**（`Lib/` 实测 402 MB，绝大部分我们永远用不到）；
- Qt 是动态链接的，运行库、平台插件、许可文本都要随包走（ADR-0005 的 LGPLv3 义务）。

## Solution

一条命令产出**便携 zip**：包内自带 Qt 运行库与其插件、一份**钉死版本**的 CPython 运行时、以及 app-local 的 VC++ 运行库；exe 在运行期**相对自身**定位这些资源；另有一条**会红的验收**——把 zip 解到一个干净目录、**净化环境**（剥掉 PATH 上的 Qt/Python、清空所有 `MMDM_*`）之后，它必须还能跑，并且**真的渲染出图**。

发布的 zip 还必须**逐字节可复现**：同一份源码、同一套工具链，任何人重跑打包脚本都该得到同一个 zip——一份能被独立复现的包才配叫发布物。

## User Stories

1. 作为用户，我想要把 zip 解到任意目录后**双击就能用**，不需要装任何东西。
2. 作为用户，我想要包里**只有一个显而易见的入口**（`MikuMikuDream.exe`），而 CLI 仍在同一层可用。
3. 作为用户，我想要在**没装 Qt / 没装 Python / 没装 VC++ 运行库**的机器上也能跑起来。
4. 作为用户，我想要解压到 U 盘、换一台电脑插上还能用。
5. 作为用户，我想要**数据跟着包走**（配置、工程、缓存都在 exe 旁边），拔下 U 盘一切都在。
6. 作为用户，我想要包放在**不可写的目录**（如 `Program Files`）时也能正常工作，此时数据自动落到用户目录。
7. 作为用户，我想要包里的版本号与 `--version` **说的是同一件事**。
8. 作为用户，我想要包里带**许可与第三方声明**，这样我知道自己拿到的是什么、以及源码在哪拿。
9. 作为用户，我想要出了问题时能看出一份**可读的包内清单**（文件与版本）。
10. 作为发布者，我想要打包是**一条命令**，而不是一页手工步骤。
11. 作为发布者，我想要 zip **逐字节可复现**，这样任何人能独立验证我发的包。
12. 作为发布者，我想要打包脚本**自己带反证**：删掉一个必需 DLL、把路径改回绝对、或换掉运行时版本，都必须红。
13. 作为发布者，我想要"包里没有构建机绝对路径"成为一条**会红的断言**，而不是靠肉眼。
14. 作为发布者，我想要 CPython 运行时的版本**属于构建时的 pin 系列**（`3.14`），不属于就红。（**2026-10-03 修订**：pin 已放宽成**系列** —— 只钉 `3.14`，不钉 patch；随附的 embeddable 那一份仍是 `3.14.6`，但它是**事实**（打包物的身份由它自己的 sha256 决定），判据只比**系列**。见 `.scratch/python-pin/issues/01-pin-is-a-series.md`。）
15. 作为发布者，我想要 Qt 的部署**按白名单**进行，而不是把整个 Qt 目录塞进去。
16. 作为发布者，我想要 VC++ 运行库的**分发依据（许可出处）写在文档里**，而不是"别人都这么干"。
17. 作为发布者，我想要打进包里的每一个第三方文件都**记着它的来源与哈希**。
18. 作为开发者，我想要缺 Qt / 缺构建产物时，打包用例**响亮地跳过**（原因 + 全部候选路径 + 取回命令），而不是静默变绿。
19. 作为开发者，我想要这套验收**不需要第二台干净机器**也能在本地跑（靠净化环境模拟）。
20. 作为开发者，我想要打包产物落在**不会被误提交**的地方，并且 `.gitignore` 覆盖它。

## Implementation Decisions

**包的结构**

- zip 内单层目录，根下是 `MikuMikuDream.exe`（即 GUI）与 `mmdm.exe`（CLI），**保留两个二进制**（CLI 不链 Qt，这在无头场景是实打实的好处）；不合并、不加启动器。
- 目录布局：exe 在根，Qt 的 DLL 在根，插件在 `platforms/`、`styles/`、`imageformats/`、`generic/`、`tls/`、`networkinformation/`，Python 运行时在 `python/`，许可在 `licenses/`，包内清单在 `manifest.json`。
- **不带**测试样机、真值、开发文档（用户明确选择不带 samples）。

**运行时（三条硬要求）**

- **CPython 用官方 Windows embeddable package**，版本**必须属于 pin 系列（`3.14`）**，按 sha256 校验；不用本机安装、不自己裁标准库。（**2026-10-03 修订**：pin 已放宽成**系列** —— 只钉 `3.14`，不钉 patch；随附的 embeddable 那一份仍是 `3.14.6`，但它是**事实**（打包物的身份由它自己的 sha256 决定），判据只比**系列**。见 `.scratch/python-pin/issues/01-pin-is-a-series.md`。）
- **`MMDM_PYTHON_HOME` 从"编译期写死"降级为回退**：运行期先找 exe 旁的运行时目录，找到就用它；找不到才用编译期值（那是开发机上的路径），并且**当两者版本不符时报错**而不是猜。
- **VC++ 运行库 app-local（许可已查实：允许）**：微软文档明确支持把运行库直接装进应用本地文件夹，可分发文件限定为 `[VS]\VC\redist` 下的（**不许修改、不许带 `debug_nonredist`**）。文件集取自 `%VCToolsRedistDir%\x64\Microsoft.VC143.CRT\`：`MSVCP140.dll`、`MSVCP140_1.dll`、`MSVCP140_2.dll`、`VCRUNTIME140.dll`、`VCRUNTIME140_1.dll`。**版本规则**：重新分发的运行库必须**不旧于**工具集（主版本相同、次版本不低于）。⇒ 采用 app-local，不再需要回退分支；代价如实记：**没有安装器，维护与安全更新责任就落到我们头上**。
- **CRT 全包只能有一份**：官方 embeddable Python 包**自己就带着 `vcruntime*.dll`**，而 exe 旁再放一份，两个同名不同副本**不可能都加载**。⇒ 全包只保留一份（取最新、与工具集匹配的那份），并且这条由"净化环境里真的跑起来 + 出图"来证明，不靠推理。
- Qt 用 `windeployqt` 取候选，但按**白名单**收（只 Core/Gui/Widgets/Network + 上面列的那些插件）；**不收** `sqldrivers`、translations。
- **不随包携带着色器编译器**：实测 Qt6Gui 只从系统导入 `d3d11/dxgi/d3d12`，Qt 安装里没有 `dxcompiler.dll`（windeployqt 会列它但取不到）。这件事**不能靠推理**,要由"净化环境里真的渲染出图"来证明。

**便携数据（ADR 未覆盖，本轮定）**

- 运行时先探测"exe 所在目录是否可写"：**可写 ⇒ 数据落在 exe 旁**（`config/`、`projects/`、`cache/`）；**不可写 ⇒ 落 `%LOCALAPPDATA%`**。两条路都要有断言，且**不可写时不许崩**。

**可复现性**

- zip **逐字节可复现**：固定文件顺序、固定 mtime（用源码提交时间或一个钉死的常量）、固定压缩级别与 zip 元数据；同一输入两次打包必须**同哈希**。
- 包内 `manifest.json` 记录：包版本、构建配置、每个文件的相对路径与 sha256、Qt 版本、CPython 版本（= pin）、CRT 文件来源、生成时间**（不参与可复现性）**。

**许可（ADR-0005 的落地）**

- 随包发布：`licenses/Qt-LGPL-3.0.txt`、`licenses/Qt-GPL-3.0.txt`（仓库里已有）、`THIRD_PARTY_NOTICES`，并**新增 Python 的 PSF 许可与 VC++ 运行库的许可见证**。
- 同时给出 **Qt 源码获取路径**（LGPLv3 的要求：能替换库 + 能拿到源码）。

**产出位置**

- 打包产物落在 `build/dist/`（`build/**` 按 `docs/agents/dsh-layout.md` 属于「一次性」，可再生成、不许被依赖），并由 `.gitignore` 覆盖。

## Testing Decisions

**缝**：不新增第二条缝。打包的验收**就是"解压出来的东西能不能跑"**——通过 CLI 缝与 GUI 的既有无头接口（截图/自检）来判。脚本自身按 `docs/agents/test-disciplines.md` 交付：正控 + 反证 + 三次原始输出。

**必有的反证（每条都要先红、修好、转绿）**

1. **删掉一个必需 DLL**（在解压副本上删）⇒ 验收必须红，并点名缺的是哪一个。
2. **把 `MMDM_PYTHON_HOME` 改回绝对路径** ⇒「包里没有构建机绝对路径」这条断言必须红。
3. **把包里的 `python314.dll` 改名** ⇒ 必须红（证明它真的在依赖包内那一份，而不是机器上碰巧有的）。
4. **换掉 CPython 运行时的版本** ⇒ 与 pin 的一致性断言必须红。
5. **两次打包** ⇒ 逐字节相同；**改一个字节** ⇒ 必须不同。

**净化环境**

- 验收在**剥掉 PATH 上的 Qt/Python 目录、清空所有 `MMDM_*` 环境变量**、且 cwd 不在仓库内的条件下运行解压副本；GUI 用无头截图接口证明"真的渲染出了东西"（不是"进程没崩"）。

**跳过**

- 缺 Qt 或缺构建产物时**响亮 skip**（原因 + 全部候选路径 + 取回命令，进 `[SKIP-CENSUS]`）；带 Qt 构建时 **skip 基线仍为 0**。

**先例**
：阶段一/二的 CLI 缝测试、`tests/test_28_gui_screenshot.py`、以及 `tools/check_purged_summaries.py` 那种"判据自己也有反证"的写法。

## Out of Scope

- 安装器（MSI / NSIS / Inno）、自动更新、代码签名、单文件自解压。
- macOS 与 Linux 的包。
- GitHub Actions / 自动发布（下一轮；ADR-0005 的 Release 二进制那一步）。
- 把开发资产（样机、真值、测试）打进包里。
- 缩减 Qt 体积（例如裁剪 Qt6Network）——先按 windeployqt 的白名单收，体积优化留到有需要时。

## Further Notes

**实测的依赖与体积账（2026-09-30 量的）**

- `mmdm_gui.exe` 直接依赖：`Qt6Widgets.dll`、`Qt6Gui.dll`、`Qt6Core.dll`、`python314.dll`。
- `mmdm.exe` 直接依赖：`python314.dll`、`MSVCP140.dll`、`VCRUNTIME140.dll`（`VCRUNTIME140_1` 亦出现在二进制中）。
- `windeployqt --dry-run --list relative` 的清单：Qt6Core/Gui/Widgets/Network、`platforms/qwindows.dll`、`styles/qmodernwindowsstyle.dll`、`imageformats/{qgif,qico,qjpeg}.dll`、`generic/qtuiotouchplugin.dll`、`tls/{qcertonlybackend,qschannelbackend}.dll`、`networkinformation/qnetworklistmanager.dll`，以及**取不到的** `dxcompiler.dll`。
- 体积（实测）：Qt6Core 10.1 MB + Qt6Gui 9.3 MB + Qt6Widgets 6.3 MB + Qt6Network 1.7 MB ≈ **27.4 MB**；插件 ≈ **2.3 MB**；`python314.dll` **6.8 MB** + `python3.dll` 74 KB；我们的两个 exe **7.6 MB**；embeddable Python 与 CRT 尚待打包时实测。**总量预计 55–60 MB（解压后）**。
- **Qt 的 D3D11 后端在 Qt6Gui.dll 内部**：实测它只从系统导入 `d3d11/dxgi/d3d12` 与一批 `api-ms-win-crt-*`（UCRT，Windows 10+ 自带），**没有独立的 RHI 插件**，所以不需要多带插件目录。
- 本机 `System32` 有 `d3dcompiler_47.dll`；Qt 安装里既没有 `dxcompiler.dll` 也没有 `d3dcompiler_47.dll`。⇒ **不随包携带着色器编译器**，但"缺它到底行不行"必须由净化环境里的**出图**来判，不能靠推理。
- **许可现状**：`licenses/` 已有 Qt 的 LGPL-3.0 与 GPL-3.0 全文（含来源与 sha256）；`THIRD_PARTY_NOTICES` 覆盖的是 vendored 依赖，**Qt 与 CPython 两条运行期依赖还需要补进去**。
- **pin 是系列 `3.14`**（`tools/verify_python_pin.py`，configure 阶段硬红）—— 同一系列里换 patch 放行；随附的那一份是 `3.14.6`（事实）。（**2026-10-03 修订**：pin 已放宽成**系列** —— 只钉 `3.14`，不钉 patch；随附的 embeddable 那一份仍是 `3.14.6`，但它是**事实**（打包物的身份由它自己的 sha256 决定），判据只比**系列**。见 `.scratch/python-pin/issues/01-pin-is-a-series.md`。）
- 那个"排进包里"的绝对路径是**实测**的，不是推测：`grep` 二进制可见 `C:/Users/korac/AppData/Local/Programs/Python/Python314` 出现在两个 exe 里。
- **许可查证结论（2026-09-30，带出处）**：① VC++ app-local **允许**——依据是 `[VS]\VC\redist` 的可分发清单与"Deploy a Microsoft C++ Application to an App-local Folder"走查（<https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files>），并且**同一份运行库可以在工具集版本相同或更新的前提下复用**；② CPython embeddable 是官方**为嵌入而做**的形态，PSF-2.0，条件只是保留它自带的 `LICENSE.txt`；③ Qt **随包分发 DLL** 正是触发 LGPLv3 **源码传递义务**的那个动作（若库已经在用户机器上则不触发），需要给获取途径 + 许可全文 + 显著声明；我们只用 qtbase，不涉及 GPL-only 模块。
