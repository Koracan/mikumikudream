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
