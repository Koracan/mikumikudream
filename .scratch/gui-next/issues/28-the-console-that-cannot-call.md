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

**Status:** ready-for-agent

## 要做的

- [ ] 把那个方法标成 `Q_INVOKABLE`（或按既有风格加一个真正在门上的入口，你判，但要说明理由：`window.h:276` 已经有一个 `console_line_entered` 的 Q_INVOKABLE，别造第三个名字）。
- [ ] **加一道闸**，让「QML 调用了一个不存在的/不可调用的方法」在构建或测试里就红，而不是等到用户按回车才在日志里看见。形状你定（例如：一个检查 QML 里所有 `backend.x.y(` 的方法是否都有 `Q_INVOKABLE`/slot 的脚本，接进 `mise run lint` 或 fast 测试）。**这道闸必须能抓住这次这个缺陷**——把修复回退掉跑一次，它要红。
- [ ] 控制台真的能用：在输入框里打 `print(1)`（用 `window_key` 或 `window_pointer` 之后的键盘门），回车 → 输出区出现 `1`；点「运行」按钮同样一次。两条读数 + 截图。
- [ ] 控制台里跑一行业务脚本（例如 `import mmdm; print(mmdm.invoke_operator('state')['ok'])`）→ 输出 `True`，证明不是只有 `print` 能用。
- [ ] `readings/16`–`27` 十二套仍全过（27 若还没落地就跳过）；像素基线不变。

## 不许碰

控制台的输出格式与提示语、时间视图、属性格、面板开合、算子表（`console` 算子本来就有，不新增）。

