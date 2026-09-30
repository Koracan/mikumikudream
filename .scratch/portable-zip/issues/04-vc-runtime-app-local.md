# 04: VC++ 运行库 app-local

**What to build:** 让没装 VC++ Redistributable 的机器也能跑。

**Blocked by:** None (can start immediately)

**Status:** 已实施（落地记录见 Comments）

- [x] 文档写明分发依据与出处（可分发清单限 `[VS]\VC\redist`、**不许改**、**不许带 `debug_nonredist`**；<https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files>）
- [x] 从 `%VCToolsRedistDir%\x64\Microsoft.VC143.CRT\` 取：`MSVCP140.dll`、`MSVCP140_1.dll`、`MSVCP140_2.dll`、`VCRUNTIME140.dll`、`VCRUNTIME140_1.dll`（按实测依赖集合）
- [x] 校验**版本规则**：所取运行库不旧于本机工具集（主版本相同、次版本不低于），不符就红
- [x] **全包只留一份 CRT**：与 embeddable Python 自带的 `vcruntime*.dll` 去重（留着最新的那一份），并断言包内 `vcruntime*.dll` 恰好一份
- [x] 断言：这些文件的来源目录、版本与 sha256 进包内清单
- [x] **若将来许可收紧**：如实改为"要求用户安装 VC++ Redistributable"，写进包内说明与 spec，**不许假装便携**
- [x] 记录**许可见证的不确定处**：VS 2026/14.51 专属的 REDIST 页面与 EULA 正文本轮未能取到（已知 VS 2017–2026 共用 v14 运行库文件）；因此以 `%VCToolsRedistDir%` 下**实际存在的那份**为准，并把它来自哪个目录写进文档
- [x] 记录**接手责任**：没有安装器，这些 DLL 的维护与安全更新由发布者承担——写进文档，别让它成为一句没人知道的口头约定
- [x] 反证：在净化环境（剥掉系统 PATH 里的相关目录、用一个没有对应运行库的会话）里，缺这些文件必须**跑不起来**；放了必须**跑得起来**

## Comments

**落地**：tools/deploy_crt.py（找 Redist、版本规则、收集、全包去重）、docs/build/portable.md 的分发依据一节、
tests/test_04_crt_app_local.py，以及 THIRD_PARTY_NOTICES 的运行期依赖一节。

**实测数字**：%VCToolsRedistDir% 在**单独跑**打包脚本时是空的 ⇒ 从 build/CMakeCache.txt 的
CMAKE_CXX_COMPILER 路径推出 <VS>/VC/Redist/MSVC/<版本>（优先与工具集同名的那个），这样"随手用了
另一份"就不会悄悄发生。本机工具集 14.51.36231，CRT 目录
...\MSVC\14.51.36231\x64\Microsoft.VC145.CRT\，五个文件都是 14.51.36247.0。

★ **票面写的那条路径与实测不一致** ★ 票面写 x64\Microsoft.VC143.CRT\，而本机那一条只存在于
14.44.35112\ 里；工具集是 14.51.36231，配 VC145 才对（拿 VC143 就是拿旧运行库配新工具集）。
按票面自己说的"以实际存在的那份为准"，实现取实际那一份，来源目录（相对形态）+ 版本 + sha256 全进清单。

**去重（票 04 的坑）**：官方 embeddable CPython 自带 vcruntime140.dll / vcruntime140_1.dll（14.42.34438.0），
工具集那份是 14.51.36247.0 ⇒ 按版本留新的，python/ 里那两份被删掉，全包每个名字**恰好一份**。
判据的原始输出：
    [OK] 运行库版本规则通过：5 个文件都不旧于工具集 14.51.36231
    [OK] 包内 vcruntime*.dll 每个名字恰好一份：vcruntime140.dll x1, vcruntime140_1.dll x1
    [FAIL] 包里有多份 vcruntime140.dll：python/vcruntime140.dll, vcruntime140.dll —— 同名不同副本
           **不可能都加载**，留哪一份必须是有意的（票 04）

**许可见证的不确定处**（也写进 docs/build/portable.md）：VS 2026 / 14.51 专属的 REDIST 页面与 EULA
正文本轮未取到（已知 VS 2017–2026 共用 v14 运行库文件）⇒ 以 %VCToolsRedistDir% 下实际存在的那一份为准。
**接手责任**已写进文档：没有安装器，这些 DLL 的维护与安全更新由发布者承担。
**若许可收紧**：如实改成"要求用户安装 VC++ Redistributable"，不假装便携（文档里写死了这句话）。
**净化环境反证**：见票 09/10 —— 解压副本在净化环境里真的跑起来并真的出图，那不是推理出来的。
