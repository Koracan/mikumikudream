# 便携包：一条命令产出解压即用的 .zip

## 一条命令

    set MMDM_QT_ROOT=<Qt 安装根>
    mise run pack

三件事缺一步都不产出 zip：① 校验嵌入 CPython 的 pin（`tools/verify_python_pin.py`）；② 建一次便携构建到 `build\portable-build\`（`MMDM_BUILD_DIR` + `MMDM_PORTABLE_BUILD=ON`，走 `mise run build`）；③ 组装 + 判（判据是 `tools/check_portable.py`）+ 打 zip（`tools/pack_portable.py`）。

只建不打包（给判据 / 测试预热）：`mise run portable-build`

产物：

    build\dist\MikuMikuDream-0.1.0-win64-portable.zip              发布物
    build\dist\MikuMikuDream-0.1.0-win64-portable.build-info.json  生成时间等（不进包）
    build\dist\stage\MikuMikuDream-0.1.0-win64-portable\          暂存（解开的包树）

`build/**` 被 `.gitignore` 覆盖（打包脚本自己用 `git check-ignore` 判一次）。

**这份包本身是产品**：它的必需项就是下面这张布局表，包判据（`tools/check_portable.py`）逐条核它。
包内多一份文件**就是**改变已有产物语义：每加一份都要同步改这张布局表与部署白名单（`docs/PYTHON-API.md`、
`docs/SKILL.md`、`docs/CONTROL-PORT.md` 都是这样长出来的；白名单的两个方向都判）。

## 包内布局（必需项）

    MikuMikuDream.exe       GUI（用户双击的入口）
    mmdm.exe                CLI —— 不链 Qt（windeployqt 说它「不是 Qt 程序」，有判据）
    python314.dll python3.dll
    Qt6Core/Gui/Widgets/Network.dll
    platforms/qwindows.dll  platforms/qoffscreen.dll      真窗口 / 无头，两个都要
    styles/ imageformats/ generic/ tls/ networkinformation/   白名单里的插件
    MSVCP140*.dll VCRUNTIME140*.dll                        app-local 的 VC++ 运行库（全包只一份）
    python/                 python314.zip（标准库）、python314._pth、*.pyd、自带第三方 DLL 与 LICENSE.txt
    licenses/               许可与第三方声明
    manifest.json           每个文件的相对路径 + 大小 + sha256 + 组件
    README.txt              面向用户（目录里第一种语言；其余每种语言一份 README.<lang>.txt）
    i18n/catalog.tsv        界面文案目录（**按字节搬**，落在 <exe 目录>/i18n/ 里；tr() 按用户区域挑语言）
    docs/PYTHON-API.md      Python API 说明（**打包时从窗口那个程序的 --api-json 渲染**，见下）
    docs/SKILL.md           SKILL（**同一趟、同一个出口**渲染：指向 PYTHON-API.md 的行号指针，自己不含表）
    docs/CONTROL-PORT.md    控制端口协议说明（**同一趟、同一个出口**渲染；散文源在 tools/ 里，见下）

## 包内那三份文档都是**生成**的

`docs/` 下那三份（`PYTHON-API.md`、`SKILL.md`、`CONTROL-PORT.md`）都是**打包时**从**刚构建出来的窗口那个程序**
`MikuMikuDream.exe --api-json` 渲染的，而且是**同一趟、同一个出口**：读一次出口，渲染三份产物（SKILL 里的行号就是
对着同一趟渲染出来的那份 `PYTHON-API.md` 数的）。那份 Python API 说明的名字与表整段来自那个出口（注册表的机器
可读表面：版本 + 每个算子的名字 / 一句摘要 / 参数表 / 可见性 / 是否需要执行上下文 + 两层模块表面各自的入口、
四种拒绝与退出码语义），另加写死在 `tools/api_doc.py` 里的那几段散文（模块那一节、每条 entry 各自的用法
介绍与它那段示例、常规答案里有什么、两种预览）；控制端口那一份多一个**并排的散文源** `tools/control_port_prose.md`
（骨架那十节与出口给不出的那几句话；名字与数字整段由出口注入，散文里没有一行表、一个数字）。

- 每一份都是"渲染与判据共用一份形状"：那份 Python API 文档是 `tools/api_doc.py` 的 `api_doc_text(payload)` /
  `api_doc_problems(payload, text)`（少一节 / 多一节 / 少一个参数 / 少一条 entry 的用法介绍都红并点名是哪一条）；
  SKILL 是
  `tools/skill_doc.py` 的 `skill_doc_problems(...)`（指针双向）；控制端口那份是 `tools/control_port_doc.py`
  的 `control_port_doc_problems(payload, text)`（集合与逐条摘要双向）。
- **逐字节可复现**：没有生成时间、没有绝对路径、行尾恒 LF。
- 三份都进**包内清单**（`files[]` 与 `text_files[]`，含大小与 sha256）与**部署白名单的双向核对**
  （`check_portable.check_text_files`：白名单里有而包里没有 = 红，包里有而白名单里没有 = 红，每一条都要有理由）。
  放法、清单组件、白名单条目与必需项判据都读 `tools/portable_common.py` 的 `PACKAGE_TEXT_FILES` ——
  **加一份随包文本只在那张表里加一行**；包内那一份与渲染结果逐字节相同、含 CR 即红那几条在
  `check_portable.check_api_doc` / `check_skill_doc` / `check_control_port_doc`（判据在
  `tests/test_84b_packaged_api_doc.py`）。
- 行尾规则住在**暂存根**的那份 `.gitattributes` 上（`* text eol=lf`，不做仓库根通配；见 ADR-0016），
  判据用 `git check-attr text eol -- <包内那份文件>` 核它读到的是 `text=set` / `eol=lf`；
  规则载体**不进包**（它管的是暂存树，不是给用户的字节）。

单跑那几条判据：

    <python> tools\check_portable.py --root <包树>     # 全部判据里就包含它们

## 包里每一种语言各一份 README

界面文案按**用户的区域**选语言。包里每一种语言都要各渲染一份 README，而「有哪几种语言」
只有一个来源：**包内那份语言目录**（`i18n/catalog.tsv`，它的第一行声明了自己的形状：`#` 开头是注释、
空行忽略、数据行是 `key<TAB>lang<TAB>text`，第 2 个字段是语言）：

- 语言是**每次渲染的显式参数**（`render_env(language)`）：不点名就渲染 ⇒ 那份字节会跟着构建机的
  区域走，`render_env()` 宁可抛也不替调用方猜一种。共享的净化环境里**一个语言 / 区域都不留**。
- 语言顺序取目录里**第一次出现**的顺序，所以「哪一种语言的 README 叫 `README.txt`」也是目录说了算；
  其余按 `README.<lang>.txt` 分开。目录不在、或有一行不像数据行 ⇒ **打包红**（点名路径 / 行号）。
- 菜单名是按语言从那份目录里取的，所以打包时**先把目录搬进暂存目录再读菜单清单**
  （否则 `tr()` 回落成 key，README 的菜单那一节会印一串 key）。
- 判据 `tools/check_portable.py` 的 `check_readmes()`：**语言集合两向**（少渲染一种 / 多渲染一种都红并
  点名那种语言）+ 每一份与**用同一种语言**读回来的菜单清单逐字一致。
- README 的**散文**（每一节的标题、每一句说明、每一条人话）住在**同一个目录**里，按语言取
  （`readme.*` 那一族 key）：那一句在**每一种语言**下都要有 ⇒ 缺一列**打包红**，不回落英文
  （回落就等于两份 README 又变成同一份）。范围与判据见下面「README 的「按语言」范围」。

## 那份界面文案目录自己也要随包走

`i18n/catalog.tsv` 是**按字节搬**进包的（`PACKAGE_TEXT_FILES` 里 `origin="repo:…"` 那一族），它落���
`<exe 目录>/i18n/catalog.tsv` —— 那正是 `tr()` 找它的地方。不带它窗口里每个菜单项都会变成 key。

- 行尾规则有**两条，各管一棵树**：仓库里那一份由 `i18n/.gitattributes` 管，暂存区里那一份由打包器
  写在**暂存根**的那份 `.gitattributes` 管（`* text eol=lf`，不做仓库根通配）。两份的 sha 相同
  （搬的是字节），而它们的字节都被 `manifest.json` 记着，所以两边都要有确定的规则。
- 判据 `tools/test_84b_packaged_api_doc.py`：包里那一份与仓库里那一份逐字节相同、`tr()` 找得到它、
  它在包内清单与部署白名单里各有一条（带理由）、两棵树的行尾规则都确定。

## 逐字节可复现

`tools/portable_common.py` 的 `write_zip` 钉死四件事：文件顺序 = 按路径排序；mtime = 常量 1980-01-01 00:00:00；压缩级别 = deflate 9；zip 元数据（`create_system = 0`、`external_attr = 0`、不加 extra field、不写目录条目）。生成时间不在包里：`generated_at` 住在包外的 `build-info.json` 里（清单里搜不到 `generated_at` / `2026-`，有判据）。

### exe 的字节在**链接期**就定下来了

链接器默认把构建时刻写进 PE 头：同一份源码、同一批目标文件，再链一次会得到**不同的 exe**。
我们自己的可执行 target 全部带 MSVC 的 `/Brepro`（`cmake/mmdm_common.cmake` 的
`mmdm_apply_common_settings`），所以"再链一次"必须逐字节相同 —— 上面"重打一次逐位相同"
那条判据要真的成立，先得有这一条。

自己验一遍（只删 exe，不重编译；两个 sha256 必须相同）：

    del build\mmdm.exe && mise run build && sha256sum build\mmdm.exe
    del build\mmdm.exe && mise run build && sha256sum build\mmdm.exe

判据分两半：快档的**形状臂**读构建系统生成的那张图（`tests/test_85_link_determinism_flag.py`：
每条 link.exe 的链接行都要带那个开关）；全量档的**重链臂**真的链两次比字节
（`tests/test_86_deterministic_relink.py`，在探针构建目录里跑，不碰 `build\` 与
`build\portable-build\`）。

## 依赖清单（每项都有判据）

- **Qt 6.11.2（qtbase）**：白名单在 `tools/portable_common.py` 的 `QT_DLL_WHITELIST` + `QT_PLUGIN_WHITELIST`（逐文件列）。取候选用 `windeployqt --dry-run --list relative`，**环境由 `tools/deploy_qt.py` 的 `windeployqt_env()` 自己给：PATH 只留 pin 的那一份 Qt 的 `bin`，不继承调用者的** —— windeployqt 靠 PATH 解析依赖，吃调用者的 PATH 会让候选清单**随机器变**（本机实测 13 / 14 / 15 三种；那多出来的 `dxcompiler.dll` 甚至不是 pin 的那一份 Qt 带出来的，是 windeployqt 在 PATH 上的另一份 Qt / Windows SDK 里找到的）。然后双向核对：白名单里每一条要么在候选里、要么在 `QT_EXTRA` 里有理由；它列的每一条要么在白名单里、要么在 `QT_DROPPED` 里有理由（多余一条就红）。不收 `sqldrivers/`、`translations/`、`dxcompiler.dll`、`d3dcompiler_47.dll`、一切 Qt debug DLL。Qt 版本由 `tools/verify_qt.py` 判（读安装记录并核每个必需文件的 sha256），打包时调用它。`platforms/qoffscreen.dll` 必须在白名单里并写明理由（GUI 在 `QT_QPA_PLATFORM` 为空时自己设 offscreen，只收 qwindows 的包起不来）。
- **CPython（兼容性 pin = `3.14` 系列）**：判据是**系列**（major.minor）—— 嵌入那份运行时的 ABI 与标准库形状由它决定，pin 的唯一来源是 `tools/verify_python_pin.py` 的 `PIN_SERIES`；**同一系列里换 patch 放行**（报告里照原样打出实际解释器的完整版本，那是事实）。
- **我们随附的那一份（事实）= CPython 3.14.6**：官方 Windows embeddable 包（python.org），归档名 `python-3.14.6-embed-amd64.zip`，sha256 `df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c`（12,570,832 字节），取自 https://www.python.org/ftp/python/3.14.6/ 。取回：`mise run fetch_python_embed`。**这一份是事实，不是 pin**：它的身份是这把 sha256（`tools/python_embed.py` 的 `SHIPPED_VERSION` / `PUBLISHED_SHA256`）—— 发布物的可复现性靠它自己的哈希，不靠 pin。
- **VC++ 运行库**：MSVCP140.dll / MSVCP140_1.dll / MSVCP140_2.dll / VCRUNTIME140.dll / VCRUNTIME140_1.dll，取自 `[VS]\VC\Redist\MSVC\<工具集版本>\x64\Microsoft.VC*CRT\`。版本规则：不旧于工具集（主版本相同、次版本不低于），判据是运行库自己的 VERSIONINFO 与工具集目录名对账；全包 `vcruntime*.dll` 每个名字恰好一份（embeddable 包自带的那一份按版本去重删掉）。`tools/deploy_crt.py` 每次打包都重新读工具集版本并判版本规则。来源写进包内 `manifest.json` 的 crt 一节，用相对形态（`<Redist>/x64/Microsoft.VC145.CRT/<文件>`）—— 构建机的绝对路径不许进包。

分发依据：https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files —— 可分发文件只限 `[VS]\VC\redist` 下那一份、不许修改、不许带 `debug_nonredist`；同一条规则允许 app-local 部署。我们**没有安装器**，所以这些 DLL 的维护与安全更新由发布者承担：换工具链就要重新取一份，重新跑一次打包与净化环境验收。若将来许可收紧：如实改成「要求用户安装 VC++ Redistributable」，写进包内说明与本文件，不许假装便携。

## 便携数据落在哪

- 解到**可写**的位置 ⇒ 数据就在 exe 旁：`config/` `projects/` `cache/`。
- 解到**不可写**的位置（Program Files、只读介质）⇒ 自动落到 `%LOCALAPPDATA%\MikuMikuDream`，并打一条**可见**的 `[WARN]`；不崩（rc 仍是 0）。
- 判据出口：`mmdm.exe --data-dir` —— 打印模式 / 数据根 / 三个子目录 / 为什么，并真的把目录建出来。
- 逃生口：`$MMDM_DATA_DIR`（直接指定数据根）与 `$MMDM_DATA_MODE=portable|user`（强制某一条路）。
- `config/` 里还住着控制端口那两份：`control-port`（偏好开关，一行 `on` / `off`，不在 = 默认开）与
  `control-port.json`（GUI 起来时写的：端口号、绑定地址、pid、三条限额；窗口正常关掉时删掉，
  崩了会留下，它里面记着 pid）。读法：端口号在**状态栏**、**启动那一行 stdout** 与这个文件三处，
  三处是同一个数字。判据：`tests/test_92_control_port.py`。

## 净化环境验收（本地就能跑，不需要第二台干净机器）

    <python> tests/run_all.py --tier full --pattern "test_06_portable_package.py|test_15_packaged_acceptance_extended.py" --mmdm build\mmdm.exe

那批用例自己会：把 zip 解到**仓库外**、剥掉 PATH 上的 Qt/Python、清空所有 `MMDM_*` 变量、cwd 定在干净区，然后跑：

- CLI：`--version` / `--python-info`（必须说 `python home source: portable`）/ `--data-dir`（数据根 = 解压位置）；
- 一次**完整烘焙**：把 `assets/fixtures/single-body-drop.{pmx,vmd}` 拷到仓库外再喂给包里的 `mmdm.exe bake ...`，产物落仓库外，并核对它的 manifest 里没有仓库路径；
- GUI：`--smoke-test`（整棵控件树）+ `--screenshot 640x480`（真的出图：PNG 的 IHDR 宽高等于请求的尺寸、颜色数 > 8、报告里 `nonblank=true`）；
- **窗口路径**：解压出来的 `MikuMikuDream.exe` 跑 `window_probe --op ...`（**新入口名**，不是旧的
  `--window-probe` 形态 —— 旧形态那个二进制已经点名拒绝了），**真的** `QAction::trigger()` 那几个
  **菜单项** —— 导入 PMX → 导入 VMD → 擦洗 → 存工程 → 读工程 → 新建；判 ① 会话里有模型有动作且
  **活末帧 == 动作末帧**；② 擦洗 ⇒ **要上传的那批字节的内容摘要变**（探针自己点名算出来的那 64 位）；
  ③ 工程文件 存 → 读 ⇒ **同一帧那批字节的内容摘要逐字相同**（外加：回到第 0 帧时与第 0 帧那一份逐字
  相同）。身份那一格（探针行上的 `upload=`）只判形状：它里面有两个只增的序号。输入
  （`assets/fixtures/single-body-drop.{pmx,vmd}`，按资产自己的清单核对 sha256）**从包外**带进去、
  cwd 在包外；跑不起来 / 某一步点名拒绝 ⇒ **红**（不是 skip）；
- **界面文案目录真的被读到了**（`check_catalog_rendering`）：**每种语言**各跑一次，窗口标题 /
  菜单标题 / 面板标题三处读数与**包内那份** `i18n/catalog.tsv` 里同一种语言的文本逐字相同，且
  **不是 key**（回落成 key 时红并点名是哪一格）；
- **控制端口在净化环境里真的连得上**（`check_control_port_in_purified_env`）：**不带任何 flag**
  起包里那个 GUI（"新装" = 没有偏好文件 ⇒ 默认开），读 stdout 那一行 `[PORT]`，用**只用标准库
  socket** 的客户端连上去、发一条 `{"op":"status"}`、收一条 JSON 响应；端口号永远是**产品报的
  那个**，判据从不假定某个固定端口是空的。偏好开关那一档（`check_control_port_preference_off`）
  先原样开一次证明那个号上**确实有人在听**，再把 `config/control-port` 写成 `off` 重开一次，断言
  那一行明说 `listening=0` 并点名是那份偏好文件决定的，且连那个号**真的被拒绝**（看得见的失败）。
  两族都跑**包的一份副本**（净化环境里没有 `MMDM_DATA_DIR`，数据根跟着 exe 走 —— 就地跑会在包里
  写下运行期文件，那是判据改了被它判的东西）。

判据里那几条的反证都改坏**包**（不是改判据自己）：删包内文档、删/掏空包内那份文案目录、把包里那个
GUI 换成 CLI、在数据根里预置一份 `control-port = off`。每一条都必须红并点名改坏的是哪一样，
复原之后转绿 —— `tests/test_15_packaged_acceptance_extended.py` 的 `TheCounterProofSetTest`。

### README 的「按语言」范围：整份（票 02 起）

包里每种语言一份 README，**整份都按语言**：菜单名与每一句说明、每一节的标题都从包内那份界面文案目录
（`i18n/catalog.tsv`）的**这一种语言**那一列取 —— 与窗口里的界面文本**同一份来源**。散文是**翻译**过
的，不是两份同名的中文副本。`check_readme_language_scope` 把这件事变成可判的事实：目录里每一条
`readme.*` 在**这一种语言**下的句子都要在这一份里出现（少一节 / 少一句 ⇒ 红），而**另一列**的那一句
不许出现（两份 README 长得一样正是它要挡住的病）。缺一列**不回落英文** ⇒ 打包红
（`readme_language_problems()`）：包里一种语言一份，回落就等于两份形同虚设。
README 那一族 key 与动作清单 / 端口那份契约的双向对死在 `tests/test_82_i18n_catalog.py`。

手工跑一遍：

    <python> tools\pack_portable.py --exe-dir build\portable-build
    <python> tools\check_portable.py --root build\dist\stage\MikuMikuDream-0.1.0-win64-portable

## 窗口路径、界面文案与控制端口也都是打包门槛

`mise run pack` → `tools/pack_portable.py` 在**打 zip 之前**跑 `tools/check_portable.py` 的全部判据，
最后几条是"这棵树**用得起来**吗"（都要真的起包里那个 exe）：

1. **窗口路径**：净化环境里真的走一遍上面那 8 条 op（`check_portable.check_window_path()`）；
2. **README 的那一节**：包内每一份语言版的 README 里"怎么把一个模型和一段动作装上（照着做）"与
   **包里那个二进制自己**用**同一种语言**报的 `app_actions()` 逐字一致
   （`check_portable.check_readmes()` / `check_readme_walkthrough()`），以及**按语言的范围**
   （`check_readme_language_scope()`，见上一节）；
3. **新入口名**：那条 op 脚本走的是 `MikuMikuDream.exe window_probe ...`（**入口名**），旧的
   `--window-probe` 形态必须被那个二进制**点名拒绝**（`check_window_path_entry_name()`）；
4. **界面文案目录真的被读到了**：每种语言各一次，窗口标题 / 菜单 / 面板标题三处读数 = 包内那份
   `i18n/catalog.tsv` 的文本（不是 key）（`check_catalog_rendering()`）；
5. **控制端口**：净化环境里默认开、连得上、跑得通一条请求（`check_control_port_in_purified_env()`）；
   偏好开关 off 之后连不上是**看得见的失败**（`check_control_port_preference_off()`）；
6. **命令行那台宿主**：净化环境里 `mmdm.exe --session start` 起一台后台宿主、经控制端口读一次
   会话（含把包外带进来的一个测试样机装进去：装载前后那块会话读数的差）、`--session stop`
   （不带端口号）把它收掉 —— 端口不再答应、那份端口文件不在了
   （`check_the_windowless_host_in_a_purified_env()`）。**没有窗口也要一个会话**这条路在包里同样成立，
   与上面那条窗口路径判的是两台不同的宿主。

⇒ 菜单没接上、或者解压出来连不上的话**打不出包**（不是"先打出来、再等测试发现"）。单跑这几条：

    <python> tools\check_portable.py --root <包树> --no-dumpbin   # 全部判据（含窗口路径）
    <python> tools\check_portable.py --root <包树> --self-test    # 每条反证都在副本上真的跑一遍

窗口路径的 op 脚本（**唯一一份** = `check_portable.window_path_ops()`；顺序 = 对话框答案队列的消耗顺序）：

    trigger:mmdm_action_import_pmx       # 菜单：导入 PMX 模型（答案队列 #1 = 包外那份 .pmx）
    trigger:mmdm_action_import_vmd       # 菜单：导入 VMD 动作（#2 = 包外那份 .vmd）
    frame:<末帧的一半>                     # 擦洗（末帧 = 资产清单里那份动作的 key_frames 最大值）
    trigger:mmdm_action_save_project     # 菜单：保存工程（#3 = 包外的一个 .project.json）
    frame:0                              # 回到第 0 帧（那一批的内容摘要应当逐字回来）
    trigger:mmdm_action_open_project     # 菜单：打开工程（#4 = 同一个文件）
    frame:<末帧的一半>                     # 同一帧、同一批字节的内容摘要，必须逐字相同
    trigger:mmdm_action_new_project      # 菜单：新建工程（会话真的回到空）

**"菜单是死项"这件事再也过不去**：反证（票面 Comments 有原始输出）是把包里那个 exe 换成**注掉一处
connect** 的构建 ⇒ 探针点名那个菜单项、打包与验收当场红。

## 包内 README 的"怎么用"那一节是**生成**的

它不是人写的：打包时跑一次**包里那个** `MikuMikuDream.exe window_probe`，把 `app_actions()` 报出来的
那一串（稳定名 + 显示文本）读回来，每一项的一句人话从**界面文案目录** `i18n/catalog.tsv` 的
`readme.walkthrough.note.<稳定名去掉 mmdm_action_ 后缀>` 取（**键是稳定名**，不是中文），拼成那一节。

* 于是"文档里写的名字"与"菜单里印的名字"是**同一份来源**，不可能漂成两份；
* 目录里多一项而没有对应的那句话（或者反过来）⇒ **打包红**（逼着人补文档）；那一节的形状只有一个实现
  （`portable_common.walkthrough_lines` / `readme_walkthrough`），生成与判据都走它。

## 反证

每条反证都由脚本自己造坏输入、真的跑一遍（清单的唯一来源是脚本本身）：

    <python> tools\python_embed.py --self-test
    <python> tools\deploy_qt.py  --self-test
    <python> tools\deploy_crt.py --self-test
    <python> tools\check_portable.py --root <包树> --self-test   # 含窗口路径那棵树 / README 那一节

`tests/test_06_portable_package.py` 的 `TheCounterProofSetTest` 逐条先红后绿（缺 DLL / 开发构建的 exe 混进包 /
改名 / 版本不符 / 同哈希 / 缺 qoffscreen / mtime 推后仍同哈希 / README 那一节删掉一条 / 窗口路径的 exe 起不来 /
把包副本数据根的 `config` 那一格堵住（宿主写不了它那份端口文件）⇒ 每条都必须红并点名）；
**明细以该文件为准**。