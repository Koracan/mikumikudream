# MMD harness：无人值守驱动真实 MikuMikuDance 取观测

工具（唯一实现）在 `tools/mmd_harness/`；配方、id 与序列见 `tools/mmd_harness/README.md`。

## 0. 什么时候用

起一个真的 MMD（MMDBridge 构建），把 .pmx / .vmd 交给它，切物理 / 复位刚体 / 走帧，用「导出 AVI」让采集器
逐帧采下骨骼世界矩阵，最后把安装逐字节还原并写一份 run.json。

| 用它 | 不要用它 |
|---|---|
| 问「**真实 MMD** 在这份字节上怎么做」（键 vs 物理、插值块第 63 字节、相位、复位的效果） | 判**我们自己的**物理 / 求值对不对：这里没有 ground truth，判产品用平台的判据与 oracle 资产 |
| 复核一份采集的真值**是关于哪份字节**的（输入 sha256、采集器 sha256、插件设置） | 当一般 MMD 自动化用：它只覆盖「载入 -> 物理 -> 导出 AVI」这一条路 |
| 自证：`--generate-fixture` 现场造样机，不依赖任何外部资产 | 判夹具本身对不对：**夹具错了，跑出来的东西什么也证明不了** |

## 1. 硬规则（每条都带它的失败形态）

1. **安装路径从不猜。** `--install <MMD 目录>` 或 `$MMDM_MMD_INSTALL`。显式给了却用不了 ⇒
   **RED、不回落**（rc=2，报出哪一条不满足、值来自哪里）；什么都没给 ⇒ 按 `install.SEARCH` 的候选找，
   一条都没有 ⇒ **指名拒绝**（逐条列出找过的地方与原因），也是 rc=2。
   失败形态：回落会让人以为跑的是这份安装 ⇒ 「这份真值关于哪份字节」当场不可知。
2. **真输入之前必须持有桌面锁。** `C:\Users\korac\Blender\mmd-desktop.lock` 独占创建，写自己的 pid +
   UTC 时间戳；拿不到就退避等待、**不抢**；只有「时间戳 > 20 分钟 **且** 没有任何 `MikuMikuDance*.exe`」
   才当陈旧锁接管并**说出来**；`finally` 里释放。拿不到就不点一下、不打一个字。
   失败形态：两个 agent 共用一张桌面时，合成点击会落进别人的 MMD 里。
3. **安装逐字节还原，哈希表就是证据。** 部署的每个文件、安装树下所有 `*.avi`、以及一个名字级观测清单
   （安装根、`out/`、`bak/`、`UserFile/`、`proj/`）在开工时记账，`finally` 里还原；
   判据是 `install_restored` / `install_mismatches` / `install_unrecoverable`。
   失败形态：MMD 写哪儿由**它自己的保存框**决定（输入法全角会把路径换成 `C：、Users、…avi`），
   「只动了我们装进去的那几个文件」是错的假设。
4. **每一趟都留一份 provenance，失败也留。** `run.json` = 安装身份 + 采集器 sha256 + 输入 sha256 +
   生效的插件设置 + 环境 + 哈希表；失败时还有 traceback 与当时的窗口快照。
   失败形态：没有它，下一次只能靠重跑才知道现场长什么样。
5. **帧 0 是历史量。** 同一条输入、同一套复位流程，帧 0 也会散开（实测跨度 16.7 单位）。
   只报**这一次**的读数；要比两次运行，先在同一趟里放一个对照臂。

## 2. 一次 run 留下什么

| 产物 | 是什么 |
|---|---|
| `run.json` | 上面第 4 条那份记账（`install_hashes` 是还原前后的逐条哈希表） |
| `oracle.jsonl` | 采集器的逐帧逐骨世界矩阵；读它用 `oracle.Oracle` 或 `python -m mmd_harness oracle` |
| `provenance.json` | 采集器自己写的：它在跑的那份副本的 sha256、输入的 sha256、开关值、帧区间 |
| `run.log` / `*.bmp` | 现场日志与对话框截图（别的进程的控件文本读不到，图是唯一的直接证据） |

## 3. 细节在哪

* 配方、命令、菜单 id、每条陷阱的代码位置、验证过 / 没验证过什么：`tools/mmd_harness/README.md`
* 通用 Windows 陷阱（DPI 虚拟化、用消息填对话框会弄死程序）：`docs/agents/windows-pitfalls.md`
* 它产出的观测：`.scratch/physics-preroll/research-08-vmd-flag.md` 与同目录 `evidence/README.md`
  （第 63 字节的观测、物理骨上的键、安装还原记账表）
