# 33: 时间视图的手势：一门只回答的算子，一段脚本作决定

**What to build:** 把「时间视图里的一次手势」拆成两半，按「算子功能单一」「脚本组合算子」的规矩：

1. **`time_gesture`**：只回答「这次手势落在哪、指着什么」，**不写任何东西**（`Answer`，不是 `AnswerWith`）。它读窗口坐标、相位、修饰键，答出一份数据：落在标尺 / 行区 / 名字列 / 外面，格子 (row, frame)，那一格是不是有键、键的中心与是否命中，拖动中的矩形（起点格、终点格、像素矩形），以及"有没有越过阈值"。
2. **一段内置脚本**（`src/python_scripts/`）：拿 `time_gesture` 的答案，决定该做什么——命中键就调 `select_key`（带 mode/extend），落在标尺就调 `set_frame`，空白就清键选中，框选就把矩形里**所有存在的键**逐个或成组交给 `select_key`。**能放在 Python 里的判断都放 Python 里**（哪一格、矩形里有哪些键、crl/shift 的含义）。
3. **界面层不写会话**：QML 只把手势交给这条链，自己不改任何一格；界面层算子一律返回不带 `With` 的 `Answer`。
4. **删掉 `time_cell`**：它今天既是手势又是写入，正是要被拆掉的那个东西。

**Blocked by:** 31, 32

**Status:** done（读数在下面）

## 一条不能丢的不变量

用户定的规则不变：只有标尺改当前帧；点实心菱形只选键；空白/空心清键选中；按下只记起点、越过 4 逻辑像素才算框选、松开才决定是点击还是框选。**这些规则现在住在脚本里**，票面要把它们写成脚本的规格，并保留原有读数（16–32 各脚本的主语若变成这条链，按新形状改，并注明）。


## 算子的接口要最小（用户定的另一条，与本票交叠）

**算子只提供实现能力的最小接口**：能由调用方算出来的东西，不要做成参数。

- `select_key` 不许有 `extend`/锚点/矩形这类参数（票 32 正在删）。范围和锚点是**脚本的事**：脚本算出「这次要加哪些键」，然后逐个 `select_key`。
- 同理，`time_gesture` 只回答它**必须**回答的：手势落在哪个区域、哪个格、那一格有没有键、键的中心、拖动中的矩形与越没越阈值。凡是从这些能推出来的（比如「按 ctrl 应该切换」）都放到脚本里。
- 但别把「最小」做成「残废」：删参数的前提是调用方还有别的办法把同一件事做完。

## 脚本要承担的规则（写进票面）

- 只有标尺改当前帧；点实心菱形只选键；空白/空心清键选中；按下只记起点、越过 4 逻辑像素才算框选、松开才决定点击还是框选。
- ctrl = 在集合里切换（在就 `remove`，不在就 `add`）；shift = 从锚点铺矩形、把矩形内所有**存在的**键逐个 `add`；不按修饰键 = 先清空再 `add` 这一个（或一次 `replace`，看你给 `select_key` 留了什么）。
- 锚点归脚本/会话哪一边由你定，但**只能有一处**。


## 清空键选中：给一条自己的门，不给 select_key 加一个 clear 模式

用户点出的两个难点：(1) 用 remove 逐个删要 Python 先知道全部已选键；(2) 逐个从 vector 里删是 O(n²)，换成持久化向量也一样。

判：加一条没有参数的算子 clear_key_selection，而不是 select_key(mode='clear')。

- 名字的理由：select_key 说的是「选一个键」，清空里没有键；把整集合的动作塞进一个按键的门，等于让它做两种事。
- 代价的理由：清空是一次写（把集合置空），逐个 remove 是 n 次写、每次 O(n)。这不是「参数多少」的问题，是能力的问题：清空就该一条算子做完。
- 语义写进 summary：键的集合与锚点一起清；行/骨/表情/控制器的选中不动（那是另一格）。
- 读数：选三个键 → 一次调用后 selected_keys 空、锚点空、frame 不变、structure_view.marked 不变；一次撤销不回退它（选择不是编辑）。

## 代价的准确说法（用户纠正过我一次）

- 普通 vector：`push_back` 本身 O(1)，但**每次算子调用复制整个 vector** 是 O(n)，所以 n 次 add 合计 O(n²)。
- 持久化向量：免去全量复制，n 次 add 合计 **O(n)**；但**常数大得多**，小 n 上反而更慢。
- **删除救不了**：不能保证删在尾部，两种结构都是 O(n)/次，n 次删除 O(n²)。所以清空必须是一条门，这不是取舍而是唯一解。

实测（`miku.pmx` + `lamb-long.vmd`，CLI，同一条算子门，一次 add 的开销随集合变大）：

```
选中    10 键：一次 add 19.1 µs
选中   100 键：一次 add 25.8 µs
选中   500 键：一次 add 91.1 µs
```

所以框选在 500 键量级上不是免费的（N 次调用、每次 O(n)，合计约 10–20 ms）。**在它成为问题之前不要为它加门**：真到了那一天，答案是给 `KeySelection::keys` 换持久化向量（n 次 add 变 O(n)，常数更大但只在大 n 上划算），而不是加一条「一次选一片」的算子——那又会回到「一条算子做两种事」。

## 判据

- [x] **`time_gesture` 只答数据**：`Answer`（不是 `AnswerWith`），没有参数；答相位、落在哪个区（ruler / grid / names / outside）、按下那一格与指针那一格（身份 + 帧）、那一格有没有键与是不是折起来的行、指针压在哪个菱形上（帧与它的中心像素）、矩形与「越没越过阈值」。每条分支的读数见下面「一」。
- [x] **不写会话的证明**：五个答案（含按下与松手之间取的那几个）前后，`frame`、`selected_keys`、`selected_key_anchor_row/frame`、`band_active`、`undo_depth`、`undo_cursor`、`dirty` 全同（readings/33 第三节）。
- [x] **完整链与票 25/27/29/30 的判据逐条相同**：点实心菱形只选键、不动帧；ctrl 切换；shift 从锚点铺块；空白/空心清空（无修饰时）；标尺改帧、拖动跟每一步；框选把矩形里所有存在的键 replace 进集合、**不改当前帧**（票 42 第 2 条）；4 像素阈值分点击与矩形。那些脚本改成走新链（它们原本就走 `window_pointer`，只有直接调 `time_cell` 的那几处换了主语），见下面「五」。
- [x] **`clear_key_selection`**：没有参数，一条写把集合与锚点一起清；行/骨/表情/控制器的选中、帧、行标记都不动；不进 undo（一次撤销不回退它）。读数见「四」。
- [x] **`time_cell` 删掉**；`--api-json` 前后条数：**115 → 116**（`mmdm.api/5` → `mmdm.api/6`），少的那条是 `time_cell`，多的两条是 `clear_key_selection` 与 `time_gesture`。
- [x] **readings/15–41 全过**（22/24/25/27/29/30/32 的主语按新链改，见「五」；合并 `integrate` 上票 41 之后再跑一遍也全过；画像基线 `empty`/`posed` 两例 same）。
- [x] `mise run build` 绿；`mise run test --tier fast` 89 passed / 0 failed；`mise run lint` rc=0；七步 `EXITCODE: 0 (0x0)`。
- [x] 不新增算子之外的东西；界面层不新增 `AnswerWith`（`time_gesture` 的返回是 `Answer`）。

## 落地记录（分支 `gui-next/33-the-gesture-answers`，从 `main` 的 `df694b1c` 起）

### 一条链，三段话

    QML 的 MouseArea  ──►  TimeView::press/drag/release_the_grid   （只记手势：相位、按点、指针、修饰键、
                            │                                        两格、命中、矩形、阈值；写的是窗口自己）
                            ▼
                     MainWindow::run_the_time_gesture              （只做一件事：跑下面那段脚本）
                            │
                            ▼
            src/python_scripts/time_view_gesture.py                （规则都在这里；读一次答案，决定写什么）
                            │
                            ▼
        set_frame / select_key / clear_key_selection               （会话只有这三条写入口）

脚本按 exe 旁边的 `python_scripts/time_view_gesture.py` 取：程序自带的脚本随产物走（构建把整份目录拷到 exe 旁），数据根下的 `python_scripts/` 是人的脚本（菜单行那几条的落点）。读数的数据根是临时目录，所以链上的脚本不能走数据根。

一次脚本运行约 **1.8 ms**（101 次：min 0.97 / median 1.81 / max 2.79，含它里面的算子调用与收尾那一次发布；用一个临时的钟量完就删掉了）。一次点击 = press + release 两次运行 ≈ 3.6 ms；标尺拖动一步 ≈ 1.8 ms 加一次 `set_frame`。这个代价是「脚本作决定」的价格，票 34/38 的账面上它还在同一量级。

### 脚本的规格（规则住在脚本里，这里只是它的条文）

- **相位**：按下不跑脚本（视图只记起点，脚本没有要决定的事）；`drag` 只跑标尺那一支（每一动 `set_frame`）；`release` 才决定点击还是矩形。
- **标尺**：`drag` 时每一动 `set_frame(指针那一列)`（指针在名字列上时不动，旧行为也是不动）；`release` 且**没**越过阈值时 `set_frame(按下那一列)`。
- **网格，点击**（没越过阈值）：命中实心菱形时，ctrl → `select_key(mode='remove')` 或 `'add'`（在集合里就 remove，不在就 add），shift → 从锚点铺矩形、把矩形内所有存在的键逐个 `add`、最后把按下的那个 `add`（它既是主键也是新锚点），无修饰 → `select_key(mode='replace')`；空白的格、折起来的行（模型/显示帧组）、行下空处 → **无修饰时** `clear_key_selection`，带 ctrl 或 shift 时什么都不做（票 42 第 3 条）。
- **网格，框选**（越过阈值）：**无修饰时**先 `clear_key_selection`，再把矩形里所有存在的键按行模型顺序逐个 `add`；带 ctrl 或 shift 时**不**清空，只把框里还没在集合里的键逐个 `add`（原有的一动，顺序是原有的在前、新加的在后，票 42 第 4 条）。**框选不改当前帧**：这一段里没有 `set_frame`（票 42 第 2 条）。
- **名字列、外面**：什么都不做。
- 矩形里的键由脚本自己算：`row_model` 给行与每行的 `key_frames`，锚点由 `time_view` 给，行跨度里跳过 `model`/`group`，帧跨度取两格之间——就是 `the_keys_between` 那份算法，现在唯一的一份在脚本里。

### 几个决定与它们的代价

- **锚点留在会话**（`KeySelection.anchor`，`select_key` 写它，`time_view` 读它）：脚本每次都是新的一份命名空间，留不住状态；两处就成两处来源。代价：清空既是「集合清空」也是「锚点清空」，所以空白点击、空心菱形、空矩形之后**没有锚点可铺**——旧行为里空白点击把按下的那一格写成锚点，现在不会了（readings/29 的四条读数、readings/24 的一条按新语义改，票面已注明）。
- **阈值有两个事实**：`band` 是「这一次手势曾经越过」（点击还是矩形由它决定，回来也算），画出来的矩形只在「此刻越过」时出现（票 27 第七节：越过又回来，矩形消失、放手仍是矩形）。两者都在视图里，答案只答前者。
- **标尺也用阈值分点击/拖动**：2 像素的抖动算点击（帧回到按下那一列）；旧行为是「只要动过就跟到抖动那一列」。旧行为在票 29 的读数里没有判据，新行为与「越过 4 逻辑像素才算拖」一条规则到底。
- **从行下空处起手的框选**：清空集合、只落帧；旧行为是 `time_cell` 按空身份拒绝、日志里留一行 `[FAIL]`。
- **指针跑出网格**：帧按页夹取（旧行为也是），格子再按时序夹进 [start, end]，所以 `set_frame` 永远收得下这一格。

### 顺带修的一处（不是算子）

`tell_the_rows` 从来没有把 `selected_keys` 记进 `published_`，于是「集合从有到空」被 `the_rows_moved` 当成没变：行 delegate 继续画着红菱形（时间视图的读数是空的、画面上那颗还是红的）。旧的 `time_cell` 空白那一支把锚点写成按下的格，`selected_keys` 因此非空而侥幸躲开；清空连锚点一起清之后这条缝就露出来了。一行赋值加一行注释，在 `src/gui/window.cpp`。

### `--api-json` 前后

| | 改前（`mmdm.api/5`） | 改后（`mmdm.api/6`） |
| --- | --- | --- |
| 算子条数（`mmdm_gui --api-json`） | 115 | 116 |
| 只有改前有 | `time_cell` | — |
| 只有改后有 | — | `clear_key_selection`、`time_gesture` |

`time_gesture` 是界面层的算子（和 `time_view` 一样需要窗口），不在 `--api-json` 的 Visible 表里；表里多出来的是 `clear_key_selection` 那一条，所以版本号按「接口变了就换号」动一次。

### 读数

一、`time_gesture` 的每个分支（readings/33 第一、二节；像素都是网格自己的坐标）：

| 手势 | region | 按下那一格 | has_key | key_frame | 中心 | band |
| --- | --- | --- | --- | --- | --- | --- |
| 实心菱形中心（bone:7@10） | grid | bone:7@10 | true | 10 | (248, 54) | false |
| 中心左 3 像素 | grid | bone:7@9 | true | **10** | (248, 54) | false |
| 中心右 3 像素 | grid | bone:7@10 | true | 10 | (248, 54) | false |
| 中心右 6 像素（格内、菱形外） | grid | bone:7@10 | true | null | — | false |
| 空白格（bone:7@15） | grid | bone:7@15 | false | null | — | false |
| 折起来的行（model:0@20） | grid | model:0@20 | true | null（aggregate=true） | — | false |
| 行下空处（第 12 帧） | grid | 无行@12 | false | null | — | false |
| 名字列 | names | 无行 | false | null | — | false |
| 标尺（第 12 帧） | ruler | 无行@12 | false | null | — | false |
| 拖到 bone:8@20 | grid | bone:7@10 → bone:8@20 | true | 10 | (248, 54) | **true**，矩形 88×32 |
| 抖动 2 像素 | grid | 同格 | true | 10 | — | false（矩形不出现） |
| 越过又回到本格 | grid | 两格同 | true | 10 | — | **true**（放手仍是矩形） |

二、不写会话（readings/33 第三节）：五个答案前后 `frame=10`、`selected_keys=[bone:7@10]`、锚点 `bone:7@10`、`band_active=false`、`undo_depth=10`、`undo_cursor=10`、`dirty` 全同。

三、完整链（readings/33 第四节，值都从 `time_view` 读）：点菱形 → `[bone:7@10]`、帧不动；再点 → `[bone:8@20]`；ctrl 加 → `[bone:8@20, bone:9@30]`；再 ctrl → 拿掉；shift → 从锚点铺出的 9 个键、按下的那个在最后且是主键与锚点；空白 → `[]` 且锚点空；空心 → 同上；标尺点击 → 帧 20、集合不动；标尺拖动 → 15、25 两步跟到位、集合不动；名字列 → 什么都不变；框选 bone:7@10 → bone:9@30 → 九个键、帧 30、锚点 bone:9@30；再点一格 → `[bone:7@10]`、帧仍 30。

四、`clear_key_selection`（readings/33 第五节）：三个键 → 一次调用 → 集合与锚点都空，帧 5 不变，`structure_view.marked` 不变，`undo_depth` 10 → 10，一次 `undo` 不回退它。

五、每个脚本的条数（本分支最后一次全跑，全部 `EXITCODE: 0`）：

    15 七步 walk   16 22/0   17 20/0   18 201/0  19 16/0   20 11/0   21 22/0   22 22/0
    23 25/0        24 17/0   25 25/0   26 8/0    27 47/0   28 20/0   29 36/0   30 16/0
    31 93/0        32 28/0   33 52/0   35 51/0   41 25/0

（`n/m` = 条数 / 失败数；最后这一遍跑在合并 `integrate`（含票 41）之后的那棵树上，`mise run test --tier fast` 89/0、七步 `EXITCODE: 0 (0x0)`、像素基线两例 same 也都是那一遍的。）

### 改过的别人的读数

- **22**：第五节原本直接调 `time_cell` 点模型行的菱形；改成 `window_pointer` 的一次按下与放手，判据从「折起来的行保住按下的格作为锚点」改成「集合与锚点一起空」。
- **24**：同上的按下；第三节原本拿 `time_cell` 与指针比「同一个答案」，现在两扇门是 `select_key`（按名拒绝折起来的行）与指针（清空），判据改为「拒绝不动集合，指针清空」。
- **25**：`the_cell` 改成按格的一次按下与放手（ctrl/shift 走 `window_pointer` 的修饰键），读数与条数不变。
- **27**：`the_cell` 同上；第八节原本用 `time_cell` 的 `to_row/to_frame` 造「一格矩形」，改成「按下、越过阈值、再回到本格、放手」。
- **29**：四处「空白点击把按下的格留作锚点」的判据按新语义改成「集合空了，锚点也空」。
- **30**：第二节原本用 `time_cell` 的两种点击证明「两个门一样」，改成 `select_key` 与指针各点一次，判据仍是同一集合、同一播放头。
- **32**：第三节的两扇门由「`select_key` 对 `time_cell`」改成「`select_key` 对指针」；第四节的框选改由指针的按下/移动/放手造出来；版本号那条改判 `mmdm.api/6`。它那个可选的「改前那个构建」参数要指**票 32 之前**的构建（`extend` 还在的那份），本分支的全跑不带它。
- **33**：新脚本，52 条。

### 有意为之 / 机械工作

有意为之（产品语义，必须留着）：

- 命中判据仍是 `TimeView::key_at` 那一份（菱形画在列的左边缘；判据是 `diamond_hit_half() + 0.5` 的曼哈顿距离，票 41 之后的形状；折起来的行不命中）——`time_gesture` 读的就是它，没有第二份几何，所以票 41 把画与命中的两个数分开之后，这条链一个字没改就跟着走了。
- 四个像素的阈值、按下只记起点、松手才决定、标尺是唯一改帧的区、框选 replace 集合、ctrl/shift 的含义——一条不落，全部写在脚本里。票 42 又把「框选把播放头落在放手那一格」从这条链里删掉（改帧的只剩标尺），并给空白点击与框选各加了修饰键的那一支；下面「票 42」一节记的就是那四条。
- 折起来的行（模型行、显示帧组）的菱形是空心的、按它等于按空白——答案里 `aggregate` 一格说这件事，脚本据此清空。
- 一格的帧仍夹进 [start, end]，矩形仍按页夹取（票 27 的「拖出格子仍被夹在边上」）。
- 播放头跟着框选落在放手那一格（票 27/30）——这一条被票 42 第 2 条取代，框选也不挪播放头；点键不挪播放头（票 30）。

机械工作（旧框架的活，不复刻）：

- 三个回调（`set_cell_clicked`/`set_cell_dragged`/`set_frame_move_callback` 里的标尺那一支）换成一条 `set_gesture_callback`；标尺自己的 `scrubbing_`/`dragged_frame_`/`report_a_dragged_frame`（为了不重复落帧）随整支搬进脚本，视图像素与键的全部中间变量收进一个 `Gesture`。
- `TimeView::click_cell`/`CellClick` 这一对（「这一格是什么」的判定）删掉：那正是脚本要做的判断。
- `time_cell` 的 `row/frame/to_row/to_frame/ctrl/shift/blank` 六个参数与它的 `aggregate` 答案删掉：现在一条 `time_gesture` 答数据、脚本作决定。

### 票 42 从这条链上收走的四条

用户逐条点名的四条规则都落在`time_view_gesture.py`上（第 1 条还有一处命中边界在 `time_view.cpp`）。本页上面写的规格已经被它们改过，改的地方在这四处：

| 本页原来那句 | 被谁的哪一条取代 |
| --- | --- |
| 「框选…`clear_key_selection`…然后 `set_frame(放手那一格)`」、「播放头跟着框选落在放手那一格（票 27/30）」 | 票 42 第 2 条：框选松手不改当前帧（改帧的只剩标尺与 scrub）。`readings/33` 第四节那条期望与第五节的 30 都改成「按下之前的帧」。 |
| 「空白的格、折起来的行、行下空处 → `clear_key_selection`」（一句，不分修饰键） | 票 42 第 3 条：只有无修饰的那一次点击清空；带 ctrl 或 shift 什么都不做。 |
| 「框选…`clear_key_selection`，把矩形里所有存在的键逐个 `add`」（一句，不分修饰键） | 票 42 第 4 条：带 ctrl/shift 的框选**不**清空，只把框里还没在集合里的键逐个 `add`；无修饰仍是先清空。 |
| 「命中判据仍是 `TimeView::key_at` 那一份（菱形画在列的左边缘…）」 | 票 42 第 1 条只动了这处边界：最左那一列的菱形左半边压在名字列上，那些像素现在算网格的一次按下；答案的字段一个没动，`region` 只是在这几个像素上从 `names` 变成 `grid`。 |

```text
time_view_gesture.py:  a_click 的空白一支按修饰键分开；a_rectangle 不再 set_frame、按修饰键决定清不清空
time_view.cpp:         region_of: x 落在名字列时问一句 a_diamond_reaches(x, y)
```

### 验收

- `mise run build` 绿。
- `mise run test --tier fast`：89 passed / 0 failed。
- `mise run lint`：rc=0（63 处 QML 的 backend 调用都可调用）。
- 七步（`harness/window.py walk`）：`EXITCODE: 0 (0x0)`。
- 像素基线：`empty` = `6dbc050f…`、`posed` = `8cad552d…`，两例 same。
- 读数、截图与日志只在本地（`.dsh/tmp/`），不进产物。

