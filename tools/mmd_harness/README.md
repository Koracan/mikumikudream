# tools/mmd_harness —— 无人值守驱动真实 MikuMikuDance

**这是什么。** 一个只用 stdlib + ctypes 的 Python 包：起一个真的 MMD（MMDBridge build），把 .pmx / .vmd
拖进去，切物理 / 复位刚体 / 走帧，用「文件 -> 导出AVI」让 MMDBridge 逐帧调用仓库的采集器，
最后把安装目录**逐字节**还原。产物是一份 run.json：安装身份、采集器 sha256、输入 sha256、插件设置、
环境、以及还原前后的哈希表。

**家在哪。** 这里是**唯一实现**（窗口与输入、部署与还原、采集器读侧、case 流程、桌面锁、夹具）。
先前那份 `mmd_drive.py` 只是转发壳：老配方还能跑，新代码请直接 import 这个包。

| 文件 | 干什么 |
|---|---|
| `win32.py` | ctypes + user32/kernel32/gdi32/imm32：DPI 声明、找窗、菜单、真鼠标键盘、打字前的英文输入切换与还原、归属检查、WM_DROPFILES、抓图（手写 BMP，不用 Pillow） |
| `mmd.py` | MMD 专属：启动、菜单命令 id、对话框、帧号框、播放 |
| `desktop_lock.py` | 桌面独占锁：真输入之前必须拿到，不抢，两条陈旧判据 |
| `install.py` | 安装解析、部署采集器、插件 ini（UTF-16）、**逐字节还原 + 哈希证据表** |
| `vmd.py` | VMD 骨键字节（含插值块第 63 字节） |
| `oracle.py` | oracle.jsonl 读侧：逐帧骨世界矩阵 + 轨迹 / 帧区间两个查询 |
| `fixtures.py` | 合成夹具：1 根骨 + 1 颗动态刚体的最小 PMX + 打了键的 VMD |
| `scale_motion.py` | 动作侧的倍数样本：同一帧域上任意轨道 × 任意帧数，1× / 2× / 4× 成一家（每个键的值都不同，编辑不会短路） |
| `runner.py` | 一个 case 从头跑到尾 -> run.json |
| `__main__.py` | 命令行入口 |

## 需要什么

* Windows + 一份装了 **MMDBridge 1.2.4** 的 MMD：`d3d9.dll` 与 `mmdbridge_scripts/` 在位，
  并且**跑过一次插件设置**（⇒ `mmdbridge_settings/<exe>.ini` 存在，我们要改的就是它）。
* 解释器：仓库钉的那份 —— `<MMDM_PYTHON_ROOT>\python.exe`。`MMDM_PYTHON_ROOT` 在 `mise.toml` 的 `[env]` 里声明，`mise exec` / `mise run` 会给上它；拿不到就报错，不猜别的解释器。
* 采集器那两份从**仓库**里部署（`scripts/mmd_oracle_collect.py` + `tools/hashing.py`），
  跑完按 sha256 核对「部署的副本 == 仓库那一份」。没有第三方依赖，不用 pywin32 / AutoHotkey / Pillow。

## 怎么跑

```bash
# 解释器只认 $MMDM_PYTHON_ROOT（mise.toml 的 [env] 声明的那份前缀）；下面用 mise exec 起就有
P="$MMDM_PYTHON_ROOT/python.exe"
cd <repo>
export PYTHONPATH=tools

# 0) 这份安装能不能用？（身份 / 可用性 / 候选表）
"$P" -m mmd_harness doctor --install 'C:/Users/korac/Blender/MikuMikuDance'

# 1) 菜单 id 只从活着的菜单栏上读（换版 / 换语言就重读一遍）
"$P" -m mmd_harness menu --install 'C:/Users/korac/Blender/MikuMikuDance'

# 2) 不用 MMD 就能验的那一半：装 -> 立刻逐字节还原 -> 打印哈希表
"$P" -m mmd_harness install-check --install <MMD> --out <工作目录>

# 3) 一个 case 从头跑到尾（产物：run.json / run.log / oracle.jsonl / provenance.json）
"$P" -m mmd_harness run --install <MMD> \
    --case dense-on --model assets/fixtures/single-body-drop.pmx \
    --motion <一个给物理骨打了稠密键的动作.vmd> \
    --out .dsh/mmd-run/dense-on --physics on --hard-reset --reset-bodies \
    --start 0 --end 30 --bone 落下物

# 3b) 没有任何外部资产时的自证：现场生成夹具再跑
"$P" -m mmd_harness run --install <MMD> --case selfproof --generate-fixture \
    --out .dsh/mmd-run/selfproof --physics on --bone faller

# 3c) 工程 case：按菜单 205 打开一份 .pmm，之后的物理 / 帧区间 / 导出 AVI 与 3) 同一条路
"$P" -m mmd_harness run --install <MMD> --case pmm \
    --project <一份 .pmm> --out .dsh/mmd-run/pmm --physics off --start 0 --end 60 --fps 30

# 4) 读 oracle.jsonl（不需要 MMD）
"$P" -m mmd_harness oracle .dsh/mmd-run/dense-on/oracle.jsonl --bone 落下物 --axis y
"$P" -m mmd_harness oracle .dsh/mmd-run/dense-on/oracle.jsonl --bone 落下物 --summary

# 5) 桌面锁：证明第二条路会**等**而不是抢，放锁之后立刻能拿到
"$P" -m mmd_harness lock-selftest
```

库调用：

```python
from mmd_harness import runner, oracle

spec = runner.CaseSpec(case="A", model="x.pmx", motion="y.vmd", out_dir="out",
                       install=r"C:\Users\korac\Blender\MikuMikuDance",
                       physics="on", bone="落下物")
rec = runner.run_case(spec, runner.make_log("out/run.log"))

data = oracle.Oracle.load("out/oracle.jsonl")
data.bone_window("落下物", 0, 30)      # [[frame, x, y, z], ...]（票 08 报告里那张表的形状）
data.series("落下物", "x")             # 每帧一个数
data.window(0, 5, bones=["落下物"])    # 一帧区间的完整 16 数矩阵
```

## 它拒绝做什么

* **安装路径从不猜。** 显式给了 `--install` 或 `$MMDM_MMD_INSTALL` ⇒ **只看它**；
  它用不了就是 RED（报出哪一条不满足、值来自哪里），**不回落**到任何别的安装。什么都没给 ⇒
  按 `install.SEARCH` 的两条候选（`C:\Users\korac\Blender\MikuMikuDance`、
  `D:\Koracan\Blender\MikuMikuDance`）找一遍；一条都不可用就**指名拒绝**：把找过的每一处、
  每一处为什么不算，逐条打出来。两种情况都退 rc=2。这与本仓其它显式路径覆盖是同一条规矩。
* **不做真输入。** 拿不到桌面锁就不点一下、不打一个字，直接中止（run.json 里记 `aborted`）。
* **不按号、也不按映像名杀进程。** 收尾只落在我们自己起的那台进程**手里那份句柄**上
  （`Popen.kill()`）：号会被回收给别人，同一个映像名下也可能有另一个 agent 的 MMD。
* **不把模型放到命令行上。** 载入只走 WM_DROPFILES。
* **不用 WM_SETTEXT 填 MMD 自己的对话框**（见下面第 2 条陷阱）。
* **不写 `assets/`。** 夹具与所有产物只写调用方给的目录（`fixtures.write_fixture()`
  会当场拒绝一个落在 `assets/` 里的目标）。

## 它把哪些陷阱写成了代码

1. **DPI 虚拟化**（通用，见 `docs/agents/windows-pitfalls.md`）。`win32.py` 在 import
   时就声明 PER_MONITOR_AWARE_V2；`dpi_report()` 把生效方式与分辨率记进 run.json 的
   `environment.dpi`。
2. **WM_SETTEXT 填对话框会要命**（通用，同上）。它**确实**写得进去（`WM_GETTEXTLENGTH` 0 -> 1），
   但按「确定」的那一刻 MMD 以 `0xC0000094` 死掉 ⇒ 保存框与 `AVI导出设定` 一律**真鼠标键盘**。
   `win32.bound_set_text()` 只用在主窗口的帧号框（cid 554）上，注释里写明为什么。
3. **归属检查**：真输入之前先 `WindowFromPoint` 确认那个像素属于**我们的进程**（按 pid，不按窗口树 ——
   MMD 的对话框是顶层窗口）。不是我们的就重提窗口再试，绝不盲点。
4. **桌面锁**：`C:\Users\korac\Blender\mmd-desktop.lock`，`O_CREAT|O_EXCL` 独占创建，
   写自己的 pid + UTC 时间戳；拿不到就退避重试（2s 起、×1.5、上限 30s），**不抢**；只有
   「时间戳 > 20 分钟 **且** `tasklist` 里没有任何 `MikuMikuDance*.exe`」才当陈旧锁
   **接管**，并在日志与 run.json 里说明接管了谁（`stolen`）。时间戳比较按 **UTC** ——
   拿本地时间减 UTC 时间戳会算出 8 小时的假年龄，那会让人抢掉一把活锁。`finally` 里释放；
   `lock-selftest` 可以当场证明这套行为。
5. **205 是工程文件（.pmm）打开**，不是载入模型：拿它开 .pmx 会被 MMD 以「このファイルはPolygon
   Movie Maker用ファイルではありません」拒掉。`mmd.MMD.open_project()` 先判扩展名；
   模型 / 动作一律走 `drop()`（WM_DROPFILES，主窗口带 WS_EX_ACCEPTFILES）。
   205 之后是 shell 的「打开文件」框：文件名框（cid 1148）只能用真键盘打进去再回车，
   所以这一段也要先拿桌面锁；认的是「带文件名编辑框的那个 #32770」，不看标题的语言。
6. **269「物理开/关」发 WM_COMMAND 没有效果**（状态位不动、轨迹与物理打开逐位同类）；真正切世界的是
   **265（常开）** 与 **272（关闭）**。
7. **采集器只在 AVI 导出期间被调用**：`RecWindow` 存在期间 MMDBridge 才逐帧跑脚本。
   `runner.wait_for_collector()` 等的是「采集器那个框」或「产物齐 + RecWindow 没了」。
8. **喂进去的动作文件里不许有相机键**（非空相机段会让 MMD 读不到它之后的段）。这是输入纪律，
   harness 不改输入，只把两份输入文件的 sha256 记进 run.json 与 provenance.json。
9. **AVI 落点你控制不了，别假设它在 `out/`。** 保存框的文件名是 DirectUI 元素，只有真键盘能打进去；
   中文输入法开着时那一串会变成**全角**（实测：59 个字符只进去 38 个），于是导出落到
   `<MMD>/bak/<某个子目录>/C：、Users、…avi` 这种名字上（**并且可能覆盖同名的旧文件**）。
   所以打字之前 `win32.english_input()` 先把目标窗口所在线程切到英文：装好英文布局、向窗口请求换布局、
   用 `WM_IME_CONTROL` 关掉那个线程的 IME，认出量到的状态（IME 关掉才算数）才打字；打完按原样放回，
   目标窗口在打字途中没了就按线程找回同一线程的另一个窗口还原。切不到就报错，绝不打字。
   `run.json` 的 `input_layout` 逐处记着切换前后的布局、IME 状态与是否还原。
   落点仍然不假设：交接只搬「开工时清单里没有的文件」；安装里所有 `*.avi` 逐字节记着（见上表）；
   `install_changes_during_run` 把这次运行真正碰过的文件列出来。别把 `listdir(out)` 当新文件清单 ——
   那会把安装里原有的产物一起搬走。
10. **主窗口句柄不是永久的。** MMD 启动期会重建主窗口：抓到句柄、它也应了一声 `WM_NULL`，几百毫秒后
   `IsWindow()` 就成 False、再投消息是 `last_error 1400`。所以 `MMD.drop()` 每次投递之前
   `refresh_hwnd(force=True)` 重新按「类名 + pid」找一个**应声**的窗口，并退避重试；
   `wait_ready()` 在 settle 之后**再确认一次**。失败形态：拿着缓存句柄一路用到底，
   报出来的是「WM_DROPFILES 投不进」，看起来像 MMD 不认拖放，其实窗口已经换了。

## 证据表 / 还原

`run.json` 的 `install_hashes.files` 是逐条
`{path, before{present,size,sha256}, after{...}, identical}`；
`install_restored` + `install_mismatches` 是判据。

要还原的**不止**我们装进去的那几个文件：

| 哪一块 | 记什么 | 为什么 |
|---|---|---|
| `files` | `mmdbridge_scripts/` 与 `mmdbridge_settings/` 逐字节 | 这是**我们**写进去的（采集器 / hashing.py / 配置 / 插件 ini），含 MMD 内嵌 Python 给 `hashing.py` 生成的 `__pycache__/`（新出现的文件与目录一律删掉） |
| `guarded_files` | 安装树下**所有 `*.avi`** 逐字节（超过 64 MB 的只记哈希并报出来） | MMD 的「渲染到 AVI 文件」**只可能覆盖一个 .avi**，而它写哪儿不由我们决定（见下面第 9 条陷阱） |
| `watch` | 安装根与 `out/`（各只看一层）、`bak/`、`UserFile/`、`proj/`（递归）的 (大小, 修改时间) 清单 | 「多出来的文件」一律删掉；这是**名字级**的兜底。判的是 (大小, mtime) 不是字节，所以被守护文件**还回去之后**它仍会出现在 `modified` 里（时间戳变了）—— 字节是否回去看 `guarded_files` 的逐条 `identical` |
| `install_changes_during_run` | 这次运行**真的**多了/改了/删了哪些文件 | 让「MMD 其实写在哪」变成证据，而不是假设 |
| `install_unrecoverable` | 还原不回去的那些（超过上限的被守护文件、被改过却不在守护后缀里的） | 不许静默：它进 `ok` 的判定 |

还原在**每一条错误路径**上执行（`finally`），`Deployment.restore()` 是幂等的：
「新出现的」删掉、「字节变了的」原样写回。

## 这些读数是从哪几份来的

* 本包（impl/mmd-harness）把先前分开写的那几份合成一份：
  * 一份是 `mmd_drive.py`、`run_08_mmd_flag.py`、`vmd_tool.py` 与它们的报告（byte 63 的观测、
    物理骨上的键、安装还原记账表、三个现场事实）；
  * 另一份是 `make_marker_fixtures.py`、`run_09_marker_bone.py`、`analyze_09_marker.py`
    （标记骨跨帧状态的观测：205 是工程文件、命令行给模型的后果、VirtualAllocEx 被拒、归属检查）；
    这些**诊断脚本**当初写在一次性目录 `.dsh/wt/preroll-09/.dsh/mmd-probe/` 下、**没有入库**，
    所以别照那条路径去找；结论与可复跑的入口在已入库的脚本与报告里。
* 本包**不改**那两份现场：只有 `mmd_drive.py` 变成转发壳（一行注释说明家在哪）。

## 本票验证过 / 没验证的

验证过（原始输出在 run.json 与 stdout 里）：

* 部署与**逐字节还原**（`mmdbridge_scripts/` 32 条哈希全同、新出现的文件与 `__pycache__/` 都删掉）；
* 采集器 sha256 == `scripts/mmd_oracle_collect.py`；输入 sha256 与采集器自己写的 provenance 一致；
* DPI 声明生效（`PER_MONITOR_AWARE_V2`，3120x2080）；
* 真输入那一段拿锁、按 pid 判归属、放锁；`lock-selftest` 证明第二条路会等、放锁后立刻能拿到；
* `run` 端到端：票 08 的 dense case 物理开（落下物 x 恒 3.000000；y 帧 0 / 帧 30 落在 -583..-600 /
  -960..-981）、物理关（y 恒 6.000000）、以及**合成夹具**的自证（生成 -> 驱动 -> 读回）；
* 读侧 `oracle.Oracle` / `python -m mmd_harness oracle` 给出上面那两个数；
* 两条**这一轮才踩出来**的现场事实（见上面第 9、10 条陷阱）：AVI 落点被输入法换成全角并覆盖了旧文件
  （按后缀守护把它还回去了）、主窗口句柄在启动期会换掉（投递前必须重新确认）。

**没验证（不要当成事实引用）**：

* **「MMD 在载入模型之后拒绝 VirtualAllocEx」没有在本票复现。** 那是另一个 ticket 在它自己的
  私有安装上的实测；本票在共享安装上**当场量了三个时刻**（起完进程 / 模型对话框还开着 / 点掉对话框之后），
  三次 `VirtualAllocEx` 都成功（值在 run.json 的 `cross_process_alloc` 里）。
  所以这条**不能**当成普遍结论引用 —— 要引用就引用那两个 run 里的三个读数。
  本 harness 的拖放走 WM_DROPFILES（内核替我们 marshal HGLOBAL），**不依赖**这个能力。
* **「把模型放到命令行上」的具体后果**（主窗口不可见、WM_COMMAND 没有反应）—— 同样是另一个 ticket
  的实测；本票只是**不那样做**。
* **帧 0 是历史量**：同一条输入、同一套复位流程，票 08 量到帧 0 的世界 y 跨 **16.7** 单位
  （-599.72 / -594.12 / -588.55 / -583.01）。所以 run.json 记的是**这一次**的读数，
  不许拿它逐位对照另一次运行。要逐位对照，先得能把帧 0 的物理状态钉住。
