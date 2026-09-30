# 便携包：一条命令产出解压即用的 .zip

（本文档刻意不写反引号：见 .scratch/portable-zip/issues/11 的 Comments。）

面向用户的那一份在**包内**（README.txt，由打包脚本生成）。这里写的是**怎么重建、怎么判、
数字是多少**。

## 一条命令

    set MMDM_QT_ROOT=<Qt 安装根>
    cmd //c "tools\pack.bat"

它做三件事，缺一步都不产出 zip：

1. 校验嵌入 CPython 的 pin（tools/verify_python_pin.py）；
2. 建一次**便携构建**到 build\portable-build\（MMDM_BUILD_DIR + MMDM_PORTABLE_BUILD=ON，
   走 tools\build.bat）—— 那一次构建不烘构建机绝对路径，见 docs/adr/0015；
3. 组装 + **判** + 打 zip（tools/pack_portable.py，判据是 tools/check_portable.py）。

只建不打包（给判据/测试预热）：

    cmd //c "tools\pack.bat" --build-only

产物：

    build\dist\MikuMikuDream-0.1.0-win64-portable.zip             ← 发布物
    build\dist\MikuMikuDream-0.1.0-win64-portable.build-info.json ← 生成时间等（**不进包**）
    build\dist\stage\MikuMikuDream-0.1.0-win64-portable\          ← 暂存（解开的包树）

build/** 被 .gitignore 覆盖（打包脚本自己用 git check-ignore 判一次），所以产物不会被误提交。

## 包内布局

    MikuMikuDream-0.1.0-win64-portable/
      MikuMikuDream.exe       GUI（用户双击的那个入口）
      mmdm.exe                CLI —— **不链 Qt**（windeployqt 说它「不是 Qt 程序」，有判据）
      python314.dll python3.dll        CPython 的运行库：必须在 exe 旁（导入项）
      Qt6Core/Gui/Widgets/Network.dll  Qt 运行库
      platforms/{qwindows,qoffscreen}.dll   真窗口 / 无头，**两个都要**
      styles/ imageformats/ generic/ tls/ networkinformation/  白名单里的插件
      MSVCP140*.dll VCRUNTIME140*.dll  app-local 的 VC++ 运行库（全包只一份）
      python/                 官方 embeddable 运行时的其余部分：python314.zip（标准库）、
                              python314._pth、*.pyd、它自带的第三方 DLL 与 LICENSE.txt
      licenses/               许可与第三方声明（见下）
      manifest.json           包内清单：每个文件的相对路径 + 大小 + sha256 + 组件
      README.txt              面向用户

## 体积账（2026-09-30 本机实测，在**使用点**重新量的）

    解开后合计 64,043,384 字节（61.1 MB）；zip 28,415,488 字节（27.1 MB）

    Qt 运行库（4 个 DLL）        28,158,688 B（26.9 MB）  ← 最大的一块
    python/                      17,433,927 B（16.6 MB）
    exe（两个）                    7,703,040 B（ 7.3 MB）  mmdm.exe 3,355,136 / MikuMikuDream.exe 4,347,904
    包根的 python314.dll+python3.dll 6,852,544 B（ 6.5 MB）
    Qt 插件（14 个）               2,561,584 B（ 2.4 MB）
    VC++ 运行库（5 个）            1,182,880 B（ 1.1 MB）
    licenses/                       129,546 B（ 0.1 MB）
    manifest.json + README.txt      ~9 KB

    zip 里 63 个条目 / 62 个文件 + manifest.json。

## 依赖清单（每一项都有判据）

* **Qt 6.11.2（qtbase）**：白名单在 tools/portable_common.py 的 QT_DLL_WHITELIST +
  QT_PLUGIN_WHITELIST（4 个运行库 + 10 个插件）。取候选用 windeployqt --dry-run --list relative
  （**实测**：它列 14 条），然后**双向**核对：白名单里每一条要么在它的候选里、要么在 QT_EXTRA 里
  有理由；它列的每一条要么在白名单里、要么在 QT_DROPPED 里有理由（多余一条就红）。
  不收：sqldrivers/、translations/、dxcompiler.dll、d3dcompiler_47.dll、一切 Qt 的 debug DLL。
  Qt 的版本由 tools/verify_qt.py 判（它读安装记录并核每个必需文件的 sha256），打包时**调用**它。
  ★ 实测踩到的坑 ★ windeployqt 只列 qwindows.dll，而本仓 GUI 在 QT_QPA_PLATFORM 为空时**自己**设
  offscreen（src/gui/main.cpp）。只收 qwindows 时这个包**起不来**
  （qt.qpa.plugin: Could not find the Qt platform plugin "offscreen"）⇒ platforms/qoffscreen.dll
  必须在白名单里，理由写在 QT_EXTRA。
* **CPython 3.14.6**：官方 Windows embeddable 包（python.org），sha256 df901e84a896ff1ee720ad03377e0c8d8c2244fda79808aeeaff6316df1cb75c
  （12,570,832 字节），
  取自 https://www.python.org/ftp/python/3.14.6/ ；同一个哈希在发布页
  https://www.python.org/downloads/release/python-3146/ 的下载表里公布（写哈希的地方也写了这条 URL）。取回：
  cmd //c "tools\fetch_python_embed.bat"。版本 = tools/verify_python_pin.py 的 PIN_VERSION。
* **VC++ 运行库**：MSVCP140.dll / MSVCP140_1.dll / MSVCP140_2.dll / VCRUNTIME140.dll /
  VCRUNTIME140_1.dll，取自已装 VS 的
  [VS]\VC\Redist\MSVC\<工具集版本>\x64\Microsoft.VC*CRT\（**本机实测**是 14.51.36231 ->
  Microsoft.VC145.CRT，**不是**票面写的 VC143：那个只存在于 14.44.35112 里，拿它配 14.51 的工具集
  就是拿旧运行库配新工具集）。版本规则：**不旧于**工具集（主版本相同、次版本不低于），判据是运行库
  自己的 VERSIONINFO 与工具集目录名对账。**全包 vcruntime*.dll 每个名字恰好一份**（embeddable 包
  自带 14.42 的那一份会被按版本去重删掉）。

## VC++ 运行库的分发依据（出处）

* https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files
  —— 可分发文件**只**限 [VS]\VC\redist 下那一份、**不许修改**、**不许**带 debug_nonredist；
  同一条规则允许 app-local 部署（把运行库放进应用自己的文件夹）。
* **许可见证的不确定处（如实记）**：VS 2026 / 14.51 专属的 REDIST 页面与 EULA 正文本轮没能取到
  （已知 VS 2017–2026 共用 v14 运行库文件）。因此以 %VCToolsRedistDir% 下**实际存在的那一份**为准，
  并把「来自哪个目录」连同版本与 sha256 一起写进包内 manifest.json 的 crt 一节
  （来源写成 <Redist>/x64/Microsoft.VC145.CRT/<文件> 这种**相对**形态 —— 构建机的绝对路径不许进包）。
* **接手责任**：我们**没有安装器**，所以这些 DLL 的维护与安全更新由**发布者**承担：换工具链就要
  重新取一份，重新跑一次打包与净化环境验收。这不是一句口头约定 —— tools/deploy_crt.py 每次打包都
  重新读工具集版本并判版本规则。
* 若将来许可收紧：如实改成「要求用户安装 VC++ Redistributable」，写进包内说明与本文件，
  **不许假装便携**。

## 便携数据落在哪

* 解到**可写**的位置 ⇒ 数据就在 exe 旁：config/ projects/ cache/。
* 解到**不可写**的位置（Program Files、只读介质）⇒ 自动落到 %LOCALAPPDATA%\MikuMikuDream，
  并且打一条**可见**的 [WARN]；**不崩**（rc 仍是 0）。
* 判据出口：mmdm.exe --data-dir —— 打印模式/数据根/三个子目录/为什么，并**真的把目录建出来**。
* 逃生口：$MMDM_DATA_DIR（直接指定数据根）与 $MMDM_DATA_MODE=portable|user（强制某一条路）。
  决定与理由见 docs/adr/0014。

## 怎么跑净化环境验收（本地就能跑，不需要第二台干净机器）

    <python> tests/run_all.py --pattern "test_06_portable_package.py" --mmdm build\mmdm.exe

那一批用例自己会：把 zip 解到**仓库外**、剥掉 PATH 上的 Qt/Python、清空所有 MMDM_* 变量、
cwd 定在干净区，然后跑

* CLI：--version / --python-info（必须说 python home source: portable）/ --data-dir（数据根 = 解压位置）
* 一次**完整烘焙**：把 assets/fixtures/single-body-drop.{pmx,vmd} **拷到仓库外**再喂给包里的
  mmdm.exe bake ...，产物落仓库外，并核对它的 manifest 里没有仓库路径
* GUI：--smoke-test（整棵控件树，13/13）+ --screenshot 640x480（**真的出图**：PNG 的 IHDR 宽高
  等于请求的尺寸、颜色数 > 8、报告里 nonblank=true）

手工跑一遍（看得见每一步）：

    <python> tools/pack_portable.py --exe-dir build\portable-build
    <python> tools/check_portable.py --root build\dist\stage\MikuMikuDream-0.1.0-win64-portable

## 怎么跑反证

    <python> tools/python_embed.py --self-test      # 7 条（哈希/大小/缺件/版本/改名/._pth/显式指定坏路径）
    <python> tools/deploy_qt.py  --self-test        # 2 条（白名单多一个 / 候选没处去）
    <python> tools/deploy_crt.py --self-test        # 4 条（工具集更新 / 主版本不同 / 读不出工具集 / 同名两份）
    <python> tools/check_portable.py --root <包树> --self-test   # 7 条（缺 DLL/机器路径/改名/改字节/删 notices/多文件/缺标准库）

票 10 的指定反证在 tests/test_06_portable_package.py 的 TheCounterProofSetTest 里，逐条先红后绿：

    ① 删 platforms/qwindows.dll            ⇒ 判据红并点名
    ② 把**开发构建**的 exe 换进包里         ⇒ 「包里没有构建机绝对路径」红（这就是"改回绝对路径"）
    ③ 把 python314.dll 改名                ⇒ 红并点名
    ④ 换掉运行时版本（注入期望值）          ⇒ 与 pin 的一致性断言红，同时点名两个版本
    ⑤ 两次打包同哈希；改一字节不同哈希      ⇒ 见 TheZipIsByteReproducibleTest
    ⑥ 删 platforms/qoffscreen.dll          ⇒ **行为**红：净化环境里的无头 GUI 起不来（不只是判据红）
    ⑦ 把每个文件的 mtime 推后              ⇒ **必须仍然同哈希**（"固定 mtime"真的生效）

## 逐字节可复现

zip 的四件事全钉死（tools/portable_common.py 的 write_zip）：文件顺序 = 按路径排序、mtime =
常量 1980-01-01 00:00:00（zip 格式能表示的最小时间）、压缩级别 = deflate 9、zip 元数据
（create_system = 0、external_attr = 0、不加 extra field、不写目录条目）。

**生成时间不在包里**：manifest.json 里任何字段都会改变 zip 的字节，所以 generated_at 住在包外的
build-info.json 里。这一条有判据（清单里搜不到 generated_at / 2026-）。

    zip 的 sha256（本机实测，2026-09-30）：854606b63a298ca54b2f0e2686f1c981d74bbfb4f9a787af2db20092ab5f89ad
