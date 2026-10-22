# 03: 安装期的不变量有观测面也有判据

**What to build:** 安装期要校验的那组不变量有一条可读的观测面：一个最小的 C++ 器械调安装函数、把问题清单逐行打印出来；一条判据读它的 stdout，判"零问题"。这样"装不上"是一条具名红，而不是一次崩溃。

**Blocked by:** 02

**Status:** done

- [x] 器械照"链算子层、打印一份读数、判据读 stdout"的既有形态写，不新造第二套配方
      —— `tests/test_142_operators_install.cpp`，目标 `operators_install_test`，目标定义写在
      `src/registration/CMakeLists.txt`（那是唯一知道组合根的地方），链接行只有一条 `mmdm_registration`。
      形态照 `tests/test_32_invoke_identity.cpp` / `tests/test_122_operator_answer_carries_data.cpp`：
      链算子层、打印一份读数、判据读 stdout。它**不**打 `[ ok ]` / `N/N 检查通过`（那是它们自己也要判的那
      几件事已由判据判）：器械只交代读数，红绿全部留给判据。
- [x] 判据判的是集合与结论：问题清单为空；每条算子的"路"与实现函数一致；含交互路的算子其上下文声明非零
      —— `tests/test_142_operators_install.py`，19 条用例、六组（逐组见 Comments）。"路与实现一致"判的
      是一条**两向对账**：**声明那一侧**（九份清单里每一条自己填了哪几条路）并起来 == **装完之后注册表
      那一侧**（哪几条路真的有实现函数），名字集合也两向相等；另外与 `mmdm.exe --api-json` 的名字集合
      两向相等（两个读数对账，不抄第三份名单）。
- [x] 反证两条：临时塞一条重名算子、临时把某条算子的路与函数写岔，各自必须红
      —— 三条反证的原始输出都在 Comments「反证」那一段（重名一条、路与上下文写岔一条、安装期丢一条路
      一条）。每次跑完都把源码恢复原样：`git status --short` 里只有本票要交付的那几个文件（产品侧零改动），
      恢复后重跑 `mise run test --no-build --pattern 'test_142*'` 是 19/19 绿，`build/mmdm.exe` 的
      sha256 回到 `311da85c…`。
- [x] 判据不判措辞、不判清单的书写顺序、不判安装函数的实现方式
      —— 判据一份源码都不读（只读器械的 stdout 与 `mmdm.exe --api-json` 这两份读数）；行按 `k=v` 键读、
      不按位置读；模块表与注册表都按**名字**配对（不按出场次序配对、不打分排序）；问题清单只判"空不空"，
      一个词都不比，也不判它说得出什么。
- [x] 快速档全绿
      —— `mise run test -j 14`：`cases=2819 passed=2819 failed=0 errored=0 skipped=0 unknown=0 => green`，
      读数 `build/test-results/20261017T175623Z-fast-j14.txt`（比 2800 多出的 19 条正是本票这一份）。

## Comments

### 读数的形状（三行 + 一行问题，每行 `k=v` 序列）

```
PROBLEM <安装函数自己那一句，一行一条>
MODULE name=<模块名> declarations=<本模块清单交了几条声明>
DECLARATION module=<模块名> name=<算子名> ways=<execute,invoke|execute|invoke|none>
OPERATOR name=<算子名> ways=<同上> context=<context_requirements 那个数> visibility=<visible|internal> writes_edit_data=<0|1> answer_carries_data=<0|1> params=<参数条数>
```

为什么是这几行这么写：

* **一类事实一种 tag**：`PROBLEM` / `MODULE` / `DECLARATION` / `OPERATOR` 各有自己的前缀，于是"这一趟少打
  了一整段"（那一类行 0 条）与"某一行少了一格"（那一行缺键）能被分开判——一份短了的读数不会被读成"没有反例"。
* **`k=v` 键读、不按位置读**：判据按 key 取格，加一格、挪一列都不改判据的读法（这类读数最常见的坏法就是
  "把人读的顺序钉成契约"）。
* **`ways` 的顺序固定、`none` 显式打出来**：`none` 是一条会被判到的读数（"这条算子一条路都没有"），不许与
  "这一行根本没打出来"混成同一样东西。
* **声明与注册表分两类行**：一个名字两条路（`dump_bones`）时那两条路是**两份**声明给的，只有两类行分开打，
  判据才能做"并起来 == 装完那一条"这份两向对账——而不是去读源码里的清单（那会把清单的书写顺序钉成契约）。
* **不把人读的东西混进机器读的那一行**：摘要、参数说明一个字都不进读数；这一份只要集合与结论。

### 判据判了什么集合（六组 19 条）

1. `TheInstallReadingTest`：器械跑完了（rc=0）、两份读数都不是空的；**问题清单为空**；器械里没有 `[FAIL]`
   行（它不是一个判据）。
2. `TheReadingsSayWhatTheyLeaveOutTest`：读数先证明自己的形状——每行该有的键都在，`ways` 只认那几个 token，
   `visibility` 只认 `visible` / `internal`，那两个布尔格只认 `0` / `1`。它不判产品的对错。
3. `TheWaysAreTheFunctionPointersTest`：**每条算子至少一条路**（`none` 集合为空）；**声明并起来 == 装完那一条**
   （两向，名字集合也两向）；**含 invoke 的算子其 `context_requirements` 非零**；两份读数都覆盖到 48 条这个数上。
4. `TheModuleTableTest`：模块表正好九行、名字互不相同；声明合计 49 条（表上的数与打印出来的行数一致）；
   49 条声明装成 48 条算子，恰好一个名字由两份声明给（`dump_bones`）。
5. `TheShippedExitNamesTheSameOperatorsTest`：`mmdm.exe --api-json` 跑得起来，它报的名字集合与器械读到的
   注册表两向相等（多一条少一条都点名）。
6. `TheAgreementCanGoRedTest`：控制臂（真读数是绿的）+ 三条造坏的臂（摘掉一份声明 / 给一条算子多算一条路 /
   把一条交互算子的上下文清零），各必须红并点名是哪一个。

三条数（9 / 49 / 48）住在判据顶上，因为它们是**这一票交付的注册表**本身（02 的事实，由器械自己量出来的）：
加一条算子必须连这三行一起看。它们不是从别处抄来的名单——判据里没有一条算子名。

### 反证（三条，原始输出）

**① 临时塞一条重名算子**：`src/eval/operator_list.cpp` 的清单里多来一条 `make_collapse_operator()`。

```
$ ./build/operators_install_test.exe | grep -E "^PROBLEM"
PROBLEM collapse: two declarations under this name both carry the headless way (one name is one entry: the second one would be dropped silently, so it is reported instead)

$ mise run test --no-build --pattern 'test_142*'
[RESULT] passed 11, failed 8, errored 0, skipped 0, unknown 0
[FAIL] …TheInstallReadingTest.test_the_problem_list_is_empty: -  'reported instead)'] : the install reported problems: nothing may be installed half-way, so this list has to be empty (it is what a front end turns into [FAIL] lines and an abort)
[FAIL] …TheModuleTableTest.test_the_declaration_count_is_the_fact_the_install_was_built_from: AssertionError: 50 != 49 : the module table adds up to 50 declarations (the lists are: bake=1, eval=13, export=2, fixtures=1, io=1, operators=3, physics=1, report=1, session=27)
[FAIL] …TheModuleTableTest.test_the_declarations_installed_as_the_operators: AssertionError: 2 != 1 : the names carrying more than one declaration are ['collapse', 'dump_bones']
[FAIL] …TheShippedExitNamesTheSameOperatorsTest.test_the_exit_ran: [FAIL] collapse: two declarations under this name both carry the headless way (one name is one entry: the second one would be dropped silently, so it is reported instead)
[FAIL] …TheWaysAreTheFunctionPointersTest.test_the_installed_ways_are_the_ways_the_declarations_give: -  'it'] : collapse: a declaration names it and the installed registry does not carry it
[FAIL] …TheWaysAreTheFunctionPointersTest.test_the_two_readings_really_cover_the_whole_registry: AssertionError: 47 != 48 : the registry reading covers 47 entries and the registry has 48
counts: cases=19 passed=11 failed=8 errored=0 skipped=0 unknown=0 => not green
```

（`…` 处是模块名，原文是完整的一行；八条里另外两条是那两个控制臂——它们判的正是"真读数该是绿的"。）
注意 `collapse` 在这一趟里**根本没进注册表**（47 条）：安装期把合不起来的那一条整条拒了，而不是留一条半残的。

**② 临时把某条只有 execute 的算子改成带 invoke，却不声明上下文**：`eval` 那份清单里 `collapse` 多一个
`invoke` 函数指针、`declare_context` 一句没写。

```
$ ./build/operators_install_test.exe | grep -E "^(PROBLEM|DECLARATION .*name=collapse|OPERATOR name=collapse)"
DECLARATION module=eval name=collapse ways=execute,invoke
OPERATOR name=collapse ways=execute,invoke context=0 visibility=visible writes_edit_data=0 answer_carries_data=0 params=6

$ mise run test --no-build --pattern 'test_142*'
[RESULT] passed 18, failed 1, errored 0, skipped 0, unknown 0
[FAIL] …TheWaysAreTheFunctionPointersTest.test_an_interactive_way_comes_with_a_context_declaration: -  'at all (context_requirements = 0)'] : collapse: it carries the interactive way and declares no context requirement at all (context_requirements = 0)
counts: cases=19 passed=18 failed=1 errored=0 skipped=0 unknown=0 => not green
```

**③（额外一条）把"路"与实现函数写岔在安装期那一侧**：`src/registration/registration.cpp` 在收进注册表之前
把带交互那一半的算子的 `execute` 丢掉（`if (op.invoke) op.execute = nullptr;`）——这是"合成时少合了一条路"。

```
$ ./build/operators_install_test.exe | grep -E "^(PROBLEM|DECLARATION .*name=(motion_set_key|dump_bones|ik_takeover)|OPERATOR name=(motion_set_key|dump_bones|ik_takeover))"
DECLARATION module=eval name=ik_takeover ways=execute,invoke
DECLARATION module=eval name=motion_set_key ways=execute,invoke
DECLARATION module=eval name=dump_bones ways=execute
DECLARATION module=session name=dump_bones ways=invoke
OPERATOR name=dump_bones ways=invoke context=3 visibility=visible writes_edit_data=0 answer_carries_data=1 params=9
OPERATOR name=ik_takeover ways=invoke context=7 visibility=visible writes_edit_data=1 answer_carries_data=0 params=7
OPERATOR name=motion_set_key ways=invoke context=3 visibility=visible writes_edit_data=1 answer_carries_data=0 params=7

$ python tests/test_142_operators_install.py   # way_problems 那四条（问题清单是空的，所以这条坏法只能从这里看见）
dump_bones: the declarations say it has the ways ['execute', 'invoke'] and the installed entry carries ['invoke']
ik_takeover: the declarations say it has the ways ['execute', 'invoke'] and the installed entry carries ['invoke']
motion_delete_key: the declarations say it has the ways ['execute', 'invoke'] and the installed entry carries ['invoke']
motion_set_key: the declarations say it has the ways ['execute', 'invoke'] and the installed entry carries ['invoke']

$ mise run test --no-build --pattern 'test_142*'
[RESULT] passed 16, failed 3, errored 0, skipped 0, unknown 0
[FAIL] …TheWaysAreTheFunctionPointersTest.test_the_installed_ways_are_the_ways_the_declarations_give: motion_set_key: the declarations say it has the ways ['execute', 'invoke'] and the installed entry carries ['invoke']
[FAIL] …TheAgreementCanGoRedTest.test_the_control_arm_is_silent: -  "and the installed entry carries ['invoke']"]
[FAIL] …TheAgreementCanGoRedTest.test_dropping_one_half_of_a_two_way_name_turns_it_red_and_names_it: AssertionError: 'dump_bones' not found in …
counts: cases=19 passed=16 failed=3 errored=0 skipped=0 unknown=0 => not green
```

第三条证明的是：安装期把一条路丢了的时候**问题清单可以是空的**（合成那一步不重新校验），"路与实现一致"
这一条只能靠声明与注册表两份读数对账才判得到；两条控制臂跟着红是应该的——它们判的正是"真读数该是绿的"。

### 读数路径与用例数

* 器械：`build/operators_install_test.exe`（目标 `operators_install_test`）；判据：`tests/test_142_operators_install.py`。
* `mise run test --pattern 'test_142*'`：`cases=19 passed=19 failed=0 errored=0 skipped=0 unknown=0 => green`，
  读数 `build/test-results/20261017T174455Z-pattern-j8.txt`。
* 全档快速档 `mise run test -j 14`：`cases=2819 passed=2819` 绿，读数
  `build/test-results/20261017T175623Z-fast-j14.txt`、日志 `build/fast-tier-03.log`。
* 逐字节不变：`snapshot.sh build/mmdm.exe …/snap/03`（445 份读数）与 `…/snap/base` `diff -r` **无输出**；
  `build/mmdm.exe` 的 sha256 = `311da85ca044170d5be215f841965a516070f288f6107b10fafbb95bfd48f535`（与本票动手前一致）。
* 构建图与登记：`tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 按 `ninja -t inputs` + `-t deps` 的事实逐行填了
  这一个 exe（14 行，`src/gui` **不**加）；`tests/test_run_all_stale_guard.py` 的目录普查 29/29 绿。

### 额外做的判断（票面没写、但这一票必须做的）

1. **`tests/test_85_link_determinism_flag.py` 的 `EXTRA_LINKED_EXES` 也加了这一行**。票面只说 CMake 与
   `SOURCE_DIR_OWNERS`，但那张表是一条**双向**集合判据（"多出来的每一条都写明理由"）：新 exe 是一条真的
   link.exe 调用，不登记它那条判据就红。这是同一件"进了构建就要登记"的事实，第二处表。
2. **判据只判"路"那一位，不判 `poll`**：一条算子"含交互路"的判据是 `ways` 里有没有 `invoke`（声明说完），
   不拿 `poll` 空不空去推——那正是本 feature 要消灭的那种"用函数指针空不空表达声明"的读法。
3. **问题清单只判空不空**：器械打出来的那几句是安装函数自己的话，判据不比一个词（前六票的措辞冻结由既有
   判据钉着）。
4. **判据里一条算子名都没有**，只有"49 / 48 / 9"这三个 02 的事实；两向对账的两侧都是读数，不是名单。
5. **ADR-0043**：判据不读钟、不睡、两次 `subprocess` 都不带 `timeout`；等的是"子进程结束"这个可判事件。
6. 第一次反证时 `mmdm.exe --api-json` 自己 abort，`test_the_two_readings_name_the_same_operators` 报的是
   `AttributeError`；改成 `assertIsNotNone(payload)` 之后它是**具名红**（"the shipped exit produced no reading
   at all …"+ 出口自己那行 `[FAIL]`），而不是一次崩。

