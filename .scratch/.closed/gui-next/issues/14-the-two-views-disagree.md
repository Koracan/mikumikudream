# 14: 时间视图与结构视图对不上

**What to build:** 结构视图选中的是 #119 ﾈｸﾀｲ I K，时间视图却还停在旧的三行（`#1 Tda式ミク・アペンド`、`ungrouped`、`左足`）。两处必须说同一件事。

**Evidence:** 用户截图：结构视图列表 20+ 行、选中行高亮在 #119；时间视图行区只有三行，且第一行是模型根行。筛选是「选中的行」。

**Blocked by:** —

**Status:** resolved

- [x] 一条读数说清现状：选中 #119 之后同一时刻读 `structure_view` 与 `time_view`，两个答案的行集合逐行列出，指出哪一行是旧的。
- [x] 找到「时间视图的行什么时候重算」那处，修到选中变化后立即一致（不是等下一次别的刷新）。
- [x] 修完同一条读数：两边行集合相同（或者差异能由各自的筛选规则解释，并在票面写清规则）。
- [x] 三个筛选（选中的行 / 有键的行 / 全部行）各一条读数。

## 提示（不构成结论）

- 投影的派发表里 `rows` 那一格什么时候算「动了」：选中行变了但行表没变时，时间视图若只在行表变化时重算，就会停在旧行集。
- `time_view` 的行来自 `the_timeline_rows(projection)`，筛选决定取哪些——筛选用的是**这一刻**的选中行，还是上一次发布时的？

## Answer

修在 `src/gui/window.cpp` 的 `MainWindow::publish_the_projection`。

原来：派发表按顺序走，每一格「动了没有」都拿 `published_` 去问，而走在前面的一格已经把 `published_` 写成了新值。`rows` 那一格在选中行变化时先跑，把 `published_.rows`/`marked`/`main` 写成新的；随后 `timeline` 那一格问 `the_playhead_moved(published_, now)`，里面含的 `the_rows_moved` 已经看不出选中行动过——它只在行表、帧域、游标、播放这几格里有一格动了时才被告诉。于是「选中行变了、行表没变、游标也没动」的那一次发布，时间视图收不到，停在行表上一次变化时（连同那一次的选中行）的那一组行；要等下一次行表或游标变化才追上。这就是票面里「结构视图选中 #119、时间视图还是三行旧行」的样子。

现在：每一格的问题先对同一份「上一次发布」的记录全部问完，再依次告诉场景；`tell_the_timeline` 不再重复写 `rows`/`marked`/`main`（那三个格归 `rows` 那一格写）。时间视图重算的时机因此是「它的任何一格输入变了」：行表、选中行、main 行、帧域、游标、播放。筛选用的是这一次发布里的 `now.marked`/`now.main`（`set_marked(now.marked, now.main)` 紧接 `show_rows(the_timeline_rows(now), ...)`），不是上一次发布留下的。

### 读数怎么取的

一个真窗口，七步走通：`python .scratch/gui-next/harness/window.py walk build/mmdm_gui.exe` 七个 STEP 全 ok，窗口自己的 `screenshot` 写出 373169 字节，EXITCODE 0。worktree 里要带 `MMDM_QT_ROOT`（`window.py` 的 Qt 回退读不到链接工作树的 `.git`，那是文件不是目录）。

场景：`add_model assets/fixtures/content-rich.pmx` + `open_motion assets/fixtures/append-keys.vmd`，行模型 28 行，其中 IK 行只有一条 `ik:5` 左足ＩＫ（票面 #119 ﾈｸﾀｲ I K 的对应物）。先 `structure_row row='bone:2'`（左ひざ）、`set_frame frame=12`，再 `structure_row row='ik:5'` 点中 IK 行（该行的点击把 `bone:5` 左足ＩＫ 选进集合）。两个读数在同一段脚本里背靠背读，中间没有任何会改会话的调用。

### 修之前（同一条读数）

```
structure_view: rows=28  painted_identities=['bone:5']  marked=['bone:5']  main_identity='bone:5'
time_view:      filter=selected  rows=3  drawn=['model:0', 'group:ungrouped', 'bone:2']
```

时间视图逐行：

1. `model:0` #1 内容豊富 —— 对：模型根行，也是选中行的祖先。
2. `group:ungrouped` ungrouped —— 对：祖先。
3. `bone:2` 左ひざ —— 旧行：这一刻结构视图选中的是 `bone:5` 左足ＩＫ，`bone:2` 是上一次选中的行。

### 修之后（同一条读数）

```
structure_view: rows=28  painted_identities=['bone:5']  marked=['bone:5']  main_identity='bone:5'
time_view:      filter=selected  rows=3  drawn=['model:0', 'group:ungrouped', 'bone:5']
```

时间视图逐行：

1. `model:0` #1 内容豊富 —— 模型根行。
2. `group:ungrouped` ungrouped —— 选中行挂在其下的组。
3. `bone:5` 左足ＩＫ —— 就是结构视图此刻选中的那一行。

真窗口截图（窗口自己的 `screenshot`，2560x1600）同一时刻也是这三行，第三行「左足ＩＫ」在结构视图里高亮、在时间视图里高亮。

### 三个筛选（同一窗口、同一选中行 `bone:5`）

选中的行：`rows=3`，`['model:0', 'group:ungrouped', 'bone:5']`（上面那条）。

有键的行：`rows=5`，`['model:0', 'group:ungrouped', 'bone:5', 'bone:7', 'bone:8']`。其中 `model:0`、`group:ungrouped` 的键是它们下面那些键的合计（`key_frames=[0, 20]`），`bone:7` 回転付与子 与 `bone:8` 移動付与子 自己有 `[0, 20]` 的键，`bone:5` 自己一帧键也没有，它在这里只是因为它是被选中的那一行。

全部行：`rows=28`，与 `structure_view` 的 `identities` 逐行相同、同序：

```
camera:0, model:0, group:0, bone:0, group:1, group:ungrouped, bone:1, bone:2, bone:3, bone:4,
bone:5, bone:6, bone:7, bone:8, bone:9, bone:10, bone:11, bone:12, bone:13, bone:14, bone:15,
group:morph.system, group:morph.eyebrow, group:morph.eye, group:morph.mouth, group:morph.other,
morph:0, ik:5
```

### 两处各自的规则

两处读同一份行模型（28 行），筛选只决定时间视图取其中哪些：

- `structure_view` 的行：行模型的每一行，与筛选无关。
- 时间视图「选中的行」：选中的那几行，加上每一行自己的 parent 链（顶端总是 `model:0`，所以模型根行总在）；没有选中行时取 main 行。
- 时间视图「有键的行」：自己那一格有键的行（组行与模型行按它们下面的键算），加上被选中的那一行；不带祖先链。
- 时间视图「全部行」：行模型的每一行。

三档里只有「全部行」与结构视图的行集合相同；另两档的差异都由上面的规则解释，不是两边在说两件事。
