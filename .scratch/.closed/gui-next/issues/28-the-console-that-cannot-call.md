# 28: 控制台按回车什么都不发生——方法存在，但 QML 叫不到

**What to build:** 修好控制台，并把这一类缺陷一次扫干净。

**Evidence（用户报的，我定位了）**：

```
[WARN] qt: qrc:/qml/ConsolePanel.qml:66: TypeError: Property 'hand_the_typed_line_over' of object
       mmdm::gui::ConsolePanel(0xf7bbc75ae0) is not a function
```

`ConsolePanel::hand_the_typed_line_over(const QString &)`（`src/gui/console_panel.h:36`）**存在**，但没标 `Q_INVOKABLE`，所以 QML 调不到；回车与「运行」都走它，于是控制台什么都没发生。

我顺手把 QML 里所有 `backend.<对象>.<方法>(…)` 的调用逐条查了一遍，只有这一个不是可调用的——但这说明**没有一道闸**在管这件事。

**Blocked by:** 26

**Status:** done（读数在下面）

## 要做的

- [x] 把那个方法标成 `Q_INVOKABLE`（或按既有风格加一个真正在门上的入口，你判，但要说明理由：`window.h:276` 已经有一个 `console_line_entered` 的 Q_INVOKABLE，别造第三个名字）。
- [x] **加一道闸**，让「QML 调用了一个不存在的/不可调用的方法」在构建或测试里就红，而不是等到用户按回车才在日志里看见。形状你定（例如：一个检查 QML 里所有 `backend.x.y(` 的方法是否都有 `Q_INVOKABLE`/slot 的脚本，接进 `mise run lint` 或 fast 测试）。**这道闸必须能抓住这次这个缺陷**——把修复回退掉跑一次，它要红。
- [x] 控制台真的能用：在输入框里打 `print(1)`（用 `window_key` 或 `window_pointer` 之后的键盘门），回车 → 输出区出现 `1`；点「运行」按钮同样一次。两条读数 + 截图。
- [x] 控制台里跑一行业务脚本（例如 `import mmdm; print(mmdm.invoke_operator('state')['ok'])`）→ 输出 `True`，证明不是只有 `print` 能用。
- [x] `readings/16`–`27` 十二套仍全过（27 若还没落地就跳过）；像素基线不变。

## 不许碰

控制台的输出格式与提示语、时间视图、属性格、面板开合、算子表（`console` 算子本来就有，不新增）。


## 落地记录（分支 `gui-next/28-the-console-that-cannot-call`，从 `integrate` 起，已 rebase 到 `80844fab`（票 27 合进来之后））

### 一、那一行：标 Q_INVOKABLE，并删掉第二个名字

`ConsolePanel::hand_the_typed_line_over` 标成 `Q_INVOKABLE`（`src/gui/console_panel.h:36`）。名字与两处 QML 调用一字未动。

票面提到 `window.h` 上已经有一个 `console_line_entered` 的 Q_INVOKABLE，别造第三个名字——查下来它正是第二个名字，而且没有任何调用者（QML 里没有、C++ 里没有），并且绕过面板自己的两道门（trim 后为空不动、先清输入框再 ++lines_）。于是删掉它，控制台只剩下一个入口：面板自己那一个。删掉的只是同一件事的第二个名字，没有第二份实现留下。

### 二、闸：`scripts/lint/qml_calls.py`，接在 `mise run lint`

`mise run lint` 现在是两段：`source_hygiene.py --all` 之后跑 `qml_calls.py --all`。

它读三样东西，都是各事实的唯一来源：`src/gui/*.h` 的每个类体里的 `Q_INVOKABLE`、`slots`/`signals` 段；`window.h` 的 `Q_PROPERTY`（属性名 → READ → 返回的那个成员，`QObject *` 的两个顺着 getter 的 `return` 找到 `std::unique_ptr<T>`）；`src/gui/qml/*.qml` 里每一处 `backend.<对象>.<方法>(` 与 `backend.<名字>(`。命中就报 path:line 与被调的那个类上的判定理由。QML 注释先抹成空格（被注掉的调用不是调用，行号不动），字符串里的 `//` 不会被当成注释。

三条下限防"扫了个空也算干净"：qml 文件 ≥10、调用 ≥30、backend 的属性 ≥5。

回退修复再恢复，两次 `mise run lint`（原文）：

    # 回退 src/gui/console_panel.h 的 Q_INVOKABLE 之后（exit 1）
    [lint] 2 of 61 backend call(s) under src/gui/qml name something QML cannot call
    src/gui/qml/ConsolePanel.qml:54: not-callable: backend.consolePanel.hand_the_typed_line_over( -- ConsolePanel::hand_the_typed_line_over is neither Q_INVOKABLE nor a slot nor a signal, so QML cannot call it
    src/gui/qml/ConsolePanel.qml:66: not-callable: backend.consolePanel.hand_the_typed_line_over( -- ConsolePanel::hand_the_typed_line_over is neither Q_INVOKABLE nor a slot nor a signal, so QML cannot call it
    [lint] ERROR task failed

    # 恢复之后（exit 0）
    [lint] 61 backend call(s) under src/gui/qml, all of them callable

误伤的控制做了一遍（临时 qml，跑完删掉）：三条注释掉的调用（行注释、块注释、行尾注释）不命中；同一行的 `"http://…"` 不吞掉后面的调用；一个不存在的对象、一个不存在的 backend 方法各命中一条。今天全树的 61 处调用里，红的只有上面那 2 处。

### 三、三条路各走一次（读数）

一条命令重跑（三条路 + 像素辅证，20 条判据）：

    python .scratch/gui-next/readings/28/the_readings.py build/mmdm_gui.exe build/readings/28

一个真窗口（1280×800 逻辑，DPR 2）；控制台坞在 (0,574) 1280×200，输出区在 (4,607) 1272×137。

1. 回车。`window_focus widget=mmdm_console_input` → `focus=mmdm_console_input`；`window_key key='1'` → `accepted=true`，focus 前后都还是输入行；`window_key key='return'` → `bound=true`、`landed=""`（键位表认识 return，但焦点在文本输入里时不进表——是面板自己的 `onAccepted` 接的这一下）。之后 `widgets.console` = `{"output": ">>> 1\n1\n", "lines": 1}`。
2. 点「运行」。先 `key '2' '4' '6'`，再用 `window_pointer` 在坞的底行逐像素 move，找出答案是 `mmdm_console_run` 的那一片（落在 (1263,760)；342 次探测里 130 次命中），press 与 release 都答 `item=mmdm_console_run`。之后 `{"output": ">>> 1\n1\n\n>>> 246\n246\n", "lines": 2}`（两条之间那一个空行是 `append` 自己补的分隔，输出格式没动）。
3. 业务脚本，走 `console` 算子（一条带调用的行，键盘拼不出来——见下）：`import mmdm; print(mmdm.invoke_operator('state')['ok'])` → `ok=true`，输出区末行 `True`；`lines` 仍是 2——算子那条路不是面板自己的门，这一格只数面板的输入。

截图（本地，不入库；用上面那条命令重跑就再生）：`build/readings/28/the_console_is_empty.png`、`the_line_the_keyboard_sent.png`、`the_line_the_button_sent.png`、`the_business_line.png`、`the_console_output_at_2x.png`。

像素辅证（输出区相对空控制台移动的设备像素/行数）：451/40 → 1661/80 → 8854/125，三次各比上一次多。

**关于票面写的 `print(1)`**：`window_key` 的键名表只有字母、数字、`comma`/`period`/`minus`/`space` 与十几个具名键，没有括号，所以键盘那条路打不出 `print(1)`，打的是裸的 `1`（输出区出现的就是 `1`，与票面要的那一格相同）。不为这一条去加键名：那等于为了读数在产品上开口子；带调用的 Python 由第三条路的 `console` 算子证明。

**为什么给 `widgets` 加了一格**：控制台的输出原来没有任何读者（`widgets` 只读 properties / time_view / roster），验收就只能看图片。加了 `console: {output, lines}`（`src/gui/interface_window.cpp` 的 `the_console_cells`）；`widgets` 是不可见算子，`--api-json` 的 Visible 面与 `PYTHON-API.md` 不动。控制台的输出格式与提示语一个字没改。

### 四、绿

- `mise run build` 绿；`mise run test --tier fast` passed 89 / failed 0；`mise run lint` 退出码 0。
- `window.py walk`：七步全 ok，`EXITCODE: 0 (0x0)`。
- `window.py pictures`：`empty 6dbc050f3c6bb9ff… same`、`posed 8cad552d22db0dbc… same`（1232225 B each）。
- 旧读数各跑一遍（跑进 `build/readings/N`，`python .scratch/gui-next/readings/N/the_readings.py build/mmdm_gui.exe build/readings/N`）：16 的 22 条、17 的 20 条、18 的 201 条、19 的 16 条、20 的 11 条、21 的 22 条、22 的 21 条、23 的 25 条、24 的 16 条、25 的 25 条、26 的 8 条、27 的 47 条，各 0 失败、`EXITCODE: 0 (0x0)`。
  21 的数据根要给 `build`（它要用部署在那里的 `python_scripts/`），这是它自己头注释里就写了的跑法。
  这一遍跑在合并后的树上（`integrate` = 票 27 + 本票，`80844fab`），不是只跑在本分支上。

### 五、这一票的改动面

- `src/gui/console_panel.h`：一行（`Q_INVOKABLE`）。
- `src/gui/window.h`、`src/gui/window.cpp`：删掉死掉的 `console_line_entered`。
- `src/gui/interface_window.cpp`：`widgets` 多一格控制台读数（`output`/`lines`）与它的说明文字。
- `scripts/lint/qml_calls.py`（新）与 `mise.toml` 的 lint 任务。
- `.scratch/gui-next/readings/28/the_readings.py`（新，读数脚本）；`.scratch/gui-next/readings/.gitignore`（读数产物不入库）。
