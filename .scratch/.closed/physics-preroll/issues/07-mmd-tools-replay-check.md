# 07: mmd_tools 重放自动验收

**What to build:** 把"烘焙产物在 mmd_tools 里逐帧重放一致"这条承诺**变成被自动化看着的东西**：用 Blender 的命令行驱动一次重放比对，输入（Blender 的路径）由显式参数或环境变量给；没给或环境里没有 Blender 的机器上**允许跳过**（本机有 Blender，所以本机零跳过基线不变）。当前唯一的通道是一个硬编码本机路径、未被测试调用的手工脚本——承诺悬空正是这样形成的。

**Blocked by:** 01（承诺的射程由文档钉死：保留 mmd_tools、去掉 MMD）

**Status:** done（本机实测见下；全量档由技术负责人串行跑）

- [x] 有一张判据在给了 Blender 路径时**真的跑**一次重放比对，并断言逐帧一致（误差口径写在用例里）
- [x] 没给路径 / 环境里没有 Blender 时**跳过**，且跳过理由点名"找过的路径与取回命令"
- [x] 本机跑快档时这条**不跳过**（本模块 8 条全部真跑，0 跳过）
- [x] 比对用的是**含物理**的产物（不是纯 FK），否则它什么都没验
- [x] 反证：把产物的某一帧改坏之后这条判据**变红**（证明它真的在看）
- [ ] 全量档绿 —— 未跑（本票只跑快档 + 本模块；全量档由技术负责人串行跑）

## 实测记录

**判据**：`tests/test_74_mmd_tools_replay.py`。判的是**消费者真的重放出来的数**，不是"批处理打了一条 [OK]"：

- MMDM 侧 = 这次 `bake --ground-truth` 自己写出的逐帧逐骨世界矩阵；
- 消费者侧 = 无头 Blender（`tools/blender_dump_bones.py`，未改）+ mmd_tools 导入**未修改的** `miku.pmx` 与**烘出的**产物；
- 比的是蒙皮用到的那个量 S = W(f)·W(rest)⁻¹，比较原语（坐标约定 D = 0.08·(x,z,y)、口径）取自 `tools/compare_bake_blender.py`；用例另跑一次那个脚本本身，把它的读数与自己的读数对账（两条出口，数字一致）。
- 口径 **1e-4**（Blender 单位）：VMD 的位置/旋转是 float32，mmd_tools 写进 Blender 的 fcurve、Blender 用单精度算骨矩阵 ⇒ 这个量的地板是 float32 往返噪声；这份资产上实测最坏 **5.407e-05**（左目戻 @ 帧 30）/ 位置 **8.607e-06**（両目 @ 帧 13），约 2 倍余量。

**正控（真跑，绿）**：真资产 `miku.pmx` + `lamb-long.vmd`，`--profile stable --substeps 2 --start 0 --end 30`，产物 2 021 619 字节：

    [t74] 样本         : 匹配 6386 条（31 帧 × 206 骨；缺样本 0 条）
    [t74] 最坏形变偏差 : 5.407e-05（左目戻 @ 帧 30）
    [t74] 最坏位置偏差 : 8.607e-06（両目 @ 帧 13）
    [t74] 超差         : 0 条
    [t74] 现成比较器   : rc=0 matched=6386 worst=5.407e-05 over=0

**产物含物理的证据**：同一输入再烘一份 `--physics off` 的产物，逐键比键字段：**1980 个旋转键 / 1835 个位置键不同，落在 66 根骨上**（しっぽ*、アホ毛*、前髪*、左髪* 这些物理链），最坏位置差 **5.6197 MMD 单位 @ (帧 26, しっぽ１３)**；而物理骨那一支在重放比对里 **66 根 × 31 帧 = 2046 条样本全部被断言**（最坏 2.645e-05 ≤ 口径）。纯 FK 的产物给不出这一批数。

**反证（红）**：把产物里 (骨=しっぽ１３, 帧=26) 这一键的位置挪 0.5 MMD 单位（= 0.04 Blender 单位，其余一个字节没动）：

    AssertionError: 1 != 0 : 逐帧重放不一致（负控 $MMDM_T74_CORRUPT=1 …）：期望每一条样本的形变偏差都在口径 1.0e-04 内，实际
    超差 1 条（口径 1.0e-04）；最坏形变偏差 3.963e-02（しっぽ１３ @ 帧 26）；最坏位置偏差 3.963e-02（しっぽ１３ @ 帧 26）
       しっぽ１３ @ 帧 26 -> 形变 3.963e-02 / 位置 3.963e-02

同一点在好产物上是 5.642e-07 ⇒ 放大 70235 倍、口径的 396 倍。这条红**永久**在用例里（"某一帧改坏 ⇒ 必须红"的用例每次跑都做一遍），$MMDM_T74_CORRUPT 只是让**正控那一条**也拿坏产物去重放，供人工验收。

**显式 vs 自动（技术负责人裁决后钉死的分界）**：显式给了（`$MMDM_BLENDER_EXE`）就必须能用 —— 不是一份文件、
那份 Blender 里 mmd_tools 起不来、或它把动画丢掉了，**三条都是红，且不回落**（与 `$MMDM_GROUND_DIR` /
`$MMDM_TDA_MIKU`+`$MMDM_LAMB_*` / `$MMDM_VENDOR_DIR` 三处同一条规则）；**没给**才是判据自己去找，
一份都没有（或没有一份能重放）才响亮 skip。理由：一个打错的变量不许把一条本来能跑的判据降级成"这次没跑"。

**红（显式给错）**：`MMDM_BLENDER_EXE=D:\no-such-place\blender.exe`：

    [ERROR] setUpClass (test_74_mmd_tools_replay.MmdToolsReplayTest)：
    test_74_mmd_tools_replay.ExplicitBlenderBroken: $MMDM_BLENDER_EXE=D:\no-such-place\blender.exe 显式指定了
    Blender，但它不是一份能用的 blender.exe：那不是一份文件（或者它不存在）。**显式指定是权威：这一条不回落**
    到任何自动候选 —— 所以这里是红，既不是换一份接着跑，也不是 skip。它拒绝回落的那些候选（按查找顺序，
    标存在/不存在）：$MMDM_BLENDER_EXE（显式输入） -> D:\no-such-place\blender.exe(不存在);
    PATH 上的 blender（$PATH） -> D:\Koracan\Blender\...\blender-5.2.1-windows-x64\blender.EXE(存在);
    $ProgramFiles\Blender Foundation\Blender 4.5\blender.exe -> C:\Program Files\...\(存在)。取回命令：…

（同一台 5.2.1 就在 PATH 上，判据**拒绝**回落到它。这条反证也在用例里：`ExplicitBlenderBroken` 必须是
AssertionError、**不许**是 SkipTest，红里必须有点名的值、"不回落"、被拒绝的候选表与取回命令。）

**跳过手臂（响亮，带来源/全部候选与取回命令）**：把自动查找的两个来源整个搬空（`PATH` 指到空临时目录、
四个安装根 `ProgramFiles` / `ProgramFiles(x86)` / `ProgramW6432` / `LOCALAPPDATA` 也指到它）：

    [SKIP-CENSUS] setUpClass (test_74_mmd_tools_replay.MmdToolsReplayTest) :: 这台机器上没有能跑无头 Blender 的
    那份 blender.exe（缺的具体文件：blender.exe；也没有给 $MMDM_BLENDER_EXE）⇒ 这条用例这次没跑（这不是失败…）。
    找过的来源（按查找顺序）：$PATH 上的 blender 名字；$ProgramFiles / $ProgramW6432 / $ProgramFiles(x86) /
    $LOCALAPPDATA 下的 Blender Foundation（安装根当前取值：…\empty-sources-runner；…）。找过的候选（按查找顺序，
    标存在/不存在）：（一个候选都没枚举出来：上面那些来源里没有 blender.exe）。取回命令：…

（同一条用例还在进程内自证：把来源搬空之后 `shutil.which("blender")` 必须是 None、候选表必须是空的，
所以这条 skip 理由不是靠"运气没找到"写出来的。）

**这台机器上装的两份 mmd_tools 不一样（实测，随手工验收记录）**：

| 消费者 | `import_vmd` 之后 | 重放 |
|---|---|---|
| Blender 5.2.1 + `bl_ext.blender_org.mmd_tools`（PATH 上那份） | action 挂上了（1137 条 fcurve、slot 已绑） | 198/206 根骨逐帧动，比对照进口径 ⇒ 绿 |
| Blender 4.5.5 + `bl_ext.user_default.mmd_tools`（`%APPDATA%\...\4.5\...`） | `{'FINISHED'}` 但**没有 animation_data** | **0/206 根骨动过**，一份静态 dump ⇒ 它观测不到这条承诺 |

⇒ 判据**先证明消费者真的会重放**（两侧各自的"离第 0 帧多远"，参考侧必动），不会把这种"仪器看不见"读成"产品错了"；被换掉的候选连同结论打在同一份输出里，一份都不行才响亮 skip。也因此给 `tools/blender_dump_bones.py` 补了模块名容错（扩展装在哪，模块名就不一样：`bl_ext.blender_org.mmd_tools` / `bl_ext.user_default.mmd_tools` / `mmd_tools`），并让 `tools/blender_motion_check.bat` 认 `$MMDM_BLENDER_EXE`（手工通道与判据同一份输入；那份硬编码路径留作本机兜底）。

**这条通道看不见的东西（不许用更松的比较盖过去）**：

- 它比的是「VMD 的键 → 骨姿态」。无头逐帧 dump 里 mmd_tools **不跑自己的物理**。**mmd_tools 的刚体世界被真的模拟时会不会覆盖物理骨上的键，这里看不见** —— 未裁决，本票不判它、也不假装判过。
- 反面已经看得见：物理骨上的键**被应用**（那些骨单独判过），所以"物理骨上的键被忽略/丢失"这种坏法会让这条判据红。
- 在真实 MMD 里的重放不在本版射程里（ADR-0004 的平台那半；那条改动由票 01 落盘，本票不碰 ADR）。

**量得出来但没进的**：`tools/blender_motion_check.bat` 那份手工通道仍在（它现在也收 `$MMDM_BLENDER_EXE`），判据不调它 —— 调它就成了"批处理打了 [OK]"，而这一条要求判据自己看那些数。
