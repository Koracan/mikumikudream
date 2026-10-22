# 12: 「收不收值」这一格不再存在（所有参数都收值）

**What to build:** `OperatorParam` 的 `bool takes_value` 是一条**逐参数**的布尔，而它今天只在一条参数上是 false（`timeline_dump --no-frame-cache`，240 条里那一条；票面前提曾写成"恒为 true"，实测不是 —— 见 Comments 第 1 条）。开关型参数（`ParamType::Switch`）本来就有值（on / off），"给不给值"那件事因此由**类型**答：开关型光给名字就是 on，别的类型照旧要值。于是这一格再也不是信息，删掉它，把"值可以省"这条规则留在 `ParamType::Switch` 那一格。把它从结构体、构造函数、每一条声明行、机读出口与「两半是同一份声明」那条比较里删掉。删掉之后 `--api-json` 的参数对象少一格：**号仍然写 `mmdm.api/7`，涨到 `/8` 归票 11 收尾时一次性涨** —— 这个 feature 在发布前不落地，中途一个号对应两种形状窗口不允许出仓，但允许在 feature 内留着（理由记在最末一节）。

**Blocked by:** 03（它正在改同一张表的参数面与同一族判据）

**Status:** done

- [x] `struct OperatorParam` 没有 `takes_value`；构造函数少一格；`src/` 下每一条参数声明按新形状写（构建绿）
- [x] 机读出口的参数对象里没有这一格；`api_json.h` 的形状注释同步（**schema 串仍写 `mmdm.api/7`**，涨号归票 11；钉 schema 的那几条判据保持绿）
- [x] 帮助文本不再按这一格分叉：每条参数都写 ` <value>`（开关型也收值）。反证：拿一条开关型参数问帮助，那一行必须仍然带 ` <value>`
- [x] 一条判据钉住「这一格恒真」这件事的**替代事实**：每个参数的类型格非空（"它收什么"由类型答），且出口里没有"只给名字不取值"的参数。反证：把一份假出口里某个参数的 `type` 拿掉、或塞回 `"takes_value": false`，判据必须红并点名
- [x] 随包三份文本：**内容不变**（渲染器本来就没把这一列渲进文档，见下），把这一条作为读数交出来，不是当成没发生
- [x] 票 11 的「版本号」一节写清 `/7 → /8` 与合并后的理由（本票不动号，理由见最末一节）—— **这一项归票 11**：本票一个字都没动 schema 串。**票 11 已收掉**：号涨到 `/8`，合并理由写进 ADR-0041 那条补记与票 11 的 Comments

## Comments

### 为什么是票，不是顺手

- 它把 `--api-json` 的形状改了一格（一个键消失）：按 PHILOSOPHY 必须带版本，而版本号那一节归票 11 收口。
- 声明行面很宽：240 条参数、24 个源文件各少一个位置参数（每一条 `OperatorParam` 的第三格）。
- 与票 03 抢同一片：它正在改 `src/operators/registry.{h,cpp}` 的参数取值口与机读出口那一族判据。

### 版本号：本票不动，票 11 一次性涨（用户当面的决定）

这个 feature 在票 11 之前不发布，所以 `/7` 在一段 feature 内的窗口里对应两种形状是允许的：出仓前会涨到 `/8`。本票因此**不要**改 schema 串、不要改钉 schema 的那几条判据 —— 那些留给票 11 与它合并后的涨号理由。

### 已经量好的事实（接手的人直接用）

- `tools/api_doc.py` 的头注释早就把这一格判成恒真：「这一版两层出口那 197 个参数里 `"takes_value": false` 一个都没有 —— 那一列因此恒为 yes，恒真的东西不是信息」，所以**随包三份文档里根本没有这一列**：这一票改的是机读出口，不是那三份散文的内容。
- `src/` 侧的读者：`src/operators/registry.h`（结构体与构造函数）、`src/registration/registration.cpp`（两半声明逐格相同那条比较）、`src/cli/api_json.cpp` + `api_json.h`（出口那一格与形状注释）、`src/cli/main.cpp`（帮助里 ` <value>` 与 `(flag)` 的两处渲染、`takes_no_value`）。
- `src/gui/entries.h` 的 `bool takes_value` 是**入口参数组**（窗口那条命令行的参数）自己那一格，不是 `OperatorParam`：入口里真的还有"不带值的旗标"，那一格不要动。
- 判据侧会红的地方：`tests/test_84_api_json_exit.py`（出口形状）、`tests/test_132_typed_operator_parameters.py`（参数表那几格）、`tests/test_141_the_command_line_declares_its_answers.py`（帮助那张参数表）、`tests/test_27_invalid_params_exit_code.py`（开关型参数那一条）。

### 做了什么（票面六条逐条）

1. **`takes_value` 那一格整条删掉**：`OperatorParam` 的结构体与构造函数各少一格（位置从六格变五格）；
   `src/` 侧 215 条参数声明按新形状重写（23 个源文件），`src/session/session_operator_list.cpp`
   那条"照抄会话声明"的翻译也少了一格，`src/gui/interface_layer_operators.cpp` 的 screenshot `path` 同样。
2. **机读出口少一格**：`api_json.cpp` 的 `param_object(...)` 去掉了那个形参与那一行，`api_json.h`
   的形状注释同步（**schema 串仍 `mmdm.api/7`**，钉 schema 的判据一个字没动）。
3. **帮助不再按这一格分叉**：`print_param_list` 与 `print_operator_help` 的用法行都写 ` <value>`；
   `parse_params` 那一支 `takes_no_value` 按"值能不能省由类型答"收窄（见下面第 1 条判断）。
4. **两半逐格相同那条比较**：`registration.cpp` 的 `same_params` 少比一格。
5. **判据**：四处会红的地方改到新事实 —— `test_27`（参数行那一格 + 新判据 `value_cell_problems`）、
   `test_84`（出口 vs 帮助那两个方向的对账只剩必填那一格，另加"这一行确实写了 `<value>`"）、
   `test_132`（`declared_params` 只两格；新增 `param_object_problems`：参数对象**只有那六格** + 类型格非空）、
   `test_141`（假出口的参数对象按新形状造；`TheDeclarationCarriesATypeTest` 里三条反证 +
   `TheHelpRendersTheTypeTheExitDeclaresTest` 里"开关型参数那一行照旧写 ` <value>`"）。没有一条断言被删空。
6. **随包三份文本**：读数在下面（逐字节相同）。

### 反证读数（真跑，同一份判定函数喂坏输入）

```
A. control arm over the real exit: (empty)
B. a fake exit whose abc_selftest --expected-file lost its type:
   - abc_selftest --expected-file carries the cells ('help', 'name', 'required', 'values', 'ways')
     (0 extra [], 1 missing ['type']); one parameter object is exactly
     ['help', 'name', 'required', 'type', 'values', 'ways']
   - abc_selftest --expected-file carries no type: nothing then says what value it takes, and this
     version has no 'takes a value' cell to fall back on
C. a fake exit that puts takes_value: false back on abc_selftest --expected-file:
   - abc_selftest --expected-file carries the cells ('help', 'name', 'required', 'takes_value', 'type',
     'values', 'ways') (1 extra ['takes_value'], 0 missing []) ...
D. empty exit: ['the exit reports not one parameter object => this criterion judges nothing']
E. bake's switch parameters (from the exit): ['physics', 'stamp']
   the help renders them as: [('physics', (False, True)), ('stamp', (False, True))]   # (required, <value>)
   rows missing their value cell: []
F. the same page with --physics written as a flag:
   - bake --physics is rendered as a flag: every parameter of this version takes a value
     (a switch's value is on / off)
G. no page at all: ['not one parameter row was read => this criterion judges nothing']
```

三条对应票面第四/三条要的反证：①拿掉 `type` ⇒ 红并点名 `abc_selftest --expected-file`；
②塞回 `takes_value: false` ⇒ 红、点名、并报 "`1 extra ['takes_value']`"；
③bake 那两条**开关型**参数（`physics` / `stamp`，类型从出口读出来，不手抄名录）的帮助行仍写着 ` <value>`。
空集/空表那两臂（D、G）也真跑过，都红。

### 随包三份文本：改前 / 改后逐字节相同

同一个渲染器跑两趟（改前：基线 exe 的 `--api-json`；改后：新 exe 的 `--api-json`），
`cmp` 三份都 identical：

| 包内文本 | 字节 | sha256 |
|---|---|---|
| docs/PYTHON-API.md | 60929 | a7bb08c1894d1a7cd311472c899abb7f21bb20b0e70f9c884df724f74c4d562b |
| docs/SKILL.md | 15542 | 4575cf43dd7e89053639d7acbda3363c589bb2744a687c4db194ff37c8eb0ee1 |
| docs/CONTROL-PORT.md | 32141 | bad95fdaa821be43b358d66faf08f8f093e3c2bd3b1fb40bd0310d9120e48943 |

### 验收计数

- `CMAKE_BUILD_PARALLEL_LEVEL=12 mise run build` → exit 0（`mmdm.exe` / `mmdm_gui.exe` 与四个 C++ 器械都重建）
- 窄跑 `--pattern 'test_27*|test_84*|test_132*|test_141*' -j 12 --no-build` → passed 371 / failed 0 / skipped 53
- 相邻族 `--pattern 'test_15*|test_20*|test_34*|test_87*|test_89*|test_124*|test_127*|test_128*'` → passed 215 / failed 0 / skipped 35
  （`--no-frame-cache` 那些调用点一格都没改，见下面第 1 条判断）
- 收尾 `mise run test --no-build -j 12` → `cases=2907 passed=2907 failed=0 errored=0 skipped=0 unknown=0 => green`
- 自验两条：`build/mmdm.exe --api-json` 与 `build/mmdm_gui.exe --api-json` 里 `takes_value` 各 **0** 次，
  而两份的 `schema` 仍是 `mmdm.api/7`

### 按纪律做的判断（含一处票面前提与事实不符）

1. **"这一格今天恒为 true"只差一条**：`timeline_dump --no-frame-cache` 是**唯一**一条 `takes_value = false`
   的参数（改前出口 239 条参数里恰好 1 条；另有一条在**入口参数组** `src/gui/param_groups.cpp`，那不是算子参数）。
   所以"每条参数都收一个值"落到**命令行解析**上要回答一句：光给名字算不算给了值？本票的选择是
   **开关型的值可以省**（光给名字 = 它的 on 那一段文本，关写 `=off`），而这件事写在
   `ParamType::Switch` 那一格（`core/switch.h` 的规范文本），`parse_params` 按类型问 ——
   于是"`--no-frame-cache` 光给名字"这个既有拼法、入口层与算子层共用同一串 argv 的那条判据
   （`test_89`），以及 `test_15` / `test_20` / `test_34` 里的调用点都不用动（它们本来也不在本票的射程里）。
   代价是一个副作用：交值不收值的"多出来的一句"（`--physics off`）照旧收，而 `--physics` 光给名字从"missing value"
   变成 on —— 后者没有任何判据钉过（grep `missing value for` 全仓只在 `src/cli/main.cpp` 里）。
2. **schema 串没动、票 11 的那一页没写**：`/7 → /8` 归票 11（用户当面的决定），本票一个字都没动那条串。
3. **`src/gui/entries.h` 的 `bool takes_value` 没动**：那是**入口参数组**自己的格子，入口里真的还有不带值的旗标
   （`src/gui/param_groups.cpp` 里 `no-frame-cache` 就是 false）；`entries.cpp` 与 `test_87` / `test_89` / `gui_entries_support.py` 读的是那一份，全绿。
4. **两处读法留着没并**：参数行那几格的读法有两处（`test_27` 的 `help_param_rows` 读两格、`test_132` 的 `help_param_table` 读三格含类型）。
   没并的理由是它们读的**不是同一张表**：入口页那一栏里没有类型列（`entries.cpp` 的渲染是名字/value/required/说明），
   并成一把尺子会让入口页多读出一列不存在的东西。
5. **`tools/api_doc.py` 那句注释改了**（原文写着"这一版两层出口那 197 个参数里 `takes_value: false` 一个都没有" ——
   数与前提都不对了）：那一句是副本，副本过期要改的是副本本身；它不进任何产物字节（三份文本逐字节相同的读数就是证明）。
6. **没顺手修的**：没有发现本票射程内的相邻缺陷。改前那个错误（`session_operator_list.cpp` 漏改导致 C2440）是本票自己的改动，已修。
