# 06: 把"一拍落两格"那条判据稳住，稳不住就删

**What to build:** `tests/test_174_the_beat_hands_over_and_draws_in_two_cells.py` 不稳定：它判的是"上传与绘制那一格每一拍恰好被记一次"，实测会读到 10 次对 9 拍（多出来一次）。它在**本批之前的提交上也会红**（`c5cc5105`，隔离跑 5 次红 2 次），在本批之后的提交上同样红 2 次 —— 不是这一批带进来的，但"测试本身不稳定比缺覆盖更差"，所以要么让它确定性地绿，要么把那一条删掉。

**证据（已测得的原样读数）**

- 本批之后（`9148290c`），隔离跑 5 次：`green / red(2) / red(2) / green / green`。
- 本批之前（`c5cc5105`）：`green / red(2) / green / red(2) / green`。
- 红时原话：`the display window: the upload-and-draw cell (viewport_beat_upload_and_draw) recorded 10 call(s) while the beat ran 9 time(s): that cell holds the upload and the drawing, never the hand-over`。

**Status:** resolved

- [x] 先说清根因：那一次多出来的记账是产品真的多画/多重传了一帧，还是这一格把别的东西也记进去了（读产品那一份账与它的相位表，不许猜）
- [x] 若根因是产品的真事（多画一帧），就地修产品并在票里说清；若是判据的口径问题，改成判"这件真事"而不是判一个会抖的总数
- [x] 稳定判据的证明：隔离跑 **20 次全绿**，并且**带负载再跑 5 次全绿**（例如 `--pattern 'test_101*|test_174*' -j 14`，`test_101` 那条要跑两百多秒，正好当负载）
- [x] 判据仍然能为它存在的那个理由变红：给出一个产品级反证（把交接的记账塞进那一格、或让那一拍多记一次），红里要能点名
- [x] 若做不到上面两条，就删掉那条判据（模块只留稳定那部分），并在票里写清"删掉的是什么、因此少了哪一面的覆盖、为什么稳不住"
- [x] 不许用"睡一会儿"冒充稳定：任何等待都要等在产品自报的读数上

这一版准则（§0.2：一条判据的结论不许取决于这台机器当时怎么排事件）换了落法：第三条那 20 次隔离 + 5 次带负载不再执行 —— 它判的那个数随"读落在哪一刻"变，判据已删；理由与读数在 Comments 2 与 4。

## Comments

### 1. 根因：那一格记的是"这一拍之后的那次画"，不是"这一拍"

`viewport_beat_upload_and_draw` 不是一拍一记，而是**这一拍交下去之后的那一次画**记一次：
`MainWindow::hand_over_the_beat()` 先 `Viewport::arm_beat_present()` 立一个"待画"的标记，真正记账在
`Viewport::render()` 里那个 `PhaseTimer`。拍与画在同一个线程（临时打印里两边线程号相同，275916），
同一份账由同一个事件循环轮流推进 —— 所以"读相位的那一刻"与"那一拍的画"之间只隔一个回合。

临时打印（已撤掉）在 `9a5aa395` 的产品上读到的原样一段：

```
[PROBE-ARM]    n=3 beats=3 hand_over=2 upload=2
[PROBE-RENDER] n=6 beats=0 hand_over=0 upload=0      <- 账在这里被清零
[PROBE-ARM]    n=4 beats=1 hand_over=0 upload=1      <- 上一份账的那一笔记进了新账
```

多出来的那一次**不是产品多画或多重传了一帧**（每次举手正好换一次画，1:1）：`phase_totals_reset()`
（`open_model` / `open_motion` / `open_project` 各一次）把九格清零，却没有把"已经交下去、还没画出去"的那一笔
一起丢掉，于是下一次画把上一份账里的那一笔记进了新账，从此永久 +1。同一段打印也解释了另一头的读数
（`upload = beats - 1`）：读的那一刻最后一拍的画还在队列里 —— 那不是错，是"先交、后画"这件事本身。

用产品自己的读数（`phases` 的一次连接读 400 次，同一台窗口）量到的形状：`upload > beats` 0 次、
`upload = beats - 1` 85 次、`hand_over != beats` 0 次、`assembly != beats` 0 次。

### 2. 按新准则删掉那一句，不修好留着

删的是 `two_cells_problems()` 里的这一句：

```python
if upload > beats:   # "that cell holds the upload and the drawing, never the hand-over"
```

它判的那一面是"上传+画那一格没有把交接吞进去"，形状是"那一格的总数不超过拍数"。它站不住：

- 它判的是一个**随"读落在哪一刻"变的总数**。这一格的记账天然晚一拍（交下去只是排队重画），同一个正确的产品
  会读到 `beats`、也会读到 `beats - 1`（400 次连读里 85 次）；上限那一侧只是恰好没在那几次里撞上。
  判一个由交错决定的总数，就是让判据的结论取决于机器当时怎么排事件（§0.2 / §6）。
- 主问答不出（产品换一种同样正确的写法，它还绿吗）。一个合法改动——**一拍里画两趟**（骨骼叠加层/手柄再画一遍到
  同一张目标，或前向+延迟两趟）——仍然只装"上传与画"，却会让这一格一拍记两次，判据红、产品没错；把这一格记在
  "重交那一批"的那次画上（窗口像素变了要重传，这是产品今天就在做的事）同样红。
- 红里那句 "with the hand-overs in it, it would be charged more often than there are beats" 把"多出来的一拍"
  一律说成交接被吞了，而实测那一次是上一份账的余数：判据说不清它判到的到底是什么。

**因此少了哪一面覆盖**：今天没有任何判据看着"真画了的那个窗口上，上传+画那一格不会比拍数多"。离屏那一臂仍然
判得住反方向（一个像素都没画的宿主上这一格必须是 0：交接若被塞进这一格，那里立刻红），所以丢的是**真显示那一臂
的上限**：产品若"一拍里把同一批重复上传/重画"或"把交接的那一笔记进这一格"，这一条不再有人看着。重新立的条件：
产品自己报出"这一次画是哪一拍的画"这种**身份**（而不是总数），那就能判到名字上。

### 3. 顺手删掉的两样（同一个病：判形状，不判事实）

- `PHASE_CELLS = 9`（"相位账从八格变成九格"）：§0.3 点的那种形状，一个"读数有几格"的常数；它从来没有被任何
  用例用过。
- 名单那一半（`declared_phase_names()` / `phase_name_list_problems()` / `DECLARED_PHASE_TABLE` /
  `run_cli` 那个 import）：模块 docstring 说它判"四份 Python 侧的相位名表与产品声明逐字同一组"，实际没有一条
  用例调用它（那份对账今天由 test_102 与 test_133 各自判一次）。docstring 因此改成只说它真判的两样：各格被记了
  几次、以及那个宿主到底画了没有。

### 4. 读数（先红 → 修 → 删 → 剩下的稳）

先红：未修的产品 `9a5aa395`，`mise run test --pattern 'test_174*' --no-build -j 5` 隔离跑 9 次。

| 趟 | beats | hand_over | upload | 判 |
|----|-------|-----------|--------|----|
| 1 | 11 | 11 | 11 | 绿 |
| 2 | 9 | 9 | 9 | 绿 |
| 3 | 11 | 11 | **12** | **红** |
| 4 | 11 | 11 | **12** | **红** |
| 5 | 11 | 11 | 10 | 绿 |
| 6 | 9 | 9 | 9 | 绿 |
| 7 | 9 | 9 | 9 | 绿 |
| 8 | 9 | 9 | 9 | 绿 |
| 9 | 11 | 11 | 11 | 绿 |

红原话（原样，两条用例都红，因为反证那条以正控为前提）：

```
[FAIL] ...TheBeatHandsOverAndDrawsInTwoCellsTest.test_the_two_cells_hold_one_thing_each:
the display window: the upload-and-draw cell (viewport_beat_upload_and_draw) recorded 12 call(s) while the
beat ran 11 time(s): that cell holds the upload and the drawing, never the hand-over (with the hand-overs
in it, it would be charged more often than there are beats)
```

票面原来记的"10 次对 9 拍"是同一个形状。

修产品之后（仍是同一条判据、未删）：隔离跑 20 次，20 趟都是 `upload = hand_over = beats`
（7/8/8/8/8/9/9/9/10/10/10/10/11/11/11/11/11/11/11/13 拍），20 绿 —— 上面那个 +1 不再出现。

删掉那一句之后的最终形状（`mise run test --pattern 'test_174*' --no-build -j 5`）：5 趟，读数为

| 趟 | 显示窗口 beats / hand_over / upload | 离屏窗口 beats / hand_over / upload | 判 |
|----|-----------------------------------|-----------------------------------|----|
| 1 | 11 / 11 / 11 | 20 / 20 / 0 | 绿 |
| 2 | 11 / 11 / 11 | 20 / 20 / 0 | 绿 |
| 3 | 9 / 9 / 9 | 18 / 18 / 0 | 绿 |
| 4 | 11 / 11 / 11 | 22 / 22 / 0 | 绿 |
| 5 | 11 / 11 / 11 | 18 / 18 / 0 | 绿 |

同一形状另跑 6 趟（删完当场 5 趟 + 反证还原后 1 趟）：6 绿。合计最终形态 11 趟 11 绿，0 红 0 未判定。
另跑一次邻域模块 `--pattern 'test_102*|test_141*|test_174*' --no-build -j 5`：71 条全绿（产品那一处改动
没有让别的读数变红）。

没有用睡眠、没有放宽阈值、没有加等待：剩下的每一条都读同一份相位账里同一刻的两个数。

### 5. 判据仍然能为它存在的那个理由变红（产品级反证，注入后已还原）

注入（产品级，改的是产品自己怎么记账，不是判据里的字典）：`MainWindow::hand_over_the_beat()` 里那一笔交接
顺手也记进"上传+画"那一格 —— 正是这条判据挡的那件事。红原话（原样）：

```
[FAIL] ...TheBeatHandsOverAndDrawsInTwoCellsTest.test_the_two_cells_hold_one_thing_each:
the offscreen window: the upload-and-draw cell (viewport_beat_upload_and_draw) recorded 23 call(s) although
this host's viewport never drew a pixel (the offscreen platform gets no RHI, so no upload and no draw
happen): that cell must be empty here
```

红里点名了那一格、点名了是哪一臂、也点名了判什么（"this cell must be empty here"）。还原后重跑：绿。

### 6. 产品那一侧的那一处（一并报告；它不靠任何判据活着）

根因既然是产品自己那份账的缝，就一并补上了：`phase_totals_reset()` 每清一次账给这份账一个新号
（`phase_epoch()`），`Viewport::arm_beat_present()` 记下"我立这一笔时是哪份账"，`Viewport::render()` 只在
号还对得上时才把这一笔记进"上传+画"那一格。账的 JSON 形状、格数与相位名一个都没动（`mmdm.api` 不欠这一次）。
文件：`src/session/phase_ledger.h`、`src/session/phase_ledger.cpp`、`src/gui/viewport.h`、
`src/gui/viewport.cpp`。

这一处不靠判据活着：删掉的那一句不再替它把关，它靠的是"一笔账不许记进另一份账"这条口径本身。
若评审认为这一处不该跟着这张票进来，它可以单独撤掉（本票的两条用例与它的存在与否无关）。

### 7. 没有别的判据因此按设计变红

只改了本模块自己的 docstring 与它里面从未被调用的那一半；模块仍然是起两个窗口的那个模块（WINDOW-MODULE 与
`tests/window_ledger.py` 的预算不变），仍然两条用例：正控（真窗口 + 离屏窗口各一条臂）与反证（把两格并成一份
账、把交接那一格记成两倍，红里点名哪一格）。

