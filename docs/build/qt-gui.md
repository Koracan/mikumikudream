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

---

## 11. GUI 外壳与无头冒烟（票 13；只读自检）

票 12 的 `mmdm_gui` 能起来，但只有一个空窗口。票 13 给它长出壳子的一半：**菜单栏（File / Edit / View /
Help）、两个 dock 面板（大纲 / 属性）、时间轴占位、视口占位** —— 视口与时间轴都是占位 widget
（`resizeGL` / `paintGL` 的空等价实现，票 14/15 只换实现、不动控件树，本票**不画 3D**）。
票 12 的 `--self-test` 输出**一个字都没改**（`window=320x200` / `label=302x182` 是票 12 的回归数字，
`tests/test_13_gui_shell.py` 有专门一条测试钉着）。

```bat
set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%
build\mmdm_gui.exe --smoke-test              rem 票 13：无头冒烟（整个控件树 + 按 objectName 的断言）
build\mmdm_gui.exe --python script.py -- a b rem 票 13：无头建起外壳后跑一段嵌入 CPython 脚本
build\mmdm_gui.exe --self-test               rem 票 12 的原样自检（回归钉，不许改）
build\mmdm_gui.exe --version                 rem 编译期 / 运行期 Qt 版本
```

### 11.1 冒烟判什么（`--smoke-test`，**只读**、不显示窗口）

* **默认是 offscreen，不是"这台机器没有桌面"**：`src/gui/main.cpp`（票 12 的决定）在
  `QT_QPA_PLATFORM` 为空时自己设成 `offscreen`。本机**有**交互式桌面会话（`SESSIONNAME=Console` /
  `query session` = `console korac 1 Active` / `explorer.exe` 在跑），要看真窗口就由**调用者**显式
  `set QT_QPA_PLATFORM=windows`（实测 `--self-test` ⇒ `platform=windows`、`window=320x200`、rc=0；
  `--smoke-test` 在 windows 平台同样 13/13 绿、几何非零）。**本票的验收仍走 offscreen**：冒烟是无头冒烟，
  默认值不许改（有测试钉着 `platform=offscreen` 那条输出）。
* **offscreen**：没设 `QT_QPA_PLATFORM` 时进程自己设 `offscreen`。不显示窗口也把**整棵控件树**建起来，
  并跑一次 `show()` + 事件处理 —— 不跑这一步，宽高还是惰性值，「尺寸非零」就成了空转。
* 只按 **objectName** 逐条断言（findChild；不许靠指针 / 下标 / 截图）。清单**只有一份**：
  `src/gui/shell.cpp` 的 `key_widgets()`（13 条）。绿的时候每个控件印一行；不通过就**点名**那个
  objectName 并让进程 **rc=1**（这就是「冒烟可被测试入口调用、失败时非零退出码」那条缝）。
* 判据分三类，别混：`Node`（菜单栏 / 菜单）判「挂了几项」，**不判几何**（QMenu 只有弹出时才有几何）；
  `Widget` 判「可见 + 尺寸非零 + **在父控件的布局里**」。第三条不是多余的：把视口从布局里摘掉之后
  Qt 会给它一个默认几何（实测 `visible=1 size=100x64`）—— 只判「尺寸非零」会**漏掉**这种
  「看起来有尺寸、其实不在该在的位置」的坏法。

### 11.2 冒烟怎么被测试入口调用（`tests/test_13_gui_shell.py`）

* 缝是**子进程**：`mmdm_gui --smoke-test`（看 rc、stdout 里的逐条报告）与 `mmdm_gui --python`
  （看 rc、stdout/stderr、产物落盘）。不看像素、不显示窗口、没有第二条缝。
* 环境：Qt 从 `$MMDM_QT_ROOT` 取；**测试自己把 `<Qt>\bin` 前置到子进程 PATH** —— 本机 PATH 上
  还可能有另一份 Qt（票 12 实测是 6.8.1），遮蔽了钉死的那份就是**假红**。
* 找不到 `build\mmdm_gui.exe` 时**skip**（干净克隆 / 没装 Qt 的机器上它本来就不该在），理由里列出：
  缺哪个具体文件、**按顺序的全部候选路径**（`$MMDM_GUI_EXE` → `<树根>\build\mmdm_gui.exe`；
  `$MMDM_QT_ROOT` → ★ `<主检出>\.dsh\qt\6.11.2\msvc2022_64`（**第一自动候选**：工作树可以在仓库外，
  而 Qt 全机只有主检出那一份）★ → `<树根>\.dsh\qt\6.11.2\msvc2022_64` → 祖先链上的 `.dsh\qt\...`）、
  以及取回命令（`cmd //c "tools\fetch_qt.bat"` + 带 `MMDM_QT_ROOT` 重建）。
  **显式指定了 `$MMDM_GUI_EXE` / `$MMDM_QT_ROOT` 却指空 ⇒ 红**（路径写错必须当场看得见，不许退化成 skip）。
* 本机跑法（工作树在 `.dsh\wt\<id>` 下，Qt 装在**主检出**的 `.dsh\qt`；指绝对路径最省事）：

```bat
set MMDM_QT_ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64
cmd //c "tools\test.bat"
```

### 11.3 嵌入 CPython（`--python`，ADR-0007）

无头建起外壳 + 跑冒烟（冒烟红就不跑脚本：树都没建好时脚本的结论没有意义），然后执行脚本。
`mmdm_gui` 与 `mmdm` **复用同一份实现**（`src/cli/embedded_python.cpp`）与**同一套算子注册表**
（`/WHOLEARCHIVE` 整档链接；不整档链接的话 GUI 里的注册表是空的），所以
`mmdm.execute_operator(...)`、`mmdm.FlagScopeError`、退出码约定在两条路上**逐字相同**：

```python
import mmdm
print(mmdm.execute_operator("version")["ok"])          # True
mmdm.execute_operator("dump_bones", model="...", motion="...",
                      start="0", end="10", output="...")   # 真的算子、真的产物
```

### 11.4 构建图与守卫登记（**动 GUI 的依赖之前先读这条**）

`mmdm_gui.exe` 是**链了算子与全部模块库**的（见 §11.3 的整档链接），所以它的构建输入覆盖
`bake / cli / core / eval / export / fixtures / gui / io / operators / physics / report` 这 **11 个 `src/<dir>`**。
票 22/22b 的 census 守卫（`tests/test_run_all_stale_guard.py::test_directory_census_forces_a_decision`，
表在 `tests/run_all.py` 的 `SOURCE_DIR_OWNERS`）要求**构建图与登记表精确相等**：

* 让 `mmdm_gui` 多消费一个目录（或新加一个 `src/<dir>`）而**忘了登记** ⇒ 那条用例**红**（不是警告）；
* 从登记里删掉一个它**真的**消费的目录 ⇒ 同样红。

所以：**改 GUI 的依赖就顺手把 `SOURCE_DIR_OWNERS` 里 `mmdm_gui.exe` 那一行改掉**，理由写在表旁边。
这不是形式主义：那张表是「哪个 exe 由哪些 `src/` 文件喂出来」的唯一登记，陈旧守卫按它判断该重建谁。

### 11.5 反证：照着做就能看见红

| 反证 | 动作（源码级） | 期望 |
|---|---|---|
| A 删掉一个关键控件 | `src/gui/shell.cpp` 里把**时间轴占位**那三行（`new TimelinePlaceholder` / `setObjectName` / `addWidget`）注掉 | 重新 build 后 `--smoke-test` **rc=1** 且点名 `mmdm_timeline` |
| B 控件不进布局 | 注掉 `central_layout->addWidget(viewport, 1);` | rc=1 且点名 `mmdm_viewport`（「不在父控件的布局里」） |
| C 算子不存在 | 脚本里 `mmdm.execute_operator("no_such_operator_at_all")` | 进程非零 + `unknown operator` + 点名那个名字 |
| D 越界 flag | 脚本里 `dump_bones ... substeps="4"`（不给 `--profile`） | rc=2（与 CLI 同码）+ 点名 `--substeps` / `--profile` |

每一步都要**重新 build**：陈旧守卫把 `build\mmdm_gui.exe` 当受守卫的二进制，直接跑
`tests\run_all.py` 会以 rc=2 拒绝在旧 exe 上跑测试（看起来像红，其实是"你忘了重建"）。
A/B 的原始输出与「先红 → 还原 → 绿」记在 `.scratch/gui-motion-editing/issues/13-gui-shell-and-headless-smoke.md` 的
`## Comments`。

---

## 12. 窗口截图（票 28；**给眼睛用的**，不是验收）

★ **这不是验收。** GUI 的验收是 §11 的无头冒烟（`--smoke-test`）。这一节的东西**不参与判定**：
`tools\test.bat` 不为它红、仓库里**没有**基线 PNG、**不做**像素比对。理由：像素字节依赖
**Qt 版本 / 字体 / DPI / 平台插件** ⇒ 拿 PNG 做金值比对**必然跨机假红**；按测试准则第 1 条，
一条会假红的检查比没有检查更糟（它会训练人忽略红）。

它**唯一**的用途：给人一双眼睛 —— 截一张图，看一眼"骨架看起来对不对"。

### 12.1 怎么跑

```bat
rem 默认：无头（offscreen），产物落 build\screenshots\mmdm_gui.png（1280x800）
cmd //c "tools\gui_screenshot.bat"

rem 换尺寸 / 换产物路径
cmd //c "tools\gui_screenshot.bat" --screenshot-size 640x480
set MMDM_SCREENSHOT_OUT=D:\tmp\shell.png && cmd //c "tools\gui_screenshot.bat"

rem 直接调 exe（自己把 <Qt>\bin 前置到 PATH）
build\mmdm_gui.exe --screenshot build\screenshots\shell.png --screenshot-size 1280x800
```

* `--screenshot <path.png>`：建**与 `--smoke-test` 同一棵**控件树（同一个 `MainWindow`；
  关键控件清单只有 `shell.cpp` 的 `key_widgets()` 一份）、`show()` + 抽干事件队列（布局落定）、
  `grab()` 主窗口、编 PNG、原子落盘（`QSaveFile`：要么整份都在，要么一份都不留）。**rc=0**。
* `--screenshot-size WxH`：默认 **1280x800**（`--help` 里写的是同一个数）。PNG 的宽高**必须**
  等于它；两边都必须 > 0（`--screenshot-size 0x0` ⇒ rc=1 且点名"尺寸非法"）。
* 失败一律 **rc=1 且点名**（写不进去 / 尺寸非法 / 外壳冒烟先红 / 与别的模式混用）；用法类未知参数 rc=2。

### 12.2 两条平台路，一份实现

* **默认 offscreen**（可复现、无人值守友好）：`main.cpp` 在 `QT_QPA_PLATFORM` 为空时**自己**设成
  `offscreen`（票 12 的决定，`tests/test_13_gui_shell.py` 钉着）。Qt 把控件树直接渲染进 pixmap
  —— 没有合成器 / 遮挡 / 缩放干扰，这是"看起来对"的忠实底片。
* **真窗口**：`set QT_QPA_PLATFORM=windows` ⇒ **会真的短暂显示窗口**。两条路走的是**同一行**
  `grab()`，没有分支。
* 更正一句流传的说法：**本机是有桌面会话的**（实测 `QT_QPA_PLATFORM=windows` 下 `--self-test` 照样
  `platform=windows, window=320x200, label(visible=1)=302x182`）。"看起来无头"是因为 `main.cpp`
  在变量为空时自己选了 offscreen，**不是**因为没有桌面。
* **两张底片不一样，而且都有用**（同一台机器、同一个 640x480 窗口实测）：

  | 平台 | 观测 | 说明 |
  |---|---|---|
  | offscreen | 4269 字节 / 102 色 | 布局忠实；**文字是豆腐块**（Qt 6.11 不带字体，offscreen 插件没有字体库） |
  | offscreen + `QT_QPA_FONTDIR=%SystemRoot%\Fonts` | 27011 字节 / 282 色 | `tools\gui_screenshot.bat` 默认就这么做，文字可读 |
  | windows | 28630 字节 / 231 色 | 文字可读，但带**系统主题 / 缩放**（本机深色 + 125% ⇒ `scaled=1`） |

  这三种"不一样"正好说明为什么**不能**做金值比对 —— 它们全是同一份代码画出来的。

### 12.3 报告那一行（可核对）

```
[OK] gui screenshot: path=<绝对路径> size=1280x800 requested=1280x800 bytes=33378 sha256=335e52ef… colors=279 nonblank=true scaled=0 platform=offscreen fontdir=none
```

**字段 schema 固定**（键名与顺序）：`path= size= requested= bytes= sha256= colors= nonblank= scaled=
platform= fontdir=`。测试钉的是**schema**（`requested=` / `scaled=` / `fontdir=` 必须在），
**不是值** —— 钉值会假红（窗口最小尺寸依赖字体度量，本机实测 517，换字体就变）。

* `bytes` / `sha256` 是**从盘上读回来**算的 —— 报告里的值就是文件的值（测试独立复核）。
* `colors` / `nonblank`（= 不同颜色数 > 1）是**弱**判据：只回答"是不是一片纯色"，别拿它当验收。
* `scaled=1` 表示 `grab()` 给的像素尺寸 ≠ 请求尺寸（高 DPI 的真窗口 / 请求比窗口最小尺寸还小），
  实现把它缩回请求尺寸 —— 缩的是我们自己刚画出来的画面，仍然不是金值比对。
  **"被缩过"这件事不许默默发生**：`size=` 与 `requested=` 两个数都在同一行里，谁删掉 `requested=` /
  `scaled=` 谁就红（那条 schema 断言有会失败的路）。
* `fontdir=` 是**如实回显**调用者给 Qt 的字体目录提示（没给就写 `none`）。它回答的是
  "画面里的文字为什么是豆腐块" —— offscreen 插件没有自己的字体库（§12.2）。
* 相对 `--screenshot` 按**进程 cwd** 解析（报告里印的仍然是绝对路径）。

### 12.4 `tools\gui_screenshot.bat`

默认产物 `%MMDM_SCREENSHOT_OUT%`（= `<repo>\build\screenshots\mmdm_gui.png`；`build\` 已 gitignore，
**别往仓库根落 PNG**）。Qt 按 `$MMDM_QT_ROOT` → ★ `<主检出>\.dsh\qt\<版本>\<arch>`（第一自动候选）★ →
`<树>\.dsh\qt\<版本>\<arch>` → 祖先链找，找到就把它的 `bin` 前置到 `PATH`（本机 PATH 上另一份 Qt 会遮蔽）。

退出码：`0` 好；`1` 缺 `mmdm_gui.exe`；`2` 建不出产物目录；`3` 找不到 Qt（列出全部候选）；
`4` `$MMDM_QT_ROOT` 显式给了却没有 `bin\`；**否则原样是 `mmdm_gui.exe` 的码**
（1 = 截图失败、2 = 用法错）。

### 12.5 测试钉什么（`tests/test_28_gui_screenshot.py`，**只钉接口**）
> ★ 文档那一半（这一节的说法 + 默认尺寸与 `src/gui/screenshot.h` 的常量对账）在
> `docs/verify/test_doc_qt_gui_screenshot.py` —— 判**文档**说法的判据**默认不进全量套件**（见 `docs/verify/README.md`）。★

* rc=0；文件在；**PNG 魔数 + IHDR 宽高 == 请求尺寸**（stdlib `struct` 读，不引第三方库）；
  报告里的 sha256 / 字节数与盘上那份逐字节一致；报告里的路径是绝对路径且就是落盘那个；
* 颜色数只钉**定义自洽**（`nonblank == (colors > 1)`），**不**钉数字；
* 报告那一行的**字段 schema**（`requested=` / `scaled=` / `fontdir=` 必须在）与
  "相对路径按 cwd 解析"也钉住；
* 反证（会失败的路）：不可写路径 / 目标是目录 / `0x0` 等非法尺寸 / 与别的模式混用 /
  bat 的 rc 透传 / bat 遇到错的 `$MMDM_QT_ROOT` / **删掉报告里的 `scaled=`（= 默默缩放）**。
* **不比对像素、不存基线 PNG、不把截图接进 `tools\test.bat` 的判定。**

### 12.6 反证：照着做就能看见红

| 反证 | 动作 | 期望 |
|---|---|---|
| A 输出不可写 | `--screenshot <不存在的目录>\x.png` | rc=1 且点名"写不进去"，不留半成品 |
| B 尺寸非法 | `--screenshot-size 0x0` | rc=1 且点名"尺寸非法"，不留文件 |
| C 尺寸不等于请求 | 源码级：`screenshot.cpp` 里把要落盘的 `image` 换成固定尺寸（`image.scaled(333, 222)`） | 测试里"IHDR 宽高 == 请求尺寸"那条**红**；`touch` + 重建后转绿 |

★ Windows 的 `CopyFile` **保留 mtime**：把源文件复制回去**不会**触发重链 ⇒ 必须 `touch` 再重建
（工具坑记在 `docs/agents/test-disciplines.md` 末尾）。A/B/C 的原始输出见
`.scratch/gui-motion-editing/issues/28-window-screenshot-for-eyeballing.md` 的 `## Comments`。


---

## 13. 视口（票 14）

**Status:** 已实施（落地记录、反证与原始输出见
`.scratch/gui-motion-editing/issues/14-viewport.md` 的 `## Comments`）

视口按**两半**交付 —— 因为 **QRhiWidget 在 `QT_QPA_PLATFORM=offscreen` 下拿不到 RHI**：顶层窗口的
RHI 由 `QBackingStoreRhiSupport::create()` 建，而它要求平台插件有
`QPlatformIntegration::RhiBasedRendering` 能力（offscreen 没有）⇒ `QRhiWidget::paintEvent` 在
`ensureRhi()` 拿不到 `rhi()` 时直接 `renderFailed()` 返回，连 `initialize()` 都不进。

| 半边 | 实现 | 怎么验 |
|---|---|---|
| **数据路径**（相机语义参数→矩阵、实例变换、蒙皮顶点缓冲） | `src/gui/viewport_scene.{h,cpp}` | **无头**：`--viewport-dump <file.json>`；`tests/test_14_viewport.py` |
| **渲染路径**（QRhiWidget + D3D11 断言 + 一条 view*projection 的管线） | `src/gui/viewport.{h,cpp}`、`src/gui/viewport_rhi.{h,cpp}` | **真窗口**（`QT_QPA_PLATFORM=windows`）：`--viewport-render [--viewport-shot <png>]`；后端判定的**无头**版本=`--rhi-probe` |

### 13.1 只有一套蒙皮实现

视口的顶点**只**来自 `SkeletonEvaluator::skin()`（`src/eval/skeleton_evaluator.cpp`，票 04 那一份，
CLI 的 `dump_bones --vertices` 走的是同一行）。`src/gui/**` 里一行蒙皮数学都没有；
`tests/test_14_viewport.py` 用**既有 CLI 出口**当独立生产者对账：同一个模型/动作/帧上
`--viewport-dump` 的实例 0 顶点与 `dump_bones --vertices` 的最后一行**逐顶点相同**（实测最大偏差 0，
文本是同一批 `%.9g`）。实例 0 的变换是单位阵，所以"场景世界 = 模型空间"，两边可比。

### 13.2 两条路打的是同一份数据

`viewport_scene_fingerprint()` 对**上传的那批字节**（所有实例的顶点 float32 紧接索引 u32）算 sha256：

* 数据路径：`--viewport-dump` 报告行与 JSON 的 `fingerprint` 就是这个函数的返回值；
* 渲染路径：`Viewport::render()` 把 `ViewportScene::instances[i].vertices / ::indices` 这**两个
  vector 本身**交给 `QRhiBuffer::uploadStaticBuffer()`（没有第二份拷贝），上传之后调**同一个**
  函数再算一次并打在 `uploaded_fingerprint=` 上。两者必须逐字相同 —— 实测（miku，无动作）：

```
headless dump fingerprint : d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
render   fingerprint      : d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
```

`--viewport-render --viewport-dump <file>` 还能把渲染路径的**那一份**也写成 JSON（同一个函数、
同一批 vector），两条路的 `view` 也逐位相同（`projection` 只在 aspect 上不同：dump 用
`--viewport-size`、渲染路径用视口的**实际像素**尺寸，报告里印 `viewport_pixels=`/`aspect=`）。

### 13.3 D3D11 断言与"不许静默退回软件光栅"

`src/gui/viewport_rhi.{h,cpp}` 是**唯一**一处判定，三个消费方共用它（控件的 `initialize()`、
真窗口模式的退出码、`--rhi-probe`）。判据两条：

1. **环境变量层面的强制**（建任何东西之前）：`QT_WIDGETS_RHI_BACKEND` 与请求不一致 ⇒ 红；
   `QSG_RHI_PREFER_SOFTWARE_RENDERER` 非零 ⇒ 红（它给 QRhi 加 `PreferSoftwareRenderer`）；
2. **运行期**：`rhi->backend()` 必须逐字等于请求的后端；`driverInfo()` 的 `deviceType` 不许是
   `CpuDevice`（= DXGI 的软件适配器，WARP 的 `Microsoft Basic Render Driver` 就是它），
   适配器名里出现 WARP / Basic Render / Software 也拒。

第 2 条是**承重**的：Qt 自己在 D3D11 建不出来时会**静默**改用软件光栅
（`qbackingstorerhisupport.cpp:88-93` "attempting to get a software rasterizer backed device instead"）。
报告行固定带六个环境变量的**如实回显**（`env.*` 字段），"我没被带偏"这句话有字据。

失败一律**点名**（请求什么、实际什么、后果什么）并且**一个像素都不画**、rc≠0。

### 13.4 命令

```bat
rem 后端判定（无头，offline 也能跑）—— 这是"后端不可用必须失败"那条反证的无头版本
build\mmdm_gui.exe --rhi-probe
build\mmdm_gui.exe --rhi-probe --rhi metal                      rem 本构建的 Qt 没有 Metal ⇒ rc=1 点名 metal
set QSG_RHI_PREFER_SOFTWARE_RENDERER=1
build\mmdm_gui.exe --rhi-probe                                  rem WARP ⇒ rc=1 点名 Microsoft Basic Render Driver
set QSG_RHI_PREFER_SOFTWARE_RENDERER=

rem 数据路径（无头、不需要窗口）
build\mmdm_gui.exe --viewport-dump build\vp.json --model <pmx> --motion <vmd> --viewport-print-vertices 0
build\mmdm_gui.exe --viewport-dump build\vp.json --model <pmx> --instances "1:t=12,0,0" --frame 5 --start 0

rem 渲染路径（**必须**显式给平台：main.cpp 在 QT_QPA_PLATFORM 为空时按票 12 的决定设 offscreen）
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --viewport-render --model <pmx> --viewport-shot build\shot.png --viewport-dump build\vp-render.json
```

### 13.5 测试钉什么（`tests/test_14_viewport.py`，25 个用例）

* 数据路径：dump 的 schema / 两个实例 / 顶点来自蒙皮（与 `dump_bones --vertices` 对账）/
  实例矩阵能解释顶点（平移与旋转各一条）/ 指纹是 float32 字节的 sha256（Python 独立重算）/
  相机矩阵与 `camera_dump --aspect` 逐位相同 / 没有相机键时 `camera_source` + WARN 都说出来 /
  `--viewport-size` 改 aspect 就改投影；
* 反证（**都有会失败的路**）：注入一个蒙皮顶点 ⇒ 顶点值与指纹跟着变（且只有那一个顶点变）/
  注入语法错与越界 ⇒ 点名 / 坏 `--instances` ⇒ 点名 / `--rhi metal` ⇒ rc≠0 点名 /
  WARP ⇒ rc≠0 点名设备 / `QT_WIDGETS_RHI_BACKEND` 带偏 ⇒ rc≠0 点名变量 /
  认不出的后端名 ⇒ rc=2 / `--rhi` 与 `$MMDM_RHI_BACKEND` 不一致 ⇒ rc=2 /
  offscreen 下 `--viewport-render` ⇒ rc≠0 点名"根本没有 RHI"且**不留半个 PNG**；
* 票 13/28 的契约没被改坏：`--smoke-test` 仍绿（`mmdm_viewport` 还在）、
  `--screenshot` 仍按请求尺寸落 PNG。

### 13.6 反证：照着做就能看见红

| 反证 | 动作（源码级） | 期望（实测） |
|---|---|---|
| A 视口在用另一套几何 | `viewport_scene.cpp` 里把 `vertex_positions = positions`（蒙皮结果）换成资产的静置顶点 `instance.vertices[v].origin` | "与 dump_bones --vertices 逐顶点相同"那条**红**（实测最大偏差 0.0512399，且报错里写"视口在用另一套几何？"）；还原 + 重建 ⇒ 25/25 绿 |
| B 相机不是 04 的那一份 | `viewport_scene.cpp` 里把 `camera_view_projection(...)` 换成自己写的单位阵 | "与 camera_dump --aspect 逐位相同"那条**红**（实际拿到单位阵）；还原 + 重建 ⇒ 绿 |
| C 后端不可用 | 命令行 `--rhi metal`（不用改源码） | rc=1，点名 metal（"QRhi::create() 返回 nullptr"）；不带 `--rhi` ⇒ rc=0 |
| D 软件光栅 | `set QSG_RHI_PREFER_SOFTWARE_RENDERER=1` | rc=1，两条判定各点一次名：环境变量 + `adapter="Microsoft Basic Render Driver" type=cpu-software` |

A/B 都是**源码级**反证：**改完必须重建**（Windows 的 `CopyFile` 保留 mtime，复制回去不触发重链 ⇒
必须 `touch`/改写源文件再重建；见 `docs/agents/test-disciplines.md` 的工具坑）。

### 13.7 记账 / 已知边界（**都不是**"以后再说"，是范围外）

* **材质/贴图/球面贴图/描边/阴影**：票面与 spec 的 Out of Scope。视口现在只有一条
  Lambert 着色的实心管线（无贴图、无材质），它的存在理由是"看见求值器的几何"。
* **视口里没有物理**：`SkeletonEvaluator` 没有 `PhysicsStepper`，日志里有一条
  `[WARN] eval.physics_not_advanced`（照实说）。带 profile 的视口留给后续票。
* **着色器是运行时 HLSL**，不是 `.qsb`：钉死的 Qt 只装了 qtbase（没有 qsb / Qt6ShaderTools），
  而 D3D11 后端本来就用 `D3DCompile` 在运行期编 HLSL（`qrhid3d11.cpp` 的
  `compileHlslShaderSource()`：key = `{HlslShader, 50}` ⇒ `vs_5_0`/`ps_5_0`）。
  三条上游约定照做：着色器在**运行期**编、顶点输入语义名固定 `TEXCOORD<location>`、资源绑定无 native map
  时按 1:1（binding 0 → `register(b0)`）。矩阵按本仓约定：**行主序内存布局 + 列向量**
  ⇒ cbuffer 里 `row_major float4x4` + `mul(viewproj, float4(p,1))`，上传 `P*V`
  （视口是**唯一**一处 `P*V` —— 写成 `V*P` 的症状是"画面只有背景色"：几何全被裁掉，但清屏色照旧、
  没有任何报错；定位法是"把第一帧上传的矩阵打出来对账"，`clip.w` 必须等于相机空间 z）。
  **换 Qt 大版本时的核对清单**（tech lead 裁决 ③）：出处 = `qrhid3d11.cpp` 的 `compileHlslShaderSource()` /
  建 input layout 的那段（6.11.2 是 4878-4891）/ `mapBinding()`。同一张清单写在 `src/gui/viewport.h` ③ 与
  `src/gui/viewport.cpp` 的着色器注释里（改着色器的人第一眼就能看到），不只是本文件。
* **RHI 头住在 Qt 的私有 include 布局**里（`include/QtGui/6.11.2/QtGui/rhi/qrhi.h`）
  ⇒ `src/gui/CMakeLists.txt` 链了 `Qt6::GuiPrivate`。**这是有意识的披露**（tech lead 裁决 ②；理由与边界写在
  CMakeLists 的注释里）：RHI 是**公开 API**（Qt 文档里的 QRhi / QRhiWidget / QRhiDriverInfo），只是头装在私有
  include 布局里；我们**不含私有符号依赖** —— 没有一行 `_p.h` 私有头、没用一个未出现在 Qt 文档里的符号
  （grep -rn `_p.h\|private/` src/gui 为空 —— 没包含任何 _p.h 私有头；我用到的 RHI 头只有 <rhi/qrhi.h>（及它自己带进来的 <rhi/qrhi_platform.h>）这类公开头。判定用的是 `QRhi::backend()/backendName()/driverInfo()`、
  `QRhi::create()` 的 InitParams 这些公开 API）。它只影响**构建期**，运行期仍然只有 Qt6Core/Gui/Widgets
  三个 DLL（ADR-0005 的可替换性不变）；删掉这行会让 `src/gui` 编译不过（C1083: rhi/qrhi.h）—— 一眼看到原因。
* offscreen 下视口**画不出来**（Qt 的平台能力），所以真窗口那条路是**手工验收**：
  命令与原始输出在票面 Comments。
* **手工证据的边界（后果照实写）**：自动化覆盖的是数据路径 + 后端判据（`--rhi-probe` 与控件共用
  `validate_rhi()`）；"控件真的调用了那个判据"只有**手工**证据 —— 若有人删掉 `Viewport::initialize()`
  里的断言调用，`tools	est.bat` **抓不到**。这是**有意**的形态（tech lead 裁决 ④）：无桌面环境里必然红的
  用例更糟，而"grep 源码里有没有调用"那类**文本守卫**不跑行为、改名就能骗过，本仓不靠它。所以真窗口
  的断言输出（后端名 + 适配器描述 + rc）在票面 Comments 里逐条留档。

---

## 14. 时间轴与擦洗（票 15）

**Status:** 已实施（落地记录、反证与原始输出见
`.scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md` 的 `## Comments`）

### 14.1 一句话语义：**擦洗到第 N 帧 ≠ 孤立地求值第 N 帧**

按 ADR-0009 的锁定决定：**任意帧的结果 == 从起始帧连续跑到该帧的结果**（物理世界的状态是有历史的；
起始帧内**不**推进物理，之后每帧推进它的那些 substep）。这一条在实现里落成三句话：

* 擦洗到 N ⇒ 求值器**连续**跑 `起始帧..N`（`TimelineSession::seek_world`，**不许**「跳过去只算 N」）；
* 往**回**擦（N → M，M < N）⇒ 从起始帧**重建**再连续跑到 M —— 走的是
  `BulletPhysicsStepper::begin_frame` 的 world-rewound（`bullet_physics_stepper.cpp` 里那段
  `frame <= last_frame` ⇒ `reset_world()` + `build()`），也就是 `eval_probe` 自检的那条能力。
  本票**用它**，不绕开它：往回擦的请求上会打 `rewound=true`，并且重算出来的字节由
  `frame_mismatch` 守卫追认（同一帧第二次算出来必须与第一次逐位相同）；
* **帧缓存只是加速器**：缓存里存的就是「连续跑到那一帧」的结果；关掉缓存逐位相同（见 §14.5）。

### 14.2 两半（与票 14 的视口**同一个形状**）

控件那半（QRhiWidget 的邻居）在 offscreen 下没有窗口，所以时间轴同样拆两半，各有一条可验证的缝：

| 半边 | 实现 | 怎么验 |
|---|---|---|
| **数据路径**（帧号 -> 求值 -> 骨/顶点指纹、帧缓存、编辑数据只读摘要、帧号->时刻） | `src/gui/timeline.{h,cpp}`、`src/gui/timeline_cli.{h,cpp}` | **无头**：`--timeline-dump <file.json>`；`tests/test_15_timeline.py` |
| **控件**（帧号/时刻标签、逐帧擦洗滑块、播放/暂停、数据行） | `src/gui/timeline_panel.{h,cpp}`（objectName 仍是票 13 的 `mmdm_timeline`） | **无头探针** `--timeline-probe`（按 objectName 找控件 + 真的调 set_frame/play/tick/pause，把每一步的 report 原样打出来）；**真窗口** `--timeline-window`（人拖滑块/点播放，`--timeline-shot` 存 PNG 给眼睛） |

票 13 的控件树与 objectName 契约**一个字都没变**：`mmdm_timeline` 还在、还在布局里、冒烟仍然 13/13
（只是那个占位 `TimelinePlaceholder` 与 `mmdm_timeline_hint` 标签没了 —— 票 13 的 Comments 里就写着
「票 15 接擦洗与播放」）。票 15 **没有**把新控件（滑块/按钮/标签）加进 `key_widgets()`，
所以冒烟的输出形状与票 14 那份记录逐字相同。

### 14.3 命令

```bat
rem 数据路径（无头，不需要窗口）—— 三条路径的指纹就是拿它比的
build\mmdm_gui.exe --timeline-dump build\tl.json --model <pmx> --motion <vmd> --timeline-play 0-24
build\mmdm_gui.exe --timeline-dump build\tl.json --model <pmx> --motion <vmd> --timeline-scrub 30,10,10
build\mmdm_gui.exe --timeline-dump build\tl.json --model <pmx> --motion <vmd> --timeline-scrub 0,1,2 --no-frame-cache
build\mmdm_gui.exe --timeline-dump build\tl.json --model <pmx> --motion <vmd> --frame 7 --end 40 --profile stable --substeps 2

rem 控件那半的无头探针（不显示窗口；--timeline-scrub 在这里是探针的帧号脚本）
build\mmdm_gui.exe --timeline-probe --model <pmx> --motion <vmd> --timeline-scrub 5,3,5

rem 真窗口（人操作；--timeline-shot 是「拍一张就退出」）
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --timeline-window --model <pmx> --motion <vmd> --frame 7 --timeline-shot build\shot.png
```

三个**注入**只走环境变量（故意不给命令行开关 —— 免得有人以为它们是功能）：

```bat
set MMDM_TIMELINE_CACHE_CORRUPT=off-by-one    rem 缓存查询键错开一位 ⇒ 命中时交回**前一帧**
set MMDM_TIMELINE_TIME_BASE=float-fps         rem 帧号->时刻改成「每帧 += 1/fps」的浮点累加（会漂移）
set MMDM_TIMELINE_WRITE_EDIT=2                rem 擦洗到第 2 帧时往动作里写一个键（票面第 5 条禁止的事）
```

### 14.4 「它实际会拿去显示的那份数据」是什么

`--timeline-dump` 每个请求写一行，里面有六个**独立**的 sha256（都是 float32 原始字节）与一个合成指纹：

| 字段 | 覆盖的字节 | 谁能独立对账 |
|---|---|---|
| `bone_sha256` | 每骨 `world` + `local` 共 32 个 float32 | —— |
| `world_sha256` | 每骨 `world`（16 个 float32，顺序 = 骨下标） | **既有 CLI 出口** `dump_bones` 的 `{"frame","bone","idx","m"}` 流（`%.9g` 文本是 float32 的精确往返） |
| `local_sha256` | 每骨 `local` | —— |
| `vertex_sha256` | 蒙皮**位置**（每顶点 3 个 float32） | **既有 CLI 出口** `dump_bones --vertices` |
| `normal_sha256` | 蒙皮法线 | —— |
| `pose_sha256` | 姿态通道（每骨 position 3 + rotation 4 + `physics_driven` 1 字节） | 物理写回就落在它上面（「物理真的推进了没有」的凭据） |
| `fingerprint` | 上面六份摘要按**固定顺序**串起来再算一次 | —— |

骨与顶点**只有一份实现**：`SkeletonEvaluator::evaluate/skin`（票 04）、物理走票 05 的
`BulletPhysicsStepper`、起始帧走 `SkeletonEvaluator::set_start_frame`（ADR-0009）。
`src/gui/timeline.cpp` 里一行蒙皮数学、一行四元数数学都没有。

`tests/test_15_timeline.py` 用 Python 独立重算这两个摘要（`struct.pack("<16f"/"<3f")` + `hashlib`），
逐帧与 `world_sha256` / `vertex_sha256` **逐位相同** —— 这是「两条路打的是同一份数据」的字据，
不是「我没改求值器」的口号。

### 14.5 帧缓存只是加速器（三句话都是可验的）

1. **命中**：直接交回「当初连续跑到那一帧」的那份样本，**一次求值都不做**（世界停在原地不动 ——
   `world_frame_before == world_frame_after`）。这是缓存真正的加速路径。
2. **未命中**：往前逐帧推进；往回从起始帧重建后连续跑到目标帧。
3. **关缓存**（`--no-frame-cache`）：整串请求的六个子摘要与指纹**逐位相同**（
   `test_frame_cache_off_is_bit_identical_and_still_accelerates` 逐帧比）。
   同时它**真的**省了求值：`--timeline-scrub 5,3,5` 实测 `evaluations=10`（1 次命中）vs
   关缓存 `evaluations=12`（0 次命中），而两边的 `fingerprint` 相同。

两条进程内的守卫（都会在违反时点名判红）：

* `cache_mismatch`：缓存条目必须属于**被请求的那一帧**（请求第 N 帧却拿到第 N-1 帧 ⇒ 红）；
* `frame_mismatch`：同一帧第二次被算出来（往回擦之后的重建）必须与第一次**逐位相同**（否则红）。

### 14.6 帧号 -> 时刻：整数帧 / 整数 fps，绝不浮点累加

MMD 的时间基就是**整数帧 + 30fps**（`core/scene.h` 的 `kTimelineFPS`）。唯一的映射实现在
`gui/timeline.h` 的 `frame_time()`：它返回一个**有理数** `(frame, 30)`，dump 里逐请求打成
`time={"frame":N,"fps":30,"numerator":N,"denominator":30,"seconds":"%.17g"}`，
`seconds` 由那个有理数**一次除法**算出来（没有累加 ⇒ 不会漂移）。

播放定时器的 33ms（`playback_timer_interval_ms()` = 1000/30）**只是 Qt 的节拍**：它不参与求值、
不参与时刻，改它不会改变任何字节。

反证（`$MMDM_TIMELINE_TIME_BASE=float-fps`）：把映射改成「每帧 += 1/fps」⇒ 第 6 帧起就与精确值不等
（实测 **0.19999999999999998** vs 精确 **0.20000000000000001**），而测试里「每个请求的 seconds 必须
逐位等于 Python 用整数除法算出的 frame/30」那条当场变红。`--start 100000 --timeline-scrub 100000`
也逐位精确（100000/30），说明它**不**随帧数累积误差。

### 14.7 擦洗不写编辑数据（记账与边界照实写）

* `--timeline-dump` 每个请求都带 `edit_sha256`（编辑数据的只读摘要，覆盖面见下一段）；
  整串请求的 `edit_before_sha256 == edit_after_sha256`、`edit_records_after == 0`。
* **数据路径里没有任何写路径**：`go_to()` 只读会话（求值 -> 指纹 -> 缓存）。
* `--timeline-probe` 的每一步都报 `edit_records=0`（控件同样只读会话）。
* **未接上的那一半（如实登记）**：撤销栈是票 17 的活，所以「不进撤销栈」这条现在**没有**一条独立的
  记录结构可以检查 —— 本票的判据是「编辑数据摘要逐位不变 + 编辑记录计数 0 + 注入写一个键会被抓住」
  三条拼起来的。编辑记录计数的**唯一**生产者是测试注入 `$MMDM_TIMELINE_WRITE_EDIT`
  （正常路径上一次都不进 `write_edit_record()`）—— 换句话说这一列现在还没有票 17 那个真生产者。
* 编辑数据摘要的覆盖面（**登记的范围**，不是「完全证明」）：模型源字节（`source_bytes` = 盘上那份文件
  的内容）、静置骨架（`Bone` 的全部字段，含 origin/付与/IK）、顶点与索引、材质、形态、
  刚体/关节/软体、动作（全部关键帧的数字与原字节）、实例变换、场景对象表、时间轴范围。
  **不**覆盖：姿态通道与物理世界状态（那是**运行期**状态，物理每帧都在写它，它不是编辑数据）、
  纹理与显示枠与追加 UV（本仓没有任何写路径碰它们）。

### 14.8 真窗口那半：证据的边界（与票 14 同一条纪律）

* 控件的**游标/擦洗/播放暂停**由 `--timeline-probe` 在**无头**下覆盖（真的调 set_frame/play/tick/pause，
  把每一步的 report 打出来，期望值由测试判）—— 这不是像素判据；
* `--timeline-window --timeline-shot <png>` 只是**给眼睛**的（票 28 的纪律：不做金值比对、不存基线 PNG）；
* 没覆盖到的：Qt 定时器**真的**按 33ms 起跳这件事（探针是直接调 `tick()`，不依赖真实时间）、
  以及「人拖滑块时 Qt 的信号真的连上了」（那要用眼睛看窗口）。两者都是**有意**的取舍：
  无桌面环境里必然红的用例更糟，而「grep 源码里有没有 connect」那种文本守卫不跑行为、改名就能骗过。

### 14.9 记账 / 范围外

* 时间轴控件**不含装载路径**：没有 `--model` 时它只显示帧号/时刻（那是票 20 的活 —— 本票不发明一条
  假的装载路径）。会话只在 `--timeline-dump` / `--timeline-probe` / `--timeline-window` 里被建起来。
* **没有**接视口：`--timeline-window` 不画模型（渲染是票 14 的活，两者的接线留给后续票）。
* 只支持**一个**模型实例（不是票 14 的两个）：时间轴是「一个场景在时间上怎么走」，
  多实例要等场景/工程文件（票 20）落地。
* `--timeline-play` 的**第一帧**也走 `go_to(first)`（不是「从当前帧继续」）：一次运行 = 一串独立的
  请求，这与控件的「播放」语义一致（滑块拖到哪里就从那里开始）。
* 结束帧越界/坏语法一律**点名**：越界擦洗 rc=1、坏参数 rc=2、播放越过末帧 rc=1（不许回绕、不许夹取）。
  ★ **票 36 显式更新（取代）**：上面这句里的「末帧」原来指**装载记录**
  （`TimelineRun::end_frame` = 会话装载时读到的那个 --end 值），从票 36 起指**活**范围
  （`Scene::timeline.end`）；装载记录只作**诊断**（`--timeline-dump` 的 `end_frame`、
  控件报告的 `load_end`、点名文本里那句话）。**谁取代谁**：票 15 锁的「按装载记录停 / 按装载记录判越界」
  由票 36 的「按活范围停 / 按活范围判越界」取代（`TimelineSession::advance()`、
  `TimelineSession::go_to()` 的上界、`TimelinePanel::tick()` 的末尾、
  `TimelinePanel::sync_range_from_session()`）。
  **为什么**：票 33 让活范围在编辑之后**真的会变**（删掉末帧的键 ⇒ 它变小；在更后面打键 ⇒ 它变大），
  而装载记录是「装载时读到多少」的历史值；按历史值停会让用户播到**已经没有键的帧**上（票面点名的那个错），
  按历史值判越界则会让会话拒绝显示它**自己**认为在范围内的帧。
  详细记录与原始输出：§19.3（本文件）与 `.scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md`
  的「★ 票 36 的更新：这条边界语义被**显式取代**」那一节。
  ★ 票 15 的**其余**语义一个字都没改：不静默夹取、不回绕、起始帧内不推进物理、同一帧三条路逐位相同、
  坏语法 rc=2（`tests/test_15_timeline.py` 的断言原样绿）。★

### 14.10 测试注入总表（**所有** MMDM_* 注入都在这一张表里）

将来审计要能一眼找全 —— 注入**不许散落**在别处。纪律（与票 14 的注入同一条）：

* 只走**环境变量**（故意不做成命令行开关，免得被当成功能）；默认全部**不生效**；
* 生效时**必须打一行 `[WARN]` 点名它是测试注入**（「响亮」是要求，不是礼貌）；
* **只在测试里用**：正常路径一次都不许依赖它们；变量未设时输出与「注入这条路」无关
  （`tests/test_15_timeline.py::CacheCorruptionProofTest::test_without_injection_variables_the_output_is_the_clean_one`
  钉这一条：显式给「默认值」与不给，逐位相同）。

| 环境变量 | 注入什么 | 默认（不设时） | 谁在验 |
|---|---|---|---|
| `MMDM_TIMELINE_CACHE_CORRUPT=off-by-one` | 帧缓存的**查询**键 = 帧号 - 1 ⇒ 命中时交回**前一帧**的数据（「缓存不是加速器」） | 空 = 正常缓存（查询键 = 帧号） | `tests/test_15_timeline.py` 的 `CacheCorruptionProofTest`（rc=1 + 点名 + 第 1 帧指纹 == 第 0 帧指纹） |
| `MMDM_TIMELINE_TIME_BASE=float-fps` | 帧号 -> 时刻改成「每帧 += 1/fps」的**浮点累加**（从第 6 帧起漂移） | 空 = 有理数一次除法（`frame_time()`） | 同文件的 `TimeBaseTest` |
| `MMDM_TIMELINE_WRITE_EDIT=<帧>` | 擦洗到那一帧时往动作里**写一个键**（票面第 5 条禁止的事） | 空 = 一次都不写（`edit_unchanged=true`、编辑记录 0） | 同文件的 `EditDataTest`（rc=1 + 点名 + 记录 +1） |
| `MMDM_TIMELINE_SHRINK_LAST_FRAME=1` | 装载的**最后一步**删掉末帧上的全部骨键（走唯一的写回缝 `gui/edit_seam.h` + 重算派生量）⇒ 造出「**活**范围 < 装载记录」这个场景（票 36 的 (ii) 要它） | 空 = 一个字节都不动（装载只读） | `tests/test_36_session_honesty.py` 的 `LiveEndBoundaryTest`（活范围 518 -> 515、装载记录不动、播放/擦洗按 515 停或判越界） |
| `MMDM_VIEWPORT_CORRUPT_VERTEX=<实例号>:<顶点号>:<dx>,<dy>,<dz>`（**票 14**） | 把那个**蒙皮**顶点挪一下（证明视口用的就是求值器那份几何） | 空 = 不注入 | `tests/test_14_viewport.py`（见 §13.5/§13.6） |

三个时间轴注入的「响亮」原始输出（各自跑一次，只摘那行 `[WARN]`）：

```text
$ set MMDM_TIMELINE_CACHE_CORRUPT=off-by-one && build\mmdm_gui.exe --timeline-dump … --timeline-scrub 0,1
[WARN] timeline: $MMDM_TIMELINE_CACHE_CORRUPT=off-by-one 已注入：帧缓存的**查询**键错开了一位（查询第 N 帧时用的是第 N-1 帧的键）⇒ 命中时交回的是**前一帧**的数据。这是**测试注入**（票 15 的反证③），不是正常路径。

$ set MMDM_TIMELINE_TIME_BASE=float-fps && build\mmdm_gui.exe --timeline-dump … --timeline-scrub 6
[WARN] timeline: $MMDM_TIMELINE_TIME_BASE=float-fps 已注入：帧号 -> 时刻改成了「每帧 += 1/fps」的**浮点累加**（会漂移）。这是**测试注入**（票 15 的反证④），不是正常路径。

$ set MMDM_TIMELINE_WRITE_EDIT=2 && build\mmdm_gui.exe --timeline-dump … --timeline-scrub 0,1,2
[WARN] timeline: $MMDM_TIMELINE_WRITE_EDIT=2 已注入：擦洗到这一帧时会往动作里**写一个键**（= 擦洗写了编辑数据，票面第 5 条禁止的事）。这是**测试注入**（票 15 的反证⑤），不是正常路径。

（三个变量都不设时：dump 里 `cache_corrupt=none / time_base=integer-frame-over-integer-fps / write_edit=none`，
一行 `这是**测试注入**` 的 WARN 都没有。）
```

### 14.11 三处「有意的形状」（读代码的人必须能一眼看到原因，别把它们「修」成一致）

1. **`--profile` 默认值故意与 `dump_bones` 不一样**：时间轴默认 `stable`（**物理真的推进**），
   而 `dump_bones` 默认是 `none`（纯 FK/IK）。理由：ADR-0009 那条语义（「任意帧 == 从起始帧连续跑到
   该帧」）**只有物理真的跑起来才可观测** —— 证据就是票 15 的两条对照：起始帧带物理 vs `--profile none`
   的六个子摘要**逐位相同**（起始帧内不推进物理），而第 1 帧起就不同。
   两个不同的默认值是**有意的**，不是疏漏。把 GUI 默认与 `dump_bones` 对齐的代价是：时间轴上的预览
   会缺物理（而那正是 MMD 用户要看的东西），所以不这么选。要纯 FK/IK 就显式 `--profile none`。
2. **`--timeline-play <首>-<末>` 的语法由票 15 定**（它是工具/测试面的形状，不是用户契约：
   票面的用户故事只说「播放/暂停」）。控件那一侧的播放是 QTimer 每滴答 `advance()`（= `go_to(上一帧 + 1)`），
   与 `--timeline-play` 走的是同一条路。
3. **票 13 的冒烟契约是什么**：**`objectName` + 那 13 条**（名字、清单长度、可见性/尺寸判据、
   `menus=File,Edit,View,Help`），**不是方括号里的文案**。票 15 把 `mmdm_timeline` 那条的人话从
   「时间轴占位」改成「时间轴（票 15：帧号/时刻/擦洗/播放）」（它不再是占位控件了），
   `tests/test_13_gui_shell.py` 只按 `objectName` 匹配 ⇒ 9/9 照样绿。
   新控件（`mmdm_timeline_slider` / `_play` / `_frame` / `_time` / `_data`）**没有**进 `key_widgets()`：
   它们是控件内部结构，不是主窗口骨架的契约。




---

## 15. 选择与骨骼操作器（票 16）

**Status:** 已实施；**票面第 4 条（拖拽结果通过算子写回）阻塞于票 32**（ADR-0007 的后半 ——
`InteractionContext` / `invoke` 与写键算子）。落地记录、逐条验收的原始输出、五条源码级反证见
`.scratch/gui-motion-editing/issues/16-selection-and-gizmos.md` 的 `## Comments`。

### 15.1 一句话结构：**三半**（拾取数学 / 拖拽数学 / 唯一的写回缝）

票面第 3 条要求「拖拽的数学是**无头可调用的纯函数**，GUI 只负责喂鼠标」，第 4 条要求「写回通过算子、
不直接改数据」。落成三件事：

| 半边 | 实现 | 怎么验 |
|---|---|---|
| **拾取的数学**（像素 -> 射线；射线 ∩ 骨骼胶囊 / 包围盒） | `src/gui/selection.{h,cpp}`（纯函数） | 无头 `--gizmo-dump` + **Python 独立重算**（用票 14 的 `--viewport-dump` 给的 view/projection 矩阵反解射线、用 dump 出来的几何重算判定） |
| **拖拽的数学**（平移 / 旋转手柄 × 轴系 × 约束模式 -> 新变换） | `src/gui/gizmo.{h,cpp}`（纯函数） | 同上：Python 独立重算同一条数学（轴-射线最近点 / 平面交点 / 平面夹角 / 左乘合成） |
| **会话（唯一的控制器）**：像素 -> 射线 -> 纯函数 -> **一个编辑请求** | `src/gui/gizmo_session.{h,cpp}` | `--gizmo-dump`（无头）与 `--gizmo-probe`（控件，用**同一个函数**）给出**逐位相同的变换指纹** |
| **唯一的写回缝** | `src/gui/edit_seam.{h,cpp}` | 「编辑数据变了 ⇒ 只能是算子跑过」这条不变量 + `$MMDM_EDIT_BYPASS=direct-write` 反证 |

控件那一侧（`src/gui/viewport.{h,cpp}`）在票面的这两条里只有**把像素喂进会话**的职责：

```cpp
void Viewport::mousePressEvent(QMouseEvent *event) {
    ...
    gizmo_events_.press = gizmo_->press(static_cast<float>(position.x()), static_cast<float>(position.y()));
}
```

**一行拾取/拖拽数学都没有**。这条不是口号：`--gizmo-probe` 会把控件这一路算出来的变换指纹与无头那一路
**逐位**对照（见 §15.5）。

### 15.2 命令

```bat
rem 拾取（无头）：命中/未命中各若干条；--gizmo-op 可重复、按顺序执行
build\mmdm_gui.exe --gizmo-dump build\pick.json --model <pmx> ^
    --gizmo-op pick:640,300 --gizmo-op pick:100,100

rem 拖拽（无头）：drag:<handle>:<space>:<constraint>:<snap>:<x0>,<y0>:<x1>,<y1>
build\mmdm_gui.exe --gizmo-dump build\drag.json --model <pmx> ^
    --gizmo-op drag:translate_x:world:axis:0:600,150:700,150 ^
    --gizmo-op drag:rotate_z:world:axis:0:600,150:700,150

rem 无头 == GUI 的对账（控件路径 + 无头孪生，逐位比指纹）
build\mmdm_gui.exe --gizmo-probe --model <pmx> --gizmo-op drag:...

rem 数据参数（与票 15 同义）：--model / --motion / --start / --end / --frame / --profile / --substeps
rem 本票自己的两个：--gizmo-radius <f>（骨骼胶囊半径，默认 0.4 单位）/ --viewport-size WxH（像素）
```

六个**注入**只走环境变量（故意不给命令行开关 —— 免得有人以为它们是功能）：

```bat
set MMDM_PICK_IGNORE_BOUNDS=1                  rem 判定里丢掉包围盒判据
set MMDM_PICK_NEAREST_BONE=1                   rem 恒返回最近的那根骨（连"没命中"也返回）
set MMDM_GIZMO_FLIP_AXIS=x                     rem 把那根手柄轴取反
set MMDM_GIZMO_IGNORE_CONSTRAINT=1             rem 忽略约束模式（一律按 axis 走）
set MMDM_GIZMO_WIDGET_CORRUPT=off-by-one-pixel rem **只有控件这一路**喂的像素偏一格
set MMDM_EDIT_BYPASS=direct-write              rem 绕过唯一的写回缝，直接改 Motion
```

### 15.3 拾取的判定（唯一处；测试按它独立重算）

**候选集** = 骨架里**可拾取**的骨（`Bone::visible && Bone::user_handleable`，资产自带的标志；
TDA ミク 上 206 根里 166 根可拾取）。每根候选骨有两个判据：

* **骨骼胶囊**：射线与**有限线段** `[head, tail]` 的最近距离 `<= radius` 即命中，`t` = 最近距离处的
  射线参数。`head` = 该骨的世界位置；`tail` = 接続先（`has_connection_bone` 时取那根骨的世界位置，
  否则把 `connection_offset` 用该骨的世界矩阵变换过去）—— 两者都来自求值结果（`BonePose::world`）。
* **包围盒**：世界空间 AABB = 把**权重指向该骨**的那些**蒙皮后**顶点位置全部包进去
  （顶点来自 `SkeletonEvaluator::skin`，与视口画的顶点是同一批）。

**命中集合 = 两个判据的并集；胜者 = `t` 最小**；`t` 相等时 `bone` 判据优先于 `bounds`（更精确的那个），
再相等取**下标小**的骨。两个判据都没命中 = 未命中（`bone = -1`）。

实测（`--gizmo-dump`，真资产 `miku.pmx`，1280x800）：

```text
[OK] gizmo op 0 pick: bone #156 'しっぽ３' via bounds t=47.9103508（候选 166 根、命中 2 根）
[OK] gizmo op 1 pick: bone #116 'ﾈｸﾀｲ４' via bounds t=43.3170891（候选 166 根、命中 5 根）
[OK] gizmo op 2 pick: bone #12 '上半身2' via bounds t=43.8591805（候选 166 根、命中 6 根）
[OK] gizmo op 3 pick: bone #1 '全ての親' via bone t=45.100853（候选 166 根、命中 4 根）
[OK] gizmo op 4 pick: bone #19 '頭' via bounds t=44.0109215（候选 166 根、命中 5 根）
[OK] gizmo op 5 pick: 未命中（候选 166 根、命中 0 根）
[OK] gizmo op 6 pick: 未命中（候选 166 根、命中 0 根）
[OK] gizmo op 7 pick: 未命中（候选 166 根、命中 0 根）
```

**「命中/未命中各若干条」不够，包围盒必须真的承重**：上面 8 条里有 4 条的胜者是靠**包围盒**赢的
（`via bounds`），所以「忽略包围体 ⇒ 必须红」那条反证不是空转（用例
`test_bounds_criterion_is_load_bearing` 直接从 dump 里算：把包围盒判据拿掉，胜者或判据会变的像素 >= 1）。

**期望值从哪来**（不是实现自己造的）：`tests/test_16_selection.py` 用 Python 把
① 射线（用票 14 的 `--viewport-dump` 的 view/projection 矩阵独立反解）、
② 每个候选的两条判据、③ 判定规则各重算一遍，与 dump 逐条对账（实测：射线起点偏差 0、
方向 1e-9 量级；166 个候选的 `t_bone`/`t_bounds` 最大偏差 5e-6）。候选集「比骨总数少」这一条也拿
**独立生产者** `mmdm dump_bones` 的骨清单对照（166 < 206 ⇒ 操作不可/不表示的骨真的被排除了）。

### 15.4 拖拽的数学（纯函数；手柄 × 轴系 × 约束模式）

| 手柄 | 轴 | 序 | 约束模式是**输入的一部分** |
|---|---|---|---|
| `translate_x/y/z` | 一根轴 | 拖拽沿它走 | `axis` 沿轴（轴-射线最近点之差）；`plane` 在垂直于该轴的平面里；`view` 把轴投到视平面上再沿它走 |
| `translate_yz/zx/xy` | 一个平面（法向 x/y/z） | 平面里移动 | `plane` 在该平面里；`view` 在视平面里；`axis` **无定义 ⇒ 点名拒绝** |
| `rotate_x/y/z` | 一根轴 | 绕它转 | `axis`/`plane` 由**平面交点**的夹角定角；`view` 绕**视线**转（屏幕外圈） |
| `rotate_view` | 视线 | 绕视线转 | 只认 `view`；`axis`/`plane` **点名拒绝** |

* **轴系**：`world` 的轴 = 世界单位轴；`local` 的轴 = 该骨**父链世界旋转**作用后的轴。
* **旋转的合成次序**（写死在 `gizmo.h`）：绕世界轴 `a` 转 `θ` ⇒
  `new_local = Δ(父链⁻¹·a, θ) · old_local`（「把世界轴搬进局部坐标系、再**左乘**」）。
* **吸附**：`snap > 0` 时平移取步长的整数倍、旋转取度数的整数倍；`snapped` 如实回显。
* 退化情形（轴与射线平行 / 交点在背后 / 视平面退化成一个点）一律**点名拒绝**，不猜一个位移。

实测（8 条手柄 × 轴系 × 约束，全部通过；`写回[...]` 那一段见 §15.6）：

```text
[OK] gizmo op 0 drag: bone #19 '頭' transform_sha256=6956bf1357d68f9d3727d78ec65f55255b42310ea9d4cae72d91a1773ca4e51c 写回[算子 set_bone_key found=0 status=unknown-operator wrote_edit=0]
[OK] gizmo op 1 drag: bone #19 '頭' transform_sha256=c3202e5fb15dd6338bb6461f202dd8f5db1caf12f69a9c8a6bafa32f65bf8906 写回[...]
[OK] gizmo op 2 drag: bone #19 '頭' transform_sha256=2d9916cb1e7b042f76ba629f40fd61d38e61d8a6a5c787def1127b2fc1c38fa4 写回[...]
[OK] gizmo op 3 drag: bone #19 '頭' transform_sha256=c21d5f9cb9dbd94964f4d74327228c95578002458d978d18315f2a7fbf85a6d1 写回[...]
[OK] gizmo op 4 drag: bone #19 '頭' transform_sha256=9f13c81a2e89625e90024b64ab7d7035ed800723bb3b374828205955931795a4 写回[...]
[OK] gizmo op 5 drag: bone #19 '頭' transform_sha256=a5bf0103c92bb68c1bcf63b1de82c3d69afc7fdf9a8efacce61f5c4c16490131 写回[...]
[OK] gizmo op 6 drag: bone #19 '頭' transform_sha256=4b79fb048160b5b3c10dc450bb988a0209191d9645cb10a75a57a17e66a00925 写回[...]
[OK] gizmo op 7 drag: bone #19 '頭' transform_sha256=eefbd868155e0fe0c9401a654a97274ea47b6da51cbef06240cf37a0ae5889b1 写回[...]
```

8 条指纹两两不同（`test_all_handle_kinds_produce_distinct_results`），并且：
`translate_x/world/axis` 的世界位移**只**在 x 上（把变换反解回世界再判，y/z 偏差 < 1e-4）；
`constraint=axis` 与 `constraint=view` 的同一组像素给出**不同**变换；
`snap=10` 的位移是 10 的整数倍。

**为什么要独立重算而不是「比一次」**：这条链是
`像素 -> 射线 -> 手柄轴 -> 最近点/交点 -> 局部化 -> 新变换 -> sha256`。Python 那一份是 float64、
实现里的中间量全是 float32，所以容差是**相对**的（`5e-5 × |值|`，实测最大偏差 2.5e-4@|值|≈12 ——
比 float32 的 eps 大两个量级，是求交本身的敏感度）；而**指纹**那一条是逐位的：实现印出来的
7 个 float32 的 sha256 必须等于它印的指纹（`transform_sha256` 是「无头 == GUI」的通货，它必须真的是
「它印出来的那份变换」的 sha256，不是从别处算的）。

### 15.5 「无头 == GUI」怎么做成**可证**的（本票的头号验收）

三条路，全部落在**同一个函数**（`GizmoSession::press/move/release`）上：

1. `--gizmo-dump`：无头数据路径（不建任何 Qt 对象）；
2. `--gizmo-probe` 的**控件这一路**：建起与 `--smoke-test` 同一棵骨架，把会话挂到视口控件上，
   用**真的 `QMouseEvent`** 把同一串 op 喂进去 —— 走的就是 `mousePressEvent / mouseMoveEvent /
   mouseReleaseEvent`；
3. `--gizmo-probe` 的**无头孪生**：同一组像素、同一个 `GizmoSession` 实现。

实测（8 条 op）：

```text
[INFO] gizmo probe: platform=offscreen window=1584x935 viewport=1280x800（控件自己的像素；会话与孪生都用这两个数）控件这一路喂了 24 个鼠标事件
[INFO] gizmo probe: 控件留下的事件字据（最近一次鼠标事件的三份结果）：press(ok=1 picked=1 bone=19) move(ok=1) release(ok=1) events=24
[OK] gizmo probe widget | op 0 drag: bone #19 '頭' transform_sha256=6956bf1357d68f9d3727d78ec65f55255b42310ea9d4cae72d91a1773ca4e51c ...
[OK] gizmo probe twin   | op 0 drag: bone #19 '頭' transform_sha256=6956bf1357d68f9d3727d78ec65f55255b42310ea9d4cae72d91a1773ca4e51c ...
[OK] gui gizmo probe: 无头 == GUI（8 个 op 的 transform 指纹 + 判定 + 写回结论逐位相同；控件这一路真的喂了 24 个鼠标事件）same=true
rc=0
```

两条纪律是**同一条**：

* **像素要真的同一组**：`--gizmo-probe` 先把视口控件**钉到** `--viewport-size`（`setFixedSize`），
  再读回它的真实几何；钉不住就**点名失败**（不许拿一个别的尺寸悄悄跑）。offscreen 下自然尺寸是
  790x665（窗口 1280x800 减掉两侧 dock 与时间轴）—— 那是个偶然值，不能当判据的前提。
* **两条路都不许有第二条算法**：控件那三个函数里只有「喂像素」这一行。

**反证（会失败的路）**：`$MMDM_GIZMO_WIDGET_CORRUPT=off-by-one-pixel` 只让**控件这一路**的像素偏一格：

```text
[FAIL] gizmo probe: 第 0 个 op 两路**不是**同一个结果 —— transform_sha256：
       控件=c9e4ce95774e26c6c627d24a2622379e52956ad7450eb9a878d510cd71b91bfa
       无头=6956bf1357d68f9d3727d78ec65f55255b42310ea9d4cae72d91a1773ca4e51c
rc=1
```

**一条实测的工具坑（写在这里免得下一个人再撞）**：探针**不用** `QApplication::sendEvent` ——
offscreen 下 Qt 对**非自发**的 `MouseMove` / `MouseButtonRelease` 不投递（实测：`sendEvent` 之后
`mouseMoveEvent` / `mouseReleaseEvent` 一次都没进，控件留下的字据是 `events=1`）。
改用 `Viewport::deliver_gizmo_mouse()`：它构造同一批 `QMouseEvent` 并直接调用**同一批**处理函数
（它们就是 `QWidget` 那三个 virtual 的 override，真窗口里由 Qt 调用的也正是它们）。

### 15.6 写回缝：形状、**唯一的写回点**、以及**阻塞在票 32**

票面第 4 条：拖拽的结果必须**通过算子**写回。这一版交付的是**缝**，不是写回本身：

* 请求的形状 = **（帧、骨、目标变换、插值）**（`EditRequest`）—— GUI 侧只做
  「鼠标 -> 射线 -> 纯函数 -> 请求」，**没有**任何「怎么落到键上」的判断；
* 缝是 `apply_edit_request()`，它做的事就是**一次**对算子核心的调用
  （`run_operator("set_bone_key", params)`，参数 = `--frame/--bone/--translate/--rotate/--interp`）；
* 可变 `Scene` 的出口只有一个：`TimelineSession::scene_for_write_back()`，调用点也只有一处
  （`GizmoSession::release()` 里的那一行）。`src/gui/**` 里任何别的地方拿到它改数据 = 缺陷。

**★ 阻塞 ★**：全仓 16 个注册算子里没有任何一个接受「骨骼姿态/变换」，也没有任何一个会往 `Motion`/`Scene`
里写编辑数据；更根本的是 ADR-0007 的后半（`invoke` / `InteractionContext`）只是**预留槽位**
（`src/operators/registry.h:37-38/55-56`：`execute` 只收字符串参数、没有一个算子实现 `invoke`）
⇒ **内存内的编辑无法经由算子 API 回写**。这件事已上报 tech lead，裁决 = 由**票 32**
（`.scratch/gui-motion-editing/issues/32-invoke-half-and-edit-operators.md`：`InteractionContext` +
`motion_set_key` / `motion_delete_key` + `invoke` 与 `execute` 共用同一份核心函数）拥有；
票 18 记成 Blocked by 32。**本票不假装第 4 条绿了。**

今天能证的两件（原始输出）：

```text
[OK] gizmo op 0 drag: bone #19 '頭' ... 写回[算子 set_bone_key found=0 status=unknown-operator wrote_edit=0]
[INFO] gizmo: 拖拽收尾 bone #19 '頭' transform_sha256=6956bf...；写回缝：算子 'set_bone_key' found=0
       status=unknown-operator wrote_edit=0（编辑数据摘要 282e364d… -> 282e364d…）
```

① **拒绝 = 什么都没做**：算子不在时 `status=unknown-operator`、点名那个算子、编辑数据的只读摘要
（`scene_edit_digest`，票 15 的唯一实现）**逐位不变**。
② **唯一的写回点**：`$MMDM_EDIT_BYPASS=direct-write` 让缝走那条被禁止的路 ⇒ 缝自己发现
「编辑数据变了、算子却一次都没跑」并**点名判红**：

```text
[FAIL] gizmo dump: 写回之后**编辑数据变了**（282e364d… -> 9222d650…），可是算子 'set_bone_key' 一次都没跑
       （注册表里没有它）⇒ 有人绕过了唯一的写回缝，直接改了 Motion/Scene。票面第 4 条禁止这件事。
rc=1
```

**还没证到的**（如实登记）：「写回成功 == 直接把同样的参数喂给那个算子得到的字节」这条**逐位对账**
需要算子存在；票 32 落地后由它点亮（缝里已经留好 `product_sha256` 这一列与「产品字节 -> 摘要 -> 重装」
的位置）。今天**没有**绿的证据，也不许有人把它读成绿的。

### 15.7 反证（注入 6 条 + 源码级 5 条，先红 -> 还原 + touch -> 绿）

注入（自动化用例里每条都有）：

| 注入 | 它破坏什么 | 实测 |
|---|---|---|
| `$MMDM_PICK_IGNORE_BOUNDS=1` | 判定里丢掉包围盒判据 | rc=1，点名「正确判定 = … via bounds，注入后的判定 = … via bone」 |
| `$MMDM_PICK_NEAREST_BONE=1` | 恒返回最近骨（未命中像素上） | rc=1，「正确判定 = 未命中，注入后的判定 = bone#201 '左足先EX'」 |
| `$MMDM_GIZMO_FLIP_AXIS=x` | 手柄轴取反 | rc=1，「实际用的是 axis=…（期望 …）」 |
| `$MMDM_GIZMO_IGNORE_CONSTRAINT=1` | 忽略约束模式 | rc=1，「请求 constraint=view，但实际用的是 constraint=axis」 |
| `$MMDM_GIZMO_WIDGET_CORRUPT=off-by-one-pixel` | 只有控件这一路偏一个像素 | rc=1，两路指纹并列 |
| `$MMDM_EDIT_BYPASS=direct-write` | 绕过唯一的写回缝 | rc=1 + 编辑数据摘要变了的事实 |

源码级（驱动脚本 `build/tmp/t16/proof.py`、`proof2.py`，原始日志 `proof-out.txt` / `proof-out2.txt`，
**都不进 git**）：

| 反证 | 改哪一行 | 红（实测失败用例数） | 还原后 |
|---|---|---|---|
| A 拾取忽略包围体 | `selection.cpp` 不再调 `ray_aabb_hit` | RED 2 条（`test_every_candidate_and_the_decision_match_an_independent_recomputation` + 注入用例） | 23/OK |
| B 拾取恒返回最近骨 | `selection.cpp` 直接把判定换成「最近骨」 | RED 1 条（**独立重算**那条） | 23/OK |
| C 手柄轴接错 | `gizmo.cpp` 的 `gizmo_handle_axis`：translate_x 接成 y 轴 | RED 2 条（`test_axis_handle_moves_along_its_axis_only` + 独立重算那条） | 23/OK |
| D 忽略约束模式 | `gizmo.cpp` 的 `effective = Axis` 写死 | RED 4 条（含 `test_constraint_mode_changes_the_result` 与两条无头==GUI 对账） | 23/OK |
| E GUI 绕过写回缝直接改数据 | `gizmo_session.cpp` 的 `release()` 直接往 Motion 里塞一个键 | RED 1 条（`test_write_back_is_a_single_operator_call_...`：摘要变了） | 23/OK |

**C 那一条的第一版是个教训**：把 `axis = -axis` 接上去，**变换一个字都没变** ——
轴取反时「最近点参数」也同时取反，而位移 = `axis * (u1 - u0)` 是**规范不变**的。
所以「轴搞反」必须做成**接错轴**（x 手柄接成 y 轴）才能被拖拽数学的用例抓住；
单靠取反只有自洽性检查（注入那一路）才看得见。

### 15.8 记账 / 范围外（没做成什么）

* **「鼠标抓住了哪个手柄」没有做屏幕空间的手柄命中测试**：手柄由 UI/脚本点名
  （`GizmoSession::set_drag_spec`），所以本票证到的是「手柄 -> 变换」这一段，
  不是「点到手柄」那一段。真窗口里拖拽同样没有接（`--gizmo-probe` 是**无头**的控件路径）。
* ~~**拾取用票 14 的默认相机**（`viewport_default_camera()`），**不**读动作里的相机轨：
  相机动作要第二次装载动作（票 15 的会话不保留相机轨），本票不做。
  后果：带相机动作时「拾取的位置」与视口里看到的位置可能不同 —— 这是登记的限制，不是「看不见的东西」。~~
  **【票 34 取代；2026-09-29 tech lead 批准的**就地更正**】** 这句现在是**假的**：从票 34 起拾取用的是
  **会话相机**（`gui/session_camera.h` 的唯一实现 —— 有相机轨就取该帧、没有才退回默认相机），
  与视口是**同一台**：`GizmoSession::camera_/view_forward_` 两个成员被**删掉**，改为按需算
  （`GizmoSession::camera_view()`），而 `TimelineSession` 现在把 `--motion` 的相机段留在**场景**里
  （`Scene::camera_keyframes`）—— 所以票 16 那句"票 15 的会话不保留相机轨"也不再成立。
  证据（逐位对账 `camera_dump --aspect`、视口 == 拾取、跟着帧走、三条源码级反证）见
  `.scratch/gui-motion-editing/issues/34-session-camera.md` 与本文件 §16（其中记账在 §16.6）。**这一条只改了这一个项目**，
  §15.8 其余条目与 §15 的其它小节一个字没动（"只许追加"的例外只对这一处、只对这次更正生效）。
* **选择状态只有一根骨**（`BoneSelection{model, bones}`，形状与票 32 的对齐，数组留给票 19/32）。
  多选、框选、点空白处取消选择都没做。
* **不进撤销栈**：撤销栈是票 17 的活；本票的写回今天是**被拒绝**的，所以没有「推一条记录」这回事。
* **没有像素判据**（与票 14/28 同一条纪律），也没有本票自己的截图（票面没要求「给眼睛」的那一张）。
* **`--gizmo-probe` 不画 3D**：它只跑控件那三个鼠标处理函数（offscreen 下没有 RHI，视口本来就画不出来 ——
  那是票 14 的账）。所以「拖完之后画面跟着动」这件事**本票不证**（要重求值 + 上传，属于票 18/19 的闭环）。
* `--profile` 默认 `none`（纯 FK/IK）：拾取与拖拽都用不到物理；给 `--profile stable` 也能跑，只是白花时间。

---

## 16. 会话相机（票 34）

**Status:** 已实施；落地记录、逐条验收的原始输出与三条源码级反证见
`.scratch/gui-motion-editing/issues/34-session-camera.md`。

一句话：**「此刻该用哪台相机」在本仓只有一处实现** —— `src/gui/session_camera.{h,cpp}`。
它把两件已经存在的东西合起来，自己一行采样、一行默认值都不写：

| 输入 | 取谁 |
|---|---|
| 有相机轨 | `eval/motion_sampler.h` 的 `sample_camera(轨道, 帧)`（票 04 的**唯一**一份采样实现） |
| 没有相机轨 | `viewport_default_camera(帧)`（票 14 的 VMD 相机键默认值，**唯一**一份） |

### 16.1 为什么这不是洁癖

票 16 的披露第 3 条（本文件 §15.8 第 2 条）登记过：拾取当时用 `viewport_default_camera()`、
**不消费动作里的相机轨** ⇒ 带相机动作时「你点的地方」不是「你看见的地方」。票 18（关键帧编辑闭环）与
票 19（GUI 里抓 IK）都要在视口里**指着看**去操作 —— 那不是精度问题，是**误导**。票 34 把两半接到
同一台会话相机上：视口「画的那台」与拾取「算射线那台」是同一个函数在同一个帧上算出的同一个值。

### 16.2 「会话持有当前相机」怎么落地（**按需算，不许存两份**）

* **相机轨属场景**：`Scene::camera_keyframes`（`core/scene.h:585`）。`TimelineSession::open()` 把
  `--motion` 的**相机段**搬进它，来源名记在 `camera_source_`（`"motion(<路径>)"`；空 = 这份动作里
  一个相机键都没有）。另一条**也**叫 `camera_keyframes` 的轨是 `Motion::camera_keyframes`
  （`core/scene.h:419`，模型动作那一份）—— 两条都要看清楚：MMD 的用法约定是**相机动作与模型动作是
  两个文件**（ADR-0004 的补记），所以本会话的相机轨只能取**场景级**那一份。
* **不存第二份**：`TimelineSession` 里没有 `camera_` 成员，`GizmoSession` 里也没有，帧缓存条目
  （`TimelineSession::CacheEntry`）里**更没有相机字段**。三个消费者都是
  `session_camera_at(轨道, 帧)` 现算一份（值语义）：
  `TimelineSession::camera_at(frame)` / `build_viewport_scene()` / `GizmoSession::camera_view()`。
* **也不缓存**：相机轨只有几个键，`sample_camera()` 是一次区间查找 —— 没有可坏的东西。于是票 15 的
  「缓存只能是加速器」对会话相机**在结构上**成立，而且有一条会走的路：
  `$MMDM_TIMELINE_CACHE_CORRUPT=off-by-one`（帧**数据**被换成前一帧）时会话相机**仍然**属于被请求的
  那一帧（`tests/test_34_session_camera.py::NoSecondCameraCopyTest`）。
* **跟着帧走**：`go_to()` 里相机与帧号走同一条路 —— 擦到第 5 帧与第 9 帧的相机**不同**，且各自
  == `camera_dump` 在那一帧的输出；顺序播放与直接跳转在同一帧上逐位相同。

### 16.3 命令（三条出口 + 一个独立生产者）

```text
> build\mmdm_gui.exe --timeline-dump out.json --model <pmx> --motion <带相机键的 vmd> \
      --timeline-scrub 0,5,15,22,30 --camera-aspect 1.6
> build\mmdm_gui.exe --viewport-dump vp.json --model <pmx> --motion <同一个 vmd> --frame 15 --viewport-size 1280x800
> build\mmdm_gui.exe --gizmo-dump pick.json --model <pmx> --motion <同一个 vmd> --frame 15 \
      --viewport-size 1280x800 --gizmo-op pick:640,400
> build\mmdm.exe camera_dump --motion <同一个 vmd> --start 0 --end 30 --aspect 1.6 --output ref.jsonl
```

* `--camera-aspect <w/h>`（**新**，只属于时间轴模式）：会话相机**矩阵**用的 aspect（默认 `1.6f` =
  1280/800，与票 14 的视口默认尺寸同一个数）。语义参数（`CameraParameters`）与它无关 —— 那是票 04
  的硬边界（`--camera-aspect 0` ⇒ rc=2 点名，不静默夹取）。
* 三条出口的 JSON 里都有 `camera_source` / `camera_from_track` / 相机矩阵 / `camera_matrix_sha256`。
* **视野角的单位是「度」**（票 34 的 tech lead 裁决②）：
  * `camera_dump`（既有 CLI 出口，票 04 的 schema，被 `tests/test_04c_camera.py` 消费）的字段名是 `fov`；
  * GUI 的 `--gizmo-dump`（票 16 的既有 schema）里叫 `fov_degrees`；
  * **两者是同一个量**（同一个 `CameraParameters::fov_degrees`，直接来自 VMD 键的整数度），
    单位都是**度**，不是弧度。
  名字不统一是**有意保留**的：改既有 CLI schema 的字段名是"用消费者的稳定性换审美"，
  而 `fov_degrees` 本来就更能说明单位。⇒ **不改名**（`camera_dump` 的 `fov` 与 test_16 的读取一个字没动），
  测试按字段名各读各的（`tests/test_34_session_camera.py` 的 `camera_fov()` 一行）。
* `camera_matrix_sha256` = `view` 的 16 个 float32 + `projection` 的 16 个 float32（内存字节序）的 sha256。
  「视口与拾取用的是同一台相机」这句话的字据就是它 —— 测试用 Python 从 dump 出来的矩阵**独立重算**一次。

### 16.4 测试钉什么（`tests/test_34_session_camera.py`，22 个用例）

| 用例类 | 钉什么 |
|---|---|
| `SessionCameraMatchesCameraDump` | 时间轴那半的 view/projection 与 `camera_dump --aspect` **逐位相同**（按 `struct.pack("<f")` 比字节）；矩阵指纹 == 它自己印出来的那两个矩阵的 sha256 |
| `RealMmdProductSessionCameraTest` | 同一件事在**真实 MMD 产物** `.dsh/ground/collect2/cam-authored.vmd` 上（5 个键、文件里乱序 0,15,7,26,30）—— 现场整体不在 ⇒ skip（带全部候选），现场在而这份文件缺 ⇒ **红** |
| `CameraAspectTest` | 换 aspect 只改矩阵、不改语义参数；`--camera-aspect 0` ⇒ rc=2 点名 |
| `DefaultCameraFallbackTest` | 无相机轨 ⇒ `source == "vmd-key-defaults"`、语义参数逐位等于**独立写出的**票 14 默认值、日志里点名「一个相机键都没有」、且相机不跟着帧走（默认相机只跟 `frame` 字段） |
| `ViewportEqualsPickingTest` | 视口 == 拾取（语义 + 两个矩阵 + 指纹）；两半都 == `camera_dump`；**拾取不许退回默认相机**（承重的那一条） |
| `ViewportEqualsPickingWithoutTrackTest` | 没有相机轨时两半也一致（同一份默认相机） |
| `CameraFollowsTheFrameTest` | 第 5 帧 != 第 9 帧且各自 == `camera_dump`；播放与擦洗在同一帧上逐位相同 |
| `NoSecondCameraCopyTest` | 关缓存逐位相同（且真有缓存命中）；`off-by-one` 注入让帧数据变成前一帧时会话相机仍然是对的；同一帧问两次（第二次走缓存）相机相同 |
| `ShellContractTest` | 票 13 的冒烟契约（`key widgets=13/13`、`menus=File,Edit,View,Help`）没被本票弄红 |

**一个必须说的读法坑（实测）**：矩阵里的 **-0.0** 会被 `json::number` 印成 `-0`，而 Python 的
`json` 把 `-0` 解析成 **int 0**（**符号没了**）。可是 float32 的 -0.0 与 +0.0 是**两个位模式**
（`0x80000000` vs `0x00000000`），「逐位相同」必须带上符号 —— 所以测试里所有读 JSON 的地方都走
`load_json_text()`（`json.loads(text, parse_int=float)`）。实测：`camera-only.vmd` 第 0 帧的
`view[3]` 就是 -0.0，用默认解析时指纹重算给 `10813a69…` 而实现给 `2bcdd32b…`（差的正是这一个符号位）。

### 16.5 反证（源码级，先红 -> 还原 + touch -> 重新构建 -> 绿）

三条都**真的改掉了被测的那个数**（照 `docs/agents/test-disciplines.md` 最后一条：先问一句"这个改动
真的会让被测的那个数变吗"）：① 拾取改用默认相机；② 视口改用默认相机（= 与拾取两台相机）；
③ 会话相机永远用第 0 帧。失败用例名与三次原始输出见票面 §反证。附带一条：把视口改成"不消费相机轨"时，
**票 14 既有的** `test_camera_matrices_match_the_camera_dump_export_path` 也当场红
（`[1,0,0,0,0,1,0,-10,…] != [1,0,0,0,0,0.995004177,…]`）—— 那半的守卫不是本条新加的。

### 16.6 记账 / 范围外（没做成什么）

* **§15.8 第 2 条那句「拾取用票 14 的默认相机」已经就地更正**（旧句用 `~~…~~` 划掉 + 「票 34 取代」的注明）。
  这是本文件"只许追加"的**唯一一次例外**，**2026-09-29 由 tech lead 明确授权**（理由：把一句**已知为假**的
  话留在原文里，比改掉它糟得多），并且只动了**那一个项目**；票面里记成"经批准的就地更正"（不许静默）。
* **时间轴会话只有一个动作槽（`--motion`）—— 范围声明，多槽装载属票 20**（tech lead 裁决③）：
  VMD 本来就把相机段与动作放在**同一个文件**里，所以这个缺口只在"相机单独放在**另一个** VMD"时才出现
  （视口那半有 `--camera <vmd>`，会话这半没有）。本票**不**加参数：把"模型动作"与"另一个文件的相机"
  合起来用属于**票 20（工程文件）**的范畴 —— 工程文件要能表达算子所需的全部状态（ADR-0007）。
  真要补的时候注意：三条出口的 `camera_source` 是**同一个字段**，必须一起改。
* **GUI 里擦洗不会跟着换相机**：`Viewport` 渲染的是装配好的 `ViewportScene::matrices`（上传一次），
  时间轴擦洗不重建场景 —— 那是票 18/19 的闭环（重求值 + 重新上传）。本票证到的是"会话相机**能**跟着
  帧走"（`--timeline-dump` 逐帧），不是"GUI 画面跟着换相机"。
* **★ 有名字的缺口：`scene_edit_digest()` 不覆盖 `Scene::camera_keyframes`**（它覆盖的是
  `ModelInstance::motion` 那一份相机轨，见 `timeline.cpp` 的 `digest_motion`）。本票把**场景**那一份
  填上了，但**没有**动摘要的覆盖面：动它会让票 15 记录里的摘要数值全部过期。
  **今天没有任何东西通过会话写相机轨 ⇒ 没有验收依赖它**；**第一个加相机编辑的人必须把它补上**
  （补法：把 `Scene::camera_keyframes` 也纳入 `scene_edit_digest()`，并重记票 15 那几个数值）。
  这是**被点名的缺口**，不是"已被证明安全"。
* 相机采样的两条已知限制照票 04 记账（欧拉合成次序 `Rx*Ry*Rz` 没有 MMD 渲染判据、插值曲线取右端点），
  本票一个字节都没改它们 —— `sample_camera()` 是**被调用**的那一个。


---

## 17. 写回接上算子：两条入口、逐位对账、以及编辑之后的会话（票 33）

**Status:** 已实施 —— 票 16 的**第 4 条**（拖拽结果通过算子写回）从「阻塞于票 32」变成**成绿**。
落地记录、逐条验收的原始输出、四条源码级反证见
`.scratch/gui-motion-editing/issues/33-finish-t16-write-back.md` 的 `## Comments`。

> ★ **两条通则（本票踩出来的，写给下一个人）** ★
>
> ① **守卫会随着系统演化而变空洞**：票 16 的不变量是「编辑数据变了 ⇒ 注册表里必须有 `motion_set_key`」——
>    在票 32 之前那是**唯一能判的东西**；算子一存在，`$MMDM_EDIT_BYPASS=direct-write` 就**溜过去了**
>    （rc=0，而数据已经被直接改掉）。判据必须是「**算子成功跑过**」（这一次真的被调用），不是「名字在不在」。
>    ⇒ 「这条守卫**现在**还能不能失败」要**定期重问**（票 33 重问了一次，它差一点就是空的）。
> ② **「清了缓存」不等于「状态回退了」**：只清帧缓存、不把物理世界打回「还没建起来」时，
>    `seek_world` 会因为「世界已经停在这一帧」而**一次 evaluate 都不做** ⇒ 求值器交回**编辑前**那份结果，
>    姿态指纹与世界矩阵**一个字节都没变**（`pose_changed=false`）—— 「编辑真的可见」变成**假绿**。
>    ★ **假绿比红更危险，因为它看起来一切正常** ★。细节、修法与实测代价见 §17.3。

### 17.1 一句话：缝的**形状**没变，它指向的东西变了

票 16 的缝（`src/gui/edit_seam.{h,cpp}`）过去调的是 `run_operator("set_bone_key", …)` —— 那个算子
**不存在**（票 16 的票面与 §15.6 都写着「阻塞、不许读成绿」）。票 33 把它换成票 32 的**交互入口**：

| 项 | 票 16（阻塞） | 票 33（成绿） |
|---|---|---|
| 入口 | `run_operator(名字, 参数)`（execute：只认字符串） | `run_operator_invoke(名字, 参数, ctx)`（ctx 里 **借用**会话那一份 `Scene`，不拷贝） |
| 算子名 | `set_bone_key`（不存在） | `motion_set_key` / `motion_delete_key`（票 32 交付） |
| 参数表 | `frame/bone/translate/rotate/interp[/model/motion/output]` | `bone/frame/translation/rotation` —— **没有** `model/motion/output`（invoke 会点名拒绝它们），也**没有** interp |
| 插值曲线 | 请求里带一个 `InterpolationCurve` | **字段被删掉**：曲线是「新插的键」的**算子规则**（票 35 的 `inserted_key_curves` 唯一实现），GUI 侧不再有这个概念 |
| 产物字节 | 无（算子不存在） | 宿主自己编码：`eval/vmd_draft.h` 的唯一草稿 + `io::write_vmd_bytes` |
| 编辑之后 | —— | 会话**重算**派生的 max_frame / 时间轴末帧，并让帧缓存与世界作废（§17.3） |

⇒ **§15.6 里「★ 阻塞 ★」那一段由本节取代**（那份记录保留原样，因为它如实记的是票 16 当时的状态）。

`has_translation / has_rotation` 两格是**这一次拖拽的事实**（拉平移手柄只写平移、拉旋转手柄只写旋转），
不是「怎么落到键上」的判断：曲线、`file_record`、扁平记录序一律由算子按票 25/32 的规则定，
`src/gui/**` 里一个判断都没有。

### 17.2 产品字节从哪来（invoke 不写文件）

票 32 的 invoke 入口**不读文件、不写文件**（会话自带数据，产物由宿主保存）。所以宿主这一侧要把编辑后的
动作编码成字节，用的还是**同一份**实现：

```cpp
const VmdDraft draft = draft_from_motion(scene.models[0], camera_motion, UnkeyedPlacement::Anchored);
io::write_vmd_bytes(draft.to_vmd_file(), bytes, &write_error, &write_warnings);   // 写字节只有一份
```

相机段来自**场景级**的相机轨（`Scene::camera_keyframes`）；`UnkeyedPlacement::Anchored` 与 CLI 的
execute 用的是**同一个枚举值**。因此「GUI 写回 == CLI 产物」这条判据可以**无头**地被比：把两个
sha256 都打出来，**由测试自己比**（`tests/test_33_write_back.py` —— 期望值是盘上那份产物的
hashlib 结果，不是实现印的 `same=…`）。

### 17.3 编辑之后的会话：重算派生量 + 让缓存与世界作废

`max_frame` 是**派生量**（VMD 里没有这个字段）。票 32 的核心**故意不重算**它（重算 = 改场景时间轴，
是第二件事），只打一条 `motion_edit.stale_max_frame` 的点名 WARN。**重算是会话的事**：

* `TimelineSession::refresh_after_edit()`（票 33 新增）：真实末帧 = 模型动作全部关键帧（骨/形态/IK）
  **与场景相机轨**帧号的最大值；写回 `Motion::max_frame` 与 `Scene::timeline.end`；**不存第二份真值**
  （`meta().end_frame` 仍是「装载时读到多少」那个记录 —— dump 把 `end` 与 `max_frame/timeline_end`
  两个都打出来，编辑之后它们**不同**，这条也在用例里）。
  自检用 `eval/motion_edit.h` 的 `stale_max_frame_warning`（「真实末帧」这条规则的**另一份**实现）：
  重算之后它必须闭嘴（还在说话 ⇒ 判红）。
* **帧缓存失效**（`cache_` / `frames_` 清掉）：缓存里那份是**编辑前**求值出来的数据。
* ★ **世界也要打回「还没建起来」**（`world_frame_ = -1`）★：动画变了，「第 N 帧的世界」就必须
  **从起始帧连续跑到 N** 重新得到（ADR-0009 的本义）。为什么不能只重算目标那一帧 ——
  `seek_world` 在「世界已经停在这一帧」时会**一次 evaluate 都不做**（那是擦洗的正当加速），
  而编辑之后求值器里那份结果是**编辑前**的。**实测踩过这个坑**：只清缓存不动世界时，
  「编辑可见」那一行的世界矩阵与姿态指纹**一个字节都没变**（pose_changed=false）——
  于是「编辑真的可见」会变成假绿。代价是这一帧要重跑 start..target（无头测试里几百次求值；
  真 GUI 里一次编辑本来也要重放）。

★ **代价实测**（真资产 `.dsh/tda/miku.pmx` + `（已移除的本机第三方见证现场）`，帧 （数字按政策移除）；
  每条 3 次取中位数、各留一次热身；脚本 `build/tmp/t33/cost.py`（不进 git）；
  求值次数取自会话自己的 `evaluations=` 计数器 —— 它就是"这一跑求值了几次"的字据）★

```text
A  只求值到末帧（不编辑）             墙钟中位 560.6 ms   evaluations=（帧数按政策移除）
B  在末帧上写一个键（编辑 + 重放）     墙钟中位 1160.6 ms  evaluations=（数字按政策移除）
   ⇒ 重放代价 = B - A = **600.1 ms**（= 再一次整段求值；默认档 profile=none，纯 FK/IK）

A' 同 A，但 --profile stable（物理，substeps=2）   975.4 ms   evaluations=（帧数按政策移除）
B' 同 B，但 --profile stable                      2126.7 ms  evaluations=1038
   ⇒ 重放代价 = **1151.3 ms**（物理档要重放整段物理，比默认档贵一倍）
```

**这是 ADR-0009 的价钱**（「任意帧 == 从起始帧连续跑到该帧」）：编辑改了动画，"第 N 帧的世界"就必须
**从起始帧重新连续跑到 N**（末帧上就是整段次数求值，两个数都按政策移除）。嫌慢要改的是**决策** —— 换一条语义（例如"编辑时
只重算当前帧"，那与票 15 锁定的边界冲突），**不是**悄悄跳过重跑：跳过重跑会立刻变成上面那条**假绿**。

### 17.4 命令

```bat
rem 数据路径（无头）：一次写回。setkey/delkey 的参数与 CLI 的 motion_set_key / motion_delete_key 逐字同源
build\mmdm_gui.exe --gizmo-dump build\wb.json --model <pmx> --motion <vmd> --frame 518 ^
    --gizmo-op setkey:センター:518:1.5,-2.25,3.125:0.1825741858,0.3651483717,0.5477225575,0.7302967433

rem 删键（末帧的两条骨键）+ 擦洗到新的末帧
build\mmdm_gui.exe --gizmo-dump build\range.json --model <pmx> --motion <vmd> --frame 518 ^
    --gizmo-op delkey:センター:518 --gizmo-op delkey:右足ＩＫ:518 --gizmo-op scrub:515

rem CLI 那条路（逐位对账的另一半：文件进 / 文件出）
build\mmdm.exe motion_set_key --model <pmx> --motion <vmd> --output out.vmd ^
    --bone センター --frame 518 --translation 1.5,-2.25,3.125 ^
    --rotation 0.1825741858,0.3651483717,0.5477225575,0.7302967433
```

`--gizmo-probe` 只跑鼠标 op（`pick/select/drag`）：数据路径的三种 op（`scrub/setkey/delkey`）
没有「控件那一路」，给了会**点名拒绝**（rc=2）—— 不许"顺手帮它跑一下"再拿一个缺了半边的东西当证据。

### 17.5 编辑真的可见 + 范围真的变小（原始输出）

```text
> build\mmdm_gui.exe --gizmo-dump build\tmp\t33\e1.json --model <miku.pmx> --motion <那份第三方动作见证> --frame （数字按政策移除） ^
>     --gizmo-op setkey:センター:518:1.5,-2.25,3.125:0.1825741858,0.3651483717,0.5477225575,0.7302967433
rc=0
[INFO] gizmo: 编辑可见 frame=518 bone #2 'センター'
       world=(1,0,0,1.00262797,0,1,0,7.6500001,0,0,1,-5.51296759,0,0,0,1)
          -> (0.133333325,-0.666666687,0.73333329,1.5,0.933333337,0.333333313,0.133333355,5.75,-0.333333313,0.666666627,0.666666687,3.125,0,0,0,1)
       pose_sha256=cac0ad90abcde6cec7400d74c21cfe568212844685b108205d522f757c39208a
                 -> 5f16cf85884143381958aa40a79eb85d80e257fa05771e7e72ce6cab9e67fd81 pose_changed=true
[INFO] gizmo: 写键 bone #2 'センター' frame=518；写回缝：算子 'motion_set_key' found=1 status=ok wrote_edit=1
       产物 （数字按政策移除）字节 sha256=（数字按政策移除）
[OK] motion_set_key (interactive entry)

# CLI 那条路的同一行（独立对照：世界矩阵逐字相同）
[INFO] motion_edit.eval: frame=518 bone='センター' idx=2 kind=changed
       anim_rotate=(0,0,0,1) -> (0.182574183,0.365148365,0.547722578,0.730296731)
       anim_translate=(1.00262797,-0.349999994,-5.51296759) -> (1.5,-2.25,3.125)
       world=(1,0,0,1.00262797,0,1,0,7.6500001,0,0,1,-5.51296759,0,0,0,1)
          -> (0.133333325,-0.666666687,0.73333329,1.5,0.933333337,0.333333313,0.133333355,5.75,-0.333333313,0.666666627,0.666666687,3.125,0,0,0,1)
       pose_changed=true

# 两侧产品字节（GUI 印的 sha256 == CLI 产物文件的 sha256；测试自己比）
GUI product_sha256 : （数字按政策移除）
CLI 文件 sha256    : （数字按政策移除 —— 与 GUI 印的是**同一个值**）
源文件 sha256      : （数字按政策移除）（两边都不等于源 ⇒ 不是「都没改」骗过去的）
```

（历史触发点；见证已按政策移除，数字不可再生、不再作为判据。这一段的输入是**那份第三方动作见证**，
它自己的字节数与摘要按政策移除；保留的**结论**是「GUI 印的 product_sha256 == CLI 产物文件的那一个，
且两边都不等于源」—— 用例判的就是这条关系，不是那串数字。）

两份世界矩阵文本与 CLI 的 `motion_edit.eval` 行**逐字相同**（同一个求值器、同一帧）—— 用例
`test_the_before_after_world_matrices_equal_the_cli_eval_line` 比的就是这两串字。

删掉末帧（518）上的两条**骨**键之后，末帧落到**形态段**的 515 上（三处独立来源一致）：

```text
op 1 delete_key range 518 -> 515 end 518 -> 515 pose f18e880fa881effe…
op 2 scrub      range 515 -> 515 end 515 -> 515 pose f18e880fa881effe…
run max_frame 515 timeline_end 515        # 活的（重算过的）两个值
end(loaded)   518                         # 装载时那个记录：两者刻意分开
[INFO] motion_edit.stale_max_frame: … the motion's keys now end at frame 515 but Motion::max_frame is
       still 518. max_frame is DERIVED (VMD has no such field: it is the max over the keyframes) …
（重算之后这一条必须闭嘴 —— 还在说话就是会话重算没做对）
build\mmdm.exe inspect --model <pmx> --motion cli-del2.vmd --format json   ->   "max_frame": 515
```

「擦洗到新的末帧仍然逐位正确」的判据：**编辑过的会话**（内存）与新起的、装载**写出来的文件**的会话
在同一帧上逐位相同（用例 `test_scrubbing_to_the_new_last_frame_matches_the_file_round_trip`），
并且先确认这一帧在"编辑前"与"编辑后"**确实不同**（否则这条判据是空转的）。

### 17.6 反证（源码级四条 + 注入一条）

| 反证 | 改哪一行 | 红在哪 |
|---|---|---|
| A 缝直接改会话数据（绕开 invoke） | `edit_seam.cpp` 不调 `run_operator_invoke`，直接 `bypass_direct_write` | 逐位对账那条（产物 sha256 不同 + 算子的 `interactive entry` 字据没了） |
| B 产物从**另一份**数据取 | `edit_seam.cpp` 在编辑前拷一份 `Scene shadow`，产物从那上面编 | 逐位对账那条（产物 == 源文件字节，sha256 与 CLI 产物不同） |
| C 编辑后不重算 max_frame / 时间轴末帧 | `timeline.cpp` 的 `refresh_after_edit` 不写回派生量 | 范围那条（`timeline_end_after` 留在 518）+ 自检点名（`stale_max_frame_after` 非空 ⇒ rc=1） |
| D 编辑后不重跑求值（不动世界） | `timeline.cpp` 把 `world_frame_ = -1` 注掉 | 可见性那条（`pose_changed=false`、前后世界矩阵相同） |
| 注入 `$MMDM_EDIT_BYPASS=direct-write` | 运行时 | rc=1 + 点名；★ 判据必须是**算子成功跑过**，不能是「注册表里有这个名字」★ |

**那条踩过的坑（值得单独写）**：票 33 把不变量从「编辑数据变了 ⇒ 注册表里必须有那个算子」升级成
「⇒ **算子必须成功跑过**」。原因是算子现在**存在**了：`$MMDM_EDIT_BYPASS` 那条注入一度因为
「算子确实在注册表里」而**溜过去**（rc=0，数据被直接改了）—— 名字在不在再也兜不住「有人绕开算子改数据」。

源码级反证的原始日志（先红 -> 还原 + touch -> 重建 -> 绿）在 `build/tmp/t33/proof-out.txt`（**不进 git**）。

### 17.7 记账 / 范围外（没做成什么）

* **真窗口里拖、画面跟着动**不在本票（数据路径 vs 票 18 的闭环）：本票证的是"内存里编辑 + 产物字节
  逐位对账 + 会话重算"，控件那一侧仍然只喂像素。
* **不进撤销栈**：`InteractionContext::journal` 那一格本票仍然传 `nullptr`（策略属票 17）。
* **多实例**：`ctx.active_model = 0`（单实例的会话形状；多实例是票 20）。
* **no-op 编辑没有产物**：算子报 `unchanged` 时数据一个字节没动，本缝**不**编码产物
  （`product_sha256` 为空、`range_recomputed=false`）—— 用例 `test_a_no_op_edit_reports_exactly_that`
  钉着这件事，免得「空产物」被读成「产物相同」。
* **拒绝的两种来源分开记**：`problem` 只在「参数/名字」那三种拒绝里由票 32 的入口填；算子的**判定**
  失败（没有键可删 / 未知骨 / 越界帧 / 载体不可复现 / 退化四元数）只写在日志里，本缝把
  `[FAIL] ` 那一行取出来当 `problem`（不然 rc 红了却没有点名 —— 实测踩过）。
---

## 18. 关键帧 FK 编辑闭环：像素 -> 手柄 -> 拖拽 -> 写键 -> 同一帧重求值 -> 重传（票 18）

**Status:** 已实施 —— 票 16 登记的两条缺口里的第 1 条（**真窗口里拖、画面跟着动**）落地；
票面第 4 条「某帧摆姿势 -> 打键 -> 重求值看见 -> 删键 -> 看见恢复」成绿。落地记录与逐条验收的原始输出见
`.scratch/gui-motion-editing/issues/18-keyframing-fk-editing-loop.md` 的 `## Comments`。

**本票没有做的事（先说清楚）**：票面第 3 条里「打键可撤销」是**票 17**（撤销栈）；「Blender/mmd_tools
端到端重放」是**票 10/26** 那条烘焙管线。本票一律不碰，也不把它们的缺口记成已做。

### 18.1 一句话：闭环 = 一条**字节的链**，每一环都能独立证

```
像素 --(屏幕空间命中)--> 哪一根手柄 --(拖拽数学, 票 16)--> GizmoTransform
     --(写回缝 + 算子 invoke, 票 32/33)--> 动作数据变了
     --(刷新派生量 + 让帧缓存/世界作废, 票 33)--> **同一帧重新求值**
     --(与 --viewport-dump 同一份装配)--> 要上传的那批字节 --(控件 set_scene 标脏)--> 真的重传了
```

本票新钉的其中三环：

| 环 | 唯一的实现 | 它的"会失败的路径" |
|---|---|---|
| 像素 -> 手柄 | `gizmo_hit_handle()`（`src/gui/gizmo.h`，纯函数，无头可调） | 容差不生效（恒取最近）⇒ 未命中像素被判成命中 |
| 要上传的字节 | `Viewport::set_scene` 里 `resources_dirty_ = true` -> `render()` 重建缓冲 | 换了场景不标脏 ⇒ 画的还是旧几何（控件自己会点名） |
| 编辑之后那一帧 | `TimelineSession::refresh_after_edit` + `go_to`（票 33） | 不作废帧缓存/世界 ⇒ 上传的还是编辑前那一批 |

**引用原始输出的规矩**：下面每一块都是本机跑出来的原文，只做两件事——超长行按可读性**折行**（续行有缩进）、删节处写 `...`；命令、数字、点名一个字都没改。每一块都能照票面 Comments 里的命令自己重跑（原始日志在 `build/logs/t18-*.txt`，构建产物、不进 git）。

### 18.2 屏幕空间的手柄命中（票 16 的缺口第 1 条）

**几何定义**（唯一实现在 `src/gui/gizmo.cpp`，文档写在 `gizmo.h` 的 `GizmoHitRequest` 上）：

* 枢轴 = 选中骨的**世界**位置（与拖拽的枢轴同一份：`world_translation(pose.world)`）；
* 轴手柄 = 屏幕上从 `P_screen` 到 `project(P + axis * L)` 的**线段**，
  `L = handle_pixels * world_per_pixel`，`world_per_pixel = 2*z_cam/(p11*height)`（透视）
  或 `2/(p11*height)`（正交）；
  ★ **不是**"把投影后的方向归一化成一根固定长度的箭头" ★ —— 轴越接近视线方向，线段越短
  （实测：帧 0 的 `センター`，`translate_x`/`translate_y` 各 90 像素，`translate_z` 只有 **3.77 像素**）；
  归一化的写法会让"点的是哪一根"变成两义（Z 轴与 Y 轴完全重合）。
* 旋转外圈（`rotate_view`）= 屏幕上半径为 `handle_pixels` 的**圆环**，中心是枢轴；
* 判定：距离最小者胜出；最小距离 > `tolerance_pixels`（默认 8）⇒ **未命中**；
  平手按手柄的固定顺序先到先得（`gizmo_handle_handles()` 的顺序 = 判定顺序，测试也按它重算）。
* 
**平面手柄（`translate_xy/yz/zx`）没有屏幕空间命中判据** —— 但它们**也没有被暴露给任何用户**（票 18 逐条查过）：

* `key_widgets()`（票 13 的控件树，13 个键位控件）里**没有**任何手柄控件，`shell.cpp` 里没有一行画手柄的代码；视口只画模型（真窗口截图里一根箭头都没有）；
* 鼠标那条路（`grab:` / 控件收到鼠标事件 -> `gizmo_hit_handle`）的候选集**只有**轴手柄（translate_x/y/z、rotate_x/y/z）与 rotate 模式的 `rotate_view` ⇒ 用户**指不到**平面手柄；
* 平面手柄只通过"**点名**"可达：`set_drag_spec()`（票 16 的 UI/脚本路径）<- `--gizmo-op "drag:translate_xy:..."`（脚本/无头路径，测试在跑）。

⇒ 现在**不需要**命中判据（不为"看起来完整"写一条没人能触发的判据）。**规则**（也写在 `gizmo.h` 的几何注释上）：**谁把平面手柄暴露到画面上（画出来 / 让用户点到），谁就要带上屏幕空间命中判据**。这条登记在 §18.8 第 1 条。

**独立重算**（`tests/test_18_keyframing_loop.py` 的 `HandleHitTest`）：测试只从 dump 里拿
view/projection 矩阵、视口像素与骨的世界位置，自己投影、自己算线段与距离、自己按同一条规则判定，
再逐条比对实现报出来的 `screen_a/screen_b`（容差 0.05 像素）、`distance`、`handle`、`hit`。
命中与未命中都覆盖：线段中点（命中）、枢轴斜 45 度（未命中）、(100,100)（未命中）、外圈 45 度（命中 `rotate_view`）。

原始输出（帧 0、TDA ミク、默认会话相机；`--gizmo-dump --gizmo-op select:2 --gizmo-op hit:translate:640,300`）：

```
[OK] gizmo op 1 hit: mode=translate 像素(640, 300) -> 未命中（最近 translate_y 距 76.3475647 像素 / 容差 8）；候选 3 根

# 同一个 op 在 --gizmo-dump 的 JSON 里（期望值的第二个来源；测试是从这里+矩阵自己重算的）：
#   pivot=[0,8,0]  pivot_screen=[640,466.347565]  handle_pixels=90  tolerance_pixels=8
#   translate_x a=[640,466.347565] b=[730,466.347565] d=166.347565
#   translate_y a=[640,466.347565] b=[640,376.347565] d=76.3475647   <- 最近的一根
#   translate_z a=[640,466.347565] b=[640,462.575012] d=162.575012   <- 屏幕长度 3.77 像素（透视缩短）
```

### 18.3 上传账本：**真的重传了**不是嘴上说的

控件的"上传"是**一次事件**，不是每帧都发生。票 18 让 `Viewport` 记一本**账**（`Viewport::uploads()`）：

* 每次 `build_resources()` 真的建了顶点/索引缓冲，就把**那一刻**那批字节的指纹（票 14 的形状：
  顶点字节 + 索引字节的 sha256）记一条 —— 与 `--viewport-dump` 的 `scene_fingerprint` 同一份实现；
* 条目里同时记 **缓冲区实际大小 vs 向量大小**（缓冲区建成了、但字节没进去 ⇒ 红）；
* 画的时候如果"要画的字节指纹 != 最后一次上传的指纹"，控件自己点名：
  `有人换了场景却没让资源重传（set_scene() 才是那条路）。这一次画出来的是**旧几何**`
  —— §18.7 的反证 (a2) 就是靠这条红的。

### 18.4 逐位对账：GUI 上传的那批字节 == 独立生产者的同一帧

判据（票 18 验收 1）：**编辑之后上传给渲染的那批字节，必须等于把这次编辑的数字交给 CLI 做出来的
产物、再拿另一条数据路径重新装载/求值/蒙皮之后的那一批**。

原始输出（帧 （数字按政策移除） + 那份第三方动作见证，rotate 手柄沿 x 拖 （数字按政策移除） 像素）：

```
[OK] gizmo op 1 grab: bone #2 'センター' 抓住 rotate_x（距 0.157470703 像素）
     transform_sha256=f58ec167a95016a2347c700773ac583a9e2f91a58b12bab9a117504e2286cf68
     写回[算子 motion_set_key status=ok wrote_edit=1]
     上传 bb81cda64a33cbab907602933c4209f2120516880b853c6c067bdd3de3cd6f5c
       -> 8e0c61aad171beea8192e65f29e79402889693a58a371c296777767b42945261 变了=true 可见=true
[INFO] gizmo: 编辑可见 frame=518 bone #2 センター
     world=(1,0,0,1.00262797,0,1,0,7.6500001,0,0,1,-5.51296759,0,0,0,1)
       -> (1,0,0,1.00262797,0,0.998419166,0.0562064163,7.6500001,0,-0.0562064163,0.998419166,-5.51296759,0,0,0,1)
     pose_changed=true；范围 max_frame 518 -> 518（帧缓存失效 1 条）
```

独立生产者（CLI 的参数就是 dump 里 `edit_request.transform.rotate` 那四个数，
**由测试自己**从 JSON 里取出来拼的命令行）：

```
> mmdm.exe motion_set_key --model .dsh/tda/miku.pmx --motion （已移除的本机第三方见证现场） \
      --output build/tmp/rot518-cli.vmd --bone センター --frame 518 \
      --rotation -0.0281143226,0,0,0.999604702
[OK] motion_set_key: bone='センター' frame=518 kind=changed bone_keys=（数量按政策移除） morph_keys=（数量按政策移除）
> mmdm_gui.exe --viewport-dump ... --model .dsh/tda/miku.pmx --motion build/tmp/rot518-cli.vmd --frame 518
instances[0].vertex_bytes_sha256 = 1e1fbc59161574c499186580f3ee75f3f3465d7410f9e5bd266197fd777a2345
```

**口径（重要）**：会话那条路的装配是**1 个实例**（只有一个模型），`--viewport-dump` 是**2 个实例**
（票 14 的 `1:t=12,0,0`）。所以逐位对账比的是 **`instances[0]` 的顶点字节 sha256** 与
**`upload_after.instance0_vertex_sha256`**（聚合指纹 `scene_fingerprint` 不同，因为实例数不同 ——
这条口径是**登记的**，不是"跑通了就算"）。相机矩阵 sha256 也必须相同（同一台会话相机，票 34）。

### 18.5 真窗口：按下 -> 拖动 -> 释放 -> 画面跟着动（手工验收）

RHI 只有**真窗口**能建（票 14 的纪律：`--viewport-render` 在 offscreen 下必须响亮失败）。
票 18 加了同款的一条路：

```bat
set PATH=<Qt>\bin;%PATH%
set QT_QPA_PLATFORM=windows
build\mmdm_gui.exe --gizmo-window --model .dsh\tda\miku.pmx --motion （已移除的本机第三方见证现场） ^
    --frame 518 --viewport-size 1280x800 ^
    --gizmo-op "select:2" --gizmo-op "grab:rotate:world:axis:0:723,489:723,589" ^
    --gizmo-shot-before build\logs\t18-window-before.png ^
    --gizmo-shot build\logs\t18-window-after.png
```

原始输出（本机 Intel Arc 130T，D3D11）：

```
[OK] gui viewport: requested=d3d11 backend=D3D11 adapter="Intel(R) Arc(TM) 130T GPU (16GB)" ...
[INFO] gizmo window: platform=windows window=1563x949 viewport=1280x800 投递方式=QtEvent（QApplication::sendEvent）
[INFO] gizmo window: 上传 #1 指纹=bb81cda64a33cbab907602933c4209f2120516880b853c6c067bdd3de3cd6f5c 帧=518 实例=1
[OK] gui viewport shot: path=...t18-window-before.png size=2560x1600 bytes=526017
     sha256=d858e11b0c69e6ab75bbfcb348d1b1e2f74d18503e4187da7f52e9a9e1748dd2 colors=433 nonblank=true
[OK] gizmo window | op 1 grab: bone #2 'センター' ... handle_hit[mode=rotate hit=1 handle=rotate_x distance=0.157470703 像素/容差 8]
     上传 bb81cda6... -> 8e0c61aa... 变了=true 可见=true
[INFO] gizmo window: op 1 之后重新装配 + 重传：上传 #1 指纹=bb81cda6... -> 上传 #2 指纹=8e0c61aa...
     （变了=true；同一帧、会话重求值之后的那一批）
[OK] gui viewport shot: path=...t18-window-after.png size=2560x1600 bytes=526644
     sha256=0357cbc23f2d0624a0cb59ea4c90dab074b90410823684d75928398987705528 colors=435 nonblank=true
[OK] gui gizmo window: platform=windows viewport=1280x800 上传 2 次（...->...；变了=true）ops=2 投递失败=0 frames=6 submitted=6
```

* `投递失败=0` = 每一个**按下 / 移动 / 释放**都由 Qt 自己投递（`QApplication::sendEvent` ->
  `notify` -> 控件的 `mousePressEvent/mouseMoveEvent/mouseReleaseEvent`），**不是**绕过控件直接调数学。
  拖动中的移动事件带**按下的键**（`buttons = LeftButton`）—— 不带的话 Qt 不会把它派发给控件（实测踩过）。
* 两张 PNG 是给眼睛的（`grab()` 的主窗口，2560x1600 = 1280x800 @2x）：**这不是验收**（票 28 的纪律）。
  这一次拖的是 `rotate_x` 手柄，画面里模型的姿态真的转了 3.22 度（`0.998419 / 0.056206`）。
* offscreen 下这条路**必须红**：`平台 offscreen 的顶层窗口根本没有 RHI（请求后端 d3d11）... 一个像素都没画`，
  而且**一个 PNG 都不留**（有用例）。

### 18.6 打键 / 删键 / "摆好姿势打键"：三个空间的那次减法

票面第 4 条要的是"看得见"：**打键 -> 同一帧重求值 -> 看得见 -> 删键 -> 看见恢复（逐位）**。
原始输出（帧 517：前有键、这一帧没有键 —— 正好一进一出）：

```
[OK] gizmo op 0 scrub: frame=517 pose_sha256=33f7c28796259749f289fc9d46bc220de7dcb18a1ac874a0f9972ff72fa70915
[OK] gizmo op 1 set_key: ... 姿态 7bd8075c... 上传 7f134860... -> bf584460... 变了=true 可见=true
[OK] gizmo op 2 delete_key: ... 姿态 -> 33f7c287...（逐位回到 op 0）；上传 -> 7f134860...（逐位回到 op 1 之前）
     产物（体积与摘要值按政策移除：它**逐位等于被针住的源文件**）
```

★ 那个产物**逐位等于被针住的源文件**（体积与摘要值按政策移除；历史触发点；见证已按政策移除，数字不可再生、不再作为判据）★ —— 删掉你刚插进去的
那一条键之后，产物**逐位等于源文件**（测试自己用 hashlib 算源文件，不读实现的自述）。

**"摆好姿势打键"里最容易做错的一步**：键里的数**不是**你看见的那个位置。两者差一次减法：

| 空间 | 是什么 | 谁在用 |
|---|---|---|
| 解算空间 | `BonePose::translate` = 资产静置平移（`Bone::origin`）**+** 键的位移 | 求值器、拖拽的起点、世界矩阵 |
| 键空间 | VMD 键里那三个数 = **相对静置的位移** | 写回缝、算子 `motion_set_key --translation`（票 32："按你给的数字写"） |

所以本票新增了一个 op：`keypose:<骨名>:<帧>`（**"把这一帧看见的姿态写成键"**，票面第 4 条的字面意思）。
它做一次减法（`键 = 看见的局部平移 - Bone::origin`；旋转不用换算：PMX 的骨没有静置旋转，
未打键时的解算旋转就是单位四元数，实测）。判据是**强的**：

```
[OK] gizmo op 1 keypose: bone #2 'センター' frame=517 键空间的数
     {"translate":[1.00262797,-0.339292526,-5.51296759],"rotate":[0,0,0,1]}
     写回[算子 motion_set_key status=ok wrote_edit=1] 姿态不变=true 上传 7f134860... -> 7f134860... 变了=false
[INFO] gizmo: keypose bone #2 'センター' frame=517 看见的姿态 translate=(1.00262797, 7.66070747, -5.51296759)
     -> 键空间的数 (1.00262797, -0.339292526, -5.51296759)（静置平移 (0, 8, 0)，这就是那一次减法）
```

**打键之后那一帧一个 bit 都没变**（`pose_before == pose_after`、世界矩阵文本逐字相同、上传的字节
也不该变）—— 这就是"键里的数 = 你看见的姿态"的直接证据。写进键的那三个数还与**两个独立来源**对上：
看见的世界位置（dump 的 world 矩阵，平移在第 4 列 = 下标 3/7/11）减去静置平移
（`mmdm dump_bones` 在**无动作**下给出的同一根骨 —— CLI 是独立生产者，不是实现自述）。

#### ★ 拖拽的平移**多带一份静置偏移**：tech lead 裁决后已修（2026-09-30）★

**裁决**：这不是"约定不同"，是一条**真 bug** —— 算子 `motion_set_key --translation` 的语义是**键空间**的数
（"按你给的数字写"），而拖拽交出去的是**解算空间**的数（静置 + 位移）。用户看见的是"我往右拖，模型同时
往上飘"，而"**看见什么就得到什么**"是这个闭环存在的唯一理由。⇒ 换算在 GUI 侧做（缝**永远**只交出键空间的数）。

**两个空间**：

| 空间 | 是什么 | 谁在用 |
|---|---|---|
| 解算空间 | `BonePose::translate` = 求值器的 `initial_translate` + 键的位移 | 求值器、世界矩阵 |
| 键空间 | VMD 键里那三个数 = **相对静置的位移** | 写回缝、算子（票 32："按你给的数字写"）、CLI `--translation` |

**换算**（`src/gui/gizmo_session.cpp` 的 `rest_local_translation()`，唯一定义处；拖拽与 `keypose` 共用）：

```cpp
// 与求值器**同一份定义**（src/eval/skeleton_evaluator.cpp：initial_translate = origin - parent.origin）
Vec3 rest_local_translation(const DeformSkeleton &skeleton, BoneIndex index) {
    const Bone &bone = skeleton.bones[index];
    return bone.origin - (bone.parent >= 0 ? skeleton.bones[bone.parent].origin : Vec3{});
}
键 = pose.translate - rest_local_translation(bone)          // 平移；旋转不用换算（PMX 的骨没有静置旋转）
```

★ **第一版换算修错了**（裁决前写下的 `keypose` 与拖拽的第一版都用绝对的 `Bone::origin` 当静置；裁决要求的那个锚就是这么把它钉死的）★：对 `センター`
（父骨 全ての親 在原点）恰好也对，于是 keypose 的用例当时是绿的；换成 `頭`（父骨 首 在 (0, 16.339260,
-0.109950)）就露出来了：头整整往下跌 **16.339** 个单位（= 父骨的绝对位置），`test_16` 里"同一个像素
连拖两次"的三条随即全红。**差的那一份是父骨的绝对位置，不是骨头自己的静置局部平移。**

**锚（tech lead 的条件 2：必须有一条绑在真值上的新判据）** —— `tests/test_18_keyframing_loop.py` 的
`KeySpaceAnchorTest`，骨头选**頭**（静置局部平移 = (0, 0.857599, -0.00845)，与 x 轴不平行）：

| 用例 | 判据 | 红在哪（把绝对 origin 当静置时实测） |
|---|---|---|
| `test_a_translate_drag_moves_the_bone_along_its_axis_only` | 沿 x 拖 100 像素 ⇒ 世界**只**沿 +x 走；位移 == 100 像素对应的世界尺度（dump 的 camera 矩阵自己算）；键里的数 == 那个位移；拖之前的世界位置 == CLI `dump_bones` 无动作时给的静置 | `沿 x 拖 100 像素，y 却动了 -16.339260（多带了一份静置）` |
| `test_keypose_in_the_rest_pose_writes_zero` | 静止姿态上打键 ⇒ 键里的三个数必须是 0（"键 = 相对静置的位移"） | `静止姿态上打键，键里的 y 不是 0（换算用错了静置）`（写出 -16.3392601） |
| `test_keypose_on_the_head_at_an_interpolated_frame_changes_nothing` | 帧 517 的頭打键之后姿态一个 bit 不变 | `33f7c287… != 99ab6f7a…`（打键把姿态改了） |
| `test_keypose_reproduces_the_authors_numbers` | 帧 518 的センター：写回去的三个数 == 文件里作者的键（测试自己解 VMD） | （这一条不区分静置口径，钉的是"作者写下的姿态逐位回来"） |

原始输出（红的那一次与修好之后的那一次）在 `build/logs/t18-red-anchor-build.txt` / `t18-green-anchor.txt`。

**旋转那条链没有动**：PMX 的骨没有静置旋转，未打键时的解算旋转就是单位四元数 ⇒ `rotate` 手柄与
`rotate_view` 交出去的旋转本来就是键空间的数（真窗口截图与逐位对账用的就是它）。

★ **2026-09-30 就地更正（票 19 的实测）** ★ —— 这一节有两句话**只在小前提下成立**，那个前提是
「`ik_rotate` / 静置旋转 / `append_rotate` 三个都是单位四元数」：

1. **「打键那一帧姿态一个 bit 不变」**（上表第 3 行、以及 §18.3 的 `姿态不变=true`）：对**付与子**与
   **被模型自带 IK 驱动的骨**，它**不成立** —— 差 **2 ulp**。原因不是本节的换算，而是**采样器那一次
   float32 归一化**（`src/eval/motion_sampler.cpp:170/176/197/198` → `src/eval/math.cpp:23-28` 的
   `quat_normalize`）：交出去的数是 `normalize(盘上的键)`，写回文件后再采样会再归一化一次。
   实测（`assets/fixtures/append-keys.vmd` 的 `回転付与子` 帧 20）：盘上的键 `0.382683426 / 0.923879504`
   → 交出去 `0.382683486 / 0.923879623`（**2 ulp**），`pose_changed=true`。
   判据因此写成「**float32 逐步**模拟 `quat_normalize` 之后逐位相等」（`tests/test_19_ik_grab_key_space.py`，
   并配一条对照：**double** 归一化会原样返回、只有 float32 逐步才动 2 ulp）——
   **不许**放宽容差，也不许把它当「约等于」。
2. **「旋转不用换算（PMX 的骨没有静置旋转）」**（上面代码块最后一行与本节末段）：**理由不成立** ——
   「没有静置旋转」只挡住「静置」那一半；解算空间的 `rotate` 还含 **IK 解算**与**付与**两层合成
   （`src/eval/skeleton_evaluator.h:50` vs `:52`）⇒ 两者有一个不为单位时，`rotate` 手柄交出去的旋转
   **不是**键空间的数（实测：付与子上旧实现交出去离盘上的键 **1116392222 ulp**，即 0.245 量级）。
   票 19 的 ② 已把两个入口（`keypose` 与拖拽种子）改成**共用定义**
   `key_space_rotation(pose) = pose.anim_rotate`（`src/gui/gizmo_session.cpp`）。
   **没被推翻的是结论**：本节的那些锚（`頭` / `センター`，既非付与子、也非 IK 链节）交出的是同一个数。

### 18.7 反证：先红 -> 还原 -> 绿（每条都跑了）

| # | 注入（源码级 / 环境变量） | 期望红在哪 | 实测 |
|---|---|---|---|
| a | `timeline.cpp`：编辑之后**不作废帧缓存与世界** | 验收 1（上传的字节没变） | 红 2 条：`编辑之后上传的字节没变（闭环断了）`、`打键之后那一帧的姿态没变 —— 编辑不可见` |
| a2 | `viewport.cpp`：`set_scene` **不标脏** | 真窗口那条路（不重传） | 红：`op 1 之后控件**没有**把新的一批字节传上去（上传次数停在 1）——「画面跟着动」断了（rc=1）` ＋ 控件自己点名 `有人换了场景却没让资源重传 ... 这一次画出来的是**旧几何**` |
| b | `gizmo.cpp`：`decide_handle_hit_core(..., false)` -> `true`（**恒返回最近**） | 验收 2（未命中被判成命中） | 红 3 条：`miss_diag/translate：实现的命中判定与独立重算不符（像素 (685, 421)）`、注入用例、`grab` 没抓住手柄却没红 |
| b2 | 环境变量 `$MMDM_GIZMO_HIT_NEAREST=1`（**测试注入**，判定的容差被跳过） | rc=1 + 点名 | `[FAIL] ... 正确判定 = 未命中，注入后的判定 = translate_x d=44.84 像素（容差 8 像素）` |
| d | `gizmo_session.cpp`：`rest_local_translation` 拿**绝对** `origin` 当静置 | 锚（键空间，§18.6）与 `test_16` 的连拖 | 锚 3 条红（`y 却动了 -16.339260`、`键里的 y 不是 0`、打键改了姿态）**＋** `test_16` 3 条红 |
| c | `gizmo_session.cpp`：`delkey` 当成写键（删键**不恢复**） | 验收 4（逐位恢复） | 红 3 条：姿态没回到 `33f7c287...`、上传没回到 `7f134860...`、产物 sha256 != 源文件 sha256 |

每条都：注入 -> `cmd //c "tools\build.bat"` -> 跑用例（红）-> 还原 -> 重新构建 -> 再跑（绿）。
源码级注入的三处（a/b/c）在交付树里**没有残留**（`git diff` 里看不到它们）；
原始输出留在 `build/logs/t18-red-*.txt`（构建产物，不进 git）。

### 18.8 登记的缺口（本票没做 / 做不到）

1. **平面手柄没有屏幕空间命中判据**（`translate_xy/yz/zx`）：`hit:` 只报轴手柄与旋转外圈。**但它们今天没有被暴露给任何用户**（§18.2 的三条实测），拖这几个手柄仍然只能脚本点名 ⇒ 现在不需要判据；**谁把它们画出来 / 让用户点到，谁就要带上屏幕空间命中判据**。
2. **合成鼠标事件不是操作系统输入**：真窗口那条路的按下/移动/释放由 `QApplication::sendEvent` 投递（票 14/16 的既有纪律）。它证的是"控件 -> 会话"这一段真的通了，**不**证 Windows 的输入队列。
3. **拖拽/打键之后撤销栈没动**（票 17 的地盘）；**Blender/mmd_tools 端到端重放**没做（票 10/26）。
4. **一个实例 vs 两个实例**：逐位对账的口径是 `instances[0]`（§18.4）。
5. **IK 驱动的骨**：`keypose` 把"看见的姿态"写成键，对**被 IK 解算出来**的骨意味着把解算结果固化在那一帧（ADR-0011 的懒接管是**定理**，本票没有证它在这条路上成立）—— 已挂到票 19。
6. 票 16 的第 2 条缺口（**拾取用默认相机**）由票 34 处理：会话装配、拾取与 `hit:` 都走同一台会话相机，但"消费动作里的相机轨"的完整证据在票 34 的地盘上。
7. `--gizmo-window` 只接**鼠标** op（pick/select/hit/drag/grab）；数据路径的 op（scrub/setkey/delkey/keypose）在它和 `--gizmo-probe` 下都被点名拒绝（rc=2，与 `tests/test_33_write_back.py` 钉的那个码一致）。
8. **付与（append）骨的拖拽换算没有被证**：`rest_local_translation()` 只对"解算平移 = 静置局部 + 键的位移"成立；带付与/IK 的骨那一份可能还含别的贡献（本票没测，登记在此）。

## 19. 会话的诚实：装载时的载体自检 + 播放范围跟随**活**范围（票 36）

票 33 之后，GUI 会自己把编辑后的动作编成字节（§17.2）。票 36 补的是同一件事的**另一半**：
会话不能对下面两件事保持沉默 ——

1. **(i) 它装载的动作能不能逐字节复现**。只有 CLI 的 `motion_set_key` 有载体自检（票 32）；
   GUI 缝遇到「内部表示装不下这份动作」的输入时，会**静默**产出一份与源文件不同的字节 ——
   用户会拿到一份**他自己没碰过的字节被改掉**的文件。
2. **(ii) 编辑让动作变短之后，播放范围必须跟着变**。票 33 让 `Scene::timeline.end` 活了，
   但播放仍按**装载记录**（`TimelineRun::end_frame`）停 —— 删掉末帧的键之后，
   播放会跑到**已经没有键的帧**上（用户可见的错）。

### 19.1 一句话

* (i)：**装载时**用与 CLI 同一份实现跑一次载体自检（`eval/vmd_draft.h` 的 `reproduce_motion`），
  结论（`CarrierVerdict`）留在会话里、在 `--timeline-dump` 的 JSON 的 `carrier` 对象里可见；
  **写回路径撞上「不可复现」时响亮地点名首差偏移 + 两个长度**（照 CLI `motion_edit.source_not_reproducible`
  那句话的形状），**但照样保存**（与 CLI 的 `execute` **有意**不同 —— 理由见 §19.2 末尾）。
* (ii)：数据路径与控件路径的**末帧**都改成 `Scene::timeline.end`（**活**范围）；
  装载记录 `end_frame` 只作**诊断**（`--timeline-dump` 的 `end_frame`、控件报告的 `load_end`、
  点名文本里的那句话）。这条**显式取代**票 15 锁过的一条边界语义（见 §19.3 与票 15 票面的更新段）。

### 19.2 (i) 载体自检：判据、谁算、结论放在哪

**判据（唯一一份实现）**：`eval/vmd_draft.h` 的 `reproduce_motion(model, camera_motion, source_bytes,
UnkeyedPlacement::Anchored)` —— 「把刚读进来的内部动作重新编码，与源文件的**原始字节**逐字节比」。
它与 CLI 的 `execute` 用的是**同一个函数、同一个枚举值**（`Anchored`），所以「两句判据」不存在第二条实现。

**谁算、什么时候算**：`TimelineSession::open()` 装载动作的那一段（`src/gui/timeline.cpp`）。
读源文件的原始字节走 `io::read_binary_file`（`io/nanoem_support.h`），**只读**。
为什么放在装载时：这是**源文件**的性质（「内部表示装不装得下这份动作」），与用户后来编辑了什么无关；
装载时算一次，之后写回时**照着念**（不然每次写回都要重读一遍盘上的文件）。

**结论是什么**（`gui/edit_seam.h` 的 `CarrierVerdict`，会话用 `carrier()` 交出来）：

| 字段 | 含义 |
|---|---|
| `checked` | 装载时真的跑过（没有动作文件 / 读不到源字节 ⇒ false，「没有结论」≠「通过了」） |
| `ok` | 重编码本身成功（false 时 `error` 点名） |
| `matches_source` | 重编码的字节 == 源文件字节 |
| `not_reproducible()` | `checked && ok && !matches_source` |
| `reencoded_bytes` / `source_bytes` / `first_difference` | 两个长度 + 首差偏移（「响亮」要的三个数字） |

**写回路径不许静默**（`gui/edit_seam.h` 的第四个参数 + `EditOutcome`）：

* `apply_edit_request(scene, request, selection, carrier)` —— 宿主（会话）把同一份 `CarrierVerdict` 交给缝；
  `gizmo_session.cpp` 的三个入口都传 `&timeline_.carrier()`。
* 不可复现时：把那句点名放进 `outcome.log`（`[WARN]` 级别，人看的控制台上就有），
  并把原文填进 `outcome.carrier_problem`、`carrier_not_reproducible=true`（结果 JSON 里也有）；
  **不动** `ok` / `status` / 产品字节 —— **保存照旧**。
* 可复现时：`[INFO] motion_edit.carrier: re_encoded=N bytes source=M bytes identical=true (...)`。
  （「可复现也要有那句话」是一条独立的判据：不然「喊了没有」就无从判起。）

**为什么与 CLI 不同（这条口径差异是**有意**的）**：CLI 的 `motion_set_key` 在不可复现时**拒绝**
（「不许在用户背后改字节」，ADR-0010 的零开销导出面 + ADR-0011 的逐字节纪律）。GUI **不拒绝保存**：

* 在 GUI 里，用户刚做完的活就在**这一次写回**的产物里；拒绝保存 = 把这份活弄没。
  「几个字节变了、而且**说清楚了哪几个字节、为什么**」比「你的活没了」轻；
* 那条硬纪律（「一个字节都不许在背后改」）在 GUI 里的落点因此从**拒绝**移到**点名 + 记账**：
  点名是那句 CLI 形状的话，记账是结果 JSON 的三个数字与 `--timeline-dump` 的 `carrier` 对象；
* 反过来说：**任何**把这条点名去掉、或把它降级成「拒绝保存」的改动，都会让
  `tests/test_36_session_honesty.py` 的 `CarrierSelfCheckTest` 红（§19.6 的 A1/A2/A3）。

实测（本机，真实 MMD 产物 `collect2/cam-authored.vmd`：只有相机/灯光/自阴影段，
内部动作没有后两个通道）：

```
[WARN] motion_edit.source_not_reproducible: re-encoding the source motion WITHOUT any edit gives 379 bytes against the source file's 416, and the first difference is at byte 367. The GUI does NOT refuse the save, and that is a DELIBERATE difference from the CLI's motion_set_key (which refuses the same file with the same judgement): in a GUI, losing the work you just did is worse than bytes changing WITH the reason named out loud. So the file this session writes is NOT byte-identical to the source in the sections the internal motion cannot carry. Typical causes: a light or self shadow section (the internal motion has no channel for them), an IK section whose 'visible' byte is not 0/1, or a file whose record order the internal representation cannot carry (vmd.file_order_unavailable). collapse and motion_set_key refuse the same files with the same judgement
```

（三个数字与票 32 的实测表**同一个常数**：`tests/test_36_session_honesty.py` 里**再钉一次**，
所以它不是「实现自己印的数字」。可复现那一侧：`那份第三方动作见证` ⇒
`re_encoded=N bytes source=N bytes identical=true`（**两个 N 相等**就是这条结论本身；数值不可再生、
不再作为判据 —— 历史触发点；见证已按政策移除）。）

### 19.3 (ii) 末帧 = **活**范围：谁取代谁、为什么（票 15 的记录更新）

**票 15 锁过的语义**（原文留在 `.scratch/gui-motion-editing/issues/15-timeline-and-scrubbing.md`
与 §14.9）：「播放/擦洗的末帧 = 会话装载时那个范围（`TimelineRun::end_frame`，来自 `--end`）」，
越界擦洗 rc=1、播放越过末帧 rc=1、不许回绕、不许静默夹取。

**取代它的那条**：末帧 = `Scene::timeline.end`（**活**范围），装载记录只作诊断。落点四处：

| 落点 | 票 15 的语义（旧） | 票 36（新） |
|---|---|---|
| `TimelineSession::advance()` 的上界 | `meta_.end_frame` | `scene_.timeline.end`（点名里两个末帧都打） |
| `TimelineSession::go_to()` 的范围守卫 | `meta_.end_frame` | `scene_.timeline.end`（同上） |
| `TimelinePanel::tick()` 的末帧 | attach 时抄下来的 `end_`（= 装载记录） | 现读 `session_->timeline_end()` |
| `TimelinePanel` 的可见范围 | `attach_session(..., end_frame, ...)` 那一格 | `sync_range_from_session()` 每次 `refresh()` 现读活范围；`end_frame` 参数只落到 `load_end_frame_`（诊断） |

**为什么**：票 33 让活范围在编辑之后**真的会变**（删掉末帧的键 ⇒ 变小；在更后面打键 ⇒ 变大）。
装载记录是「装载时读到多少」的**历史值**：

* 按历史值**停**：删掉末帧的键之后，用户会播到**已经没有键的帧**上（票面点名的那个错）；
* 按历史值**判越界**：活范围变大之后（在更后面打了键），会话会拒绝显示它**自己**认为在范围内的帧
  —— 同一条纪律的两半必须用同一个定义。

**没有变的**（`tests/test_15_timeline.py` 的断言原样绿）：不静默夹取（越界擦洗 rc=1，点名的形状没变）、
不回绕、起始帧内不推进物理、同一帧三条路逐位相同、坏语法 rc=2、探针每一步的 report 字段名与顺序
（票 36 只在**末尾**追加了一个 `load_end=`）。

**没有编辑时两条路给出同一批数字**（这是「旧语义在它自己的定义域里一个字没变」的证明）：
`--timeline-dump` 的 `end_frame == live_end_frame`，控件的 `end == load_end`。

### 19.4 命令与 JSON 字段（`--timeline-dump` 的 `mmdm_gui.timeline.dump/1`）

新增/变化的字段（schema 名字没变；只追加）：

```json
"end_frame": 518,              // **装载记录**（「装载时读到多少」）—— 诊断
"live_end_frame": 515,         // **活**末帧（Scene::timeline.end）—— 播放/擦洗/越界的判据
"carrier": {                   // 装载时那次载体自检（票 36 的 (i)）
  "checked": true, "ok": true, "matches_source": false, "not_reproducible": true,
  "reencoded_bytes": 379, "source_bytes": 416, "first_difference": 367,
  "error": "", "problem": "motion_edit.source_not_reproducible: ..."   // 与日志里那行同字
}
```

`--gizmo-dump` 的结果里，每一次写回的 `edit` 对象新增
`carrier_checked` / `carrier_not_reproducible` / `carrier_problem`（「缝照念了那句话」的字据）。

### 19.5 测试钉什么（`tests/test_36_session_honesty.py`，8 个用例）

| 用例 | 钉什么 |
|---|---|
| `CarrierSelfCheckTest.test_reproducible_source_says_identical` | 正控：`那份第三方动作见证` ⇒ `matches_source=true`、长度 == 盘上文件的长度、日志里有 `motion_edit.carrier` 那句 INFO、**没有**不可复现那句 |
| `...test_not_reproducible_source_is_named_with_offset_and_both_lengths` | 反例：`cam-authored.vmd` ⇒ `not_reproducible=true`、367/379/416 三个数字都在（与票 32 的实测表一致）、`source_bytes` == `os.path.getsize()`、装载日志里有那条 `[WARN] motion_edit.source_not_reproducible` |
| `...test_write_back_names_it_loudly_and_still_saves` | ★ 核心 ★：同一次编辑（`setkey`）⇒ `rc=0`、`status=ok`、`wrote_edit=true`、`product_bytes>0`（**没拒绝保存**）、`carrier_not_reproducible=true`、点名里有三个数字与 `does NOT refuse`、**控制台上**也有那句话 |
| `...test_reproducible_write_back_is_not_noisy` | 正控：可复现的动作写回时**不许**喊「不可复现」（不然这条守卫就成了噪声） |
| `LiveEndBoundaryTest.test_play_refused_only_outside_the_live_end` | 数据路径：注入把活范围缩到 515 ⇒ 播到 516 必须 rc=1 + 点名里 `end=515` 与「装载记录是 518」；`edit_records_after == 2`（注入**真的走了写回缝**）；不注入时同一段是绿的 |
| `...test_scrub_refused_only_outside_the_live_end` | 擦洗那一半：注入之后擦到 516 rc=1 + `[start, end] = [0, 515]` + 装载记录仍在点名里 |
| `...test_probe_play_stops_at_the_live_end` | ★ 控件 ★：每一项 report 里 `end=515` / `load_end=518`、帧号**绝不超过** 515、到达 515 后**必须暂停**且不再推进 |
| `...test_probe_without_the_injection_keeps_the_record_end` | 正控：没有编辑时 `end == load_end == 518`，播放照样能到 516（旧语义在「没有编辑」这一侧没变） |

### 19.6 反证（源码级 6 条，先红 -> 还原 + 重建 -> 绿；原始输出见 `build/logs/t36-counterproofs.txt`）

| # | 把源码打到错的那一侧 | 跑哪条用例 | 实测 |
|---|---|---|---|
| A1 | 缝**静默**（不写日志、不填 `carrier_problem`） | `...test_write_back_names_it_loudly_and_still_saves` | rc=1 `AssertionError: 'motion_edit.source_not_reproducible' not found in ''` |
| A2 | 缝**拒绝保存**（跟 CLI 一样） | 同上 | rc=1 `1 != 0 : GUI **不**拒绝保存（与 CLI 的 execute 有意不同）` |
| A3 | 装载时**不给结论**（`carrier_.checked = false`） | `...test_not_reproducible_source_is_named_...` | rc=1 `False is not true : 装载时没有跑载体自检：{'checked': False, ...}` |
| B1 | 控件按**装载记录**停（`tick()` 的末帧换回 `load_end_frame_`） | `...test_probe_play_stops_at_the_live_end` | rc=1 `'1' != '0' : 播放到活范围的末帧必须暂停`（而且**永远不暂停**：帧被夹在 515、`playing` 一直是 1） |
| B2 | `advance()` 的上界换回 `meta_.end_frame` | `...test_play_refused_only_outside_the_live_end` | rc=1 `'播放越过了最后一帧' not found`（516 被放行） |
| B3 | `go_to()` 的上界换回 `meta_.end_frame` | `...test_scrub_refused_only_outside_the_live_end` | rc=1 `0 != 1 : 注入让活范围缩到 515，擦洗到 516 必须点名` |

六条都是「当次构建的二进制」跑的（每条之前 `cmd /c tools\build.bat` 重建、之后还原再重建）。

### 19.7 记账 / 范围外（没做成什么）

* **没有**给 GUI 加「导出前再自检一次」的额外关卡：判据与结论都是**源文件**的性质，装载时算一次就够；
  真正逐字节的复现要等「把产物写回盘」的导出路径（本仓 GUI 目前不写文件，产物字节只在会话/测试里对账）。
* **没有**做「不可复现时把差异**修掉**」（那是改用户数据）；点名 + 如实写出是这一格的边界。
* **没有**给 `CarrierVerdict` 的 `ok == false`（重编码本身失败）造真实反例：本机两份真值都能编码，
  那条路只有「点名 + 声明没有结论」（用例里没有假装覆盖它）。
* **没有**改票 18 的三条诚实不变量（`uploads()` 账本、结果 JSON 里的 `edit_request`、
  「要画的字节 != 上一次上传的那批」那条点名）—— 它们仍然由 `tests/test_18_keyframing_loop.py` 钉着。
* **没有**碰 `src/eval/**`：自检用的是 CLI 那一份实现（`reproduce_motion`），一个字都没改。

### 19.8 测试注入（§14.10 那张表里新增一行）

`MMDM_TIMELINE_SHRINK_LAST_FRAME=1`：装载的**最后一步**删掉末帧上的全部骨键
（走**唯一**的写回缝 `gui/edit_seam.h` 的 `apply_edit_request` + `refresh_after_edit()`），
于是「**活**范围 < 装载记录」这个场景可复现。它**默认不生效**、生效时打一行 `[WARN]` 点名它是
**测试注入**、并且**只在 `TimelineSession::open()` 里注入一次**（这样「装载记录 vs 活范围」的账
—— 编辑数据摘要、时间轴末帧、帧缓存 —— 是**自洽**的；在驱动那一步偷偷改数据会让后面的不变量
把它当成「擦洗写了编辑数据」，实测踩过）。

会话自己的账也跟着记：每删一条键 `edit_records_written_` +1
（`--timeline-dump` 的 `edit_records_after == 2`），这条本身也是一条判据 ——
「注入走的是缝，不是绕过缝直接改数据」。

### 19.9 验收（原始输出）

全量（带 Qt：`MMDM_QT_ROOT=<Qt 根> cmd //c "tools\test.bat"`，日志
`build/logs/t36-full-suite-final.txt`；另有一次 run1 因为「跑到一半我又改了源码」被
`test_run_all_stale_guard` 当场判红 —— 那条守卫是好的，最终这一次是在**不再改源码**之后跑的）：

```text
Ran 1018 tests in 380.558s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1018 个用例全部通过
[OK] tests
```

逐文件（票面点名的那 8 个 + 本票的新文件，全部绿）：

| 文件 | 用例数 |
|---|---|
| `tests/test_13_gui_shell.py` | 9 |
| `tests/test_14_viewport.py` | 25 |
| `tests/test_15_timeline.py` | 32 |
| `tests/test_16_selection.py` | 23 |
| `tests/test_18_keyframing_loop.py` | 22 |
| `tests/test_28_gui_screenshot.py` | 18 |
| `tests/test_33_write_back.py` | 22 |
| `tests/test_34_session_camera.py` | 22 |
| `tests/test_36_session_honesty.py` | **8（新）** |

（★ 搬家（`.scratch/verify-suite/issues/02-doc-verify-suite.md`）：`tests/test_28_gui_screenshot.py` 从 **19** 条变 **18** 条
—— 判**文档**的那 1 条搬到了 `docs/verify/test_doc_qt_gui_screenshot.py`（判文档说法的判据默认不进全量）。
上面那张表是票 36 那一轮的读数，其余数字不动。）
（基线 = 票 18 落地之后的 1010 + 本票 8 = 1018。`tests/test_15_timeline.py` 与
`tests/test_33_write_back.py` **一字未改** —— 本票的判据全部在新文件里；这两条"不动旧断言"本身
也是这条边界语义更新的证据：旧语义在它自己的定义域里（没有编辑）给出同一批数字。）

## 20. 键空间的旋转：GUI 交出去的到底是**哪一层**的数（票 19 的 ②）

### 20.1 一句话

GUI 有**两个**入口把「当前看见的旋转」变成 VMD 键，两个都必须是**键空间**的那一层
（= 求值器的 `BonePose::anim_rotate`，`src/eval/skeleton_evaluator.h:52`），
**不是**解算空间合成出来的 `BonePose::rotate`（同文件 `:50` = `ik_rotate * anim_rotate * append_rotate`）。
修之前两个入口写的都是后者 ⇒ 在**付与子** / 被模型自带 IK 驱动的骨上打键，写进去的是
「IK 解算 + 付与」之后的数，而导出时消费方会**再解一次**、**再付与**一次 ⇒
**你看见的那个姿态在你自己的导出里不存在**。

### 20.2 两个入口 + 一个共用定义

| 入口 | 位置 | 改法 |
|---|---|---|
| keypose（打键） | `src/gui/gizmo_session.cpp:1200` 的 `key_space.rotate` | 改调 `key_space_rotation(pose)` |
| 拖拽种子 | 同文件 `:702` 的 `drag_start_`（`result.drag.start`，缝交出去的那组数的起点） | 同一个函数 |

共用定义写在 `:50` 附近（与票 18 的 `rest_local_translation` 并列）：

```cpp
Quat key_space_rotation(const BonePose &pose) { return pose.anim_rotate; }
```

**不许**两处各写一份 —— 它们是同一件事的两个门（票 18 的平移那一半也是这么做的）。

### 20.3 披露：盘上的键 vs 交出去的数，差 **2 ulp**（不是逐位相等）

求值器的采样对旋转键做一次 **float32 归一化**（`src/eval/motion_sampler.cpp:170/176/197/198`
→ `src/eval/math.cpp:23-28` 的 `quat_normalize`）⇒ 交出去的数是 `normalize(盘上的键)`；
在 `回転付与子` 帧 20 上差 **2 ulp**（`0.382683426 -> 0.382683486`、`0.923879504 -> 0.923879623`）。

* 所以判据**不许**写成「逐位等于盘上的键」，也**不许**用容差糊过去 —— 写成「**float32 逐步**模拟
  `quat_normalize` 之后逐位相等」（每一步都可复现；`tests/test_19_ik_grab_key_space.py` 里有一条**对照**：
  **double** 归一化会原样返回盘上的键、只有按 float32 逐步才动 2 ulp —— 反空转）。
* 后果如实登记：在付与子 / 被 IK 驱动的骨上打键，**那一帧不是 bit 级不变**（差 2 ulp ⇒ `pose_changed=true`、
  上传字节变了）。这不是本票引入的：源是采样的归一化，任何「把采样值写回去」的实现都会这样。

### 20.4 判据（期望值的来源，按「自证不算证据」排）

* **期望值 = 装置自己的字节**：`assets/fixtures/append-keys.vmd`（票 39 造的 **tracked** 装置）里
  `回転付与子` 帧 20 的那条键（付与親 帧 20 转 30°x 且平移 +0.5x；它自己转 45°y）；
* 只允许 20.3 那一次 float32 归一化；
* **独立生产者交叉校验**：**另一个进程**（CLI `motion_set_key`）的算子日志
  `motion_edit.eval: ... anim_rotate=(...) -> (...)` 报的旧值必须与 GUI 交出去的数**逐位**相同。
  修之前这条会红：GUI 交 `[0.144526616, 0.377972007, -0.0598648861, 0.91250509]`，
  而算子自己说键空间的数是 `[0, 0.382683486, 0, 0.923879623]` —— 同一个仓库里两个数对不上。

### 20.5 会失败的路径（先红 -> 还原 -> 绿）

把 `:1200` 与 `:702` 换回 `pose.rotate` 再重建：

```text
Ran 9 tests in 0.672s

FAILED (failures=5)
```

四条判据全红 + 一条控制红（控制红了是因为它读的 dump 已经变了）。最刺眼的一条：交出去的数离盘上的键
**1116392222 ulp**（0.245 量级），而修好之后是 **2 ulp**。原始输出见报告与
`build/tmp/t19/red-run.txt`（反证）/ `green-run.txt`（还原）。

### 20.6 范围外 / 登记的缺口

* **平移那一半是票 38 的**：`key_space.translate = pose.translate - rest_local_translation(...)`
  在付与**平移**上同样把付与量烘进键里 —— 实测 `keypose:移動付与子:20` 交出去 `(0.25,0,0.25)`，
  而盘上的键是 `(0,0,0.25)`。本票不碰：那条减法的定义是票 18 刚落的 `rest_local_translation`，
  改法（取 `anim_translate` 还是减掉付与量）属于 38 的裁决。
* **「链节骨 + IK-on」归票 37**：它已经把它变成**点名拒绝**（`motion_set_key` 的结构性判据，
  `tests/test_37_refuse_ik_solved_keys.py`）。本票**不**钉那个情形 —— 会与 37 的判据重叠。
* **集成环（目标编辑 → 整段折叠 → 三生产者）**：**已落地**，在 `tests/test_19_fold_integration.py`
  （8 条，1.5 s，不需要 Blender）—— 判据 A（字节：那条 IK 全关、链节轨 0..30 稠密）、
  B（重放：未触碰帧 ≤ 1e-6、被编辑帧末端落在**命令行目标**上）、
  C（**除被编辑帧外与「同管线、无编辑」基线逐位相同**）、反证（稀疏 + `fold off` 必须漂移 > 0.1）、
  两条基线的**资格**（B3 = 与源动作骨记录逐位相同 / IK 全关 / cams=0；B4 = 同管线同形状）、
  以及 camera 段的披露（`collapse` **3** / `bake` **0**）。
* **Blender 那半按票 10 的惯例是手工验收、不进套件**（`tests/test_10_whole_motion_fold.py:27-28`），
  实测（`build/tmp/t19/harness/`、`integration/LANDING.md` §5/§5.1）：**同管线无编辑的基线 B4 与产物**
  在形变口径上**182/186 逐位相同**（4 个差异全在被编辑帧 12，最大 1.486e-08）⇒ `eps=0`；
  **反证 P2**（稀疏 + `fold off`）最差 **1.336e+00**、**60 个样本落在基线集合之外**（与票 10 记录的
  Blender 侧同一条数字逐位一致）；**源动作本身不能当基线**（1.371e+00，比 P2 还差 —— 帧 15..29 上
  mmd_tools 按首帧状态关 IK、我们按轨开，是**既有**的语义分歧）。
* **① 的 GUI 抓取手势**：**未实现**（见下）。

### 20.7 ① 为什么还没做（范围，不是遗漏）

「抓 IK 骨的 **translate** 手柄 = IK 目标编辑」不是一句换算法，它要**改缝的形状**：
`gui/edit_seam.h` 的 `EditRequest` 现在只有 (kind, frame, bone, transform, has_*) —— **没有**
「接管哪一帧 / 目标点 / 约束图」这个通道（本票的设计轮就把这条写成硬约束），而接管是
`fk_to_ik` + `ik_takeover` 两个算子 + 一份 `*.ikgraph` 的**生命周期**（谁持有、存哪、编辑后怎么重算）。
⇒ 正确做法是**先加通道再接线**（一次性做对：目标点走约束图、IL 拒绝由票 37 的算子核心给、
GUI 只转达），不是在这一票里顺手塞进 `begin_drag`。测量与判据已经齐了（见票面的登记）。

---

## 21. 编辑状态摘要的覆盖面：Scene 相机轨 + 会话持有的图（票 17 提交 1）

**Status:** 已实施 —— 票 16 §16.6 那条**点名的缺口**（"`scene_edit_digest()` 不覆盖
`Scene::camera_keyframes`；动它会让票 15 记录里的摘要数值全部过期"）在这里被补上，
票 15 记录的那一行字面值**重记一次**（新旧两值都在下面）。归属（tech lead 裁决，见票 17 票面
§tech lead 追加）：这条签名变更**由票 17 的提交 1 做**，票 40 只消费。

### 21.1 三件事

1. **① `Scene::camera_keyframes` 进摘要**（`src/gui/timeline.cpp` 的
   `scene_edit_digest`）。注意这是**场景级**那一份（装载时来自 `--motion` 的相机段，
   见 §14 与 `TimelineSession::open`），与 `ModelInstance::motion.camera_keyframes`
   （内部动作那一份）**是两处状态**、两处都要在摘要里。两份用的是**同一份字段清单**
   （`digest_camera_keys`，一份实现两处调用）。Scene 那一半的版本号因此从
   `mmdm.edit-digest/1` 升到 `mmdm.edit-digest/2`：覆盖面变了，
   **不让两份口径不同的摘要共用一个名字**。
2. **② 会话持有的"图"进摘要**（ADR-0011 补记的"IK 接管标记" / 票 40 的 `*.ikgraph`）。
   票 40 落地前会话里**还没有图** ⇒ 这一格写成**点名的** `graph=absent`；
   票 40 落地时把真 blob 的 sha256 交给 `TimelineSession::set_edit_graph_sha256()`，
   同一格变成 `graph=<sha256>`，**签名与调用点都不用再改**。
   ★ **不许**用空字节冒充"没有这一格"：那会把"**没纳入**"读成"纳入了、只是空的"。
   这一格的取值也如实出现在 `--timeline-dump` 的 JSON 字段 `edit_graph` 上
   （点名的东西必须看得见）。
3. **③ 摘要是会话成员、且没有 `= nullptr` 默认参数**：`TimelineSession::edit_digest()`
   同时读 `(Scene, 图)`；那份"传个空指针就静默漏掉图"的形状被这条裁决点名禁止。
   所以 `apply_edit_request()` 的第一个参数也从 `Scene &` 换成了
   `TimelineSession &`（缝要量的是**会话级**那一句话；可变 Scene 仍然只从
   `scene_for_write_back()` 取，仍然只有那一处）。7 处调用点跟着换（不是 6 处：
   `edit_seam.cpp` 2 + `timeline.cpp` 3 + `gizmo_session.cpp` 2）。

### 21.2 票 15 那一行字面值：**重记一次**（新旧两值 + 由本票取代）

命令（与票 15 §3 同一条；`assets/fixtures/single-joint-pendulum.pmx/.vmd` 里有 **3** 个相机键）：

```text
> build\mmdm_gui.exe --timeline-dump <json> --model assets\fixtures\single-joint-pendulum.pmx ^
      --motion assets\fixtures\single-joint-pendulum.vmd --timeline-scrub 5
```

| | 值 |
|---|---|
| **旧**（票 15 记录的那一行：`mmdm.edit-digest/1`、无相机轨、无图那一格） | `e6cd32869ef98c4fc8af132e20a25325c6c699ad47302ab20646669d07776dd0` |
| **新**（本票提交 1 起：`mmdm.edit-digest/2` + `Scene::camera_keyframes` + 图那一格 `graph=absent`） | `fbe5cec3ec6f6fa91ff14dd10ac0b62dda30e1a67e4c3d8596e6cb7292f7e4f4` |

**旧值由本票取代**（票 36 的先例：新旧两值 + 理由 + 取代者）。这一跑自己的
`edit_sha256 == edit_before_sha256 == edit_after_sha256`、`edit_unchanged=true`、
`edit_graph="graph=absent"` 都没变（这次改的是摘要的**覆盖面**，不是"擦洗开始写数据"了）。
原始输出：`build/t17/base_scrub5.json`（旧）与 `build/t17/new_scrub5.json`（新），
同名 `.log` 里有逐行的编辑数据摘要。

### 21.3 会失败的路（① 有牙）

`tests/test_17_undo.py` 的 `test_scene_camera_track_is_in_the_digest`：
把夹具的 VMD **按字节**改一处相机键（Python 独立读盘改字节，不是实现自己印的数），
同一个会话再算一次摘要 ⇒ **必须变**；控制组（把那份改过的字节改回去）⇒ **必须逐位回到**原值。
只用旧实现（不纳入 `Scene::camera_keyframes`）时这条是**空的**：两份字节不同的动作给出
同一个摘要（这就是票 16 §16.6 登记的那个缺口）。原始输出见票 17 票面 §Comments。



## 22. 撤销栈：撤销 = **原样恢复编辑数据**、事务 = 一次手势的**异构 delta 列表**（票 17）

### 22.1 形状

* **栈** = `src/gui/undo.h` 的 `EditStack`（会话持有，一个 `EditJournal`）。它**只**存 delta（两条整记录 + 那几个 bit），**不**存姿态、帧缓存、物理世界、求值结果 —— 那些是**派生量**，撤销之后由 `refresh_after_edit()` 重算。它**不引用** `Scene` ⇒ 不是第二个写者。
* **事务** = 宿主（会话）的**一次手势**：`begin_gesture(label)` … `end_gesture()`（RAII 的 `EditGesture`，包住 `release()` / `run_edit_op()` / `run_keypose_op()` 的**每一条早退路径**）。两条不变量：**0 条 delta 的事务不压栈**；**事务外收到 delta ⇒ 点名 + 计数**（绝不静默并入上一个事务）。
* **恢复** = 第二个缝入口 `apply_restore_request()` ⇒ 算子动词 `motion_restore_record`（只走 invoke，无 execute）；载荷是**整条记录**（`file_record` / `raw_name_field` / `raw_interpolation` / 四条曲线 / `physics`）+ "这条轨建没建"这一位。撤销 = `entries[cursor-1]` 的 delta **逆序**、每条造一个**目标状态**（undo：`record_present=had_key`、`record=before`、`drop_track_if_empty=(!had_key && track_created)`；redo：`record_present=has_key`、`record=after`）⇒ **一次** `refresh_after_edit()` ⇒ 游标 ±1。任何一条被拒绝 ⇒ 点名 + **游标不动**（已经生效的那几条如实留在数据里；**不是**原子的，这句话写在点名里）。

### 22.2 判据（7 条 + 3 条附判据）与实测数字

`tests/test_17_undo.py`（20 个用例，20/20 绿）。期望值来自**独立生产者**：Python 自己解析**盘上那份动作文件**（记录条数 / 轨数 / 末帧）、`mmdm inspect` 的骨表、盘上文件的摘要值、以及 Python 自己按规范重建 64 字节插值块来判断"原字节装不进规范编码"（本机有若干条）。

| # | 判据 | 实测（本机原始输出） | 会失败的路（已跑） |
|---|---|---|---|
| 1 | 撤销"删键"：摘要回到编辑前 **且** 产品字节 == 源文件 | `左肩P@55`：源里扁平下标与帧邻居槽位相差远大于阈值（两个计数与它们的差都按政策移除，判据不空转）；撤销后产品 == 源（**摘要相同**；该摘要值按政策移除） | 逆算子（同用例内的反例）：摘要 `13f4cfaa… != 63059645…` |
| 1b | 撤销"删掉**末帧**的键"：`max_frame` / `timeline.end` 长回 | 末帧（帧号按政策移除）（2 条记录）：删后末帧变小 → 一次撤销后回到原末帧（两个帧号都按政策移除，关系不变）；载荷里的原字节 sha256 `777b7525…` == Python 从盘上那 64 字节算出来的 | 恢复加回 "frame <= max_frame" 的界 ⇒ 撤销被点名拒绝（反证 D） |
| 2 | 撤销"插键"（含**建轨**那次）：摘要回到编辑前 | 新建轨 `右胸１@40`：撤销后摘要 `63059645…` == 装载值；载荷里 `track_created=1` | 只删键留空轨（同用例内的反例）：`5e9ddc95… != 63059645…`，控制组相等 |
| 3 | 撤销"替换"：产品字节 == 源 + 该记录原样 | `センター@0`：撤销后产品 == 源；记录原字节 sha256 `3d4b5304…` | 恢复不编产品字节 ⇒ 5 条判据同时红（反证 B2） |
| 4 | **恢复也走算子** | 注入 `$MMDM_RESTORE_BYPASS=direct-write` ⇒ rc=1 + 点名"恢复之后**编辑数据变了**…可是算子 'motion_restore_record' 一次都没跑成 ⇒ 有人绕过了唯一的写回缝" | 同上（注入） |
| 5 | 撤销后 **ADR-0009**（另一个进程的姿态作参照） | `センター@0`：源 `39bddbf5…` / 编辑后 `dd540aeb…` / 撤销后 `39bddbf5…` | 撤销后不作废世界 ⇒ 那一帧的姿态根本看不见变化（反证 E） |
| 6 | **擦洗四段** | depth 1/1/1/1、cursor 1/1/1/1、`record_calls` 1/1/1/1、栈顶 475 字节四段**逐字相同**；四段之后撤销仍然生效；纯 `--timeline-scrub` 那条出口四个数恒 0 | ① 擦洗推一条真 delta ② 推一条 `changed=false` 的 ③ 只动游标（反证 F/G/H） |
| 7 | **事务边界**：一次手势 = 一次事务 = 恰好一次缝调用 | grab：缝调用 1 次、depth=1、`record_calls=1`；undo/redo：depth 恒 1、栈顶 486 字节逐字回来 | `move()` 里也写回；undo/redo 自身压栈（反证 I/J） |
| 附① | 产品字节的**编码/写盘**那一步不动栈 | 两次编辑 + 两次撤销：depth 2、`record_calls` 恒 2、`dangling` 0、摘要回到装载值 | 见 §22.5 的登记（今天**没有**"存盘动作"这个对象） |
| 附② | **load = 新会话 ⇒ 空栈**，进程结束即丢弃 | 新进程第一条 op 是 `undo` ⇒ rc=1 + 点名"没有可撤销的一步（depth=0，cursor=0）"；正控一：同会话一条编辑 depth=1；正控二：装载期的编辑（`$MMDM_TIMELINE_SHRINK_LAST_FRAME`）depth=1 | 栈被持久化 ⇒ 那个 undo 会成功 |
| 附③ | **产品字节的适用域** | 载体不可复现（`collect2/cam-authored.vmd`）：会话摘要回得来（`44e5439b…`），而产品 379 字节 sha256 `0187a6d5…` **≠** 源文件 416 字节 `63d71f84…`（首差 byte 367）⇒ "逐位回到过去"**只在会话内**成立 | 用例**点名**这条（不许静默） |

摘要覆盖面那两条（§21 的 ① 与 ②/③）：改一个相机键的 float ⇒ 摘要必须变（`fbe5cec3… → bc4bc653…`），逐字节副本 ⇒ 逐位相同；`edit_graph == "graph=absent"`（**点名的**一格，不是空字节）；票 15 那一行字面值**重记一次**：新 `fbe5cec3ec6f6fa91ff14dd10ac0b62dda30e1a67e4c3d8596e6cb7292f7e4f4`（旧 `e6cd3286…`，由票 17 提交 1 取代，两值与理由见 §21.2）。

### 22.3 源码级反证（先红 → 还原 + touch → 重建 → 绿）

每一轮都是"改源码 → 重建 → 跑那条判据 → 红 → 还原 + touch → 重建 → 绿"；最后一遍 `git status` 干净、`test_17_undo.py` 20/20 绿（`build/t17/test_17_green_after_cp.log`）。

| 反证 | 改哪里 | 红在哪（实测原文摘要） |
|---|---|---|
| A | `edit_digest()` 里摘掉 `Scene::camera_keyframes` 那一格 | 摘要 `66c095e4…`（去掉相机轨）= 改前值 ⇒ "只改了一个相机 float 摘要却不变"；票 15 那一行也红（`66c095e4… != fbe5cec3…`） |
| B | 恢复时把记录的 `file_record` 清成 −1（只恢复值、丢槽位） | 判据 1 红：`a2f97a54… != 63059645…` |
| B2 | 恢复那条路**不编产品字节** | 5 条判据红：`'' != '（产品的那个摘要，按政策移除）'`（字节那一半不是空的） |
| C | 忽略 `drop_track_if_empty` | 判据 2 红：`5e9ddc95… != 63059645…`（空轨留下 —— 与设计轮 E2 同一个值） |
| D | 给恢复加回 "frame <= max_frame" 的界 | 判据 1b 红 + 点名：`撤销在恢复第 1/1 条 delta 时被拒绝（status=operator-failed）：恢复的帧 518 超出 max_frame。游标**不动**` |
| E | `refresh_after_edit()` 里删掉 `world_frame_ = -1` | 判据 5 红：`编辑之后那一帧的姿态与源一样 ⇒ 这条判据是空的`（票 33 量过的假绿形态） |
| F | 擦洗推一条真 delta | 判据 6 红：四段变成 depth 1/2/3/4、cursor 1/2/3/4、`record_calls` 1/2/3/4、栈顶长 475/484/482/484 |
| G | 擦洗推一条 `changed=false` 的 delta | 同上（栈对 delta 的内容不做去重 ⇒ 空记录照样进历史） |
| H | 擦洗**只**动游标（`set_cursor`） | 判据 6 红：depth 恒 1 而 cursor 1→0、栈顶长 475→0、末了那次 undo 点名"没有可撤销的一步" |
| I | 在 `move()` 里也写回一次 | 判据 7 红：`record_calls` 1→2、`dangling` 0→1、会话违规点名"**事务外**收到一条 delta" |
| J | `undo()` 成功之后自己再压一条 | 判据 7 红：撤销之后 cursor 还是 1、栈顶 486→481 字节；末尾的 redo 点名"没有可重做的一步"（rc=1） |

### 22.4 两处实测踩到的修正

* `src/eval/motion_edit.cpp` 的 `stale_max_frame_warning`：动作里**一条键都没有**时（`any==false`），真实末帧按 0 算、`max_frame` 也是 0 ⇒ 两者相等，**不许**报陈旧。旧代码的 `any &&` 会把一次**正当**的撤销（撤销掉动作里最后一条键）报成会话违规（自相矛盾的一句 "keys now end at frame 0 but Motion::max_frame is still 0"）。去掉之后：无键 ⇒ 闭嘴，"有键但 max_frame 偏大"照样点名（票 33 的判据一个字都没放宽，`test_33_write_back.py` 22/22 仍绿）。
* `src/gui/gizmo_session.cpp` 的 `run_undo_op`：撤销**之前**那一帧可能已经不在**活**范围里（撤销"删掉末帧的键"之后 `end` 已经被重算小）—— 那正是这一步要修的事。旧写法在那里早退 ⇒ 撤销永远做不成判据 1b。现在：取不到就把"撤销前那一份"留空并点名，撤销**之后**必须取得到。

### 22.5 披露 / 没证到 / 适用范围（不许读成"都做到了"）

* **"save 不动栈"那一半没有靶**：GUI 会话今天**没有存盘动作**（工程文件是票 20），CLI 的 `execute` 是"文件进/文件出"、进程里根本没有栈。附① 测的是它的**近邻**（每个 op 都编了产品字节的那条路）：`record_calls` 恰好等于编辑次数、`dangling` 恒 0。**"保存前/后栈逐位不变"这句话今天无法测。**
* **"一次手势 = 恰好一次缝调用"这句要分开读**（实测更正）：在 `move()` 里多写一次的注入之下，op 级的 `edit.attempted` 仍然是 **1**（grab 的合并结果只带 release 那一次的结果），而 **`undo_record_calls` 变成 2**、`undo_dangling_deltas` 变成 1、会话点名"事务外收到一条 delta"。⇒ 抓住这条缺陷的是**栈的计数器**，不是 op 级那个数；判据 7 因此同时钉 depth/cursor/栈顶/`record_calls`/`dangling`。
* **载荷带 `raw_*` 这一半有前提**：只有"原字节装不进规范重建"的记录（本机的两个计数按政策移除）载荷里才有那 64 字节；用例**先断言**自己挑的记录满足这个前提（Python 独立判），再拿栈顶的 sha256 与盘上字节对账。
* **无头 = `--gizmo-dump`（无窗口）**：不含 Qt 的库级栈（真窗口那条路本票不覆盖）。
* **不做的事**：多实例（`active_model` 恒 0，票 20）、形态/IK/相机轨的编辑（两个编辑算子碰不到）、物理档（`--profile stable`）上撤销的代价、"撤销之后世界重建"的耗时曲线（票 33 量过帧 518 一次编辑 +600 ms / 物理档 +1151 ms，撤销沿用同一条账，本票没重新量）。
* **适用域**：载体不可复现时，"逐位回到过去"只在**会话内**成立（附③ 用 `cam-authored.vmd` 点名）—— 产品字节本来就 ≠ 源文件，这一半不在本票判。
* `make_motion_restore_record_operator()` 的**声明**写在 `src/eval/motion_edit.h`（**没有**写进 `src/operators/registry.h`）：`registry.h` 在本票的**不许动**清单里。这是一个**偏差**，如实登记：注册点（`k_motion_restore_record_registered`）仍在 `src/eval/motion_edit_operator.cpp`。
* `docs/adr/0012-*.md` 是**照设计轮草稿逐字**提交的（含草稿横幅与"建议落点"那一行）—— 结论一个字没改；要删横幅请技术负责人自己动手（那是结论之外的排版）。

## 23. IK 抓取的通道：会话持有图、一次手势两处状态变化、一个事务（票 40 的 GUI 轮）

本节是**票 40（GUI 轮 / impl/t40-ik-channel-gui）**的原始输出与结论落点。eval 那一半（派生约束图、
ik_takeover 的交互入口、判据与自检算子）在 `docs/build/fk-ik-edit-pipeline.md» 的追加段里；
票 17 的撤销栈在 §22。判据编号照票面「★ tech lead 记账：设计轮的判据清单 J1..J6」那一节，
事务/撤销那两条（J7/J8）是本轮自己起的编号（票面那节里没有它们）。

### 23.1 通道的形状：**谁是图的持有者**，以及摘要里图那一格的真值

* **持有者 = 会话**（`gui/timeline.h» 的 `TimelineSession::ik_graph_»），理由是 ADR-0011 的补记逐条写死的：
  与 `Scene» 同级、**不进 `Scene»**（`mmdm_core» 不能依赖 `mmdm_eval»）、不进编辑请求（缝不带路径）、
  持久化用**既有的** `.ikgraph» 文本（唯一序列化器），**进工程文件但不透明 blob**。
* **入口/出口**（两个 CLI flag，两条都是"宿主的事"，不是算子的事）：
  * `--ik-graph <file.ikgraph>»（`--gizmo-dump» 与 `--timeline-dump» 都认）：会话打开时读一次，
    走 `ik_constraint_graph_from_text»（唯一解析器）+ `ik_constraint_graph_matches_model»（与模型对账）。
    **对不上就开不了会话**（装载失败 = rc≠0 且点名），理由是那句老话：把 A 的图套到 B 上会静默改坏 B 的动作。
  * `--ik-graph-out <file>»（只在 `--gizmo-dump»）：跑完之后把**会话那份图的文本**写出来 ——
    这是"**产物是宿主的**"这条口径在图那一半的落地（算子的 invoke 不写文件）。没有图却点了名要写 ⇒ rc=1
    （写一个空文件会把"没有图"读成"图是空的"）。
* **摘要里图那一格**（`edit_digest()» 的第二个成员）：
  * 会话**没有**图 ⇒ `graph=absent»（**点名的**取值，不是空字节）；
  * 会话**有**图 ⇒ `graph=<sha256>»，取的是唯一序列化器写出来那份文本的 sha256。
  ★ 票 15 记的那一行**只重记一次**，重记的就是"图从无到有"之后的真值 ★（本机 fixture，同一个 Scene、
  同一个 `select» op；原始输出在 `build/tmp40g/logs/digest-values.log»）：

  | 会话 | `edit_digest()» | 图那一格 |
  |---|---|---|
  | 没有图（`--ik-graph» 缺席） | `b3bc7377070c74919db1ca6ffff8eb0b04842af09e4692a7a80b1b23b13190e6» | `graph=absent»（**没变**：本轮没有动无图那一支） |
  | 有图（派生图 `dc2fedfd...»） | `ebf66548989d6d226374f501e2e6bb4b23f7357d42900553c46e4b164d6e2509» | `graph=dc2fedfd29669467d3b31271c5c4ae9c40056afa1f671520f710fe3ac7dcb68c» |

  票 17 留下的那个空位（`set_edit_graph_sha256()»）**被删掉了**，不是被填上一个"别人塞进来的 hex"：
  图是会话持有的**对象**，那一格**现读**它 —— 塞进来的那个 hex 会是第二份真值。

### 23.2 手势语义：抓哪个手柄、动哪些骨、用户看见什么

* **抓 IK 骨自己的 translate 手柄**（或对那根骨 `setkey»）⇒ 该帧被**接管**：
  **两处状态变化**（Motion 里一条键 + 图里一条标记）⇒ **一个事务**（一条撤销条目里两条 delta）。
  目标点**不进通道**（ADR-0011 的补记）：它已经在 IK 骨自己的键里，通道里再放一份就是第二份真值。
* **两段 WYSIWYG**（票面第 3 条）：
  * **会话内**（这一轮证的那一段）：你看见的姿态 = 求值器（模型自带 IK 开）算出来的那一份；
    文件那一半由宿主按 `eval/vmd_draft.h» 的唯一编码器编出来。
  * **跨软件**（只在整段折叠那条路上成立）：`collapse» 把"模型 + 动作 + 图"变成纯 FK 关键帧；
    它**不许跑第二套解算器**（ADR-0010；票 41 已把那条路修好 —— 接管帧折叠的是**该帧求值姿态**）。
    本轮**没有**把 miku 上的折叠跑成判据（那条链上的既有缺陷是票 41 的领地，见下面的登记）。
  实测（fixture `single-leg-ik»）：抓 `左足ＩＫ» 的 translate 手柄 20 像素 ⇒ `amount=0.500129879»，
  而它那根骨的**世界矩阵**沿手柄轴移动了 `0.500129823»（差 **5.6e-08**）—— "会话自报的量"与
  "骨真的动了多少"是两个独立的生产者。
* **图的写入只有一条路**：`ik_takeover» 的交互入口（标记）与其"按记录恢复"分支（撤销）。
  会话只是把地址借给算子（`ik_graph_for_write_back()»），自己一个字节都不改。
* **哪些算"接管"**：骨是**模型自带 IK 的骨**（`Bone::ik.enabled»）**且**它是本会话图里某条约束的
  目标骨（`ik_takeover_resolve_subject»，算子的那一份解析）。`keypose» **不**触发接管（它的本义是
  "把这一帧看见的姿态写成键"，按定义不改姿势）；`delkey» 也不触发。

### 23.3 拒绝了什么（**点名**，不是静默）

| 情形 | 结果 | 文本来自 |
|---|---|---|
| 这一帧这条 IK **关着** | rc=1；**什么都没写**（键与图都不动，撤销栈不长） | 算子核心 `ik_takeover_ik_off_message»（**GUI 只转达**）；没有图的会话用一句同形的点名 |
| 抓 IK 骨的**旋转**手柄 | rc=1；**什么都没写** | GUI 自己那一句（MMD 的 IK 由目标点**位置**驱动 ⇒ 转了链不动 = 票 19 量过的静默形状） |
| 没有图（`--ik-graph» 缺席） | 只写键、**不落标记**，并打一行 INFO 说清"没有图就没有接管这件事" | GUI |
| 链节骨 + IK-on（票 37） | 算子拒绝、GUI 只转达（**本轮没有重新实现**） | `eval/motion_edit.cpp» 的票 37 判据 |

★ "IK 关着的帧"这条判据用的是**那对事实**：viewport 装配出来的**上传字节逐位不变**
（`upload_changed==false»）—— 而**修好之前**，同一次手势会**静默写成一条键**（`edit.wrote_edit==true»）。
修好之后同一帧上 `edit.attempted==false»、`wrote_edit==false»、`edit_unchanged==true»，而那句话点名。
### 23.4 判据（`tests/test_40_ik_grab_gui.py»，**12 条**；期望值都来自**独立生产者**）

| # | 判什么 | 独立生产者 | 实测（原始输出在 `build/tmp40g/logs/gui-test-green-after-injections.log»） |
|---|---|---|---|
| 通道 | 会话真的持有图、摘要那一格是**真图的 sha256**，产物 == 派生图**逐字节** | CLI 的 `ik_graph_from_model» + Python 的 hashlib | 有图 `edit_graph=graph=dc2fedfd...»、无图 `graph=absent»；两个摘要不同 ⇒ 图那一格真的纳入了 |
| **J1** | 抓 IK 骨的 translate 手柄 ⇒ 该帧真的被接管 | 会话自报的 `amount» vs 那根骨**世界矩阵**的变化 | `amount=0.500129879» vs 沿轴位移 `0.500129823»（差 **5.6e-08**）；图 `dc2fedfd...» → `7ca2814d...»；`ik_graph_taken_over=1» |
| **J1** | 会话那份图 == CLI 在同一张图上做的 | CLI 的 `ik_takeover --frame 20» | 687 字节，**逐字节相同**、sha256 相同（`7ca2814d8b8ff1b7...»） |
| **J1** 反证 | `$MMDM_GIZMO_FLIP_AXIS=x» | — | rc=1、点名"请求的那条数学"、**什么都没写**（会话自己那道守卫更早红） |
| **J2** | IK 关着的帧（帧 12）必须点名 | 上传字节的 sha256（viewport 装配）+ 会话摘要 | rc=1；点名里有骨名/帧号/`SWITCHED OFF»/`NOTHING was written»；`upload_before==upload_after»；`edit_unchanged=true»；图与源文件逐字节不变 |
| **J2** | 鼠标那条路（`grab:translate»）同样点名 | 同上（像素在**那一帧**上找 —— 枢轴不同） | rc=1、同一条文本、`edit.attempted=false»、`upload_changed=false» |
| 拒绝 | 抓 IK 骨的**旋转**手柄要点名 | 纯函数命中（`hit:rotate» 自己报的） | 命中 `rotate_x»；rc=1、点名、什么都没写、图不变 |
| **J5** | 图**标记**方向绕过算子 ⇒ 抓得住 | 图文本 sha（**先证明注入真的改了图**） | rc=1；`dc2fedfd... → 7ca2814d...»（真的改了）；`status=bypassed»；整跑违规点名 |
| **J5** | 图**恢复**方向绕过算子 ⇒ 抓得住 | 同上 | rc=1；`7ca2814d... → dc2fedfd...»（真的改了）；撤销被拒（`status=bypassed»）；控制组（不注入）两处都回退、绿 |
| **J5** | 拼错的注入不许静默生效 | — | `$MMDM_TAKEOVER_BYPASS=direct_writes» ⇒ 一行 WARN「认不出来」，行为与没注入相同 |
| **J6** | 只标了我点的那一帧 | **Python 自己解析**会话交出来的 `.ikgraph» 文本 | 会话标 `[20]»；控制组 `--frames all» 标 **31** 帧（⇒ 这条断言分得出两种语义） |
| **J7** | 一次抓取 = **一个事务**（两条 delta） | 栈的只读出口 + 栈顶的字面文本 | `undo_depth=1»、`undo_record_calls=2»、`undo_dangling_deltas=0»；栈顶文本里同时有 `kind=bone_key» 与 `kind=ik_takeover»（图那一半印的是两份整文本的 sha256 + 长度） |
| **J8** | 撤销两处都回退、都经算子、refresh **一次** | 源文件字节（Python 算）+ 派生图字节 | 摘要回到编辑前；产品 `569 字节 sha256=b8232d8c...» == **源文件**；图逐字节回到派生图；日志里 `motion_restore_record» 与"经算子恢复=true"；"编辑之后重算动作范围"**恰好 2 行**（一次编辑 + 一次撤销） |
| 真资产 | miku（10 条自带 IK / 47 链节）上同样成立 | CLI 建图 + CLI 接管 | 会话的图与 CLI 的图**逐字节相同**；撤销回到派生图（逐字节）；摘要回到编辑前 |

**两条"会被误当判据"的路**（票面点名，本轮同样不许读它们）：
1. `collapse.selfcheck» 比的是「产物 vs **求解器的答案**」，**看不见**「求解器 vs 会话给你看的姿势」
   （那 7.65e-05 正好落在它 1e-4 容差**之内**）⇒ 本轮判据没有一条建在它上面；
2. `kind=changed» 是**记录级**的（同值不同值都印它）⇒ 本轮全部按**字节 / sha256**判；
   `same=» / `operator_found» 同样不读。

### 23.5 反证（先红 → 还原 + touch → 重建 → 绿）

**运行时注入（两个方向都先证明"注入真的改了图"）**：`$MMDM_TAKEOVER_BYPASS=direct-write»（两个方向）/
`-mark» / `-restore»（分方向）。★ 分方向那个取值是**必须**的：图的 delta 是**算子**记的
（绕过算子 ⇒ 那条 delta 不存在 ⇒ 撤销根本不知道图变过）⇒ "恢复方向真的绕了"只能在不绕标记的同一进程里显形 ★。
两个方向的原始输出：`build/tmp40g/logs/j5-mark.log» / `j5-restore.log»。

**源码级注入**（每一处都先回答"这个改动真的会让被判定的那个数变吗"）：

| 注入 | 红在哪条（点名） | 原始行 / 文件 |
|---|---|---|
| ① `release()» 里把**交出去的平移放大 1.5 倍**（"会话自报的 amount"与"骨真的动了多少"就会分家） | `test_J1_grab_translate_handle_takes_the_frame_over»（**只有它一条**红） | `AssertionError: 0.281619014 not less than 0.001 : 骨世界矩阵沿手柄轴的位移 0.781748893 与 amount 0.500129879 对不上（契约不成立）»；`build/tmp40g/logs/injection1-red.log» |
| ② 删掉 setkey 那条路上"IK 关着"的**点名** | `test_J2_ik_off_frame_is_named_and_nothing_is_written»（**只有它一条**红） | `AssertionError: False is not true : IK 关着的帧没有被点名拒绝»；**静默的形状被原样复现**：`upload_changed=false»（上传指纹 `43571fc2...»）+ `edit.status=ok / wrote_edit=true» —— 与设计轮 `grab12.json» 的那对事实**逐位相同**（`build/tmp40g/logs/injection2-red.log» 与 `injection2-silent-shape.txt»） |

每一处注入之后都**还原 + touch + 重建**，同一个文件回绿：`Ran 12 tests ... OK»
（`build/tmp40g/logs/gui-test-green-after-injections.log»）。

### 23.6 披露 / 没证到 / 适用范围

* **没有图就没有接管**：会话不带 `--ik-graph» 时，"抓 IK 骨"只是普通的键编辑（并打一行 INFO）。
  这是有意的：图是**接管**这件事的载体（ADR-0011 的补记），没有图就谈不上"这一帧交给约束图驱动"。
  但"IK 关着的帧"那条点名**与图无关**（它是模型的事实：`BoneIk» + `ik_switch_on»）。
* **`keypose» 不算接管**（登记）：它的本义是"把这一帧看见的姿态写成键"，按定义不改姿势；
  本轮的"键入手势"指**写 IK 骨自己的平移键**那条路（`setkey» / 抓平移手柄）。
* **折叠那条链没有在本轮重测**：miku 上的折叠缺陷是票 41 的领地（票 41 已修"求解器 vs 会话姿势"那条）；
  本轮的 J4a/J4b/J4c 没有重做 —— 它们在 eval 那一半（`tests/test_40_ik_derive_fold.py»）里已有，
  而本轮新增的是"**通道**"（会话持有图 + 一次手势两处状态变化 + 一个事务）。
* **撤销的图那一半是"按记录恢复"**：载荷是**整幅图的文本**（不是"哪一帧"的差分）；算子把它逐字节重建，
  重建不出记录里那份图像就拒绝、一个字节都不写。代价：一条图 delta 扛两份 10 KB 级的文本
  （miku 的图 10,668 字节）—— 量级与键 delta 的 64 字节载荷不在一个档次上，如实登记。
* **`.ikgraph» 的读写稳定**（本机实测）：派生图读→写逐字节相同（fixture 667 字节、miku 10,668 字节），
  所以"会话那份图 == 盘上那份图"这句话可以被逐字节断言。
* **没证到**：真窗口（`--gizmo-window»）上的这条手势（RHI 只有真窗口能建；本轮的判据全在 `--gizmo-dump»
  那条数据路径上，与票 18 同一条口径）；工程文件（票 20）里那个 blob 的往返（图今天只作为不透明文本进会话）。
* **一处口径差异（如实登记）**：图那一半的"产物" = 会话那份图的**文本**（宿主保存）—— 与键那一半
  "会话自己编的 VMD 字节"同一条口径（产物是宿主的）；两条入口的「GUI == CLI」对账因此分两条：
  键比 VMD 字节（票 33）、图比 .ikgraph 字节（本轮的 J1 行）。

---

## 24. 最小工程文件（票 20）

**Status:** 已实施（落地记录与原始输出见
`.scratch/gui-motion-editing/issues/20-minimal-project-file.md` 的 `## Comments`）
**格式:** 自有的**文本 JSON**：`format = "mmdm.project/1"`（ADR-0006：自己定格式 + 版本号 + 资产走**相对路径**）；
图那一格是**不透明 blob**，它自己的版本写在 `ik_graph.format = "mmdm.project.ikgraph/1"` 里（ADR-0011 的补记）。

这一节回答四件事：**文件里到底装了什么**、**四条硬要求各自落在哪**、**适用范围/没证到什么**、
**判据与反证怎么打**。

### 24.1 文件里装了什么

| 成员 | 内容 | 谁说了算 |
|---|---|---|
| `format` | `mmdm.project/1` | 写盘的版本；读入时**比本程序新就拒绝**（点名两个版本号），老版本也拒绝 |
| `scene.models[0].reference` | 模型资产的**相对路径**（基 = 工程文件所在目录；写出去一律 `/` 分隔） | 文件；解析成绝对路径只在会话内部 |
| `scene.models[0].motion_source` | 那份动作**当初**是从哪个 VMD 读来的（相对路径） | ★ **诊断引用**：**不是**动作的来源（动作内嵌在上面那一格）。它指向的文件**不在也不影响装载** —— 只在会话里留一句点名的罚单（`carrier.unchecked_reason`），免得读的人把"文件不在"读成"工程不完整" ★ |
| `scene.models[0].transform` | 实例变换（平移 + 四元数） | 文件 |
| `scene.models[0].motion` | ★ **动作本身**（骨轨/形态轨/IK 轨/相机键，逐键含 `file_record` / `raw_name_field` / `raw_interpolation`）★ | 文件（硬要求 1） |
| `scene.objects` | 场景对象（空/`.vmd` 参照；今天是空数组） | 文件 |
| `scene.camera_keys` | 会话相机轨（票 34 把相机轨放进 `Scene`） | 文件 |
| `scene.timeline` | `fps` / `start` / `end` / `end_live` | `fps` 钉死 30（与文件不符就拒绝）；`start` 是**会话选项**；`end` / `end_live` 是**装载记录**（见 §24.3） |
| `scene.physics.gravity` | 重力 | 文件 |
| `viewport` | `camera_aspect` / `frame`（视口状态） | 文件 |
| `session` | `profile` / `substeps` / `frame_cache` | 文件（`--project-load` 与命令行那几个开关互斥：两个来源必然漂） |
| `ik_graph` | `present` / `format` / `source` / `text` 或 `text_hex` / `bytes` / `sha256` | 文件（硬要求 4：**不透明 blob**） |

**为什么动作要内嵌**（硬要求 1）：GUI 从不写源 VMD（票 33 的裁决），保存如果只记路径，
"编辑过的动作"就没地方落 —— 而 ADR-0010 又要求删掉工程文件之后交付面完好。
两件事合起来只有一种形状：**动作的字节进内部文件，交付的 PMX+VMD 由那条唯一的编码器现场编出来**
（`eval/vmd_draft.h` 的 `reproduce_motion(..., UnkeyedPlacement::Anchored)` + `io::write_vmd_bytes`，
与"载体自检"/"写回缝"**同一份实现**）。`motion_source` 只是"这份动作是从哪儿读来的"这条**诊断**记录，
装载时那个文件**存在就顺手跑一次载体自检**（票 36 的前提"源文件本来可复现"），不存在也不影响装载。

### 24.2 四条硬要求各自落在哪

| # | 硬要求 | 落点 | 判据（见 §24.7） |
|---|---|---|---|
| ① | 工程文件必须携带**编辑后的动作本身** | `scene.models[0].motion`（上面那一格） | `test_the_edited_motion_itself_is_in_the_file` |
| ② | `max_frame` / 时间轴末帧是**派生量**，装载记录**不许**盖住重算出来的活值 | §24.3 | `ProjectRecordHonestyTest`（两个方向） |
| ③ | `raw_interpolation` / `raw_name_field` / `file_record` 的**字节级**信息 | `*_hex` 通道（§24.4） | `test_raw_records_survive_bit_for_bit` |
| ④ | 图**进**工程文件、当**不透明 blob**（版本在 `format`；读入不解析） | `ik_graph`（§24.1 末行） | `ProjectGraphTest` |

### 24.3 两条"两个值并存"的口径（票 36 的续）

**(a) 末帧**：`Motion::max_frame` 与时间轴末帧都是**从键算出来的**（VMD 里根本没有这个字段）。
工程文件里存两个数，两个都是**装载记录**：

* `scene.timeline.end` —— 存盘那一刻的**记录**；
* `scene.timeline.end_live` —— 存盘那一刻的**活值**（供人对照"它与记录差多少"）。

装载之后，会话**从键重算**活值（`true_max_key_frame()`：骨/形态/IK 键的最大帧），并且：
`scene_.timeline.end = 活值`、`scene_.models[0].motion.max_frame = 活值`。
dump 里**判据只许读** `live_end_frame` / `live_max_frame`（活值）；`end_frame` 是装载记录，只作诊断。
实测（那份第三方动作见证，真实末帧 （数字按政策移除））：把文件改成 `end=（数字按政策移除）` ⇒ 装载后活值仍 （数字按政策移除），擦洗 （数字按政策移除） 被点名拒绝
（点名里同时有 900 与 518）；改成 `end=12` ⇒ 活值仍 518，**518 仍然擦得到**。两个方向都测。

**(b) 起始帧是"会话选项"不是派生量**：`start` 按文件里的值生效（装载后 `start_frame` = 文件里的 5 ⇒
第 4 帧落在窗口外、被点名拒绝）。这是有意的：窗口**下界**是用户的会话选择；**上界**才是派生量。

**写盘那一格**：装载之后立刻存盘，写出去的 `end` 是**活值**（不是原来那条记录）——
即"装载记录"只活在读入那一刻，之后文件说的是当前会话的真相。

### 24.4 十六进制通道：JSON 字符串**不是**逐字节容器

`json::quote` 会把不合法的 UTF-8 换成 U+FFFD（= 静默降级），所以凡是"可能是任意字节"的字符串都有两条通道：

* 合法 UTF-8 ⇒ `name` / `source` / `text`（人可读；逐字节由读者**再编码**得回）；
* 否则 ⇒ `name_hex` / `source_hex` / `text_hex`（小写 hex）。

**实测**（判据里 Python 自己解析源文件数出来的）：盘上那份动作里**有一部分**骨键的 64 字节插值块
不是"规范形状"（票 25 的 16 个参数位置之外的 48 个位置带了非零字节）、还有**个别**名字段不是合法 CP932
（记录号按政策移除）⇒ 那些记录**必须**留原字节，否则"编辑数据逐位回到过去"只能在同一个会话内成立。
那 4 条名字段的原字节在语义上**不可解释**（解码器把它们映到私用区），所以 `raw_name_field` 是它们唯一的载体；
`file_record` 则是"这条键在源文件骨段里的下标"，让"原样回去"这件事可对账。
（一处如实登记：Python 的 cp932 表与 nanoem 的 Win32 映射**不是同一张** —— 记录 24/25 在 Python 里
"解出来再编回去"会变、在实现里能逐字节回去，所以判据用"严格解码失败"这条两边都认的规则，而不是
"规范重建 != 原字节"。）

### 24.5 未知成员：若干对象层逐字节保留，动作子树点名拒绝

口径一句话：**能原样保留的就原样保留，装不下的就点名拒绝 —— 不许静默丢掉**。

* 保留（原样逐字节写回）：根 / `scene` / `scene.models[i]` / `scene.timeline` /
  `scene.models[i].transform` / `viewport` / `session` / `ik_graph`；
* 拒绝（点名路径 + 说明"这层装不下"）：`motion` 子树里面的每一层（轨/键）、`scene.objects` 的每一项、
  `scene.physics`。理由：这些位置对应的是 `mmdm_core` / `mmdm_eval` 的结构体（`Motion` / `BoneKeyframe`...），
  **核心里没有放未知成员的地方**，而"丢一份我不认识的编辑数据"比"开不了这个文件"更坏。

### 24.6 适用范围登记（诚实清单）

1. **行尾与逐字节**：写出去是 LF；读入接受 CRLF（Windows 上手工改过就会变成 CRLF）。
   "存→读→再存逐字节相同"这句话是**对本程序写出去的文件**说的；被改成 CRLF 的文件读回来再存会被规范成 LF。
2. **非有限浮点**：动作/变换/重力/视口里出现 NaN/Inf ⇒ `project_write` **点名拒绝**（绝不静默写 0）。
   这也是"这条格式装不下什么"的一部分。
3. **动作子树的未知成员**：拒绝（§24.5），不是保留。
4. **图 blob**：读入侧**只搬字节**；解析与"与模型对账"发生在会话装载那一刻（唯一解析器
   `ik_constraint_graph_from_text` + `ik_constraint_graph_matches_model`）。自洽性（`bytes`/`sha256`）
   在读入侧校验，**内容语义**不校验 —— 这正是"不透明 blob"的意思。
5. **只装 1 个模型**：`models.size() != 1` 拒绝（多模型是后面票的事，今天不假装支持）。
6. **不存的东西**：`max_frame`（派生量）、撤销栈（票 17：栈不跨会话、不进文件）。
7. **`motion_source` 只是诊断引用**：指向的文件不在时**装载照常**（动作内嵌），但会在会话里留一句
   **点名**的罚单（dump 里那一格是 `carrier.unchecked_reason`）。★ 不止这一条路：**三条"没有结论"的路**
   都点名 —— ① 工程文件里的引用读不到；② 工程文件没记引用；③ 会话根本没有动作文件（`--model` 单跑）；
   另有防御分支 ④ `--motion` 那条路的源字节读不到。**"没有结论"与"通过了"是两件事，不许长得一样**
   （票 36 的主题）—— `checked=false` 这个孤零零的假，后面必须跟着一句为什么。★
8. **图 blob 的自洽字段被判据看着**：`bytes`（长度）与 `sha256`（内容）改坏任意一个 ⇒ 读入**点名拒绝**
   （`ik_graph.bytes=… 与 blob 的实际长度 … 不符 / ik_graph.sha256=… 与 blob 的实际 sha256=… 不符：
   这份文件自相矛盾`）。自洽字段只写在文件里、没有判据看着，就等于一个"承诺得比它判的多"的字段。
7. **没证到**：真窗口上的存/读（判据全在 `--timeline-dump` 那条数据路径上，与票 18/40 同一条口径）；
   版本迁移（新/老版本都拒绝，不做迁移）；写盘的**原子性**（本票只保证"文件内容是正确的"，
   不保证"崩溃时不会留下半个文件"—— 那是后面票的事）。

### 24.7 判据（独立生产者 + 会失败的路）

`tests/test_20_project_file.py`（18 条；跑法 `--pattern "test_20_*.py"`，实测 `Ran 18 tests / OK / 跳过 0 条`；全量（带 Qt）`Ran 1138 tests in 454.412s / OK / 跳过 0 条` = 基线 1120 + 本票 18）。
独立生产者 = **Python 自己的 VMD 段解析器**（字段宽度写死、读不到底就判红）+ Python 的 hashlib/json
+ 命令行的 `ik_graph_from_model`（建图）与 `motion_set_key`（交付产物）。

| 判什么 | 怎么判（独立生产者） | 实测 |
|---|---|---|
| 存 → 读 → 再存逐字节相同 | Python 自己读盘算两份文件的 sha256，还要与实现自报的 `document_sha256` 对上 | 两份 977497 字节、sha256 `83c3e113...` 相同（`build/tmp-t20/p1.project.json` / `p2.project.json`） |
| 引用是相对路径 | Python 断言 `os.path.isabs` 为假、无反斜杠 | `../../../../tda/miku.pmx`（写出去一律 `/`） |
| 读入后求值逐位相同 | 两个进程（`--model/--motion` vs `--project-load`）比 7 条指纹 + 相机矩阵 sha | 三帧（0/4/7）全同；`profile=none` / `profile_origin=null-stepper` 也对上 |
| 动作内嵌（硬要求 1） | Python 解析两份 VMD：编辑过的产品里末帧（帧号按政策移除）上一条骨键都不剩 | 源（记录条数按政策移除）条 → 编辑后**恰好少 2 条**（两个条数都按政策移除，关系不变）；工程文件 → VMD 的字节 == 编辑后产品（sha256 `0ccaff1b...`，227812 字节） |
| 源字节逐位回来 | 工程文件 → VMD 的那一个摘要 vs 源文件 | 摘要与源文件**相同**（字节数与摘要值按政策移除）；`carrier.matches_source=true` |
| `raw_*` 逐位保住（硬要求 3） | Python 自己解析源 VMD 定出"必须留原字节"的集合，再与工程文件里的 hex 对账 | 插值块与名字段两个集合都**完全相等**（两个集合的大小按政策移除）、frame/平移/旋转逐位相同（含 `-0`） |
| 末帧是派生量（硬要求 2） | Python 自己数出真实末帧（帧号按政策移除），再比 `live_end_frame` / `live_max_frame` | 记录值远大于真末帧 ⇒ 活值是真末帧、擦那个记录值被点名（点名里有两者，两个数都按政策移除）；记录值恰等于真末帧 ⇒ 擦它成功 |
| `start` 是会话选项 | 同上（文件里 `start=5`） | 装载后 `start_frame=5`；擦第 4 帧被点名拒绝 |
| 版本比程序新就拒绝 | Python 改 `format` | `mmdm.project/7` ⇒ rc=1，点名 7 与 1；认不出的 format 同样拒绝 |
| 缺必需字段不许用默认值 | Python 删字段（format / ik_graph / start / motion / 一条键的 frame） | 5 处全部 rc=1 **点名字段路径** |
| 未知成员原样保留 | Python 自己把一段原文插到根对象末尾 ⇒ 比 sha256 | **逐字节相同**（含再来一轮的不动点）；六处（根/scene/model/viewport/session/ik_graph）值深相等、条数 6 |
| 图 blob 逐字节往返（硬要求 4） | 独立生产者 `ik_graph_from_model` 建图，比三份字节 | 667 字节、`dc2fedfd...`：派生图 == 会话交出来的图 == blob 里的字节；`bytes`/`sha256` 与 Python 算的一致；带图的文件存→读→再存也逐字节相同 |
| 换错模型点名拒绝（票 40 的对账） | 换个 PMX 的引用（图不动） | rc=1，点名"约束图与模型对不上（图是 6 根骨建的，这个模型 5 根）"；正控（不改引用）rc=0、1 条约束 |
| 内容坏掉在**用**的时候才拒 | 把 blob 换成一段不是图本的文本、并**自洽地**改 `bytes`/`sha256` | rc=1（读入侧不解析内容 ⇒ 拒绝发生在装载那一刻） |
| ★ 自洽字段被判据看着（票 20 跟进）★ | 只改 `ik_graph.sha256` / 只改 `ik_graph.bytes`，另一处不动 ⇒ 必须点名拒绝 | 两处都 rc=1，点名里有 `ik_graph.sha256`/`ik_graph.bytes` 与"自相矛盾"；正控（不改）rc=0 |
| ★ `motion_source` 不在时**点名**（票 20 跟进）★ | 把引用指到一个不存在的文件 ⇒ 装载照常 + `carrier.unchecked_reason` 与日志都点名 | rc=0；`checked=false`、reason 里有引用名/文件名/"诊断"/"没有结论"；产品仍与源文件逐字节相同；正控（引用存在）`checked=true`、reason 空 |
| ★ 三条"没有结论"的路都点名（票 20 跟进）★ | ① 引用读不到（上一条）② 工程文件没记引用 ③ `--model` 单跑 ⇒ 每条 `checked=false` **且** `unchecked_reason` 非空点名 | `test_no_conclusion_is_always_named`：三条全中；正控（引用在）`checked=true`、reason 空串 |
| save 不是可撤销动作（票 17） | 存盘那一刻 before/after 四段 + 另一跑（不存盘）的栈顶 | depth 1→1、cursor 1→1、栈顶 1198 字节 sha256 `5b429608...` 不变；两次跑的栈顶相同；文件里没有 `shrink-last-frame-keys` 也没有 undo 那一层 |
| load = 新会话（空栈） | 同一个进程形状的正控（一次编辑 ⇒ depth=1） | 从工程文件装载 ⇒ depth/cursor/record_calls/栈顶字节全 0、栈顶 sha256 空串 |
| 工程文件不进导出面（ADR-0010） | Python 比源资产 sha256 + 两次交付产物的 sha256 | 源 PMX/VMD 逐位不变；**删掉工程文件**前后 `motion_set_key` 的产物 sha256 相同、rc=0 |


### 24.8 反证（先红 → 还原 + 重建 → 绿）

脚本 `build/tmp-t20/counter_proof.py`（临时脚本，不进仓库）：把"好"的源码换成"坏"的 → 重新构建 →
跑 `--pattern "test_20_*.py"`（必须红）→ **立刻还原源码**；6 条跑完再构建一次，同一个文件回绿
（实测 `Ran 18 tests / OK / 跳过 0 条`，全部 18 条都真的跑了）。

| 注入（每一处都先回答"它真的会让被判定的那个数变吗"） | 红在哪条（点名） |
|---|---|
| **C1 装载记录盖住活末帧**：`scene_.timeline.end = live` → `= record`（`max_frame` 同） | `test_a_record_larger_than_the_truth_does_not_win`（"活末帧被文件里的记录盖住了"） |
| **C2 raw_* 一律不写**：`add_bytes_hex` 开头 `return`（= 静默降级成"规范重建"） | `test_raw_records_survive_bit_for_bit`（"带 raw_interpolation 的记录集合与 Python 算出来的不一致"） |
| **C3 存盘顺手清空撤销栈**：`save_project` 开头 `undo_stack_.clear()` | `test_save_is_not_an_undoable_action`（"存盘把栈深度改了"） |
| **C4 装载时无视文件里的图 blob**：`have_graph = false` | `ProjectGraphTest`（换错模型那条：图根本没进会话 ⇒ 该拒的没拒） |
| **C5 未知成员不写出去**：`add_unknowns` 开头 `return` | `test_unknown_members_at_every_level_survive`（+ 根那一条的逐字节比较） |
| **C6 不检查 format 版本**：`version > kProjectFormatVersion` → `false` | `test_a_newer_format_is_refused_with_the_version_named`（新版本被读进来了） |
| ★ **C7 不检查 blob 的自洽字段**：`if (digest != actual)` → `if (false)`（bytes 那一处同）★ | `test_a_self_inconsistent_blob_is_refused_by_name`（改坏的 sha256 被读进来了） |
| ★ **C8 不点名"没有结论"**：把三条路的 `unchecked_reason` 全清空（静默跳过）★ | `test_a_missing_motion_source_is_named_not_silent` **与** `test_no_conclusion_is_always_named`（罚单是空的）—— 只红这两条，别的 19 条不动 |

**运行时注入**（不重建）：`$MMDM_TIMELINE_SHRINK_LAST_FRAME=1` 走**唯一写回缝**做一次真实编辑
（删掉末帧上的 2 条骨键，源记录条数按政策移除）；判据里的正控就是"同一次编辑在另一跑里栈顶相同"
（`5b429608...`）—— 少了它，"存盘没动栈"这句话是空的。
### 24.9 命令行入口（披露）

Python 驱动的判据需要一条命令行通路（**判据通路**），所以在 `src/gui/timeline_cli.cpp` 上做了**加法**
（新旗标 `--project-save` / `--project-load` / `--project-write-motion` / `--project-write-graph`；
`--project-load` 与"会话数据"那一组旗标互斥、rc=2 点名）。这条改动**超出票面列的"新文件"边界**，
如实登记：没有它，票面那几条逐字节判据就只能靠实现自述。

**tech lead 裁决（2026-09-29）：批准，形如"这是判据通路"** —— 边界本意是"不许改既有行为"，
不是"任何既有文件一个字节都不能碰"；加法形态（+104，未改既有语义）成立，既有 CLI 口径不变的证据
就是全量（含既有 GUI/CLI 用例）全绿。同一轮裁决还要求两件事（都已落地并带反证）：
① 图 blob 的 `bytes`/`sha256` 自洽字段**必须有判据看着**（§24.6 第 8 条、C7）；
② `motion_source` 是诊断引用、**文件不在时要点名**（§24.6 第 7 条、C8）。

## 25. 求值器的模型自带 IK 与真 MMD 在腿链上同答（票 42 的收尾判据：`tests/test_42_ik_chain_matches_real_mmd.py`）

**背景**：`assets/oracle/single-leg-ik/**` 是**真 MMD**（v9.32 x64 + MMDBridge 1.2.4）采下来的腿链真值，
已经在仓库里；而 `tests/test_04_eval.py::test_single_leg_ik_excludes_the_ik_chain` **刻意把那 4 根链节骨排除掉**
（那条比的是 saba，而 saba 的 IK 解算细节与 MMD 不同）。⇒ 仓库里一直存在一份**没有守卫的真值对齐**。
票 42 的测量轮量到：我们在这份资产上其实与 MMD 对得上（踝到目标 ~1e-4、膝内角 <=0.03°），本轮把它钉成用例。

**判据（帧 15..29，15 帧 × 6 骨）** —— 实测（基线 `9c455c0`，本树 `build/mmdm.exe`）：

| 度量 | 实测最差 | 界 |
|---|---|---|
| 目标到达 `|左足首 − 左足ＩＫ|`：**真 MMD** | 1.223e-04（f22） | <= 2.0e-04 |
| 目标到达：我们 | 1.708e-04（f24） | <= 2.0e-04 |
| 目标到达**两边之差** | 9.2253e-05（f23） | <= 1.5e-04 |
| 膝内角 `左足–左ひざ–左足首` 两边之差 | 0.028488°（f27） | <= 0.05° |
| 锚骨 `全ての親` / `左足` 的世界位置 | 0.000000000（逐位相同） | <= 1e-06 |
| 链节世界位置（4 骨里最差） | 4.127201e-03（f15 `左ひざ`） | <= 6e-03 |

**★ 口径（三条，拆开看会读错）★**

1. **窗口只有 15..29**：本份动作的 IK 轨是 `{帧 0: off, 帧 15: on, 帧 30: off}`（`mmdm inspect` 实测），
   而**真 MMD 整段都开着 IK** —— 这句**不是**从采集记账读出来的（`provenance.json` 是 `mmdm.oracle.provenance/1`，
   **没有 `switches` 块** ⇒ `ik_tracks` 是 **UNKNOWN**，用例把这条也钉住），而是**数据本身证出来的**：
   MMD 的踝到目标的差在窗口里 <= 1.223e-04（`test_mmd_itself_reaches_in_the_window` 就是这条）。
   归因是本仓的既有记账：`src/fixtures/fixture_specs.cpp:878-887`「相机段非空 ⇒ 真 MMD **读不到**它之后的段」——
   本份的相机段**确实非空**（`mmdm camera_dump` 实测 **3 键**，帧 0/15/30）。
   ⇒ 帧 0..14 与帧 30 上两边**必然**不同；`KnownPollutedWindowTest` 只拿那一段证明「这条判据有牙」
   （同一个资产上实测差 **0.876862**，而窗口里的界是 6e-03），**不许**当 IK 结论读。
2. **真资产缺了是红不是 skip**：判据读的是**入库**的 `assets/oracle/single-leg-ik/**`（git 跟踪），
   缺了 = 仓库坏了 ⇒ 失败（不是 skip）。本机的工作副本 `.dsh/ground/oracle/single-leg-ik/**`
   在 2026-09-29 实测与入库副本**逐字节相同**（oracle.jsonl sha256 `885dedc5…`、provenance.json `532adcb3…`）。
3. ★ **共享前提**：我们与 **saba** 共享「VMD 的 64 字节插值块按转置读法」，而**真 MMD 不共享**
   （`tools/saba_harness/README.md:130-132`；ADR-0011 的补记 2 把它记成「将来任何『我们 vs 真 MMD』结论的前置声明」）。
   **它在这一份动作上没有牙**：锚骨在两个生产者之间**逐位相同**、目标骨 <= 4.468e-05 ⇒ 插值采样本身一致。
   **换一份动作就不一定** —— 谁要拿这条判据外推，先读用例模块 docstring 的那一段。

**反证的牙（先红 → 还原 + `touch` + 重建 → 绿；原始输出 `build/t42b/cp1_drop_limit_projection.log` / `cp2_kangle_epsilon.log`）**

| # | 注入（都在 `src/eval/skeleton_evaluator.cpp`，**跑完已逐字节还原**） | 红在哪（实测红值） |
|---|---|---|
| CP1 | `solve_link` 的单轴限位投影直接早退（`if (!limit.has_angle_limit) return;` → `return;`） | `test_chain_poses_are_within_the_measured_bound`：**0.0825863892** > 0.006（@f15 `左ひざ`） |
| CP2 | 「已经对准」的阈值 `kAngleEpsilon` 1e-6 → 1e-2（收敛的最后几步被跳过） | **3 条**：膝内角 **0.770480°** > 0.05°（@f28）、我们的到达 **3.71195854e-03** > 2e-04（@f28）、到达两边差 **3.64371631e-03** > 1.5e-04 |

CP1 只红**位置**那一条、膝角没红 —— 这不是判据软，是它真的分得开：把限位投影拿掉改的是**整腿所在平面**
那个自由度（膝点跑 0.0826），而「踝落在目标射线上」这件事仍然成立 ⇒（几何）内角还对得上。
这正是本用例**同时**钉「链节位置」与「膝内角」两个度量的理由：只钉一个就有盲区。

窄跑（还原后）：`Ran 13 tests in 0.204s ... OK`、`[SKIP-CENSUS] 跳过 0 条`
（`build/t42b/narrow_after_restore.log`；注入前同一条命令的绿：`build/t42b/narrow1.log`）。
