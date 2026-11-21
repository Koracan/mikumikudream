# 04b: 结构树的左右键归树自己

**What to build:** 旧树是一棵 `QTreeWidget`，左右键由 `QTreeView` 的默认键处理吃掉（折叠/展开、进第一个子行、回父行）；新树换成 `ListView` 之后这两颗键没有人接，落到 07 的按键表上，变成「退一帧/进一帧」——焦点在结构视图里按左右，画面静默地改帧。这一张票让树自己接住左右，帧号不再动。

**Status:** resolved

- [x] 结构树接住 `left` / `right`：右展开、已展开进第一个子行；左收起、已收起回父行（与旧 `QTreeView` 的默认键处理逐条对齐）
- [x] 两颗键不再落到帧上：焦点在树里按左右，帧号不变，折叠/展开真的发生
- [x] 旧 exe、修前、修后三段读数并排，脚本可复跑
- [x] 没有新增命名项：`window_focus widget='mmdm_structure_tree'` 就是已经注册的那一件

分支 `gui-next/04b-the-tree-answers-left-and-right`（从 `db4c0dd3` 起，main 已带 07），代码提交 `b85967a7`。

## 1. 旧树的行为从哪里来

旧 `src/gui/structure_view.cpp` 的 `eventFilter`（L394-444）只接三种事：Delete（接住、什么也不删）、按下/松开（选择手势）、符号格（开合）；左右键它一个字都没写，交给 `QTreeView::keyPressEvent` 的默认处理。旧 `src/gui/window.cpp` 的键入口分两半（L1100 起）：在焦点之前只拿走字母、空格、Escape、Return；左右这样的命名键先给焦点控件，控件不用才落到 `keyPressEvent` 的按键表（`left` → `step_back_one`，`right` → `step_forward_one`）。所以旧树里左右被 QTreeView 吃掉、帧不动；QTreeView 自己没什么可做时（例如最上层已收起的行再按左），键才落到步帧上。

旧 exe 的读数把这件事量出来了：`left` 在收起的最上层行上，树不接，落到 `step_frame`，帧 12→11（见下表 step 4）。

## 2. 改了什么

- `StructurePanel.qml`：键处理收成一个 `handle_the_key(event)`；`ListView` 的 `Keys.onPressed` 调它，每个行 delegate 的 `Keys.onPressed` 也调它。`Left` → `panel.view.left_pressed()`，`Right` → `panel.view.right_pressed()`，两者无论树有没有动作都 `event.accepted = true`（帧永远看不到这两颗键）。
- 行为（C++ `StructureView::right_pressed/left_pressed`，与 QTreeView 的 `keyPressEvent` 对齐）：
  - `right`：有子项且收起 → 展开；有子项且已展开 → 当前行落到第一个子行（可见序号的下一行，缩进必须更深），非组行顺带按一次 Replace 选择（旧 `currentItemChanged` 的那条路）；叶子什么都不做。
  - `left`：有子项且展开 → 收起；否则回父行（往上找第一条缩进更浅的可见行）；最上层已收起 → 什么都不做。
  - 键盘开合不动 `indicator_presses` / `indicator_toggles`：那两格只数指针按在符号格上的次数。
- 行 delegate 也接键，是因为模型展开时**行会拿到 active focus**（观测到的：展开后窗口的 active focus item 是一枚 240×18 的行项，ListView 的 `Keys` 就不再收到键）。行与视图共用同一个 `handle_the_key`，所以焦点落在行上时左右、Delete、上下、翻页仍然按树的意思走。这是本票新发现的一处旧行为差异，不是左右键独有的。

## 3. 读数（同一段脚本，三跑并排）

脚本：`.dsh/scratch/gui-next/round2/left_right.py <exe> --out <dir>`，外面套 `with_window_lock.py`；它开一扇真窗口，导入 content-rich.pmx、加载 append-keys.vmd、`set_frame 12`、`window_focus widget='mmdm_structure_tree'`，然后按 `right,right,left,left,right,left,right`，每按一次读 `structure_view` 与 `state`。三段读数在 `.dsh/scratch/gui-next/round2/` 下的 `lr-old/`、`lr-prefix/`、`lr-new/`。

| step | key | 旧 exe（QTreeWidget） | 修前的新树（07 的键表） | 修后 |
| --- | --- | --- | --- | --- |
| 0 | (none) | frame 12，folded []，28 行 | frame 12，folded []，28 行 | frame 12，folded []，28 行 |
| 1 | right | 12，[]，28 | 13，[]，28（landed step_frame） | 12，[]，28 |
| 2 | right | 12，[]，28 | 14，[]，28（landed step_frame） | 12，[]，28 |
| 3 | left | 12，[model:0]，2 | 13，[]，28（landed step_frame） | 12，[model:0]，2 |
| 4 | left | **11**，[model:0]，2（landed step_frame） | 12，[]，28（landed step_frame） | **12**，[model:0]，2 |
| 5 | right | 11，[]，28 | 13，[]，28（landed step_frame） | 12，[]，28 |
| 6 | left | 11，[model:0]，2 | 12，[]，28（landed step_frame） | 12，[model:0]，2 |
| 7 | right | 11，[]，28 | 13，[]，28（landed step_frame） | 12，[]，28 |

- 修前：每一颗左右都 `landed=step_frame`，帧一路走；一次折叠都没发生。
- 修后：七颗键 `landed=""`（都被树接住），帧一直是 12；`left` 真的收起（`folded=[model:0]`、可见 2 行），`right` 真的展开（`folded=[]`、可见 28 行）。
- 旧 exe 与修后在三处开合上一致（step 3/5/6/7）；step 4 的差是**旧树的漏**：最上层已收起再按左，QTreeView 无事可做，键落到步帧；新树把这颗键也接住，所以帧不动。这正是本票要的「不许再落到帧上」。
- `current` 七步都读 `model:0`：旧 `show_rows` 与新的 `show_rows` 都会在刷新时把当前行钉回会话的主行（这是既有行为，不是本票改的），所以右进子行、左回父行这两步在读数里看不到当前行的位移；代码里它们落在 `set_the_current_row` 上。要让「进第一个子行」在读数里留下来，得先让会话的主行不是 `model:0`——那不在本票的写面里。

## 4. 复跑与验收

```
mise run build                                  -> 绿
mise run lint                                   -> 绿
mise run test --tier fast                       -> 92/92 绿（#20261116T151235Z-fast-j8, stale=no）
api-compare（旧 exe vs 新 exe）                  -> old=114 new=100, missing 14, only in new 0, declared differently 0
seven_steps.py <exe> windows --shots <dir>      -> STEP1..7，EXITCODE: 0 (0x0)
```

七步脚本按 lead 给的命令跑，没有再套 `with_window_lock.py`（它自己上锁）。

## 5. 改动的文件

- `src/gui_next/qml/StructurePanel.qml`：键处理收成 `handle_the_key`，视图与行 delegate 共用；左右进 C++。
- `src/gui_next/structure_view.h`：`left_pressed()` / `right_pressed()` 两个入口。
- `src/gui_next/structure_view.cpp`：两棵键的动作（展开/收起/第一个子行/父行），开合不动两个指示器计数。

只动了这三件，没有碰 `viewport`、`properties`、`time_view`、`keymap`、`window`、`Main.qml`、`src/gui/**`、`test/**`。

## 6. 留给 lead 的两句话

- 旧树在「没有动作」的左键上会漏到步帧（step 4 的 12→11）；新树按本票要求把左右一律接住，所以这一步与旧树**故意不同**。
- 行会在展开后拿到 active focus，是这次读数暴露的既有行为；行 delegate 的 `Keys` 入口把它接回树。如果 07/08 想统一「哪个控件持有键盘」，这条可以作为下一张票的入口。
