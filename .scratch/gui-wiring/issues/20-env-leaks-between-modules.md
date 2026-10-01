# 20: 环境泄漏：两个模块改了 `FAKE_MMD_*` / `MMDM_ORACLE_CONFIG` 从不还原

**What to build:** 让那两个模块（以及任何未来的模块）在用例结束后**环境原样**；并把"谁动了环境"这件事变成可判的。

**Blocked by:** —

**Status:** done（见 Comments：还原已修（两个模块，含"原本不存在 ⇒ 删掉"）；判据住在 runner 的模块边界上，点名字段是**键名 + 模块名 + 改动前后**；两条反证都真红过；全量 Ran 1605 / OK / skip 0。★ 顺手按"前提 ③"的自检口径（同一模块连跑两次、比输出与临时目录）做了，并报两条否定：它对这条泄漏是盲的，而且"临时目录内容一致"这个口径本身被产物里的墙钟时间戳与 pyc 推翻）

## 为什么

票 16 做 AST/环境扫描时发现：`tests/test_09_oracle_vertices.py:136-140` 与 `tests/test_27_collect_semantics.py:220-225` 往 `os.environ` 里塞了 `FAKE_MMD_BASE` / `FAKE_MMD_START` / `FAKE_MMD_END` / `FAKE_MMD_FPS` / `MMDM_ORACLE_CONFIG`，**从不还原**（同文件的别处用了 context manager，这两处没有）⇒ 泄漏给**后面每一个模块**的子进程。

实测结论（票 16）：这两个变量**不是**那条真资产红案的载体（把它们注入一次导出，产物 sha256 不变；`src/` 里也没人读它们 —— 只有 `scripts/mmd_oracle_collect.py` 与 fake bridge 读）。但它让"后面每个模块究竟跑在什么环境里"变成**没人知道的事** —— 这是纪律说的"一条会随未声明参数翻转的判决不是判决"在**测试环境**这一层的形态。

## 交付物 / 验收

- [x] 那两处（以及全仓同形状的其它处）用 context manager 或 try/finally 还原；改动后 `os.environ` 在用例结束后与用例前**逐键相同**。
- [x] **一条会红的判据**（行为判据，不是扫文本）：例如在 `tests/run_all.py` 的模块间做一次"环境快照对比"，或在 `unittest` 层面加一个基类/监听器：**某个模块跑完，`os.environ` 必须与跑之前逐键相同**；不满足 ⇒ 红并点名**是哪个键、被哪个模块改的**。
- [x] 反证：故意让某个模块泄漏一个键 ⇒ 上面那条判据红并点名（贴原始输出）。
- [x] 不许新增 skip；全量 ⇒ OK + `[SKIP-CENSUS]` 跳过 0 条；计数账写进票面（新增几条第）。

## 纪律

1. 判据判**行为**（环境是否还原），不许扫测试源码文本（ADR-0018/0019 的裁决）。
2. 这条修的不是"某一次的假红"，是"每个模块跑在什么环境里"这件事的**可知性**。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-gui20`，分支 `impl/gui20-env-leaks`，基线 **aeccc37**（= master）。主检出的 HEAD 一个字没动，别的工作树没碰；改动只落在 `tests/`（3 改 1 新增，`+282/-12`）。
* 实现提交：**5022e506619ef36af993f2b29fbba907257a640f**。
* 票面提交：本提交（只动本文件）。
* 一次性现场（日志、探针、原始输出）在主检出 `.dsh/t20/`。

### 修了什么（还原**被改过的键**，含"原本不存在 ⇒ 删掉"）

`tests/test_09_oracle_vertices.py` 的 `run_export()` 与 `tests/test_27_collect_semantics.py` 的 `run_in_process()`：改成先把本次要设的键存一份快照、`os.environ.update(...)`，在它们**本来就有的** `finally` 里逐键还原 —— 原本存在的设回原值，**原本不存在的 `pop` 掉**。两个文件的 sys.modules 还原一个字没动。

### ★ 判据：在**模块边界**上逐键比环境，点名"键名 + 哪个模块"

住在 `tests/run_all.py`：`discover` 出来的每个模块各包一层 `EnvironmentBoundarySuite`，**跑完该模块**就把 `os.environ` 与跑之前逐键比；有差 ⇒ 借一条合成用例的身分 `result.addFailure(...)` ⇒ rc=1、`[FAIL] N 个用例，M 个失败/出错`。判词带三样：**模块名**、**每个键**、**运行前/后的值**（长值截 120 字符并标总长）。它**不占用例数**（`testsRun` 只数真用例：红的那两次仍是 `Ran 7` / `Ran 24`）。

新增 4 条用例（`tests/test_71_environment_boundary.py`）：

* 3 条用假仓库（`tests/test_run_all_stale_guard.py` 的同一套假仓库 + 真 runner 子进程）把三种形状判死：**留一个键**、**删一个键**、**逐键还原**（正控）；每条都断言 rc 与点名的键名/模块名，并断言没动环境的邻居模块**不许**被一起点名。
* 1 条就是票面建议的探针形状：在**子进程**里 import 真模块、记下跑前与跑后的环境快照、把它那个模块的用例真跑一遍，然后比快照；对 `test_09_oracle_vertices.py` 与 `test_27_collect_semantics.py` 各判一次。

### 反证（真做，两条；原始输出）

**反证 ①：把还原去掉 ⇒ 红并点名；还原 ⇒ 绿。**（去掉的是**两个真模块**里的还原，跑真模块）

```text
$ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_09_oracle_vertices.py"        # 还原已去掉
test_09_oracle_vertices（模块边界） ... FAIL
FAIL: test_09_oracle_vertices（模块边界）
AssertionError: 模块 test_09_oracle_vertices 跑完之后环境没有回到跑之前：FAKE_MMD_BASE 运行前 不存在、运行后 'D:\...\build\test-tmp\t09-vertices\all'；FAKE_MMD_END 运行前 不存在、运行后 '2'；FAKE_MMD_FPS 运行前 不存在、运行后 '30.0'；FAKE_MMD_START 运行前 不存在、运行后 '0'；MMDM_ORACLE_CONFIG 运行前 不存在、运行后 '…（共 132 字符）。改过环境的用例必须在 finally / with 里还原，原本不存在的键要删回去（否则后面每个模块跑在什么环境里就没人知道）。
Ran 7 tests in 0.839s
FAILED (failures=1)
[FAIL] 7 个用例，1 个失败/出错

$ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_27_collect_semantics.py"      # 还原已去掉
test_27_collect_semantics（模块边界） ... FAIL
AssertionError: 模块 test_27_collect_semantics 跑完之后环境没有回到跑之前：FAKE_MMD_BASE …；FAKE_MMD_END …；FAKE_MMD_FPS …；FAKE_MMD_MODEL 运行前 不存在、运行后 '…\t27\in-process\vertex-stream\model.pmx'；FAKE_MMD_START …；MMDM_ORACLE_CONFIG …（共 144 字符）。
Ran 24 tests in 3.423s
FAILED (failures=1)
[FAIL] 24 个用例，1 个失败/出错
```

同一次（还原去掉）那条子进程探针用例也红：

```text
$ python tests/test_71_environment_boundary.py
FAIL: test_the_modules_that_exec_the_collector_leave_no_key_behind (...)
AssertionError: Lists differ: [{'key': 'FAKE_MMD_BASE', 'before': None, …}] != [] : 模块 test_09_oracle_vertices.py 跑完之后环境没有回到跑之前：[{"key": "FAKE_MMD_BASE", …}, … ]（它自己 7 条用例里 0 条没通过）
Ran 4 tests in 1.683s
FAILED (failures=1)
```

**还原放回去之后（同一个命令、同一个二进制）**：

```text
$ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_09_oracle_vertices.py"
Ran 7 tests in 0.396s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[OK] 7 个用例全部通过

$ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_27_collect_semantics.py"
Ran 24 tests in 3.371s
OK
[OK] 24 个用例全部通过

$ python tests/test_71_environment_boundary.py
Ran 4 tests in 4.881s
OK
```

**反证 ②：把守卫去掉 ⇒ 假绿，判据自己会红。**（把 `main()` 里的 `guarded_suite(suite)` 换回裸 `suite`）

```text
$ python tests/test_71_environment_boundary.py
FAIL: test_a_module_that_leaves_a_key_behind_is_red_and_named_by_key_and_module (...)
AssertionError: 0 != 1 : [INFO] 陈旧检查通过…Ran 2 tests in 0.000s … OK
FAIL: test_a_module_that_removes_a_key_is_red_and_named_by_key (...)
AssertionError: 0 != 1 : … Ran 2 tests in 0.000s … OK
Ran 4 tests in 5.532s
FAILED (failures=2)
```

恢复守卫 ⇒ `Ran 4 tests / OK`（正控那条在两边都绿）。

三问：**①** 改动真让被判的数变（泄漏 ⇒ 5/6 个键、rc=1；还原 ⇒ 0 键、rc=0）；**②** 只动了被判的那一样（没动环境的邻居模块与"逐键还原"的正控都仍绿）；**③** 不写这段代码这条判据会红（反证 ②）。

### 普查：`grep -n "os.environ\[" tests/` 与"改环境"的每一处逐处核

42 处**写**操作（`os.environ[k]=v` / `pop` / `update` / `setdefault` / `del` / `mock.patch.dict`）逐处核完：

| 位置 | 是什么 | 是否真的还原 |
|---|---|---|
| `tests/test_09_oracle_vertices.py:109-113` | 用例在**同一进程**里给采集器准备环境 | **漏了 ⇒ 已修** |
| `tests/test_27_collect_semantics.py:156-161` | 同上（多一个 `FAKE_MMD_MODEL`） | **漏了 ⇒ 已修** |
| `tests/test_02_vendor_verify.py:43-56` | `env()` 上下文管理器：原本不存在 ⇒ `pop` | 本来是对的 |
| `tests/test_02_dsh_root.py:34-49` | `env(**values)`：dict 快照 + 逐键复原 | 本来是对的 |
| `tests/test_50_lamb_witness.py:59-74` | 同上 | 本来是对的 |
| `tests/test_ground_truth_location.py:93-106` | 单键版 `env()` | 本来是对的 |
| `tests/test_fixture_channel_discipline.py:370-379` | get/set/finally，原本不存在 ⇒ `del` | 本来是对的 |
| `tests/test_02_python_pin.py:103-108` | `pop` + finally 复原（原本不存在就不设回） | 本来是对的 |
| `tests/test_29_tda_miku_full_character.py:69,81` | `mock.patch.dict`（退出时复原，含删掉新键） | 本来是对的 |
| `tests/test_29_tda_miku_full_character.py:89-103` | 只 `pop` 存在的键 + finally `update(saved)` | 本来是对的 |
| `tests/run_all.py:435` | runner 自己声明被测 exe（`MMDM_EXE`）：在**所有模块之前**、全进程同一个值 | 不是"用例改环境"；守卫的基线就取在它之后 |
| `tests/fake_mmdbridge_for_tests/run_fake_export.py:12-16` | 子进程驱动的入口：改的是**它自己进程**的环境，随进程消失 | 本来是对的（进程作用域） |
| `tools/python_embed.py:536-550` | 工具自证 ⑥，只在 `--self-test` 子进程路径上跑 | 本来是对的 |

其余 160 余处 `os.environ` 全是**读**或 `env = dict(os.environ)`（造子进程环境，改的是副本，漏不回父进程）；`tests/*.cpp` 里 **0 处**写环境。

### 前提 ③ 的自检口径（"同一模块连跑两次，输出与临时目录内容一致"）—— 我按它跑了，报两条**否定**

做法：在**同一个进程**里把一个模块的用例连跑两遍（pass1 / pass2），每遍记：**跑完后的 env 差**、stdout、该模块自己的临时目录（逐文件 sha256 + 条数）。

```text
test_09  还原前：pass1 env 差 5 键 [FAKE_MMD_BASE, FAKE_MMD_END, FAKE_MMD_FPS, FAKE_MMD_START, MMDM_ORACLE_CONFIG]；pass2 env 差 0 键
         还原后：pass1 env 差 0 键；pass2 env 差 0 键
test_27  还原前：pass1 env 差 6 键（多 FAKE_MMD_MODEL）；pass2 env 差 0 键
         还原后：pass1 env 差 0 键；pass2 env 差 0 键
两次 stdout：只差 "Ran N tests in X s" 那一段（0.383–4.125 s）
两次临时目录：53 / 198 条里有 5–36 条不相同 —— provenance.json（里面的 started_at / finished_at 是墙钟）×3..22、__pycache__/*.pyc（副本的 mtime/size 进了 pyc）×2..14
```

**否定 ①：这个口径对这条泄漏是盲的。** pass2 一开始环境里已经有 pass1 留下的键，而 pass2 又把同一批键设成同样的值 ⇒ "跑完之后"与"跑之前"看起来一样（env 差 0）。还原前也一样。真正看得见泄漏的是 **pass1 的边界差** —— 也就是本票 ★ 判据判的那一下。

**否定 ②："临时目录内容一致"这条口径本身不成立。** 采集器把 UTC 时刻写进 `provenance.json`（产品行为，判据不许改它），模块还会在临时目录里落下 `__pycache__/*.pyc`；还原前与还原后**都是** 36 条（t27）不一样。拿它当介质会**红在墙钟上、绿在真泄漏上** —— 能当介质的只有"边界上的环境快照"。

### 全量

前置与全量命令（同一个 `MMDM_QT_ROOT`；`tools\test.bat` 会把参数转发给 `build.bat`/cmake，**所以别给它加 `--pattern`**）：

```text
MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=<主检出>/.dsh/qt/6.11.2/msvc2022_64 cmd /c "tools\pack.bat" --build-only
    → [OK] portable build only   PACK_RC=0
MSYS_NO_PATHCONV=1 MMDM_QT_ROOT=<主检出>/.dsh/qt/6.11.2/msvc2022_64 cmd /c "tools\test.bat"
```

第 1 次（`.dsh/t20/fullrun_after.log`）：

```text
Ran 1605 tests in 1558.791s

FAILED (failures=1)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[FAIL] 1605 个用例，1 个失败/出错
```

红的是 `test_70_atomic_bake_products.TwoProcessesOneRelativeTargetTest.test_the_poller_never_saw_a_complete_but_not_final_product`：`[Errno 13] Permission denied ... build\test-tmp\t70-atomic-bake\real-cli-out\miku_baked.vmd`（83 MB 刚写完就被读）。单独重跑该模块：`Ran 9 tests in 210.020s / OK`（`.dsh/t20/t70_retry2.log`）。这与票 19 记下的那条偶发**同形**（同一份产物、同一类"读不回来"），归票 15；**不是**本票引起的：那条在第 3023 行，本票新增的模块在第 3028-3031 行 —— 它跑在**前面**；何况本票没碰 `src/`（带 `MMDM_QT_ROOT` 重跑 `build.bat` 是 `ninja: no work to do`）。

第 2 次（`.dsh/t20/fullrun_after2.log`）：

```text
Ran 1605 tests in 1580.128s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1605 个用例全部通过
```

两次都是 **Ran 1605**、skip **0**；两次全量里 `（模块边界）` 出现 **0 次**（109 个模块一个都没漏）。

**我的仪器失误（如实记）**：第一次想"挑一个模块跑"时给 `tools\test.bat` 加了 `--pattern`，`%*` 把它转发给 cmake ⇒ 一次 configure 失败（`Unknown argument --pattern`）。它没改构建缓存：随后带 `MMDM_QT_ROOT` 重跑 `build.bat` 是 `ninja: no work to do`、`[OK] build\mmdm.exe`。挑模块要用 `python tests/run_all.py --pattern ...`。

### 计数账

* 基线（master **aeccc37**，同机现量）：**1601** 条（= 票 15 验收记的 1601）。
* 本分支：**1605** 条 = 1601 + **4**（`tests/test_71_environment_boundary.py` 的 4 条）。
* 计数仪器：`unittest.TestLoader().discover(...).countTestCases()`（递归）。**`--list` 不能当仪器**：它只数 `for case in group` 一层 —— master 报 405、本分支报 407（108 → 109 个模块），全量实际是 1601 → 1605。这是 runner 本来就有的浅数，本票没碰，登记给改 runner 的那一轮。
* 没新增 skip（两次全量 0 条）；**没用** `--allow-stale-binary`。

### 边界（如实登记）

1. 守卫判的是**模块跑完那一刻**。`discover` 一次性 import 所有模块，**import 期**的环境改动归不到某个模块；今天 `tests/` 里也没有 import 期改环境的代码（42 处写操作全在函数体内）。这条登记给"一个模块一个进程"的那一轮。
2. 守卫住在 runner（`tests/run_all.py`）：`python -m unittest` 直接跑不经过它。测试缝本来就是 runner（`tools\test.bat` 是唯一入口）。
3. 新增文件在索引里是 **LF**（= 本仓 `.py` 的存储形式；`core.autocrlf=true` 检出成 CRLF），`git status` 干净。
4. 没动：`src/**`、`docs/**`、期望值、阈值、用例名、用例集合；主检出 HEAD 一个字没动。
