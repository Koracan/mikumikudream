# 15: 真实资产烘焙偶发失败，而且**失败面没有点名**（"算子没有给出点名信息（内部错误）"）

**What to build:** 让这类失败**有名有姓**（即使是环境性的，也必须说清是哪一步、为什么），并把它**复现/排除**到能下结论的程度 —— 现在它只留下了一句话就没有现场了。

**Blocked by:** —

**Status:** done

## 为什么

票 11 的回报原文：第二轮全量 3 红**全在** `tests/test_63_export_baked_vmd.py::RealAssetsTest`，"报『烘焙算子 bake 没跑成（execute 判定失败）：算子没有给出点名信息（内部错误）』，单独重跑 test_63 ⇒ OK，第三轮全量绿 ⇒ 判成环境性抖动"；并自陈"那一次的内部错误现场我没取到"。

两点我不接受：

1. **"未运行的失败"就"环境性抖动"**：真实资产 + 烘焙是**最有价值**的那条判据（它同时压着算子、物理、导出与资产）。它偶发红而没人抓到现场，等于这条判据的**可信度**未定义。
2. **★ 更硬的一点：失败面本身没有点名**。"算子没有给出点名信息（内部错误）" 这句话**违反本仓自己的纪律** —— 失败必须点名（哪一步、哪个输入、为什么）。所以**即使**触发原因是环境性的（磁盘、内存、被杀进程、临时目录），这条错误面也是**真缺陷**：它把"我很清楚地失败了"退化成了"我不知道发生了什么"。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/operators/*` / `src/bake/*`（按诊断结果） | 失败路径点名：算子的 execute 失败必须带**哪一步 / 哪个输入 / 底层错误**；内部错误也要有名字（不许"内部错误"四个字收场） |
| `tests/test_70_flaky_bake_forensics.py`（或等价，名字你定） | 会红的判据 + 可复现的取证路径 |
| 票面 | 复现实验的**次数与结果**（例如连跑 20 次、几次红）、每次红的**原始输出**、以及"是否环境性"的结论**依据** |

## 验收清单

- [ ] **复现实验**：同一份真资产（miku + lamb-long）下反复跑那条判据/那条算子（次数写票面，至少 20 次），把红的那几次的**完整现场**留下来（日志、临时目录、rc、stderr）。
- [ ] **结论要能支撑"是不是环境"**：如果复现到了，就查到底（哪个系统调用/哪个资源）；如果 20 次全绿，写清"仍未复现"并说明你为将来取证加了什么（例如失败时自动打**现场**：算子名、输入路径、句柄/临时目录、底层 rc 与消息）。
- [ ] **失败面点名（真判据）**：构造一条必定失败的算子调用（例如目标目录不可写 / 输入不存在），断言错误消息**点出**是哪一步与哪个输入；把"内部错误"这种**无名**失败作为反例钉住。
- [ ] **反证**（真做）：把刚加的点名去掉（退回"内部错误"）⇒ 上面那条判据红，并点名它说不出为什么。
- [ ] 不许改 `docs/**`（ADR-0018：docs 只讲环境与构建；本票的现场写票面）；不许新增 skip；全量 ⇒ OK + `[SKIP-CENSUS]` 跳过 0 条。
- [ ] 真资产缺了就**红**（不许 skip、不许提交模型/动作）。

## 纪律

1. **"偶发"不是结论，"未复现"才是**：写清跑了多少次、几次红；不许用"环境性"盖过没有现场这件事。
2. 失败面的质量是产品的一部分（ADR-0007 的算子契约：拒绝要点名）。
3. 这条与票 12（导出走工作线程 / 进度）**同一条路**：如果把烘焙挪进线程之后偶发率变了，把观测写进两边票面。### 更新（tech lead，2026-10-01）：这条红**有名字**了，而且不该靠"碰运气复现"来修

**来自票 19 的现场**（它的两次全量红各 5 条，全部落在真资产烘焙；基线那一次就已同形 ⇒ 与它无关）：

```text
src/bake/bake_operator.cpp:920  cannot hash '<%TEMP%>\mmdm-export-baked-vmd-9e5043008c1ddf09\miku_baked.vmd':
                                 cannot open ... for hashing
src/gui/app_session.cpp:1773   空的 problem 被渲染成"算子没有给出点名信息（内部错误）"
与它同现场的另一条：票 16 在两次全量里看到 GUI 产物 7e245964… ≠ CLI 13560604…（等长、逐键 95% 不同、
形状是"IK/腿链骨的平移有值 vs 全 0"）—— 两者很可能是**同一个底层不稳定性**的两副面孔，但**分别取证**。
```

**我（tech lead）自己否掉的一条假设**：把"两个整跑并发、共用同一个 `%TEMP%` scratch 目录互相删"当原因 ⇒ 我做了 4 路并发 × 6 轮 = **24 次同目标导出，0 次失败** ⇒ **不成立**（至少这个复现方式抓不到）。别把它写成结论。

**领先假设（写成假设，不写成结论）**：**Windows 上的瞬时占用/共享冲突** —— 那份产物是整个套件里最大的文件（83 MB），"刚写完就重新打开来哈希"正好是杀软/索引器插手的窗口；这也解释了为什么只在整跑里出现、为什么与机器负载有关。

## 修法（照这个形状做，别只加一句更清楚的错误文本）

1. **不要"写完再打开来哈希"**：算子写产物时**手里就有那些字节**（或分块喂哈希器的同时写盘）⇒ 校验哈希应当**从内存**算出来，**根本不重新打开文件**。这样"另一个进程恰好占着这个文件"就不再影响**校验**。
   ★ 这一条要判：产物哈希与"从内存算出的哈希"必须相等（这是构造上的），且**在文件被独占打开时仍然成功**（见下面第 3 条的注入）。
2. **失败必须点名**：`bake_operator.cpp:920` 那条要把 **路径 + 底层原因（Win32 错误码/消息）** 打出来；`app_session.cpp:1773` 不许把**空的 problem** 渲染成"内部错误" —— 要么带上算子名与步骤，要么干脆"没有 problem"这条状态本身被当成缺陷判掉。
3. **可注入的确定性判据（不要等偶发）**：用 Win32 的共享模式**独占打开**那份产物（或在算子写它之后立刻持一个句柄），然后跑一次烘焙 ⇒ 断言：① 仍然成功（因为哈希不再依赖重新打开），或 ② 若确实失败，**必须点名"哪一步、哪个文件、为什么"**。这条判据在**没有偶发**的机器上也能跑，有牙、可重复。
4. 反证：把"从内存哈希"改回"重新打开文件哈希" ⇒ 第 3 条的红回来（这就是修之前那条偶发的机制）。

## 纪律（补）

* **"未复现"是结论，"环境性"不是**（原票面第 1 条）—— 现在多一条：**"我抓不到"也要写成"我试了哪种复现、多少次、没抓到"**（例如我这 24 次并发）。
* 这条与票 16 那条"上下文相关的 GUI 产物"**分别取证**：两者形状不同（一个是**失败**，一个是**产出了合法但不同的字节**），不要合并成一个故事。### ★ 重大更正（tech lead，2026-10-01）：我上一条"否掉并发假设"**是错的**，原因是我那次实验**功率不够**

我写的："4 路并发 × 6 轮 = 24 次同目标导出、0 次失败 ⇒ 共用 scratch 目录互相删这条不成立"。**这个结论作废**：
* 我用的目标产物是 **41 帧的夹具**，算子"重写整份产物 + 自洽核对"的窗口只有**毫秒级** ⇒ 我的并发几乎不可能撞进那个窗口；
* 真资产那一条是 **7192 帧 / 83 MB**，窗口是**秒级** ⇒ 票 16 用两个进程对**同一个仓库相对目标**导出，复现到了 **P1 rc=1 且没有产物、P2 rc=0**（另一次尝试两个都 rc=1）。
⇒ 结论：**"我抓不到"不等于"它不存在"** —— 我把"功率不够的阴性实验"当成了否定证据，这与本仓那句纪律同名（判决随未声明参数翻转）。以后写阴性结论必须带上**功率**（窗口多长、我试了几次）。

## 真正的机制（票 16 的代码 + 观察，两个症状同源）

1. **产物是"原地反复重写"的**：`src/bake/bake_operator.cpp:822-884` **每跑一轮自洽核对就重写整份产物文件**，收尾再写一次。于是一份 83 MB 的产物在盘上先后存在**好几个"完整但不是最终"的状态** —— 票 16 用 poller 看到它走 `7e245964 → 51d2372d → 13560604`，而**第一个正是整跑里报出来的那个 GUI 产物**（95% 的键不同、IK/腿链平移还是 0 ⇒ 就是"没烘完的那一版"）。
2. **scratch 目录跨进程共享**：`src/gui/app_session.cpp:1581-1586` 的目录名是 `%TEMP%/mmdm-export-baked-vmd-<目标路径的 sha256>`，而票 16 查明的关键细节是它算的是**仓库相对路径** ⇒ **两个 checkout / 两个进程导出同一个相对路径就共用同一个目录**（我这台机器上同时跑两三个 worktree 的套件，正好踩中）。
3. **导出那条路"拿目录里现成的东西"**：`app_session.cpp:1783-1791` 在 worker 返回后**直接读 scratch 目录里的产物**并报出/安装它 —— 若那一刻盘上是别的进程（或自己更早那一轮）写的**中间态**，它就会被当成结果。

⇒ **票 19 带回来的 `cannot hash ... cannot open ... for hashing` 与本条是同一根源的两个面孔**：都是"一个共享 scratch 目录 + 原地反复重写"造成的窗口期问题（一个表现为**读不到**，一个表现为**读到半成品**）。我原先只把前者当成"算子哈希自己的产物失败"来修（改成从内存算哈希）—— **那只挡住了"读不到"，挡不住"读到半成品"**。

## 修法（改成本节所述，先前那节的四条只作为其中一部分保留）

1. **scratch 必须**每个进程**独占**：目录名带上 pid + 单调计数/随机（不许只由"目标路径"决定），并且**不许**用**相对路径**当键（相对路径在不同 checkout 下会撞）。
2. **产物必须原子落盘**：写到 `X.tmp` 再**一次 rename** 成 `X`；**自洽核对与收尾不准再原地重写最终路径**（中间态只许存在于 `.tmp` 里，别人看不见）。★ 这是让"读到半成品"在**构造上**不可能的那一条。
3. **导出必须核对它安装的东西**：拿算子返回的产物哈希与磁盘上那份比，不一致就**点名拒绝**、不安装、不报成功（不许"读目录里现成的"就当结果）。
4. **失败必须点名**：路径 + Win32 原因；空的 problem 不许渲染成"内部错误"（`app_session.cpp:1773`）。
5. **确定性判据（不再等偶发）**：
   * **两进程并发**对**同一个仓库相对目标**导出 ⇒ 两次都成功，且安装下来的产物与 CLI 那条命令**逐字节相同**；
   * **poller 判据**：一边导出、一边以 ~10 ms 轮询最终路径 ⇒ **永远不许**观察到"完整但不是最终"的状态（要么不存在，要么是最终字节）。想让它快，用夹具也**必须把窗口做出来**（例如自洽核对轮数固定、产物大到秒级）——本票要求把**窗口长度**写进票面；
   * 把"从内存哈希"那条也留着（它挡的是"读不到"那一面）。
6. **反证**：把第 2 条改回"原地重写最终路径" ⇒ poller 判据红；把第 1 条改回"只用目标路径当键" ⇒ 并发判据红。

## 纪律（补）

* **阴性实验要带功率**：多少轮、窗口多长、产物多大 —— 否则不许写成"某假设被否掉"。
* 这条红**不是环境**、**不是测试污染**（票 16 用注入泄漏变量 + 只读审计都排除了），是**产品**在"共享目录 + 原地重写 + 拿现成的"三件事凑齐时的窗口期缺陷。

## Comments

**分支** `impl/gui15-atomic-bake-products`（工作树 `.dsh/wt/t-gui15`）· **实现 commit** `4ac1f81`（6 个文件：`src/bake/bake_operator.cpp` / `src/gui/app_session.cpp` / `src/report/manifest.cpp` / `src/operators/registry.h` / 新增 `src/core/file_ops.h` / 新增 `tests/test_70_atomic_bake_products.py`）· 票面（本文件）随这个分支的最后一次提交一起走。

**基线**：票面写的是 `master @ 3aaa427`。我建工作树时 master 已经走到 `cee8f56`（ticket 22 把注释扫了一轮）。这不是"换个基线重判"：本票碰的四个源文件在两个提交之间**逐字节相同**，所以票面那份基线在 cee8f56 上同样成立。

```text
$ git merge-base --is-ancestor 3aaa427 HEAD ; echo $?
0
$ for f in src/bake/bake_operator.cpp src/gui/app_session.cpp src/report/manifest.cpp src/operators/registry.h; do git diff --quiet 3aaa427 cee8f56 -- $f && echo "same: $f"; done
same: src/bake/bake_operator.cpp
same: src/gui/app_session.cpp
same: src/report/manifest.cpp
same: src/operators/registry.h
```

### 按票面最后一节的五条做了什么

1. **scratch 每进程独占**（`src/gui/app_session.cpp`）：目录名 = `mmdm-export-baked-vmd-<**绝对**目标路径的 sha256 前 16 位>-run-<pid>-<同进程单调计数>`。键不再是相对路径（同一个相对路径在两个 checkout 下是**两个**目标）；pid + 计数保证同一台机器上两个进程导出同一个目标也各用各的目录。新增 `src/core/file_ops.h`（`process_id()` / `unique_suffix(tag)` / `system_error_text(ec)`）。
2. **产物原子落盘**（`src/bake/bake_operator.cpp`）：自洽核对每一轮的候选写 `<产物>.staging-<pid>-<n>`，收尾那一次 `rename` 成正式名 ⇒ **正式路径一辈子只被建立一次**，中间态只存在于暂存名里。`--ground-truth` 的 jsonl 同一形状；`manifest.json` 的原子写在 `src/report/manifest.cpp` 的 `write_manifest` 里（三个调用者跟着受益）。
3. **导出核对算子报出的那一份**：`OperatorResult` 多了 `outputs`（role / path / bytes / sha256），bake 用**手里那份内存字节**填它；`app_session.cpp` 读盘之后逐项对账（没报出 / 路径不是它该写的那个 / 字节数或 sha256 不一致 ⇒ 点名拒绝、不安装、不报成功）。
4. **失败点名**：`cannot hash … cannot open … for hashing` 那个位置上不再有"重新打开产物"这一下；改名失败报 `<正式路径> + renaming '<暂存名>' failed: <系统消息>（系统错误码 N）`；`sha256_file` 打开失败带上 errno 那一层；`app_session.cpp` 那句**空的 problem** 不再渲染成"内部错误"，改成把算子自己那一行 `[FAIL]` 摆出来，并说清"空 problem 本身是缺陷"。
5. **哈希从内存算**：产物的 sha256/字节数取自 `final_bytes`；manifest 里 `baked_motion` 那一格也用手里的数（原来为了这一格又打开产物读了一遍）。

### 判据 ①：两进程并发、**同一个仓库相对目标**

形状就是票 16 说的"两个 checkout"：两个进程各自的工作目录不同（`…/root-a`、`…/root-b`），**仓库相对目标都是 `out.vmd`**，于是相对键相同、绝对目标是两个（所以不会变成两条 MoveFileEx 抢同一个绝对目标）。真资产（`Tda式ミク・アペンド` 206 骨 + `lamb-long.vmd`，7192 帧）。

```text
test_both_processes_succeed_on_the_same_relative_target ... ok
test_the_two_runs_do_not_share_a_scratch_directory ... ok
[T70] 窗口里出现过的临时目录 2 个（这一跑新建 2 个，同一次采样里最多同时 2 个）：
      ['mmdm-export-baked-vmd-1a0fea5887bf85d7-run-271756-0',
       'mmdm-export-baked-vmd-b2c65b4a941f6fd1-run-264676-0']
[T70] CLI 参考产物 …/real-cli-out/miku_baked.vmd 83098461 字节
      sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62
```

两次导出都 ok=1 / status=ok，两个产物都 = CLI 那条命令的 `13560604…`（判据里逐字节比）；两个临时目录名里各带**自己的 pid**（`-run-271756-` / `-run-264676-`），同一次采样里最多同时看见 2 个。

### 判据 ②：一边导出、一边以 ~10 ms 轮询最终路径

轮询**两条**最终路径：① 算子自己的产物路径（`bake --output-dir …` 里那份 `miku_baked.vmd`，就是它每一轮自洽核对重写的那一份），② GUI 的目标路径（`root-a/out.vmd`）。

```text
test_the_poller_never_saw_a_complete_but_not_final_product ... ok
[T70] 算子自己的产物路径：轮询 14750 次，平均周期 0.0131 s（睡 0.010 s + 文件在时的一次读+sha256）；
      文件不在 14692 次 / 在 58 次；见到过的现场 1 种；非最终现场 0 种、窗口 0.0 s
[T70] GUI 的目标路径：轮询 15099 次，平均周期 0.0128 s；文件不在 15092 次 / 在 7 次；
      见到过的现场 1 种；非最终现场 0 种、窗口 0.0 s
```

**看见过的现场只有 1 种 = 最终那一份**（`13560604…`）。判据的形状是：存在就必须等于最终 sha256，或者根本不存在。

### 判据 ③：产物被独占打开时跑一次烘焙（Win32 共享模式注入）

注入 = `CreateFileW(path, GENERIC_WRITE, FILE_SHARE_WRITE|FILE_SHARE_DELETE, OPEN_ALWAYS)` 占住产物路径（别的进程能写它、**读不回来**），然后跑一次夹具烘焙。正控与反证走**同一个** `locked_product_verdict`：要么成功且字节 == 参考，要么失败且必须点名「哪一步、哪个文件、为什么（系统那一层的原因）」，并且**不许**是"把自己的产物重新打开来读"那一步。

```text
test_a_product_somebody_else_holds_open_is_never_read_back ... ok
[T70] 产物被独占打开时：rc=1；判词=点名了哪一步、哪个文件、为什么

（原始 [FAIL]）
[FAIL] cannot install the baked VMD as '<产物路径>': renaming
       '<产物路径>.staging-231676-0' failed: Access is denied.（系统错误码 5）
```

### ★ 一条 Windows 事实（判据③的形状由它决定，也是本票里唯一"票面没料到"的东西）

`MoveFileEx(MOVEFILE_REPLACE_EXISTING)` 在**目标路径上有任何一句打开的句柄**时失败（`ERROR_ACCESS_DENIED` = Win32 5），**与共享模式无关**。我逐个量了 11 组 `{GENERIC_WRITE, FILE_WRITE_DATA, GENERIC_READ, FILE_READ_ATTRIBUTES, 0} × {FILE_SHARE_DELETE, FILE_SHARE_WRITE, READ|WRITE|DELETE, …}`：

```text
R/sh all           handle=600 movefileex=False err=5 content=b'old'
R|S/sh all         handle=600 movefileex=False err=5 content=b'old'
ATTR/sh all        handle=644 movefileex=False err=5 content=b'old'
0/sh all           handle=644 movefileex=False err=5 content=b'old'
W/sh all           handle=624 movefileex=False err=5 content=b'old'
none (no handle)   handle=None movefileex=True  err=0 content=b'new'
```

⇒ 票面那条"用共享模式**独占打开**产物 ⇒ ① 仍然成功"的分支在这台机器上**不可达**（原子改名本身要替换那个路径）。所以判据③取的是票面的 ②："确实失败，必须点名哪一步、哪个文件、为什么"，并额外把"不许重新打开自己的产物"钉成判词的一条。

### 判据 ④：空的 problem 不许渲染成"内部错误"

注入不碰产品代码：把 `profiles/stable.json` 抄一份、把它的 `name` 改成 `no/such/profile`，放进 `$MMDM_PROFILES_DIR`，再让 GUI 用 `--profile weird` 开一个会话 —— 会话能建起来（profile 是从文件读的），但导出时**算子自己**按名字再去解析 profile，看到带路径分隔符的名字 ⇒ 判定失败、`problem` 为空（`run_operator` 只在"拒绝"那一档填 problem）。

```text
test_a_failing_operator_that_names_nothing_is_a_named_defect ... ok
[FAIL] 导出烘焙 VMD '…/weird.vmd'：烘焙算子 bake 没跑成（execute 判定失败）：
       算子没有给出点名信息（problem 是空的）= 它违反了「失败要点名」这条契约；
       算子自己的日志里最后一行失败是：[FAIL] physics profile path does not exist: no/such/profile
       (a value with a path separator is treated as a path: a typo must not silently fall back to the
       built-in default)（临时目录已经删掉；**一个字节都没写出去**）
```

**改动前的原始输出**（主检出那份**改动前**的 `build/mmdm_gui.exe`，同一条命令）：

```text
[FAIL] 导出烘焙 VMD 'build/test-tmp/t15/weird.vmd'：烘焙算子 bake 没跑成（execute 判定失败）：
       算子没有给出点名信息（内部错误）（临时目录已经删掉；**一个字节都没写出去**）
```

### 窗口长度（★ 阴性/阳性实验都要带功率）

| 量 | 值 |
|---|---|
| 产物 | **83098461 字节**（7192 帧 × 206 骨，748191 骨键） |
| 自洽核对轮数 | **2 轮**（`kMaxIterations=8`，第 2 轮收敛）⇒ 改动前正式路径被写 **3 次**（每轮 + 收尾） |
| 一次烘焙的总时长 | **153.9 s**（改动前的构建，CLI、`--physics off`、真资产） |
| 反证 A（原地重写最终路径）下量到的**非最终窗口** | **64.9 s** |
| 正控下的非最终窗口 | **0.0 s**（1 种现场 = 最终字节） |
| poller 平均周期 | 正控 0.0131 s（睡 10 ms + 文件在时的一次读取）；反证 A 下 0.0930 s（文件一直在盘上，每轮要读+sha256 83 MB） |

所以：**窗口是几十秒级的**，不是毫秒级 —— 票面那句"我的并发几乎不可能撞进那个窗口"对应的正是夹具（41 帧）那一档，本票的判据用真资产把窗口做出来了。

### 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿）

**A**：把 `vmd_staging_path` 换回 `vmd_path` 并删掉那次 rename（= 自洽核对与收尾都**原地重写最终路径**）⇒ **②红**，①③④仍绿。

```text
FAIL: test_the_poller_never_saw_a_complete_but_not_final_product
AssertionError: 算子自己的产物路径：轮询看见了「存在、但不是最终字节」的产物：
  [(1790867015.0777812, 83098461, '7e245964f8793bb06491aebcbe0c58df1f52d67afac781fc1a56060a44ce3afe'),
   (1790867080.0200899, 83098461, '51d2372d02d9f1b46d194c4bc9bbf1f417f8d383b05d577cc871070580fcdd5c')]
  最终 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62
[T70] 算子自己的产物路径：轮询 2129 次，平均周期 0.0930 s；文件不在 453 次 / 在 1676 次；
      见到过的现场 3 种；非最终现场 2 种、窗口 64.9 s
```

★ 这三个 sha 与票 16 在整跑里看到的那条链**逐字相同**（`7e245964…` → `51d2372d…` → `13560604…`），而且**等长**（都是 83098461 字节）—— 判据抓到的正是"完整但不是最终"的那一份。

**B**：把 scratch 改回"只用目标路径当键"（`sha256(resolved)`，不带 pid）⇒ **①红**（结构那条 + 行为那条都红），②③④仍绿。

```text
FAIL: test_the_two_runs_do_not_share_a_scratch_directory
AssertionError: 1 not greater than or equal to 2 : 两次导出（仓库相对目标都是 'out.vmd'，工作目录是两个）
  在这段时间里只新建了 1 个临时目录 ['mmdm-export-baked-vmd-8f2a5315ff1e50d4']
  —— 名字里没有进程身份，两个进程会互相删对方的现场
FAIL: test_both_processes_succeed_on_the_same_relative_target
AssertionError: 1 != 0 : 第 1 个进程没跑成：
[FAIL] cannot install the baked VMD as
       'C:\Users\korac\AppData\Local\Temp\mmdm-export-baked-vmd-8f2a5315ff1e50d4\miku_baked.vmd':
       renaming '…\miku_baked.vmd.staging-262304-0' failed: The system cannot find the path specified.（系统错误码 3）
```

那条行为红就是"互相删对方的现场"本身：另一个进程跑完时的 `remove_all(scratch)` 把还在跑的那个进程的暂存目录**整个删掉了**。它是窗口期竞态（谁先跑完谁删），我这一次抓到的是它的红；结构那条（"名字里有没有进程身份"）是**确定性**的，永远红。

**C**：把"从内存哈希"改回"重新打开产物哈希"（代码位置原地，就在那次改名之前）⇒ **③红**。

```text
FAIL: test_a_product_somebody_else_holds_open_is_never_read_back
AssertionError: False is not true : 失败发生在「重新打开产物来算摘要」那一步；
  没有点名是「把暂存文件改名成产物」那一步
[FAIL] cannot hash '<产物路径>': cannot open '<产物路径>' for hashing: Permission denied（errno 13）
```

这句 `cannot hash … cannot open … for hashing` 就是票 19 带回来的那一句。★ 如实说：C 这个形状里"重新打开"发生在改名**之前**（原位），所以它顺带把正常路径那条参考烘焙也弄红了（那一刻产物还没改名出来）—— 这一条红是**过定**的；真正对上判据的是上面那句"失败发生在重新打开产物来算摘要那一步"。要把介质换回来、又不碰位置，就不可能让"改名"那步先失败（见上面那条 Windows 事实）。

**改动前的二进制在判据③下的原始输出**（同一注入，主检出的改动前 `mmdm.exe`）：

```text
[FAIL] cannot re-read the baked motion '<产物路径>': cannot open file: <产物路径>
```

⇒ 改动前它是在"**重新打开自己的产物来读**"这一步倒下的（而且没给系统那一层的原因）。

### 产物字节不变

* 夹具（41 帧）：**改动前**的二进制（主检出 `build/mmdm.exe`，master 那一份）与改动后 —— 产物与 manifest **都逐字节相同**：

```text
13de1cb2c68c1dce7997984ff5a207556dfd122a5262b1527c44ec100c6b8b45  manifest.json    （前 / 后 各一份）
26bce40f68bee1bbec5e2673ab91779c102fcdb5b97db1d0404dbf40d0934306  single-joint-pendulum_baked.vmd （前 / 后 各一份）
```

* 真资产（同一批输入字符串、同一个 `--physics off`）：前 / 后 **manifest 与产物都逐字节相同**：

```text
FILE manifest.json  1332 字节 sha256=2d2d8e91922bb43a38b82236f7a30efa4dba3012355c8a4e14e4e9a7407c0d40   （前）
FILE miku_baked.vmd 83098461 字节 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62 （前）
FILE manifest.json  1332 字节 sha256=2d2d8e91922bb43a38b82236f7a30efa4dba3012355c8a4e14e4e9a7407c0d40   （后）
FILE miku_baked.vmd 83098461 字节 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62 （后）
```

`13560604…` 正是票 05/06/09/12 钉的那个数。第一次做这条对账时我的器械把模型路径写错了一层（`../../.dsh/…`，多了一个 `.dsh`），那次 rc=1 是**我的错**；上面这四行是改对之后重跑的。

### 我改了谁 / 没做成的事

* 我改了 `src/operators/registry.h`：给 `OperatorResult` 加了一个 `outputs`（role/path/bytes/sha256）。这是给前端"对账"用的接口，没有改任何算子的既有行为，别的算子一个字段都不填。
* 没有改任何别人的用例；没有改 `docs/**`；没有动主检出的 HEAD。
* 没做成/没做的：① 把"两个进程写**同一个绝对目标**"也做成判据 —— 那会变成两条 `MoveFileEx` 抢同一个目标，是上面那条 Windows 事实下的另一个窗口期，本票要的是"同一个仓库相对目标"⇒ 两个绝对目标；② `--ground-truth` 那份 jsonl 只改成了同一形状的原子写，**没有**为它写判据；③ 判据③的"仍然成功"分支在这台机器上不可达（不是没试，是 Windows 的规则），所以它判的是"点名失败"那一支。

### 计数账 + 全量

`tools\pack.bat --build-only`（带 `MMDM_QT_ROOT`）⇒ `[OK] portable build only`；再 `tools\test.bat`：

```text
Ran 1601 tests in 1606.019s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1601 个用例全部通过
[OK] tests
```

（`--allow-stale-binary` 没用、没加 skip；"缺 portable 构建"那一档没撞上，因为 pack --build-only 先跑了。）

**本票自己那 9 条在这次全量里逐条 `ok`**（test_70 的两组），其中两条现场是全量里现量的：

```text
[T70] CLI 参考产物 …/real-cli-out/miku_baked.vmd 83098461 字节 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62
[T70] 算子自己的产物路径：轮询 17267 次，平均周期 0.0132 s；文件不在 17237 次 / 在 30 次；见到过的现场 1 种；非最终现场 0 种、窗口 0.0 s
[T70] GUI 的目标路径：轮询 17490 次，平均周期 0.0130 s；文件不在 17483 次 / 在 7 次；见到过的现场 1 种；非最终现场 0 种、窗口 0.0 s
[T70] 窗口里出现过的临时目录 2 个（这一跑新建 2 个，同一次采样里最多同时 2 个）：
      ['mmdm-export-baked-vmd-1a0fea5887bf85d7-run-257868-0',
       'mmdm-export-baked-vmd-b2c65b4a941f6fd1-run-282900-0']
```

判据 ①②③④ 与三条反证都是**单独**跑 `tests/test_70_atomic_bake_products.py` 时取的现场（上面各节贴的是那几次的原始输出）；全量这一次两条 poller 现场与上面同形、同结论。

### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 cee8f56；6 文件 + 新增 `src/core/file_ops.h`、`tests/test_70_atomic_bake_products.py`）。

**权威读数（我自己的整跑，机器安静）**：

```text
Ran 1601 tests / OK / [SKIP-CENSUS] 跳过 0 条 / [OK] 1601 个用例全部通过 / [OK] tests
计数账：1592（票 16 之后）→ 1601（本票 +9，全在 tests/test_70_atomic_bake_products.py）
```

**★ 第一次我跑红了 8 条 —— 那次读数无效，而且原因在我**（如实记）：

我的命令是 `build.bat`（**没带 `MMDM_QT_ROOT`**）→ `pack.bat --build-only`（带了）→ `test.bat` ⇒ `FAILED (failures=8)`。8 条全在**新票自己的判据**上，失败文本却是**旧产品文本**：关于框里还写着"URL 与 md5 记在 `docs/build/qt-gui.md`"（票 16 已删）、GUI 还把空 problem 渲染成"内部错误"（本票已改）、scratch 目录名还是**旧形状**（没有 pid）。
查出来：`build/mmdm.exe` 是新的、`build/mmdm_gui.exe` 是 **6.5 小时前**的；主构建目录缓存 `NANOEM_ENABLE_QT:BOOL=OFF` ⇒ **这次配置里没有 GUI target**（主阶段 79 步无 `mmdm_gui.exe` 链接）。而 runner **早就知道**：它打了 `[WARN] …\build\mmdm_gui.exe **不是当前构建图的 target**（ninja: error: unknown target 'mmdm_gui.exe'）… ⇒ **不参与陈旧判定**`，然后照跑。
⇒ **8 条红是对"树上已经不存在的二进制"的判决**，红的是**已经修好的东西**。立了**票 23**（① `build.bat` 不许静默把 GUI 关掉重配；② runner 不许拿"不是本次配置产物"的二进制判绿/红）。

**重跑（有效的那次）加了一道早退闸**：先 grep 二进制 —— 含被删掉的旧 md5 句子 ⇒ 立刻中止；再确认含本票新加的"problem 是空的"消息 ⇒ 才算新鲜；然后才 pack + 整跑。⇒ 旧二进制这次不可能溜进去。

**我自己独立复核了两条核心**（不靠它的脚本）：

```text
① 两进程、同一个仓库相对目标（两个 cwd，目标都是 out.vmd）：
   两次 rc=0；两个产物都 9398 字节 sha256=2c9d822e…（= 已知的 GUI/CLI 夹具 physics-on 值）
② 运行期采样 %TEMP%：mmdm-export-baked-vmd-a5fd0ed86d3fda49-run-292452-0
   ⇒ 名字里含**我自己那次进程的 pid（292452）**与每进程计数 ⇒ scratch 确实每进程独占
★ 我自己那次采样先超时了 120 s —— 那是**我的仪器**：我把 stdout 接成 PIPE 却在轮询期间不读，管道写满后进程阻塞。改成落文件后 0.7 s 跑完。
```

**它纠正了我一处判据设计（我接受）**：`MoveFileEx(MOVEFILE_REPLACE_EXISTING)` 在目标上有**任何**打开句柄时都失败（`ERROR_ACCESS_DENIED`=5，**与共享模式无关**；它量了 11 组 access×share）⇒ 我写的"独占打开 ⇒ **仍然成功**"那一支在 Windows 上**不可达**。所以判据落在"失败必须点名哪一步/哪个文件/为什么"，并额外钉"不许重新打开产物"。★ 这是我这轮第三次"判据比事实强"。

**我接受的披露**：① 没有为"两个进程写同一个**绝对**目标"写判据（那是另一条 `MoveFileEx` 抢同一目标的窗口期）；② `--ground-truth` 的 jsonl 只改成同形状原子写、**没写判据**；③ 判据 ③ 的"仍然成功"分支本机不可达（Windows 规则，不是没试）；④ `src/operators/registry.h` 给 `OperatorResult` 加了 `outputs` 字段（纯新增，别的算子不填）。