# 17: 时间视图不再每一拍重建每一个格子

**What to build:** 一拍里行集合与可见范围没变时，不重建格子、不复制整份行；格子按身份比对，不再每次现造一份字符串。换行过滤档、换当前模型、行集合真的变了的时候才重建。

**Blocked by:** 16

**Status:** resolved

- [x] 暂停且不换帧的一拍：格子重建次数为 0（读数可判，不是看秒表）
- [x] 换一次行过滤档：格子重建恰好一次
- [x] 换当前模型：格子重建恰好一次，重建后的可见行全部属于新模型
- [x] 画面逐像素相同：加键、删键、换档三种情形下时间视图的像素与改前一致
- [x] 键总数翻倍时，一拍的格子重建次数不随之增长（同一次跑内两臂之差）
- [x] 满帧样本上 `one_beat_occupancy` 的一拍占用下降（只记，不判）

## 今天的样子

`TimeView::tick` 每显示帧末尾调 `sync_view()`（`src/gui/time_view.cpp:752` → `909`），`set_rows` 复制整份行并 `rebuild_cells`，`set_view` 再 `rebuild_cells` 一遍；每个键造一个带 `std::string identity` 的格子（`time_view.h:48-52`、`time_view.cpp:177-192`）；`paintEvent` 再对每格做 O(行数) 次现造字符串再比较（`time_view.cpp:313-330`、`235-242`）。代价与键总数成正比，且每显示帧付两遍。

## 判不了什么

- 本票不判"手感的顺滑"；它判的是每拍做没做那件不该做的事。
- 行模型本身的排序（`src/session/row_model.cpp:39-61,99-113,416`）不在每拍路上，不在本票。

## Comments

### 做了什么

- 格子不再是"一份身份字符串 + 一个算好的 x"，而是"哪一可见行（下标进 `visible_` 的槽位）+ 哪一帧"；x 由帧号按此刻的缩放与滚动现算。于是：滚动、缩放、跟页都不重建格子；画一个菱形不再造字符串去比对身份，而是直接按槽位算 y；`cell_of` / `visible_cells` 同样只比整数。
- `TimeGrid::set_rows(rows, visible, revision)`：同一版就一份行也不复制、一个格子也不重建；`set_view` / `set_range` / `set_selection` 只有真的画得不一样时才 `update()`（暂停的一拍因此连一次重画都不发生）。
- 那一版从哪来：`TimeView::rebuild_rows` 只在行模型的三个来源动过时才重拼行模型（会话指针、模型号、`TimelineSession::edit_version()`），`choose_visible_rows` 只在行模型或选中的那几行动过时重算、并且只有算出来的可见行组真的不同才让这一版长一格。没有新增平行状态格：那几个格是这一个记忆化计算的键，答案只有一处（`rows_` + `visible_`）。
- 读数长出三格：`cell_rebuilds`（格子表重建了几次）、`cells_built`（那些重建一共造了多少个格子）、`grid`（格子控件在整窗图里的那一块：x/y/width/height）。前两格是累计账（像上传账那样），两次读数相减才是这一拍 / 这一次的答案；第三格让"裁下时间视图那一块像素"成为可能。
- 05 / 06 已经作答的那几格没有第二份：模型维度只是行模型来源里的一格；祖先链仍然只有 `row_indices_with_ancestors`。

### 判据在哪

`tests/test_263_the_time_view_stops_rebuilding_its_cells_every_beat.py`（一条真窗口跑完整串，七条用例），并在 `tests/window_ledger.py` 登记了两格（一台窗口的冷启预算 + 宿主类别）。期望值全部来自产品另一条读数或盘上的字节：

- 一、暂停那一拍：等产品自报的 `beat_count` 真的走过 3 拍（泵的是 `flush`，它自己是一条读数，不碰时间视图），那 3 拍里 `cell_rebuilds` 与 `cells_built` 的差都是 0；"走过 3 拍"本身也是断言，否则这个 0 是"零拍"的 0。
- 二、换一次行过滤档：两次读数的 `identities` 必须不同（档真的换出了别的行），且 `cell_rebuilds` 恰好 +1；换回来再 +1。
- 三、换一次当前模型：两模型工程里 `select_bone(index=1, model=1)`，`cell_rebuilds` 恰好 +1，且重建后每一行都以 `model:1` 起头（换之前一行都不是）。
- 四、像素：加键 / 删键 / 换档各一次往返。每次抓一张整窗图，按读数的 `grid` 矩形裁出时间视图那一块：改动那一下必须变（正控），撤销（换档则是换回来）之后必须与改动之前逐字节相同。
- 五、键总数翻倍：同一台窗口里两臂（每轨 4 键 / 8 键，同一帧域 0..30），行模型的骨行 `key_frames` 数为 32 / 64（恰好 2 倍，由判据自己核），各走 5 拍：`cell_rebuilds` 与 `cells_built` 每拍都是 0 且两臂之差为 0；同一跑里 `cells_total` 4 / 8，说明两臂真的不是同一份。

### 先红后绿（三份原始输出）

一、红：判据先立，产品还没有那两笔账（`build/test-results/20261027T135737Z-pattern-j3.txt`，exe 是订票之前那一份，读数里 `stale=yes`）。

    counts: cases=7 passed=0 failed=7 errored=0 skipped=0 unknown=0 => not green
    [FAIL] ...test_a_filter_change_and_back_leaves_the_same_picture: AssertionError: the picture before the filter
    change: the time view reading carries no grid rectangle at all (None): the pixels of that panel cannot be cut
    out of the window picture without it
    [FAIL] ...test_a_paused_beat_rebuilds_no_cell_at_all: AssertionError: the paused beat: the time view reading
    carries no 'cell_rebuilds' counter (it reads None); ... : null
    （其余五条同形：换档 / 换模型 / 两臂各点名缺 `cell_rebuilds`，加键 / 删键点名缺 `grid`）

二、红：只加读数、行为一个字节不改（`build/test-results/20261027T140047Z-pattern-j3.txt`）。

    [T263] paused: 3 beat(s) walked in 3 pump(s) (2 -> 5); cell_rebuilds 62 -> 134, cells_built 306 -> 954
    [T263] the filter switch: rows 1 -> 24, cell_rebuilds 142 -> 164, cells_built 1026 -> 1476
    [T263] the model switch: 1 row(s) on 0 -> 3 row(s) on 1, cell_rebuilds 794 -> 822, cells_built 10336 -> 10420
    [T263] one beat, two arms in one window: keys 32 -> 64 (x2.00); cell_rebuilds/beat 40 vs 40,
           cells_built/beat 160 vs 320; the visible cells stand at 4 vs 8
    counts: cases=7 passed=3 failed=4 errored=0 skipped=0 unknown=0 => not green
    [FAIL] ...: 72 != 0 : a paused beat that changes no frame rebuilt the cell list 72 time(s)
    [FAIL] ...: 22 != 1 : one row filter switch rebuilt the cell list 22 time(s), and one switch that really
           changes the visible rows is one rebuild
    [FAIL] ...: 28 != 1 : moving the current model to model 1 rebuilt the cell list 28 time(s), and one switch
           is one rebuild
    [FAIL] ...: + [0, 0] : one beat rebuilt the cell list 40 time(s) on the arm with 32 key(s) and 40 time(s)
           on the arm with 64 key(s): the work one beat does follows the motion's size

这一份里三条像素往返已经绿：旧产品的画面本来就是对的，它们因此在缓存这一改动上充当正控。

三、绿：`build/test-results/20261027T140338Z-pattern-j3.txt`（同一个模块、同一台窗口）。

    [T263] the premise: 8 bone(s) in 構造グループ, arms few=32 keys many=64 keys (per track 4 / 8)
    [T263] paused: 3 beat(s) walked in 3 pump(s) (3 -> 6); cell_rebuilds 5 -> 5, cells_built 9 -> 9
    [T263] the filter switch: rows 1 -> 24, cell_rebuilds 5 -> 6, cells_built 9 -> 36
    [T263] the model switch: 1 row(s) on 0 -> 3 row(s) on 1, cell_rebuilds 18 -> 19, cells_built 195 -> 198
    [T263] one beat, two arms in one window: keys 32 -> 64 (x2.00); cell_rebuilds/beat 0 vs 0,
           cells_built/beat 0 vs 0; the visible cells stand at 4 vs 8
    [T263] a key added and undone: 374256 byte(s) of grid pixels; the change moved yes, the way back is byte
           for byte the same
    [T263] a key deleted and undone: ...（同上）
    [T263] the row filter changed and changed back: ...（同上）
    counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green

同一个 exe 上的相邻面（`test_194` / `test_204` / `test_212` / `test_214` / `test_185` / `test_198` / `test_253`）：
`counts: cases=102 passed=102 failed=0 ...`。提交之后（钩子按仓库的 clang-format 重排过 `time_view.cpp`）照那份源码重建、
再把本项目与这七个模块一起跑一遍：`build/test-results/20261027T141236Z-pattern-j3.txt`，
`counts: cases=109 passed=109 failed=0 errored=0 skipped=0 unknown=0 => green`（`stale=no`、分支 `e17`）。

### 满帧样本（只记，不判）

`mise run bench --no-build -- --label t17` → `build/bench-results/20261027T141019Z-t17.txt`（13 items measured、0 void、0 invalid、`[RUN] ... elapsed=224.604s`）。`one_beat_occupancy` 的两臂（light 15038 键 / dense 1481552 键，同一台真显示窗口）：

- 一拍（四格之和）：light pass1/pass2 = 4.534 / 4.251 ms，dense pass1/pass2 = 4.292 / 4.324 ms，两臂之差 -0.243 ms（dense 反而略快，是同臂两遍之间的抖动那一量级）。
- 四相位逐格见文件；`calls_per_beat` 仍是两臂两遍各 1.0。
- 时间视图那一格：`cells_total` = 73 / 7192，与 16 号逐格相同（格子还在，停掉的是"每一拍把它们造一遍"）。

结论只记一句：这四格没有下降，也不该下降 —— 16 号已经量出那四格里没有一笔与键总数成正比，格子重建发生在显示帧同步那一段、不在那四个计时器的射程里。本票拿掉的那笔活在计数里看得见（同一台窗口的 `cell_rebuilds` / `cells_built`：72 → 0 / 3 拍、每拍 32 与 64 → 0 与 0），在秒表上看不见。

### 本票自己判不了什么

- 不判"顺不顺"，也不判一拍多快：时长只进 bench，绝对毫秒只记不判。
- `cell_rebuilds` / `cells_built` 是控件建起来以来的累计账：一次读数的绝对值不是"这一拍"的答案，两次相减才是（本模块就是这么读的）。
- 格子不重建 ≠ 一次重画都没有：游标那一帧换了仍然重画（竖线与菱形的位置），画一次是 O(格子数) 的整数算术、不新造格子、不造字符串。把重画也降到 0 不是本票的题面。
- 两臂的键总数是 32 / 64（8 骨的小样机）：真资产上 98.5 倍的那一档只有 bench 的 `cells_total` 那一格在看，它不在测试里。
- 判据看不出"重建得像不像"：它只看次数与格子数，一次"重建了 1 次但造错了格子"要由第四条像素往返接住。

### 越界与跨票

- 产品只动 `src/gui/time_view.{h,cpp}`（+134 / -66 行，`time_view.cpp` 1209 → 1243 行）；判据新增一个模块，另在 `tests/window_ledger.py` 登记两格。
- 没有第二份祖先链、没有第二份行身份：06 号的 `row_indices_with_ancestors(rows, identities)` 与 05 号那一格当前模型照用。
- 18 号（节拍不再重建能留住的东西）接着动常驻那一拍自己的四相位与装配：本票只动时间视图这一位读者。
- 要拍板的两点：
  1. 第四条"像素与改前一致"在判据里没法拿"改之前的那一份产品"当参照（测试里没有第二份二进制）。本模块把它判成"改动 → 撤销 / 换回来之后逐字节相同"，正控是"改动那一下像素真的变了"。这是同一个事故的另一面（缓存没失效 ⇒ 画面停在旧字节上），也是这一条唯一能自动化的一形。
  2. 暂停那一拍要的驻留节拍只在真的物理步进器下才走：`--profile none` 的空步进器世界里"世界站在游标上"不成立，一拍都不来。所以这台窗口不点 `--profile`，用默认档；这一点写在这里，是因为它决定了那一格判据的前提。
