# 32: select_key 也收成「只选不挪」

**What to build:** 一条规则：**选键不挪播放头**。界面已经不走 `select_key`（指针与框选都走 `time_cell`），但 `select_key` 仍写 cursor，而且它的 summary 仍承诺「选这个键并把光标挪过去」。

**Evidence（票 30 报告，我核过）**：`src/operators/view_writes.cpp` 的 `select_key` 在选完之后写 cursor；它的 summary 就是那条承诺。

**Blocked by:** 30

**Status:** done（读数在下面）

- [x] `select_key` 不再写 cursor；行为与 `time_cell` 的选择一支一致（同样的 mode 语义；一块键按下面那条新规矩由调用方逐键加）。
- [x] summary 与参数说明改成「选这个键，不动当前帧」，并写清理由（同一件事只有一条规则）。
- [x] 这是一次**对外承诺的改动**（`select_key` 是 Visible）：旧承诺、新承诺、为什么现在改，都写在下面。
- [x] 读数：`select_key` 选键后 `frame` 不变、`selected_keys` 有它；`--api-json` 里那条 summary 的前后对照在下面。
- [x] `readings/16`–`31` 仍全过（25 按新形状改了，写在下面；31 还没有读数脚本）。
- [x] 像素基线不变；不新增算子。

## 落地记录（分支 `gui-next/32-one-rule-for-picking-a-key`，从 `main` 起）

一条命令重跑读数（32 条判据）：

    python .scratch/gui-next/readings/32/the_readings.py build/mmdm_gui.exe build/readings/32 build/readings/32/data \
        <改前那个构建>/mmdm_gui.exe

同一支脚本也跑在 `main` 的构建上（`build/readings/32/before2/`）：28 条里 13 条红，红的正是承诺、形状与「选键不挪帧」那几条。

### 承诺：旧的、新的、为什么现在改

- 旧承诺（`main`）：选这个键**并把光标挪过去**。`--api-json` 里那句是
  「select the key that row holds at that frame and move the cursor to it: select_key(row, frame, mode, extend)…」，
  参数是 `row, frame, mode, extend`——`extend` 让它在一次调用里铺一整块键。
- 新承诺（本分支）：**选这个键，不动当前帧**。`--api-json` 里那句现在是
  「select the key that row holds at that frame and leave the cursor where it stands: select_key(row, frame, mode)…」，
  参数只剩 `row, frame, mode`。
- 为什么现在改：界面早就不走它了（票 30 起指针与框选都走 `time_cell`，而且都不挪播放头），留着「挪光标」那半，
  就是同一件事（选一个键）有两套规则、两处说两件事。**现在它是这条链上唯一的写入者**：手势只回答它看到了什么，
  脚本决定这些回答让哪些键被选中，`select_key` 只写这个决定——所以它不能顺手再改播放头。

### 形状：为什么删 `extend`，而不是加一个「一次给一组键」的参数

用户的规矩：**算子只提供能力的最小接口**；不是「参数越少越好」，而是**删参数的前提是调用方有别的办法把同一件事做完**。

- 一块键的另一种做法就在调用方手里：Python 里算好要哪些键，然后一次 `replace`、其余逐键 `add`。所以删掉 `extend`
  不残废。代价写在 summary 里：**一百个键就是一百次调用、一百次发布**；锚点与范围也归脚本自己算（`the_keys_between`
  那一份仍是它的算法，票 33 的脚本用它）。
- 反过来，把一个「集合」语法塞进算子，会多一套要维护的解析、判定与拒绝面（`row@frame` 的拼法、每个 item 的三种拒绝、
  空集怎么拼），收益只是少几次调用。方向是反的，所以没加。
- `mode` 保留 `replace/add/remove` 三个词，没有拆成三条算子：三个词已经在一个地方（「这一次调用怎么改集合」）说完了，
  拆开要多两条对外的名字、两套说明，代价比三个词大。

还有一处这次没动、新链上会缺门：**把键集清空**（空白格那一支，票 29 的规则）。`select_key` 只认「这一格有键」，
清空从来不是它能做的事，删掉 `extend` 也没让它更残。新链要把这个决定写进会话时，得给它一个词或一条算子——
那属于拆手势那条链（票 33）的形状，本票不替它决定，也不把这段逻辑塞回 `time_cell`。

形状变了（少一个参数），所以 `mmdm.api/4` → `mmdm.api/5`（`CMakeLists.txt` 的 `MMDM_API_VERSION`，唯一来源）。

### 改了什么

- `src/operators/view_writes.cpp`：`select_key` 选完之后不再 `write_the_cursor`；`extend` 参数与它那一支删掉；
  summary 与 `row`/`frame`/`mode` 的说明重写；「聚合行」那条拒绝里「光标会挪过去」那半句一并删掉——它本来就和
  「什么都没做」自相矛盾，而且新规则下聚合行的菱形不再挪光标。
- `CMakeLists.txt`：`MMDM_API_VERSION` 4 → 5。

### 读数

一、选键不写 cursor，且与 `time_cell` 的选择一支同一个语义（`readings/32` 第二、三节）：

| 做法 | 键集 | 播放头 |
| --- | --- | --- |
| 播放头在 5，`select_key bone:7@10` | `[bone:7@10]` | 5（改前 10） |
| 再 `select_key bone:8@20`（replace） | `[bone:8@20]` | 5（改前 20） |
| 播放头先到 30，`select_key bone:9@10` | `[bone:9@10]` | 30（改前 10） |
| 同一个 replace，两个门：`select_key mode=replace` / `time_cell` | 一样（`[bone:7@10]`，主键同一个） | 两个都是 5 |
| 同一个 add：`select_key mode=add` / `time_cell ctrl` | 一样（`[bone:7@10, bone:8@20]`） | 两个都是 5 |
| 同一个 remove：`select_key mode=remove` / `time_cell ctrl` | 一样（`[bone:8@20]`） | 两个都是 5 |
| 一块键：指针框选 `to_row/to_frame` 与逐键 `select_key`（1 次 replace + 8 次 add） | 同一个 9 键、同一个主键 `bone:9@30`、同一个锚点 | 框选 30，逐键那 9 次仍是 5 |

二、summary 与参数说明：见上面「承诺」那一节的两句原文；`--api-json` 里 `select_key.params` 由
`[row, frame, mode, extend]` 变为 `[row, frame, mode]`，`schema` 由 `mmdm.api/4` 变为 `mmdm.api/5`。
`extend` 现在是形状外的名字，按名拒绝：`operator 'select_key' has no parameter --extend`。

三、承诺的改动：见上面两节（旧承诺、新承诺、为什么现在改）。

四、`readings/16`–`31`：

- 16 22 条、17 20、18 201、19 16、20 11、22 22、23 25、24 16、25 25、26 8、27 47、28 20、29 36、30 15 条，各 0 失败。
- 21 22 条里 8 条红（三个文件对话框没被找到）。同一个脚本跑 `main` 的构建同样红、同 8 条，其余 14 条绿：
  这是这台机器现在的桌面状态，不是本次改动。
- 31 还没有读数脚本（票 31 仍是 ready-for-agent），所以 16–30 全跑。

五、像素基线不变（下面「验收」），不新增算子（115 条，与改前同数）。

### 顺带改的别人的读数

- `readings/25`：第二节最后一条原本用 `select_key … extend='on'` 一次铺出与指针同一块。`extend` 现在是形状外的名字，
  所以按主语改成「先 `replace` 锚点，再逐键 `add` 其余五个」，判据意思不变（同一块 6 个键、同一个主键），25 条仍全过。
  25 票面已记一句。

### 验收

- `mise run build` 绿；`mise run test --tier fast` 89 passed / 0 failed；`mise run lint` rc=0。
- 七步（`harness/window.py walk`）：`EXITCODE: 0 (0x0)`。
- 像素基线：`empty` = `6dbc050f…`、`posed` = `8cad552d…`，两例 same。
- 读数输出在 `build/readings/N`：截图、JSON、日志只在本地。

### 没动的

`time_cell` 的时序与命中、时间视图绘制、结构视图、属性格、面板开合，一个字没动。框选那一支仍落在它放手的帧上
（那是票 27/30 的形状，不是选键），`readings/32` 第四节把这两件事分开量。
