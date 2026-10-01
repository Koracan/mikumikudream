# 便携包：一条命令产出解压即用的 .zip

## 一条命令

    set MMDM_QT_ROOT=<Qt 安装根>
    cmd //c "tools\pack.bat"

三件事缺一步都不产出 zip：① 校验嵌入 CPython 的 pin（`tools/verify_python_pin.py`）；② 建一次便携构建到 `build\portable-build\`（`MMDM_BUILD_DIR` + `MMDM_PORTABLE_BUILD=ON`，走 `tools\build.bat`）；③ 组装 + 判（判据是 `tools/check_portable.py`）+ 打 zip（`tools/pack_portable.py`）。

只建不打包（给判据 / 测试预热）：`cmd //c "tools\pack.bat" --build-only`

产物：

    build\dist\MikuMikuDream-0.1.0-win64-portable.zip              发布物
    build\dist\MikuMikuDream-0.1.0-win64-portable.build-info.json  生成时间等（不进包）
    build\dist\stage\MikuMikuDream-0.1.0-win64-portable\          暂存（解开的包树）

`build/**` 被 `.gitignore` 覆盖（打包脚本自己用 `git check-ignore` 判一次）。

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
    README.txt              面向用户

## 逐字节可复现

`tools/portable_common.py` 的 `write_zip` 钉死四件事：文件顺序 = 按路径排序；mtime = 常量 1980-01-01 00:00:00；压缩级别 = deflate 9；zip 元数据（`create_system = 0`、`external_attr = 0`、不加 extra field、不写目录条目）。生成时间不在包里：`generated_at` 住在包外的 `build-info.json` 里（清单里搜不到 `generated_at` / `2026-`，有判据）。

## 依赖清单（每项都有判据）

- **Qt 6.11.2（qtbase）**：白名单在 `tools/portable_common.py` 的 `QT_DLL_WHITELIST` + `QT_PLUGIN_WHITELIST`（4 个运行库 + 10 个插件）。取候选用 `windeployqt --dry-run --list relative`（实测列 14 条），然后双向核对：白名单里每一条要么在候选里、要么在 `QT_EXTRA` 里有理由；它列的每一条要么在白名单里、要么在 `QT_DROPPED` 里有理由（多余一条就红）。不收 `sqldrivers/`、`translations/`、`dxcompiler.dll`、`d3dcompiler_47.dll`、一切 Qt debug DLL。Qt 版本由 `tools/verify_qt.py` 判（读安装记录并核每个必需文件的 sha256），打包时调用它。`platforms/qoffscreen.dll` 必须在白名单里并写明理由（GUI 在 `QT_QPA_PLATFORM` 为空时自己设 offscreen，只收 qwindows 的包起不来）。
- **CPython 3.14.6**：官方 Windows embeddable 包（python.org），sha256 `df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c`（12,570,832 字节），取自 https://www.python.org/ftp/python/3.14.6/ 。取回：`cmd //c "tools\fetch_python_embed.bat"`。版本 = `tools/verify_python_pin.py` 的 `PIN_VERSION`。
- **VC++ 运行库**：MSVCP140.dll / MSVCP140_1.dll / MSVCP140_2.dll / VCRUNTIME140.dll / VCRUNTIME140_1.dll，取自 `[VS]\VC\Redist\MSVC\<工具集版本>\x64\Microsoft.VC*CRT\`。版本规则：不旧于工具集（主版本相同、次版本不低于），判据是运行库自己的 VERSIONINFO 与工具集目录名对账；全包 `vcruntime*.dll` 每个名字恰好一份（embeddable 包自带的那一份按版本去重删掉）。`tools/deploy_crt.py` 每次打包都重新读工具集版本并判版本规则。来源写进包内 `manifest.json` 的 crt 一节，用相对形态（`<Redist>/x64/Microsoft.VC145.CRT/<文件>`）—— 构建机的绝对路径不许进包。

分发依据：https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files —— 可分发文件只限 `[VS]\VC\redist` 下那一份、不许修改、不许带 `debug_nonredist`；同一条规则允许 app-local 部署。我们**没有安装器**，所以这些 DLL 的维护与安全更新由发布者承担：换工具链就要重新取一份，重新跑一次打包与净化环境验收。若将来许可收紧：如实改成「要求用户安装 VC++ Redistributable」，写进包内说明与本文件，不许假装便携。

## 便携数据落在哪

- 解到**可写**的位置 ⇒ 数据就在 exe 旁：`config/` `projects/` `cache/`。
- 解到**不可写**的位置（Program Files、只读介质）⇒ 自动落到 `%LOCALAPPDATA%\MikuMikuDream`，并打一条**可见**的 `[WARN]`；不崩（rc 仍是 0）。
- 判据出口：`mmdm.exe --data-dir` —— 打印模式 / 数据根 / 三个子目录 / 为什么，并真的把目录建出来。
- 逃生口：`$MMDM_DATA_DIR`（直接指定数据根）与 `$MMDM_DATA_MODE=portable|user`（强制某一条路）。

## 净化环境验收（本地就能跑，不需要第二台干净机器）

    <python> tests/run_all.py --pattern "test_06_portable_package.py" --mmdm build\mmdm.exe

那批用例自己会：把 zip 解到**仓库外**、剥掉 PATH 上的 Qt/Python、清空所有 `MMDM_*` 变量、cwd 定在干净区，然后跑：

- CLI：`--version` / `--python-info`（必须说 `python home source: portable`）/ `--data-dir`（数据根 = 解压位置）；
- 一次**完整烘焙**：把 `assets/fixtures/single-body-drop.{pmx,vmd}` 拷到仓库外再喂给包里的 `mmdm.exe bake ...`，产物落仓库外，并核对它的 manifest 里没有仓库路径；
- GUI：`--smoke-test`（整棵控件树，13/13）+ `--screenshot 640x480`（真的出图：PNG 的 IHDR 宽高等于请求的尺寸、颜色数 > 8、报告里 `nonblank=true`）；
- **窗口路径**（★ 票 06 ★）：解压出来的 `MikuMikuDream.exe` 跑 `--window-probe`，**真的** `QAction::trigger()` 那几个
  **菜单项** —— 导入 PMX → 导入 VMD → 擦洗 → 存工程 → 读工程 → 新建；判 ① 会话里有模型有动作且
  **活末帧 == 动作末帧**；② 擦洗 ⇒ **要上传的那批字节的 sha256 变**；③ 工程文件 存 → 读 ⇒
  **同一帧同一批字节逐字相同**（外加：回到第 0 帧时指纹与第 0 帧那一份逐字相同）。输入
  （`assets/fixtures/single-body-drop.{pmx,vmd}`，按资产自己的清单核对 sha256）**从包外**带进去、
  cwd 在包外；跑不起来 / 某一步点名拒绝 ⇒ **红**（不是 skip）。

手工跑一遍：

    <python> tools\pack_portable.py --exe-dir build\portable-build
    <python> tools\check_portable.py --root build\dist\stage\MikuMikuDream-0.1.0-win64-portable

## 窗口路径也是打包门槛（★ 票 06 ★）

`tools\pack.bat` → `tools/pack_portable.py` 在**打 zip 之前**跑 `tools/check_portable.py` 的全部判据，
最后两条是"这棵树**点得动**吗"：

1. **窗口路径**：净化环境里真的走一遍上面那 8 条 op（`check_portable.check_window_path()`）；
2. **README 的那一节**：包内 `README.txt` 的"怎么把一个模型和一段动作装上（照着做）"与
   **包里那个二进制自己**报的 `app_actions()` 逐字一致（`check_portable.check_readme_walkthrough()`）。

⇒ 菜单没接上时**打不出包**（不是"先打出来、再等测试发现"）。单跑这两条：

    <python> tools\check_portable.py --root <包树> --no-dumpbin   # 全部判据（含窗口路径）
    <python> tools\check_portable.py --root <包树> --self-test    # 每条反证都在副本上真的跑一遍

窗口路径的 op 脚本（**唯一一份** = `check_portable.window_path_ops()`；顺序 = 对话框答案队列的消耗顺序）：

    trigger:mmdm_action_import_pmx_vmd   # 菜单：导入 PMX（答案队列 #1 = 包外那份 .pmx）
    trigger:mmdm_action_import_pmx_vmd   # 菜单：导入 VMD（#2 = 包外那份 .vmd）
    frame:<末帧的一半>                     # 擦洗（末帧 = 资产清单里那份动作的 key_frames 最大值）
    trigger:mmdm_action_save_project     # 菜单：保存工程（#3 = 包外的一个 .project.json）
    frame:0                              # 回到第 0 帧（指纹应当逐字回来）
    trigger:mmdm_action_open_project     # 菜单：打开工程（#4 = 同一个文件）
    frame:<末帧的一半>                     # 同一帧、同一批字节，必须逐字相同
    trigger:mmdm_action_new_project      # 菜单：新建工程（会话真的回到空）

**"菜单是死项"这件事再也过不去**：反证（票面 Comments 有原始输出）是把包里那个 exe 换成**注掉一处
connect** 的构建 ⇒ 探针点名那个菜单项、打包与验收当场红。

## 包内 README 的"怎么用"那一节是**生成**的（★ 票 06 ★）

它不是人写的：打包时跑一次**包里那个** `MikuMikuDream.exe --window-probe`，把 `app_actions()` 报出来的
那一串（稳定名 + 显示文本，★票 10★ 起 16 项；票 09 是 15 项）读回来，再从 `tools/portable_common.py` 的 `WALKTHROUGH_NOTES`
（**键是稳定名**，不是中文）取每一项的一句人话，拼成那一节。

* 于是"文档里写的名字"与"菜单里印的名字"是**同一份来源**，不可能漂成两份；
* 菜单里多一项而没有对应的一句话 ⇒ **打包红**（逼着人补文档）；那一节的形状只有一个实现
  （`portable_common.walkthrough_lines` / `readme_walkthrough`），生成与判据都走它。

## 反证

    <python> tools\python_embed.py --self-test      # 7 条（哈希/大小/缺件/版本/改名/._pth/显式指定坏路径）
    <python> tools\deploy_qt.py  --self-test        # 2 条（白名单多一个 / 候选没处去）
    <python> tools\deploy_crt.py --self-test        # 4 条（工具集更新 / 主版本不同 / 读不出工具集 / 同名两份）
    <python> tools\check_portable.py --root <包树> --self-test   # 10 条（缺 DLL/机器路径/改名/改字节/删 notices/多文件/缺标准库
                                                       # + 票 06 的两条：窗口路径那棵树的 exe 跑不起来必须红 /
                                                       #   README 那一节删掉一条必须红且点名那一项）

`tests/test_06_portable_package.py` 的 `TheCounterProofSetTest` 逐条先红后绿：① 删 `platforms/qwindows.dll` ⇒ 判据红并点名；② 把**开发构建**的 exe 换进包里 ⇒ 「包里没有构建机绝对路径」红；③ `python314.dll` 改名 ⇒ 红并点名；④ 换掉运行时版本（注入期望值）⇒ 与 pin 的一致性断言红，同时点名两个版本；⑤ 两次打包同哈希；改一字节不同哈希（`TheZipIsByteReproducibleTest`）；⑥ 删 `platforms/qoffscreen.dll` ⇒ 行为红（净化环境里的无头 GUI 起不来）；⑦ 把每个文件的 mtime 推后 ⇒ 必须仍然同哈希；⑧（票 06）从包内 `README.txt` 的那一节里删掉一条 ⇒ 判据红并点名**那一项**（文档说了、菜单里有没有，两边都要判）；⑨（票 06）把那个 exe 的 `platforms/qoffscreen.dll` 踩掉 ⇒ **窗口路径**那条判据红并点名（它真的把那棵树里的 exe 跑起来）。