# 20: 小的三角形看不清，时间视图那一行没对齐

**What to build:** 两件事。

1. **所有小三角都要换成看得清的箭头**。结构视图展开/收起、属性视图数值格左右两枚调整键，现在都太小、太像"一个点"。用户给的旧版参照：**更大**，用的不是实心小三角，而是**细的 `>` 形箭头**，展开时换成 `∨`（同一个形状转 90°），**收起时是灰色**。
2. **时间视图那一行没纵向居中**：`帧 0 / [0..7191] t = 0.0 s (30 fps)` 与同一行的播放键、帧输入框、三个筛选按钮不在一条水平中线上。

**Evidence**：用户两张截图。现状字源：`StructurePanel.qml:229` 用 `\u25BE`/`\u25B8`；`StepArrow.qml:21` 用 `\u25C2`/`\u25B8`，`font.pixelSize: 11`，外层 12×20。

**Blocked by:** 19

**Status:** ready-for-agent

## 做法建议（你判，但要说出理由）

- 实心小三角在 11 px 必然糊成一个点。两条路：换更粗的箭头字形（`\u276F`/`\u276E`）并放大，或用**两个细矩形拼一个 V**（`Chevron.qml`，可 `rotation` 0/90）。后者在任何尺寸都硬边、不发虚，也更接近旧版那种细 `>`。
- **一处定义，两处使用**：结构视图的展开指示与属性格的左右调整键共用一个组件，别各写一套。
- 颜色走调色板：收起/不可用 = `backend.colorMid`（灰），展开/可用 = `backend.colorWindowText`；QML 里零十六进制颜色。
- 命中区域不小于 16 逻辑像素（现在结构视图那个只有字形那么大）。

## 判据（每条要读数 + 2 倍放大截图）

1. 结构视图：收起态与展开态各一张 2 倍放大图；**字形外接框**（设备像素，给宽高）改前改后各一遍；两态的颜色各给 RGB，必须是"灰 / 白"两种；点击命中区域的宽高（`widgets` 或 `window_pointer` 扫边界）。
2. 属性视图：左右调整键的同样三组数；并确认点一下仍然只动一档（票 16 的读数脚本 `readings/16` 22 条要全过）。
3. 时间视图那一行：播放键、帧输入框、`帧 …` 文字、三个筛选按钮，各自的**垂直中心 y**（设备像素），必须落在同一条中线上（容差 ≤ 1 设备像素）；给一张那一行的 2 倍放大图。
4. `readings/17`、`readings/18`、`readings/19` 的脚本仍全过；跑完把改写过的入库截图 `git checkout --` 复原。

## 不许碰

时间视图的五件语义、属性格的手感与确认规则、结构视图的折叠语义、面板开合、算子表（不新增算子）。


## 落地记录（分支 `gui-next/20-the-arrows-you-cannot-see`，从 `integrate` 起，先并票 19）

一条命令重跑读数：

    python .scratch/gui-next/readings/20/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/20

改前那一遍对着票 18 的 exe，第四个参数是那一版的名字左沿（9）：

    python .scratch/gui-next/readings/20/the_readings.py .dsh/wt/18/build/mmdm_gui.exe \
        .scratch/gui-next/readings/20/before before 9

一个真窗口（1280×800 逻辑，DPR 2，截图 2560×1600），content-rich.pmx + append-keys.vmd，骨 #1，第 12 帧。

### 一、形状：两根细矩形，一处定义，两处使用

新组件 `Chevron.qml`：方盒 12×12，两根 2 逻辑像素宽（4 设备像素）、45° 的矩形拼成；`pointsDown` 转 90°，`pointsLeft` 转 180°。不用字形、不用实心三角的理由是票面那个：11px 的字形与三角在 DPR 2 下都会糊。两根矩形的粗细与长度是数值，不随字体走。

结构视图的折叠格只有 6 逻辑像素宽（`kIndentation`，票 04 按旧树量过，不能改）；把 mark 放大到 10 逻辑像素后它会伸出格子，所以命中带不从格子算，从**名字左沿往左 16 像素**算：`indicator.x = nameText.x - 16`，宽 16、高 18。这样带子结束在名字起笔处，点名字仍然选行；mark 站在格子中心（带子中心往右 2 像素）。这个 16 依赖票 19 的 `backend.panelInset = 8`：没有 inset 时名字在 9，16 宽的带会吃掉名字第一个字。

属性格的 `StepArrow` 用同一个组件，左键 180°、右键 0°；命中项 18×20（24 高由行高撑满）。

读数（设备像素，`the_readings_after.json`）：

| | 改前 | 改后 |
| --- | --- | --- |
| 结构收起 mark 外接框 | 7×7 | 12×20 |
| 结构展开 mark 外接框 | 7×7 | 20×12 |
| 收起颜色 RGB | 255,255,255 | 157,157,157 |
| 展开颜色 RGB | 255,255,255 | 255,255,255 |
| 结构命中带 | 6×18 | 16×18 |
| 属性左键 mark 外接框 | 10×9 | 12×20 |
| 属性右键 mark 外接框 | 9×9 | 12×20 |
| 属性左/右命中 | 12×24 / 8×24 | 18×24 / 16×24 |

收起色用 `backend.colorDisabledText`（`QPalette::Disabled, QPalette::WindowText` = 157,157,157），不是票面建议的 `colorMid`：这档调色板的 `Mid` 是 40,40,40，行底是 30,30,30，收起态等于看不见（先按 `colorMid` 做过一遍，读数一条墨迹都扫不到）。`colorText` 与 `colorWindowText` 在这档调色板里都是 255，也分不出两态。加的是调色板的一个 role，不是新算子。

右键的 18 宽里只有 16 可达：属性面板的滚动条压住最右 2 像素（改前 12 宽时只有 8 可达）。18 让被压住之后仍有 16。

结构命中带是**按像素走出来的**，不是读 QML：对 x=0..31 各按一次、看 `structure_view.folded` 变没变，改后是 1..16 共 16 像素（0 与 17 不变），改前是 0..5 共 6 像素。

### 二、时间视图那一行

两条 `Label` 定高 `thePlay.height`（24）并 `verticalAlignment: Text.AlignVCenter`；行里其余控件本来就 24 高。

读数（设备 y，元素自己的盒子中心，用 `window_pointer` 的 move 扫上下边界）：播放键 1172、帧框 1172、`帧 …` 1172、`t = …` 1172、三个筛选键 1172；**spread 0**（容差 1）。改前两条 Label 只有 16 高、顶在行首：1164 对 1172，差 8 设备像素。

墨迹盒的中心是 1169.5..1171.5：时间的括号比 `帧 12` 的方括号多下伸一点，这是字形的事，基线是同一条。

### 三、票 19 的读数脚本改了两处

新 mark 比旧的折叠格宽，19 的名字带原来从 `inset + (level+1) * indentation` 起，正好压在 mark 的右尖上；改成从名字起笔处（`+3`）起。属性格的 `THE_ARROW` 从 12 改成 18（这一票的命中项宽度）。两处都是把量具对准产品，判据的主语没变。跑完 `git checkout --` 复原了 16/17/18/19 的入库图片与 json。

### 四、绿

- `mise run build` 绿。
- `mise run test --tier fast`：passed 89 / failed 0。
- `mise run lint`：退出码 0。
- `python .scratch/gui-next/harness/window.py walk build/mmdm_gui.exe`：七步全 ok，`EXITCODE: 0 (0x0)`。
- 像素基线（`window.py pictures`）：`empty 6dbc050f… same`、`posed 8cad552d… same`。
- 票 16 的 22 条、17 的 20 条、18 的 201 条、19 的 16 条全过，各 `EXITCODE: 0 (0x0)`。
- 算子表没有新增：`--api-json` 仍是 115 条。

### 五、注释

- `Chevron.qml` 顶部一段：说明为什么是两根矩形（字形会糊、三角是个点），这是形状本身的理由。
- `StructurePanel.qml` 命中带那三行：16 宽是从名字左沿倒推的、mark 与带心差 2 像素，两个数都看不出为什么。
- `readings/20/the_readings.py` 的 docstring：脚本的用法与契约，与 16–19 同形。
- 其余注释都是原有的。
