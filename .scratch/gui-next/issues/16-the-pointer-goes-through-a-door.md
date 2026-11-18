# 16: 指针也走一扇门

**What to build:** 加一条 `window_pointer` 算子，把一次按下/移动/抬起送到**这个窗口自己的**控件树上（坐标是窗口坐标），形状照 `viewport_pointer`。有了它，属性格的箭头、拖动调值、点空白失焦才**能被脚本量到**。

**Why:** 票 15 的读数只到「它们落到的那条路」（`window_focus` 移走键盘 / `properties_field phase='step'`），差两处胶水：QML 那一行按下处理、拖动把像素换档数。没有指针门，「点一下箭头真的加一档」这件事谁也没证明过。`window_key` 已经把「合成输入送进这扇窗」开成了先例，指针是同一类。

**Blocked by:** 15

**Status:** ready-for-agent

## 形状（照 `viewport_pointer`）

- 参数：`at`（`x,y`，窗口坐标，逻辑像素）、`phase`（`press`/`move`/`release`）、`button`（默认左键）。
- 答案：这次送到哪里（`item`：命中的控件名或 `null`）、`x`/`y`（设备像素与逻辑像素都给）、以及这次之后焦点在哪（`focus`，与 `window.focus` 同一套名字）。
- 送到窗口自己：不移动桌面指针、不用 `SendInput`。这条写进 summary。

- [ ] 一条操作链能被脚本走通并留下读数：按下「位置 X」格的左箭头 → 该格的值加一档 → 再按住格内向右拖 N 像素 → 值按 M 档变化。
- [ ] 点面板空白 → 焦点离开格子（`window.focus` 与格的 `text` 都要有读数）。
- [ ] 按下再移动不足一档就松开，算点击、不算拖动（与票 15 的「4 px 一档」一致）。
- [ ] 声明面进 `--api-json`（Visible 还是不 Visible 由你判并写理由：它是脚本驱动界面的正常能力，我倾向 Visible，但它不在这一轮的承诺里，所以要写明）。
- [ ] 不动 `viewport_pointer`、不动属性格里的行为（只加门，不改票 15 的手感）。

## 验收

- 上面三条各自的读数（真窗口、窗口自己的 `screenshot` 可作辅证）。
- build / 快档 / lint 绿；七步 `EXITCODE: 0 (0x0)`。
- 若发现票 15 的胶水其实没接上，报我，别顺手改它的语义。

