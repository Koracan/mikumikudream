# 07: 下一个尾巴：`test_01_python_home` 的 73 秒

**What to build:** 把当前快档最大的那个块查清楚。合并后的实测：`test_01_python_home` 是**一个整模块块、72.9s**，比第二名（`test_79_physics_long_range` 57.8s）还高 —— 01/02 之后尾巴已经换了主人。先测量再决定做什么。

**Blocked by:** None（先测量）

**Status:** done（结论 ②：它不是尾巴，也不是负载敏感的；它是"把整份 CPython 前缀的 `Lib/` 搬 6 遍"的不可再分固定成本，声明块买不到整跑墙钟。真正的杠杆是让 `Lib/` 只搬一遍 —— 74.4s → 19.1s 的那一半就摆在那里）

- [x] 测量：逐用例耗时分布；是单条用例独占还是很多条叠加；模块自己的 setup 占多少；对负载是否敏感（同一模块串行与并发各一次）—— 全部读数原样贴在下面「实测读数」
- [x] 结论三选一：**② 它是不可再分的单条固定成本**（八条里六条各自一次 `shutil.copytree` 前缀 `Lib/`，每条都真的搬 394 MB / 11067 个文件）；票 01 那条"等一个永远等不到的东西"的先例查过了 —— **没有等待循环、没有超时预算**，没有可提前判否的东西。**并且 ① 被实测否掉**：这个模块不是尾巴（t=0.0s 起、t=74.4s 止，整跑 152.4s 才结束，之后还有 47 个工作项收尾），划块不能减少总工作量、所以动不了打包地板
- [x] 要动的改动按既有纪律带正控 + 反证；墙钟数字带负载前提 —— **本票没有改动任何被测文件**（结论 ②/③ 都不许靠分块），所以"正控 + 反证"落在**结论本身**上：`--pattern` 单模块 × 两个前缀的正控 + 反证、以及把"① 有没有用"做成可红的算账（见「反证与控制组」）
- [x] 票面记：合并后 fast 档 125 块里 ≥30s 的四块（74.4 / 59.2 / 49.0 / 38.0）与 8 工位打包地板的关系，以及"整跑墙钟还剩多少是可回收的"—— **地板 139.7s、实测墙钟 153.5s、可回收 13.8s；而这个模块整条删掉也只值 10.5s**

## 为什么单开一票

本 feature 的目标（用户故事 1）已经达成（282 → 149.5s）。剩下的收益在这一个模块上：它是现在唯一还在尾巴位置的重块。开成票是为了让"下一步该看谁"这件事有个所有者，而不是只活在交接报告里。

## Comments

### 结论（先说结论，后面全是支撑它的读数）

**② 它是不可再分的单条固定成本** —— 而且票面预设的两条前提（"它是尾巴"、"它对负载敏感"）经实测**都不成立**。

1. **它不是尾巴。** 照 125 块逐块耗时重放调度模型（8 工位、按模块名提交、空工位领下一个）：
   这个工作项 `t=0.0s` 被派发（第一批），`t=74.4s` 结束，而整跑 `t=152.4s` 才结束 —— **整跑比它多活 78.0s，之后还有 47 个工作项收尾**。真正的尾巴是
   `test_run_all_result_file/whole-module`（t=132.3s 起、t=138.5s 止的那一批里最晚的一个）。
2. **它对负载不敏感（这条把票面的 ③ 也否掉了）。** 同一台机器、同一份二进制、同一份源码，
   只把**被搬的那份 CPython 前缀**换掉：

   | 被搬的前缀 | `Lib/` | 单模块 j=1 | 整跑 j=8 |
   |---|---:|---:|---:|
   | `mise\...\python\3.14.7` | 1837 文件 / 32.1 MB | **10.9s** | **19.1s** |
   | `Programs\Python\Python314`（本仓 `MMDM_PYTHON_ROOT` 默认那份，也就是 `mise run test` 真正用的那份） | 11067 文件 / 394 MB | **59.3s** | **74.4s** |

   **两组比值各比各的：**

   | 变的那个 | j=1 那一列 | j=8 那一列 |
   |---|---:|---:|
   | 负载（j=1 → j=8 整跑） | 10.9 → 19.1s = **+75%** | 59.3 → 74.4s = **+25%** |
   | 前缀（小 → 大） | 10.9 → 59.3s = **5.4x** | 19.1 → 74.4s = **3.9x** |

   **它是"搬多少"的函数，不是"机器多忙"的函数**（同前缀、同一台机器：`-j 8` 只让它涨 25–75%；换前缀涨 3.9–5.4 倍）。
3. **票 01 那条"是不是在等一个永远等不到的东西"的先例查过了：不是。** 这个模块源码里没有任何等待循环、
   没有任何超时预算、没有 headless 分支问题。全部 65s 是 `shutil.copytree` + `shutil.rmtree` 的真实文件 I/O，
   加上 11 次真的进程启动（每次实测 0.07–0.14s）。没有可提前判否的东西 —— 这是"真成本"，不是"白等"。
4. **① 声明块这条被实测否掉，理由是构造性的不是经验性的**：划块**不减少总工作量**，所以它动不了 8 工位打包地板；
   而这个模块又不是尾巴，所以也没有"缩短最长项"可赚。七次整跑的重放里，把它拆成 2/4/6/7/8 块，
   整跑墙钟的变化是 **≤ 0.7s，两个方向都有**（就是噪声）。

### 那"该换什么杠杆"（交出去，下一票的输入）

**让 `Lib/` 只搬一遍，而不是六遍。** `Lib/` 那一整棵目录树**八条用例里没有任何一条改过它**：
被改的只有 `runtime/*._pth`（两条）、`runtime/python314*.dll`（一条）、以及
`test_a_broken_runtime_next_to_the_exe_is_red_by_name` 那条 `shutil.rmtree(runtime)`（把 `runtime/` 整个删掉）。

* **收益已经被同一次实验量出来了**：同一棵树、同一个二进制、同一台机器，只换前缀 —— **74.4s → 19.1s**。
  按打包地板算，这一项值 **(74.4 − 19.1) / 8 ≈ 6.9s** 地板，是目前任何单点里最大的一个。
* **具体怎么做**：每条用例保留自己私有的 `runtime/`（exe / `python.exe` / dll / `._pth`，都很小），
  `runtime/Lib` 改成指向**共享那一份**的目录联接（junction）。硬链接不行 —— 前缀在 C:、暂存目录在 D:，跨卷不能硬链；
  junction 可以。**这条已经验过，不是猜的**：

  ```
  mklink /J rc=0  Junction created for ...\case-runtime\Lib <<===>> ...\shared-Lib
    os.path.islink(Lib) = False   os.path.isdir(Lib) = True   realpath resolves to the target: True
  shutil.rmtree(runtime) SUCCEEDED
  after rmtree: shared target still there = True (1 file(s))
  ```

  `shutil.rmtree` 只摘联接、不动目标 —— 所以那条 `rmtree(runtime)` 的用例照样能删，共享那一份活着。
* **为什么本票不做**：这是模块作者对"这个判据到底承担什么"的设计判断，牵涉"便携前缀里的 `Lib/` 是不是必须是物理拷贝"
  （它判的是"exe 旁边那份最小运行时赢过编译期 home"）。它需要自己的票 + 自己的判据，不是本票顺手带的一处改动。
* **顺带一条事实，交出去**：这份成本由**跑测试的解释器落在哪条前缀上**决定 —— `find_runtime()` 读的是 `sys.executable` 的前缀，
  而 `mise run test` 按 `mise.toml` 的 `MMDM_PYTHON_ROOT` 用的是 `Programs\Python\Python314`（394 MB）。
  同一台机器上换个解释器跑 `python tests/run_all.py`，快档里这个模块就从 74.4s 变 19.1s。

### 实测读数（原样，读数全部来自结果文件与 gitignore 下的 throwaway 探针）

负载前提（这台机器全程的固定背景，与票 04 记的那份同类：Steam++ / node / msedge / WeChat / QQ / 本地代理；
**每段墙钟数字前面都另记了当次的 `Win32_Processor.LoadPercentage` 采样与"无本仓 mmdm/cmake/ninja 进程"**）：

| 段 | `LoadPercentage` 采样（跑之前） | 结果文件 | 读数 |
|---|---|---|---|
| 单模块 j=1（空 tmp） | 25/31/33/36/22/31 | `20261006T013613Z-fast-j8.txt` | `elapsed=10.9s` |
| 并发 j=8 / 28 模块 | 24/37/34/22/62/32/43/52/34/57 | `20261006T014024Z-fast-j8.txt` | `elapsed=16.6s` |
| 整跑 j=8（mise 前缀） | 24/19/44/42/22/31 | `20261006T015403Z-fast-j8.txt` | `elapsed=155.5s`，本模块 `19.1s` |
| 整跑 j=8（**开发者那条前缀**） | 35/54/42/37/45/45 | `20261006T020241Z-fast-j8.txt` | `elapsed=153.5s`，本模块 **`74.4s`** |
| 单模块 j=1（**钉住前缀**，反证） | 36/43/34/48/59 | `20261006T015804Z-fast-j8.txt` | `elapsed=59.3s` |
| 单模块 j=1（验收复跑） | 未记（同上量级） | `20261006T020359Z-fast-j8.txt` | `elapsed=15.8s` |

#### (a) 逐用例分布：是**六条叠加**，不是单条独占

开发者那条前缀下的 j=8 整跑（`20261006T020241Z-fast-j8.txt`，原样）：

```
[MODULE] module=test_01_python_home cases=8 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[BLOCK] module=test_01_python_home block=whole-module pid=73956 rc=0 elapsed=74.4s cases=8
[CASE] ...test_a_broken_runtime_next_to_the_exe_is_red_by_name        status=pass elapsed=12.820s
[CASE] ...test_a_clean_directory_with_a_minimal_runtime_imports_the_stdlib status=pass elapsed=10.967s
[CASE] ...test_a_runtime_that_is_not_there_falls_back_visibly      status=pass elapsed=0.177s
[CASE] ...test_an_abi_mismatch_next_to_the_exe_is_red              status=pass elapsed=9.978s
[CASE] ...test_python_info_says_which_runtime_and_where_it_looked  status=pass elapsed=10.217s
[CASE] ...test_the_flag_rejects_an_extra_argument                  status=pass elapsed=0.074s
[CASE] ...test_the_pth_contents_take_effect_over_the_stock_paths   status=pass elapsed=10.221s
[CASE] ...test_the_pth_file_is_named_after_the_abi                 status=pass elapsed=10.452s
```

**控制组就在这八行里**：两条不搭运行时的用例（`test_the_flag_rejects_an_extra_argument`、
`test_a_runtime_that_is_not_there_falls_back_visibly`）在 j=1 下是 0.098s / 0.235s，在 j=8 整跑下是 0.074s / 0.177s ——
**它们一点没涨**。所以"整台机器慢了 7 倍"被排除：涨的只有搬文件那六条。

小前缀下同一批用例（j=1，`20261006T013613Z-fast-j8.txt`）：2.046 / 1.935 / 0.235 / 1.493 / 1.740 / 0.098 / 1.495 / 1.476s。

#### (b) 模块自己的 setup：`setUpClass` 里的 `shutil.rmtree(TMP, ignore_errors=True)`

`setUpClass` 只做三件事：`find_runtime()`（几毫秒）、`shutil.rmtree(TMP)`、`os.makedirs(TMP)`。
它没有 `setUpModule` 级的产物、也不起窗口（`window_cold_starts=0`、预算 `-`）。它的耗时 = 块耗时 − 逐用例之和，逐次读数：

| 条件 | 上一轮留下的文件数 | 块 | Σ 逐用例 | **setup** |
|---|---:|---:|---:|---:|
| j=1，小前缀，tmp 空 | 0 | 10.9s | 10.52s | **0.38s** |
| j=1，小前缀，上一轮留了 6 棵 | 9226 | 15.1s | 13.40s | **1.70s** |
| j=8 / 28 模块，小前缀 | 9226 | 16.6s | 14.55s | **2.06s** |
| j=1，大前缀 | 9226 | 59.3s | 57.70s | **1.60s** |
| **j=8 整跑，大前缀** | ≈66400 / ≈2.4 GB | **74.4s** | 64.91s | **9.49s** |

（那 ≈66400 是上一轮单模块大前缀跑留下的 6 棵 × 11073 个文件。主检出那六次整跑是同形态：
实测残留 55376 文件 / 2.0 GB，块 72.9–76.1s、Σ 逐用例 62.87s ⇒ setup **10.03s**，`20261005T220812Z`。）

**所以这个模块的 74.4s 里 9.5s 是"删上一轮留下的 2.4 GB"，64.9s 是"这一轮把 394 MB 的 `Lib/` 搬 6 遍"。**

#### (c) 那 73 秒花在哪一件事上（读源码 + 探针）

`stage(name)` → `stage_runtime(root/"python", source)` → **`shutil.copytree(<前缀>/Lib, <root>/python/Lib)`**。
探针（小前缀，同一台机器）：

```
source prefix      : C:\Users\korac\AppData\Local\mise\installs\python\3.14.7
Lib/ to be copied  : 1837 files, 32.1 MB
mmdm.exe           : 3.6 MB
trial 0: rmtree+mkdir TMP 0.000s | copy exe+dlls 0.010s | copytree Lib 1.587s | one --python-info launch 0.128s (rc=0) | staged 1842 files 49.2 MB
trial 1: rmtree+mkdir TMP 0.154s | copy exe+dlls 0.023s | copytree Lib 2.004s | one --python-info launch 0.143s (rc=0) | staged 1842 files 49.2 MB
```

一条用例 ≈ **一次 `copytree` + 1–2 次 `mmdm.exe` 启动**。八条里六条调 `stage()`，一次搬一棵 11067 文件的树。

### 票面要求记的那条账：≥30s 的四块与 8 工位打包地板

权威整跑 `20261006T020241Z-fast-j8.jsonl`（逐块耗时直接从 JSONL 读，不掐表）：

```
blocks=125  total work=1117.9s  run wall=153.5s  8-station floor=139.7s  wall-floor=13.8s
longest work item=74.4s  longest-floor=-65.4s

top 12 work items:
  test_01_python_home            whole-module             74.4s  rc=0 cases=8
  test_79_physics_long_range     whole-module             59.2s  rc=0 cases=4
  test_02_vendor_verify          whole-module             49.0s  rc=0 cases=12
  test_87_gui_entries            refusals                 38.0s  rc=0 cases=1
  ... （第 5–11 名：test_02_python_embed 26.0 / test_92_control_port 24.4 / test_17_undo 24.2 /
        test_80_asset_policy 23.7 / test_74_mmd_tools_replay 23.4 / test_run_all_result_file 22.4）
  test_87_gui_entries            everything-else          21.1s  rc=0 cases=32

items >= 30s: 4
their combined work: 220.5s (19.7% of all work); the rest: 897.4s
```

**四块（74.4 / 59.2 / 49.0 / 38.0）加起来 220.5s，只占全部工作量的 19.7%。** 它们与地板的关系：

* **它们都不是地板的原因。** 地板是"总工作量 / 8"= 139.7s，而整跑实测 153.5s ——
  **离地板 13.8s**。这 13.8s 是**整跑全部可回收的墙钟**（调度与收尾的损失），不是某一块的锅。
* **最长的一块（74.4s）比地板还低 65.4s**，所以它连"卡住尾巴"的资格都没有（上面 (1) 已经用时间线说清）。
* **把它整条删掉的天花板**（把 `test_01_python_home` 从 125 块里拿掉再重放；两条臂出自同一个模型）：
  本票那次 **152.4s → 143.0s = −9.4s**（拿实测墙钟算是 −10.5s）；
  主检出那六次是 −9.3 / −9.2 / −9.5 / −9.2 / −9.2 / −8.7s。**七次全部落在 8.7–9.5s。**
  **一个 74 秒的模块，整条删掉也只值 9 秒 —— 而"删掉"物理上根本不可能。**

### 重放模型与它的校验（结论 ① 被否掉所依赖的那个算账）

模型：8 工位、按模块名顺序提交、空工位领下一个，逐块耗时取实测值。七次整跑的校验与结论：

| 整跑 | 重放墙钟 | 实测墙钟 | 差 | 拆成 2/4/6/7/8 块后 | 整条删掉 |
|---:|---:|---:|---:|---|---:|
| 174.3s | 174.3s | 174.3s | 0.0s | 174.3–174.4s | 165.0s |
| 188.2s | 186.6s | 188.2s | −1.6s | 186.5–186.9s | 177.4s |
| 152.2s | 151.3s | 152.2s | −0.9s | 151.0–151.3s | 141.8s |
| 150.9s | 150.1s | 150.9s | −0.8s | 150.1–150.7s | 140.9s |
| 189.6s | 188.1s | 189.6s | −1.5s | 188.0–188.6s | 178.9s |
| 149.5s | 149.0s | 149.5s | −0.5s | 149.2–149.5s | 140.3s |
| **153.5s**（本票） | 152.4s | 153.5s | −1.1s | **152.3–152.4s** | **143.0s** |

模型在七次整跑上都落在实测的 1.6s 以内；"拆块"那一列的变化全部落在 **±0.7s**（两个方向都有，是噪声）。

### 反证与控制组（本票没改被测文件，所以配对落在结论上）

**(1) 反证「它对负载敏感」——把机器负载这个变量按掉，读数不动。**

同一工作树、同一份二进制（`build/mmdm.exe` mtime 2026-10-06 09:31）、同一个 j=1、同一台机器，
只换 `MMDM_PYTHON_RUNTIME` 指向哪条前缀：

```
# 前提：j=1、5 次 LoadPercentage = 36/43/34/48/59、无本仓 mmdm/cmake/ninja 进程
$ python tests/run_all.py --pattern "test_01_python_home.py"          # mise 前缀（Lib 1837 文件）
[INFO] tier=fast jobs=1 (asked for 8, there are only 1 blocks to hand out, in 1 modules) pattern=test_01_python_home.py elapsed=10.9s
$ MMDM_PYTHON_RUNTIME="C:/Users/korac/AppData/Local/Programs/Python/Python314" \
      python tests/run_all.py --pattern "test_01_python_home.py"      # 本仓默认那条前缀（Lib 11067 文件）
[INFO] tier=fast jobs=1 (asked for 8, there are only 1 blocks to hand out, in 1 modules) pattern=test_01_python_home.py elapsed=59.3s
```

负载前提没变（都是 j=1、都在安静的同一台机器上），读数 **10.9s → 59.3s**。
**若结论是"负载敏感"，换前缀不该动这个数 —— 它动了 5.4 倍，所以那条结论被证掉。**

**(2) 控制组：同一次整跑里"不搬文件"的两条用例不动。**
j=1 → j=8（同一前缀、同一台机器）：`test_the_flag_rejects_an_extra_argument` 0.098s → 0.074s、
`test_a_runtime_that_is_not_there_falls_back_visibly` 0.235s → 0.177s，**没涨**；同一次里六条搬文件的 1.5–2.0s → 10.0–12.8s。
按测试准则 §1.3：控制组跟着变 ⇒ 作废。这里控制组**没**跟着变，所以结论落得住。

**(3) 反证「声明块有用」——这个结论是可红的，而且红的那一支已经被算出来了。**
若「划块能买到整跑墙钟」为真，那么把 125 块里最长的那一块换成 N 块、更短的块，整跑墙钟必须下降。
把本票的 153.5s 那次整跑按 N = 2/4/6/7/8 重放：**152.4 / 152.3 / 152.4 / 152.3 / 152.3s，一个都没降**；
作为尺子的另一端，「这个模块整条删掉」是物理上不可能、所以更极端的一支，它也只降 10.5s。
**两支都红 ⇒ 「① 能买到墙钟」被证掉。**（这一条是可红的：把重放里那一项删掉、或者把 `-j` 改小，结论会反过来 —— 
例如它自己就是 j=1 时不成立、j=8 时才成立的那种结论，所以它带着自己的前提。）

**(4) 本票没有引入空反证。** 没有删断言、没有 skip、没有动 `-j` 默认值、没有放宽容差、没有改任何判据：
七次读数里 `pass=1887 / fail=0 / error=0 / skip=0 / unknown=0` 恒定，
单模块两次 `[RESULT] passed 8, failed 0, errored 0, skipped 0, unknown 0`。

### 验收

**构建**（本工作树）：

```
[INFO] configure D:\...\.dsh\wt\wt-ftl07 -> D:\...\.dsh\wt\wt-ftl07\build
[INFO] build
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\wt-ftl07\build\mmdm.exe
```

**单模块** `python tests/run_all.py --pattern "test_01_python_home.py"`：

```
[RUN] tier=fast jobs=1 elapsed=15.8s cases=8 pass=8 fail=0 error=0 skip=0 unknown=0
[RESULT] passed 8, failed 0, errored 0, skipped 0, unknown 0
[MODULE] module=test_01_python_home cases=8 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[BLOCK] module=test_01_python_home block=whole-module pid=69344 rc=0 elapsed=15.8s cases=8
[FILE] D:\...\wt-ftl07\build\test-results\20261006T020359Z-fast-j8.txt
```

（15.8s 这一读数是"上一轮留了 6 棵 9226 文件"的那一支；同一条命令在 tmp 空时是 10.9s。差异全在 `setUpClass` 的 rmtree，
见 (b)。）

**整跑 j=8**（开发者那条前缀、负载前提见上表）：`[RESULT] passed 1887, failed 0, errored 0, skipped 0, unknown 0`，
[RUN] `elapsed=153.5s`，结果文件 `build/test-results/20261006T020241Z-fast-j8.txt` / `.jsonl`。

### 没做的 / 边界

* **`tests/test_01_python_home.py` 一行没改，`tests/run_all.py` 一行没改。** 理由：结论 ②/③ 都不该靠分块；
  而这个模块**没有窗口冷启预算**（`window_cold_starts=0 window_cold_start_budget=-`，它起的是 `mmdm.exe` 不是 `mmdm_gui.exe`），
  所以 `WINDOW_COLD_START_BUDGETS` 本来就不该有它那一笔 —— 无预算即无需改动。
* `src/**`、`docs/**`、`mise-tasks/**`、别的票文件、`spec.md`、票 06 地盘上的那几个文件，一律没碰。
* 探针脚本都在 `build/` 下（gitignore），没提交。
* **没有量全量档**（本 spec 不声称也不测量它）。
* **本票没有做票 04 那种"整跑前后对账"**：结论 ②/③ 不改代码，前后对账没有第二个臂可比；
  取而代之的是**一次权威整跑 + 七次既有整跑的重放**，两份数据都在上面。
* 交出去的那条杠杆（`Lib/` 只搬一遍）**没有实现** —— 它需要自己的票与判据，理由写在「那"该换什么杠杆"」里。