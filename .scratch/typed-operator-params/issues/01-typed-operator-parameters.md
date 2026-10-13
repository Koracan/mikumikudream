# 01: 算子的参数与返回值写在类型签名里

**What to build:** 参数表长出类型位；四条前端按类型收或拒（命令行与端口从字符串/JSON 转，Python 面按类型检查），机读出口报它。不合类型的输入是具名拒绝、什么都没做。它紧随"移除会话命令层"之后，因为同一批文件刚落过地。

**Blocked by:** 移除会话命令层的第 09 票（涨号与文档重渲染）。

**Status:** landed（落地：main `4b331786`，一笔）。tech lead 复核（独立于它的自测，在它那棵树上整跑）——
**快档** `passed 2572, failed 0, errored 0, skipped 0, unknown 0`；**全量档** `[RUN] tier=full jobs=8 elapsed=485.6s cases=2972 pass=2972 fail=0 error=0 skip=0 unknown=0`（**0 unknown**）；
`mise run pack` rc=0，我读到包内三份文本是按**窗口那个程序**那份出口重渲染的（`schema **mmdm.api/4**, 44 operators, 2 module block(s)`），三条逐字节 + 双向集合判据全 `[OK]`（PYTHON-API：43 visible operators / 189 parameters / 2 module block(s)；CONTROL-PORT：`protocol **mmdm.control/5**` **未涨** —— 与它「端口收/发字段一个没动、故不涨」那条决定一致）。
**我另外核了它自报里风险最高的那一处** ——「6 处既有判据被重钉」：我读了两处最敏感的 diff（`tests/test_08_h2.py` 的 `rc 1 → 2` 与新 needle `--require-h2 must be a switch`；`tests/test_78_physics_fences.py` 把「形状族（压根不是整数）由参数表拒绝 ⇒ rc=2」与「意思族（是整数但不是那算子收的值）由算子拒绝 ⇒ rc=1」各自的码与点名分开写进 docstring 与逐取值），确认是**同一件事被判在更早一处、码更严**（拒绝 = 什么都没做），**没有一处放宽**。同类另四处（`test_06_bake` 的 needle、`test_05_profile`+`test_75_preroll` 的形状/意思两族拆分、`test_10_whole_motion_fold` 改从 stderr 读、`test_124` 的表解析器学会新末格）也都记了改前/改后。
两个决定我读过并认：① `mmdm.api /3 → /4`（每个参数多一格类型；读旧号的人以为只有「名字/必填/收不收值/说明/闭集」五格）；② `mmdm.control` 停在 `/5`**不涨**（端口收发的字段与 `params` 收的 JSON 种类一格没动，变的只是「哪一个算子的哪一个参数收不下哪段文本」——那是算子自己那份声明的读者，跟着 `mmdm.api` 走）。反证两条都是**真跑真撤**：Python 面改回一律 `str()` ⇒ 4 条红并点名 `'FlagScopeError' != 'InvalidParamsError'`；`motion_set_key.frame` 改 `Text` ⇒ 4 条红并点名 `cli: the refusal does not name 'text'`。
它如实交代的三条边界我认并记下：① 有几个算子的开关拼法比声明**更窄**（`collapse --pmx_ik_fold` 只收 `on`/`off`）⇒ 统一到声明是那些算子自己的票（ADR-0007 有那笔账「别的算子在执行期自己点名的失败仍报 1」）；② 「整数但语义不合法」（越界/非负/落在 profile 允许集合）与闭集 `values` 仍归算子；③ 返回值那一半本票不动（0041 那一票已经落了它的来源：`data_json` + 每条算子自己的 `answer_carries_data` + 会话状态那份）。另：该 feature 的 `spec.md` **在仓库里不存在**（只有 issue），本票只读了票面。

- [x] 每条算子的参数声明里读得到类型（今天只有名字、是否必填、是否收值、一句说明与闭集取值）。
- [x] 四条前端对同一个不合形状的输入给出同一个结论（拒绝，码与判词一致）。
- [x] 机读出口与帮助报得出类型，且仍从一处渲染。
- [x] Python 面不再把值一律字符串化：不合形状的值被具名拒绝，而不是被悄悄转换。

## Comments

（落地：本票一笔。判据是 `tests/test_132_typed_operator_parameters.py`；下面每一处的「改前/改后/读数」
都来自这一票自己的那几次跑。）

### 类型位长什么样（一个例子）

类型位是每个参数声明里的**最后一格**，而且它**没有默认值**：`OperatorParam` 不再是聚合，而是一个带
构造函数的 struct（六个位置都得写），于是"每条声明里都读得到类型"这件事由**编译器**看着。例
（`src/bake/bake_operator.cpp` 的 `bake`）：

```cpp
// 改前
{"substeps", false, true, "physics substeps per frame (default: the profile's own default); needs --physics on"},
// 改后
{"substeps", false, true, "physics substeps per frame (default: the profile's own default); needs --physics on", "", ParamType::Integer},
```

闭集是六个名字，一个名字**一个词**（帮助那张表是按空格读的，带空格的名字在那里读不回来）：
`text` / `integer` / `number` / `switch` / `integers` / `numbers`。名字只有一处（`param_type_name()`）：
机读出口那一格、帮助那一列、包里那两份文本读的都是它，渲染侧一个类型名都不写。

### 判在哪一处、四条前端为什么天然同一句

形状那一问长在 `validate_params()` 里（gate 的次序：find → **validate_params** → `flag_scope_error` →
分路 → poll），也就是**分路之前**、与路径无关：命令行与端口手里是文本、Python 面写出来的也是文本，
四条前端因此走的是**同一句**；窗口里 `invoke_operator` 那条路也一样（类型那一问排在"这条路上有没有
入口"之前）。不合形状时的写法只有一个：`OperatorResult::refuse(why)` ⇒ `ok=false` / `refused=true` /
恰好一行 `log_line(Fail, why)` ⇒ **rc=2（拒绝 = 什么都没做）**。

### 四条前端同一个结论（T132 自己印出来的那一行）

```
[T132] one ill-shaped value (motion_set_key --frame 'abc') at four front ends:
  {'cli': (2, "operator 'motion_set_key': refusing: --frame must be an integer (got 'abc'); nothing was done"),
   'port': (2, "…同一句…"),
   'python-export': (2, "…同一句…"),
   'window-script': (2, "…同一句…")}
```

四条路各是：命令行（`mmdm.exe motion_set_key --bone head --frame abc`）、脚本出口（`-b --python` 里一次
**没接住**的 `execute_operator` ⇒ 读进程码）、窗口与探针（`mmdm_gui.exe python --script` 里一次没接住的
`invoke_operator`）、控制端口（`run_operator` 那一封答案：`refused`/`exit_code`/`refusal`）。码与那一句
都相同（各面自己的 `[FAIL]` 标记剥掉之后逐字相同），而那一句里点名了**参数**与它在声明里写着的那一类值
（判据的期望值取自 `--api-json` 那一格，不是这里抄的一句话）。
同一台窗口里两条路径（端口 execute / 窗口里的 invoke）那两封答案**字面相同** —— 判据里那一条
（`test_the_type_is_asked_before_the_execution_path_is_picked`）就是这条性质的可观察面。
"什么都没做"也判：会话状态那一份文档一格不差、编辑数据的内容摘要一个字节不变（`dirty` 那一格不在读数
里：端口的包装在调用之前就为"改编辑数据"的算子开一个事务，推上去的是那一层，不是这一次拒绝）。

### 帮助与机读出口（一处渲染）

`--api-json` 的每个参数对象多一格 `"type"`（例：`{"name": "frame", …, "values": [], "type": "integer"}`），
`mmdm --help <算子>` 那张表多一列（例：`--frame <value>  required  integer  the frame to scrub to, as a whole number`）。
判据把这两处**逐算子逐参数**两向对账：出口报 196 个参数（44 条算子；`physics_probe` 那条 `bones` 声明了
两次，所以表里 197 行），帮助 196 行都在，类型那一格逐格相同。包内那两份文本也跟着长了这一列 ——
渲染侧（`tools/api_doc.py`）只照抄出口那一格，并在它对账那一处把类型也纳入（`param-drift` 那一句现在
比 (required, takes a value, type)）。

### Python 面（类/码/那一句；正控是"同一份产品"）

收不下的值（`frame=['3']`、`bone=['head']`、`bone={'a': 1}`、`preroll=[0, 'x']`、`preroll=[]`）都抛**既有的**
`InvalidParamsError`（它就是"参数表校验没过"那一族，不新起类名）、`exit_code == 2`、那一句点名参数与
"拿到的是哪一类"（`got a list` / `got a dict`）。反证臂：那一句里不许出现被 `str()` 过的值（`['head']`）。
收得下的原生值照旧写得出来，而且"写对了"由**同一份产品**判：`preroll=[0, 0]`（原生值）、`preroll='0,0'`
（规范写法）、命令行上的 `--preroll 0,0` 三条路跑出的 `physics_probe` 报告 sha256 相同。

### 保留字 None（不参与类型判定）

`None` 是全仓"这一格没点名"的写法（`digest(frame=None)`、`keypose(bone=None)`、`dump_bones(model=None)`
那几处），所以形状那一问收下它、交给算子自己按它的意思处理 —— 那几处自己的具名拒绝一个字没动。
这条不是理论：**bench 的 `edit_excess_over_digest_growth` 那一条命令就是**
`mmdm.invoke_operator('digest', scope='edit_data', frame='None', start_frame='None', preview='None')`
（三个整数字段传的是字符串 `'None'`）—— 少这一条，那一跑当场变红。

### 涨号那两条决定（原文）

写进 `docs/adr/0041`（拥有这两个协议号的那一篇）的 Consequences：

> - **补记（参数的类型位）：`mmdm.api` `/3` → `/4`。** 每个参数的声明多一格**类型**
>   （text / integer / number / switch / integers / numbers），四条前端照它收或拒，帮助与机读出口报的
>   是**同一个名字**。涨号的理由就是这一格：读 `/3` 的人以为一个参数只有名字、必填、收不收值、
>   一句说明与闭集五样，而"这个参数收的是哪一类值"是**承诺的一部分**（同一段文本在四条前端上得到
>   同一个结论，Python 面不再把一个任意对象 `str()` 进参数里）—— 少报一格就是另一种承诺，
>   所以旧号的读法不许被悄悄改写。
> - **补记（参数的类型位）：`mmdm.control` 这一版不涨（停在 `/5`）。** 判据是"请求与答案的**意思**
>   变了没有"，而它一格没变：端口收的字段与答案的字段一个没动，`params` 那几格收的 JSON 种类照旧
>   （字符串 / 数 / 布尔；数组与对象照旧具名拒绝），变的只是"哪一个算子的哪一个参数收不下某一段
>   文本"—— 那是算子自己那份声明的读者，跟着 `mmdm.api` 那一号走；同一个请求在两个号上的字段语义
>   逐格相同。涨与不涨都算决定，所以理由写在这里。

`src/cli/api_json.cpp` 的 `kApiJsonSchema` = `mmdm.api/4`（判据 `tests/test_84_api_json_exit.py` 的
`API_SCHEMA` 同步）；`control_port_protocol()` 与 `tools/portable_common.py` 的 `PORT_PROTOCOL`、
`tests/test_92_control_port.py` 的 `PROTOCOL` **一个字没动**（都是 `mmdm.control/5`）。

### 改了哪些既有判据（逐处改前/改后/为什么）

1. `tests/test_06_bake.py::test_error_paths`（`--physics maybe`）
   改前：needle `--physics expects`（算子里那一条，rc≠0）。改后：needle `--physics must be a switch`。
   为什么：`--physics` 那一格在声明里是 `switch`，一段不是开关的文本现在由**参数表**在分路之前具名
   拒绝（rc=2）。判的还是"写错要点名"，只换了那一句的出处。
2. `tests/test_08_h2.py::test_a_bad_switch_value_is_rejected`（`--require-h2 maybe`）
   改前：`assertEqual(1, rc)` + needle `--require-h2 expects 1 or 0`。改后：`assertEqual(2, rc)` +
   needle `--require-h2 must be a switch`。同上（并且更强：拒绝 = 什么都没做，所以是 2 而不是 1）。
3. `tests/test_05_profile.py` 与 `tests/test_75_preroll.py` 的 `--preroll` 矩阵：一条判据拆成两族
   （形状那一族 —— `20,` / `,` / `a,b` / `1 2,3` —— 由声明拒绝：rc=2 + `integers separated by commas`；
   意思那一族 —— `20` / `1,2,3` / `-1,3` —— 由算子自己拒绝：rc=1 + `--preroll expects <blend_steps>,<hold_steps>`）。
   为什么：段数与符号是那一格**自己**的意思，仍在算子手里；"是不是一串整数"是声明的形状。
4. `tests/test_78_physics_fences.py::test_the_two_switches_refuse_impossible_values_by_name`：给每个取值
   标上它那一族的码（`--sample_every x` 是 2；`--sample_every 0` / `-2`、`--bones 2`、`--frames -1` 仍是 1）。
5. `tests/test_10_whole_motion_fold.py` 两处：`--frame all` 与 `--pmx_ik_fold maybe` 那两句拒绝现在从
   **stderr** 读（rc=2 的那一行走 stderr，这是票 10 定的既有约定），`--pmx_ik_fold` 的 needle 换成
   `--pmx_ik_fold must be a switch`。判的东西没变（写错要点名），读法与出处跟着产品走。
6. `tests/test_124_session_actions_are_operators.py`：那张声明表的源码解析器（`param_cells`）学新的末格
   （`ParamType::…` 必须写，缺了就红）+ `tests/test_84_api_json_exit.py` 的 `API_SCHEMA` → `mmdm.api/4`。
   `tests/run_all_collect.py` 只加了本票自己那一笔窗口预算（2）。

改严的地方没有一处被放宽：上面前五处都是"同一件事被判在更早的一处、码从 1 变 2（拒绝 = 什么都没做）"。

### 现场反证（两条，各自改一处产品源码 → 看着它红 → 改回 → 看着它绿）

① `src/cli/embedded_python.cpp` 的 `python_param_text()` 开头插一段"把值一律 `PyObject_Str` 之后照跑"
（就是这一票要摘掉的那一幕）：`tests/test_132` ⇒ `Ran 15 tests … FAILED (failures=4)`，红的是
`the_refusal_is_not_a_silent_conversion`（`'FlagScopeError' != 'InvalidParamsError'`）、
`every_one_of_them_is_a_named_refusal`（`a value whose kind the declaration does not take has to be
refused as InvalidParamsError … got 'ran'`）、`a_value_whose_kind_the_type_takes_is_written_out_for_it`、
`the_invoke_path_refuses_the_same_value_the_same_way`；"声明/帮助/四条前端"那两族仍然绿（对照臂）。
② 把 `src/eval/motion_edit_operator.cpp` 里 `motion_set_key` 的 `frame` 改成 `ParamType::Text`：
`tests/test_132` ⇒ `FAILED (failures=4)`，红的是那四条前端那两族，点名的第一句是
`cli: the refusal does not name 'text' ("motion_set_key: refusing to run because --translation and
--rotation were both omitted …")` —— 也就是那个值被收下、结论换成了另一件事。两处都已撤回，
撤回后 `tests/test_132` 15 条全绿（`Ran 15 tests … OK`）。

### 跑过的命令与读数

* `mise run build` ⇒ `[OK] …\build\mmdm.exe`。
* `mise run test --tier fast --no-build` ⇒ `[RUN] tier=fast jobs=8 elapsed=222.9s cases=2572 pass=2572
  fail=0 error=0 skip=0 unknown=0`（`build/test-results/20261013T193957Z-fast-j8.txt`）。
* `mise run test --tier self-test --no-build` ⇒ `[RUN] tier=self-test jobs=8 elapsed=87.3s cases=260
  pass=260 fail=0 error=0 skip=0 unknown=0`（`…20261013T194648Z-self-test-j8.txt`）—— 第一次跑它**红了一条**
  （`test_sha256_guard_runs_in_self_test`）：本票那份新判据里用了一句裸的 `hashlib.sha256()`，
  换成 `tools/hashing.py`（全仓唯一那一份实现）之后转绿；这条红本身就是那次自检档在干活。
* `mise run portable-build` ⇒ `[OK] …\build\portable-build\mmdm.exe`。
* `mise run pack` ⇒ rc=0，zip 71 entries / **29222717** bytes，
  sha256=`74ee842fcac80e42ae411fe59296f16c46dc84e7b7a264c9d962265d2be875a9`。
* `mise run test --tier full --no-build` ⇒ `[RUN] tier=full jobs=8 elapsed=482.8s cases=2972 pass=2972
  fail=0 error=0 skip=0 unknown=0`（`…20261013T200010Z-full-j8.txt`，`[STAGE] name=package ran=1 rc=0`）。
  基线 2956 + 本票 16 条 = 2972（新模块 15 条，另加 `test_75` 那条拆出来的 1 条）。
* `MMDM_TEST_LOAD="one bench run alone (this worktree, no other test run, machine awake)" mise run bench --no-build`
  ⇒ `[RUN] items=8 measured=8 void=0 invalid=0 elapsed=92.758s`（`build/bench-results/20261013T200219Z-bench.txt`）。
  实际文件名 `20261013T200219Z-bench.txt`）。**必须跑**：本票改的正是被它驱动的那份声明的文本
  （每个参数多了类型那一格，而 bench 的请求就是照这张表发进去的）—— 实测没变：8 条读数全 measured，
  且 bench 那几条命令里的 `frame='None'` 这类写法正是"保留字 None 不参与类型判定"那一条要保的东西。

### 发现但没做的

* **有几个算子的开关比声明更严**（例：`collapse --pmx_ik_fold` 只收 `on`/`off`，`1`/`true` 会走到它自己那句
  `must be 'on' or 'off'`，rc=1）。这不算两个结论（拒绝都在）但确实有两处判：声明说"这是一个开关"，
  实现在拼法上更窄。把实现统一到声明那一份写法是**那些算子自己的票**（ADR-0007 补记里那笔账：
  "别的算子在执行期自己点名的失败仍报 1"），本票没动。
* **`--frame 3.5` 这一类**：形状判"不是整数"（rc=2），而"整数但语义不合法"（越界、非负、必须落在 profile
  允许集合里）仍在算子里（rc=1）；把这些也搬到声明上要一张逐参数的语义表，那一处是**各自的票**。
* **闭集（`values` 那一格）没有在 gate 里判**：它今天由各自实现按唯一那份符号拒（`--format csv` 在交互那条
  路上具名拒绝之类）。把它也搬进 gate 会顺手改掉一批算子自己的判词，本票不做（类型与闭集是两格，
  判据里那条 `test_the_type_is_a_grid_of_its_own_not_a_copy_of_the_closed_values` 只是钉住两格不互相顶替）。
* **返回值那一半**：本票只动参数（票面四条都在参数上）。答案那一半的"写在签名里"是 0041 那一票落的：
  `OperatorResult::data_json` + 每条算子自己的 `answer_carries_data` 声明 + 会话状态那份"有类型的来源"，
  本票没有第二处可加。

