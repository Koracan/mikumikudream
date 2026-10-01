# 05: 少起进程：先核实能不能一个进程跑多个 op

**What to build:** 把同一模块内的多次 GUI 与 CLI 启动合并到更少的进程里——先核实产品是否支持，再按模块分批做。

**Blocked by:** None（可立即开始）

**Status:** done（核实结论：**能** —— `--window-probe` 收任意多个 `--window-op`，一次进程里按顺序跑完并逐条打 `[STEP]`。按这条缝在 7 个模块里合并了"同一串启动"：逐模块计数 189 → 133，全量整跑 1812 → 1755；两轮全量都是 1609 条全绿、0 skip，逐用例点名逐字相同。边界弄错会红（三个反证）。CLI 侧没有多 op 面，只能逐进程启动。）

- [x] 第一步**核实**：GUI 探针**能**在一个进程里跑多个 op ⇒ 用它（没发明新的命令行面）。CLI 侧不能，理由与证据见「核实」
- [x] 同一模块内的多次启动按语义安全的分组合并：7 个模块，逐模块计数 189 → 133；全量整跑 1812 → 1755（见「冷启次数」）
- [x] 每个用例的**结论**不变：收集到的用例名单逐字相同（`--list` diff 0 行），两轮全量的逐用例点名逐字相同（见「计数账」）
- [x] 反证：三个边界弄错的场景都能红（见「反证」）；「哪些组合不许合并、为什么」列了 7 条
- [x] 计数只进票面，不进 docs

## 为什么

实测：GUI 进程冷启约 1 秒/次、全仓约 283 处调用点，而输入规模很小（多数 0..40 帧）。所以"少起进程"才是真杠杆，"缩规模"几乎买不到时间却会削弱判据。

## 核实（第一步）：一个进程跑多个 op

产品**本来就有**这个面，不用新发明：`--window-probe` 的 `--window-op` 可重复，一次运行按命令行顺序把这串 op 跑完，每条 op 打一行自己的证据（`[STEP] window op <序号> ...`），末尾一行汇总 `[OK] gui window probe: ... ops=<N>`。

证据（一次进程里 3 条 op；命令日志 1/2/3 行、会话从上一条的状态继续 ⇒ 它们是**同一个会话**，不是三次启动拼起来）：

```
$ build/mmdm_gui.exe --window-probe --profile none \
    --window-op open-model:assets/fixtures/single-joint-pendulum.pmx \
    --window-op open-motion:assets/fixtures/single-joint-pendulum.vmd \
    --window-op frame:5
[STEP] window op 0 open-model:... log_delta=1 log_lines=1 ... has_model=1 has_motion=0 ... bones=4 commands=1
[STEP] window op 1 open-motion:... log_delta=1 log_lines=2 ... has_motion=1 start=0 end=40 load_end=40
[STEP] window op 2 frame:5 ok=1 ... log_lines=3 ... frame=5 upload_frame=5
[OK] gui window probe: actions=16 ops=3 log_lines=3 viewport=718x662 ...（rc=0，一次运行）
```

（上面三行是原样的前若干字段，"…"处省略的是同一行其余字段。）

逐条证据行是**每跑完一条 op 就打**的，所以"第 k 条 op 的判据"在这一次运行里和在只跑前 k 条的那次运行里逐字相同（这正是一条**前缀**能被复用的原因，见下）。

**CLI 侧不能**：`mmdm <operator> [--key value ...]` 一次只跑一个算子，没有多 op 面（`-b --python <script>` 是另一条缝：换的是入口，不是同一条命令，拿它顶替会让"判的就是这条命令行"这件事失真）。所以 CLI 的调用点只能逐进程启动——本票在 CLI 侧只做了"同一份输入被反复问同一件事"的缓存（`inspect`），没有合并不同的命令行。

## 合并规则：哪些请求能共用一次启动

只允许两种，两种都要**逐条 op 相同**、且"键"（入口可执行文件 + 不带 op 的参数 + `QT_QPA_PLATFORM` + 父进程的 `MMDM_*` 快照）逐字相同：

1. **同一串 op**：命令行逐字一样的请求 ⇒ 输出当然一样。
2. **已显式预热的更长一串的前缀**：模块在 `setUpModule` 里先跑一次最长的那串（那串本来也有别的用例要跑），之后凡是它的前缀请求直接拿这一次输出——被复用的那次运行里，前缀那几条 op 与单独跑它们完全同序同境，`[STEP]`/`[VIEWPORT]` 的序号也对得上。

会落产物/截图的请求不进这本账（见「不许合并」第 6 条）。字段级实现见各模块的 `launch()`/`probe_launch()`/`inspect_text()`。

## 冷启次数（before → after）

怎么数（复现）：只在 `PYTHONPATH` 上放一个 `sitecustomize.py`，它把 `subprocess.Popen.__init__` 包一层，**只**对 `argv[0]` 的 basename 是 `mmdm.exe` / `mmdm_gui.exe` 的 spawn 往 `$MMDM_SPAWN_LOG` 追加一行 JSON：`argv` + 最外层 `test_*` 帧的模块名 + 那份 env 的 `MMDM_*` 快照 + `QT_QPA_PLATFORM`。行数就是冷启次数。

这是**可数**的量，与机器负载无关（同一台机器上还有别的 agent 在跑，所以本票不用墙钟当证据）。逐模块的 before/after 都在**单独跑该模块的那个进程**里数；计数单位是**模块**（runner 的收集单位就是模块）。单跑某一个类时，`test_62` 的预热那一次仍会起（比改动前多一次启动）；本票的数字全部是"整模块跑"的数。

| 模块 | before | after | 省下 | 合并的是哪一串 | 结论 |
|---|---:|---:|---:|---|---|
| `test_41_fold_agrees_with_the_session` | 63 | 26 | 37 | `inspect --model <miku.pmx> --format json`（38 → 1；键带上模型的 mtime/大小） | Ran 9 OK |
| `test_62_viewport_timeline_binding` | 33 | 26 | 7 | `--smoke-test`（离线 3→1、真窗口 2→1）+ 基准那一串 op 的前缀（3→0，由显式预热供给） | Ran 23 OK |
| `test_67_help_is_visible` | 10 | 6 | 4 | 三条 Help 命令共用的那串 op（3 → 1，再加一条前缀） | Ran 27 OK |
| `test_17_undo` | 32 | 29 | 3 | `inspect --model <miku.pmx>`（4 → 1，同一套缓存） | Ran 20 OK |
| `test_13_gui_shell` | 9 | 7 | 2 | `--smoke-test`（3 → 1） | Ran 9 OK |
| `test_61_outliner_and_properties` | 24 | 22 | 2 | `--smoke-test`（3 → 1） | Ran 35 OK |
| `test_64_window_input_parity` | 18 | 17 | 1 | `--smoke-test`（2 → 1） | Ran 23 OK |
| **合计** | **189** | **133** | **56** | | 全部 Ok（用例数与名单见「计数账」） |

全量（同一条 runner 跑整棵树、in-process；两轮各自单独跑，不并发；每一轮都是 `[OK] 1609 个用例全部通过`、0 skip）：

* before：**1812** 次
* after：**1755** 次（少 **57** 次）

（这张表是"单独跑一个模块"的数，全量那两个数是"一个进程里跑整棵树"的数 —— 两种口径的逐模块分布本来就不一样，所以 57 与表里 56 不必逐位对上；全量的那两个数是整棵树的准数。）

## 反证：把分组边界弄错必须能红

做法：临时把某一层规则改坏（只改键/只改匹配），跑一条本来就绿的用例。

| 弄错的方式 | 用例（控制组=绿） | 弄错后 |
|---|---|---|
| 键里不看注入（`launch_key` 去掉 `MMDM_*`/`QT_QPA_PLATFORM`） | `test_62_viewport_timeline_binding.ScrubbingTest.test_the_live_end_follows_the_edit`（"没有注入"与"注入 `MMDM_TIMELINE_SHRINK_LAST_FRAME=1`"是一对互为对照的注入） | **红**：被顶替的那一次读到 620（干净那次），期望 615 |
| 拿一条 rc=1 的序列当预热头 | `test_62...ViewportPixelTest.test_the_offscreen_probe_uses_the_widget_geometry` | **红**：`[FAIL] window op 3 ledger：命令点名拒绝了（rc=1）` ⇒ 被服务的那条请求拿到 rc=1 |
| 前缀规则放宽成"任意更长的都顶替" | `test_67_help_is_visible.TheAboutTextCarriesEveryRequiredItemTest.test_every_required_item_is_reachable` | **红**：`payload_block(probe, 0, "about")` 在 `setupClass` 里找不到 op 0 是 about 的那一段（拿到的输出里 op 0 是 usage） |

三个场景的控制组（同一份代码、不改规则）都是绿，所以这三条红是边界本身在承重，不是"改了就红"。

## 哪些组合**不许**合并，为什么

1. **同一串 op 但注入或平台不同**：注入就是判据的自变量（`MMDM_WINDOW_ZERO_VIEWPORT`、`MMDM_TIMELINE_SHRINK_LAST_FRAME`、`MMDM_WINDOW_NO_FRAME_CACHE`、`MMDM_TIMELINE_CACHE_CORRUPT`、`MMDM_RHI_BACKEND`、`QT_QPA_PLATFORM` …）。合并 = 把两次不同的实验当成一次（反证第 1 行）。
2. **期望的退出码不同**：一个进程只有一个退出码。"绿组（rc=0）"与"失败路径（rc≠0）"、"运行期失败（rc=1）"与"解析期拒绝（rc=2）"都不能共用（反证第 2 行）。
3. **判据落在整段输出上**：`len(steps(proc))`、汇总行的 `ops=`/`log_lines=`、`steps(proc)[-1]`、`assertNotIn("[HELP]", blob)` 这类读法，一旦输出里掺进别人的 op 就会变（假红或假绿）。这些组要么不进账，要么只按自己的序号读（本票只做"自己的那几条 op 是前缀"这种序号对得上号的情形）。
4. **判据就是"两个独立进程各跑一次再比"**：帧缓存开关前后逐位相同、CLI 与 GUI 产物逐字节相同、两进程同路径导出、`test_70` 的两进程互不污染。合并会让它变成"自己跟自己比"（假绿），这是本票**不碰**的一类。
5. **要"干净会话"的组**：新进程 = 空会话，这是这类用例前提的一部分（`has_session=0`、undo 深度、命令日志长度、真窗口上传账本都会带上前一组）。`trigger:mmdm_action_new_project` 只清会话，不清命令日志/撤销栈/上传账本，所以它**不能**当"把两组塞进一个进程"的分隔符。
6. **会落产物 / 截图的请求**：导出、存工程、`dump-bones:`、`--window-shot`、`--screenshot`、`--timeline-dump`、`--gizmo-dump`、`--viewport-dump`。第二次调用要的是**新产物**，复用会变成"看上一次那个产物"。
7. **CLI 侧**：一次一个算子，没有多 op 面 ⇒ 不许合并（也不许为它发明新的命令行面）。

## 没做成的事

* **没有用"新工程当分隔符"把不相关的绿组合并进一个进程**：见第 5 条。这条路能把数字压得更低，但它把"前提 = 进程刚起"换成"前提 = 产品的重置行为"，判据的承重点变了，本票不做。
* **CLI 侧只做了一件事**：同一份没变过的输入被反复问同一件事的缓存（`inspect`，两个模块）。其余 CLI 重复没合：`test_08_h1`/`test_08_h2` 的 `report --artifacts <manifest.json>`（那次运行里同一 argv 3~5 次）没合——它们的键必须带上被读文件的 `mtime`/大小（`fresh_dir()` 会改写同一路径的 manifest，只按命令行分组会把上一次的结论顶给下一次）；`test_20_project_file` 的重复是 `--timeline-dump`（落产物模式，见第 6 条）。
* **全量档的墙钟不进本票**：这一轮机器上还有别的 agent 在跑，本票只用可数的冷启次数当证据。

## 计数账

* 收集层：`tests/run_all.py --list` 在主检出（改动前）与本工作树（改动后）逐字相同（diff 0 行，两侧都报 408 条名单）。
* 逐用例点名：两轮全量各 1610 行 `<用例名> (module.Class.method) ...` 输出，取出用例名逐字 diff = **0 行**；`... ok` 两侧各 1384 行（其余行是测试自己在同一行夹带了诊断文本，正则抓不到名字），`FAIL|ERROR` 两侧各 **0** 行；两侧都是 `Ran 1609 tests` + `OK` + `0 条 skip`。
* 逐模块：上面那张表的"结论"列就是每个模块自己的 `Ran N tests ... OK`（N 与改动前相同）。

## 全量输出行

两轮都是同一条 runner、同一棵树、各自单独跑（不并发）：

```
$ python tests/run_all.py --mmdm build/mmdm.exe     # before（改动前的用例模块：起跑时 runner 已把全部模块 import 完，我的改动之后才落盘）
Ran 1609 tests in 1832.900s
OK
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1609 个用例全部通过

$ python tests/run_all.py --mmdm build/mmdm.exe     # after（本工作树）
Ran 1609 tests in 1544.456s
OK
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1609 个用例全部通过
```

（那两个秒数是负载相关的：跑的时候机器上还有别的 agent 在跑整跑，两轮都不是空载，不作为结论。）

### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 97aea25；7 个用例模块 + 本票面）。

**★ 核实结论我认（这是本票的第一条）**：`--window-probe` 的 `--window-op` **可重复**，一个进程按顺序跑完整串 op（3 条 op 的 `[STEP]` 序号 1/2/3、会话状态续上、末尾一行 `[OK] … ops=3`、rc=0）⇒ 是**同一个会话**而不是三次启动；CLI 侧**不能**，而它**没有为 CLI 发明新的命令行面** —— 这正是 spec 要的答复形状。

**★ 我用我自己的仪器独立量了它那两个数**（包 `subprocess.Popen.__init__`，只数 `mmdm.exe`/`mmdm_gui.exe` 的 spawn；合并后的树上）：

```text
test_67：spawns = 6（全是 mmdm_gui.exe）—— 它报的 10 → 6 ✔，模块 27 条全绿
test_41：spawns = 26（全是 mmdm.exe）—— 它报的 63 → 26 ✔，模块 9 条全绿
深数：1613 条 / 110 模块（与合并前一致 ⇒ 它没动用例集合）
```

**规则是写在代码里的，不只是写在票面里**（我读过）：`probe_key` 带**显式注入**与**继承的 `MMDM_*`** + profile；会**落产物**的 op（`save-project:` / `export-baked-vmd:` / `dump-bones:`）不进账；`serves_prefixes` 只对**显式预热**的那串开；三条反证（键里不看注入 ⇒ test_62 红；拿 rc=1 的串当预热头 ⇒ 红；前缀规则放宽 ⇒ test_67 红）**控制组均绿**。

**结论不变的证据**：`--list` 两侧 diff 0 行（408 条名单）；两轮全量的**逐用例名** diff 0 行；两侧 `Ran 1609 / OK / 跳过 0 条`。

**★ 我要点名表扬的一处纪律**：它**拒绝**拿秒数当结论（"秒数是负载相关的，跑的时候机器上有别的 agent 在跑"），改用**可数的冷启次数** —— 这正是本仓那条"判决不许随未声明的参数（这里是负载）翻转"。

**我接受的披露**：① 没用"新工程当分隔符"把不相关的绿组塞进一个进程（那会把用例前提从"进程刚起"换成"产品的重置行为"——命令日志/撤销栈/上传账本不重置）；② CLI 侧只做了 `inspect` 的输入缓存（键带模型 mtime/大小），`report --artifacts` 与 `--timeline-dump` 的重复**没合**并给了理由；③ 单跑某一个**类**时 test_62 的预热仍会多起一次（runner 以**模块**为收集单位，票面数字都是整模块跑的）。

**顺带一条环境事实**：合并票 22（`src/**` 注释）之后二进制立刻变陈旧，我第一次想跑模块时被**陈旧守卫拒绝**（它点名了 `mmdm.exe`/`mmdm_io_selftest.exe`/… 比 `src/report/manifest.h` 旧）⇒ 我重建（**带 `MMDM_QT_ROOT`**）后才量到上面那两个数。**这说明守卫在"目标确实在构建图里"时是好的**；票 23 的②管的是**另一种情形**（目标根本不在本次构建图里）。