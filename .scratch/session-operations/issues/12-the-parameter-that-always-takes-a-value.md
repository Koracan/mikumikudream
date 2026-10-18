# 12: 「收不收值」这一格不再存在（所有参数都收值）

**What to build:** `OperatorParam` 的 `bool takes_value` 今天恒为 true —— `ParamType::Switch` 之后连开关型参数也收一个值（on / off），于是"这条参数收不收值"这一格再也不是信息。把它从结构体、构造函数、每一条声明行、机读出口与「两半是同一份声明」那条比较里删掉。删掉之后 `--api-json` 的参数对象少一格：**号仍然写 `mmdm.api/7`，涨到 `/8` 归票 11 收尾时一次性涨** —— 这个 feature 在发布前不落地，中途一个号对应两种形状窗口不允许出仓，但允许在 feature 内留着（理由记在最末一节）。

**Blocked by:** 03（它正在改同一张表的参数面与同一族判据）

**Status:** ready-for-agent

- [ ] `struct OperatorParam` 没有 `takes_value`；构造函数少一格；`src/` 下每一条参数声明按新形状写（构建绿）
- [ ] 机读出口的参数对象里没有这一格；`api_json.h` 的形状注释同步（**schema 串仍写 `mmdm.api/7`**，涨号归票 11；钉 schema 的那几条判据保持绿）
- [ ] 帮助文本不再按这一格分叉：每条参数都写 ` <value>`（开关型也收值）。反证：拿一条开关型参数问帮助，那一行必须仍然带 ` <value>`
- [ ] 一条判据钉住「这一格恒真」这件事的**替代事实**：每个参数的类型格非空（"它收什么"由类型答），且出口里没有"只给名字不取值"的参数。反证：把一份假出口里某个参数的 `type` 拿掉、或塞回 `"takes_value": false`，判据必须红并点名
- [ ] 随包三份文本：**内容不变**（渲染器本来就没把这一列渲进文档，见下），把这一条作为读数交出来，不是当成没发生
- [ ] 票 11 的「版本号」一节写清 `/7 → /8` 与合并后的理由（本票不动号，理由见最末一节）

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