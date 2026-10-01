# 19: 两处漏网的注释：`tests/test_68_export_progress.py`（票 18 之后才出生）与 `tests/*.cpp`

**What to build:** 把 ADR-0019 的注释规矩补到最后两处没被扫到的地方：① 票 12 新建的 `tests/test_68_export_progress.py`（它出生在票 18 的分支基点之后 ⇒ 票 18 的清扫没覆盖它）；② `tests/*.cpp`（票 18 只扫 `tests/**/*.py`，且 **AST 证明罩不住 C++**）。

**Blocked by:** —（12 已合；18 一合这条就能动；两处都与 16/17 的文件不重叠）

**Status:** done（见 Comments：三个文件、注释 74+15 → 12+3 行、docstring 78 → 0；证明换了介质也成立 —— Python 是 AST + 用例清单，C++ 是"注释过滤后的 diff 为空" + 编译产物。★ 票面写的那条 C++ 介质（产物 raw sha256 逐字节相同）**本身不成立**，我用控制实验把它证伪后换成"归零时间戳字段后逐字节相同"）

## 为什么

票 18 把 `tests/**/*.py` 的注释与 docstring 从 **10091 行清到 277 行**（其中 156 行是 `# noqa` / `# pragma` / shebang 这类**工具指令**，17 条是测试纪律 §1 要求的**期望值出处**留话），并用 AST 证明改动是纯文字。
我（tech lead）自己重跑了那条证明（`git show <base>:f` vs `git show <branch>:f`，去掉 docstring 节点后 `ast.dump` 逐字符比）⇒ **115 个文件全部相同、0 个不同**。

但它**明确登记了两处没扫到**（这是它对的地方 —— 不含糊地冒充"残留为零"）：

* `tests/test_68_export_progress.py`：票 12 新建，出生在票 18 的分支基点（17ad3f7）之后 ⇒ 从未被扫。
* `tests/*.cpp`：**10 行注释 + 3 行 printf 字符串**。字符串属产品输出（ADR-0019 决定 4，不归本类）；那 10 行注释要清，但**AST 证明不适用**（C++ 没有 Python 的 AST 那条路）。
* 顺带核一下 `tests/**/*.py` 改动后**新出现**的注释（票 17/16 之后也可能有新文件）—— 有就一并清。

## 交付物 / 验收

- [ ] `tests/test_68_export_progress.py`：按 ADR-0019 清（删历史/指向/复述；`src/operators/progress.h` 那种"为什么 thread_local / 进度不许进产物"如果写在测试侧，留**一句 why**，去掉票号）。证明：**AST 证明**（同上，`git show <base>:f` vs 改动后，去 docstring 后逐字符相同）+ 用例 id 清单不变 + 全量 `Ran` 同一个数。
- [ ] `tests/*.cpp`：只清**注释**（不许碰那 3 行 printf **字符串**）。证明：① `git diff -U0 tests/*.cpp` 过滤掉注释行后**零行**；② **编译产物的 sha256 与改动前逐字节相同**（先构建一次存下哈希，改完重建再比 —— 这是 C++ 这边的"AST 证明"替身）；③ 全量 `Ran` 同一个数。
- [ ] 残留如实报数：`grep -rn "票 [0-9]\|docs/\|\.scratch\|ADR-00" tests/`（把 `.py` 的运行时字符串、`test_*.cpp` 的 printf 字符串分开计数）与**逐文件前后行数**写进票面。
- [ ] 不许改 `src/**`、`docs/**`、期望值、阈值、用例名、用例集合；不许新增 skip；全量 ⇒ OK + `[SKIP-CENSUS]` 跳过 0 条。

## 纪律

1. 删，不改指；判准只有"读代码的人看不看得出来"（ADR-0019）。
2. 证明要**换了介质也成立**：Python 用 AST，C++ 用"注释过滤后的 diff 为空 + 产物 sha256 不变"。
3. 撞上真资产烘焙那条已知偶发（票 15）不许判成"环境性"：留现场、单独重跑、如实写。

## Comments

### 分支 / 基线 / 提交

* 工作树 `.dsh/wt/t-gui19`，分支 `impl/gui19-last-comment-holes`，基线 **27f5eb1**（= master）。主检出的 HEAD 一个字没动，别的工作树没碰；改动只落在 `tests/`（3 个文件）。
* 实现提交：**6a08b533f4a986d132a4b111949b442e1e4144ec**（`9 insertions(+), 161 deletions(-)`，3 个文件）。
* 票面提交：本提交（只动本文件）。

### 两处怎么清的

#### ① `tests/test_68_export_progress.py`：464 → 374 行（注释 15 → 3，docstring 78 → 0）

删的是四类：module docstring（票 12 的病根叙述、①-⑥ 验收清单、反证 A/B 的叙述、"期望值从哪来"的元叙述）、20 个函数/类/用例 docstring（复述判据 + 票面条号）、指向别的票实现的注释（"探针/定位/CLI 对账只有一份（票 59/13/05 的实现）"）、版式横幅（`# ---- ... ----` ×5）与复述断言的行内注释；顺手删掉 `# -*- coding: utf-8 -*-`（Python 3 源码固定 UTF-8，与票 18 删掉的 102 条同形）。

留 3 句（**逐条理由**；判准是"读代码看不出来"）：

| # | 位置 | 留下来的那一行 | 为什么看不出来 |
|---|---|---|---|
| 1 | `work()` | `# 交给 exe 的 op 文本按第一个 ':' 切分：路径不许带盘符（会被当成 op 名）。` | 这个 helper 为什么返回**仓库相对**路径：`src/gui/app_session.cpp` 的 `parse_window_op` 按**第一个 ':'** 取 head，`D:/...` 会被当成 op 名拒掉 |
| 2 | `assert_responsive()` | `# ticks 只可能来自探针自己的 QTimer（被测实现碰不到它）⇒ 这是证据，不是自报。` | 这条判据**凭什么算证据**（计时器住在探针里）；不说这句，ticks>0 只是个自报的数 |
| 3 | `test_the_bytes_are_the_same_with_and_without_the_progress_feedback()` | `# 关必须是真的关，否则上面的字节比较是空转（事件 0 条、控件 0 次写入、回调没装）。` | 为什么后面还跟 4 条 "events=0 / 控件没写 / 回调没装" 的断言 —— 防的是**空转的绿** |

#### ② `tests/*.cpp`：只清注释（156 → 134 / 311 → 271 行；注释 26 → 4 / 48 → 8）

`test_12_motion_sampler_key_order.cpp` 删 22 行：整块文件头（这条为什么存在、nanoem 的 qsort、未修前必红的期望值举例、构建目标与驱动、退出码规则）、骨轨 B/C/IK 的文件顺序说明、四条 `(1)(2)(3)(4)` 判据复述。留 4 行：

| # | 留下来的那一行 | 为什么看不出来 |
|---|---|---|
| 1 | `// 故意不用 assert：Release 构建把它优化掉（判据改用 check() 累计失败数 + 退出码）。` | 一个测试文件里没有 `assert` 看上去就是错的；为什么不用，代码里看不出来 |
| 2 | `// InterpolationCurve 默认就是 (20,20,107,107) = 线性，正好让期望值能手算。` | §1 的例外：硬编码期望值 6.0 / 1.5 的**唯一**依据是"默认曲线 = 线性"（生产者：`mmdm::BoneKeyframe` 的默认插值曲线），代码里只看得见 `bone_key()` 没设曲线 |
| 3 | `// 只用来打印「按文件顺序」的参考值：判据不用它。` | 一个测试里为什么有**第二份**实现（影子实现）：它只喂诊断打印，不进判据 |
| 4 | `}  // namespace` | 行尾闭合标签，未动（见"边界"） |

`test_32_invoke_identity.cpp` 删 40 行：整块文件头（为什么要 C++ 单测、①-⑧ 清单、"票 17 授权改动"的载荷更换史、构建/驱动/退出码）、`io/text_encoding.h` 的编码说明、`①`-`⑧` 版式横幅、`⑤/⑤2/⑤3` 的复述。留 8 行：

| # | 留下来的那一行 | 为什么看不出来 |
|---|---|---|
| 1 | `// 故意不用 assert：...` | 同上 |
| 2 | `// 会话里那份动作**重新编码**出来的字节（Anchored 摆位 = 编辑算子写盘用的同一套）。` | 为什么这条比对用 `UnkeyedPlacement::Anchored`：只有与编辑算子写盘同一套摆位，"逐字节相同"才可比（跨文件契约） |
| 3 | `// 同一锚组内必须是帧号升序（draft_from_motion 按帧号喂入 ⇒ stable_sort 保住）。` | 期望值（两条新键的先后）的生产者：`draft_from_motion` 按帧号喂入 + `stable_sort` |
| 4 | `// 只数 delta 条数（撤销策略不在这里）。` | 这个 journal 双为什么只数条数、不实现撤销 |
| 5 | `}  // namespace` | 行尾闭合标签，未动 |
| 6 | `// 只判新插入那两条的先后：源文件自己那条轨可以不按帧号升序，拿整条轨判会红在源数据上。` | 为什么判据**只**看两条新键的位置，而不是整条轨 |
| 7 | `// 复原：把第二次插入删回去（后面的检查要从「只插过第一条」的状态出发）` | 为什么这块后面要做一次 delete：状态机不写在代码里 |
| 8 | `delete_execute["motion"] = set_output;   // 从**编辑过的**文件出发` | 行尾注释，未动 |

★ 那 3 行 printf 字符串**一个字节没动**（产品输出，ADR-0019 决定 4）。而且不是"我没碰"这种自述：用词法把 3 个文件里带 `票 [0-9]|docs/|.scratch|ADR-00` 的**运行时字符串**行抓出来、去掉行号后逐行 diff ⇒ `.py` 109 行 + `.cpp` 3 行，改动前后**空 diff**（只有行号随注释删除而移动）：

```
$ diff strings_before.nolineno.txt strings_after.nolineno.txt      # 112 行 vs 112 行，行号已去掉
STRING CONTENT DIFF: empty (运行时字符串逐字相同，只有行号变了)
```

#### ③ 顺带核了别处

* `git diff --name-only f954136..master -- tests/` ⇒ **空**（票 18 合并之后没有新的测试文件）。
* `tests/**/*.py` 的非工具注释 = 票 18 留的 17 行 + 本票留的 3 行 = **20 行**（`tokenize` 逐文件清单），其余为 0 ⇒ 交付面就是这 3 个文件。

### 证明 ①（Python：AST + 用例清单）

```
$ python .dsh/t19/proof_t68.py <worktree>
[AST] tests/test_68_export_progress.py: git show 27f5eb1:tests/test_68_export_progress.py vs worktree
[AST] docstring nodes in the new file: 0；去 docstring 后 ast.dump 逐字符相同: 是
[AST] 为「body 原本只有 docstring」补的 pass: 0；行数 464 -> 374

$ python .dsh/t19/proof_all.py <worktree> 27f5eb1        # 票 18 的仪器，全树重跑
[AST] files compared: 116 | identical after stripping docstrings: 116 | differing: 0
[AST] files whose text changed: 1 -> tests/test_68_export_progress.py

$ python .dsh/t18/ids.py <worktree> > ids_baseline.txt   # 改动前
[INFO] 1576 ids
$ python .dsh/t18/ids.py <worktree> > ids_after.txt      # 改动后
[INFO] 1576 ids
$ diff ids_baseline.txt ids_after.txt
$ echo $?
0
```

`diff` 一行输出都没有：两份 1576 行、逐条相同（文件名集合也相同，module 名就在 id 里）。

### 证明 ②（C++：注释过滤后的 diff 为空 + 编译产物）

#### (a) 注释过滤后的 diff —— 零行（票面给的那条式子，原样）

```
$ git diff -U0 tests/*.cpp | grep "^[+-]" | grep -v "^[+-][+-]" | grep -v "^[+-][[:space:]]*//" \
      | grep -v "^[+-][[:space:]]*/\*" | grep -v "^[+-][[:space:]]*\*" | wc -l
0
```

#### (b) ★ 票面写的那条介质**本身不成立**：同一份源码重建，raw sha256 就会变

控制实验（**内容一个字节没改**，只 `touch tests/*.cpp` 再重建）：

```
$ touch tests/test_12_motion_sampler_key_order.cpp tests/test_32_invoke_identity.cpp
$ MMDM_BUILD_DIR=<worktree>/build/portable-build MMDM_PORTABLE_BUILD=ON cmd /c "tools\build.bat"   # [OK]
$ python .dsh/t19/compare_artifacts.py ctl_A ctl_B
artifact                                   raw    raw diff (stamp fields) normalized
motion_edit_invoke_identity_test.exe       differs 0x108+2,0x16b114+2     same
motion_sampler_key_order_test.exe          differs 0x100+2,0x8eb4+2       same
test_12_motion_sampler_key_order.cpp.obj   differs 0x4+2                  same
test_32_invoke_identity.cpp.obj            differs 0x4+2                  same
```

⇒ 同一份源码重建，raw sha256 **必然**变：MSVC 把**构建时间**写进三处 —— ① `.obj` 的 COFF 头 offset 4；② `.exe` 的 PE 头 `e_lfanew+8`；③ `.exe` 的 `IMAGE_DEBUG_DIRECTORY`（数据目录 6，28 字节一条）的 `TimeDateStamp`（本例 `debug[0] ts=1790851781 type=13`，就是 REPRO 记录）。这三处都与源码无关。
**换的介质**：把这三处时间戳字段**归零**后再比（`compare_artifacts.py` 的 normalize；控制实验里 4 个产物逐字节相同 ⇒ 这个介质可复现）。这就是 C++ 这边的"AST 证明"替身。

#### (c) 真改动：注释删了 161 行，产物除时间戳外一个字节没变

```
$ python .dsh/t19/compare_artifacts.py ctl_A after_portable      # 便携构建：改动前 vs 改动后
motion_edit_invoke_identity_test.exe       differs 0x108+2,0x16b114+2     same
motion_sampler_key_order_test.exe          differs 0x100+2,0x8eb4+2       same
test_12_motion_sampler_key_order.cpp.obj   differs 0x4+2                  same
test_32_invoke_identity.cpp.obj            differs 0x4+2                  same
（逐条归一化 sha256：14990b88… / 224f5a2b… / 35228d46… / 7e368c75… 前后相同）

$ python .dsh/t19/compare_artifacts.py before_dev after_dev      # 开发者构建：同样 4/4 normalized same
```

每一条的 raw 差都**只**落在上面那几处时间戳上（`0x4+2`、`0x100+2`、`0x108+2`、`0x8eb4+2`、`0x16b114+2`）。

#### (d) 顺带把**所有**产物数了一遍

两个构建目录里 664 个 `.exe/.obj/.dll`（排除测试现场 `build/test-tmp`）：

```
$ python .dsh/t19/artifact_census.py hash_full_before.txt
before entries 664 | now entries 664
  ... 恰好 8 条差异，就是上面那两个测试目标在**两个构建目录**里的 obj+exe ...
[artifacts] differing entries: 8
```

`mmdm.exe` / `mmdm_gui.exe` / `mmdm_io_selftest.exe` / 所有库与 third_party 是 **raw sha256 逐字节相同**（例：`build/portable-build/mmdm.exe` 前后都是 `eaeb6a9299c73764d80cffabf854769e04a031cb2a33a935ac587c45a9c99db5`）。

### 全量（`MSYS_NO_PATHCONV=1 cmd /c "tools\pack.bat --build-only"` → `MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"`；`MMDM_QT_ROOT=<主检出>/.dsh/qt/6.11.2/msvc2022_64`）

改动前（基线 27f5eb1，日志 `.dsh/t19/fullrun_baseline.log`）：

```
Ran 1576 tests in 1234.322s

FAILED (failures=5)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[FAIL] 1576 个用例，5 个失败/出错
```

改动后第 1 次（日志 `.dsh/t19/fullrun_after.log`）：**同一个数、同一个 5 红**（细节见下"偶发"）：

```
Ran 1576 tests in 1248.246s

FAILED (failures=5)
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[FAIL] 1576 个用例，5 个失败/出错
```

改动后第 2 次（日志 `.dsh/t19/fullrun_after2.log`）：

```
Ran 1576 tests in 1309.058s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1576 个用例全部通过
```

三次都是 **Ran 1576**、skip **0** 条；用例数与票 18 在 master 上验的 1576 一致。

### 偶发（票 15 那条）—— ★ 这次真撞上了，如实写

**现场**（两次全量的 5 红**逐条相同**，都在真资产烘焙那条路上）：

* `test_63_export_baked_vmd.RealAssetsTest` ×3（`test_the_cli_materializes_the_same_motion_bytes_the_gui_handed_over` / `test_the_gui_probe_is_green_and_reports_the_real_asset` / `test_the_real_export_is_byte_identical_to_the_cli_product`）
* `test_68_export_progress.LongRealBakeStaysResponsiveTest` ×2（`test_the_probe_is_green_and_reports_the_real_asset` / `test_the_real_product_is_on_disk_and_matches_what_the_outcome_reported`）

两次日志里那条**唯一带名字**的底层失败逐字相同（`src/bake/bake_operator.cpp:920` 的 `cannot hash`）：

```
[FAIL] cannot hash 'C:\Users\korac\AppData\Local\Temp\mmdm-export-baked-vmd-9e5043008c1ddf09/miku_baked.vmd':
       cannot open 'C:\Users\korac\AppData\Local\Temp\mmdm-export-baked-vmd-9e5043008c1ddf09/miku_baked.vmd' for hashing
```

而 GUI 出口那一层把空的 `problem` 处理成了"内部错误"（`src/gui/app_session.cpp:1773`）⇒ 探针看到的是票 15 的那句无名失败：

```
message=导出烘焙 VMD '...'：烘焙算子 bake 没跑成（execute 判定失败）：算子没有给出点名信息（内部错误）（临时目录已经删掉；**一个字节都没写出去**）
```

**次数与结果**：本次会话跑了 **3 次全量** —— 改动前 1 次红、改动后第 1 次红、改动后第 2 次绿（同一台机器、同一个构建、同一批资产；两次红的 5 条完全相同）。**单独重跑**（`tests/run_all.py --pattern`，改动后、同一个二进制）：

```
$ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_63_export_baked_vmd.py"
Ran 29 tests in 311.292s
OK   [SKIP-CENSUS] 跳过 0 条
$ python tests/run_all.py --mmdm build/mmdm.exe --pattern "test_68_export_progress.py"
Ran 17 tests in 180.926s
OK   [SKIP-CENSUS] 跳过 0 条
```

**我核过、能排除的**：C: 盘 364 GB 空闲（不是磁盘满）；两次跑完 `%TEMP%\mmdm-export-baked-vmd-*` 残留 **0 个**；跑完没有泄漏的 `mmdm_gui.exe`/`mmdm.exe` 进程。
**我**不**下的结论**：不判"环境性"（票 15 明说不接受）。能说的只有：这不是本票引起的 —— 改动前那一次就已经是同一批 5 红、同一条无名消息；而且本票的两条证明（AST / 注释过滤 + 产物）都表明行为一个字节没动。这条仍归票 15。

### 残留（如实报数）

```
$ find tests -name __pycache__ -type d -exec rm -rf {} +
$ grep -rn "票 [0-9]\|docs/\|\.scratch\|ADR-00" tests/ | wc -l
112
$ python .dsh/t19/residue.py .
grep -rn "票 [0-9]\|docs/\|\.scratch\|ADR-00" tests/  =>  112 lines
  py_comment   0
  py_docstring 0
  py_string    109
  cpp_comment  0
  cpp_string   3
  pyc          0
  other        0
```

| 类别 | 改动前 | 改动后 | 说明 |
|---|---|---|---|
| `.py` 注释 | 2 | **0** | 票 18 漏掉的 test_68 里那 2 行（指向票 59/13/05） |
| `.py` docstring | 6 | **0** | 同一文件里提到票号的 6 行 |
| `.py` 运行时字符串 | 109 | **109** | 断言消息 / skip 理由：它们是**行为**（ADR-0019 决定 4），逐字未动 |
| `tests/*.cpp` 注释 | 10 | **0** | 票 18 登记的 10 行 |
| `tests/*.cpp` printf 字符串 | 3 | **3** | 产品输出，逐字未动 |
| 字节码 `__pycache__/*.pyc` | 105 | 54（最后一次跑完时） | 删掉 `__pycache__` 再数就是上面 112 行 |
| **合计（带 pycache）** | **235** | **166** | |
| **合计（删掉 pycache）** | **130** | **112** | 112 = 109 + 3，两行都不是注释 |

`.py` 的注释行总数（`tokenize`）：**297 → 285**（其中非工具指令：32 → 20）；docstring 行：**78 → 0**；`# noqa: E402` 153 + `# noqa: E731` 5 + `# pragma: no cover` 2 + shebang 105 + 17（票 18 的出处留话）+ 3（本票）= 285。

### 逐文件前后行数

| 文件 | 行数 前 → 后 | 注释行 前 → 后 | docstring 行 前 → 后 |
|---|---|---|---|
| `tests/test_68_export_progress.py` | 464 → **374** | 15 → **3** | 78 → **0** |
| `tests/test_12_motion_sampler_key_order.cpp` | 156 → **134** | 26 → **4** | — |
| `tests/test_32_invoke_identity.cpp` | 311 → **271** | 48 → **8** | — |
| 合计 | 931 → **779** | 89 → **15** | 78 → **0** |

（`tests/**/*.py` 全树：51374 → 41381 是票 18 的账；本票之后该树只有 test_68 一个文件再动：464 → 374。）

### 怎么做的（口径与工具）

1. **只删注释与 docstring**：脚本按行处理、逐行保留原 CRLF；`.py` 的 docstring 范围由 `ast` 给出（`.dsh/t19/edit_t68.py`），`.cpp` 只删**整行注释**（`.dsh/t19/edit_cpp.py`，带"这一行的前缀必须匹配预期"的自检，不匹配就拒绝写盘）。**没有改一行代码、一个断言、一个数值、一个用例名**（证明 ①）。
2. **判准只有一条**：读这段用例的人看不看得出来。看得出来 ⇒ 删。所以 test_68 的 ①-⑥ 清单、`.cpp` 的 ①-⑧ 清单与版式横幅全部删掉。
3. **例外只有 §1 那条 + "代码看上去就是错的"那条**：上表 15 条留话（3 + 4 + 8，其中 3 条是未动的行尾标签），每条一句话理由。

### 边界（本票没做、如实登记）

1. **3 条行尾注释未动**：`test_12` 的 `}  // namespace`、`test_32` 的 `}  // namespace` 与 `delete_execute["motion"] = set_output;   // 从**编辑过的**文件出发`。原因是票面给的那条 C++ 证明（注释过滤后的 diff 为空）**只罩得住整行注释** —— 动行尾注释会让 diff 里出现一条以代码开头的 `+/-` 行。它们不含票号 / 历史 / docs 指向。
2. **109 行运行时字符串没动**：要清得先允许改输出字节（ADR-0019 决定 4 明确不管）。
3. **不改 `src/**`、`docs/**`、期望值、阈值、用例名、用例集合、不新增 skip**：全量 skip 0 条、用例 1576 一个不差、`git status` 只有那 3 个 `tests/` 文件。
4. **票 15 那条偶发没有修**（不属本票）：现场、次数、单独重跑都写在上面"偶发"里。

### 12. 收（tech lead 的独立验收）

**合并**：master 上的合并提交（no-ff；基线 27f5eb1；只动 `tests/**` 3 个文件 + 本票面）。

**★ 它把我的证明推翻了，这是本票最有价值的部分**：我在票面里给 C++ 那半写的是"注释过滤后的 diff 为空 **+ 编译产物 sha256 逐字节相同**"。它做了**控制实验**：源码内容**一个字节不改**、只 `touch` 再重建 ⇒ **raw sha256 就变了** —— 因为 MSVC 把构建时间写进 COFF 头（offset 4）、PE 头（`e_lfanew+8`）与 `IMAGE_DEBUG_DIRECTORY` 的 `TimeDateStamp`（debug[0] type=13 REPRO）。

⇒ **我那条判据会在一棵合法重建的树上假红**。这正是本仓那句"一条会随未声明参数翻转的判决不是判决"：我写的介质**本身依赖未声明参数**（构建时间）。
它给的替身我认可：把那三处时间戳归零当**normalize**（控制实验 4/4 逐字节相同），真改动后两个 obj 与两个测试 exe 在**两个构建目录**里同样逐字节相同；再加一条**全量产物账**：两个构建目录 664 个 `.exe/.obj/.dll` 里**恰好只有那 8 条**（2 目标 × 2 目录）变，`mmdm.exe` / `mmdm_gui.exe` / 所有库 raw 逐字节相同（例：portable `mmdm.exe` 前后都是 `eaeb6a92…`）。
★ **这条我会当成本仓以后"纯注释清理"在 C++ 侧的标准**：不许再拿 raw sha256 当介质。

**Python 侧我核过**：AST 证明（去 docstring 后逐字符相同）+ 它把票 18 的仪器**全树重跑** ⇒ 116 个文件比、116 相同、0 不同，全树只有一个文件的文本变了（就是 `test_68`）；用例 id 1576 → 1576，diff 为空。

**残留账我核过**：删掉 `__pycache__` 后 `grep "票 [0-9]|docs/|.scratch|ADR-00" tests/` = **112 行 = 109 行 `.py` 运行时字符串 + 3 行 `tests/*.cpp` printf 字符串**；注释 0、docstring 0。与我派的活一致。

**它的全量读数与我不同，原因是那条偶发**（如实记）：它基线 `FAILED (failures=5)`、改动后第一次同样 5 红、第二次 `OK`；同样的 5 条在我这边（票 12 / 18 的验收）是绿的 ⇒ **它没有引入红，红也不是它引起的**（改动前那一次就已同形）。**但这已经是 master 上的间歇性红，必须修** —— 它带回来一条**带名字的底层失败**：

```text
src/bake/bake_operator.cpp:920  cannot hash '<%TEMP%>\mmdm-export-baked-vmd-9e5043008c1ddf09\miku_baked.vmd': cannot open ... for hashing
src/gui/app_session.cpp:1773   把空的 problem 处理成"算子没有给出点名信息（内部错误）"
```

⇒ 这条归票 15（"无名失败"那一票），**它现在有了形状**：算子**哈希不了自己刚写出来的产物**，而 GUI 又把"没有 problem 文本"渲染成"内部错误"。

**我自己试了"并发导出到同一个目标路径"这条假设 ⇒ 否定**：4 路并发 × 6 轮 = **24 次同目标导出，0 次失败**。所以"两个整跑共用同一个 scratch 目录导致互相删"这条**不成立**（或至少我的复现方式抓不到），别把它写进结论。
下一步的领先假设（写进票 15，不写成结论）：**Windows 上的瞬时占用/共享冲突** —— 那份产物是整个套件里最大的文件（83 MB），"刚写完就被打开来哈希"正好是杀软/索引器会插一脚的窗口；这也解释了"为什么只在整跑里、为什么与机器负载有关"。