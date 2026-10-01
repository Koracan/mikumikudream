# 25: `test_63` 里同一形状的"写完立刻读回来"

**What to build:** 把票 24 在 `test_70` 里立的那套"读回来"口径（`observe_product` / 读不到单独数 + 上界 + 自己那条名字）用到 `tests/test_63_export_baked_vmd.py` 的同形状读回处。

**Blocked by:** issue 05（`13407e8b`，它可能也要动 `test_63` —— 避免撞车，等它落地再派）

**Status:** done（见 Comments）

## 为什么

票 24 做了同类普查，只动 `test_70`（票面限定），并**点名**了外面这一处：
`tests/test_63_export_baked_vmd.py:67` 的 `sha256_of(product)` —— 同形状（写完立刻读回来），**窗口形状不同**（那条读发生在**进程退出之后**，所以偶发概率低得多，这也是它没被列为红的原因）。

## 交付物 / 验收

- [ ] 用**同一个** helper（不许复制一份新的）：读不到 ⇒ 单独计数、上界、超界用自己那条名字红；不许把"读不到"当"读到坏东西"。
- [ ] 判据：构造输入那套口径**已经**在 `test_70` 里（票 24 的 `ObservationClassifierTest`）—— 本票**不重复造**，只需证明调用点换成了同一 helper（例如断言它调用的是那个函数，或让票 24 的构造判据覆盖新调用点）。
- [ ] **反证**：把这条读回改回"读不到就当失败"⇒ 用构造输入/注入让它红；改回 ⇒ 绿。
- [ ] 全量 ⇒ `OK` + `[SKIP-CENSUS]` 跳过 0 条；用例数只增本票新增的那些（`countTestCases()` 口径）；★ 全量前 `build.bat` 与 `pack.bat --build-only` **都要带** `MMDM_QT_ROOT`（见票 23）；不许用 `--allow-stale-binary`；不许新增 skip；不许改 `src/**`；注释按 ADR-0019。

## 纪律

* **同形状的读回只许有一份实现**（票 24 已经给出那份）：第二个调用点应当**复用它**，不是再写一遍 —— 否则下一次"判据随负载翻转"会在另一个文件里重演。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-25`，分支 `impl/25-test63-reads-back`；基线 **fd6000d**（建工作树那一刻自己 `git rev-parse` 的 master）。干活期间没有并 master，也没动主检出的 HEAD（主检出一直干净）。
* **实现提交 b6d18cfffd3f203a1da715d2c5a2812a431f0b6f**：只动 `tests/test_63_export_baked_vmd.py`（`+103/-11`）。`src/**`、`docs/**` 一个字没动；没加 skip；没用 `--allow-stale-binary`。
* 票面提交：本提交（只动本文件）。
* 构建：`MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=D:/…/.dsh/qt/6.11.2/msvc2022_64 cmd /c "tools\build.bat"` ⇒ rc=0（`.dsh/t25/build-baseline.log`）：`[OK] …\build\mmdm.exe`、`-- [OK] Qt 校验通过：…（Qt 6.11.2 / win64_msvc2022_64 …）` ⇒ **GUI 真的在**，票 23 的坑没踩；`mmdm.exe` mtime 06:00:46、`mmdm_gui.exe` 06:00:54。
* 现场在主检出 `.dsh/t25/`：`build-baseline.log`、`newclass-green.log`、`newclass-counterproof.log`、`newclass-restored.log`、`t63-before.log`、`t63-after.log`、`t68-after.log`、`count-baseline.json`、`count-after.json`、`modules.txt`、`compare_cases.py`、`probe_readback.py`、`test_63.after.py`、`impl-commit-msg.txt`。

### 调用点现在用的是**同一份**实现（判据不重复造）

`tests/test_63_export_baked_vmd.py` 里凡是"写完立刻读回来"的读盘，现在都走那一份：

| # | 位置 | 之前 | 现在 | 为什么 |
|---|---|---|---|---|
| 1 | `sha256_of()`（:67 那处；`tests/test_68_export_progress.py` 也 import 它） | 裸 `open().read()`，一次读不到 = 失败 | `atomic_bake.read_back(absolute(relative))[1][1]` | 票 24 点名的那处：同形状、同一套重试 / 上界 / 点名 |
| 2 | `assert_exported_product` | `os.path.getsize()` **加** `sha256_of()`（两个时刻、两次打开） | `size_and_sha256_of()`：**同一次**读给字节数与摘要 | 产物正在被换掉时，两次读各自撞一次窗口 |
| 3 | 两处 CLI 产物的 `setUpClass` + 两处打印 | `sha256_of()` + `os.path.getsize()` | `size_and_sha256_of()`，打印用同一个 `cli_size` | 少一次窗口，少一处读数分叉 |
| 4 | 真资产那条物化动作的判据 | `sha256_of()` 读了两次 | 读一次给两处用 | 同上 |
| 5 | 夹具 / 真值源文件的 sha | 同一个函数 | 同一个函数（现在它只有一份实现） | 一个函数一个口径，不再分叉 |

* `test_63` 直接 `import test_70_atomic_bake_products as atomic_bake`，并在调用点用 `atomic_bake.…` 取值（模块属性查找）—— 所以下面第 1 条判据能把"走的是那一份"**测出来**，而不是"读起来像"。
* **分类判据没有第二份**：`ObservationClassifierTest`（构造出来的观测串 ⇒ 判决 / 账 / 上界 / 自己那条名字）**仍在 `tests/test_70_atomic_bake_products.py`**，本票一条都没搬、没抄、没改。本票新增的三条判的**不是**分类函数，而是**这个调用点**：

  1. `test_the_read_back_is_the_one_implementation_not_a_copy`：把 `atomic_bake.read_back` 换成记录用的替身 ⇒ 断言它**收到了那个绝对路径**（`calls == [absolute(relative)]`）且摘要正确。自己抄一份读盘 ⇒ 这条红（反证里真的红了）。
  2. `test_a_product_that_is_unreadable_for_a_moment_is_read_back_anyway`：用 Win32 共享模式把产物按住（能写、**读不到**）；**松手由"真的读不到"驱动**（读到第 3 次读不到时 `release`，**不看时钟**），所以这不是一次赛跑。断言：仍然读回来、字节正确、并且那几次"读不到"被**报出来**。用例里还有一条自检：按住的时候裸 `open()` 必须抛 `OSError` ⇒ 注入真的生效（不是造了个假的）。
  3. `test_a_product_that_never_comes_back_is_red_by_its_own_name`：一直按住 ⇒ 断言抛的是**自己那条名字**（`产物长时间读不回来`）且点出路径与上界（约 1.16 s、22 次读不到、上界 20/5）。

* 注入的窗口是真的（`.dsh/t25/probe_readback.py`，机制探针）：

```text
[probe] bare open while held: PermissionError: [Errno 13] Permission denied: '…\read-back\held.vmd'
[probe] read_back after hold: size=4352 elapsed=0.222s
[probe] digest ok: True
[probe] stdout: '[T70] 写完立刻读回来：… 前 4 次读不到（最长连续 4 次；上界 20 次 / 连续 5 次），第 5 次读到\n'
[probe] never-come-back raised after 1.159s: …：产物长时间读不回来：22 次读不到（上界 20）、最长连续 22 次（上界 5）
```

### ★ 反证 A：把这条读回改回"读不到就当失败"⇒ 真红；改回 ⇒ 真绿

**改法**（只改两处，不提交）：把 `sha256_of()` 与 `size_and_sha256_of()` 换回旧形状 —— `with open(absolute(relative), "rb") as handle: return hashlib.sha256(handle.read()).hexdigest()`，以及 `os.path.getsize(absolute(relative)), sha256_of(relative)`。

```text
$ python tests/test_63_export_baked_vmd.py ReadsProductsBackThroughTheOneImplementationTest   # 旧形状（读不到就当失败）
test_a_product_that_is_unreadable_for_a_moment_is_read_back_anyway (...) ... ERROR
test_a_product_that_never_comes_back_is_red_by_its_own_name (...) ... ERROR
test_the_read_back_is_the_one_implementation_not_a_copy (...) ... FAIL
  File "…\tests\test_63_export_baked_vmd.py", line 75, in sha256_of
    with open(absolute(relative), "rb") as handle:
PermissionError: [Errno 13] Permission denied: '…\read-back\held-for-a-moment.vmd'
PermissionError: [Errno 13] Permission denied: '…\read-back\never-comes-back.vmd'
AssertionError: Lists differ: [] != ['…\read-back\one-implementation.vmd'] :
  这份读回没有走那一份实现（自己抄了一份读盘）：它读了 []
Ran 3 tests in 0.007s

FAILED (failures=1, errors=2)

$ python tests/test_63_export_baked_vmd.py ReadsProductsBackThroughTheOneImplementationTest   # 改回来
test_a_product_that_is_unreadable_for_a_moment_is_read_back_anyway (...) ... ok
test_a_product_that_never_comes_back_is_red_by_its_own_name (...) ... ok
test_the_read_back_is_the_one_implementation_not_a_copy (...) ... ok
Ran 3 tests in 1.221s

OK
```

⇒ 旧形状 3 条全红（两条 `PermissionError`、一条点名"又抄了一份读盘"），改回来 3 条全绿（原始日志 `newclass-counterproof.log` / `newclass-restored.log`）。**"读不到"在旧形状里就是失败**这件事，是被注入的那次真读不到抓出来的，不是偶发。

### 结论不变：`test_63` 的 29 条一条没动、一条没变

同一棵树、同一份二进制（只换 `tests/test_63_export_baked_vmd.py` 那一份文件）：

```text
before（master 那 29 条）  python tests/run_all.py --tier full --pattern "test_63*.py" -j 2
  [WORKER] module=test_63_export_baked_vmd pid=345392 rc=0 耗时=364.0s
  [SKIP-CENSUS] 跳过 0 条   [SKIP-CENSUS]   0 条：本模块所有用例都真的跑了
  Ran 29 tests in 363.755s
  OK
  [T63] 真资产：GUI 83098461 字节 sha256=13560604… == CLI 83098461 字节 sha256=13560604…

after（本票的 32 条）      python tests/run_all.py --tier full --pattern "test_63*.py" -j 2
  [WORKER] module=test_63_export_baked_vmd pid=347100 rc=0 耗时=308.0s
  [SKIP-CENSUS] 跳过 0 条   [SKIP-CENSUS]   0 条：本模块所有用例都真的跑了
  Ran 32 tests in 307.657s
  OK
  [T63] 真资产：GUI 83098461 字节 sha256=13560604… == CLI 83098461 字节 sha256=13560604…
```

逐条对账（`.dsh/t25/compare_cases.py`，按用例名比，不看顺序）：

```text
before: 29 cases, not-ok={}
after : 32 cases, not-ok={}
pre-existing missing after: []
added: ['test_a_product_that_is_unreadable_for_a_moment_is_read_back_anyway',
        'test_a_product_that_never_comes_back_is_red_by_its_own_name',
        'test_the_read_back_is_the_one_implementation_not_a_copy']
```

⇒ 29 条旧用例**一条不缺、一条没红**，只多本票新增的 3 条；两条跑的产品字节也一致（夹具 9398 字节 sha256=`26bce40f…`；真资产 83098461 字节 sha256=`13560604…`，与票 24 打出来的那条链尾逐字相同）。0 skip 两跑都是。

### 另一个消费者：`test_68`（它 import 的就是这个 `sha256_of`）

```text
python tests/run_all.py --tier full --pattern "test_68*.py" -j 2
[INFO] tier=full jobs=1（请求 2，只有 1 个模块）pattern=test_68*.py 耗时=181.1s
[RESULT] 通过 17，失败 0，出错 0，跳过 0，未判定 0
[FILE] …\build\test-results\20261001T221902Z-full-j2.txt
```

（`tests/test_68_export_progress.py` 一个字没动；它那几处读回跟着走同一份。）

### 全量档的结果文件 + 计数账

**全量档结果文件**（本票自己那一跑，`--tier full`）：

* 改动后：`D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-25\build\test-results\20261001T220815Z-full-j2.txt`（32 通过 / 0 失败 / 0 出错 / 0 跳过 / 0 未判定）
* 基线（同一棵树、master 那份 test_63）：`…\build\test-results\20261001T221442Z-full-j2.txt`（29 通过，其余同上）

**计数账**（口径 = runner 自己的深数 `--_count` ⇒ `len(list(iter_cases(module_suite(name))))`，115 个模块，与 `countTestCases()` 同一件事；`--list` 的浅数没用）：

```text
基线（主检出 = master fd6000d）: 115 个模块，总计 1644（test_63 = 29，test_68 = 17，test_70 = 13）
本分支（工作树）:               115 个模块，总计 1647（test_63 = 32）
只有 test_63 一个模块变了：{'test_63_export_baked_vmd': (29, 32)}
```

⇒ 只增本票新增的 3 条，别处一条没动；1644 与 runner 那一轮公布的 master 数字逐字相同（同一口径的旁证）。一条 skip 都没加。

### 没做成的事 / 如实记

* **没有为这一票跑整套**（父指令：别为了它跑整套）。我给的是**全量档**的两次 `--pattern "test_63*.py"` 结果文件 + 另一个消费者 `test_68` 的全量档跑 + 115 个模块的深数；"整套全量"那种读数这一票没有。
* 两份结果文件的 header 都写着 `load = 未声明（cpu_count=14；…）` ⇒ 那两次耗时（308.0 s / 364.0 s）不能与别的机器 / 别的时刻比。两次都是 `-j 2` 请求，实际 `jobs=1`（只有一个模块）。
* **共享的那份 helper 的报出前缀还是 `[T70]`**（它出生在那个模块）。本票**没有**改 `test_70` 那一行：那不是本票的范围，而且会动到别人票面里引用的原文。后果如实记：`test_63` 里一旦真的重试，模块转录里会出现 `[T70] 写完立刻读回来：…` 这一行（路径是真的，前缀是出生地）。要不要换成与模块无关的前缀，请 tech lead 定。
* 上界（20 次 / 连续 5 次）与重试间隔（0.05 s）不是本票量的，是票 24 定的；本票只证明**这个调用点也吃同一套**（第 3 条判据 + 上面的机制探针）。
* 反证那一次（旧形状）我用了 `| tee`，所以那一跑的 `rc` 是 `tee` 的（0）；红以输出里的 `FAILED (failures=1, errors=2)` 为准。还原那一次是直接重定向，`RC=0` 是真跑的。
* 反证只做了"A：改回裸 `open`"。没有做"改回 `exists() + open()` 两个时刻"那一版：`test_63` 原来那处**不是**那个形状（它从来就是一个 `open`），所以那一版在这里没有对应的旧形状可回。
* 本票**没有**把 `read_back` 从 `test_70` 里搬进一个共享模块（例如 `tests/read_back.py`）：那会动到 `test_70` 与票 24 的判据位置，而票面要的是"第二个调用点复用它"。现在的形状是 `test_63` import `test_70`（`tests/` 里早就有跨模块 import 的先例：`test_63` 本来就 import `test_59_window_wiring` / `test_13_gui_shell`）。如果 tech lead 想要"读回"成为第三个中立模块，那是一次单独的重构。
### 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 fd6000d；只动 `tests/test_63_export_baked_vmd.py` + 本票面）。

**★ 它把"复用"做成了可证的**（我读了实现）：`import test_70_atomic_bake_products as atomic_bake` + 在**调用点**用模块属性取值 ⇒ `sha256_of()` 就是 `read_back` 那一份；并且**新增一条"派遣判据"**：把 `atomic_bake.read_back` 换成记录替身 ⇒ 断言调用点**真的**走那一份（**自己抄一份就红**）。这比"看起来一样"强得多 —— 同形状的读回从此只有一份实现。

**它顺带修的一处**：`size_and_sha256_of()` 让**字节数与摘要来自同一次读**，替掉了 `getsize()+sha256_of()` 那种"两次读、两个时刻"的写法（与票 24 修 `exists()+open()` 是同一类毛病）。

**它的三条新判据**我认，尤其第 ② 条：Win32 按住产物（可写/读不到），**松手由"第 3 次真读不到"驱动、不看时钟** ⇒ 不引入新的时序脆弱；第 ③ 条"一直按住"⇒ 红且用**自己那条名字**（`产物长时间读不回来` + 路径 + 上界，~1.16 s、22 次拒绝）。

**反证**：改回裸 `open` ⇒ `FAILED (failures=1, errors=2)`（两条 `PermissionError` + 一条点名"这份读回没有走那一份实现…它读了 []"）；改回 ⇒ `Ran 3 / OK`。

**结论不变**（同一棵树、同一份二进制、只换那一份测试文件）：`--tier full --pattern "test_63*.py" -j 2` 基线 `Ran 29 / OK / 跳过 0` → 改后 `Ran 32 / OK / 跳过 0`；逐条对账 29 条旧用例**一条不缺、一条没红**，只多 3 条；两跑产物字节一致（夹具 9398 / `26bce40f…`；**真资产 83098461 / `13560604…`** = 本仓那个钉子）。另一个消费者 `test_68`（它 import 的就是这个 `sha256_of`）⇒ 17 通过 / 0 跳过。

**计数账我独立量过**：合并后深数 = **1647 条 / 115 模块**（`test_63` 29 → 32，只有这一个模块变了）✔。

**我接受的披露**：① 它**没有**为这一票跑整套（按我的指令）；② 共享 helper 的重试报出前缀仍是出生地的 `[T70]`（它没改 `test_70`，因为那会牵动另一张票面的引文）—— 我**登记成票 26**（纯措辞：把出生地标签换成模块中性的），不阻塞交付；③ 上界 20/连续 5/0.05 s 是票 24 的，本票没重测；④ 反证那次因为 `| tee`，rc 是 tee 的 0，**红是 `FAILED` 那一行** —— 这条它主动说清了，我认。