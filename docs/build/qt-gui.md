# Qt 获取与构建集成（票 12）

**Status:** 已实施（落地记录与原始输出见
`.scratch/gui-motion-editing/issues/12-qt-acquisition-and-build-integration.md` 的 `## Comments`）
**适用平台:** Windows + MSVC。非 Windows 的构建与打包在 spec 的 Out of Scope 里，本票不做。

这份文档回答四件事：**钉死了什么**、**换一台机器怎么从零装出来**、**怎么证明它没被悄悄换掉**、
**分发时的许可义务落在哪**。所有数字都是本仓库实测的（原始输出见票面 Comments）。

---

## 1. 钉死的东西（唯二来源，故意不共享）

| 项 | 值 | 谁钉的 |
|---|---|---|
| Qt | **6.11.2** | `tools/fetch_qt.bat`（装）＋ `tools/verify_qt.py`（收） |
| arch | **win64_msvc2022_64** | 同上 |
| archives | **{qtbase}**（Core / Gui / Widgets 都在里面；**不用 QML**） | 同上 |
| 安装位置 | `<repo>\.dsh\qt\6.11.2\msvc2022_64`（`.dsh` 已 gitignore；实测 318 MB 树 + 17 MB 安装器 tarball，**不进 git**） | `fetch_qt.bat` |
| 安装器 | `aqtinstall` **commit `7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4`**（= `3.3.1.dev79`），GitHub 归档 tarball sha256 `aaa608c6d6dad68b4071a4982bd71833039b76b823b4da8dcf0aeb6624bc7a57` | `fetch_qt.bat`（装上）＋ `verify_qt.py`（只收这个） |
| 运行时库 | **/MD**（`MultiThreadedDLL`），Debug 配置同样成立 | `CMakeLists.txt` + `cmake/mmdm_common.cmake` 的 `mmdm_assert_md_runtime_library()` |
| 许可正文 | `licenses/Qt-LGPL-3.0.txt` = `da7eabb7…`、`licenses/Qt-GPL-3.0.txt` = `8ceb4b9e…` | `verify_qt.py`（构建时校验，改一个字就红） |

**pin 为什么写两份**：`fetch_qt.bat` 决定「**装**什么」，`verify_qt.py` 决定「**收**什么」。
两边不一致 = 构建红。这是「篡改版本号必须红」这条反证能成立的结构性原因：如果只有一份，
改了它就等于把「红的判据」也一起改了。

---

## 2. 换一台机器：从零装出来

```bat
rem 1) 装 Qt（首次约 120 MB：17 MB 安装器 + 约 100 MB Qt；本机实测 aqt 解包+补齐 69 s）
cmd //c "tools\fetch_qt.bat"

rem 2) 指给构建（**不设**时 GUI 整体跳过，见 §3）
set MMDM_QT_ROOT=<repo>\.dsh\qt\6.11.2\msvc2022_64

rem 3) 构建（tools\build.bat 会把它透传成 -DMMDM_QT_ROOT）
cmd //c "tools\build.bat"

rem 4) 跑 GUI：把 Qt 的 bin 放进 PATH（SDK 布局下 Qt 会自己从 DLL 位置推出 plugins 目录）
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
build\mmdm_gui.exe --version
build\mmdm_gui.exe --self-test
```

`tools\fetch_qt.bat` 的每一步都有独立的退出码（1 缺 python、2 缺校验脚本、3 venv、4 pip、
5 缺 aqt.exe、**6 aqt 安装失败**、7 装出来的 Qt 没通过校验、**8 下载失败**、9 tarball 哈希不符、10 建目录失败、**11 安装器版本不符**），
并且**任何一步失败都不会写安装记录**（`mmdm_qt_stamp.json`）—— 于是「装了一半的 Qt」进不了构建。

（版本核对**不用** `for /f` + `findstr` 去解析 `pip show`：解释器路径是正斜杠形态时
cmd 的引号处理会把它拆坏 —— 实测解析出来的是 AutoRun 横幅「Active code page: 65001」里的 token `code`。
改成 python 一行报版本 + rc 判定。见票面 Comments 的追加段。）

已经装过且**通过校验**时它会打印 `[INFO] … already installed and verified` 并 rc=0（要重装用 `MMDM_QT_FORCE=1`）。

---

## 3. 构建矩阵（GUI 是 default OFF，但不是「随便退化」）

| `MMDM_QT_ROOT` | 结果 | 观测 |
|---|---|---|
| **未设**（或空串） | GUI 整体跳过，退出码 0 | `-- [INFO] 跳过 GUI：未设置 MMDM_QT_ROOT（缺钉死的 Qt 6.11.2 win64_msvc2022_64；装法见 docs/build/qt-gui.md）`，然后照旧 `[OK] …mmdm.exe`。**没有 Qt 的机器上 `tools\test.bat` 必须照样全绿** |
| 指向一个**通过校验**的安装 | 打印那一行 [OK] 校验通过，`find_package(Qt6)`，构建 `build/mmdm_gui.exe` | `-- [OK] Qt 校验通过：…（Qt 6.11.2 / win64_msvc2022_64 / archives=['qtbase'] / aqtinstall git+7e5a5c3d95cf (=3.3.1.dev79) / 13 个文件逐字节一致 / 许可正文 2 份 sha256 一致）` |
| 指向**不存在的目录** | **configure 红**（rc≠0） | `CMake Error … MMDM_QT_ROOT 指向的不是一个目录：…（这里不退回「跳过 GUI」：路径写错必须当场看得见）` |
| 指向**存在但校验不过**的目录（版本/archives/文件被改） | **configure 红**（rc≠0） | `CMake Error … MMDM_QT_ROOT 没通过钉死的 Qt 校验（tools/verify_qt.py rc=2）：…` ＋ 每一条 `[FAIL]` 的原因 |

后两行是本票的核心：**「明确要 Qt 但没通过校验」绝不许退化成「跳过」**，否则「被篡改」与
「这台机器没装 Qt」在构建结果上长得一模一样，反证就永远跑不出来。

---

## 4. 为什么 aqtinstall 钉的是 commit，而不是 `aqtinstall==3.3.0`

实测（2026-09，本仓库）：

1. **PyPI 上最新的是 3.3.0，它装不了 Qt 6.11.2。** 3.3.0 的 `_get_archives()` 只按版本号拼目录，
   于是去找 `…/online/qtsdkrepository/windows_x86/desktop/qt6_6112/qt6_6112/Updates.xml`，
   而 Qt 6.11+ 的仓库里**没有**这个按版本分的目录（只有 `qt6_6112_msvc2022_64/` 这类按 arch 分的）。
   实测该 URL **HTTP 404**，aqt 3.3.0 的失败信息是
   `ERROR : Failed to locate XML data for Qt version '6.11.2'.`
2. **修复提交**：`7e5a5c3d95cf`「Support Qt 6.11+ for Windows x64」（2026-03-01）是第一个会为
   `win64_*` 在 Qt ≥ 6.11 上加 arch 后缀的提交。它的 dry run 解析出
   `…/qt6_6112/qt6_6112_msvc2022_64/qt.qt6.6112.win64_msvc2022_64/6.11.2-0-202608131017qtbase-…7z`
   —— 与仓库里的实际目录一致。
3. 该 commit 的版本号（v3.3.0 + 79 commits）= `3.3.1.dev79`。GitHub 的归档 tarball 没有 `.git`，
   setuptools_scm 推不出版本，所以 `fetch_qt.bat` 显式喂 `SETUPTOOLS_SCM_PRETEND_VERSION`，
   并把 **tarball 的 sha256 也钉死**（比只钉一个版本号更强）。
4. 另一件与 pin 无关但会咬人的事：本机 `pip` 的全局配置指向 `pypi.tuna.tsinghua.edu.cn`，
   而 pip 26.1.2 从这个镜像**解析不出 aqtinstall**（`No matching distribution found … from versions: none`）。
   所以 `fetch_qt.bat` 显式 `--index-url https://pypi.org/simple`：钉死的配方不该继承机器上的索引配置。

---

## 5. 校验脚本 `tools/verify_qt.py` 与它的失败路径

五组断言（每组都有能失败的路；`--self-test` 会把正控与每一条反证都跑一遍，本机 14/14 符合预期）：

| # | 断言 | 失败路径（都会红） |
|---|---|---|
| 1 | 安装根目录存在，且含 `mmdm_qt_stamp.json`（装的当时写下的安装记录） | 目录不存在 / 记录被删 |
| 2 | stamp 的 `qt_version` / `qt_arch` / `archives` / `aqtinstall_commit` / `aqtinstall_version` / `schema` 与 pin **精确相等** | 把版本号改成 6.11.1；把 archives 改成 `[]` 或加一个 qtdeclarative；把 aqtinstall commit 改掉 |
| 3 | 安装目录**自己**报的版本（`lib/cmake/Qt6*/Qt6*ConfigVersion.cmake` 里的 `set(PACKAGE_VERSION …)`）与 pin 相等 —— **不读 stamp** | 只改 stamp 逃不掉；直接改安装目录里的版本文件，即使把 stamp 的哈希同步更新过，也会被这一条抓住 |
| 4 | pin 列的 13 个文件都在、sha256 与 stamp 一致，且 **stamp 的键集合与 pin 精确相等** | 盘上删掉 `Qt6WidgetsConfig.cmake` / `Qt6Widgets.dll`；改一个字节；从 stamp 里删掉一个必需模块；往 stamp 里塞一个多余条目 |
| 5 | 仓库里那两份许可正文的 sha256 与 pin 相等 | 改一个字节 / 删掉 / 把 `licenses/` 整个挪走 |

退出码：`0` 通过（并打印那行 `[OK] Qt 校验通过：…`）、`2` 校验不过（逐条打印 `[FAIL]`）、
`3` 用法错。`CMakeLists.txt` 里 `mmdm_setup_qt()` 把 rc 当**唯一**判据：非 0 就 `message(FATAL_ERROR)`。

自己跑一遍（PATH 上的 python 是坏的 mise shim，用真解释器）：

```bat
<python> tools\verify_qt.py --self-test
<python> tools\verify_qt.py --root <repo>\.dsh\qt\6.11.2\msvc2022_64
```

---

## 6. 反证：照着做就能看见红

票面要求的三条（A/B/C）＋ 两条附带的，全部实测过（原始输出见票面 Comments）：

- **A 版本号**：把 `verify_qt.py` 的 `QT_VERSION` 改成 `"6.11.1"`（或把 stamp 里的
  `qt_version` 改成 `6.11.1`）⇒ `tools\build.bat` 在 configure 阶段红。
- **B archives / 必需模块**：① 把 stamp 的 `archives` 改成 `[]`（= 相当于有人把 `fetch_qt.bat`
  的 `--archives` 改小后重装）；② 从盘上删掉一个必需模块；③ 从 stamp 的 `files` 里删掉一个必需模块
  ⇒ 三种都红。
- **C 路径写错**：`set MMDM_QT_ROOT=<不存在的目录>` ⇒ 红（**不是**跳过）。
- **/MD 守卫**：把 `CMakeLists.txt` 的 `set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")`
  改成 `"MultiThreaded"` ⇒ configure 立刻红（`mmdm_assert_md_runtime_library()` 报出当前值）。
- **许可正文**：给 `licenses/Qt-GPL-3.0.txt` 追加一个字节 ⇒ 红（恢复后立刻转绿）。

把这四个「改回来」的动作做完，最后一次 `tools\test.bat` 必须是绿的 —— 本票验收就是这么收口的。

---

## 7. /MD 与 Debug 配置

- 我们**显式**设 `CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL"`（经 `/MD`），并且顶层设完立刻
  调 `mmdm_assert_md_runtime_library()` —— 这条不是「设了就算」：改回 `/MT` 或 `/MDd` 会当场 configure 红。
- 为什么必须是 /MD：Qt 官方 `win64_msvc2022_64` 的二进制是 Release /MD；我们嵌入的 CPython 3.14
  只有 release 导入库（`python314.lib`）；`cl` 自己的默认值是 `/MT`。三者混链会报一屏 `LNK2038`。
- **Debug 配置同样成立**：这个判据与配置无关（`MultiThreadedDLL` 在 Debug 下也给 `/MD`），
  并且 `cmake/mmdm_qt.cmake` 把 Qt 的 Debug 变体映射到 RELEASE
  （`MAP_IMPORTED_CONFIG_DEBUG`）—— 因为 Qt 的 Debug 导入库 `Qt6Cored.lib` 是 `/MDd`，
  与我们的 `/MD` 混链会报 `LNK2038`。证据是验收里真的跑了一次
  `-DCMAKE_BUILD_TYPE=Debug` 的 `mmdm_gui` 构建（见票面 Comments）。

---

## 8. 运行 `mmdm_gui`

`mmdm_gui` 是**动态链接**的（ADR-0005：静态链接 Qt 是发布阻断项，包括打成单文件）。
它只依赖 `Qt6Core.dll` / `Qt6Gui.dll` / `Qt6Widgets.dll`：

- 开发时：把 `<Qt>\bin` 放进 `PATH`。SDK 布局下 Qt 从 DLL 的位置推出自己的前缀，
  所以 `plugins/`（含无头自检要用的 `platforms/qoffscreen.dll`）不需要额外设置。
- 发布时：把那几个 DLL 放到 exe 旁边（**保持可替换**，这是 LGPLv3 对「用户能换库」的兑现方式），
  见 `THIRD_PARTY_NOTICES` §10.2。

`--self-test` 自带无头路径：没设 `QT_QPA_PLATFORM` 时它自己用 `offscreen` 建 QApplication、
建一个 QMainWindow、跑一次 `show()` + 事件处理，然后 rc=0 退出（票 13 的无头 UI 冒烟会在这条路上长大）。

---

## 9. 许可与分发（ADR-0005）

- **动态链接**、DLL 可替换；不改动 Qt 自身。盘上那份 Qt 是不是原样，由 `verify_qt.py` 的逐文件
  sha256 回答（13 个文件）。若将来必须给 Qt 打补丁：改动**必须公开**（LGPL-3.0 §4），并同步本文件与
  `THIRD_PARTY_NOTICES` §10。
- 发行包的最小附带集合：`THIRD_PARTY_NOTICES` ＋ `licenses/Qt-LGPL-3.0.txt` ＋
  `licenses/Qt-GPL-3.0.txt` ＋ 实际链接的那几个 Qt DLL。
- **Qt 源码获取路径**（LGPL-3.0 §6 要求的「对应源码」）：`THIRD_PARTY_NOTICES` §10.1 记了 tarball URL、
  官方 md5、git tag `v6.11.2` 与 commit `ef55f427f2c8b410d34f8a7681020a3000cf6866`；
  那两份许可正文就取自同一个 tag 的 `LICENSES/`。
- 我们**不 vendor** Qt 源码、不把 Qt 二进制提交进 git（`.dsh` 已 gitignore）。

---

## 10. 本票的范围与已知限制

- 本票只交付**能起来的最小窗口程序** `src/gui/main.cpp`（`--version` / `--self-test` / 一个空窗口）。
  视口、RHI 后端断言（D3D11）、时间轴、选择/拖拽/撤销都是票 13+ 的活。
- `src/gui/**` 下**没有**自己的一套业务逻辑：本票不引入任何与求值/物理/烘焙耦合的东西。
- **已知的纪律摩擦（需要票 13 或 tech lead 裁决）**：`tests/run_all.py` 的陈旧守卫把 `src/**` 下
  每个非 `.md` 文件都当成 `mmdm.exe` 的构建输入。`src/gui/main.cpp` 只在**有 Qt** 时才参与构建，
  于是「改了 GUI 源码、只重建 mmdm_gui、不重链 mmdm.exe」会让 `tools\test.bat` 以 rc=2 拒绝运行（假陈旧）。
  从干净检出（先有源码、后有 exe）或每次重链 `mmdm.exe` 之后都不会出现。修法在 `tests/run_all.py`
  （把 `src/gui/` 排除，或让输入集合来自构建图），那不是本票拥有的文件。
- 没有在第二台物理机器上跑过完整的「从零」流程；本票的「从零」是**删掉 `.dsh\qt` 与 `build\` 之后
  在本机重跑**（这能覆盖网络下载、venv、aqt 解包、许可哈希与构建判定，但不覆盖「另一台机器上的
  VS/SDK/Python 版本不同」这一类差异）。
