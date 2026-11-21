# 30: 点有键的菱形也不该改当前帧

**What to build:** 只有视图头（帧标尺）改当前帧。点实心菱形只选键，不挪播放头。

**Evidence**：用户定的规则（原话）：「点有键的菱形也不应该改当前帧」。票 29 只把这条用在空白/空心/行下空处，实心菱形那一支仍写 cursor。

**Blocked by:** 29

**Status:** done（读数在下面）

- [x] `time_cell` 的 Selected 分支不再写 cursor；播放头只在视图头（以及既有的 scrub 路径上）移动。框选也不再挪它——见下面票 42 的一条。
- [x] 读数：点实心菱形后 `selected_keys` 有它、`frame` **不变**；点视图头第 30 帧后 `frame` 30 而选中不变。
- [x] `readings/22` 依赖「点键挪播放头」的那条期望随之改（那张票的主语变了，读数跟着改，并在票面写明）。
- [x] `readings/16`–`29` 仍全过（22 按上面改）；像素基线不变。

## 不许碰

票 25 的选择集合、票 27 的框选、票 29 的命中与空心、结构视图、属性格、算子表（不新增算子）。

## 落地记录（分支 `gui-next/30-the-key-that-moves-the-frame`，从 `main` 起）

一条命令重跑读数（15 条判据）：

    python .scratch/gui-next/readings/30/the_readings.py build/mmdm_gui.exe build/readings/30 build/readings/30/data

同一支脚本也跑在 `main` 改前的构建上（`build/readings/30/before/`）：15 条里 4 条红，红的正是「点键不挪帧」那四条；视图头与框选那几条改前改后都绿。

### 改了什么

`time_cell` 的 `CellClick::Selected` 一支不再 `write_the_cursor`，删掉两行。选择本身一行没动：Replace / Add / Remove / shift 扩展、锚点、`blank=on` 的清空、`to_frame` 的框选都不变。算子的 `row`/`frame` 仍是那一格的坐标，只是 `frame` 不再同时是播放头的新值。

### 读数

键集一列是 `time_view` 的 `selected_keys`，播放头是同一份读数里的 `frame`：

| 点在哪 | 键集 | 播放头 |
| --- | --- | --- |
| 指针点 `bone:7` @ 10 的菱形 | `[bone:7@10]` | 5 → 5（改前 10） |
| 指针点 `bone:7` @ 20 的菱形 | `[bone:7@20]` | 5 → 5（改前 20） |
| `time_cell row=bone:8 frame=20` | `[bone:8@20]` | 5 → 5（改前 20） |
| `time_cell row=bone:8 frame=30 ctrl='on'` | `[bone:8@20, bone:8@30]` | 5 → 5（改前 30） |
| 视图头第 30 帧 | 不变 | 30 |
| 视图头第 12 帧 | 不变 | 12 |
| 从 `bone:7@10` 拖到 `bone:8@20` 松开（框选） | 两行在 10 与 20 上的四个键 | 5 → 5（票 42 之前是 20） |

### 顺带改的别人的读数

- `readings/22`：第四节最后一条从「播放头跟到 0」改成「播放头仍停在点之前的那一帧」，22 条仍全过。22 票面已记一句。
- `readings/27`：第七节「空白起手、越过阈值、拖回原处」那条的起点帧 10，原本是上一次点键的副作用；现在拖动之前显式 `set_frame`，判据意思不变，47 条仍全过。27 票面已记一句。

### 票 42 把框选那一格也拿掉了

本页的规则是「只有视图头改当前帧」。框选当时被留在这条规则之外（「以及既有的框选/scrub 路径上」），
票 42 第 2 条把它拿掉：框选松手**不改当前帧**，无论有没有修饰键。`readings/30` 第四节那条期望随之从
「框选把播放头落在松手那一帧（20）」改成「播放头仍停在按下之前的 5」；`readings/27`、`readings/32`、
`readings/33` 里同一句话的三处期望各自改了（票面已注明）。本页余下的判据一条没动，16 条仍全过。

### 没动的

算子 `select_key` 的说明仍是「选这个键并把光标挪过去」，它也仍在选完之后写 cursor。界面不走它（指针那条走 `time_cell`），
它是算子表里另一条带自己说明的调用；本票按「不许碰算子表」没有动它。

### 验收

- `mise run build` 绿；`mise run test --tier fast` 89 passed / 0 failed；`mise run lint` rc=0。
- 七步（`harness/window.py walk`）：`EXITCODE: 0 (0x0)`。
- 像素基线：`empty` = `6dbc050f…`、`posed` = `8cad552d…`，两例 same。
- `readings/16`–`29` 重跑：16 22 条、17 20 条、18 201 条、19 16 条、20 11 条、21 22 条、22 22 条、23 25 条、24 16 条、25 25 条、26 8 条、27 47 条、28 20 条、29 36 条，各 0 失败；30 自己 15 条 0 失败。输出在 `build/readings/N`，截图、JSON、日志只在本地。
- 算子表没有新增，也没有改签名。
