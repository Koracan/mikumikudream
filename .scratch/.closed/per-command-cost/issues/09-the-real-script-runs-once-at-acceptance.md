# 09: 收尾：真脚本跑一遍

**What to build:** 一份与那次试用**同形状**的 268 条脚本（同一台机器、同一套 API、同样的命令数、导出预览形状），在验收时跑一遍，与**今天现测的基线 219.6 s** 比。这一次读数**不进测试**。

**Blocked by:** 06、08

**Status:** done（分支 `pcc/09-acceptance`；读数与生产者见文末 ## Comments）

- [x] 脚本跑得完：不再被自己的超时杀掉，`ok` 为真、退出码 0
- [x] **比例闸**：与基线比达到规格里定的比例；闸的数字在**同一台机器上现测之后再定**（先测再定），并写明机器前提
- [x] 脚本住仓库外真资产旁边，与那次试用那份**并存**：原件保留（它是历史证据），新件是新 API 的等价版本
- [x] 规格与票面点名那个坑：改了 API 的旧脚本会以 `TypeError` 的形式"跑得很快"
- [x] 读数写进票面（含逐条 `duration_ms` 的 min / 中位 / max 与那条 268 条一次请求的总墙钟）
- [x] 不做：把它搬进测试——它只在验收跑一遍

## Comments

**收账（分支 `pcc/09-acceptance`；下面每一个数都带生产者）。**

### 0. 形状与两个前提

**形状**（那次试用那一跑的形状，一条不差）：

* 一台**真窗口**（`--port 0`、`QT_QPA_PLATFORM=offscreen`、空 `MMDM_DATA_DIR`），真资产 `.dsh/tda/miku.pmx`（206 骨 / 25164 顶点）+ `.dsh/lamb/lamb-long.vmd`（15037 骨键、帧域 0..7191），会话 profile `stable`（物理开）。
* **一条 `run_script` 请求**（`script_path` 指向那份脚本）承载全部 **268 条**会话命令 —— 不是一条命令一条请求（那是票 01 那张票的诊断缝）。
* **导出预览形状**：本族的默认还是 `export`（模式那一格与切模式那条会话命令属于另一族），而**控制端口驱动的窗口按构造就是导出预览** —— 这一条是**说出来的**，不是默默假设的（`state` 里没有那一格可读，所以这里不假装它是读数）。
* 读数只来自**一次真跑**：墙钟在这里量，`duration_ms` / `queue.waited_ms` / `state` / `phases` 都是产品自己答的。

**机器前提**（两份 JSON 的 `premise` 那一格，原文）：`measured on an awake machine: Windows-11-10.0.29683-SP0, AMD64, 14 cpus (numbers move with the machine and with load - read a difference across two runs, not an absolute)`。醒着的机器、同一台、同一场，两次测量之间没有别的活。

**两版二进制**（`sha256`）：

| 臂 | 二进制 | sha256 |
| --- | --- | --- |
| 基线 | `<主检出>/.dsh/tmp/pre-pcc-mmdm_gui.exe`（票 01 之前那次开发构建） | `f56f977eb3454882…` |
| 当前 | 工作树 `build/mmdm_gui.exe`（`mise run build` 现建） | `addfd02e76606312…` |

### 1. 那份脚本：住在仓库外、真资产旁边，与那次试用那份并存

生产者（**只写脚本**，不起窗口、不出读数）：

```
python tools/per_command_baseline.py --script-only \
  --out C:/Users/korac/.playground --script-name complex_edits_268_current_api.py
```

```
[BASELINE] script      C:\Users\korac\.playground\complex_edits_268_current_api.py
[BASELINE] script_sha256 3fa16fac31cb43c1dfd41561c48436f1779f8d28b2aa029ae41a92e873ac0f3e
[BASELINE] script_lines 279
[BASELINE] commands    268
[BASELINE] wrote       yes
```

* **sha256 `3fa16fac31cb43c1dfd41561c48436f1779f8d28b2aa029ae41a92e873ac0f3e`**、279 行、**268 条**会话命令、10128 字节（与票 01 那份 `complex_edits.py` 逐字节相同：前 16 位 `3fa16fac31cb43c1` 对上）。
* 它与那次试用的原件**并存**：`C:/Users/korac/.playground/complex_edits.py` 一个字节都没动（跑前跑后 `sha256` 都是 `1c3d56d36cbaf65ef4c69ac3d9169b5b67b08386ef0791efecdcb152e731ea38`，3774 字节）。
* `tools/` 的改动（这一票唯一的仓库内改动）是四个开关：`--script-name`（给新 API 那一份一个自己的名字，免得覆盖原件）、`--script-only`（只写脚本）、`--script-path`（跑一份**已经在那儿**的脚本，读数因此指名它读的是哪个产物）、`--once`（整段脚本作为**一条** `run_script` 请求跑 —— 本票与那次试用的形状）。生成器一处没动：`plan_complex()` / `script_text()` 就是票 01 那一份。

### 2. 比例闸（先测，再定，再判）

**原始秒数先打**（两条臂各自的 `--once` 一跑，同一个生产者）：

```
[基线臂] [BASELINE] one request: wall_s 201.085
         duration_ms 201021  queue.waited_ms 0  ok True  exit_code 0
         state.commands 273  state.undo_depth 127
[当前臂] [BASELINE] one request: wall_s 146.149
         duration_ms 146024  queue.waited_ms 62  ok True  exit_code 0
         state.commands 273  state.undo_depth 131
```

| 臂 | 墙钟 s | `duration_ms` | `queue.waited_ms` | `ok` | 退出码 | `state.commands` | `undo_depth` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 基线（`pre-pcc-mmdm_gui.exe`） | **201.085** | 201021 | 0 | true | 0 | 273 | 127 |
| 当前（`build/mmdm_gui.exe`） | **146.149** | 146024 | 62 | true | 0 | 273 | 131 |

生产者（同一个工具，两次各一条请求）：

```
python tools/per_command_baseline.py --once \
  --gui "D:/Koracan/source/cpp/mikumikudream/.dsh/tmp/pre-pcc-mmdm_gui.exe" \
  --script-path "C:/Users/korac/.playground/complex_edits_268_current_api.py" \
  --out "C:/Users/korac/.playground/per-command-cost-acceptance/baseline"
python tools/per_command_baseline.py --once \
  --gui "D:/Koracan/source/cpp/mikumikudream/.dsh/wt/pcc-09/build/mmdm_gui.exe" \
  --script-path "C:/Users/korac/.playground/complex_edits_268_current_api.py" \
  --out "C:/Users/korac/.playground/per-command-cost-acceptance/current"
```

* 比例（墙钟）：**201.085 / 146.149 = 1.376**；按 `duration_ms` 是 201021 / 146024 = **1.377**。省下 **54.9 s（−27.3%）**。
* 票面点名的参考值：规格里那次试用的 **219.6 s** 是**那次**的读数（同一台机器、同样的形状、另一个脚手架，还多一条 `state()` 请求）。这里**不拿它当闸的分母** —— 它是参照，闸是**上面这两个数**之间的比。一致性检查：基线臂 201.085 s 与 219.6 s 差 −8.4%，同量级、同一个形状。
* **闸：比例 ≥ 1.25**（实测 1.376，留 **9%** 余量）。两条臂各只跑一遍（本票只跑一次），余量按"单跑 + 残余项不受本族影响"给：剩下那 146.1 s 里 **69.6% 是位置项**（见 §5），本族一个字节都没动它。
* 机器前提同 §0。**换机器先读成前提差异**，不要把绝对秒数当回归。

### 3. 那一条请求的分相读数（当前臂，请求前后各读一次 `op=phases`）

生产者：`tools/per_command_baseline.py --once`（原始读数 `C:/Users/korac/.playground/per-command-cost-acceptance/current/one-request-baseline.json`）。请求前（刚开完会话）六相全 0（只有 `state_and_log` 10 次 0.04 ms），下表是"请求后 − 请求前"：

| 相 | `calls` | `ms` | 占 `duration_ms` |
| --- | --- | --- | --- |
| `evaluation_replay` | 398 | **101764.8** | 69.7% |
| `edit_digest` | 366 | **37692.2** | 25.8% |
| `viewport_assembly` | 366 | **6169.9** | 4.2% |
| `outline_and_live_range` | 132 | 4.9 | 0.003% |
| `state_and_log` | 1080 | 4.8 | 0.003% |
| `motion_encode` | 0 | 0.0 | 0 |
| **六相合** | | **145636.5** | **99.7%** |

基线臂**读不到**相位：那版二进制没有 `phases` 这条 op，它的具名拒绝照原样记在 JSON 里 —— `control_port: refusing: no request op named 'phases' (it declares: status / run_operator / run_script / widgets / kill); nothing was done`。读不到就说读不到，不拿 0 冒充。

### 4. 逐条读数（另一条缝：一条命令一条请求）

生产者：`python tools/per_command_baseline.py --gui <工作树>/build/mmdm_gui.exe --script-name complex_edits_268_current_api.py --out C:/Users/korac/.playground/per-command-cost-acceptance/per-command`（同一份脚本、同一份资产、同一个会话形状；这是票 01 的诊断缝，**不是**闸那条缝）。268 条全部 `ok`、`failed_commands=[]`、`sum_duration_ms=149438`、`sum_waited_ms=6275`、整跑 222.7 s（含每条请求自己的地板）。

| 逐条 `duration_ms` | ms |
| --- | --- |
| min | **20** |
| 中位 | **258.5** |
| max | **2021** |

| kind | 条数 | 和 ms | 均值 ms | 中位 ms | max ms |
| --- | --- | --- | --- | --- | --- |
| `edit_pose` | 111 | 112814 | 1016.3 | 1158 | 2021 |
| `keypose` | 72 | 34830 | 483.8 | 250 | 1635 |
| `select_bone` | 17 | 355 | 20.9 | 21 | 22 |
| `set_frame` | 68 | 1439 | 21.2 | 21 | 26 |

逐条的相位和（同一份 JSON 的 `phase_sums_ms`）：`evaluation_replay` 100719.8 / `edit_digest` 34685.0 / `viewport_assembly` 4457.3 / `outline_and_live_range` 4.8 / `state_and_log` 10.1 / `motion_encode` 0.0。

对照（票 01 同一条缝的旧读数）：`select_bone` 均值 455.8 ms、`set_frame` 均值 493.8 ms、六相合 240.8 s —— 只读命令那一笔现在落到 **21 ms**，那正是本族把规模项摘掉的地方。

### 5. 残余（如实，带算术）：位置项还在，它是**实时预览那一族**的活

本族摘掉的是**规模项**（摘要 4 遍 → 成对、产物编码不再替谁编、视口装配 3 遍 → 按需、活范围与大纲不再每命令重建）。**位置项一个字节没动**：在导出预览里，任何真的改了编辑数据的命令都把世界作废，下一条需要姿态的命令就从起始帧连续重放到你站的那一帧。

用 §3 的分相读数算：

* **位置项** = `evaluation_replay` **101.8 s** = 那 146.1 s 墙钟的 **69.6%**（占 `duration_ms` 69.7%）。
* 还剩的规模项 = `edit_digest` 37.7 s（25.8%）+ `viewport_assembly` 6.2 s（4.2%）= **43.9 s（30.1%）**。其中摘要那 366 次 = 183 条真的改了值的编辑命令 × **成对**（改前 / 改后各一遍）—— 那是**值契约**（写回缝与篡改探测的入口），规格 §六把它登记成独立项；本族只把**遍数**从 4 降到成对，**没有**让它平。
* 其余（`motion_encode` 0、活范围、大纲、状态日志）合计 **< 15 ms**。

所以：**这 146.1 s 里七成是位置项，它是导出预览按语义该付的钱**；要把它变成实时预览那一份（从当前状态续、按现实时间推进），是 ADR-0035 实现那一族的事，不是这一族的。§6 的实时预览那一条对照读数就是那一族将要买到的东西。**这两笔账不混着说。**

### 6. 两条对照读数（**不是闸**；另一个面：无窗口，什么都不装配）

生产者：`python C:/Users/korac/.playground/per-command-cost-acceptance/headless_arm.py`（把同一份 268 条脚本交给 `build/mmdm_gui.exe python --script run_timed.py --model … --motion … --preview <export|real-time>`，脚本自己用 `time.perf_counter()` 量那一段；原始输出 `headless-arms.log`）。

| 臂（同一份脚本、同一个二进制、同一台机器） | `perf_counter` 脚本 s | 整进程墙钟 s | rc |
| --- | --- | --- | --- |
| `--preview export` | **146.568** | 147.562 | 0 |
| `--preview real-time` | **63.719** | 64.742 | 0 |

（重跑一次：export 148.236 / real-time 64.208 —— 两次差 ≤1.2%。）

* **这是一个不同的面**：没有窗口，所以**什么都不装配**（`QRhiWidget: No QRhi`、`has_window=0`），也没有控制端口那条往返；因此这两个数**不与** §2 的闸比，它们是"同一串命令在两条路上值多少"的对照。
* 两条都 `rc=0`、`Undo depth: 131`、`Commands executed: 269`（同一串命令走完了）。
* **实时预览那一条就是另一族要买的数**：同一份 268 条命令从 146.6 s 掉到 **63.7 s**（再省 56.5%，比例 2.30）。它证明位置项那 101.8 s 是可以被"从当前状态续"消掉的 —— 但那要在**实时预览**那条路上做，本族不做。

### 7. 反例：写给旧 API 的脚本"跑得很快"

生产者：`python tools/per_command_baseline.py --once --script-path C:/Users/korac/.playground/complex_edits.py --out …/original-script`（**原件一个字节没动**，`sha256 1c3d56d36cbaf65e…`）：

```
[BASELINE] one request: wall_s 0.178
[BASELINE] duration_ms 53  queue.waited_ms 63  ok False  exit_code 1
[BASELINE] state.commands 5  state.undo_depth 0
[BASELINE]   edit_digest 0 / evaluation_replay 0 / motion_encode 0 / outline_and_live_range 0 / viewport_assembly 0 / state_and_log 7 次 0.027 ms
```

```
Traceback (most recent call last):
  File "<console>", line 7, in <module>
  File "C:\Users\korac\AppData\Local\mise\installs\python\3.14.7\Lib\json\__init__.py", line 345, in loads
    raise TypeError(f'the JSON object must be str, bytes or bytearray, '
                    f'not {s.__class__.__name__}')
TypeError: the JSON object must be str, bytes or bytearray, not dict
```

第 1 条命令（`json.loads(mmdm.session.state())`）就死：`state()` 现在返回**已解析的对象**。0.178 s、六相全 0、`undo_depth 0` —— **这就是"改了 API 的旧脚本看起来像个大胜"那条坑**：它不是快，它是一条命令都没跑完。这个数不能与 §2 的读数并列读。

### 8. 一条如实的旁注（不是本票的判据，也没查到底）

记 `state.commands` / `undo_depth` 时发现：同一条脚本、同一个会话形状，两版二进制的**撤销深度不一样**（基线臂 **127**，当前臂 **131**），`state.commands` 都是 273。顺手量到的（生产者：`C:/Users/korac/.playground/per-command-cost-acceptance/undo_trace_arm.py`，逐条 `undo_depth` 轨迹）：

* 前 28 条（第一组，帧 0..60）两版**逐字节相同**（骨矩阵 sha256 都是 `7d266a75dbd7da05…`，`undo_depth` 19/19）。
* 第一处分岔在 **#76 `keypose(None, 300)`**（骨 1，刚在 #75 改过 `py`）；"这一步加没加一格"不同的命令一共 **8 条**，全是 `keypose`（#76 / #114 / #117 / #120 / #123 / #126 / #129 / #264），净差 +4。
* 前 77 条之后两版的骨矩阵**已经不一样**（`prefix_arm.py`：41615 vs 41648 字节），整串跑完 206 根骨的旋转分量全不同；而一个 4 条命令的最小复现（选骨 1 → `set_frame(300)` → `edit_pose('py', 20)` → `keypose(None, 300)`）两版**完全一致**。
* **没有查到底**：它随历史而变（最小复现不红），而本票**不改任何产品代码**。这一条留给本族的人：规格的红线写着"同一串命令之后的会话状态 / 撤销深度与游标逐字相同"，在这条 268 条的脚本上不成立（要么是某一票有意改了 `keypose` 的写回判定，要么是一条没被快档判据覆盖的差异）。**读数照记，结论不下。**

**已查到底（tech lead，验收之后）：**上面那条差异是**票 06 有意修掉的一条潜伏缺陷**，不是语义倒退。`SelectBone` 从前先走 `ensure_frame()`，而 `ensure_frame()` = `evaluate_at(request_.frame)` —— `request_.frame` 是**会话装载那一刻**的帧（端口的脚本路上没人再更新它），`go_to` 顺手把**会话的显示帧**写成它。实测（控制端口一条 `run_script`，读命令日志那一行的 `frame N written`）：`set_frame(300)` → `select_bone(0)` → `edit_pose('rx', 0.3)` 在旧版写进**帧 0**（并把会话的帧挪成 0）、在新版写进**帧 300**。所以「第一处分岔在 `keypose(None, 300)`」正是这 8 条命令的编辑落点不同导致的，而 4 条命令的最小复现不红，是因为它没有 `select_bone` 这一步。规格 §五 已把这条**具名例外**与实测写进去；差异由 `tests/test_107_…` 的形状判据钉住。对本票的比例闸而言方向**有利**：旧臂把那些编辑写在帧 0（零帧重放），新臂写在脚本点名的帧（要重放），所以 **1.376 是下界**。

### 9. 跑法 / 没做的

* `mise run build` → `[OK] …\build\mmdm.exe`（当前臂用的 `build/mmdm_gui.exe` 就是这一次建的）。
* `mise run test`（本票改了 `tools/`，所以**快档整跑一遍**，不只跑判 `tools/` 的那几个模块）→

  ```
  [INFO] tier=fast jobs=8 pattern=test_*.py elapsed=179.1s perf=7
  [RESULT] passed 2188, failed 0, errored 0, skipped 0, unknown 0
  [FILE] build/test-results/20261010T040645Z-fast-j8.txt
  [OK] tests
  ```

  （`perf=7` 是测试机器自己的"块耗时超阈值"计数，与这一票无关：本票一条用例都没加。）
* **没有加任何用例**：本票只在验收跑一遍（规格 §五：真脚本只在验收跑一遍、不进测试）。
* **没进仓库**：那份脚本与全部原始读数都住在仓库外（`C:/Users/korac/.playground/per-command-cost-acceptance/`）；进仓库的只有票面与 `tools/per_command_baseline.py` 那四个开关。
* **没做的**：全量档（`--tier full`）没跑；基线臂只跑一次整段（票面要的形状），没有把它拆成 268 条再跑一遍。

### 10. 独立复核（tech lead，在最终树上重测，与上面那条读数无关的第二次）

整族合入并在 `main` 上跑完全量档（2592/0）与自检档（217/0）之后，我在**同一台空闲机器**上把两条臂各重跑了一遍，用的还是那份脚本（sha256 `3fa16fac…`）与同一条 `--once` 形状：

| 臂 | 二进制 | 墙钟 s | duration_ms | ok / 退出码 | commands | undo_depth |
| --- | --- | --- | --- | --- | --- | --- |
| 基线（`.dsh/tmp/pre-pcc-mmdm_gui.exe`） | 改动前那份 | **197.535** | 197400 | true / 0 | 273 | 127 |
| 当前（`main` 现建） | `build/mmdm_gui.exe` | **144.767** | 144653 | true / 0 | 273 | 131 |

比例 **1.3645**（按 `duration_ms` 1.3646）⇒ 闸 ≥1.25 **过**。当前臂六相合 144242.3 ms = `duration_ms` 的 **99.7%**（`evaluation_replay` 100319.5 / `edit_digest` 37721.7 / `viewport_assembly` 6192.0 / 其余 <10 ms），与上面那条读数的结论一致；基线臂读不到相位（那条 op 在改动前不存在，具名拒绝照记，没有当成 0）。生产者：`python tools/per_command_baseline.py --once --gui <exe> --script-path C:/Users/korac/.playground/complex_edits_268_current_api.py --out <dir>`；机器前提同上（Windows-11-10.0.29683-SP0 / AMD64 / 14 cpus，醒着、无别的负载）。
