# 15: 属性格子的边距、失焦，与 Blender 式的调整键

**What to build:** 属性面板的三件事，一处做完：

1. **编辑格没有边距**：格子与格子之间、文字与边框之间贴死，不好看。给格子内外边距，与旧树（或 Fusion 的常规间距）对齐即可，具体数值你量。
2. **点空白处不失焦**：输入格拿到焦点后点面板空白处，焦点仍在格子里。点空白要让它真的失焦（值该确认的按确认规则走，不该确认的按取消规则走——先读 `properties_field` 的六个 phase 再决定）。
3. **缺上下调整键，且要 Blender 的行为**（用户明确说这一条不必照旧实现）：
   - 数值格左右两侧各有一个箭头，点一下增减一档；
   - **按住输入框左右移动鼠标，数值平滑增减**（Blender 的手感）。
   - 已有 `properties_field phase='step'`（`text` = 一次按几档）就是加减那一档的算子，别另造路；拖动把像素位移换成档数，落点仍走这条算子。

**Blocked by:** —

**Status:** resolved

- [x] 三件各自一条读数：边距（截图 + 量出来的像素）、失焦（点空白前后 `widgets` 里那个格的 `enabled`/文本与 `properties_field` 的相位）、调整键（点一次箭头，值按一档变化；从 x 拖到 x+N，值按 M 档变化）。
- [x] 拖动与「格内选中文字」不冲突：给出你的处理（Blender 的做法是未聚焦时拖动调值、点一下才进入打字），并写进票面。
- [x] QML 里零十六进制颜色；不新增算子。

分支 `gui-next/15-the-cell-is-a-number`，从 `integrate` 起，rebase 到 `aa43c2fd`（本票四张截图与读数是在这一份
上重跑的）。读数脚本、读数 JSON 与四张截图都在
`.scratch/gui-next/readings/15/`，一条命令重跑：

    python .scratch/gui-next/readings/15/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/15

## 做法

三件事都在格子上，没有一条新算子：算子表与 `integrate` 的那一份逐条相同（114 条、可见 62 条，
`only in integrate / only in this tree / declared differently` 各 0 条）。

- 边距：`PropertiesCell.qml` 自己带边距（`the_inset: 6`），标签与格子行一起缩进；格子行是
  `[左箭头 12][2][文本框][2][右箭头 12]`，文本框内边距 6 / 6 / 4 / 4；页间距 4 → 8；标签到框 4。
- 失焦：面板的内容站在一个自己的 Item 上，Item 里先是空白层（`MouseArea` 填满，只在按到「格子与标签没占的
  地方」时才拿到按下），一按下就 `panel.forceActiveFocus()`；格子失去 `activeFocus` 就 `editingFinished` →
  `PropertiesPanel::cell_left`。
- 调整键：`StepArrow.qml`（一个字形箭头 + 一次按下）与格子里的拖动层。两者都只调
  `PropertiesPanel::cell_stepped(component, notches)`；面板里只有一处加法（`step_the_cell`，一档多大由
  `the_notch_of` 说），路线仍是各自那条门：姿态格 → `properties_field phase='step'`（`text` = 档数），
  权重与相机 → `edit_morph` / `edit_camera`（这两个数本来就不归 `properties_field` 持有，那条门现在也当面
  拒绝它们的 step）。

## 一、边距：截图 + 量出来的像素

截图是窗口自己的 `screenshot` 算子（2560×1600，窗口 1280×800，DPR 2），量法是对 PNG 逐像素找边框与字的
第一个亮像素；下表一律换算成逻辑像素（设备像素 ÷ 2，括号里是设备像素）。

| 量什么 | 改前 | 改后 |
| --- | --- | --- |
| 面板内边 → 格子标签的字 | 0（贴死） | 5（10） |
| 面板内边 → 格子边框 | 0（贴死） | 19（38） |
| 格子边框 → 数字的第一个字 | 4.5（9） | 6.5（13） |
| 两个格子的框之间（下边框底 → 下一个框顶） | 22（44） | 28（56） |
| 一格到下一格（框顶 → 框顶） | 46（92） | 52（104） |
| 文本框高 | 23.5（47） | 23.5（47，没长高） |

两张图：`before_the_margins.png` 是改动之前的同一扇窗，`the_cell_holds_the_keyboard.png` 是改后。两列量的是
同一样东西——第二格「位置 Y」（两张图里它都没拿到键盘）：x 上的扫描线走那一格中间（改前 y=473、改后 y=489），
y 上的走 x=2300 那一列（改前框在 358..405 与 450..496，改后 466..512）。两格之间那 46 → 56 设备像素的空白，
就是页间距 4 → 8 与格子标签那一行一起挪出来的。

## 二、失焦：六个相位读完之后，点空白是 `blur`

六个相位是 `typing / step / commit / blur / cancel / toggle`：

- `typing` 只持有候选，不写键、不归一化；
- `step` 是加减那一档（本票给箭头与拖动用）；
- `commit` 与 `blur` 在门里是同一个确认（`confirming = phase == "commit" || phase == "blur"`），区别只在
  读数里的名字：一个回车，一个键盘被拿走；
- `cancel` 不持有，直接把候选丢掉；
- `toggle` 是相机页那个开关，与格子无关。

所以「点空白」既不是 `cancel` 也不是 `typing`：键盘离开格子就是确认，与回车同一条规则（界线 d：确认
（enter 或失焦）才归一化）。`cell_left` 于是先报 `blur`；**确认不了才取消**：门拒绝时（四个旋转格全零、
没有骨可选）这个数永远闭不上，留着它等于画面停在一个谁也写不下去的候选上，所以按取消规则把候选丢掉，画面
回到键上，格子跟着刷新回键的数，问题行留着那句拒绝。

读数（一个真窗口，content-rich.pmx + append-keys.vmd，骨 #1，第 12 帧；每一步都是控制端口的一条调用）：

| 读数 | 键盘在格子里 | 键盘离开之后 |
| --- | --- | --- |
| `widgets` 里 px 的 `text` | `5` | `5.000000` |
| `widgets` 里 px 的 `enabled` | `true` | `true` |
| 四个旋转格 | `0.000000 / 0.000000 / 0.000000 / 1.000000` | 同上（确认一次写四格，写的是同一组数） |
| 状态行的 `candidate_poses` | 1 | 1 |
| `properties_field phase='blur'` | — | `phase=blur, value=5, held=true` |

确认不了的那一路（先往 rx 与 rw 各打一个 `0`，再让键盘离开）：

| 读数 | 值 |
| --- | --- |
| 问题行 | `properties_field: refusing: the four rotation cells hold the zero quaternion, which is no rotation at all; nothing was held` |
| 四个旋转格 | 又回到 `0.000000 / 0.000000 / 0.000000 / 1.000000`（离开前 rw 那一格是手打的 `0`） |
| 状态行的 `candidate_poses` | 0（候选被取消，画面回到键上） |

截图：`.scratch/gui-next/readings/15/the_cell_holds_the_keyboard.png`（键盘在格子里，px 是 `5`）、
`after_the_keyboard_left.png`（`5.000000`）、`the_cancelled_blur.png`（问题行 + 四格回到键的数 +
状态行 `candidate_poses=0`）。

## 三、调整键：一档、八档、回来九档

一档多大按格的种类分（`PropertiesPanel::the_notch_of`，一处）：姿态格 0.01（平移与四元数分量）、形态权重
0.01（它的整个范围是 1）、相机 1（整数度、整个单位）。加法只有一处（`step_the_cell`）：值 = 格里的数 +
档数 × 一档。

| 动作 | `properties_field phase='step'` 的 `text` | 读数 |
| --- | --- | --- |
| 起点 | — | `0.000000` |
| 点一次右箭头 | `1` | `0.010000` |
| 从 x 拖到 x+32（4 px 一档 = 8 档） | `8` | `0.090000` |
| 往回拖九档 | `-9` | `0.000000` |

每次的答复都是 `phase=step`，`widgets` 里 px 的 `text` 同步是六位小数那一串，`value` 是同一个数；步进只
持有候选，不写键（写键仍是 keypose）。姿态门的边界也读了一条：`properties_field component='camera_fov'
phase='step'` 被当面拒绝（`'camera_fov' is not one of the seven pose cells, so this call holds no step of it`），
相机那一格还是 `0.000000`——拒绝发生在动格子之前。

## 拖动与「格内选中文字」

未聚焦时格子是一块可以拖的数字：拖动层盖住整个文本框，按下就被它接住，所以拖动期间一个像素也到不了文字层，
不会开始选择；移动不到一档（4 px）的那一次算点击，`onReleased` 才把键盘交给格子（并全选，照票 06 的规矩）。
聚焦时拖动层整块失效（`enabled: !field.activeFocus`），格子就是普通文本框：选择文字、光标、双击选词都是
Qt Quick Controls 的。这就是 Blender 的分工：未聚焦拖动调值，点一下才进入打字；两种手势永不重叠，因为那一层
在聚焦时不存在。

## 这一票没有量到的：指针本身

窗口里没有一条算子能把一次鼠标按下送到某个控件：`viewport_pointer` 只送视口那一件，`window_key` 只送按键。
所以凡是指针本身的动作，读数都取在它落到的那条路上：

- 点空白：空白层按下时做的唯一一件事是把键盘从格子那里拿回来（`panel.forceActiveFocus()`），读数是
  `window_focus` 把键盘移走——窗口自己的那道门，格子走的是同一对回调（`onActiveFocusChanged` /
  `onEditingFinished`）。
- 箭头与拖动：都走 `cell_stepped` → 窗口 `step_a_field` → `properties_field phase='step'`；读数直接打这条
  算子，`text` 就是档数。
- 没量到的胶水只有两处：QML 那一行按下处理，与拖动把像素换成档数的四行（`Math.round(dx / 4)`，逐次只发增量）。

要让指针本身也被量到，需要一件仪器算子（照 `viewport_pointer` 的形状，把一次 QMouseEvent 送到点名的控件）。
票面说「不新增算子」，所以这一票没有加；要加就是另一张票的事。

## 有意为之

1. 一档的大小按格的种类分（姿态 0.01 / 权重 0.01 / 相机 1）：姿态与权重是「单位以内的计数」，相机是整数度与
   整个单位；一个数字对三种格都合适是不存在的。
2. 加法只在一处（`PropertiesPanel::step_the_cell`），门只管路线：姿态格走 `properties_field phase='step'`，
   权重与相机走 `edit_morph` / `edit_camera`。相机与权重从来没有被 `properties_field` 持有过（它只认七个
   姿态格），所以让那条门去写相机会是第二条路。
3. 步进是「持有候选」不是「写键」：与打字同一条界，写键仍是 keypose。
4. 失焦是 `blur` 而不是 `cancel`：界线 d 说确认（enter 或失焦）才归一化；`cancel` 只留给「确认不了」。
5. 确认不了就取消，而不是留半扇候选：拒绝的那一句仍留在问题行上，所以「这个数没落」不是静默。
6. 空白层放在内容 Item 里，不是盖住整块面板的浮层：按到格子上的那一次不该被空白层看见，否则「先失焦再落到
   格子上」就要靠 QML 的传播次序，那条次序不该拿来当语义。
7. 箭头是字形（`\u25C2` / `\u25B8`）不是画出来的三角：与 `PanelFrame` 的关闭键同一个做法（`\u2715`），
   于是 QML 里零十六进制颜色，也不必为一个三角引入新的 QML 模块。
8. `cell_left` 先清掉「哪一格持有键盘」再确认：确认或取消之后的那次发布要把格子刷回键的数，而
   `show_a_number` 会跳过「持有键盘」的那一格。
9. 顺手修掉一处潜伏的缺陷：`properties_field phase='cancel'` 的 `component` 一直是「选中的形态名」，没有
   形态时是空串，那条门于是拒绝；`cancel()` 在本票之前没有调用者，所以从没被看见。现在取消带上它离开的那一格。

## 框架的机械工作（不复刻）

- `RowLayout` / `Layout.preferredHeight` / `implicitHeight` 的尺寸协商：QML 的布局，不是语义。
- `TextField` 的 `leftPadding / rightPadding / topPadding / bottomPadding`：Fusion 的常规间距，量出来的数写
  在第一节。
- `MouseArea` 的 `pressed` / `positionChanged` / `released`：指针的三段，语义只有「一档」与「一次点击」。

## 验收

- `mise run build`：绿。
- `mise run test --tier fast`：`counts: cases=89 passed=89 failed=0 errored=0 skipped=0 unknown=0 => green`。
- `mise run lint`：无命中。
- 七步（`python .scratch/gui-next/harness/window.py walk build/mmdm_gui.exe`）：7/7 ok，`EXITCODE: 0 (0x0)`；
  截图 `.scratch/gui-next/readings/15/walk/window.png`。
- 算子表（`--api-json` 对 `integrate` 那一份 exe 逐条比，两边是同一份源码的两次构建）：两边都是 114 条、
  可见 62 条，`only in integrate / only in this tree / declared differently` 各 0 条；`properties_field` 仍是
  三个参数、十一个数据键、六个相位。

## 边界

改了 `src/gui/properties_panel.{h,cpp}`、`src/gui/interface_properties.cpp`、`src/gui/window.{h,cpp}`、
`src/gui/qml/PropertiesCell.qml`、`src/gui/qml/PropertiesPanel.qml`，新增
`src/gui/qml/StepArrow.qml`。`the_focusable_names()`、`the_key_widgets()`、i18n 目录都没动（箭头没有字，
属性页的判词逐字复用），`assets`、`tests`、`docs` 也没动。
