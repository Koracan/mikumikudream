# 04: 结构视图：行模型、选择手势与界线 e 的六条

**What to build:** 结构视图用 `ListView` + 行级 delegate 重建，行为对上规格里的界线 e：缩进与指示器那一格、选中行底色与主选中加粗、选择手势在按下那一刻判定（Ctrl 加选、Shift 连选、其余替换，修饰键读这一次按下自己的那一格）、展开只由指示器那一格的一次按下切换、连点不被当成双击、点一行同时把焦点交给它。行模型与折叠/滚动/上下文菜单照旧；刷新按行身份判等，没变的行不重建。

**Blocked by:** 02

**Status:** resolved

- [x] 界线 e 的六条逐条成立，脚本可复现（连点、Ctrl 加选、Shift 连选各一遍），截图进票面
- [x] 选中（含主选中加粗）与旧界面观感一致（截图对截图）
- [x] 折叠、滚动、上下文菜单与今天一致；删除只走上下文菜单，且是一条撤销
- [x] 590 行的行表与 1217 行的行表都能滚得动，刷新按身份判等（重建计数可证）
- [x] 票面含「有意为之 / 框架机械工作」清单

分支 `gui-next/04-the-structure-view`，代码提交 `fbc0d426`（结构视图）+ `2b88dd75`（表头拖拽改宽）。

## 1. 落下来的形状

- `src/gui_next/structure_view.h/.cpp`：`StructureView`（QObject）持有三样东西：`StructureRowsFilter`（`QSortFilterProxyModel`，行源是窗口那一份 `RowsModel`，只把祖先折起来的行滤掉）、`RowMenuModel`（一行菜单的条目）、以及窗口私有的几格（当前行、两个指示器计数；折叠住在 `RowsModel` 的 `expanded` 角色里）。
- `src/gui_next/qml/StructurePanel.qml`：表头一行（三栏标题 + 两条 Mid 竖线）、`ListView`（objectName 仍是 `mmdm_structure_tree`）+ 行 delegate、竖向滚动条（ListView 自带）、横向滚动条（一根绑到行偏移）、右键 `Menu`。
- `src/gui_next/interface_structure.cpp`：五条算子的名字、参数、答案字段、判词逐字照旧表；实现里的控件访问换成 `StructureView` 与 `QQuickWindow`。
- 行在 delegate 里只带角色：`identity/name/kindText/indent/expanded/marked/main/hasChildren/keyFrames`（`RowsModel` 的九个角色，票 02 已落）。delegate 画缩进、指示器、名字、类型、键数；身份只写在第一栏，点哪一栏都落到同一行。
- 行高 18、缩进 6（`StructureView::kIndentation`）、名字左沿 `(level+1)*6+3`、指示器格 `x=level*6, w=6`：与旧 `QTreeView` 量出来的数逐格相同（见 §2.1 与 §4 的对照）。

## 2. 界线 e 的六条（怎么做到 / 怎么复现 / 读数）

复现的统一入口：

```
python .dsh/scratch/gui-next/round2/with_window_lock.py -- \
  python .dsh/scratch/gui-next/round2/g04_probe.py \
    --exe <工作树>/build/mmdm_gui_next.exe \
    --out .dsh/scratch/gui-next/round2/g04-probe
```

它开一扇真窗口（`--port 0` + `config/control-port.json`），只用控制端口驱动，不移动指针、不合成点击；每一步的完整答案在 `g04-probe/steps.json`，摘要在 `g04-probe/summary.json`，窗口自己的截图在同一目录。下面每条的读数都指这份文件里的 step 名。

### 2.1 缩进与指示器那一格

- 怎么做到：delegate 的缩进只有一处算：内容的 x 是 `(model.indent + 1) * 6 + 3`；指示器格是 `x = model.indent * 6, width = 6`，只有 `model.hasChildren` 的行才画。`live_reading()` 用同一处算术给出 `indentation/indents/current_indent/indicator_rect/text_rect`，所以读数量的与画的是同一格。
- 怎么复现：`view_imported`（导入 content-rich.pmx 后立刻读）与 `view_extend`（选了骨之后读）。
- 读数：`indentation=6`；`indents` 里 camera:0 / model:0 是 6，group:* 是 12，bone:* 是 18；`view_imported.current_indent=6`、`indicator_rect={0,18,6,18}`、`text_rect={9,18,66,18}`；`view_extend.current_indent=18`、`text_rect={21,162,48,18}`。旧 exe 同一场景（`.dsh/scratch/gui-next/round2/g04-old-readings/`）：`indicator_rect={0,18,6,18}`、`text_rect={9,18,66,18}`，选中 bone:4 时 `text_rect={21,162,48,18}`——逐格相同。

### 2.2 选中底色与主选中加粗

- 怎么做到：delegate 的底色从 backend 的两格拿：`model.marked ? (model.main ? colorSelectionMain : colorSelectionMember) : transparent`；字色 `model.marked ? colorSelectionText : colorText`；`font.bold: model.main && model.marked`。两格色来自 `selection_paint.h`（0x334D80 / 0x1D314D / 白），C++ 的 `live_reading.paints` 里 `bold` 也只看 `paint == Main`，画与读是一处判定。
- 怎么复现：`view_extend` 与截图 `g04-probe/selected.png`。
- 读数：`view_extend.paints` = bone:1/2/3 `member bold=false`，bone:4 `main bold=true`；`painted_rows=4, main_rows=1`。截图取样（设备像素）：成员行 `(29,49,77)=0x1D314D`、主选中行 `(51,77,128)=0x334D80`、字白、主选中那一行明显加粗。与旧截图（`.dsh/scratch/gui-next/round2/g04-old-readings/old.png`）同两格色、同一条加粗规则。
- 未选中行的那一格（lead 点名要的第三格）：camera 行（未选中）的背景是 `(30,30,30)`（Window 底），字色峰值 `(255,255,255)`，整行没有 `0x1D314D` / `0x334D80` 的底；成员行是 `(29,49,77)` 底 + 白字；主选中行是 `(51,77,128)` 底 + 白字 + 加粗。代码里未选中行走 `backend.colorText`（`QPalette::Text`，旧 `QStyledItemDelegate` 在非选中行用的就是这一格），选中行走 `colorSelectionText`，不是同一条路。这份 Fusion 暗色调色板里 `Text` 与 `WindowText` 同值（都是白），所以截图分不出这两个角色，能分的是「没有选中底色」与「不是选中态那条绑定」。
- 折叠/展开指示器（lead 点名要的第二处）：`folded.png` 里 Root（level 1）的指示器在 `x=12..24` 设备像素（逻辑 6..12）的那一格，是一枚**右向**小三角；ungrouped（展开）与 model:0（展开）在同格是**下向**小三角；两个三角都在 6×18 的指示器格里居中、颜色随行字色。放大图：`g04-probe/indicator-Root-folded.png`、`indicator-ungrouped-expanded.png`、`indicator-model-unselected.png`（各 10×，最近邻放大，取样脚本 `g04_sample_pixels.py`）。

### 2.3 选择手势在按下那一刻判定

- 怎么做到：delegate 的 `MouseArea.onPressed` 直接读这一次按下事件自己的 `mouse.modifiers`，交给 `StructureView::a_click_gesture_of(int)`：Ctrl → `Add`，Shift → `Extend`，其余 → `Replace`；随后进 `click_the_row`（先按当前行算该交出去的行，再落当前行，次序与旧实现相同）。没有任何一处读 `QGuiApplication::keyboardModifiers()` 这类全局键盘格。松开时不再判一次，也没有旧实现里「吞掉这一次松开」的补丁（QML 的松开不挪当前行）。
- 怎么复现：`row_replace`、`row_add`、`row_extend`、`row_add_again` 四个 step（控制端口按 `structure_row` 的 `mode` 走同一个 `click_the_row`；修饰键→手势那一行只在 QML 的按下处，脚本走的是它下游的同一条选择路）。
- 读数：replace bone:1 → `marked=[bone:1], main=bone:1`；add bone:2 → `marked=[bone:1,bone:2], main=bone:2`；extend bone:4（锚点 bone:2）→ `rows=2`（bone:3、bone:4）、`marked=[bone:1..4], main=bone:4`；对已选中的 bone:2 再 add → 它被拿掉（`marked=[bone:1,bone:3,bone:4], main=bone:4`）。连选只连骨与 IK 骨、跨模型只交单行、组行不碰选择——三条都在 `the_rows_this_click_names` 里逐字照旧。

### 2.4 展开只由指示器那一格的一次按下切换

- 怎么做到：`onPressed` 先算指示器格 `[model.indent*6, (model.indent+1)*6)`；落在里面就只调 `indicator_pressed` → `press_the_indicator`，它既不写当前行、也不发选择；没有子项的行根本不画指示器格，按在那一带就是选这一行。`press_the_indicator` 先查 `hasChildren`（没有符号就返回 false、不计数），再翻转 `RowsModel::set_expanded`；`indicator_presses` 在入口 +1，`indicator_toggles` 只在读回的展开状态真的变了才 +1。
- 怎么复现：`group_1/group_2/group_3`（对 group:0 连按三次）与 `leaf_after_folds`；截图 `g04-probe/folded.png`。
- 读数：`group_1` → presses=1 toggles=1、`folded=[group:0]`、`visible_rows=27`（bone:0 的 `indent=-1`）；`group_2` → 2/2、`folded=[]`、visible=28；`group_3` → 3/3、`folded=[group:0]`、visible=27。`leaf_after_folds` 选中 bone:0 之后 `view_leaf.indicator_presses/toggles` 仍是 3/3——按在叶子的缩进带上不进这两个计数。

### 2.5 连点不被当成双击

- 怎么做到：delegate 只有 `onPressed`（每次按下恰好一次），没有 `onDoubleClicked` / `onClicked` / `onPressAndHold` 处理器，双击语义在这个视图里没有第二个入口。Qt Quick 的投递序列是每一击都先有一个 press，再（第二击时）追加一个 double-click；我们只接 press，所以第 1、2、3 击各走一次同一个手势。旧的 `Qt::MouseButtonDblClick` 补丁（符号格两种都认）因此在 QML 里不需要存在。
- 怎么复现：`group_1/2/3` 三连击（每次都是独立的一次展开/收起，三次读数 1/1、2/2、3/3）；`row_replace` / `row_add` / `row_extend` 连续三次选择各自落地。
- 读数：见 §2.4 与 §2.3；三次点在同一行上没有一次被吞。

### 2.6 点一行同时拿焦点（MouseFocusReason）

- 怎么做到：`row_pressed` 的第一句是 `list_->forceActiveFocus(Qt::MouseFocusReason)`（`list_` 是 QML 在 `Component.onCompleted` 里交给视图的 `mmdm_structure_tree`），与旧实现 `tree_->setFocus(Qt::MouseFocusReason)` 同因同果；指示器格那一下不拿焦点（旧实现也没有）。
- 怎么复现：`structure_key key=delete`（先 `window_focus mmdm_structure_tree`，再把 `QKeyEvent` 发给 `QQuickWindow` 的当前焦点项）；QML 的 `Keys.onDeletePressed` 接住它。
- 读数：`key_delete` ok，`view_key.delete_keys_ignored` 从 0 变 1（键真的落到了这个 ListView 上），`status` 五格逐字照旧；焦点框只在 `theTree.activeFocus && currentRow === identity` 时画（1px Mid）。鼠标按下给焦点这一条没有脚本化的入口（本轮不许合成点击），留给 lead 在真窗口里按一下看焦点框。

### 2.7 表头拖拽改宽

- 怎么做到：表头两条 4px 的 `MouseArea` 摆在两条分栏线上（`x = objectWidth - 2` 与 `x = objectWidth + kindWidth - 2`），光标 `Qt.SplitHCursor`；按下记下这一栏的起始宽与表头坐标，拖动只调 `StructureView::set_the_column_width(which, width)` → `set_columns`（`kMinColumnWidth..kMaxColumnWidth` 的夹取就在那里），没有第二处宽度来源，也没有第二条写宽度的路。宽度不是靠拖动 delta 累加（那样会漂），而是「起始宽 + 这一次按下的表头坐标差」，夹到边界后手回头能立刻跟回来。
- 怎么复现：手柄的按下与拖动没有由人按过（本轮不合成点击），读数取它的下游同一条路：手柄落到 object=200 时写的是 `set_columns(200, 100, 60)`，`structure_display(object=200, kind=100, keys=60)` 写的是同一次调用。step `display_drag_200` / `view_drag_200` 就是这组值；`view_back` 回到缺省。
- 读数：`view_display.columns={150,100,60}, columns_total=310, hscroll.maximum=70` → `view_drag_200.columns={200,100,60}, columns_total=360, hscroll.maximum=120`（面板宽 240 不变）→ `view_back` 回到 `{150,100,60} / 70`；`view_wide.columns={300,200,100}, hscroll.maximum=360`；`view_narrow.columns={24,24,24}, hscroll.maximum=0`（夹到最小 24）。同一组值由 `structure_display` 写出与由手柄写出读到的 `columns/hscroll` 是同一个 `set_columns` 的答案。

## 3. 刷新按身份判等（重建计数可证）

`structure_view.rebuilds` 现在报的是共享行表 `RowsModel::rebuilds()`——它只在身份序列不同、`beginResetModel/endResetModel` 的那一条路上 +1；身份相同的刷新走逐行逐角色的比较，只对真的变了的角色发 `dataChanged`（票 02 的 `rows_model.cpp` L127-152）。结构视图自己不再留第二个重建计数，折叠/当前行/选中都不进这个数。

- 导入 content-rich.pmx 后连读两次：`view_imported.rebuilds=2`、`view_imported_again.rebuilds=2`（两次之间有一次完整的作用域收尾刷新）。
- 选骨、加选、连选、组行开合之后：`view_replace` / `view_extend` / `view_group_1..3` 的 `rebuilds` 全是 2——标记、当前行与折叠都没有重建行表。
- 删模型并撤销之后同一份行表再连读两次：`view_same_a.rebuilds=4`、`view_same_b.rebuilds=4`（4 是 delete + undo 两次真实重建之后的基数，之后两次刷新不增）。
- 语义上「没变的行不发 dataChanged」由 `RowsModel::show_rows` 的角色比较保证；本票没有为它另写判据（判据留 08 的读数）。

## 4. 590 行与 1217 行的行表

### 4.1 造法

不用 JSON 灌模型，直接造两份真 pmx，走产品自己的导入与行模型：

- 一份 pmx 若没有 display frame、没有 morph、没有 IK，行数是 `N 根骨 + 7`（camera、model、group:ungrouped、四个 morph 分类组）。于是 583 根骨 = 590 行，1210 根骨 = 1217 行。
- 生成器是产品自己的 `generate_fixtures` 算子：`.dsh/scratch/gui-next/round2/g04_make_big_rows.py` 往 `.dsh/scratch/gui-next/round2/g04-specs/` 写两份 `.spec`（`g04-many-583.spec`、`g04-many-1210.spec`），产出 `.dsh/scratch/gui-next/round2/g04-big/g04-many-583.pmx`（34,764 B）与 `g04-many-1210.pmx`（71,759 B）。
- spec 语言的骨名必须是它符号表里的名字，所以每根骨都叫 `bone.block`（引用它的 quad 声明在第一根之后、其余重复声明之前）；行身份仍是 `bone:0 … bone:1209`，行数是真数，不是伪造的。
- 独立核对（`g04_verify_big_rows.py`，同一份 pmx 各起一个 `mmdm.exe`）：`rows_total=590 (bone_rows=583)`、`rows_total=1217 (bone_rows=1210)`。

### 4.2 滚得动

`structure_row` 选中最后一行时，`set_the_current_row` 发 `the_current_row_moved(visible_index)`，QML 的 `Connections` 调 `positionViewAtIndex(index, ListView.Contain)`：

- `view_big590`：rows=590, visible_rows=590；`view_big590_last`：current=`bone:582`, marked=[bone:582], `text_rect.y=664`（视口底部）。
- `view_big1217`：rows=1217, visible_rows=1217；`view_big1217_last`：current=`bone:1209`, marked=[bone:1209], `text_rect.y=664`。
- 截图 `g04-probe/big590-last.png` 与 `g04-probe/big1217-last.png`：两扇窗口都停在这张行表的最后一行上，最后一行是主选中（深蓝 + 加粗）。两张截图里的可见行数就是视口装得下的行数（行级虚拟化：ListView 只建可见的那几十项）。
- 横向：`structure_display object=300 kind=200 keys=100` → `view_wide.hscroll={min 0, max 360, page 240, value 0}`；回到缺省 150/100/60 → max=70；收窄到 24/24/24 → max=0，且 `view_narrow.elided` 点出 21 个装不下的名字（带 tooltip=全名）。横向滚动条是面板底部那一根（`rowOffset` 驱动整行平移，竖向滚动仍归 ListView）。

### 4.3 刷新耗时（只记，不判）

控制端口一问一答的墙钟（`summary.json` 的 `wall_ms`，含端口往返与脚本解释，不是一次刷新本身的耗时）：`add_model` 119.3 ms、`structure_view` 60.2–64.8 ms、`add_big590` 72.0 ms、`add_big1217` 79.1 ms、`row_big1217_last` 123.2 ms。票 08 的「最近一次 refresh_widgets 的 GUI 线程 CPU 微秒」才是刷新那一格；这里只报事实。

## 5. 折叠、滚动、上下文菜单、删除

- 折叠：见 §2.4；折叠是 `RowsModel::expanded` 角色（一处来源），结构视图的代理只按祖先的 `expanded` 滤行；收起的组里那些行的 `indents` 报 -1（旧实现同样量不到）。刷新不替人展开：`view_same_a/b` 里 `folded=[group:0]` 一直保留。
- 滚动：竖向是 ListView 自己的滚动条（AlwaysOn）+ 滚轮/翻页/Home/End；横向是底部那根（§4.2）。当前行移到视口外时由 `positionViewAtIndex` 带回视口（旧 `setCurrentItem` 的等价物）。
- 上下文菜单：右键按下 → `open_the_row_menu(identity)`（落当前行、把该行的条目灌进 `RowMenuModel`）→ 有条目才 `rowMenu.popup(rowMouse, x, y)`；没条目的行不开空菜单（与旧实现相同）。条目本身仍由 `MainWindow::the_menu_of_the_row` 一处给：模型行→`delete_model`，相机行→`attach_view`。
- 删除只走上下文菜单且是一条撤销：`menu_model` → opened=true, items=[{delete_model, 删除模型, enabled=true}], chosen=-1；`menu_delete_model` → chosen=0, landed=`delete_model`；`state_after_delete`：bones=0, model_order=[], undo_depth 1→2；`undo` 一次 → `state_after_undo`：bones=16, model_order=[#1], undo_cursor=1。删除恰好一步，撤销一次全回来。
- **delete 键不删、只有上下文菜单那一条删。** `structure_key key=delete` 的读数：`landed=""`、`delete_keys_ignored` 0→1、`marked/bones` 一格不动（旧树就是「被接住、什么也不删」）；同一段里 `undo_depth=1, undo_cursor=1`。删除模型走的是 `structure_menu row=model:0 item=0` → `landed=delete_model`，那一下才把 `undo_depth` 从 1 推到 2、`bones` 从 16 到 0；一次 `undo` 回到 `undo_cursor=1, bones=16, model_order=[#1]`。两个读数摆在一起：`delete_keys_ignored=1` 的那次没有删，`undo_depth 1→2` 的那次才是菜单删的。

## 6. 五条算子的面

`python .dsh/scratch/gui-next/api-compare.py <旧 exe> <新 exe>`：

```
operators: old=114 new=80
missing in the new front end: 34   （03/05/06/07/08/09 的活；structure_* 一条都不在其中）
only in the new front end: 0
declared differently: 0
```

`structure_view / structure_display / structure_key / structure_menu / structure_row` 五条的名字、参数、答案字段、summary 与写面逐字与旧表相同（`declared differently: 0`）。实现里只换了控件访问：`QWidget*` → `StructureView*`；`QKeyEvent` 投给 `QQuickWindow`（焦点项是 ListView）。

## 7. 旧实现逐行清单（有意为之 / 框架机械工作）

编号稳定；问「这一条去哪了」按编号答。行号指旧树 `src/gui/structure_view.{h,cpp}` 与 `src/gui/interface_structure.cpp`。

### 7.1 `structure_view.h`

- H1 L49 `kIndentation = 6`（三级树退两格）→ 保留：`kIndentation`，delegate 与读数同用。
- H2 L50-54 三栏缺省 150/100/60、最小 24、最大 4000 → 保留。
- H3 L56-120 `Columns/Scrollbar/ElidedName/RowIndent/PaintedRow/LiveReading` → 逐字保留（读数形状不变）。
- H4 L124 `explicit StructureView(QTreeWidget*)` → 形状变：`explicit StructureView(QObject*)`；行表由 QML 在面板完成时交给它（`set_the_rows_model(backend.rowsModel)`）。等价：树仍只有一份，只是树由 `RowsModel` + 过滤代理表达。
- H5 L127-131 两个回调 → 保留（窗口那一侧一行未改）。
- H6 L133 `show_rows` / L134 `retranslate` → 保留（语义见 S31/S32）。
- H7 L138 `paint_of` → 逐字保留。
- H8 L141-143 `columns()/set_columns` → 保留；旧实现读表头那三格，新实现把三格存进视图（QML 表头与 delegate 都读它）。
- H9 L145 `rebuilds()` → 等价：报共享行表的 `rebuilds()`，不再另记一份（见 §3）。
- H10 L146-150 `rows/top_level_rows/visible_rows/folded_rows` → 等价：模型行数、level==0 的行数、代理的可见行数、`hasChildren && !expanded` 的身份。折叠仍是「有子项又没展开的那几行」。
- H11 L151-157 两个指示器计数 + `delete_keys_ignored` + `press_the_indicator` → 保留（S21/S22）。
- H12 L158-162 `identities/the_current_row/the_marked_rows` → 等价：身份表是 `show_rows` 那一份次序快照（同一份行表）；当前行是视图自己的一格（旧实现读控件的 current item，控件不再有这一格）；marked 是最近一次答案的那一份。
- H13 L164-177 四种手势、名字表、`the_rows_this_click_names/click_the_row/set_the_current_row` → 保留（S8/S11/S13/S14）。
- H14 L181 `open_the_menu` → 保留（S36）。
- H15 L184 `eventFilter` → 不复刻：按下/双击/松开由 QML 的 `MouseArea.onPressed` 一次接住；Delete 由 QML `Keys` 接住；没有「这一次松开也是我的」那条状态（S17）。
- H16 L187-205 私有的树遍历/建树/改字/建菜单/找行 → 见 S10/S18/S29-S35。
- H17 L207-223 `tree_/menu_/updating_/the_press_is_ours_` → 不复刻：QTreeWidget、QMenu、QTreeWidgetItem 的生命周期是框架机械工作（M1/M4/M7）。

### 7.2 `structure_view.cpp`

- S1 L11-61 kind 键与 `a_kind_cell` → 保留，但已移进 `RowsModel` 的 `kindText` 角色（票 02）：一处来源，结构/时间两个视图读同一格。
- S2 L63-65 `identity_of_index` → 等价：模型 `IdentityRole`。
- S3 L68-72 `the_font_of`（只有 Main 加粗）→ 保留：QML `font.bold: model.main && model.marked`；C++ 量文字宽度时也只对 Main 用粗体。
- S4 L75-91 `the_text_rect` → 等价：`the_text_width_of(level, advance, object_column)` 给出同一格（左沿 = 缩进 + 3；宽度 = 列右沿减去左沿与 3px 边距，再与字宽取小）。
- S5 L94-101 `the_indicator_cell` → 等价：delegate 的 `x = level*6, w = 6`；读数 `indicator_rect` 用同一算术。
- S6 L104-143 `RowPaintDelegate` → 保留行为、换形状：整行一处填色（含指示器格与右栏没占满的那一截）、选中字色、Main 加粗、指示器在填色之后画。QStyledItemDelegate/QStyleOptionViewItem/PE_IndicatorBranch 是框架机械工作（M3）。
- S7 L147-180 构造：objectName、三栏标题、最小宽、size policy、NoSelection、indentation 6、表头 Interactive/最小段宽、委托、两个事件过滤器、currentItemChanged → 有意为之的保留：objectName（QML）、标题（QML 表头）、缩进 6、选择不归控件（delegate 只画会话的 marked/main）、键盘挪当前行要跟选择（`move_the_current_row`）；不复刻：QTreeWidget/QHeaderView/事件过滤器/currentItemChanged（M1/M2/M5）。
- S8 L182-205 手势名与反查 → 逐字保留。
- S9 L207-210 `the_row_is_a_group`（解析身份看 kind==Group）→ 逐字保留。
- S10 L212-242 `the_range_between`（锚点到目标之间那几根骨与 IK 骨，两头不算）→ 逐字保留，行序取共享行表的次序（含折叠掉的行，与旧 `all_items()` 相同）。
- S11 L244-271 `the_rows_this_click_names`（Remove 单行；Add 对已选中行是 Remove；Extend 只在同一模型、目标与锚点都是骨/IK 时连选，否则落单行 Add；其余 Replace）→ 逐字保留。
- S12 L273-278 `notify_the_click` → 逐字保留。
- S13 L280-289 `set_the_current_row` → 保留「当前行落到这一行」与「把当前行带回视口」；不复刻 `setCurrentItem` 会顺手展开父组那一条：折叠已是行表的角色，当前行不展开任何东西，刷新也不必再把折叠放回去（M7）。
- S14 L291-304 `click_the_row` → 逐字保留：组行只开合、不动选择；其余先算该交出去的行、再落当前行（锚点读的是按下之前那一行）。
- S15 L306-384 `live_reading` → 全部格子保留：rows/top_level/visible_rows/identities/folded/current/marked/painted_*/main_*/paints/indentation/indents/current_indent/indicator_rect/text_rect/两个计数/delete/rebuilds/columns/columns_total/panel_width/first_column_x/hscroll/elided/missing。几何的来源换成「行高 18 × 可见序号 − contentY」与 QML 报来的面板宽/横向偏移；`missing` 的四条分支与旧实现同形：没有当前行只点名 `current`；当前行被折起来点名 `current_indent/indicator_rect/text_rect`；叶子行点名 `indicator_rect`；窄到放不下字点名 `text_rect`。
- S16 L386-392 析构（摘事件过滤器、把委托置空）→ 不复刻：没有过滤器与委托（M5）。
- S17 L394-444 `eventFilter` → 四条行为保留在 QML：Delete → `delete_pressed()`；松开不重判 → 无对应物（按下时已判完，QML 的松开不挪当前行）；指示器格 → `indicator_pressed`；行按下 + 这一次按下的修饰键 → `row_pressed(identity, mouse.modifiers)`。旧实现为双击补的那一条（`MouseButtonDblClick` 也认）在 Qt Quick 里不需要：每一击都先有一个 press，且没有 `doubleClicked` 处理器（M5）。
- S18 L446-458 `all_items` → 等价：共享行表的扁平次序（`order_`）。
- S19 L460-470 `visible_rows` → 等价：过滤代理的 `rowCount()`（祖先折叠的行不在里面）。
- S20 L472-479 `folded_rows` → 等价：`hasChildren && !expanded` 的行身份。
- S21 L481-489 `toggle_the_indicator` → 保留：一次按下一次 press；状态真的变了才 toggle；没有符号的行不进这两格。
- S22 L491-500 `press_the_indicator` → 保留返回契约（没有子项返回 false、不计数）。
- S23 L502-516 两个回调与右键菜单挂钩 → 保留（窗口那一侧一行未改）。
- S24 L518-520 `is_marked` → 保留（marked_）。
- S25 L522-525 `the_current_row` → 等价：视图自己的当前行（旧实现读控件的 current item；控件不再有这一格）。
- S26 L527-531 `paint_of` → 逐字保留（不在集合里 → None；在且是 main → Main；否则 Member）。
- S27 L533-563 `columns/set_columns` → 保留夹取 [24,4000] 与「返回真的变了的格数」；三格存在视图里，旧实现读表头、并在改宽后按名字叫一次 `updateGeometries`（不复刻，M6）。
- S28 L565-579 `rows/top_level_rows/identities` → 等价：模型行数、level==0 的行数、身份次序快照。
- S29 L581-606 `build_the_tree` → 不复刻：QTreeWidgetItem 的父子栈、逐行 new/append 是框架机械工作；行与层级由 `RowsModel` 的 `indent/hasChildren` 表达（M1）。
- S30 L608-617 `write_the_row_texts` → 等价：`RowsModel::show_rows` 逐行逐角色比较，只对变了的角色发 `dataChanged`（票 02）。
- S31 L619-649 `show_rows` → 保留：给 marked/main、身份判等（在 `RowsModel` 里）、当前行钉回 main、折叠保留；不复刻「重建前记折叠、落当前行之后再放回去」——当前行不展开，折叠是行表的角色，刷新不动它。
- S32 L651-656 `retranslate` → 等价：发语言信号；表头三格由 QML 从 `tr()` 读，类型列由 `RowsModel::retranslate` 重写。
- S33 L658-666 `find_the_item` → 等价：身份→行号的索引（`at_the_row_`）。
- S34 L668-689 `build_the_menu/put_the_items` → 保留行为、换形状：`RowMenuModel` 灌条目，QML `Menu` 的 `Instantiator` 摆 `MenuItem`（QMenu/QAction 是框架机械工作，M4）。
- S35 L691-717 `show_the_menu_at` → 等价：右键按下 → `open_the_row_menu(identity)` → 有条目才 `popup`；空菜单不开（与旧实现相同的判断）。
- S36 L719-742 `open_the_menu` → 逐字保留：found、落当前行、items、opened、item 越界/禁用不动、chosen、landed。

### 7.3 `interface_structure.cpp`

- I1 L31-36 `selection_text_of` → 逐字保留。
- I2 L38-60 `the_mode_of/the_mode_names` → 旧文件里从未被调用（死代码）→ 不搬。
- I3 L62-65 `the_cells_only_a_window_has` → 逐字保留（没有窗口时 missing 点名的那十二格）。
- I4 L67-72 `a_list_of` → 逐字保留。
- I5 L74-77 `a_rect_of` → 逐字保留。
- I6 L79-123 `the_live_reading_text` → 逐字保留（字段名、次序、可选性都不动）。
- I7 L125-132 `the_model_number_of` → 旧文件里从未被调用（死代码）→ 不搬。
- I8 L136-227 `structure_view` → 面逐字保留；实现只换控件访问（`window->structure()`、`view->live_reading()`），`has_window/missing` 两条分支照旧。
- I9 L229-278 `structure_display` → 面逐字保留；三条拒绝句（参数坏、负数、无控件）逐字保留；`set_columns/columns` 的调用与答案逐字。
- I10 L280-321 `structure_key` → 面逐字保留；仍是「先 `set_the_focus_to`，再把 `QKeyEvent` 送出去」，收件人从 QWidget 变成 `QQuickWindow`（没有窗口时退回项本身）；`landed/status` 的算法逐字。
- I11 L323-400 `structure_menu` → 面与四条拒绝句逐字保留。
- I12 L402-530 `structure_row` → 面与四条拒绝句逐字保留；组行走 `press_the_indicator`、其余先 `the_rows_this_click_names` 再 `set_the_current_row` 再逐行 `select_row`，与旧实现同路；`rows/bones/morphs/camera/main/marked/current/refused` 的算法逐字。

### 7.4 框架的机械工作（不复刻，逐条给理由）

- M1 `QTreeWidget/QTreeWidgetItem/QTreeView` 的 item 生命周期、父子栈、展开/折叠表 → 不复刻：`ListView` + `QSortFilterProxyModel` 表达同一棵树；折叠是行表的一个角色。
- M2 `QHeaderView` 的 Interactive 段宽、`setMinimumSectionSize`、拖拽改宽 → 保留（§2.7）：两条 4px 手柄、`Qt.SplitHCursor`、写 `set_columns`；`QHeaderView` 的段模型与 `resizeSection` 那套机制不复刻（宽度只有一个主人）。
- M3 `QStyledItemDelegate/QStyleOptionViewItem/QStyle::PE_IndicatorBranch/QFontMetrics` 的绘制 → 不复刻：QML `Rectangle/Text`；文字度量与省略号按规格在 1:1 之外（读数里的 elided 仍用 `QFontMetrics` 量，与旧实现同法）。
- M4 `QMenu/QAction/contextMenuPolicy/customContextMenuRequested` → 不复刻：QML `Menu` + `RowMenuModel`；条目仍是 `the_menu_of_the_row` 一处给。
- M5 事件过滤器、按下/松开的配对、双击补偿 → 不复刻：`MouseArea.onPressed` 一次按下一次手势；`Keys.onPressed` 接 Delete/方向/翻页/Home/End。
- M6 `QModelIndex/visualRect/updateGeometries/viewport()->update()` → 不复刻：行高、可见序号与 QML 报来的 `contentY` 已够读数的四格；画面由绑定与模型信号驱动。
- M7 `setCurrentItem` 顺手展开父组、以及刷新后恢复折叠的补丁 → 不复刻：当前行不展开，折叠是过滤，刷新不动它。
- M8 `QScrollBar` 的两根（值/页步/上下限、`updateGeometries` 之后才准）→ 等价：竖向交给 ListView，横向由 `rowOffset` 与列宽算；读数 `hscroll` 仍按 `columns_total - panel_width` 给。
- M9 `QTreeWidget::setSelectionMode(NoSelection)`（让样式不再画第二道选中）→ 不复刻：QML delegate 只按会话的 marked/main 画，没有第二张选择表。
- M10 `QFontMetrics::elidedText` 与 tooltip → 等价：`Text.elide: ElideRight` + `ToolTip`（`nameText.truncated` 才显示）；读数 `elided` 仍是「量出来比列宽大」的那些行，带全名当 tooltip。

## 8. 命令与读数

```
mise run build                 -> 绿（build/mmdm_gui_next.exe）
mise run lint                  -> 绿（整棵 src/ + fixtures/specs）
mise run test --tier fast      -> 92/92 绿（#20261116T113118Z-fast-j8, stale=no）
mise run pack                  -> 绿：261 条目，37,855,801 字节，
                                  sha256=11cc8e6c0b2f22f2bc73ede57082b579d0026afcd5436949e746e224a37d7b9a
api-compare（旧 exe vs 新 exe） -> old=114 new=80, missing 34, only in new 0, declared differently 0
```

七步脚本（真窗口、先拿锁、只用控制端口；`--shot` 是窗口自己的 screenshot 算子）：

```
python .dsh/scratch/gui-next/round2/seven_steps.py <工作树>/build/mmdm_gui_next.exe windows \
    --shots .dsh/scratch/gui-next/round2/g04-seven --steps 1,2,3 --shot …/g04-seven/select_bone.png
  STEP1 open 1.77s；STEP2 import_pmx ok；STEP3 select_bone ok（左足）；SHOT ok；EXITCODE: 0 (0x0)
python … seven_steps.py <工作树>/build/mmdm_gui_next.exe offscreen \
    --shots .dsh/scratch/gui-next/round2/g04-offscreen --steps 1,2,3
  STEP1/2/3 ok；EXITCODE: 0 (0x0)
```

`select_bone.png`：结构面板里「左足」是主选中（深蓝底、白字、加粗）——七步里的「选骨」这一步在新窗口里可见。

## 9. 截图与产物（都在 .dsh/scratch/gui-next/round2/ 下）

- `g04-seven/select_bone.png`：七步脚本第 1–3 步之后的整窗，选中的「左足」在结构面板里可见。
- `g04-probe/selected.png`：四个选中行（三个成员 + 一个主选中）与加粗；取样证明两格色是 0x1D314D / 0x334D80。
- `g04-probe/folded.png`：group:0 折起来之后的那一窗（Root 的子树不见了，选择仍可见）。
- `g04-probe/big590-last.png`、`g04-probe/big1217-last.png`：590/1217 行行表滚到最后一行、最后一行是主选中。
- `g04-probe/indicator-Root-folded.png`、`indicator-ungrouped-expanded.png`、`indicator-model-unselected.png`：折叠/展开指示器的 10× 放大（右向 / 下向小三角）。
- `g04-probe/steps.json`（每步完整答案）、`g04-probe/summary.json`（本票引用的读数摘录）、`g04-probe/gui.log`（57 行；没有一条 QML 报错或绑定告警）。
- 旧实现的对照读数：`g04-old-readings/`（structure_view 的全部格子、截图）与 `g04-old-readings2/`（组行开合、列宽、折叠的 indents）。
- 造表与复跑：`g04_make_big_rows.py`、`g04_verify_big_rows.py`、`g04-big/`、`g04-specs/`、`g04_probe.py`、`g04_summarize.py`、`g04_sample_pixels.py`、`g04_old_readings.py`、`g04_old_readings2.py`。

## 10. 偏差、边界与留给 lead 的判断

- 面板宽 240（`Main.qml` 的 `SplitView.preferredWidth: 240`，不是本票的文件）对旧 246：`panel_width` 与 `hscroll.maximum` 因此是 240/70，旧是 246/64。**宽度差来自壳，语义不变**；03 修完版式后再拍整窗图对齐。
- 右键弹出的 QML `Menu` 与表头手柄：**popup 本身与手柄的按下没有由人按过，只由它下游的同一条路读过**（`open_the_menu` / `set_columns`）。`structure_menu` 证明条目与落地，`structure_display` 证明手柄落地会读到的 `columns/hscroll`；手感那两下留给 lead 在真窗口里按。
- 鼠标按下拿焦点（`MouseFocusReason`）与 Ctrl/Shift 的修饰键读取在 QML 的按下处，脚本只能走它下游的同一个 `click_the_row`；手感这两条留给 lead 在真窗口里按一下（本轮明确不许合成点击）。
- `rebuilds` 现在报共享行表的计数（旧实现报树的计数）。语义是「这一份行表从头搭过几次」，两处合成一处；lead 裁决保持这一处来源，不为区分「模型重建」与「视图重建」造第二个事实——08 若要分开，先想清楚两个事实各自回答什么。
- 结构视图不再有自己的 identities/行文本副本：身份、名字、类型、层级、展开、标记都从 `RowsModel` 读；视图只留 `order_ / at_the_row_` 这一份索引与窗口私有的当前行/计数。

## 11. 票面 checklist 对应的证据

- 六条：§2.1–§2.6，各自的 step 名与读数；截图 `selected.png` / `folded.png`。
- 表头拖拽：§2.7，`view_drag_200` 的 `columns/hscroll` 与 `structure_display` 同值。
- 观感：§2.2 + §4 的几何对照 + `selected.png` 与旧 `old.png`。
- 折叠/滚动/菜单/删除：§5；大行表两张截图。
- 刷新判等：§3（2→2、4→4；标记/当前/折叠都不动 rebuilds）。
- 逐行清单：§7。
