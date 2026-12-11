# 便携包

## 0. 一条命令

    set MMDM_QT_ROOT=<Qt 安装根>      # Linux 上 mise run fetch_qt 之后就找得到，不用设
    mise run pack

`mise run pack` 先跑全部判据再打归档，判据不过就不出包 —— 坏包比没有包更坏。只建不打包用
`mise run portable-build`。构建目录、产物目录与全部默认值在 `mise.toml` 与 `tools/portable/pack_portable.py`。
产物（`build/**` 被 `.gitignore` 覆盖）：

    build\dist\MikuMikuDream-<版本>-<平台>-portable.<扩展名>   发布物
    build\dist\MikuMikuDream-<版本>-*.build-info.json          生成时间等（不进包）
    build\dist\stage\                                         暂存（解开的包树）

## 1. 包里该有什么

包本身是产品：包里多一份文件就是改了已有产物的语义。包内布局、Qt 与绑定的白名单、许可清单、随包文本表都只有
一份 —— `tools/portable/portable_common.py`；判据两向核（表里每条都要命中，包里每份文件都要有决定），加一份
随包文本就是在那张表里加一行。Qt 的候选由 `tools/runtime/deploy_qt.py` 自己造环境：起 `windeployqt` 的 `PATH`
只留 pin 的那一份 Qt 的 `bin`，不吃调用者机器上的。

Windows 的包内布局：三个程序、5 个 VC++ 运行库与 `python3XX.dll` 在包根，Qt 的 30 个 DLL 在 `lib/`，Qt 插件在
`plugins/` 下与应用自己的插件同住一层，`qml/` 在包根，CPython 整个在 `python/` 里（含那两个 DLL 与 `python.exe`），
`qt.conf` 两个平台都写（它指着 `lib/`、`plugins/`、`qml/`）。加载器只在 exe 旁边找，所以便携构建的两个 exe 在应用
清单里声明对 `lib` 与 `python` 两个私有程序集的依赖，`lib/lib.manifest` 与 `python/python.manifest` 由打包器生成、
逐条列出加载器可以从那个目录里解析的名字；依赖两侧都不写 `processorArchitecture`（写一侧就 14001）。这两个目录名
是承重的：改它要同时改 `cmake/mmdm_common.cmake` 里那两次 `mmdm_attach_package_dependencies` 的参数与打包器写的
那两份清单。构建树里那两份便携 exe 因此起不来（那里没有 `lib/` 与 `python/`），打包器读出口时跑的是暂存树里那一份。
决定与被否掉的替代见 `docs/adr/0030`。

## 2. 随包的文档是生成的

两份（给 agent 的 `docs/SKILL.md`、控制端口 `docs/CONTROL-PORT.md`）都是打包时从刚构建出来的窗口程序
`--api-json` 渲染的，同一趟、同一个出口；散文源与渲染器并排在 `tools/package_docs/`，名字与数字都由出口注入，
散文里没有一行表。`SKILL.md` 的算子清单一条一行：可见算子的名字，加它自己那句话的第一个分句，还超长就截到词
边界；判据逐条对导出（名字集合、顺序、每一行的摘要）。算子怎么调、写什么、答案什么形状不进文本：
`help(mmdm.ops.<名字>)` 给。内部算子不随包，它们就是 `--api-json` 里 `visible` 为 false 的那些。

随包的 `python_scripts/mmdm/ops.pyi` 不走这条路：同一个生成器在程序里造 `mmdm.ops`，`--python-stub` 打印它的
stub 形态（同一份签名、函数体为空），包里那份就是这些字节。它旁边那个空的 `py.typed` 是 PEP 561 的标记：
有了它，检查器才会把这份 stub 当真。

## 3. 每种语言一份 README

语言集合的唯一来源是包内 `i18n/catalog.tsv` 的第二列（第一次出现的语言即 `README.txt` 那一种）。散文按语言放
在 `i18n/readme_prose[.<lang>].txt`，打包时每种渲染一次，散文源不进包。缺一份、多一份、`{{action:…}}` 在目录里
没有那一列、标题不写 `%version` 或正文写死版本号，都直接打包红。不回落英文：回落就是两份 README 又变成同一份。

## 4. 逐字节可复现

归档的字节不取决于谁在哪台机器上打的：zip 的文件顺序、mtime、压缩级别与元数据钉在 `portable_common.py` 的
`write_archive`；exe 的字节在链接期就定下来（`/Brepro`，`cmake/mmdm_common.cmake`），构建时刻只进包外的
`build-info.json`。判据分两半：快档读构建图（每条 link.exe 的链接行都要带那个开关），全量档在探针目录里真链
两次比字节。

## 5. 净化环境验收

    <python> tests/run_all.py --tier full --pattern "test_11_portable_package.py|test_16_packaged_acceptance_extended.py" --mmdm build\mmdm.exe

那批用例把归档解到仓库外、剥掉 `PATH` 上的 Qt / Python、清空所有 `MMDM_*`、cwd 定在包外，然后判 CLI、GUI、
绑定、stub 解释器、窗口路径、控制端口与无窗口宿主。反证走另一条路：改坏包、不改判据，每条都必须红并点名改坏
的是哪一样（`tools/portable/check_portable.py --root <包树> --self-test` 是同一批反证的入口）。

## 6. 便携数据落在哪

- 解到可写的位置，数据就在 exe 旁；解到不可写的位置（Program Files、只读介质）落到
  `%LOCALAPPDATA%\MikuMikuDream`、发一条可见的 `[WARN]`，rc 仍是 0。
- 打印模式、数据根、四个子目录与为什么是这一处：`mmdm.exe --data-dir`。逃生口是 `$MMDM_DATA_DIR` 与
  `$MMDM_DATA_MODE`。

## 7. 依赖与它们的义务

- Qt 与绑定：pin、白名单、许可与剪裁各只有一份（`tools/runtime/` 与 `portable_common.py`）。Qt 是 LGPL-3.0-only：
  正文与源码获取途径随包。
- CPython：embeddable 3.14 那个 zip，身份是它自己的 sha256。包内解释器关掉用户站，机器上装了什么都不会被它
  import 到。
- VC++ 运行库：Windows app-local 部署（取自 `VC\redist`，不许修改），全包每个名字恰好一份。没有安装器，所以换
  工具链就要重新取一份、重跑打包与净化验收。Linux 不塞运行库：那一份属于发行版。
- Linux 的底线：glibc、libstdc++、libxcb-*、libxkbcommon-x11、libxcb-cursor0、fontconfig/freetype、libGL，以及
  ICU 74（nanoem 用系统那份；Qt 自带 ICU 73 随包走，两条 ABI 互不相干）。

## 8. 发布

`release` 工作流只有手动触发一条路：输入的 `v<版本>` 必须等于顶层 `CMakeLists.txt` 的 `project(... VERSION ...)`，
不等就在第一步红；Windows 与 Linux 各自出包、各跑 `full` 与 `self-test` 两档，两边都绿才把两个归档挂到同名
GitHub Release 上。跑在 `ubuntu-24.04` 而不是 `ubuntu-latest` 是有意的：归档承诺的发行版底线就是那一档的 glibc
与 ICU。
