# 16: 指针也走一扇门

**What to build:** 加一条 `window_pointer` 算子，把一次按下/移动/抬起送到**这个窗口自己的**控件树上（坐标是窗口坐标），形状照 `viewport_pointer`。有了它，属性格的箭头、拖动调值、点空白失焦才**能被脚本量到**。

**Why:** 票 15 的读数只到「它们落到的那条路」（`window_focus` 移走键盘 / `properties_field phase='step'`），差两处胶水：QML 那一行按下处理、拖动把像素换档数。没有指针门，「点一下箭头真的加一档」这件事谁也没证明过。`window_key` 已经把「合成输入送进这扇窗」开成了先例，指针是同一类。

**Blocked by:** 15

**Status:** resolved

## 形状（照 `viewport_pointer`）

- 参数：`at`（`x,y`，窗口坐标，逻辑像素）、`phase`（`press`/`move`/`release`）、`button`（默认左键）。
- 答案：这次送到哪里（`item`：命中的控件名或 `null`）、`x`/`y`（设备像素与逻辑像素都给）、以及这次之后焦点在哪（`focus`，与 `window.focus` 同一套名字）。
- 送到窗口自己：不移动桌面指针、不用 `SendInput`。这条写进 summary。

- [x] 一条操作链能被脚本走通并留下读数：按下「位置 X」格的左箭头 → 该格的值加一档 → 再按住格内向右拖 N 像素 → 值按 M 档变化。（产品里左箭头是 −1 档、右箭头是 +1 档，方向见下文「一」；手感没有改。）
- [x] 点面板空白 → 焦点离开格子（`window.focus` 与格的 `text` 都要有读数）。
- [x] 按下再移动不足一档就松开，算点击、不算拖动（与票 15 的「4 px 一档」一致）。
- [x] 声明面进 `--api-json`（Visible 还是不 Visible 由你判并写理由：它是脚本驱动界面的正常能力，我倾向 Visible，但它不在这一轮的承诺里，所以要写明）。
- [x] 不动 `viewport_pointer`、不动属性格里的行为（只加门，不改票 15 的手感）。

## 验收

- 上面三条各自的读数（真窗口、窗口自己的 `screenshot` 可作辅证）。
- build / 快档 / lint 绿；七步 `EXITCODE: 0 (0x0)`。
- 若发现票 15 的胶水其实没接上，报我，别顺手改它的语义。
## 落地记录（分支 `gui-next/16-the-pointer-goes-through-a-door`，从 `integrate` 起）

### 一、门

`window_pointer`（`src/gui/interface_window.cpp`，跟 `window_key` 注册在同一处）：

- 参数：`at`（`'x,y'`，窗口逻辑像素，必填）、`phase`（press / move / release，必填）、`button`（left / middle / right，默认左键）、`held` / `ctrl` / `shift` / `alt`（与 `viewport_pointer` 同形）。
- 答案：`item`（这次落到的控件名，或 `null`）、`x` / `y`（逻辑像素）、`device_x` / `device_y`（设备像素）、`focus`（与 `window.focus` 同一套名字）。
- 怎么送：造一个 `QMouseEvent`，`sendEvent` 给 `QQuickWindow`，由窗口自己的派发找控件。不移动桌面指针、不走 `SendInput`、不进平台输入队列；summary 里写的就是这一句。
- 落到哪一件：按下答抓住指针的那一件，松开答松开前抓住的那一件，无键的 move（场景不交给谁）答窗口自己的树里逐层找出来的最上面那件（可见、可用、在点上，子件先于父件）。名字取这一件沿 `parentItem` 往上第一个非空 `objectName`，所以文本框里的光标层答的是文本框本身。
- 为了让读数认得出控件，给格子的两枚箭头与拖动层各起了名字（`mmdm_prop_<component>_left` / `_right` / `_number`）：`StepArrow.qml` 加一个 `name` 属性并让根 `objectName` 用它，`PropertiesCell.qml` 三行（两枚箭头传名字、拖动层一个 `objectName`）。没有动任何一条按下、移动、松开的处理。
- 可见性：**Internal**，不是 Visible。它是和 `viewport_pointer`、`window_key` 同一类的门，那两条都不在承诺里；Visible 是带版本的对外承诺，而这条门的目标是窗口的逻辑坐标与 QML 控件名——规格里明说了控件级版式与焦点链不在 1:1 之内。要把它抬进承诺，先得把承诺的范围改掉。

### 二、顺带的一格几何

`widgets.roster` 的每一条加了 `x` / `y`（`mapToScene` 到窗口坐标；`src/gui/interface_support.cpp`，声明同步加了两格）。理由：门要瞄，而花名册原来只有宽高、没有角——一对宽高不是位置。读数脚本据此从面板自己的矩形里扫出格子与箭头，没有一个坐标是从 QML 抄来的。

### 三、三条读数

一条命令重跑：

    python .scratch/gui-next/readings/16/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/16

一个真窗口，content-rich.pmx + append-keys.vmd，骨 #1，第 12 帧；窗口 1280×800，DPR 2。脚本里 22 条判据全过，退出码 0；读数 JSON 是同目录的 `the_readings.json`，三张截图在下面。

面板与格子（`widgets.roster`）：属性码头 960,28 为 320×746，面板体 960,57 为 320×717。

**一、箭头点一下是一档。** 门先只用 move 找箭头（move 不按键，什么都不改），找到后按下再松开。

| 动作 | 门答的 item | 逻辑像素 | 设备像素 | `window.focus` | px 的 value / text |
| --- | --- | --- | --- | --- | --- |
| 起点 | — | — | — | ApplicationWindow | 0 / `0.000000` |
| 按 + 松左箭头 | `mmdm_prop_px_left` | 970,183 | 1940,366 | ApplicationWindow | −0.01 / `-0.010000` |
| 按 + 松右箭头 | `mmdm_prop_px_right` | 1262,183 | 2524,366 | ApplicationWindow | 0 / `0.000000` |

左箭头是 −1 档、右箭头是 +1 档（票 15 的 `cell_stepped(component, ±1)`）。票面写的「按下左箭头 → 值加一档」和产品相反；我没有改格子的手感，把两个方向都读了：一次按下恰好一档，来回一次回到原值。

**二、格内按住向右拖 32 像素 = 8 档。**

| 动作 | item | 逻辑像素 | px 的 value |
| --- | --- | --- | --- |
| press | `mmdm_prop_px_number` | 1120,183 | 0 |
| move（held） | `mmdm_prop_px_number` | 1128 / 1136 / 1144 / 1152,183 | 0.08（`0.080000`） |
| release | `mmdm_prop_px_number` | 1152,183 | 0.08 |

32 px ÷ 4 px 一档 = 8 档，0 → 0.08；松开时焦点仍是 ApplicationWindow，拖动没有把键盘带进格子。

**二 b、按下再移动 2 像素（不足一档）就松开，算点击。** press 1120,183 → move 1122,183 → release：值仍是 0.08（一档也没走），`focus` = `mmdm_prop_px`——点击把键盘交给了格子。

**三、点面板空白，焦点离开格子。**

| 动作 | item | 逻辑像素 | `window.focus` | px 的 value / text |
| --- | --- | --- | --- | --- |
| 起点（键盘在格子里） | — | — | `mmdm_prop_px` | 0.25 / `0.25`（未确认） |
| press + release 空白 | `mmdm_properties_body` | 1120,762 | `SplitView` | 0.25 / `0.250000`（失焦即确认） |

截图：`the_arrow_moved_the_number.png`（点完两枚箭头，0.000000）、`the_drag_moved_the_number.png`（0.080000）、`the_blank_press_left_the_cell.png`（0.250000）。

### 四、门也拒绝

`at='somewhere'`、`phase='hover'`、`button='thumb'` 三条都当面拒绝（`ok=None`），什么都没做；读数 JSON 里各有一条。

### 五、绿

- `mise run build` 绿。
- `python .scratch/gui-next/harness/window.py walk build/mmdm_gui.exe`：七步全 ok，`EXITCODE: 0 (0x0)`。
- `python .scratch/gui-next/harness/window.py --shots build/pictures pictures build/mmdm_gui.exe`：`empty 6dbc050f… same`、`posed 8cad552d… same`。
- `mise run test --tier fast`：passed 89 / failed 0。
- `mise run lint` 绿。
- `--api-json`：115 条（114 + 这条），Visible 仍 62 条；`window_pointer` 的声明完整——7 个参数、6 格 data、`writes` 为空（门自己不写任何值，按下去的手势仍走各自那条门）。


