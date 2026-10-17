# 09: 净化环境的解压验收

**What to build:** 证明"解压即用"不是靠本机碰巧装了什么。

**Blocked by:** 06

**Status:** 已实施（落地记录见 Comments）

- [x] 把 zip 解到一个干净目录，**剥掉 PATH 上的 Qt/Python 目录、清空所有 `MMDM_*` 环境变量**，且 cwd 不在仓库内
- [x] CLI 侧：跑一遍自检与一次完整烘焙（用**包内**的资源），退出码为 0
- [x] GUI 侧：用既有的无头截图接口跑起来并**真的出图**（判"渲染出了东西"，不是"进程没崩"）
- [x] 断言：整个过程没有读取仓库内的任何路径（用路径审计或环境净化来判）
- [x] 反证：不解压、直接跑暂存目录里被改坏的副本 ⇒ 必须红（证明验收真的在判那份解压产物）

## Comments

**落地**：tests/portable_support.py（净化环境 + 解压 + 打包的共用支撑）、
tests/test_06_portable_package.py 的 TheCleanExtractAcceptanceTest。

**环境**：zip 解到 %TEMP%\mmdm-portable-accept（**仓库外**），env 只留 Windows 自己需要的那几个变量
（PATH = C:\Windows\system32;C:\Windows，**没有 Qt、没有 Python**），所有 MMDM_* 清空，cwd = 干净区。

**CLI**：--version（rc=0）、--python-info（python home source: portable，运行时来自包内 python/）、
--data-dir（数据根 = 解压位置），然后一次**完整烘焙**：把 assets/fixtures/single-body-drop.{pmx,vmd}
拷到仓库外再喂进去，
    mmdm.exe bake --model <clean>/in/... --motion <clean>/in/... --output-dir <clean>/out --start 0 --end 3
实测 rc=0，产出 single-body-drop_baked.vmd（740 字节）+ manifest.json。

**GUI**：--smoke-test（整棵控件树，key widgets=13/13，platform=offscreen，Qt build 6.11.2 == pin）
与 --screenshot 640x480 —— **真的出图**：PNG 的 IHDR 宽高必须等于请求的尺寸（自己读 PNG 头，不引第三方库），
报告里 nonblank=true 且 colors > 8。原始输出：
    [OK] gui screenshot: path=...\shot.png size=640x480 requested=640x480 bytes=11439
         sha256=7cd0b499... colors=298 nonblank=true scaled=1 platform=offscreen fontdir=none

**"没有读取仓库内任何路径"怎么判**：净化环境 + cwd 在仓库外是前提；再加一条路径审计 ——
烘焙产物的 manifest.json 里不许出现仓库根，且它记的输入必须都在干净区里。

**已知的、可接受的噪音**：offscreen 平台插件没有字体库，所以 Qt 会打印一句
"QFontDatabase: Cannot find font directory .../lib/fonts"（docs/build/qt-gui.md 早记过：Qt 6.11 不带字体）。
它不影响判据（出图那条看的是颜色数与 nonblank）。

**为什么需要 platforms/qoffscreen.dll**：这条验收第一次跑就发现包**起不来**（Could not find the Qt
platform plugin "offscreen"）⇒ 白名单补上它，理由写进 QT_EXTRA（见票 03 的 Comments）。
