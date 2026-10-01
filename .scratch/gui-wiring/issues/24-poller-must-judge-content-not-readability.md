# 24: 票 15 的 poller 判据会把 Windows 的**瞬时共享冲突**当成"看到半成品"

**What to build:** 让那条判据**只判内容、不判可读性** —— 只有**真的读到了**一份"完整但不是最终"的产物才算红；一次**读不到**（瞬时 `Permission denied` / 共享冲突）不是一次观测。

**Blocked by:** None（只动 `tests/test_70_atomic_bake_products.py`）

**Status:** done（见 Comments）

## 现场（两次，形状逐字相同）

FAIL: test_the_poller_never_saw_a_complete_but_not_final_product
  AssertionError: … [Errno 13] Permission denied:
  '…\build\test-tmp\t70-atomic-bake\real-cli-out\miku_baked.vmd'
```

* **tech lead 的第一次权威验收**（master c3f4a9f）：这条红，同批还有 2 条 test_70 与 5 条 test_69（那 8 条的**另一个**原因已定性为票 23 的陈旧 GUI 二进制）；
* **票 20 的整跑第 1 次**（master aeccc37 + 票 20 分支）：`Ran 1605 / FAILED (failures=1)`，唯一红就是这条，**单独重跑那个模块 ⇒ `Ran 9 tests / OK`**；它的第 2 次整跑 ⇒ `OK`。

⇒ 这是**判据自己**的偶发，不是产品：`src/` 没动、产物那条路已经被票 15 改成"staging + 一次 rename"，而**读的人**在 `MoveFileEx` 换文件的那一瞬间拿到 `ERROR_ACCESS_DENIED`/共享冲突，是 **Windows 的固有行为**（票 15 自己量过 11 组 access×share：目标上有任何句柄时 `MoveFileEx` 就失败）。

## 修法

- [x] poller 的观测分成三类：**读到最终字节** / **读到完整但不是最终**（真缺陷形状 ⇒ 红） / **这一刻读不到**（不是观测）。
- [x] "读不到"**不许静默吞掉**：计数并在输出里报出来（"本次有 N 次读不到，最长连续 M 次"），并设一个上界：**读不到的次数超过上界 ⇒ 红，且用自己那条名字**（"产物长时间读不回来"），这样它不会变成掩盖真问题的洞。
- [x] ★ **反证必须仍然红**：把产物改回"原地重写最终路径"（票 15 的反证 A 那份改法）⇒ poller 必须照旧红，并打印出那条链（`7e245964 → 51d2372d → 13560604`）。
- [x] **分类函数本身要有判据**（不靠偶发）：给一串构造出来的观测（含"读不到"、"读到中间态"、"读到最终态"）⇒ 断言分类结果；把"读不到"当成"看到半成品"的旧行为改回来 ⇒ 这条红。
- [x] **同类普查**：这个模块里凡是"写完立刻读回来"的地方（含 CLI 那条路读 83 MB 产物）逐处核一遍，用**同一个** helper；票面写清哪些地方改了、为什么。
- [x] 全量 ⇒ `OK` + `[SKIP-CENSUS]` 跳过 0 条（★ 若这条偶发再出现，如实贴出来，不许说"环境性"）；不许新增 skip；不许改 `src/**`（产品已经是对的）；不许改 docs/**；注释按 ADR-0019。

## 纪律

* **判据判内容，不判可读性**：把"读不到"当"读到坏东西"，等于让判据的结论随机器负载翻转 —— 那正是本仓说的"会随未声明参数翻转的判决不是判决"。
* 与票 15 的关系：票 15 修的是**产品**（原子落盘、每进程 scratch），本票修的是**判据**；两者不许互相冒充。


## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-gui24`，分支 `impl/gui24-poller-judges-content`。
* **基线 294d7e2**（建工作树那一刻的 master，我自己 rev-parse 看过）。**如实记：我干活期间 master 走到了 97aea25**（票 22 验收那条：`src/**` 注释扫了 70 个文件、新增 `tests/test_71_comments_carry_no_ticket_or_doc_pointer.py` +148 行）。我没有把 master 并进本分支，也没动主检出 HEAD（那是**别人**挪的）。核对过：294d7e2 → 97aea25 这一段**没有碰** `tests/test_70_atomic_bake_products.py`（`git diff --stat 294d7e2 master -- tests/` 只有那一个新文件）⇒ 合并不会撞车。
* 实现提交 **198af85284c3eae5bcde2335152cf51d57246966**：只动 `tests/test_70_atomic_bake_products.py`（`+222/-45`）。`src/**`、`docs/**` 一个字没动；没加 skip；没用 `--allow-stale-binary`。
* 票面提交：本提交（只动本文件）。
* 一次性现场在主检出 `.dsh/t24/`：`t70-green-baseline.log`、`t70-counterproofA.log`、`t70-green-restored.log`、`classifier-counterproof.log`、`classifier-restored.log`、`full-suite.log`、`pack-build-only.log`、`build-restored.log`、`count_cases.py`、`bake_operator.cpp.orig`。
* 两次构建都带同一个 `MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64`：dev 走 `build.bat`、portable 走 `pack.bat --build-only` ⇒ `[OK] portable build only`。全量那次 runner 自己打了 `[INFO] 陈旧检查通过：… 检查了 mmdm.exe、mmdm_gui.exe、…`（两个二进制 mtime 都是 2026-10-02 02:29:23）⇒ 票 23 那个"build.bat 静默关掉 GUI"的坑没踩。

### 判据现在判内容，不判可读性

`observe_product(path)` 读**一次**并返回一次**观测**：`('bytes', (字节数, sha256))` / `('unreadable', 原因)` / `('absent', None)`。
`classify_observation(observation, final_sha)` 把一次观测判成四类里的一个：**`final`（读到最终字节）/ `not-final`（读到了、但不是最终 —— 真缺陷形状）/ `unreadable`（这一刻读不到 = **不是**观测）/ `absent`（路径不在）**。

* 轮询那条路（`ProductWatcher`）现在只记观测；判决留到导完那一刻（轮询期间还不知道最终是哪一份字节）。
* 账（`tally_observations`）：`not_final` 只收**读到过**的现场（同一种字节只记第一次见到）；`unreadable` 由 `unreadable_account` 单独数（次数 + 最长连续次数），**不进**那一栏。
* 上界：`UNREADABLE_LIMIT = 20` 次、`UNREADABLE_RUN_LIMIT = 5` 连续；超过 ⇒ 红，判词用**自己那条名字**：`产物长时间读不回来：N 次读不到（上界 20）、最长连续 M 次（上界 5）`。
* 每次轮询都把它打印出来（原始输出见下），所以"读不到"既不静默、也不是一条能盖住真问题的洞。
* 顺带修掉旧形状的一半毛病：旧代码是 `os.path.exists()` + `open()` **两个时刻**（`exists()` 自己吞掉 `PermissionError` ⇒ 那一瞬会被算成"文件不在"）；新形状只有一次 `open`，`FileNotFoundError` ⇒ absent、别的 `OSError` ⇒ unreadable。

### ★ 分类函数自己的判据（4 条新用例，不靠偶发）

`ObservationClassifierTest` 喂**构造出来的**观测串（absent / unreadable×2 / 中间态 / 最终态 / unreadable / 最终态）⇒ 断言每一次的判决、断言账（`not_final` 恰好一格、`unreadable=3`、`longest_unreadable_run=2`、`read=3`、`absent=1`），并断言"一直读不回来"⇒ 判词里出现 `产物长时间读不回来`、"连着 6 次"⇒ 红、而"一两次瞬时读不到"⇒ 不许红。

**把"读不到"当成"看到半成品"的旧行为改回来 ⇒ 这条红**（真做；原始输出 `.dsh/t24/classifier-counterproof.log`）：

```text
$ python tests/test_70_atomic_bake_products.py ObservationClassifierTest      # classify: unreadable → not-final（旧行为）
test_every_observation_gets_one_of_the_three_verdicts ... FAIL
test_the_tally_keeps_unreadable_out_of_the_not_final_states ... FAIL
AssertionError: Lists differ: ['absent', 'not-final', 'not-final', 'not-final', 'final', 'not-final', 'final'] !=
 ['absent', 'unreadable', 'unreadable', 'not-final', 'final', 'unreadable', 'final'] :
 把「这一刻读不到」判成了「读到了半成品」（或反过来），判决就会随机器负载翻转
AssertionError: Lists differ: [(0.1, 'P', 'e'), (0.3, 4096, '0000…')] != [(0.3, 4096, '0000…')] :
 「读不到」被算进了「读到了半成品」那一栏
Ran 4 tests in 0.004s
FAILED (failures=2)

$ python tests/test_70_atomic_bake_products.py ObservationClassifierTest      # 改回来
Ran 4 tests in 0.000s
OK
```

### ★ 反证 A 仍然红，并把那条链打出来（真做：改 → 重建 → 红 → 还原 → 重建 → 绿）

反证 A = 票 15 那份改法：`vmd_staging_path` 换回 `vmd_path`、删掉收尾那次 `rename`（= 自洽核对与收尾都**原地重写最终路径**）。`src/` 只在**那一次构建**里临时改成这样，提交里一个字都没有。

```text
$ git diff src/bake/bake_operator.cpp        # 反证 A（临时，未提交）
-        const std::string vmd_staging_path = vmd_path + "." + unique_suffix("staging");
+        const std::string vmd_staging_path = vmd_path;
… 并删掉 std::filesystem::rename(...) 与 "cannot install the baked VMD …" 那条失败面

$ MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=<Qt> cmd /c "tools\build.bat"   ⇒ rc=0
  build/mmdm.exe 761af7f9… → d4897a80…   build/mmdm_gui.exe 1dcfa552… → d3687ca0…（真的重链了）

$ python tests/test_70_atomic_bake_products.py
FAIL: test_the_poller_never_saw_a_complete_but_not_final_product
AssertionError: Lists differ: [(1790879144.3865066, 83098461, '7e245964f…'), (1790879202.2503548, 83098461, '51d2372d0…')] != []
  现场链：7e245964 → 51d2372d → 13560604
  最终 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62
[T70] 算子自己的产物路径：轮询 1920 次，平均周期 0.0946 s；文件不在 446 次 / 在 1474 次（读到 1474 次 /
      这一刻读不到 0 次，最长连续 0 次，上界 20 次 / 连续 5 次）；见到过的现场 3 种；非最终现场 2 种、
      窗口 57.9 s；现场链：7e245964 → 51d2372d → 13560604
Ran 13 tests in 183.807s
FAILED (failures=2)
```

★ 链与票 16 在整跑里看到的那条**逐字相同**，三份都是 **83098461** 字节 ⇒ 这条判据仍然认得出"完整但不是最终"的真缺陷；而且 A 这一跑"这一刻读不到"是 **0 次**（红完全来自内容，不来自可读性）。

**如实说两条**：① A 这次是 **2 红**，第 2 条是同一模块的 `test_a_product_somebody_else_holds_open_is_never_read_back`（`[FAIL] cannot re-read the candidate baked motion …`）—— A 把"原子落盘 + 点名改名那一步"整个拿掉了，而那条判据判的正是"不许把自己的产物重新打开"，所以它在这个临时树上必然一起红；这条是 A 自带的过定，不是本票判据的入口。② 还原后重建的二进制 sha 与 A 之前那一份不同（`d4897a80… → 9dde302f…`）：PE 里有每次都变的链接时间戳，所以**我不拿二进制 sha 当"同一份代码"的判据**，判据是下面那次真跑。

```text
$ cp <快照> src/bake/bake_operator.cpp && touch src/bake/bake_operator.cpp && git diff src/bake/bake_operator.cpp   # 空
$ MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=<Qt> cmd /c "tools\build.bat"   ⇒ rc=0
$ python tests/test_70_atomic_bake_products.py
Ran 13 tests in 176.112s
OK
[T70] 算子自己的产物路径：轮询 13522 次，平均周期 0.0129 s；文件不在 13476 次 / 在 46 次（读到 45 次 /
      这一刻读不到 1 次，最长连续 1 次，上界 20 次 / 连续 5 次）；见到过的现场 1 种；非最终现场 0 种、
      窗口 0.0 s；现场链：13560604
[T70] GUI 的目标路径：轮询 13764 次，平均周期 0.0126 s；文件不在 13753 次 / 在 11 次（读到 11 次 /
      这一刻读不到 0 次，最长连续 0 次，上界 20 次 / 连续 5 次）；见到过的现场 1 种；非最终现场 0 种、
      窗口 0.0 s；现场链：13560604
```

### 有没有再撞到那次偶发（如实）

**撞到了 1 次**：上面还原后那一跑里，算子产物路径有 **1 次**"这一刻读不到"（最长连续 1 次），判据照旧绿 —— 它按内容判。旧断言（`assertEqual(watcher.unreadable, [])`）会不会在**同一次**现场红，取决于那一刻旧的 `os.path.exists()` 那一步看不看得见（旧形状有两个时刻）：我不拿这一次当证据。

**证据是构造判据**：4 条用例、0.000 s、不依赖任何偶发（上面那节）。三次真资产整模块跑里"读不到"的次数是 **0 / 0（反证 A）/ 1（还原后）** —— 一次不是频率，我不把它写成"偶发率"。

### 同类普查：这个模块里"写完立刻读回来"的地方（同一个 helper）

`.dsh/wt/t-gui24/tests/test_70_atomic_bake_products.py` 里凡是"写完之后立刻把产物读回来"的地方，现在都走 `observe_product` + `read_back`（同一套重试 / 报出 / 上界 / 点名）：

| # | 位置 | 读的是什么 | 改之前 | 现在 | 为什么 |
|---|---|---|---|---|---|
| 1 | `ProductWatcher.run()` | 轮询期间两条最终路径（CLI 的 83 MB 产物 + GUI 目标） | `os.path.exists` + `open`，读不到进 `unreadable`，由 `unreadable == []` 判红 | `observe_product` 记观测，`tally_observations` 三类分开 | 本票的现场：轮询本来就在和写它的人抢同一个路径 |
| 2 | `ProductLandsAtomicallyTest.setUpClass` | 夹具产物 | `sha256_of()` = 裸 `open().read()` | `sha256_of()` → `read_back()` | 同形状的读，收进一条通道 |
| 3 | `test_the_manifest_carries_the_digest_…` | `manifest.json`（同一跑写下的第二份产物） | 裸 `open(..., encoding="utf-8")` | `read_back_text()`（同一条重试与上界，只是要内容） | manifest 也是"写完立刻读回来"，也是原子安装 ⇒ 同一个窗口 |
| 4 | `TwoProcessesOneRelativeTargetTest.setUpClass` | **CLI 那条 83 MB 产物**（进程刚退出） | `sha256_of()` + 另一次 `os.path.getsize()` | `read_back()[1][:2]`：字节数与 sha 取自**同一次**读，多余的第二次元数据读去掉了 | 最大的一份、最贵的窗口，一次读给两样 |
| 5 | `test_both_processes_succeed_on_the_same_relative_target` | 两个 GUI 产物 | `sha256_of()` | `sha256_of()` → `read_back()` | 同上 |
| 6 | `locked_product_verdict()` | 注入那条里"报了绿"时读盘产物 | `os.path.isfile()` + `sha256_of()` | `sha256_of()` → `read_back()`；helper 抛出的"产物长时间读不回来"被收成**判词**（`{"ok": False, "why": …}`），不是把用例炸掉 | 判据函数要给出"为什么" |

`read_back` 的形状：读不到就原地重试（`READ_BACK_PAUSE = 0.05 s`，最多到上界）；**重试过就在输出里报一行** `[T70] 写完立刻读回来：<路径> 前 N 次读不到（最长连续 M 次；上界 20 次 / 连续 5 次），第 K 次读到`；超过上界 ⇒ `AssertionError: <路径>：产物长时间读不回来：N 次读不到（上界 20）、最长连续 M 次（上界 5）`。（本票这几跑里这条路没重试过 ⇒ 没有那行输出；它不会静默。）

**核过、但没改的地方（逐条理由）**：

* 探针日志 `probe_text()`：读的是 GUI 自己的 stdout 落盘文件，没有别人在改它，也没有"最终字节"这回事。
* `write_weird_profile()` 读 `profiles/stable.json`：那是**输入**（仓库资产），不是这一跑写下的。
* `test_a_failing_operator_that_names_nothing_is_a_named_defect` 的 `os.path.exists(absolute(product))` 与各处的 `os.path.isfile()` 前置守卫：判的是"在不在"，不是"读到了什么"；`exists`/`isfile` 自己吞 `OSError` ⇒ 不可能变成随负载翻转的红。
* `work()` / `work_dir()` / `shutil.rmtree`：准备与清理，不是读回产物。
* **同形状但在别的模块**：`tests/test_63_export_baked_vmd.py:67` 的 `sha256_of(product)`（GUI 导出后读盘对账）也是"写完立刻读回来"的形状。本票限定只动 `tests/test_70_atomic_bake_products.py`，而且它读在"进程已经退出、没有并发的写"之后（窗口形状不同），我没动它 —— 登记在这里给下一票。

### 全量（★ 先 `pack.bat --build-only`，再 `test.bat`，两个都带 `MMDM_QT_ROOT`）

```text
[OK] portable build only                     （pack.bat --build-only，rc=0）
[INFO] 陈旧检查通过：… 检查了 mmdm.exe、mmdm_gui.exe、mmdm_io_selftest.exe、…
Ran 1609 tests in 1954.056s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1609 个用例全部通过
[OK] tests
```

本票自己的 13 条在这一次全量里逐条绿；其中两条现场是全量里现量的：

```text
[T70] CLI 参考产物 …\real-cli-out\miku_baked.vmd 83098461 字节 sha256=13560604de586c398dbe581b56a91c2c208cc07df10bdabda003a9dc9e040a62
[T70] 算子自己的产物路径：轮询 15833 次，平均周期 0.0130 s；文件不在 15803 次 / 在 30 次（读到 30 次 /
      这一刻读不到 0 次，最长连续 0 次，上界 20 次 / 连续 5 次）；见到过的现场 1 种；非最终现场 0 种、
      窗口 0.0 s；现场链：13560604
[T70] GUI 的目标路径：轮询 15943 次，平均周期 0.0129 s；文件不在 15931 次 / 在 12 次（读到 12 次 /
      这一刻读不到 0 次，最长连续 0 次，上界 20 次 / 连续 5 次）；见到过的现场 1 种；非最终现场 0 种、
      窗口 0.0 s；现场链：13560604
[T70] 窗口里出现过的临时目录 8 个（这一跑新建 8 个，同一次采样里最多同时 3 个）：…
```

### 计数账

`countTestCases()`（深数；`--list` 是浅数，没用它）：

```text
master 294d7e2（把 tests/test_70 换回 master 那份）: [COUNT] countTestCases() = 1605
本分支（+4 条新用例）:                               [COUNT] countTestCases() = 1609
tests/test_70_atomic_bake_products.py 自己: 9 → 13 条
```

⇒ 只增本票新加的 4 条（全在 `ObservationClassifierTest`）。一条 skip 都没加。
（★ master 现在自己也是 1609：那 +4 是它新增的 `tests/test_71_comments_carry_no_ticket_or_doc_pointer.py`；合并后应是 1613 —— 这个数我**没有**在合并树上量过，我没把 master 并进来。）

### 没做成的事（如实记）

* 没有把 `tests/test_63_export_baked_vmd.py` 那处同形状的读回改成同一个 helper（理由见普查最后一格）。
* 上界（20 次 / 连续 5 次）是我按形状定的，不是从数据里算出来的：瞬时冲突的形状是 1~2 次（票面现场 1 次；我这次 1 次），而"一直读不回来"会是上万次。每一次都打印出来 ⇒ 它是一条可以被推翻的数，不是黑箱容差。
* 本票没能在"整跑"里重演"整跑变红"（三次真资产整模块跑，1 次读不到、1 次也没红），所以我没拿到"旧判据在同一份现场上红"的整跑原始输出；我拿到的替代是：**构造判据**（对旧行为真红，上面有原始输出）+ 反证 A 的整模块红（链逐字相同）。

### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 294d7e2；只动 `tests/test_70_atomic_bake_products.py` + 本票面）。

**我核过的**：
* 分类面**读过**：`observe_product` → `final` / `unreadable` / `absent`，`classify_observation` 把它们判成 `final` / `not-final`（真缺陷）/ `unreadable`（**不是观测**）/ `absent`；轮询只记观测、判决留到导完；`not_final` 只收**读到过的**现场，读不到**单独数**（次数 + 最长连续），上界 20 / 5，超界用**自己那条名字**红（`产物长时间读不回来：N 次读不到（上界 20）、最长连续 M 次（上界 5）`），而且**每次轮询都打印** ⇒ 这两个数是可被推翻的，不是藏起来的阈值。
* ★ 它顺手修掉一个**真微妙的旧毛病**：旧形状是 `exists()` + `open()` **两个时刻**，而 `exists()` 会把 `PermissionError` 吞掉 ⇒ 那一瞬会被算成"**文件不在**"（而不是"读不到"）。这条我认，它是把"可读性"混进"内容"的另一种写法。
* **计数账我独立量过**：合并后深数（`unittest` discovery，110 个模块）= **1613** = 1605（票 20 后）+ 4（票 22）+ 4（本票）⇒ 两边的账都对得上。

**★ 它的两条证据我认为是本轮最正确的做法**：
1. **不靠偶发**：`ObservationClassifierTest` 4 条**构造输入**用例（absent / unreadable×2 / 中间态 / 最终态 / unreadable / 最终态），断言逐个判决与账（`not_final` 恰一格、`unreadable=3`、`longest_run=2`…）＋"一直读不回来"⇒ 判词带自己那条名字＋"一两次瞬时读不到"⇒ 不许红。把 `unreadable` 改回 `not-final`（旧行为）⇒ `FAILED (failures=2)` **点名**"『读不到』被算进了『读到了半成品』那一栏"。
2. **修完还认得出真缺陷**：反证 A（改回原地重写最终路径）⇒ poller 红并打出**逐字相同**的那条链 `7e245964 → 51d2372d → 13560604`（窗口 57.9 s、**读不到 0 次**）⇒ **红完全来自内容**。这一条是"没有把判据修钝"的证明，也是我要求它的那条。

**全量**：`Ran 1609 / OK / 跳过 0 条`（它先 `pack --build-only`（带 `MMDM_QT_ROOT`）⇒ 陈旧检查点名了 `mmdm.exe`/`mmdm_gui.exe` 且两者 mtime 同刻 ⇒ **票 23 的坑没踩**）。

**我接受的披露（它主动写的）**：① 上界 20/5 是**按形状定的**（瞬时 1~2 次、永久读不回来会是上万次），不是算出来的 —— 每一跑都打印，所以**可被推翻**；② 它没能拿到"整跑里旧判据在同一次现场红"的原始输出（偶发只在单独跑里出现 1 次）⇒ 替代是构造判据 + 反证 A 整模块红，**它没有把这两者混为一谈**；③ 还原后那一跑撞到 **1 次**"读不到"、新判据照旧绿，它**没有**拿这次来当"旧判据会红"的证据。

**同类普查**：模块内 6 处"写完立刻读回来"全走同一 helper（含 CLI 那条 83 MB 产物：字节数与 sha **同一次读**）；另 4 处核过未改并给了理由。