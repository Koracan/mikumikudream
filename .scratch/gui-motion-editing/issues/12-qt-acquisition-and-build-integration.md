# 12: Qt 获取与构建集成

**What to build:** 换一台机器也能按钉死的版本把 Qt 装出来并构建出窗口程序。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 脚本按**钉死的 6.11.2**、win64_msvc2022_64、--archives qtbase 安装 Qt；aqtinstall 自身也钉版本
- [x] 从零构建可复现（含第三方许可文本）
- [x] THIRD_PARTY_NOTICES 增加 Qt 条目（版本、SPDX、许可路径与哈希、附加条款）；发布包附 LGPL-3.0 与 GPL-3.0 全文，并提供 Qt 源码获取路径
- [x] 构建默认走 /MD（与 Qt 一致），Debug 配置同样成立
- [x] 不改动 Qt 自身；若将来必须改，修改必须公开
- [x] 反证：篡改 Qt 版本号或 --archives 集合时，构建必须红

## Comments

**分支:** `impl/t12-qt`　**实现 commit:** `4d2a31449a57501f1beb9c6fbd96c6cdd9922228`　**票面 commit:** 本条提交
**基线:** master @ `915076e`　**解释器:** `C:\Users\korac\AppData\Local\Programs\Python\Python314\python.exe`
**说明:** 所有命令都在工作树 `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t12` 下跑；日志在 `build\logs\`（gitignore）。

### 交付物（都在票面拥有的文件里）

| 文件 | 作用 |
|---|---|
| `tools/fetch_qt.bat`（新） | 按钉死的配方装 Qt：6.11.2 / win64_msvc2022_64 / `--archives qtbase` / aqtinstall 钉 commit；下载 tarball 校验 sha256；装完写安装记录 |
| `tools/verify_qt.py`（新） | pin 的**第二份来源**：五组断言 + `--self-test`（14 条正控/反证）+ `--write-stamp` |
| `cmake/mmdm_qt.cmake`（新） | 读 `MMDM_QT_ROOT`、跑校验、`find_package(Qt6 Core/Gui/Widgets)`、Qt 的 Debug→RELEASE 映射 |
| `CMakeLists.txt`（改） | `mmdm_assert_md_runtime_library()`；末尾 `include(mmdm_qt)` + 条件 `add_subdirectory(src/gui)` |
| `cmake/mmdm_common.cmake`（改） | `/MD` 守卫（改成 /MT 或 /MDd 当场红） |
| `src/gui/main.cpp`、`src/gui/CMakeLists.txt`（新） | 最小窗口程序：`--version` / `--self-test` / 空窗口 |
| `tools/build.bat`（改） | **一行**默认值（`if not defined MMDM_QT_ROOT set "MMDM_QT_ROOT="`）+ 在既有 configure 行上透传 `-DMMDM_QT_ROOT` |
| `licenses/`（新目录） | `Qt-LGPL-3.0.txt`、`Qt-GPL-3.0.txt`（全文）＋ `.gitattributes`（`* -text`）＋ 出处 README |
| `THIRD_PARTY_NOTICES`（**只追加**） | §10 Qt 条目（含 §10.1 源码获取路径、§10.2 发行包最小附带集合） |
| `docs/build/qt-gui.md`（新） | 从零装/构建/运行、构建矩阵、反证清单、许可与源码路径、已知限制 |

### 验收 1：从零装出 Qt

命令（先 `rm -rf .dsh/qt`，连 venv 一起清掉）与输出（`build/logs/fetch_qt-clean2.log`）：

```
[INFO] Qt 6.11.2 / win64_msvc2022_64 / archives=qtbase / aqtinstall git+7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4
[INFO] download https://github.com/miurahr/aqtinstall/archive/7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4.tar.gz
…downloads/aqtinstall-7e5a5c3d….tar.gz 17593931 bytes sha256 aaa608c6d6dad68b4071a4982bd71833039b76b823b4da8dcf0aeb6624bc7a57
[INFO] aqtinstall version: 3.3.1.dev79 (pinned git+7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4)
[INFO] aqt install-qt windows desktop 6.11.2 win64_msvc2022_64 --archives qtbase
INFO    : aqtinstall(aqt) v3.3.1.dev79 on Python 3.14.6 [CPython MSC v.1944 64 bit (AMD64)]
INFO    : Finished installation
INFO    : Time elapsed: 69.42043700 second
[INFO] write + check the install record (mmdm_qt_stamp.json)
[OK] Qt 校验通过：D:/Koracan/…/qt/6.11.2/msvc2022_64（Qt 6.11.2 / win64_msvc2022_64 / archives=['qtbase'] /
     aqtinstall git+7e5a5c3d95cf (=3.3.1.dev79) / 13 个文件逐字节一致 / 许可正文 2 份 sha256 一致）
[OK] Qt 6.11.2 win64_msvc2022_64 archives=qtbase installed at D:\Koracan\…\.dsh\qt\6.11.2\msvc2022_64
```

`cmd //c "tools\fetch_qt.bat"` 的 rc=0；安装树 318 MB（含 venv 与 17 MB 安装器 tarball），全在 `.dsh\qt`（已 gitignore）。

**为什么安装器钉的是 commit 而不是 `aqtinstall==3.3.0`**（实测，是本票第一次跑失败的原因）：
PyPI 上最新是 3.3.0，它**装不了 Qt 6.11.2** —— 它只按版本名拼仓库目录，去找
`.../online/qtsdkrepository/windows_x86/desktop/qt6_6112/qt6_6112/Updates.xml`，实测该 URL **404**
（Qt 6.11+ 只发布 `qt6_6112_msvc2022_64/` 这类按 arch 分的目录），aqt 报
`ERROR : Failed to locate XML data for Qt version '6.11.2'.`；commit `7e5a5c3d95cf`
「Support Qt 6.11+ for Windows x64」（2026-03-01）= v3.3.0 + 79 commits 是第一个修好的，它的 dry run 解析出
`.../qt6_6112/qt6_6112_msvc2022_64/qt.qt6.6112.win64_msvc2022_64/6.11.2-0-202608131017qtbase-…7z`。
附带两条：归档 tarball 没有 `.git`，`setuptools_scm` 推不出版本 ⇒ 显式喂
`SETUPTOOLS_SCM_PRETEND_VERSION=3.3.1.dev79`；本机 pip 全局配置指向 pypi.tuna 镜像而 pip 26.1.2
**解析不出 aqtinstall** ⇒ 配方显式 `--index-url https://pypi.org/simple`。

### 验收 2：不设 `MMDM_QT_ROOT` ⇒ 跳过 GUI，且全量测试仍然 484 绿

```
$ cmd //c "tools\build.bat"
-- [INFO] 跳过 GUI：未设置 MMDM_QT_ROOT（缺钉死的 Qt 6.11.2 win64_msvc2022_64；装法见 docs/build/qt-gui.md）
[OK] D:\Koracan\…\build\mmdm.exe                      (rc=0)

$ cmd //c "tools\test.bat"
Ran 484 tests in 88.965s
OK (skipped=5)
[OK] 484 个用例全部通过
[OK] tests                                              (rc=0)
```

（这一次是**清空 `build\` 之后**的全量重建，日志 `build/logs/final-test-noqt.log`、`accept2-test-noqt.log`。）

**记一笔摩擦（不是本票的错，但要留给票 13 / tech lead）**：`tests/run_all.py` 的陈旧守卫把 `src/**` 下每个
非 `.md` 文件都当成 `mmdm.exe` 的构建输入。我在 exe 已经建好**之后**才新建 `src/gui/main.cpp`，
于是第一次 `tools\test.bat` 以 rc=2 拒绝运行（`exe mtime=15:22:40 < src/gui/main.cpp mtime=15:40:23`）——
而**无 Qt 的构建本来就不会重链 mmdm.exe**。清空 `build\` 重建（= 干净检出时的顺序）之后即绿。
修法在 `tests/run_all.py`（把 `src/gui/` 排除，或让输入集合来自构建图），那不是本票拥有的文件。

### 验收 3：设 `MMDM_QT_ROOT` ⇒ 构建出 `build\mmdm_gui.exe`

```
$ set MMDM_QT_ROOT=<repo>\.dsh\qt\6.11.2\msvc2022_64
$ cmd //c "tools\build.bat"
-- [OK] Qt 校验通过：D:/Koracan/…/msvc2022_64（Qt 6.11.2 / win64_msvc2022_64 / archives=['qtbase'] /
        aqtinstall git+7e5a5c3d95cf (=3.3.1.dev79) / 13 个文件逐字节一致 / 许可正文 2 份 sha256 一致）
-- [INFO] GUI 开启：mmdm_gui 链接 D:/Koracan/…/msvc2022_64（运行前把 …/bin 放进 PATH；只用 qtbase、不用 QML、动态链接见 ADR-0005）
[OK] D:\Koracan\…\build\mmdm.exe                       (rc=0)

$ ls -l build/mmdm_gui.exe
-rwxr-xr-x 1 korac 197609 29184 Sep 28 15:49 build/mmdm_gui.exe

$ PATH=<Qt>\bin;$PATH  build\mmdm_gui.exe --version
mmdm_gui 0.1.0 (MikuMikuDream)
Qt: build 6.11.2 / runtime 6.11.2                        (rc=0)

$ PATH=<Qt>\bin;$PATH  build\mmdm_gui.exe --self-test
[OK] gui self-test: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=320x200,
     label(visible=1)=302x182, top-level widgets=1        (rc=0)
```

（`--self-test` 的 stderr 上有一条无害的 `QFontDatabase: Cannot find font directory …/lib/fonts` ——
Qt 6 不再随包发字体，offscreen 插件照样跑，rc 仍是 0。）

### 验收 4/5/6：反证（每条都实测红；恢复之后又转绿）

| # | 篡改 | 命令 | 观测（`build/logs/falsify-*.log`） |
|---|---|---|---|
| A1 | 安装记录里的 `qt_version` → `6.11.1` | `cmd //c "tools\build.bat"` | rc=2；`CMake Error at cmake/mmdm_qt.cmake:71 … [FAIL] stamp 的 qt_version='6.11.1' 与钉死值 '6.11.2' 不符`；`[FAIL] cmake configure failed (rc=1); no build was attempted` |
| A2 | `verify_qt.py` 的 pin `QT_VERSION` → `6.11.1` | 同上 | rc=2；`[FAIL] stamp 的 qt_version='6.11.2' 与钉死值 '6.11.1' 不符` ＋ `[FAIL] 安装目录自己报的 Qt 版本是 ['6.11.2']，钉死值是 6.11.1`（**不读记录的那一条也抓到了**） |
| B1 | 记录里的 `archives` → `[]` | 同上 | rc=2；`[FAIL] stamp 的 archives=[] 与钉死值 ['qtbase'] 不符（多装或少装都不是这个配方）` |
| B1b | 模拟「有人把 `fetch_qt.bat` 的 `--archives` 改小后重装」：`verify_qt.py --write-stamp --archives ""` | 先看写入命令、再 build | 写入命令 rc=2（`… archives=['qtbase'] / …`）；随后 build rc=2，同上 |
| B2 | 从盘上删掉一个必需模块（`lib\cmake\Qt6Widgets\Qt6WidgetsConfig.cmake`） | 同上 | rc=2；`[FAIL] 必需文件缺失：lib/cmake/Qt6Widgets/Qt6WidgetsConfig.cmake（stamp 里有它的 sha256）` |
| C | `MMDM_QT_ROOT=D:/no-such-qt-root-here` | 同上 | rc=2；`CMake Error at cmake/mmdm_qt.cmake:54 … MMDM_QT_ROOT 指向的不是一个目录：D:/no-such-qt-root-here`（**不是**「跳过」） |
| 附带 | `CMakeLists.txt` 的 `MultiThreadedDLL` → `MultiThreaded`（/MT） | 同上 | rc=2；`CMake Error at cmake/mmdm_common.cmake:40 … 运行时库必须是 MultiThreadedDLL（/MD），现在是 'MultiThreaded'` |
| 附带 | 给 `licenses/Qt-GPL-3.0.txt` 追加 1 字节 | `verify_qt.py --root <root>` | rc=2；`[FAIL] 许可正文 sha256 不符：licenses/Qt-GPL-3.0.txt` |
| 附带 | 记录里的 `aqtinstall_commit` → 40 个 0 | 同上 | rc=2；`[FAIL] stamp 的 aqtinstall_commit='000…' 与钉死值 '7e5a5c3d95cf…' 不符` |

**恢复之后转绿**（同一天同一条命令）：

```
$ <python> tools/verify_qt.py --root <repo>\.dsh\qt\6.11.2\msvc2022_64
[OK] Qt 校验通过：D:/Koracan/…/msvc2022_64（Qt 6.11.2 / win64_msvc2022_64 / archives=['qtbase'] /
     aqtinstall git+7e5a5c3d95cf (=3.3.1.dev79) / 13 个文件逐字节一致 / 许可正文 2 份 sha256 一致）   (rc=0)
```

`verify_qt.py --self-test` 另有 14 条（正控 1 条 + 13 条反证：目录不存在 / 没有记录 / 记录版本 /
记录 archives / 记录里的安装器 commit / 记录缺一个必需模块 / 盘上缺文件 / 盘上文件改一个字节 /
**pin 的版本** / **pin 的 archives** / 安装目录自己的版本文件 / 许可正文改一字节 / 许可正文目录不在），
本机 `[OK] self-test：14/14 条符合预期`，rc=0。

### 验收 7：`THIRD_PARTY_NOTICES` 的 Qt 条目与许可全文

新增的是 **§10**（只追加；§7 里「Qt 6 将来会加入」那一条的**时态**由 §10 开头一句明说取代，
§7 与上面所有条目一个字都没改）。表中关键字段（原文见文件）：

```
| 版本 / pin | **6.11.2**、arch **win64_msvc2022_64**、--archives qtbase（落到 <repo>\.dsh\qt\6.11.2\msvc2022_64） |
| SPDX | LGPL-3.0-only |
| 许可证文件（仓库内） | licenses/Qt-LGPL-3.0.txt（LGPLv3 全文，7651 B）／licenses/Qt-GPL-3.0.txt（GPLv3 全文，35147 B） |
| sha256 | Qt-LGPL-3.0.txt = da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768
                      Qt-GPL-3.0.txt  = 8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903 |
| 链接方式 | **动态链接** Qt6Core/Gui/Widgets（ADR-0005：静态链接 Qt 是发布阻断项） |
| 我们有没有改 Qt | 没有（13 个必需文件逐个 sha256，改一个字节就红） |
| 安装器 pin | aqtinstall commit 7e5a5c3d…（= 3.3.1.dev79），tarball sha256 aaa608c6d6dad68b4071a4982bd71833039b76b823b4da8dcf0aeb6624bc7a57 |
```

两份全文的路径与 sha256（`sha256sum` 与「提交里的 blob」两种算法都给；`licenses/.gitattributes` 是 `* -text`）：

```
$ sha256sum licenses/Qt-LGPL-3.0.txt licenses/Qt-GPL-3.0.txt
da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768 *licenses/Qt-LGPL-3.0.txt
8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903 *licenses/Qt-GPL-3.0.txt
$ git cat-file blob :licenses/Qt-LGPL-3.0.txt | sha256sum      # 提交里的字节
da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768 *-
$ git cat-file blob :licenses/Qt-GPL-3.0.txt | sha256sum
8ceb4b9ee5adedde47b31e975c1d90c73ad27b6b165a1dcd80c7c545eb65b903 *-
```

**Qt 源码获取路径**（写进 §10.1）：源码 tarball
`https://download.qt.io/official_releases/qt/6.11/6.11.2/submodules/qtbase-everywhere-src-6.11.2.tar.xz`
（官方 `md5sums.txt` 的 md5 = `cb3b718e2e589b61bd781b4596604a5b`），git tag `v6.11.2` /
commit `ef55f427f2c8b410d34f8a7681020a3000cf6866`。**不改动 Qt 自身**；若将来必须打补丁，
§10 写明「改动必须公开（LGPL-3.0 §4）并同步本文件与 licenses/`」。

### 验收 8：工作树干净

```
$ git status --short
（空）
```

### 额外证据：/MD 与 Debug 配置同样成立

Debug 探针（`build\debug_probe2.bat`，构建目录 `build\qt-debug`，避免在仓库根留下未被 gitignore 的 `build-*`）：
`CONFIGURE_RC=0`、`BUILD_RC=0`，Debug 版 exe 87 040 B，`--version` / `--self-test` 都 rc=0。
两个 build.ninja 里 `mmdm_gui` 的编译行：

```
build/qt-debug : FLAGS = /DWIN32 /D_WINDOWS /EHsc /Zi /Ob0 /Od /RTC1 -std:c++17 -MD /utf-8 -Zc:__cplusplus …
build          : FLAGS = /DWIN32 /D_WINDOWS /EHsc /O2 /Ob2 /DNDEBUG -std:c++17 -MD /utf-8 -Zc:__cplusplus …
两者都链 RELEASE 的 Qt 导入库：…\lib\Qt6Widgets.lib …\lib\Qt6Gui.lib …\lib\Qt6Core.lib（不是 Qt6Widgetsd.lib）
计数：build.ninja 里 "-MD " 164 处、"-MDd " 0 处、"-MT " 0 处（Release 与 Debug 两个 build.ninja 相同）
```

### 与票面的偏离 / 没做成的事

1. **安装器的 pin 是 commit + tarball sha256，不是 PyPI 版本号**（理由见验收 1）。这是「钉版本」的加强，
   代价是首次多下载 17 MB 的源码 tarball。
2. 新增了 `licenses/` 目录与 `docs/build/qt-gui.md`（票面允许「LICENSE 相关」与「docs/** 新增构建说明」）。
   `licenses/` 里**只有** LGPL/GPL 两份全文 + 出处 README + `.gitattributes`，没有 Qt 源码副本。
3. **没有新增自动化用例**：`tests/**` 不在本票拥有的文件里。所有守护检查的失败路径都做在
   `tools/verify_qt.py --self-test`（14 条）里，并在上面逐条实测过。
4. **没在第二台物理机器上跑过**完整的「从零」流程。本票的「从零」= 删掉 `.dsh\qt` 与 `build\` 之后在本机重跑，
   覆盖了网络下载、venv、aqt 解包、许可哈希与全部构建判定，但**不覆盖**「另一台机器上的 VS/SDK/Python
   版本不同」这一类差异。
5. **`src/gui` 与 `tests/run_all.py` 陈旧守卫的摩擦**已如实记在验收 2 下面（需要票 13 或 tech lead 裁决修法）。
6. `tools/build.bat` 只加了一行默认值 + 在既有 configure 行上透传 `-DMMDM_QT_ROOT`（票面允许的「一行默认值/透传」范围）；
   `tests/test_tools_build_bat.py` / `test_tools_test_bat.py` 的断言全绿（包含在 484 里）。
7. 视口的 RHI/D3D11 断言、时间轴、选择/拖拽/撤销**不在本票**（票 13+）；`mmdm_gui.exe` 本票只到
   「窗口能起来 + 无头自检 rc=0 + 真的链到了同一份 Qt」。
8. **未证的清单**（写清楚，别当成已验证）：① `--self-test` 只跑一次布局，不校验控件语义；
   ② 发行包把 Qt DLL 放到 exe 旁边这条路径**没有实际打包验证**（本票只提供 PATH 方式并跑通）；
   ③ Qt 的 debug DLL 也在安装树里（aqt 默认给），我们**刻意**不用它们（map 到 RELEASE），
   这条只在本机实测过 Debug 配置的链接与运行，没有跑 Debug 的全量测试。


### 追加（同日，第三次提交）：`fetch_qt.bat` 的版本核对在一种路径形态下会**假红**

**怎么发现的**：为了验证「提交里的脚本」也能从零跑通，我用 `MMDM_QT_OUT` 把它装到另一个目录
（`<repo>\.dsh\qt-probe`，不动真安装）。它 **rc=4**：

```
[INFO] aqtinstall version: code (pinned git+7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4)
[FAIL] pip install of the pinned aqtinstall failed (rc=0); installed=code
'D:' is not recognized as an internal or external command,
operable program or batch file.
```

**根因（已用最小复现钉死）**：原来那一行是
`for /f "tokens=2" %%V in ('"%VPY%" -m pip show aqtinstall ^| findstr /b Version:')`。
当**被引号包起来的解释器路径是正斜杠形态**（`MMDM_QT_OUT` 从 git-bash 传进来就会这样）时，
cmd 对 `for /f` 内部 `cmd /c` 的引号处理会把它拆坏。同一个 `.bat` 实测：
`VPY=D:/…/python.exe` ⇒ `GOT=[code]`（`findstr` 根本没跑，值是 cmd AutoRun 横幅
「Active code page: 65001」的第 2 个 token）；`VPY=D:\…\python.exe` ⇒ `GOT=[3.3.1.dev79]`。
即这是一个**假红**（合法配置被判失败），不会造成假绿 —— 但仍然是 bug。

**修法**：不用 `for/f` + `findstr`，改成让 python 自己报版本并按 rc 判定：
`"%VPY%" -c "import importlib.metadata as m,sys;v=m.version('aqtinstall');print('[INFO] aqtinstall version:',v,…);sys.exit(0 if v=='3.3.1.dev79' else 3)"`，
不匹配走新的 `:version_mismatch`（rc=11）。两种路径形态都实测 rc=0 且版本正确；
再用修好的脚本对 `MMDM_QT_OUT=<…>\.dsh\qt-probe2` 做了一次**完整从零安装**（`build/logs/fetch_qt-probe2.log`）：

```
[INFO] aqtinstall version: 3.3.1.dev79 (pinned git+7e5a5c3d95cf962cfc2f36c86ffa0d2c07f1a0d4)
INFO    : Finished installation
[OK] Qt 校验通过：D:/…/.dsh/qt-probe2/6.11.2/msvc2022_64（Qt 6.11.2 / win64_msvc2022_64 / archives=['qtbase'] /
     aqtinstall git+7e5a5c3d95cf (=3.3.1.dev79) / 13 个文件逐字节一致 / 许可正文 2 份 sha256 一致）
[OK] Qt 6.11.2 win64_msvc2022_64 archives=qtbase installed at D:/…/.dsh/qt-probe2\6.11.2\msvc2022_64   (rc=0)
```

这一次同时验证了同一次提交里另外两处修复：`mkdir %QT_OUT%\downloads`（第一次探针正是死在缺这个目录，
curl 报 `(23) client returned ERROR on write`）与 `pushd %QT_OUT%`（`aqtinstall.log` 不再落在仓库根：
修完仓库根干净、日志落在安装树里）。两个探针安装目录在验证后已删除，只留日志。
