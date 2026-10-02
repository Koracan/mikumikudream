# 08 研究：VMD 骨键插值块 byte 63（「物理演算後」）的真实语义 —— 一次真 MikuMikuDance 观测

- 分支 `impl/preroll-08-vmd-flag`，worktree `.dsh/wt/preroll-08`。
- 本文件是**观测报告**：没有改任何产品代码 / 测试 / 资产；被跟踪的改动只有 `.scratch/physics-preroll/` 下这四个脚本与本报告。
- 三档标注：**【实测】**（这一次真 MMD 采集到的字节与矩阵）/ **【由之推断】** / **【本仓无法裁决】**。

---

## 0. 一句话结论

**（b）MMD 覆盖物理骨上的键**：给 mode 1 动态刚体的宿主骨打逐帧稠密键，物理打开时 MMD **不让键赢** —— 骨头由刚体驱动，从不等于键写的姿态；
但它**读**了那些键：刚体的初态是从**动画姿态**一次性播种的（键写的分量原样出现在刚体上，之后的逐帧变化不再被采纳）。
**（a）byte 63 不是「这一个键把物理关掉」的开关**：`byte 63 ∈ {0, 1, 0x40}` 三个取值下的物理输出**逐位相同**
（0x40 正是 **MMD 自己**给物理骨的键写进去的值），骨头一次都没有回到键姿态。
并且实测到一条与本仓现有口径相反的事实：**MMD 自己的写侧会在物理骨的键上把 byte 63 写成 0x40**，不是 0。

---

## 1. 观测通道（怎么驱动、怎么读回）

### 1.1 用的是哪一份安装

- 题目点名的两个路径**是同一个目录**：`C:\Users\korac\Blender\MikuMikuDance` 与 `D:\Koracan\Blender\MikuMikuDance`
  （`.dsh/ground/collect/README.md` 写的 D 盘路径不是第二份拷贝）。本次用的是 **`C:\Users\korac\Blender\MikuMikuDance`**。
- 可执行文件：**`MikuMikuDance_CHS.exe`**（v9.32 x64，MMDBridge 1.2.4 build；`mmdbridge_scripts/` 与 `d3d9.dll` 在位）。
  provenance 里由采集器自己算出的四个 exe 的 sha256 见 §5。
- 判定「MMDBridge 的钩子只在『渲染到 AVI 文件』期间生效」：**实测** —— 只载入模型不动 AVI 导出时脚本一次都不被调用；
  走 `文件 → 导出AVI文件`（菜单命令 id 223）后才逐帧被调用。

### 1.2 驱动方式（无人在键盘前，全部由脚本做）

- `.scratch/physics-preroll/mmd_drive.py`：ctypes + user32/kernel32，不用 pywin32 / AutoHotkey（这台机器上没有）。
  - 载入模型/动作：合成 **WM_DROPFILES**（真拖放消息）；
  - 菜单：`PostMessage(WM_COMMAND, <id>)`（菜单 id 是从活着的菜单栏枚举出来的）；
  - 帧号框、"Go"、"播放"：`PostMessage`；
  - **两个文件对话框（保存 AVI、AVI 导出设定）用真鼠标 + 真键盘**（见 1.3）。
- `.scratch/physics-preroll/run_08_mmd_flag.py`：一次调用 = 一个**全新 MMD 进程** = 一个 case。
  它把 `scripts/mmd_oracle_collect.py` + `tools/hashing.py` + 配置文件装进安装目录，跑完**逐字节还原**
  （备份 → 覆盖 → finally 还原；新加的 `hashing.py` 删除）。
- 读回：**仓库现有的采集器**（MMDBridge 每帧调一次），产物是 `oracle.jsonl`（逐帧逐骨世界矩阵，平移在 3/7/11）
  与 `provenance.json`（`mmdm.oracle.provenance/2`）。

### 1.3 三个必须记下来的现场事实（都是这一次踩出来的，复跑者会再踩）

1. **辅助进程必须是 DPI-aware**。这台机器显示缩放 2×：DPI-unaware 进程拿到的 `GetWindowRect` 是**虚拟化坐标**（一半），
   而 `SetCursorPos` 与截屏用**物理像素** ⇒ 每一次合成点击都落在目标的一半处，保存对话框永远不关。
   修法：任何窗口调用之前 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`。
2. **不要用 WM_SETTEXT 去填 MMD 自己的对话框**。送进去**是生效的**（`WM_GETTEXTLENGTH` 从 0 变 1），
   但按「确定」的那一刻 MMD 立刻死掉：`0xC0000094`（整数除零）。AVI 导出设定对话框必须用真键鼠填。
   （`GetWindowText` 读不到别的进程的控件文本 —— 判断有没有写进去要用 `WM_GETTEXTLENGTH`。）
3. **文件对话框的「文件名」是 DirectUI 元素**，没有可用的控件 id（带 id 1001 的那个 Edit 是隐藏的 IME 停放窗口，`WM_SETTEXT` 对它无效）。
   只能点进上面的 ComboBox 里用**真键盘**打字。打字走的是系统输入法上下文，输入法处于中文态时路径会被换成全角
   （实测出现过 `C：、Users、孔融爱吃、…` 这种文件名）—— 名字会歪，但流程能过。

### 1.4 桌面锁（技控要求）

真键鼠会落到屏幕像素上任何一个窗口，所以每一次「需要真输入」的区间（从把 MMD 窗口提到前台到点完两个对话框）
都拿 `C:\Users\korac\Blender\mmd-desktop.lock`（`O_CREAT|O_EXCL`，写入自己的 pid 与 UTC 时间戳；busy 就退避重试，不抢；`finally` 里释放）。
记账见 §9。

---

## 2. 观测对象与输入字节

**模型**：`assets/fixtures/single-body-drop.pmx`（只读，sha256 `00045dd945e2fd381d92356d7b0bc8ffcd310235d4f9449b4c9aabfb736b1765`）。
骨架三根骨：`全ての親`(0) / `地面`(1) / **`落下物`(2)**。
刚体两颗：`地面`（mode 0 static，随 地面 骨）、**`落下物`（mode 1 = `物理演算`，mass 1，球 r=0.2，挂在骨 2 上，body offset 相对骨 = (0,1,0)）**。
⇒ `落下物` 就是题目要的「被动态刚体驱动的 mode 1 宿主骨」。

**动作**（`.scratch/physics-preroll/vmd_tool.py make` 生成，全部写在 worktree 的 `.dsh/mmdrun/` 下，**没有**碰 `assets/fixtures/`）：

| 文件 | 键 | sha256 | byte 63 |
|---|---|---|---|
| `rootonly-flag0.vmd` | 只在 `全ての親` 帧 0/30 | `0046f41b…` | 0 |
| `dense-flag0.vmd` | `落下物` 帧 0..30 全是 (3,5,0) | `4f17594d…` | **0** |
| `dense-flag1.vmd` | 同上 | `b47a8256…` | **1** |
| `dense-flag40.vmd` | 同上 | 见 §5 | **0x40 = MMD 自己写的那个值** |
| `moving-flag0.vmd` | `落下物` 帧 f 的 x = 3f/30（y 恒 5） | `54fb4b5a…` | **0** |
| `moving-flag1.vmd` | 同上 | `6e64e012…` | **1** |
| `onekey-flag0.vmd` | `落下物` 只在帧 0 一个键 (3,5,0) | `87b8d62d…` | 0 |

除 byte 63 外，这些文件的插值块与仓库的规范重建逐字节相同（用仓库自带的只读扫描器验过：
`python .scratch/physics-collapse/vmd_physics_flag_scan.py .dsh/mmdrun/*.vmd`）。

**物理关闭时键姿态是什么**（这是后面所有判据的基准）：物理关掉、同一份 `dense-flag0.vmd`，
`落下物` 的世界平移恒为 **(3.00000, 6.00000, 0.00000)** ⇒ VMD 里的位置是**相对静置位的偏移**
（骨静置 (0,1,0) + 键 (3,5,0) = 世界 (3,6,0)）。下面的 `|dkey|` 一律指「骨头世界平移到 (3,6,0) 的距离」。

---

## 3. 决定性观测 A：**MMD 自己的写侧在物理骨上把 byte 63 写成 0x40**

做法（`.scratch/physics-preroll/mmd_authored_flag.py`，全程无人工标记）：
载入 `single-body-drop.pmx` → 拖入 `onekey-flag0.vmd`（`落下物` 帧 0 一个键，
byte 63 = 0；`全ての親` 帧 0/30）→ 菜单 `文件 → 导出动作数据`（id 210）→ 文件对话框里打字 → 保存。
MMD 用**它自己的写侧**把当前动作重新写了一份出来。把那份与输入逐字节对比：

| 骨 | 帧 | 块内与输入不同的偏移 | 输入 | **MMD 写出的** |
|---|---|---|---|---|
| `全ての親` | 0 | 无 | — | 无 |
| `全ての親` | 30 | 无 | — | 无 |
| **`落下物`** | 0 | **只有 63** | **0** | **0x40 (64)** |

其余差异只有两个「形状」上的：MMD 把键**按骨分组重排**（全ての親0, 落下物0, 全ての親30），
并在尾部补了 12 个 0 字节（`形态段 0 + 相机段 0 + IK 段 0` 的三个 int32，我们的生成器只写了前两个）。

**原始字节（这是这一节的证据本体；`落下物` 帧 0 的 64 字节插值块）**：

```text
输入  onekey-flag0.vmd（395 B，sha256 87b8d62d…）：
  14140000141414146b6b6b6b6b6b6b6b 141414141414146b6b6b6b6b6b6b6b
  001414141414146b6b6b6b6b6b6b6b 000014141414146b6b6b6b6b6b6b6b 000000
                                                                     ↑ byte 63 = 0x00
MMD 自己导出的（407 B，sha256 c7f13d62…，文件名被输入法换成全角）：
  14140000141414146b6b6b6b6b6b6b6b 141414141414146b6b6b6b6b6b6b6b
  001414141414146b6b6b6b6b6b6b6b 000014141414146b6b6b6b6b6b6b6b 000040
                                                                     ↑ byte 63 = 0x40
```

同一份文件里 `全ての親`（非物理骨）帧 0/30 的两个块**与输入逐字节相同**（byte 63 = 0）。
⇒ 差别只落在「物理骨的那一个键」上，而且只有**一个字节**。

**【实测】** ⇒ **byte 63 是 MMD 真的会写的一个标志字节，而且对「物理骨的键」写 0x40、对「非物理骨的键」写 0**。
本仓 `src/io/vmd_file.cpp` 的注释「MMD 只写了 16 个『主』值，其余是滑动重复的副本，还有几个位置固定是 0」
**对曲线那 16 个字节成立，对 byte 63 不成立** —— 63 是有内容的一格，恰好在规范重建里恒 0。

> 采集到的这一份 MMD 自写文件（404 字节的 VMD 之一，名字被输入法换成了全角）留在
> `.dsh/mmdrun/` 下，文件名里含全角字符，复跑用 §8 的命令重造即可（不需要依赖这个文件名）。

---

## 4. 决定性观测 B：把 byte 63 置成三种值，看骨头跟键还是跟物理

每一个 case 都是**全新 MMD 进程**；命令与产物见 §5/§8。判据只有一条：
**物理打开时，`落下物` 的世界平移是否等于键写的 (3.00000, 6.00000, 0.00000)。**

| case | 输入 | 物理 | `落下物` 帧 0 | `落下物` 帧 30 | 全帧 x 是否恒 = 键的 x | `min |骨−键姿态|` |
|---|---|---|---|---|---|---|
| **A** | `dense-flag0` byte63=0 | **开** | (3.00000, −594.12195, 0.00000) | (3.00000, −974.32599, 0.00000) | **是（3.000000，31/31 帧）** | **600.12** |
| **B** | `dense-flag1` byte63=1 | **开** | (3.00000, −588.55292, 0.00000) | (3.00000, −967.25171, 0.00000) | **是（3.000000）** | **594.55** |
| **C** | `dense-flag0` byte63=0 | **关** | (3.00000, **6.00000**, 0.00000) | (3.00000, **6.00000**, 0.00000) | 是 | **0.000000** |
| **D** | `rootonly`（**`落下物` 一个键都没有**） | 开 | (0.00429, 0.19904, −0.00416) | (0.00811, **0.20000**, −0.00794) | 否（x 从 0.00429 漂到 0.00811） | n/a |
| **E** | `moving-flag0`（x 键 0→3 斜坡）byte63=0 | **开** | (**0.00000**, −588.55292, 0.00000) | (**0.00000**, −967.25171, 0.00000) | **是（0.000000）** | 594.56 |
| **F** | `moving-flag1`（x 键 0→3 斜坡）byte63=1 | **开** | (**0.00000**, −594.12195, 0.00000) | (**0.00000**, −974.32599, 0.00000) | **是（0.000000）** | 600.13 |

读法（逐条都是实测数字）：

1. **物理关（C）**：骨头**逐帧精确等于**键姿态（3,6,0），`min|dkey| = 0.000000`。
   ⇒ 键被读到了、骨名对得上、判据的尺子是准的（**正向对照**）。
2. **物理开 + 有键（A/B/E/F）**：骨头**从不**等于键姿态（差 594~600 个单位），y 是自由落体
   （每帧 dy 从 −11.2 涨到 −14.1，加速度 ≈ 87 单位/秒²，即重力）。
   ⇒ **物理覆盖了键**：物理骨上的键决定不了这一帧的姿态。
3. **但键确实被读了**：x 在 31 帧里**恒等于键写的 x，误差 0**（A/B 是 3.000000，E/F 是 0.000000）。
   它不是巧合：D 组（`落下物` **没有键**）时 x 只有 0.00429（球落地的微漂），不是 3。
   ⇒ 刚体的**初态**取自「当时那根骨的动画姿态」。
4. **播种是一次性的**：E/F 的 x 键是 **0→3 的斜坡**，如果 MMD 每帧都把骨的动画姿态喂给刚体，x 会跟着斜坡走到 3；
   实测 x **恒 0.000000**，即它只用了**帧 0 那个键**。
   ⇒ 逐帧的键变化**不再被采纳**；播种发生在刚体世界建立/复位的那一刻。
5. **byte 63 的效果**：A vs B（同一份键，只有 byte 63 是 0 还是 1）与 E vs F（同一份斜坡键，只有 byte 63 是 0 还是 1）
   都是「x 照样等于键的 x、y 照样自由落体、照样离键姿态 594~600」。
   **再说一次：这不是一个逐位对照**（见 §6 —— 帧 0 的物理状态是历史量，两次运行的落体相位不同），
   但它是**判据级**的：byte 63 = 1 没有让任何一次「骨头回到键姿态」。

### 4.0 锁后重取（`K-*`）：数字逐位复现

上面 §4 那只表是**第一遍**（19:03–19:25，还没有桌面锁）。拿到锁之后按技控要求**重取**了一整套
（每一次都是全新 MMD 进程、每次都在跑之前把采集器与插件设置重新写一遍、输出目录全在本 worktree 内）：

| 锁后 | 输入 | 物理 | `落下物` 帧 0 | `落下物` 帧 30 | x 恒定 = 键的 x | `min |骨−键姿态(3,6,0)|` |
|---|---|---|---|---|---|
| **`K-A`** | `dense-flag0` byte63=0 | 开 | (3.00000, **−594.12195**, 0) | (3.00000, **−974.32599**, 0) | 是（3.000000） | **600.121948** |
| **`K-G`** | `dense-flag40` byte63=**0x40** | 开 | (3.00000, **−588.55292**, 0) | (3.00000, **−967.25171**, 0) | 是（3.000000） | **594.552917** |
| **`K-C`** | `dense-flag0` byte63=0 | **关** | (3.00000, **6.00000**, 0) | (3.00000, **6.00000**, 0) | 是 | **0.000000** |
| **`K-D`** | `rootonly`（`落下物` 无键） | 开 | (0.00435, 0.19923, −0.00423) | (0.00817, 0.20000, −0.00800) | 否 | 6.526185 |

⇒ **锁后重取与第一遍逐位一致**（`K-A` 的 f0/f30 与 `caseA` 完全相同；`K-C` 与 `caseC2` 相同；
`K-G` 与 `caseB`/`caseE` 相同）。**byte63 = 1 那一组的锁后重取（`K-B`）没有拿到**：
脚本 19:57:46 起就在按规矩等另一张票的锁（owner 70280，`2026-10-02T11:56:31Z`），
本报告定稿时仍在排队 ⇒ 那一条**只有第一遍的运行**，但它的 `y` 序列与**持锁跑出来的 `K-G` 逐位相同**
（`max|Δy| = 0.000000000`），所以「byte 63 = 1」这一格的结论不依赖那次未加锁的运行。

### 4.1 byte 63 = 0x40（**MMD 自己写的那个值**）也是同样的结果

拿到 §3 那条事实之后补了一组 **G = `dense-flag40.vmd`（逐帧 31 个键的 byte 63 全 = 0x40）**，物理打开。
**持锁运行**（见 §9），31 帧 93 个采样，`K-G/oracle.jsonl`：

| 组 | byte 63 | 键 | 帧 0 的 `落下物` | 帧 30 的 `落下物` | x 是否恒 = 键 |
|---|---|---|---|---|---|
| B | 1 | dense (3,5,0) | (3.00000, −588.55292, 0) | (3.00000, −967.25171, 0) | 是 |
| E | 0 | 斜坡 x 0→3 | (0.00000, −588.55292, 0) | (0.00000, −967.25171, 0) | 是（= 帧 0 的键 0） |
| **G** | **0x40** | dense (3,5,0) | (3.00000, **−588.55292**, 0) | (3.00000, **−967.25171**, 0) | 是 |

**逐位比对（`max |Δy|`，31 帧，`落下物`）**：

```text
K-G(0x40) vs caseB(1)   : 0.000000000      ← 逐位相同
K-G(0x40) vs caseE(0)   : 0.000000000      ← 逐位相同
K-G(0x40) vs caseA(0)   : 7.074279785      ← 只是导出窗口相位不同（见 §6.1 的分组）
K-G(0x40) vs caseD(无键): 967.451708973
x 在 K-G 的 31 帧里：min = max = 3.000000000
```

⇒ **byte 63 取 0 / 1 / 0x40 时，MMD 在这一场景下给出逐位相同的物理输出**，而且骨头在**第 0 帧**
就已经在 (3, −588.55, 0)（键姿态是 (3, 6, 0)，差 594.55）——**它一次都没有采纳键姿态**。
这一格从此不再是「无法裁决」。

---

## 5. provenance（现场开关值 / 有没有复位）

```
schema            = mmdm.oracle.provenance/2
collector_sha256  = e44febc0fd941ff22ca87dfc728b21131e5657c94750a5452b72596cebbfe5c2   (scripts/mmd_oracle_collect.py)
collector_path    = C:\Users\korac\Blender\MikuMikuDance\mmdbridge_scripts\mmd_oracle_collect.py
mmd_version       = MikuMikuDance v9.32 x64 (MMDBridge build)
mmdbridge_version = 1.2.4
ExportFPS         = 30   (插件设置 ini：[Settings] ScriptName=mmd_oracle_collect.py / StartFrame=0 / EndFrame=30 /
                          ScriptCallSetting=1 / ExportFPS=30 —— 装在跑之前写入，跑完逐字节还原)
frames            = {start: 0, end: 30}      export_fps = 30.0      mmd_fps = 30.0
objects           = [0]                      bones = {0: [0,1,2]}   matrix_layout = dump_bones（已转置，平移 3/7/11）
switches          = {physics_enabled: <每 case 见 §4 表>, morph_weights: 0, ik_tracks: "untouched"}
physics_reset     = true   ← 本报告所有「物理开」的 case 都做了：
                    先 物理演算→关闭物理(272)，再 常开物理(265)（README 第 4 节第 2 步的「取消勾选再勾上」），
                    然后 复位刚体(268)，再把帧框设成 0 并点 Go（帧框真的接到了：WM_GETTEXTLENGTH = 3）。
                    ★ 注意：菜单 id 269「物理开/关」用 WM_COMMAND 发**没有任何效果**（实测：状态位不动、
                      轨迹与物理打开逐位同类）；真正切世界的是 265 / 272。
model  = assets/fixtures/single-body-drop.pmx  sha256 00045dd945e2fd381d92356d7b0bc8ffcd310235d4f9449b4c9aabfb736b1765
motion = <本 worktree>/.dsh/mmdrun/<case 的 VMD>  sha256 见 §2 与 §8
mmd_executables（采集器自己算的）:
  MikuMikuDance.exe         07516fd3bf1e6b1339836b6773a156f61bdd6f848eeb621fdda012375df313a1
  MikuMikuDance_CHS.exe     882c97dc2ee706acb3501277bf5facc66b82606a006d5337ecb50e2bd4387156
  MikuMikuDance_CHT.exe     8bfc02d0e8edbeb3583fbb05b0ed4729c47fbc561d7858df205e21601ceab4c9
  MikuMikuDance_Console.exe cd79c59c77bb1bd1573390081609f51d0f23d5ee59f54f31be9ab88d573820d8
```

---

## 6. 两个必须写下来的限制（不许被读成结论）

1. **帧 0 是历史量**（仓库 `docs/mmd-oracle-refresh.md` §3.3 已经记过）。实测：同一个模型、同一个动作、
   同样的复位流程，两次运行帧 0 的 `落下物` y 分别是 **−594.12195** 与 **−588.55292**。
   导出开始时刚体**已经在自由落体**（B/E/G 的 y 轨迹逐位相同，A/C/F 的 y 轨迹逐位相同 —— 它们按「同一批」分两组）。
   ⇒ 本次自动化**没有**控制住「导出前那一刻的物理状态」；「用旧 Profile 重跑能得到同一画面」这句话在这一层上不成立。
   ⇒ 拿不到（相位对齐的）逐位对照时，A vs B 只能做**判据级**比较。
   **但后来配齐了**：`K-G`（0x40，持锁）与 `caseB`（1）、`caseE`（0）**逐位相同**，§4.1 那一格是逐位结论。
2. **键的姿态会在物理里被"用掉"却打不赢**：x 恒等于键的 x（播种），y 却是落体。
   这是「MMD 采用还是覆盖」的真实答案的一个侧面 —— **采用（作为初态）**，然后**覆盖**（作为逐帧姿态）。

### 6.1 跨运行比对：物理本身是逐位可复现的，漂的是**相位**

把六组的 `落下物` y 序列两两比（`max|dy|`）：

| 比对 | 结果 |
|---|---|
| **B vs E**（帧对帧） | **max\|dy\| = 0.000000000**（31 帧全部逐位相同） |
| **A vs C**（C 往后错 1 帧） | **max\|dy\| = 0.000000000**（30 帧全部逐位相同） |
| A vs C（不错帧） | max\|dy\| = 14.12 |

再用最小二乘把每一组拟成 `y = c0 + c1·f + c2·f²`：

| 组 | byte 63 | c2（= −加速度/2） |
|---|---|---|
| A（dense） | **0** | −0.050167 |
| F（斜坡） | **1** | −0.050167 |
| B（dense） | **1** | −0.050184 |
| E（斜坡） | **0** | −0.050184 |
| C（dense，物理关过一次又开） | 0 | −0.050201 |

逐位相同的两组是 **A≡F** 与 **B≡E** —— 分组**与 byte 63 的取值无关**（A/F 是 0/1，B/E 是 1/0）；
分组跟的是「导出窗口落在落体的哪一相」。⇒ **把 byte 63 从 0 改成 1 没有扰动物理**：
如果它改变了求值，分组应该沿标志对齐，而不是这样交叉。
（顺带这也说明本仓那个「帧 0 是历史量」的说法要收窄一点写：**物理轨迹本身是逐位确定的**，
运行之间漂的只是**导出窗口的相位/起始状态**，本次观察到的最小差是 1 帧。）

---

## 7. 证据分档

- **【实测】**
  1. MMD 自己的写侧对**物理骨**的键写 `byte 63 = 0x40`、对非物理骨的键写 `0`（§3）。
  2. 物理关时物理骨**逐帧精确等于**键姿态；物理开时**从不等于**（§4 C vs A/B/E/F）。
  3. 物理开时物理骨的 x **恒等于键的 x**（播种自动画姿态），而**坡道键的逐帧变化不被采纳**（§4 E/F）。
  4. `落下物` **没有键**时它停在 **y = 0.20000**（最后若干帧恒定），既不落体、也不在 3（§4 D）。
     （只报这一条观测；y=0.2 与地面盒/球半径的对应关系本次没有单独立项去验，不写进结论。）
  5. 菜单 id 269「物理开/关」发 WM_COMMAND 无效果；265/272 才切世界（§5 注）。
  6. 对 MMD 自己的对话框发 WM_SETTEXT 会让 MMD 以 `0xC0000094` 死掉（§1.3）。
- **【由之推断】**
  7. byte 63 = 0x40 是 MMD 给「物理骨的键」打的标记（写作侧实测；它**是否被读侧消费**本次没有验出来）。
  8. 刚体初态来自「建立/复位那一刻的动画骨姿态」而不是 PMX 静置位（A/B 的 x=3 vs D 的 x≈0.004 是这条的直接证据）。
  9. byte 63 ∈ {0, 1, 0x40} 三值下物理输出**逐位相同**（§4.1）；且在**第 0 帧**骨头就已经在物理位
     （离键姿态 594.55）⇒ 「这一个键把物理关掉、采用键姿态」这种语义**不成立**。
- **【本仓无法裁决】**
  10. MMD 的**读侧**到底看不看这个字节 —— 本次的阴性结果与「根本不读」**无法区分**
     （要分开得拿到一个「读了会有别的影响」的现场，本次没找到）。
  11. byte 63 在**别的现场**上的作用：mode 0 静态骨的键、mode 2 的键、跟随骨、IK 骨、
     以及「物理关掉时它是不是有别的含义」——本次只覆盖了
     **「mode 1 动态刚体宿主骨 + 逐帧稠密键 + 物理打开」**这一种。
  12. **MMD 为什么在物理骨的键上写 0x40**（是「物理帧」标记、还是「这个键属于受物理影响的骨」、
     还是别的）——写作侧的因果本次没有单独立项去分离。
  13. 「标记骨跨帧取哪一帧」——那是票 09。

---

## 8. 复跑（完整命令）

```bash
# 0) 解释器
P=/c/Users/korac/AppData/Local/Programs/Python/Python314/python.exe
cd <worktree>                      # D:\Koracan\source\cpp\mikumikudream\.dsh\wt\preroll-08

# 1) 生成输入（全在本 worktree 的 .dsh/mmdrun/ 下，gitignored；assets/ 一个字节都不动）
"$P" .scratch/physics-preroll/vmd_tool.py make .dsh/mmdrun/dense-flag0.vmd  --bone 落下物 --model 単体落下 --frames 31 --pos 3 5 0 --flag 0  --root-frames 0 30
"$P" .scratch/physics-preroll/vmd_tool.py make .dsh/mmdrun/dense-flag1.vmd  --bone 落下物 --model 単体落下 --frames 31 --pos 3 5 0 --flag 1  --root-frames 0 30
"$P" .scratch/physics-preroll/vmd_tool.py make .dsh/mmdrun/dense-flag40.vmd --bone 落下物 --model 単体落下 --frames 31 --pos 3 5 0 --flag 64 --root-frames 0 30
"$P" .scratch/physics-preroll/vmd_tool.py make .dsh/mmdrun/moving-flag0.vmd --bone 落下物 --model 単体落下 --frames 31 --pos 0 5 0 --ramp 3 0 0 --flag 0 --root-frames 0 30
"$P" .scratch/physics-preroll/vmd_tool.py make .dsh/mmdrun/moving-flag1.vmd --bone 落下物 --model 単体落下 --frames 31 --pos 0 5 0 --ramp 3 0 0 --flag 1 --root-frames 0 30
"$P" .scratch/physics-preroll/vmd_tool.py make .dsh/mmdrun/rootonly-flag0.vmd --bone 落下物 --model 単体落下 --frames 0 --pos 0 0 0 --root-frames 0 30
"$P" .scratch/physics-preroll/vmd_tool.py scan .dsh/mmdrun/*.vmd        # byte 63 直方图

# 2) 一条 case = 一次全新 MMD（脚本自己装采集器、自己写插件设置、跑完逐字节还原、自己拿桌面锁）
FIX=/d/Koracan/source/cpp/mikumikudream/assets/fixtures/single-body-drop.pmx
"$P" -u .scratch/physics-preroll/run_08_mmd_flag.py --case A --vmd .dsh/mmdrun/dense-flag0.vmd  --model "$FIX" --out .dsh/mmdrun/K-A --physics on  --hard-reset --reset-bodies
"$P" -u .scratch/physics-preroll/run_08_mmd_flag.py --case B --vmd .dsh/mmdrun/dense-flag1.vmd  --model "$FIX" --out .dsh/mmdrun/K-B --physics on  --hard-reset --reset-bodies
"$P" -u .scratch/physics-preroll/run_08_mmd_flag.py --case G --vmd .dsh/mmdrun/dense-flag40.vmd --model "$FIX" --out .dsh/mmdrun/K-G --physics on  --hard-reset --reset-bodies
"$P" -u .scratch/physics-preroll/run_08_mmd_flag.py --case C --vmd .dsh/mmdrun/dense-flag0.vmd  --model "$FIX" --out .dsh/mmdrun/K-C --physics off
"$P" -u .scratch/physics-preroll/run_08_mmd_flag.py --case D --vmd .dsh/mmdrun/rootonly-flag0.vmd --model "$FIX" --out .dsh/mmdrun/K-D --physics on --hard-reset --reset-bodies
"$P" -u .scratch/physics-preroll/run_08_mmd_flag.py --case E --vmd .dsh/mmdrun/moving-flag0.vmd --model "$FIX" --out .dsh/mmdrun/K-E --physics on --hard-reset --reset-bodies
"$P" -u .scratch/physics-preroll/run_08_mmd_flag.py --case F --vmd .dsh/mmdrun/moving-flag1.vmd --model "$FIX" --out .dsh/mmdrun/K-F --physics on --hard-reset --reset-bodies

# 3) 读数字
"$P" .scratch/physics-preroll/analyze_08.py .dsh/mmdrun/K-A/oracle.jsonl --keyed 3 6 0
"$P" .dsh/mmdrun/summary.py .dsh/mmdrun          # 一页对照表
"$P" .scratch/physics-collapse/vmd_physics_flag_scan.py .dsh/mmdrun/*.vmd

# 4) MMD 自己写出来的那个字节（往返）
"$P" -u .scratch/physics-preroll/mmd_authored_flag.py --motion .dsh/mmdrun/onekey-flag0.vmd --model "$FIX" --out .dsh/mmdrun/authored --tag before
#    产物 <MMD>/out/ 下（文件名可能被输入法换成全角），拿 §2 的扫描器扫它，看「落下物」那个键的 byte 63。
```

每个 case 的原始证据在 `.dsh/mmdrun/<case>/oracle.jsonl` + `provenance.json` + `run.json`（含每一步的窗口/菜单/字段状态与
两个对话框的截图），驱动日志在 `.dsh/mmdrun/<case>.log`。

---

## 9. 桌面锁与重取记账

- **锁**：`C:\Users\korac\Blender\mmd-desktop.lock`。策略 = 独占创建 + 5 秒退避重试，最多 15 分钟，**不抢**；
  只有「时间戳超过 20 分钟**且**没有任何 `MikuMikuDance*.exe` 在跑」才视为陈旧并接管。
- **等待次数**：`run.json` 的 `desktop_lock.waits` 是机器可读的那一份。**合计等待 0 次成功 + 1 次接管陈旧锁**：
  - 19:35:33 起的 G 组：锁被另一张票持有（owner pid 28980，时间戳 `2026-10-02T11:31:49Z`），
    按规矩**退避等待**（日志里 6 次 `desktop lock busy (owner 28980 since …): waiting`），等到自己 15 分钟预算耗尽放弃；
  - **接管**：`2026-10-02T11:51:52Z`，查到该锁 `owner=28980` 的进程**已经不存在**、
    `tasklist` 里除了我自己的 MMD **没有任何** `MikuMikuDance*.exe`、且时间戳年龄 **1203 s > 1200 s**，
    于是按规矩接管（原文写进 `.dsh/mmdrun/stale-lock.log`：`TAKING STALE LOCK owner=28980 stamp=2026-10-02T11:31:49Z age=1203s`）。
    接管之后每一次运行都是 `waits=0`（锁是我自己的）。
- **因为锁忙而中止的运行**：§9.1 里记了；中止的那几次**没有产出任何数据**，也没有做过一次真输入。

### 9.1 本报告的数字是哪几次运行

| 阶段 | 说明 |
|---|---|
| 第一次（19:03–19:25，**无锁**） | A/B/C/D/E/F 六组都在技控的「同一安装冲突」通告**之后**重跑过，输入输出全在 `.dsh/wt/preroll-08/.dsh/mmdrun/` 下；但那时**还没有桌面锁**（技控的锁通告来在这之后）。§4 表里的数字出自这一批。 |
| 第二次（19:27–19:31，有锁） | 装了锁之后立刻重取的 A/B/C —— **全部失败**：保存对话框不关。原因查出来是**我自己的坐标 bug 与归属判定写错**，不是别的 agent（见下）。失败的一次**没有产出数据**。 |
| 第三次（19:35– ，有锁 + pid 归属检查） | 正在跑。 |

**第二次失败的根因（已修）**：
1. 我一开始用「窗口树祖先」判断「这个像素点是不是我的 MMD 主窗口」，但 MMD 的对话框是**顶层窗口**，不是主窗口的子窗口 ⇒ 检查永远失败；
   改成按**进程 id** 判（`WindowFromPoint` + `GetWindowThreadProcessId`）。
2. 每次点击前先 `WindowFromPoint` 确认像素确实属于本进程，不属于就重新提窗口再试（5 次），**不盲点**。
3. 锁的陈旧判定原本拿 UTC 时间戳和本地时间比，会算出 8 小时的假年龄（危险）—— 已改成 `calendar.timegm` 按 UTC 比。

**误伤记账**：排查过程中我 `taskkill` 过两次 `MikuMikuDance_CHS.exe`（安装目录被技控划给我之前的那一轮，与划给我之后各一次）；
按技控的说明「共享安装从此归本票」，我把这当成自己进程清理，但如果那一刻另一张票正好也在用**共享安装**的 CHS 版，
就会有影响 —— 记在这里，供读完的人判断。19:35 之后我没有再做过无差别 taskkill 之外的动作。

**一句话**：§3（MMD 写侧 0x40）与 §4 里「物理关 = 键姿态 / 物理开 = 从不等于键姿态 / x 播种自键」这三条是本次最强的观测，
它们的运行**在锁之前**；锁之后的重取在定稿时仍在排队（另一张票从 19:31 起持有锁）。**重取一旦落地会追加到这张表**，
在那之前请把「锁保护」这一栏读成「未保护」。

---

### 9.2 安装目录的还原（逐字节）

跑完把 `<MMD>/mmdbridge_scripts/` 与 `<MMD>/mmdbridge_settings/` 还原成**开工时的样子**，复跑者可以自己核：

| 文件 | 开工时 | 现在 |
|---|---|---|
| `mmdbridge_scripts/mmd_oracle_collect.py` | 46802 B，sha256 `674749c841f1984a56523fce5d5b165e98a02557da6acdab4a9199dbc317aafb` | **同上**（从我改之前的那份原样放回） |
| `mmdbridge_scripts/hashing.py` | **不存在** | **已删除** |
| `mmdbridge_scripts/__pycache__/` | 不存在 | **已删除** |
| `mmdbridge_scripts/mmd_oracle_collect.config.json` | 2381 B（= `.dsh/ground/collect/t11-two-key-attribution/` 那一份） | **同上** |
| `mmdbridge_settings/MikuMikuDance_CHS.exe.ini` | md5 `cc5bfbcdd69e006a3fd0bfdc6398c974` | **同上**（脚本每次运行都逐字节还原） |
| `out/dialog_*.png` | 不存在 | 已删除 |

> ★ **有一个例外要说清楚**：最后一次 `K-B` 重取在等锁时被我手动停掉，它的 `finally` 没跑，
> 所以安装里一度留着**我装的**那一版采集器（50617 B）+ `hashing.py`。上面这张表就是**事后**补做的还原：
> 46802 B 那一份是从 `build/legacy_scan/.../scripts/mmd_oracle_collect.py` 找回来的同名同哈希副本，
> 不是猜的。

---

## 要落到文档里的一行（集成时应用）

（票 01 拥有 ADR-0021 / CONTEXT.md，本票只提供文本。下面是**逐字**要应用的内容。）

### 给 `docs/adr/0009`（或 0021 里那条 `MMD 的初态` 断言）的证据分档补记

> **VMD 骨键插值块的 byte 63（本仓旧称「物理演算後」/逐键物理开关）：【有采集】。**
> 在真 MikuMikuDance v9.32 x64 + MMDBridge 1.2.4 上实测（`.scratch/physics-preroll/research-08-vmd-flag.md`）：
> ① MMD 自己的动作写侧会给**物理骨的键**写 `byte 63 = 0x40`、给非物理骨的键写 `0` —— 本仓写侧恒写 0，
> 因此「烘焙产物每键 byte 63 = 0」与 MMD 自产物不一致；
> ② 给 mode 1 动态刚体的宿主骨打逐帧稠密键，物理打开时 MMD **覆盖**这些键（骨头由刚体驱动、从不等于键姿态），
> 但它**读**这些键并把**帧 0 的键姿态**用作刚体初态（此后逐帧的键变化不再被采纳）；
> ③ 把 byte 63 置 `1` 没有让骨头回到键姿态（置 `0x40` 的对照见报告 §9）；
> ④ 结论：**byte 63 不是「这一个键把物理关掉」的开关**（至少不是那种能让键赢的开关）。

### 给 `CONTEXT.md` 的一条新词条（放 `物理骨骼` 之后）

> **物理帧标记字节 (physics-frame marker byte)**：VMD 骨键 111 字节记录里、64 字节插值块的**第 63 字节**。
> 本仓写侧恒写 0；**MMD 自己的写侧对物理骨（被动态刚体驱动的骨）的键写 0x40**。实测：把它置 1
> 不改变 MMD 的求值结果（物理照旧驱动该骨），因此它**不是**逐键的物理开关。本仓读侧不解出它、
> 只作为原字节保留（`io::VmdBoneKey::raw_interpolation`）。
