# 06: 打包脚本与包内清单

**What to build:** 一条命令产出便携 zip。

**Blocked by:** 01, 02, 03, 04, 05

**Status:** 已实施（落地记录见 Comments）

- [x] 一条命令完成：收集运行时 → 组装暂存目录 → 写清单 → 打 zip
- [x] 包内布局：根下 `MikuMikuDream.exe`（GUI）与 `mmdm.exe`（CLI）、Qt DLL 在根、插件在各自子目录、运行时在 `python/`、许可在 `licenses/`
- [x] 包内 `manifest.json`：包版本、构建配置、每个文件的相对路径与 sha256、Qt 版本、CPython 版本（= pin）、CRT 文件来源
- [x] 产物落 `build/dist/`，且被 `.gitignore` 覆盖（**验证**：`git check-ignore` 命中）
- [x] 包内版本与 `mmdm --version` 说的是同一件事
- [x] 反证：暂存目录里少一个必需文件 ⇒ 打包**失败**（不是产出一个残缺的 zip）

## Comments

**落地**：tools/pack_portable.py（组装 + 判 + 打 zip 的唯一入口）、tools/pack.bat（一条命令）、
tools/portable_common.py（包内布局/Qt 白名单/CRT 文件集/许可清单/可复现 zip 的写法的**唯一**来源）、
tools/check_portable.py（判据）、tests/test_06_portable_package.py。产物落 build/dist/**，由 .gitignore
的 /build/ 覆盖 —— 打包脚本自己**用 git check-ignore 判一次**，并且判 git status 里不出现 build/dist。

**实测踩到的坑（判据本身错了三处，都是真包判红逼出来的）**：
1. 判据一开始拿 python_embed.check_extracted(package_root) 去判，报「python/ 里没有 python314.dll」——
   判据没错、**位置**搞错了：包内布局是 python3XX.dll 在包根、标准库在 python/。拆成
   check_dll_version / check_stdlib_layout / check_extracted（平铺）/ check_package_runtime（包内）。
2. 「Qt 的 debug DLL」原来写成「以 d.dll 结尾」⇒ qcertonlybackend.dll / qschannelbackend.dll 被误判。
   改成「它是某个**白名单名字**加 d 后缀」（Qt6Cored.dll / qwindowsd.dll），正反都由同一份白名单决定。
3. 机器路径的针一开始收到 C:\Users（用户目录的父目录）⇒ Qt 官方 DLL 里 Qt 自己构建机的 PDB 路径
   （C:/Users/qt/work/qt/...，RSDS 记录）全被判成"我们的构建机路径"。收到**本机**用户目录这一级就够。

★ 判据还**真的抓到两条本机的绝对路径**：THIRD_PARTY_NOTICES 里写着本机 clone 的 saba/mmdbridge 路径
（那是要随包分发的文件）⇒ 改成 <vendor 根>/saba 与「我们自己在开发机上 clone 的 mmdbridge」。
这条不是"顺手改文档"：用户故事 13 要的就是"包里没有构建机绝对路径"，它就藏在那里。

**实测数字**：zip 63 个条目 / 62 个文件 + manifest.json；解开支 64,042,751 字节；zip 28,415,209 字节。
**三次原始输出**：
    [OK] 包内文件集合恰好等于清单：63 个文件（运行期数据目录不算）
    [OK] 版本三处一致：清单 0.1.0 == project 0.1.0 == mmdm.exe --version 0.1.0
    [OK] 传递闭包干净：走过的每个非系统依赖都在包里（4 个文件查过导入表）
    [FAIL] 包里缺必需文件：platforms/qwindows.dll         ← 反证：从暂存副本删一个必需文件
    [OK] zip 打好：build/dist/MikuMikuDream-0.1.0-win64-portable.zip（63 个条目）
