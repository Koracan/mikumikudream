# 06: 声明收口——必填四样 + 前置判定两段

**What to build:** 加一条算子只要"写一个声明 + 两个函数"。声明的四样（有哪几条路、改不改编辑数据、答案带不带数据、可见还是内部）从可忘项变成必填项，由无默认构造的小结构守住；前置判定收成一个结构、两个成员（路的规则 / 上下文的规则），由框架按冻结顺序各调一次，取代原来两个被互相覆盖的闭包与"先存旧值再包一层"的写法。

必填四样的取值**逐条照抄现状**：本票不许把任何一条器械算子降成内部，也不许改任何一条算子的"改不改编辑数据/答案带不带数据"。

**Blocked by:** 03（不变量先有观测面，改造才看得见）, 05（适用域先上升到算子层）

**Status:** done

- [x] 声明里那四样没有默认值；48 条算子全部显式给出，取值与今天一致
- [x] 前置判定只有一处：路的规则与上下文的规则各一个成员，框架按"名字 → 参数表 → 路的规则 → 有没有这条入口 → 上下文的规则"调用
- [x] 原来"先存旧值再包一层"的覆盖写法消失；声明处不再需要手工合成前置判定
- [x] 行为零变化：机读出口、帮助、每条拒绝的文本逐字节不变，判定顺序不变
- [x] 反证：把上下文的规则挪到"有没有这条入口"之前 ⇒ 既有的拒绝文本判据必须红
- [x] 快速档全绿

## Comments

### 类型形状：四样进 OperatorDeclaration，Operator 也不再默认构造

```cpp
//   registry.h
struct OperatorDeclaration {                 // **没有默认构造**：四格只有这一个构造函数
    OperatorDeclaration(Ways the_ways, bool the_writes_edit_data, bool the_answer_carries_data,
                        OperatorVisibility the_visibility);
    Ways ways;                               // kWayExecute / kWayInvoke 的按位或，至少一位
    bool writes_edit_data;
    bool answer_carries_data;
    OperatorVisibility visibility;
};

struct WayRuleAnswer {                       // 「路的规则」的答复：这一句落在哪一档 + 那一行理由
    CallStatus status = CallStatus::Ran;     // Ran = 这条路没话说
    std::string why;
};

struct OperatorPreflight {                   // 前置判定：**一个结构、两个成员**
    std::function<WayRuleAnswer(const Params&, Way)> rules_of_the_way;
    std::function<std::string(const Params&, const InteractionContext*)> rules_of_the_context;
};

struct Operator {
    Operator(std::string op_name, OperatorDeclaration the_declaration);   // 名字与四样一起进来

    std::string name;
    std::string summary;
    std::vector<OperatorParam> params;
    OperatorDeclaration declaration;         // 四样
    unsigned context_requirements = 0;       // 要交互上下文的哪几位（--api-json 报的就是它）

    // 声明里那两条规则，属于算子**自己**的那一半（可以没有）
    std::function<std::string(const Params&, Way)> rules_of_the_way;                       // ①
    std::function<std::string(const Params&, const InteractionContext*)> rules_of_the_context;  // ②

    OperatorPreflight preflight;             // 装完之后框架读的那两段（安装期合成，只读）
    std::function<OperatorResult(const Params&)> execute;
    std::function<OperatorResult(const Params&, InteractionContext&)> invoke;
};
```

一处工厂（48 条算子逐条这样写，取值照抄现状）：

```cpp
Operator op{"ik_takeover", {kWayExecute | kWayInvoke, /*writes_edit_data=*/true,
                            /*answer_carries_data=*/false, OperatorVisibility::Visible}};
…
op.context_requirements = kNeedsWindow | kNeedsSession | kNeedsIkConstraintGraph;
```

一个名字两条路那一条（`dump_bones`）的**两半各说各的**：无头那一半写
`{kWayExecute, false, false, Visible}`，会话表那一行写 `{kWayInvoke, false, true, Visible}`；
安装期按名字并成一条（路并起来、两个布尔"有一条说真就是真"、可见性"有内部就是内部"）。
并，而不是要求两半一致：两半**本来**说的就不是同一件事（答案的数据那一半只在会话那条路上）。

**"少写一格编译不过"的证据**（把 `generate_fixtures` 那一格的 `OperatorVisibility::Visible` 删掉，
`mise run build`；源码已恢复）：

```
src/fixtures/fixtures_operator.cpp(598): error C2440: “初始化”: 无法从“initializer list”转换为“mmdm::Operator”
… note: “mmdm::Operator::Operator”: 没有重载函数可以转换所有参数类型
… note: “mmdm::OperatorDeclaration::OperatorDeclaration”: 函数不接受 3 个参数
… note: 尝试匹配参数列表“(const mmdm::Ways, bool, bool)”时
```

也就是说：四样由**类型**守，不由纪律守；`Operator op;` 与 `op.writes_edit_data = true;` 那种"默认构造 + 逐格赋值"
在这棵树里已经写不出来（48 条算子、会话表那一行的翻译器、`test_122` 自己那三条器械都跟着改了）。

### 48 条照抄：机器证据（改前 / 改后逐行相同）

```
./build/operators_install_test.exe > .dsh/operator-registration/readings/06-before.txt   # HEAD 22f51ca0 的 exe
./build/operators_install_test.exe > .dsh/operator-registration/readings/06-after.txt    # 本票之后
diff …/06-before.txt …/06-after.txt
   -> （无输出）
```

106 行 = 9 条 `MODULE` + 49 条 `DECLARATION` + 48 条 `OPERATOR`（`ways= context= visibility=
writes_edit_data= answer_carries_data= params=` 逐格相同），`PROBLEM` 行 **0** 条。器械一行没改：路那一格仍读
**实现函数**（`ways_of(op->execute != nullptr, op->invoke != nullptr)`），读的是安装期对过的那份事实 ——
所以"逐行相同"同时是"四样照抄"与"声明的路与实现函数一致"两件事的证据。

（改了器械就会多/少一行，于是"逐行相同"这条验收就永远成立不了 —— 这也是"对账更严"落在**安装期**与**判据**里、
而不是往读数里加列的原因。）

### 合成点：安装期一处，调用点只问两次

`src/registration/registration.cpp` 的 `compose_the_preflight()`：

```cpp
// 路的规则 = ① 算子自己那一条 -> ② 框架那句"参数属于另一条路"
op.preflight.rules_of_the_way = [own, name, params, the_ways_with_a_function](const Params& given, Way way) {
    WayRuleAnswer answer;
    if (own && !(answer.why = own(given, way)).empty()) { answer.status = CallStatus::FlagScopeRefused; … }
    if ((the_ways_with_a_function & bit_of(way)) == 0) return answer;   // 没有这条入口：那一档不归这条路
    for (spec : params) if (given.count(spec.name)) { … answer.status = CallStatus::InvalidParams; }
};
// 上下文的规则 = ① 框架那三句具名理由 -> ② 算子自己那一条（会话宿主那句 refusal()）
op.preflight.rules_of_the_context = [needs_context(bits, name), own_context](const Params& given, auto* ctx) {
    if (why = the_frameworks(…); !why.empty()) return why;
    return own_context ? own_context(…) : std::string();
};
```

* **合成只发生在安装期**（`install_the_operators()` 那一趟里，`fill_the_parameter_ways` 之后、`Registry::add` 之前）：
  "这条路上有没有入口"这一格只有到这里才成立（两半并起来了、函数在手里），而路的规则要看它。
* 收进注册表之后**只读**：`gate()` 各问一次，没有第三个调用点，也没有"先存旧值再包一层"：
  `session_operator_list.cpp` 那一行现在只写 `context_requirements = requirements_of(row.context);` 与它自己那段
  `rules_of_the_context`（会话宿主那句 `refusal()` 与"没有会话"那一句），`declare_context()` 整个删掉。
* **两格只在有话可说时才填**（空 = 这一档对这条算子没话说）：一个"永远答没问题"的闭包会让"哪些入口答得出这件事"
  读不出来（`test_32` 读的就是这一格空不空：44/44，与改之前同一份集合）。
* `needs_context()` 仍是那三句具名理由的**唯一**实现；`param_way_problem()` 仍是"这个参数属于另一条路"那一句的
  **唯一**实现（`git grep -c "and this call is on" -- src` = 1），现在它由安装期接进框架那一半。

### guard 顺序没动，比以前严在哪

冻结的顺序一个字没换：`名字 → 参数表 → 路的规则（① 算子自己 → ② 框架那句）→ 有没有这条入口 → 上下文的规则
（① 框架那三句 → ② 算子自己）`。变的是**它现在写在声明里**（合成的那一处），不是调用点的纪律。

更严的三处：

1. **"声明的路与实现函数一致"进了安装期的问题清单**，而且查两次：每一份声明各对一次（`beat_schedule` 写
   `kWayExecute` 而只给 `invoke` ⇒ 点名"这一份声明说无头那条路、却带着交互那条路的实现"），合成之后再对一次
   （"合成时丢了一半" ⇒ 点名"并起来的路"与"最后手里的函数"）。以前只有 `test_142` 的**两向对账**看得见丢路，
   而那是装完之后的一份读数，且只覆盖"路"这一格。
2. **含交互路 ⇒ 上下文那几位非零**从一条判据臂升级成**安装期问题**（装不上就当场中止，而不是装进去之后由判据报）。
   加上原有的"含交互路的算子每条参数都写了适用域"，四条不变量现在都在同一份清单里一次说完。
3. **`WayRuleAnswer` 带着"这一句落在哪一档"回来**。这是把两档合成一个成员时唯一不能丢的东西：Python 面照这一档
   挑 `InvalidParamsError` 还是 `FlagScopeError`，编辑缝照它写 `invalid-params` 还是 `flag-scope-refused`
   —— 从措辞里猜就是把这件事交给运气。合成之后两个来源都在，所以这一格必须与那一句话一起回来。

另外：唯一性仍由注册表答（`Registry::add` 保留先注册者并返回假），名字非空与"至少一条路"在合成那一遍里问
（它们要读那几份声明），参数类型那一格由类型看着（`OperatorParam` 七个位置都必须写）。

### 三条反证（都红过；源码已恢复原样）

**① 把上下文的规则挪到"有没有这条入口"之前 ⇒ 既有拒绝文本判据红**

`gate()` 里把 `context == nullptr` 那一判与 `rules_of_the_context` 那一次调用挪到入口那一判之前，
`mise run build` 绿，然后：

```
$ mise run test --no-build --pattern 'test_32*'    counts: cases=26 passed=5  failed=21 => not green
$ mise run test --no-build --pattern 'test_129*'   counts: cases=27 passed=20 failed=6 errored=1 => not green
$ mise run test --no-build --pattern 'test_16*'    counts: cases=32 passed=9  failed=16 errored=7 => not green
$ mise run test --no-build --pattern 'test_84*'    counts: cases=179 passed=124 failed=2 skipped=53 => not green

[FAIL] execute motion_set_key ran and judged ok (status=4, problem='motion_set_key: refusing: this entry needs
       a window to run in and this call carries no interactive context at all (ctx == nullptr), so nothing was done')
[FAIL] operator 'version' has no headless execute()                              （test_84，四个码那一臂）
[FAIL] dump_bones: refusing: this entry needs a window to run in and this call carries no interactive context
       at all (ctx == nullptr), so nothing was done                               （test_129，控制端口的 execute 那一臂）
[FAIL] the drag with $MMDM_GIZMO_FLIP_AXIS=x: this run printed an answer but wrote none of the report it names
       (rc=3)                                                                     （test_16，gizmo_dump 那一族）
```

无头那一跑被"缺窗口"顶掉：`version` 变 rc=3，`dump_bones` 的 `--model` 那条拒绝从 2 变 3。恢复之后四个子集全绿
（26/26、27/27、32/32、179 例绿）。

**② 一条算子的"路"与实现函数写岔（声明 execute 但只给 invoke）⇒ 问题清单非空、`test_142` 红**

把 `beat_schedule`（execute-only）那个 lambda 从 `op.execute` 挪到 `op.invoke`，声明不动：

```
$ ./build/operators_install_test.exe | grep PROBLEM
PROBLEM beat_schedule: this declaration says the headless way (execute) and carries an implementation for the
interactive way (invoke) (one of the two is wrong: which ways an entry has is a declaration, whether it has a
function on one of them is a fact)
PROBLEM beat_schedule: combining the declarations gives the headless way (execute) and the functions it ends up
with cover the interactive way (invoke) (a half was lost on the way into the registry)

$ mise run test --no-build --pattern 'test_142*'
[FAIL] TheInstallReadingTest.test_the_problem_list_is_empty: the install reported problems: nothing may be
       installed half-way, so this list has to be empty …
[FAIL] TheAgreementCanGoRedTest.test_the_control_arm_is_silent
[FAIL] TheModuleTableTest.test_the_declarations_installed_as_the_operators: 47 != 48
[FAIL] TheShippedExitNamesTheSameOperatorsTest.test_the_exit_ran / test_the_two_readings_name_the_same_operators
       （mmdm.exe 那一侧走 install_the_operators_or_stop()：[FAIL] 行打到 stderr 然后当场中止）
```

**③ 一条含交互路的算子把上下文那几位写成 0 ⇒ 问题清单非空**

`motion_restore_record` 的 `op.context_requirements = kNeedsWindow | kNeedsSession;` 改成 `= 0;`：

```
$ ./build/operators_install_test.exe | grep PROBLEM
PROBLEM motion_restore_record: it carries the interactive way and declares no context requirement at all (an
entry on that way has to say whether it needs a window, a session, a constraint graph)

$ mise run test --no-build --pattern 'test_142*'
[FAIL] TheInstallReadingTest.test_the_problem_list_is_empty
[FAIL] TheWaysAreTheFunctionPointersTest.test_an_interactive_way_comes_with_a_context_declaration:
       motion_restore_record: it carries the interactive way and declares no context requirement at all
       (context_requirements = 0)
[FAIL] TheShippedExitNamesTheSameOperatorsTest.test_the_exit_ran / test_the_two_readings_name_the_same_operators
```

三处都恢复原样：`operators_install_test.exe | grep -c PROBLEM` = **0**，器械读数与快照重新逐字节相同。

### 读数与快照

- 快照：`bash .dsh/operator-registration/snapshot.sh build/mmdm.exe .dsh/operator-registration/snap/06` → **445**；
  `diff -r …/snap/base …/snap/06` → **无输出**（`--api-json`、`--help`、`--version`、未知算子、48 条算子两套帮助、
  "多给一个参数"的拒绝，逐字节相同）。
- 器械读数：`readings/06-before.txt` vs `readings/06-after.txt` → **diff 无输出**（106 行、0 条 PROBLEM）。
- 快速档：见下面那一行（`mise run test -j 14`，全档快速档，不是子集）。
- 相关子集另跑过：`test_32*` 26/26、`test_83*` 13/13、`test_122*` 19/19、`test_129*` 27/27、
  `test_142*` 19/19、`test_124*` 8/8、`test_59*` 46/46、`test_84*` 126 passed / 53 skipped（打包那一族在本机 skip）。

- 快速档：`build/test-results/20261017T205013Z-fast-j14.txt`（同名 `.jsonl`）—— 这一趟读的树是**干净的**
  （`dirty=no`，`f6a07ba4`；之后那一次 amend 只把这份读数记进票面，源码与判据逐字节相同）：
  **cases=2832 / passed=2832 / failed=0 / errored=0 / skipped=0 / unknown=0，绿**；
  exe-sha256 = `986e8375bbb595927009d81558c7fd9b13aa83d9eade12823eac2391b27dbfc2`。
- 同一份 exe（sha 逐位相同）上更早那一趟也 2832/2832 绿：`20261017T204251Z-fast-j14.txt`
  （`dirty=yes`：那一趟读的是同一份内容的树，但那时的改动还没提交）。

### 跟着事实改了的判据（判的还是同一件事）

| 判据 | 改了什么 | 判的还是 |
| --- | --- | --- |
| `test_142`（器械 `tests/test_142_operators_install.cpp`） | 那四格改读 `op->declaration.{visibility,writes_edit_data,answer_carries_data}`；**读数一字不改**（还读实现函数报路） | 一样：装完的注册表长什么样、声明与装出来两向对账 |
| `test_32`（器械） | `op->poll` → `op->preflight.rules_of_the_context`（装完之后的那一格），`writes_edit_data` / `visibility` 读进声明里；判词的旧词（"declare a poll"）改成"answer whether the context is enough" | 一样：这三份集合是双向的（白名单 ⊆ 候选 + 候选 ⊆ 白名单） |
| `test_32` / `test_83` / `tests/api_json_support.py` / `test_84_api_json_exit.py` | 跟着判词改名（`"poll"` 那份标记 → `"context_rule"`）；`test_84` 那一条用例仍然把 `--api-json` 的 `requires_context` 集合与器械报的集合对账 | 一样：出口报的"要上下文"与算子自己那几位的集合是同一份 |
| `test_122`（器械 + 判据） | 自己那三条器械按新形状写四样；一句话从"说不就是缺省"改成"没声明那一格就一格都不交出去"（这一格现在**必填**） | 一样：答案的数据那一半由**声明**决定，不由槽里有没有值决定 |
| `test_flag_scope_sinks_into_operators.py` | 读源码的那两句从 `op.flag_scope_error = …` 改成 `op.rules_of_the_way = …` | 一样：这四条算子把本模块那条 flag 规则接进自己的声明，physics_selftest 一条都不接 |

### 没有做的事（额外判断）

1. **欠账票 08 没做**：那 12 个参数的声明仍是乐观值（`kWayExecute | kWayInvoke`），`motion_restore_record` 那三个
   文件参数仍写 `kWayInvoke`。本票只把四样变成必填并照抄现状 —— 改它们的"诚实值"会动 12 处调用的码（1→2），
   那是 08 的射程。
2. **一处界面文本仍写着 poll**：`python_module_entries()` 里 `invoke_operator` 的那句 summary
   （"the operator's own poll is asked first"）在 `--api-json` 的字节里（快照第 14 行就是它），改它就是动前六票
   冻结的那份出口；`tools/api_doc_prose.md` 里同一句话也是随包文本。它们与"机读出口涨号"同一件事，属于票 07。
   本票只改**注释**里的旧说法（`declare_context` / `poll` / `flag_scope_error` / 旧顺序）。
3. `poll_operator()` **留着**：它是"这一次调用会被拒绝吗"的公开问法（`test_32` 问它三句具名理由），
   名字说的是那个问题，不是退休的那一格。
4. 直接经 `add_operator` 注册的器械（`test_122` 那三条）**没有**合成出来的前置判定 —— 安装期是唯一合成点，
   那几条声明里本来也没有自己的规则；这一点写在 `Operator::preflight` 的注释里，免得将来有人以为它该有。
5. `ways` 这一格现在**同时**是"我要的适用域缺省值"的来源（没有交互路的算子，参数缺省填成它自己那几条路）与
   路的那条不变量的左边；`--api-json` 还没有多报它（那是票 07 的事），所以这一票的出口仍是 `mmdm.api/5` 的字节。
