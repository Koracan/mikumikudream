# 15: 便携包验收扩到新面（净化环境里的端口、包内文档、新入口名的窗口路径）

**类：** B（改打包判据面；包的内容由票 12 决定）
**档位：** 必须做（收尾票：三个诉求在**解压即用**那条路上合流）
**来源：** spec 的 Testing Decisions「既有的包缝」。

**What to build:** 便携包验收覆盖新面：解压出来的包在**净化环境**里，窗口路径走**新的入口名**（不再是旧的 flag 形态），包内文档存在且与那个 exe 的机器可读出口一致，控制端口在净化环境里真的能连上并能跑一条请求。做完之后，「解压即用」这句承诺覆盖到新增的三件事上。

**Blocked by:** 08, 09, 11, 12

**Status:** accepted（2026-10-04 合入 master）

- [ ] 窗口路径在新入口名下跑通，且判的仍然是会话状态与要上传那批字节的 sha256（判据的形状不变）
- [ ] 包内文档存在，且其算子名与参数名集合与包内那个 exe 的机器可读出口双向相等
- [ ] 净化环境里：剥掉 PATH 上的 Qt 与 Python、清空所有 MMDM_* 变量、cwd 不在仓库里——端口的偏好开关默认开，能连上并跑通一条请求
- [ ] 端口的偏好开关关掉之后，净化环境里连不上是**可见的失败**（点名原因），不是静默
- [ ] 清单与白名单的双向核对对新文件成立；包里不许出现计划外的名字
- [ ] 全量档跑一次并把结果文件路径写进回报；快档自报「未跑多少条 + 怎么跑到」
- [ ] 反证：把包内文档删掉，判据必须红并点名缺的那个文件

## 边界

**归本票：** 打包判据、便携包构建指南的验收一节、测试套件里消费包的那些模块。

**不碰：** 打包链的组装逻辑（票 12 已管）；端口与执行器的实现；物理产物判据。

## Comments

- 2026-10-03（技术负责人，票 13 合入时登记）：**本票的「解压即用」要多覆盖一件事 —— 包里的界面文案目录。**
  票 13 的语言目录是运行期文件（`i18n/catalog.tsv`，tr() 从 `<exe 目录>/i18n/` 读），而打包器按名字放文件 ⇒
  当前状态下**便携包里没有它**，解压出来的窗口会把每个菜单项与动作名显示成 key（不崩、不空，但产品上是退步）。
  票 12 的 Comments 已把「目录进包」登记成它的必需项；本票要判的是**结果**：
  - 包内存在那份目录，且它与构建目录里那一份**逐字节相同**（与「包内文档 == 那个 exe 的出口」同一形状）；
  - 解压出来的 GUI 在净化环境里渲染的是**目录里的文本**，不是 key（窗口标题 / 菜单 / 面板标题三处读数）；
  - 反证：把目录从包里删掉 ⇒ 红并点名缺的那个文件（不是「静默退回 key」）。

- 2026-10-03（技术负责人，票 12 完成时登记）：**包内 README 的「多语言」只覆盖了菜单那一节，散文还是中文。**
  票 12 现在按目录声明的每一种语言各渲染一份 README（en -> README.txt、zh -> README.zh.txt），
  每一份的**菜单那一节**按那一种语言从目录取、并与那个二进制用同一种语言报的菜单逐字对账（有判据）。
  但 README 的**散文**与每条菜单的「一句人话」只有中文 —— 目录管的是**窗口控件文案**，不含 README 散文。
  结果：英文那份是「英文菜单名 + 中文说明」。票 12 如实报了这条，并且**没有**偷偷把散文换成英文
  （那会让「逐字节可复现」变成「跟着翻译走」）。
  本票要给出结论（二选一，写进票面 Comments 并落到判据上）：
  (a) README 散文也进一份**按语言**的来源（目录或独立的一份文档文案），于是每种语言的 README 是自洽的；
  (b) 明确接受「只有菜单那一节按语言」，并让判据**只**判菜单那一节（今天就是这样），
      在文档里写明英文那份的说明文字仍是中文。
  不许出现第三种状态：判据假装判了整份，而散文其实只有中文。


- 2026-10-03（技术负责人，票 06 用「PATH 里没有 Qt」的环境跑整档时实测到）：**又一条判据依赖机器环境。**
  tests/test_03_qt_whitelist.py::TheWhitelistIsCrossCheckedTest::test_a_windeployqt_candidate_with_no_place_to_go_is_red
  那一臂跑 windeployqt.exe，而 windeployqt **通过环境里的 PATH 解析依赖**：PATH 里没有 Qt 时它列出的候选是
  13 个而不是 14 个，于是「弹掉 dxcompiler.dll 必须 rc=2」这件事根本没发生，它报「双向核对通过」并返回 rc=0，
  判据红。隔离实测：同一棵树，PATH 里有 Qt → 7 绿；PATH 里没有 Qt → 6 绿 1 红。
  与票 06 刚修掉的那条同类：**起外部 exe 的判据必须自己把 Qt 的 bin 目录前置**，不许吃环境里现成的 PATH。
  本票处置：给那条臂同样的显式 Qt 路径（或让 windeployqt 的调用走仓里已有的那套环境构造），
  并且**证明方式要能抓住这件事**：在 PATH 里没有 Qt 的 shell 里跑绿 + 一条「弹掉一个真被用到的 dll 必须红」的反证。
  顺带记一条方法：**「PATH 里没有 Qt」应当成为收尾时的一个常规读数** —— 它一次就抓出两条环境依赖。

- 2026-10-04（票 15 落地时对上面那条二选一的**结论**）：**(b)** —— 明确接受「只有菜单那一节按语言」，
  并让判据**只**判那一节；散文与其余各节是同一份中文（英文那份的说明文字仍是中文）。
  落点：`tools/check_portable.py` 的 `check_readme_language_scope()` —— 它把那个范围变成**可判的事实**：
  每种语言的那一份与第一种语言的那一份**逐行**比，不同的行**只**许落在菜单那一节里（散文哪天也按语言
  翻了，这条红并点名那些行，那时连同文档一起改成 (a)，而不是让判据假装判了整份）。
  判在 `tests/test_15_packaged_acceptance_extended.py` 的
  `ThePackagedCatalogDrivesTheWindowTest.test_the_readme_language_scope_is_exactly_the_menu_section`；
  `docs/build/portable.md` 的验收一节写明了这件事。

- 2026-10-04（票 15 对票 06 那条环境依赖的处置，本机实测）：**只「把 Qt 的 bin 前置」不够，而且不够
  的原因比票面写的更深一层**。同一棵 portable-build 树、同一个 exe 实测：PATH 里有 Qt ⇒ 14 个候选；
  PATH 里没有 Qt ⇒ 13 个；而**只**把 pin 的那一份 Qt 的 bin 放进 PATH ⇒ 仍然只有 13 个 —— 那个多出来的
  `dxcompiler.dll` **不是 pin 的那一份 Qt 带出来的**（`$QT/bin` 里没有它），是 windeployqt 从 PATH 上
  **别的**东西里找到的：把另一份 Qt 的 bin 或 Windows SDK 的 bin 放进 PATH 它就出现，去掉它就不出现。
  于是「PATH 上恰好装了另一份 Qt」也是一条环境依赖，而它与我们要打包的那一份毫无关系。
  处置：`tools/deploy_qt.py` 新增 `windeployqt_env()`，**PATH 只留 pin 的那一份 Qt 的 bin，不继承
  调用者的**（其余环境变量照常继承）。处置后实测：真实环境与净化环境给出**同一个**候选清单与同一个 rc。
  **旧判据跟着新事实改了**（不留第二套兼容路径）：
  `tests/test_03_qt_whitelist.py` 里那条 `test_a_windeployqt_candidate_with_no_place_to_go_is_red`
  整条重写成 `test_a_really_used_dll_dropped_from_the_whitelist_is_red` —— 它原来拿
  `dxcompiler.dll` 做反证，而那个名字**不是我们 pin 的那一份 Qt 需要的**；现在改用 `Qt6Network.dll`
  （控制端口走的就是它，**确定**会被列出来），所以那条反证与机器无关。
  `common.QT_DROPPED["dxcompiler.dll"]` 这一条**按名字留着**（windeployqt 在某些环境下列它时它得有
  去处，否则打包红），但理由改写成事实（它不是 pin 的那一份带出来的），且判据不再依赖它出现。
  票面要求的**证明方式**两条都在：
  ①「PATH 里没有 Qt 的 shell 里跑绿」= `test_the_candidates_do_not_depend_on_the_machine_path`
  （净化环境里候选清单与结论必须与真实环境逐字相同）与 `test_15` 的 proof_8 前半；
  ②「弹掉一个真被用到的 dll 必须红」= `test_a_really_used_dll_dropped_from_the_whitelist_is_red`
  与 `test_15` 的 proof_8 后半。
  隔离复跑（PATH 只有 Windows 那两个目录 + CPython，`MMDM_QT_ROOT` 显式给）：`test_03_qt_whitelist`
  **8 绿 0 红**（处置前同一环境是 6 绿 1 红）。


**2026-10-04（技术负责人，验收）：** 票 15 已合入 master（分支 `t15-package-acceptance`，commit `7af4fe4` +
`852423b`，合并 `73a8398`）。自己重跑过的：

- 新模块在它的工作树里重跑：`python tests/run_all.py --pattern "test_15_*.py" --tier full` ⇒
  `通过 56，失败 0，出错 0，跳过 0`（pattern 顺带命中别的 `test_15*`；本模块 23 条）。
- 合入后的整档：**快档 1849 / 0 / 0 / 0**（`20261004T140606Z-fast-j8.txt`，274.5s，这一次没有偶发红）；
  **全量档 2273 / 0 / 0 / 0**（`20261004T142015Z-full-j8.txt`）。
- 票 06 那条常规读数我自己在净化 PATH 里跑了一遍 `tests/test_03_qt_whitelist`：**那四条交叉核对全绿**，
  含新加的「PATH 里没有 Qt 时那条臂仍然绿」⇒ 处置成立（`windeployqt_env()` 只留 pin 的那一份 Qt 的 bin）。

**验收时顺手查到一条（登记，不在本票射程）：** 同一个净化 PATH 里，`test_03` 里那个**要打包**的类
（`ThePackageHasExactlyTheWhitelistTest.setUpClass`）会红，报
`MSVCP140.dll：读不出 VERSIONINFO FileVersion（拿到的是 None）`（CRT 那五个 dll 全报）。
机制找到了：`tools/python_embed.py:dll_file_version()` 是**起 `powershell`** 去问 `VersionInfo.FileVersion`，
而 `powershell` 是**按 PATH 解析**的 —— PATH 里没有 `%SystemRoot%\System32\WindowsPowerShell\v1.0`
就 OSError ⇒ 返回 None ⇒ 打包红。与票 06 那两条同类（工具按环境 PATH 找外部程序），
但 `powershell.exe` 的位置是固定的系统路径，风险比 `windeployqt` 小。要处置就把它解析成绝对路径
（`%SystemRoot%` 是权威来源），别只前置 PATH。

