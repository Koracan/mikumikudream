# 05: 参数的适用域上升到算子层

**What to build:** 参数声明带一个适用域（哪条路会履行它，缺省 = 两条路都适用），语义与命名直接取自会话那一族今天已有的那三位。"另一条路上给了它 ⇒ 具名拒绝"由框架生成唯一一句，算子自己只剩真正跨参数的组合规则（例如某两个参数一个都没给）。会话声明表那一族的位由翻译器翻进同一格，不再单独存在。

**Blocked by:** 02

**Status:** done

- [x] 参数声明有适用域这一格，缺省是两条路都适用
- [x] 安装期检查：含交互路的算子，它的每条参数都必须**显式**写出适用域（缺省不许被静默解读）
- [x] "这个参数在不走的那条路上给了值"这句拒绝由框架生成，全仓只写一次；四个前端同码同句
- [x] 会话那一族今天由自己实现的那类拒绝文本逐字节不变（或有意改写并按票面说明理由）
- [x] 反证：把一条只在一路有效的参数放到另一路上 ⇒ 那句拒绝出现，且全仓只有一处措辞
- [x] 快速档全绿

## Comments

### 词统一那条偏离：命名直接取自那三位的**语义**，拼写跟随统一词汇

票面写的是"语义与命名直接取自会话那一族今天已有的那三位"。落地时**命名**没有照抄（`kOnTheSessionWay` /
`kOnTheHeadlessWay`），而是按 01 票定的统一词汇写成 `kWayInvoke` / `kWayExecute`（`kAsAPinOnTheSessionWay`
那一位名字里本来就有 way，照旧）。理由只有一条：**一个位两个名字就是第二份会漂的事实** —— 会话表那一列与
算子参数那一格从这一票起是**同一个类型**（`Ways`）、同一份定义（`src/operators/registry.h`），拼写不同就
等于读者要在脑子里做一次映射，而任何一次抄写都可能只改一半。语义与那三位逐条对应，一位没换意思：

| 从前（会话族的枚举） | 现在（叶子库那一处） | 意思 |
| --- | --- | --- |
| `kOnTheSessionWay` = `1u<<0` | `kWayInvoke` = `1u<<1` | 会话那一跑（invoke）会履行它 |
| `kOnTheHeadlessWay` = `1u<<1` | `kWayExecute` = `1u<<0` | 无头那一跑（execute）会履行它 |
| `kAsAPinOnTheSessionWay` = `1u<<2` | `kAsAPinOnTheSessionWay` = `1u<<2` | 只是在会话那条路上是一根**钉子**（蕴含 `kWayInvoke`） |

位的**数值**换了顺序（会话从 0 挪到 1、无头从 1 挪到 0），这是照 lead 给的那三行原样落的；全仓没有一处把这几位
写进磁盘、写进出口或写进任何契约，所以换顺序不影响任何字节（445 份快照逐字节相同就是这条的证据）。

`SessionDeclParamWays` 那个类型退休：表那一列的类型就是 `Ways`，"翻译器"（`session_operator_list.cpp`
的 `make_the_row_operator`）只做一件事 —— 把那一格**原样**搬进 `OperatorParam::ways`，不再有第二套位。

缺省那一个具名哨兵是 `kWaysNotWritten = 0`：它必须与"两条路都适用"（`kWayExecute | kWayInvoke`）分得开。
解读它的**只有安装期**（`src/registration/registration.cpp` 的 `fill_the_parameter_ways`，在合成之后、
收进注册表之前）：

* 算子**没有**交互路 ⇒ 哨兵被填成"这个算子自己那几条路"（只有 execute 的算子，这就是"缺省 = 适用"）；
* 算子**有**交互路 ⇒ 每一条参数都必须显式写了它，否则进问题清单（点名算子与参数）：

```
motion_set_key: the parameter --bone does not say the ways it applies to, and this entry carries the
interactive way (an entry with that way has to name the ways of every parameter: 'not written' is not 'both ways')
```

### 那句拒绝：before / after

**before**（`src/session/session_action_host.cpp` 里 `session_action_refusal()` 按 `param.ways` 走的那个循环；
它用的是这一族自己的名字标签 —— `caller.label`，也就是动作名）：

```
dump_bones: refusing: --motion is a parameter of the headless entry (the one that walks a model file through a
motion); this entry writes the frame this session stands on, with the physics this session has, so it refuses
--motion instead of ignoring it - not one byte was written
```

**after**（`src/operators/registry.cpp` 的 `param_way_problem()`，全仓唯一一处）：

```
operator 'dump_bones': refusing: --motion is a parameter of the headless way (execute) and this call is on the
interactive way (invoke), so it would be taken and silently ignored; nothing was done
```

（票面写的就是这一个整行；`git grep -c "and this call is on" -- src` = **1**（只有 `src/operators/registry.cpp`），
这句的另一半 `is a parameter of ` 在 `src/` 里只有那一处是这句拒绝的一部分。）

**为什么不能逐字节不变**（三条，不是口味）：

1. 旧句把**一个算子的事**写死进了通用措辞："the headless entry (the one that walks a model file through a motion)"
   只对 dump_bones 成立，"this entry writes the frame this session stands on, with the physics this session has"
   也只对那一条会话行成立。它住在会话那一层，框架（算子层）根本读不到它，照抄就是错的副本 —— 而"全仓只写
   一次"要求框架那一份能替**任何**算子的**任何**参数说话。
2. 新句要说清四件事，旧句只说清两件：哪个算子（`operator 'dump_bones'`）、哪个参数（`--motion`）、它属于
   哪条路（`the headless way (execute)`）、**这一次调用在哪条路上**（`the interactive way (invoke)`），以及
   "什么都没做"（`nothing was done`）。旧句没有"这一次调用在哪条路上"这一维（它写死了"this entry"是会话那一
   条路），所以参数一旦反方向（在 execute 那条路上给了一个只在会话路上有效的参数）就没有可说的话。
3. 它现在是**参数表那一档**的拒绝（`InvalidParams`），不是"这个会话动作拒绝了"：理由在参数那一层就成立，
   与哪一条会话动作无关。码不变（2），四个前端读的都是同一句。

旧句的结句是"not one byte was written"，新句是"nothing was done"（与框架其他几句同一个结句）。

### 四个前端同码同句的证据

这一句只有一处实现（gate 里那一次调用），四个前端是同一份 gate 的四个读者：

* **Python 脚本面**（`mmdm.invoke_operator`，窗口里的脚本入口）：

  ```
  FACE motion InvalidParamsError 2 "[FAIL] operator 'dump_bones': refusing: --motion is a parameter of the
  headless way (execute) and this call is on the interactive way (invoke), so it would be taken and silently
  ignored; nothing was done"
  ```

* **控制端口**（`run_operator` 的 invoke 路，同一个进程里另一条已发布的面）：

  ```
  PORT exit_code= 2
  PORT refused= True
  PORT refusal= "operator 'dump_bones': refusing: --motion is a parameter of the headless way (execute) and this
  call is on the interactive way (invoke), so it would be taken and silently ignored; nothing was done"
  ```

  两面逐字相同（脚本面多的是日志那一行的 `[FAIL] ` 标记与那个面自己的名字标签，`test_129` 的
  `test_the_same_refusal_says_the_same_thing_on_the_two_faces` 判的就是这件事）。
* **命令行那一跑**（execute 那条路：这一条**产品里今天到不了**，因为参数反过来放才会响 —— 那一跑没有窗口，
  而所有 execute 那条路自己带的参数都写着 `kWayExecute`），由反证那次读到（原文见下）：同码 2、同句、只多
  `[FAIL] ` 前缀。
* **窗口控制台**：它跑的就是**同一个 `mmdm` 模块对象**（`src/gui/python_ui_module.cpp` 挂的是同一个拒绝类
  对象），所以句子与码与脚本面不可能不同。

这一句的异常类是 `InvalidParamsError`（出口报的那四个拒绝类之一，`exit_code = 2`）：它属于**参数表那一档**
（`validate_params` 之后、`flag_scope_error` 之前，见 `src/operators/registry.cpp` 的 gate 与
`src/operators/registry.h` 里"顺序（不许换）"那四行）。

### 安装期的两条不变量（都做了，而且各自有一条反证）

1. **含交互路的算子，每条参数都必须写清适用域**：哨兵留在那里就进问题清单（见上），03 的器械把它作为
   `PROBLEM ` 行打出来，`test_142` 的 `test_the_problem_list_is_empty` 红。这一条**不是**靠纪律：写成缺省
   不会恰好等于全对，因为缺省是一个与"两条路都适用"不同的字。
2. **路与实现一致 / 交互路必带上下文**：03 那两条一个字没动，仍然绿（`test_142` 19/19）。

清单里的这一格在合成之后解读，所以"一个名字两条路"那一条（两份声明合成一条算子）不会被两次解读。

### 两处按事实定的处置（需要 lead 过一眼）

**(a) 非会话那几条算子的参数写的是它们**自己**的那几条路，不是"只有无头那条"**

`ik_takeover` / `motion_set_key` / `motion_delete_key`（两条路）写着 `kWayExecute | kWayInvoke`，
`motion_restore_record` / `content_digest`（只有交互那条路）写着 `kWayInvoke`（`content_digest` 那四个
参数在它那一条路上全都履行，所以那条没有可搬的句子 —— 它只是把"这一格"写出来）。也就是说这几条算子的
`--model` / `--motion` / `--output` / `--goal` / `--frames` 等等**不是**"只有无头那条有效"，而是"两条路
都在这一条算子自己的参数表里"。理由：

* 它们"这条路不收这个参数"的那几句是**各自的**具名拒绝，句子本身带着信息（`--goal` 那句说目标点其实住在
  IK 骨自己的键上、`--model` 那句说场景与产物从哪儿来），`ik_takeover_probe` 与 `test_32` 把这几句当
  事实判着；
* 那份信息没有别的落地处：搬进参数 help 就会动 `--api-json` 的字节（前六票的硬条件），删掉就是丢信息；
* 反过来，写成"只有无头那条路"会让框架那句通用话**顶掉**这 5+3+3+3 个参数各自的句子 —— 那是本票明文禁止
  的行为变化（"别的拒绝文本一个字都不许动"）。

框架那句只接管"**一个名字两条路**"的那一条：dump_bones 的参数表是两份声明的**并集**，每个参数说自己属于
哪一半，另一个前端拿到它就是"接受并丢掉"——那正是会话那一族原来自己写的那一份（它退休了）。

**(b) 参数的适用域**不问**"这条路上有没有入口"**

一条路上这一版根本没有入口时，回答仍是 `NoExecute` / `NoInvoke`（rc=3），不是这句参数拒绝。否则
`motion_restore_record --bone x --frame 0`（今天靠它证明"3 这个码可达"）会从 3 变成 2，四个码的可达性就
少一格。它仍然在 `validate_params` 之后、`flag_scope_error` 之前，也仍然在上下文的规则之前 —— 只是"这条路
上没有入口"的时候，那张参数表不是这一跑的表。

### 跟着事实改了的判据（判的还是同一件事）

| 判据 | 改了什么 | 判的还是 |
| --- | --- | --- |
| `test_129`（六条开关的拒绝） | 不再按字节钉旧句子：判码 2、判异常类是**出口报的那四个拒绝类之一**（读 `--api-json` 的 `python_module.refusals`，不抄类名单）、判句子点名那个开关并说"什么都没做"（`NOTHING_DONE`） | 一模一样的事：交互那条路上不成立的开关**具名拒绝且什么都没做** |
| `test_129`（新增一条） | `test_the_family_says_one_sentence_whatever_the_switch_is`：六个开关的句子除开关名外逐字相同 | "全仓只有一处措辞"（同一句话替六个参数说话） |
| `test_129`（docstring 那一行） | "每条都点名那个 flag、并复述一个字节都没写" → 上面那两条的说法 | 同一件事的说明 |
| `test_124`（三个常量名 + 参数格解析器） | `kOnTheSessionWay` / `kOnTheHeadlessWay` → `kWayInvoke` / `kWayExecute`；"哪条路会履行它"那几个记号的识别从"以 `kOn`/`kAs` 开头"改成"在那三个符号里" | 一样：从声明表里读出"两条路各收哪些参数"，与出口两向对账 |
| `test_32` | **没改**（它对本票的读数是"行为零变化"：`motion_set_key` 在交互那条路上点 `--output` 仍是实现自己那句 `InvokeStatus::Ok && !ok`，器械自己 44/44 检查通过、模块 26 例绿） | 一样 |

`test_142`（03 的器械与判据）**没改**：它判的是问题清单为空、路与实现一致、交互路必带上下文 —— 这一票
只让它多了一条能红的理由（上面那条反证）。

### 快照（帮助与机读出口逐字节不变）

```
bash .dsh/operator-registration/snapshot.sh build/mmdm.exe .dsh/operator-registration/snap/05
-> 445
diff -r .../snap/base .../snap/05
-> （无输出）
```

445 份基线（`--api-json`、`--help`、`--version`、未知算子、48 条算子的两套帮助与"多给一个参数"的拒绝）
**逐字节相同**。快照里没有"参数放错路"那一族调用，所以这次**有意改写**的那一句不出现在差异里 —— 出现了
就说明动了不该动的。

### 快速档读数

`mise run test -j 14`（全档快速档，不是子集）：

- 读数：`build/test-results/20261017T193412Z-fast-j14.txt`（同名 `.jsonl`）—— 这一趟读的树是**干净的**
  （`dirty=no`，`494165a1`；之后那一次提交只把这份读数与上面两行记进票面，源码与判据逐字节相同）：
  **cases=2832 / passed=2832 / failed=0 / errored=0 / skipped=0 / unknown=0，绿**；
  exe-sha256 = `263c0a100af55a170cf7d6d4f4bc8839fc64fb6723cb863394f9d6a9467cd60e`。
- 2832 = 上一票的 2831 + 本票新加的那一条（六个开关同一句话）。
- 同一份 exe（sha 逐位相同）上另外三趟读数相同：2832/2832 绿（`20261017T193029Z` / `20261017T192657Z` /
  `20261017T191843Z`；那三份树里还差着本票的票面与这行读数，所以 `dirty=yes`）。
  更早的一趟（`20261017T192412Z`）有 1 例 `unknown`（`test_84_api_json_exit` 读回一份 0 字节的
  `--help appearance`，那个模块单跑 30/30 绿、同一份 exe 另四趟都绿）—— 那是读数机自己判"这一跑没判到"，
  不是产品红。
- 相关子集另跑过：`test_129*` 27/27、`test_124*` 8/8、`test_142*` 19/19、`test_32*` 26/26、
  `test_84*` 126 passed / 53 skipped（打包那一族在本机 skip）。

### 反证一：把一条只在一路有效的参数放到另一路上

改 `src/session/session_decls.cpp` 里 dump_bones 的 `--motion` 那一格：`kWayExecute` → `kWayInvoke`
（= 这条参数从"无头那条路"挪到了"会话那条路"），`mise run build` 绿，然后跑命令行那一跑（execute）：

```
$ ./build/mmdm.exe dump_bones --model assets/fixtures/single-joint-pendulum.pmx \
      --motion assets/fixtures/single-joint-pendulum.vmd --output .../counter1.jsonl
[FAIL] operator 'dump_bones': refusing: --motion is a parameter of the interactive way (invoke) and this call is
on the headless way (execute), so it would be taken and silently ignored; nothing was done
rc=2
```

（这句拒绝出现了、码是 2，而且它说的"两条路"随着改动一起反过来了 —— 那句话读的是声明，不是写死的。）

"全仓只有一处措辞"：

```
$ git grep -c "and this call is on" -- src
src/operators/registry.cpp:1
```

**源码已恢复原样**（`git diff src/session/session_decls.cpp` 里那一格回到 `kWayExecute`，`mise run build` 之后
`operators_install_test.exe | grep -c PROBLEM` = 0）。

### 反证二：含交互路的算子漏写一个参数的适用域

把 `motion_set_key` 的 `--bone` 那一格的 `kWayExecute | kWayInvoke` 删掉（哨兵 `kWaysNotWritten` 留在那里），
`mise run build` 绿（类型一样过编译），然后：

```
$ ./build/operators_install_test.exe | grep PROBLEM
PROBLEM motion_set_key: the parameter --bone does not say the ways it applies to, and this entry carries the
interactive way (an entry with that way has to name the ways of every parameter: 'not written' is not 'both ways')

$ mise run test --no-build --pattern 'test_142*'
[FAIL] test_142_operators_install.TheInstallReadingTest.test_the_problem_list_is_empty: ... the install reported
problems: nothing may be installed half-way, so this list has to be empty ...
[FAIL] test_142_operators_install.TheShippedExitNamesTheSameOperatorsTest.test_the_exit_ran: [FAIL] motion_set_key:
the parameter --bone does not say the ways it applies to, ...
[FAIL] test_142_operators_install.TheShippedExitNamesTheSameOperatorsTest.test_the_two_readings_name_the_same_operators: ...
counts: cases=19 passed=16 failed=3 errored=0 skipped=0 unknown=0 => not green
```

（`mmdm.exe` 那一侧同一份清单走 `install_the_operators_or_stop()`：`[FAIL]` 那一行打到 stderr 然后当场中止 ——
装不上就是编程错误，不加退出码。）**源码已恢复原样**，`mise run test --no-build` 重新 2832/2832 绿。

### 没有做的事

- `--api-json` 一格没加（参数的适用域进机读出口是末尾那一票的事）；帮助那两句与出口逐字节相同（快照）。
- 03 的器械没加读数格：含交互路的算子漏写适用域已经在**问题清单**里成为具名红，"零问题"那一条判的就是它。
- 非会话那几条算子的参数适用域要改成"只有无头那条"（让框架那句接管它们各自那句拒绝）是**另一个决定**：
  它会换掉 14 个参数（ik_takeover 5 + motion_set_key 3 + motion_delete_key 3 + motion_restore_record 3）的
  用户可见措辞（信息变少），见上面 (a)。本票不选那一边。

## Comments（第二轮：票 05 收尾）

### 顺序：框架那句排在算子自己那条规则之后

现在的 gate 顺序（一条链，写在一处）：

```
名字 -> 参数表（validate_params）-> 路的规则（① 算子自己的 flag_scope_error，② 框架的参数适用域检查）
     -> 有没有这条入口（NoExecute / NoInvoke）-> 上下文的规则（poll / 缺窗口 / 缺会话 / 缺约束图）
```

为什么 ② 排在 ① 之后：① 那一句**更具体**（它说的是这一条参数在它这儿是什么、场景与产物从哪儿来），
② 只说得清"它属于另一条路"—— 两句都成立时，先说的应当是信息多的那一句。这也是今天可观测的顺序：
会话那一族从前那句"参数属于无头那一跑"来自 poll，排在 flag 适用域之后。

**这一项单独落地、可证明零变化**：同一份文本矩阵（下面那一节）里，34 条用例逐字节相同 —— 只在
`dump_bones` 那条整跑的对照臂上差了一个**产物路径**（矩阵自己给两份读数起了不同的目录名），把它排除
之后是 0 处差异。理由也很直接：这一票之前的声明里，会落到框架那句的只有 dump_bones 的六个开关，而
dump_bones 的 flag 适用域规则在交互那条路上答"没问题"（`src/core/flag_scope.cpp` 的
`if (way != Way::Execute) return {};`），所以两条规则从不同时开口。

### 参数 -> 声明 -> 另一条路上今天拒它的那一句（逐条对上）

"诚实写法"的样子：**每一格都能指到另一条路上某个已经存在的具名拒绝**。

| 算子 | 参数 | 诚实的声明 | 另一条路上今天拒它的那一句（前 60 字） | 在哪 |
| --- | --- | --- | --- | --- |
| `dump_bones` | `motion` `start` `end` `profile` `substeps` `vertices` | 只有无头那条 | 旧话随会话那一份一起删掉 ⇒ 现在由框架说（本票有意改写的那一处） | `session_decls.cpp` |
| `dump_bones` | `model` | 无头 + 会话路上是**钉子** | 不适用（钉子在会话那条路上会被履行：点名了就必须与会话说的一致） | 同上 |
| `dump_bones` | `output` `format` | 两条路 | 不适用（两条路都写；`--format` 的闭集是另一条规则） | 同上 |
| `ik_takeover` | `model` `bindings` `motion` | 只有无头那条 | `ik_takeover: --model is not accepted by the interactive entry: the model,` | `ik_takeover_operator.cpp:166` |
| `ik_takeover` | `frames` | 只有无头那条 | `ik_takeover: --frames is not accepted by the interactive entry: one grab is` | `:181` |
| `ik_takeover` | `goal` | 只有无头那条 | `ik_takeover: --goal is not accepted by the interactive entry, and that is the` | `:174` |
| `ik_takeover` | `chain` | 只有会话那条 | `ik_takeover: --chain belongs to the INTERACTIVE entry (one grabbed IK bone on` | `:296`（execute 那条路上） |
| `ik_takeover` | `frame` | 两条路 | 不适用（两条路都履行） | — |
| `motion_set_key` | `model` `motion` `output` | 只有无头那条 | `motion_set_key: --model is not accepted by the interactive entry: the scene` | `motion_edit_operator.cpp:178` |
| `motion_set_key` | `bone` `frame` `translation` `rotation` | 两条路 | 不适用 | — |
| `motion_delete_key` | `model` `motion` `output` | 只有无头那条 | `motion_delete_key: --model is not accepted by the interactive entry: the scene` | 同上 |
| `motion_delete_key` | `bone` `frame` | 两条路 | 不适用 | — |
| `motion_restore_record` | `bone` `frame` | 只有会话那条 | 不适用（它只有那一条路，且这两格被履行） | — |
| `motion_restore_record` | `model` `motion` `output` | **写不出来** | `motion_restore_record: --model is not accepted by the interactive entry: the` | `motion_edit_operator.cpp:390`（它唯一那条路上） |
| `content_digest` | `scope` `frame` `start_frame` `preview` | 只有会话那条 | 不适用（它只有那一条路，四格都被履行） | — |

两格要说明：

* `motion_restore_record` 的三个文件参数：这一条算子**只有**交互那条路，而它自己在那条路上拒了这三个
  名字 —— "哪条路都不履行它"这一套位说不出来（`0` = 这一格没写，含交互路的算子这么写就进问题清单）。
  所以它们只能写 `kWayInvoke`，由实现自己那句拒（一个字节都不改）。要如实表达"哪条路都不履行"需要
  第四种写法，那是另一件事。
* **今天被静默收下/忽略的参数：一条都没有。** 上表里每一条"另一条路不收"的参数都被那一侧的实现具名
  拒了（`present(params, key) != nullptr` ⇒ 点名拒绝），所以"保持 both"的那个桶是空的 —— 诚实写法就是
  整张表，没有一处要为了保行为而留在 both。

### 文本矩阵（这一轮的核心证据）

做法：把上一颗提交的 `build/mmdm.exe` + `mmdm_gui.exe` 复制到一边当"改之前"，改完之后同一个脚本再跑
一遍，**逐字节比 stdout+stderr+rc**（日志里的耗时数字先抹平成同一格）。执行那条路走命令行；交互那条路走
一台离屏控制端口的 `run_operator`（同一个会话：开模型、开动作、拨到第 3 帧）。34 条用例：

* 执行路 8 条：`ik_takeover --chain`、`ik_takeover --frame`、`motion_restore_record --bone/--frame`、
  `motion_restore_record --model`、`content_digest --scope`、`set_frame --frame`、`dump_bones`（整跑）、
  `dump_bones --substeps`（它自己那条规则）；
* 交互路 26 条：`ik_takeover`（`--model` `--bindings` `--motion` `--frames` `--goal` + 它自己那条路的
  对照臂）、`motion_set_key`（`--model` `--motion` `--output` + 对照臂）、`motion_delete_key`（同样三条）、
  `dump_bones`（六个开关 + `--model` `--format` + 对照臂 + "既放错路又踩 flag 规则"那一条）、
  `motion_set_key --output`（不给值，踩 flag 规则）、`motion_restore_record`、`content_digest`。

缺口（矩阵没能覆盖的）：`ik_takeover` 交互那一条路自己的参数拒绝要一个**带约束图**的会话才走得到，这一台
端口会话没有图（所以那一臂读到的是"缺约束图"那句 —— 缺口的名字就写在这里；它自己那几句由
`ik_takeover_probe` 与 `test_32` 判着）。控制台面与脚本面是同一个 `mmdm` 模块对象，没有单列。

**只挪顺序（这一轮交付的那一半）：34 条里 0 条产品差异**（唯一那条 `dump_bones` 整跑的差异是矩阵自己给
两份读数起了不同的产物目录名，抹掉之后逐字节相同）。

### 为什么这一票没有把"诚实的 ways"收掉：它与"行为零变化"不能同时成立

诚实写法**整张做了一遍**（上表那一列），构建绿、安装期零问题，然后跑同一份矩阵：**13 条差异**。

| 用例 | 改之前 | 改之后 |
| --- | --- | --- |
| `EXECUTE ik_takeover --chain` | **rc=1**，`ik_takeover: --chain belongs to the INTERACTIVE entry …` | rc=2，框架那句 |
| `INVOKE ik_takeover --model` `--bindings` `--motion` `--frames` `--goal` | rc=2，它自己那句（这一臂的会话没有约束图，所以读到的是"缺约束图"那句；有图时读到的是它自己那句 —— `ik_takeover_probe` 判着） | rc=2，框架那句（各自点名） |
| `INVOKE motion_set_key --model` `--motion` `--output` | **rc=1**，`motion_set_key: --model is not accepted by the interactive entry …`（那是 `fail()`：`ok=false` 而 `refused=false`） | rc=2，框架那句 |
| `INVOKE motion_delete_key --model` `--motion` `--output` | 同上（rc=1） | rc=2，框架那句 |

两条硬事实：

1. **框架那句没有地方可以排到"算子自己那一句"后面**：非会话那族的"这条路不收这个参数"住在 `op.invoke`
   的实现里，而 `op.invoke` 是在**整个 gate 跑完之后**才调的。所以只要参数诚实地写成"只有无头那条"，
   gate 里无论放在哪一档都会先开口。要让它后开口，只能把那 12 句搬进各算子的 `flag_scope_error`
   （文本可以逐字搬，但状态会从"跑过了但判定否 / 上下文拒绝"变成 `FlagScopeRefused`，
   `ik_takeover_probe` 与 `test_32` 判着的那一格会跟着变）。
2. 诚实写法还会改**退出码**：`motion_set_key` / `motion_delete_key` 那六条今天是 `fail()`（`ok=false`、
   `refused=false` ⇒ rc=1"跑了但判定否"），框架拒绝是 rc=2。这看起来像修了"拒绝报成 1"那个老毛病，
   但它是一次行为变化，得有票面专门说。

顺带量到的代价（诚实写法那一版）：`test_32` **43/44**，两例红 —— 红的正是
"invoke refuses --output instead of silently ignoring it" 那一条检查（它判的是 `InvokeStatus::Ok && !ok`）；
`test_129` 27/27 仍然绿。

三个选项（按"不自己放宽"停在这里，等 lead 选）：

* **A** 把 12 句搬进各算子的 `flag_scope_error`（文本逐字不变、rc 仍 2）：`motion_set_key` 那六条仍要从
  rc=1 变 rc=2（它们今天根本不是"拒绝"），`ik_takeover_probe` / `test_32` 的状态判据要跟着改。
* **B** 诚实声明 + 接受框架那句顶掉那 12 句（本轮量到的形态）：文本与码的变化见上表，`test_32` 两例红、
  要按事实改那一条判据；信息量变少（`--goal` 那句"目标点住在 IK 骨自己的键上"没了，而它没有别的落地处）。
* **C** 保持现在的声明（`both`），把这 12 个参数的"声明与实际不一致"记成末尾那一票之前的已知缺口。

建议 **A**：它是唯一同时满足"声明是事实"与"用户看得见的措辞不变"的一条，代价只是那 12 处调用的**状态**
从 `Ran(judged no)` / `ContextRefused` 变成 `FlagScopeRefused`；其中 rc 从 1 变 2 的那六条是顺手修了一个
缺陷，但也要在票面写清。

### 反证重跑（新顺序下仍然响）

① 把表里 dump_bones 的 `--motion` 从 `kWayExecute` 改成 `kWayInvoke`（一条只在无头路上有效的参数放到了
会话那条路上），命令行那一跑：

```
$ ./build/mmdm.exe dump_bones --model …single-joint-pendulum.pmx --motion …single-joint-pendulum.vmd \
      --output …/counter1b.jsonl
[FAIL] operator 'dump_bones': refusing: --motion is a parameter of the interactive way (invoke) and this call is
on the headless way (execute), so it would be taken and silently ignored; nothing was done
rc=2      （产物一个都没落：counter1b.jsonl 不存在）
$ git grep -c "and this call is on" -- src
src/operators/registry.cpp:1
```

② 把 `motion_set_key` 的 `--bone` 那一格的适用域删掉（哨兵留着）：`operators_install_test.exe | grep PROBLEM`
打出那一行、`test_142` **16/19**（三例红：问题清单非空那一条 + "随包那个二进制与器械读的是同一份安装"那两条）。

两处都恢复原样：`operators_install_test.exe | grep -c PROBLEM` = 0，工作树干净。

### 读数与快照（这一轮）

- 快照：`snapshot.sh build/mmdm.exe .dsh/operator-registration/snap/05b` → 445；
  `diff -r …/snap/base …/snap/05b` → **无输出**。
- 快速档：`build/test-results/20261017T195226Z-fast-j14.txt` —— 这一趟读的树是**干净的**（`dirty=no`，
  `415ab988`；之后那一次提交只把这份读数记进票面）：**cases=2832 / passed=2832 / failed=0 /
  errored=0 / skipped=0 / unknown=0，绿**；exe-sha256 = `8cf7035eca69201f8235ef3ae2a3dabd2542b5f0c0fc8cc3eaa20aa7e34f3cad`。
- 子集：`test_142*` 19/19、`test_129*` 27/27、`test_124*` 8/8、`test_32*` 26 例绿、`test_84*` 绿。

### 已知缺口：非会话那几族的"声明乐观"（选 C，行为零变化）

**决定：这一票保持现在的声明，不改产品源码。** 缺口记在这里，作为一条可执行的欠账（`08-the-refusal-that-is-reported-as-judged-no.md`）。

#### 逐参数：它本来的那几条路、另一条路上今天拒它的那一句在哪、今天报几

| 算子 | 参数 | 本票声明的 ways | 另一条路上今天拒它的那一句（前 60 字） | 住哪 | 今天这一跑的答案 / rc |
| --- | --- | --- | --- | --- | --- |
| `ik_takeover` | `model` `bindings` `motion` | `kWayExecute \| kWayInvoke`（乐观） | `ik_takeover: --model is not accepted by the interactive entry: the model,` | `ik_takeover_operator.cpp:166`（`fail_quiet`） | `ok=false` + `refused=false` ⇒ **rc=1（判定否）** |
| `ik_takeover` | `frames` | 同上 | `ik_takeover: --frames is not accepted by the interactive entry: one grab is` | `:181`（`fail_quiet`） | 同上 ⇒ **rc=1** |
| `ik_takeover` | `goal` | 同上 | `ik_takeover: --goal is not accepted by the interactive entry, and that is the` | `:174`（`fail_quiet`） | 同上 ⇒ **rc=1** |
| `ik_takeover` | `chain` | 同上 | `ik_takeover: --chain belongs to the INTERACTIVE entry (one grabbed IK bone on` | `:297`（`fail`，execute 那条路上） | `ok=false` + `refused=false` ⇒ **rc=1** |
| `motion_set_key` | `model` `motion` `output` | 同上 | `motion_set_key: --model is not accepted by the interactive entry: the scene` | `motion_edit_operator.cpp:178`（`fail`） | **rc=1** |
| `motion_delete_key` | `model` `motion` `output` | 同上 | `motion_delete_key: --model is not accepted by the interactive entry: the scene` | `motion_edit_operator.cpp:178`（同一个函数，名字来自 kind） | **rc=1** |
| `ik_takeover` | `frame` | 同上 | 不适用（两条路都履行） | — | — |
| `motion_set_key` | `bone` `frame` `translation` `rotation` | 同上 | 不适用 | — | — |
| `motion_delete_key` | `bone` `frame` | 同上 | 不适用 | — | — |
| `motion_restore_record` | `bone` `frame` | `kWayInvoke` | 不适用（它只有那一条路，两格都被履行） | — | — |
| `motion_restore_record` | `model` `motion` `output` | `kWayInvoke`（**词汇说不出来**，见下） | `motion_restore_record: --model is not accepted by the interactive entry: the` | `motion_edit_operator.cpp:390`（它唯一那条路上） | **rc=1** |
| `content_digest` | `scope` `frame` `start_frame` `preview` | `kWayInvoke` | 不适用（它只有那一条路，四格都被履行） | — | — |

（`dump_bones` 那一行不在这张表里：它的六个开关在交互那条路上**已经**是框架那一句、rc=2，那是本票有意
改写的那一处，已交付。）

#### 根因（一句话）

那 12 句住在 `op.invoke` / 无头那一半的**实现里**，而 `op.invoke` 是在**整个 gate 跑完之后**才调的 ——
所以只要参数诚实地写成"只有无头那条"，gate 里无论放在哪一档（哪怕排在 `flag_scope_error` 之后）都会先
开口，算子自己那一句一定被顶掉。（量过：诚实声明的那一版是 13 处差异，`test_32` 43/44。）

#### 三个选项与代价

| 选项 | 文本 | 码 | 备注 |
| --- | --- | --- | --- |
| **A** 把 12 句搬进各算子的 `flag_scope_error` | **逐字不变** | 12 处从 **1 改成 2** | 唯一同时保住"声明是事实"与"文本不变"的一条；但一次重构捎带改退出码 |
| **B** 诚实声明 + 让框架那句顶掉那 12 句 | 换了（信息变少） | 12 处 1 → 2 | `--goal` 那句"目标点住在 IK 骨自己的键上"没有别的落地处 |
| **C** 保持现在的声明（`kWayExecute \| kWayInvoke`） | 不变 | 不变 | 声明乐观：它说"两条路都收"，而另一条路上被拒 —— 这是**已知缺口**，进 `08` |

**为什么选 C**：本票的硬条件是**拒绝文本逐字节不变**，spec 还写着**退出码也不变**。A 能保住文本，但它把
12 处调用的码从 1（跑了但判定否）改成 2（拒绝）—— 那是用户看得见的行为变化，不是"搬家的顺手修正"：一次
重构不许捎带改退出码。要改就单开一票，并把"这 12 处今天的答案自相矛盾（文本说 refusing / nothing was
done，而答案那一格说'判定否'）"当它的理由 —— 那就是 `08`。B 连文本都换掉，更不行。

（我上一轮先把这一族记成"7 处 rc 1→2"，核对后是 **12 处**：`ik_takeover` 交互路上那五条用的是
`fail_quiet()`，同样是 `ok=false` + `refused=false`，也就是同样报 1。`08` 按 12 处写。）

#### 这一套位**说不出来**的那一格

`motion_restore_record` 的 `model` / `motion` / `output`：这条算子**只有**交互那条路，而这三个名字在它那
条路上也被实现按名拒了。`ways` 这一套位表达不了"哪条路都不履行" —— `0` 是"这一格没写"（含交互路的算子
这么写就进问题清单），没有第三个值。所以它们只能写 `kWayInvoke`（= 它唯一那条路），由实现自己那句拒，
而这个"声明说这条路收、那条路自己却拒"的形状与上面那三个选项是同一件事，一起交给 `08`：那一票要么给它
一种写法（比如"这个参数不属于任何一条路"），要么把这几个名字从参数表里去掉。
