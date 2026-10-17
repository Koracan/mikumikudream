# 19: 「这台窗口说哪种话」要能从窗口里读到；别的起窗口口子也要走同一份写下来的环境

票 18 把 `Port` 那一层写下来了（`WINDOW_ENVIRONMENT` + 唯一实现 `window_environment()`），但它自己诚实点出两条具名边界，这一票收它们：

1. **控制端口报不出「这个窗口说哪种话」**。今天 `MMDM_UI_LANG` 钉没钉住，只能从 `[I18N]` 那行探针（命令行那条路）看到；按需的 `widgets` 读数里没有这一格。于是判据只能判「这几格归谁」（`Port.environment` 那一份），判不了「真起的那扇窗真的说的是 zh」。⇒ 让那扇窗自己报一格（语言码，例如 `zh` / `en`），加进声明（`control_port_declaration.cpp`）与 harness 的字段表，并在 `test_92` 里判它：**钉住之后窗口自报的语言必须就是被钉的那一个**；反证：把钉住那行从副本里删掉 ⇒ 自报的语言跟着调用者变，判据红并点名。
2. **别的起窗口口子照旧继承 `LANG`**：`run_gui` 与 `test_59` / `test_62` / `test_68` 那些探针不走 `Port`，所以调用者的 `LANG` 还会到它们那里（作者量过在 `LANG=en` 下它们都**绿**，但**没有判据判它们**）。⇒ 让这些口子走**同一份写下来的环境**（一处实现，不在每个模块里各写一份），并加一条判据判它们交出去的环境与被判那几格一致。

**Why it matters**：这一族的规矩是「判据的前提要**构造出来**、而且**看得见**」。今天窗口的环境是构造出来的（票 18），但「构造有没有生效」在窗口这一侧看不见；而漏在外面的几个口子意味着同一棵树在不同的 shell 里仍可能给出不同的几何。

**Acceptance**

- 窗口自报的语言码：声明里登记、harness 字段表登记、`test_92` 判它=被钉的那一个；反证两条（删钉 ⇒ 红；把自报那格写死 ⇒ 红，因为它与真环境不符）。
- 其余起窗口口子走同一份环境：贴一份「两个 `LANG` 的 shell、同一套几何」的读数（像票 18 那样逐字给 `[T110]`/相应对照行），并有一条判据判它们。
- 不取时间、不设界；窄 `--pattern`；不碰 `src/**` 之外的判据口径；一笔提交，prefix `load:`。

**Own files：** `tests/control_port_support.py`、`tests/test_92_control_port.py`、`src/control/control_port_declaration.cpp`（只加那一格声明）、`src/gui/shell.cpp`（只把语言码放进按需读数）、`.scratch/a-verdict-must-not-depend-on-load/**`。

**Status:** ready-for-agent