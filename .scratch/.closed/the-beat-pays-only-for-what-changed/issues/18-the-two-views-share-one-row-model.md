# 18: 两块视图共用一份行模型

**What to build:** 同一次会话里两块视图共用一份行模型，按（会话、模型、逐模型编辑版本）命中；结构视图与时间视图不再各建一份。

**Blocked by:** 17

**Status:** resolved

- [ ] 算子层：同一次会话连问两次行模型，构建次数不涨（第二次命中）。
- [ ] 窗口侧：真拖一次而两块视图都开着，两块视图的行模型构建次数各加 0（今天各加 1）。这一条进窗口模块，冷启动预算的调整在票的 Report 里写清"为什么这次必需"。
- [ ] 行内容不变：既有的行模型内容判据一字不改。
- [ ] 缓存键用逐模型编辑版本，而不是合并号（时间视图今天仍读合并号）。
- [ ] 反证：把键退成合并版本（注入），"改模型 1 不动模型 0 的行模型"那一臂必红。

## 判不了什么

"选择变化只重算可见行"不在这一票。窗口侧那条臂若在忙机器上稳不住，退回算子层那一条并在 Report 里写明，不许靠放宽预算把红压掉。

## Report

分支 bp-front2（基线 de0b1b98），本票一次提交：实现 + 判据 + 本报告。测试号段 355、356。

### 一、做了什么（逐条对验收点）

1. **第 1 条，算子层连问两次不涨。** 会话手里现在有一份按模型分格的行模型：`AppSession::the_row_model(model)`
   是唯一出口。键是（这一份会话、哪一份模型、那一份模型自己的编辑版本、装载代数 `session_generation_`、
   模型数、型号 `identity`、工程名）——最后一格是工程那一行的名字，它一换那一行就换了。
   命中就把那一格直接交出去（比一次键，O(1)），未命中才调一次 `build_row_model`。
   读者全部改成走这一格：结构视图两处（`refresh` / `live_reading`）、时间视图两处（`rebuild_rows` /
   `live_reading`）、`row_model` 算子、`select_row`、`select_key`、`delete_key`。
   读数进相位账：`build_row_model` 是唯一的拼装点，`Phase::RowModel` 记它的次数与毫秒，读者是控制端口的
   `op=phases`（那一格的说明写清了"一次版本拼一份"）与两块视图的读数（见第 2 条）。
   读数（无窗口宿主，`[T355] A`）：一条会话里第一问拼 1 份、第二问 0 份。
2. **第 2 条，窗口侧真拖一次两块视图各加 0。** 两块视图的读数各多一格 `row_model_builds`：读的是同一格相位账
   （会话这一份一共拼了几次），所以"两块视图各拼了几份"第一次有得读。真窗口里按下 / 两次拖动 / 松手
   （`gizmo_mouse`，起点像素来自 `pixel_of`）之后两格的差都是 0（`[T356] A`）。
   这一条进窗口模块 `tests/test_356_the_two_views_share_one_row_model.py`，冷启预算与理由见第四节。
3. **第 3 条，行内容不变。** 既有的行模型内容判据一个字没改：`tests/` 下只有 `window_ledger.py`（登记表）与
   两个新文件被动过，`test_190` / `test_191` / `test_254` / `test_255` 那一族全绿（第五节）。
   两个新模块里各有一条"命中交回的文档与拼出来那一份逐字相同"（`[T355] D`、`[T356] B`），
   `[T356] F` 另把两条注入各自交出的文档与控制臂逐位比了一次。
4. **第 4 条，键是逐模型编辑版本，不是合并号。** 键里没有 `edit_version()`（合并号），只有
   `edit_version_of(model)`；装载代数、模型数、型号、工程名都是"只由装载 / 场景本身推进"的那几样。
   `[T355] C`：站模型 0 问 1 份、站模型 1 问 1 份、改模型 1 之后再问它 1 份（正控：它自己的版本真的动了）、
   回到模型 0 问 0 份；`[T355] D`：模型 0 那一份文档在被改前后逐字相同，而模型 1 那一份真的变了。
5. **第 5 条，反证。** 两条产品级注入，各在第一次用到时打一行 `[WARN] ... TEST INJECTION ...`：
   - `$MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION=1`：键退回合并号（时间视图在这一票之前读的就是它）。
     "改模型 1 不动模型 0 的行模型"那一臂必红（`[T356] D`）。
   - `$MMDM_ROW_MODEL_EVERY_ASK_BUILDS=1`：把"一次版本只拼一份"钉回"谁问谁拼"（这一票之前的形状）。
     拖拽那一臂必红（`[T356] C`）。
   两臂交出的行模型文档逐位相同（`[T356] F`），原话在第三节。

**票面与现场不符的一处（记在这里，不改票面）**：票面第 2 条写"今天各加 1"。量到的现场是：结构视图今天
**每一次刷新**都现拼一份（一次拖拽 = 4 个指针事件 = 4 次刷新，所以是 4 份以上），时间视图今天按合并号记
自己那一份、而拖拽不写键、合并号不动，所以一次拖拽是 **0 份**。"各加 1"两边都不对：一边更多，一边本来
就是 0。这条判据因此判"两块视图各加 0"，今天红在结构视图那一半上；"谁问谁拼 = 今天的形状"那一条注入
量到一次拖拽两块视图各 +52（数字随刷新次数漂，判据判的是"0"与"长了"，不判这个数）。

### 二、改形既有判据的清单与理由

没有改形、没有删任何一条既有判据（`git diff --name-only tests/` 只有 `window_ledger.py`）。

有一处**产品面的形状**变了，必须点名：相位账多一格 `row_model`（`--api-json` 的
`control_port.phase_fields` 多一行，`op=phases` 的答案多一格）。钉相位名的那几条既有判据
（`test_102` / `test_109` / `test_133` / `test_180`）判的是**包含**（声明过的每个名字答案里都得有、
答案里每一格都得在声明里），不是"恰好 N 个"，所以它们一个字没改、全绿；一批读相位与算子答案的
`test_121` / `test_122` / `test_125` 也全绿（读数在第五节）。`control_port_declaration.cpp` 里
`phases` 那一句自述跟着补了 "the row model"——这一格的含义确实窄了（一次读不再拼一份），那句自述是产品
对它唯一的说法，留旧话就是一份过期的副本。

### 三、反证那一枪的原始红输出

RED-A（改前的产品：两支判据在它上面）。改前那一版用 `git diff > build/red-a/before.patch` →
`git checkout -- src` → 重建造出来（没有碰 stash 栈，见第七节），跑的是**最终这一版**判据：

```
[ERROR] test_355_one_row_model_per_version.TheTwoAsksOfOneVersionBuildOnce.test_the_first_ask_assembles_one_and_the_second_none:
  AssertionError: the phase account carries no 'row_model' cell ({'edit_digest': {'calls': 0, 'ms': 0}, 'motion_encode': ...,
  'state_and_log': {'calls': 5, 'ms': 0.2285}, 'outline_and_live_range': {'calls': 6, 'ms': 0.0018}, ...}): this criterion
  reads how many row models one version assembled, and that count is that cell
[FAIL] test_356_the_two_views_share_one_row_model.TheTwoViewsShareOneRowModel.test_a_real_drag_assembles_no_row_model_in_either_view:
  AssertionError: one of the two views carries no row_model_builds cell ([None, None]): the criterion reads how many row models
  the session assembled, and both views read that one cell
[FAIL] test_356_the_two_views_share_one_row_model.TheInjectionsAreRed.test_the_product_says_both_injections_are_on:
  AssertionError: 0 != 1 : the injected run printed 0 '[WARN] ... TEST INJECTION ...' line(s): [INFO] gui window probe:
  platform=windows window=1280x800 viewport=702x529 key widgets=18/18 menus=...
counts: cases=13 passed=1 failed=5 errored=7 skipped=0 unknown=0 => not green
```

（改前那一枚：`build/test-results/20261030T131723Z-pattern-j3.txt`，`exe_sha256=1ff47763...b15ced`。
那一趟里唯一绿的是 `test_the_two_arms_hand_over_the_same_documents`：它比的是行模型文档，而那一份文档
在这一票之前就有、字节也不变——正是第 3 条要的样子。）

RED-B（`$MMDM_ROW_MODEL_EVERY_ASK_BUILDS=1`：谁问谁拼）。产品自己那一行：

    [WARN] $MMDM_ROW_MODEL_EVERY_ASK_BUILDS=1 is injected: every ask builds the row model again, so the two views and the
    operator each pay for their own copy (counter-proof: 'asking twice in one version builds once' must go red). This is a
    TEST INJECTION, not a normal path.

同一份判据在注入臂上交出的红（`[T356] C` 原话，判什么 / 期望什么 / 实际拿到什么都在里面）：

    the injected drag: the structure view assembled the row model 52 time(s) across one drag with both views open
    (47 -> 99); one version of one model is assembled once: a bracket that asks for the row model of a model whose own
    edit version did not move assembles nothing (expected 0, got 52)

    the injected drag: the time view assembled the row model 52 time(s) across one drag with both views open
    (54 -> 106); ... (expected 0, got 52)

RED-C（`$MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION=1`：键退回合并号）。产品自己那一行：

    [WARN] $MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION=1 is injected: the row model is remembered under the session's merged
    edit version, so an edit that names one model throws away every model's rows (counter-proof: 'editing model 1 leaves
    model 0's row model alone' must go red). This is a TEST INJECTION, not a normal path.

注入臂上的红（`[T356] D` 原话）：

    the injected come-back: the structure view assembled the row model 1 time(s) across an edit that named model 1
    (3 -> 4); ... (expected 0, got 1)

    the injected come-back: the time view assembled the row model 1 time(s) across an edit that named model 1
    (3 -> 4); ... (expected 0, got 1)

两臂的值逐位相同（`[T356] F`）：两条注入各自交出的行模型文档与控制臂的那一份相等（模型 0 的、模型 1 的都比）：

    [T356] F: merged-key: model 0's document is the control arm's one True; model 1's True
    [T356] F: per-ask:    model 0's document is the control arm's one True; model 1's True

同一批判据在不注入的那一臂是绿的（`[T356] A` / `B`），所以红的不是判据本身。

### 四、窗口冷启预算为什么这次必需

`tests/window_ledger.py` 给 `test_356_the_two_views_share_one_row_model` 登记了 3 次冷启与一条理由
（`[window-run]`），另给 `test_355_one_row_model_per_version` 登记到 `WINDOWLESS_HOST_MODULES` 并写了理由。
为什么是 3 次而不是 1 次：

- 拖拽那一条要**真指针**：起点像素只有那个窗口自己的 `pixel_of` 投得出来，指针事件要交给真控件
  （离屏壳没有像素，没有窗口的宿主没有可拖的东西）。
- 两条注入各是**一个进程读一次环境**：`$MMDM_ROW_MODEL_EVERY_ASK_BUILDS` 与
  `$MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION`，它们各自证的是不同的那一条臂（拖拽 / 改模型 1），谁也不许
  搭控制臂那一趟的车。产品说"注入开着"的那行 `[WARN]` 只在那趟窗口进程的 stderr 上（无窗口宿主把会话跑在
  一个分离进程里，它的 stderr 没有人读）。
- 实测 `window_cold_starts=3 window_cold_start_budget=3`（`[MODULE]` 行），一次不多。

**没有放宽任何预算**，也没有把哪条红压掉：控制臂的 0 与两条注入臂的"长了"是同一条判定函数。

### 五、关键读数与验收读数（这一趟真跑的）

判据自己的读数（原样行）：

    [T355] A: one version: first ask assembled 1, second ask assembled 0
    [T355] B: 2 model(s), model_order ['#1', '#2']; the two asks stand on model 0 and 1
    [T355] C: assembled: model 0 1, model 1 1, model 1 after the edit 1, model 0 again 0
    [T355] D: model 0 rows 13, the hit is the same document True; model 1's document moved True
    [T356] A: the drag's deltas are [0, 0]
    [T356] the control arm: a real drag of bone 1 at [351, 461.925476], the four pointer steps landed [True, True, True, True];
            the two views assembled [2, 2] -> [2, 2]; the candidate holds ['上半身']; undo 1 -> 1
    [T356] B: standing [1, 1], settled after a first ask [1, 1], on model 1 [2, 2], after the edit [3, 3], back on model 0
            [3, 3]; model 0's document is the same one True; model 1's moved True
    [T356] C: injected per-ask: the two views assembled [47, 54] -> [99, 106] ([52, 52]); ...
    [T356] D: injected merged key: the two views assembled back [4, 4] after the edit that named model 1 ([3, 3] -> [4, 4]); ...
    [T356] E: per-ask: ["[WARN] $MMDM_ROW_MODEL_EVERY_ASK_BUILDS=1 is injected: ..."]
    [T356] E: merged-key: ["[WARN] $MMDM_ROW_MODEL_KEY_IS_THE_MERGED_VERSION=1 is injected: ..."]
    [T356] F: merged-key: model 0's document is the control arm's one True; model 1's True
    [T356] F: per-ask: model 0's document is the control arm's one True; model 1's True

验收命令与读数：

- `CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build` -> `[OK] build/mmdm.exe`
  （`exe_sha256=2a64d5490292ceb29ac4fd31f3c106b4307fdda08b513bb5f4d7f2338195221b`，下面所有判据都跑在这一枚上）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_355*|test_356*|test_190*|test_191*|test_194*|test_204*|test_213*|test_214*|test_254*|test_263*|test_266*|test_277*|test_285*|test_286*|test_102*|test_109*|test_125*|test_121*|test_122*|test_180*|test_133*'`
  （两支新判据 + 这张票读数面的全部既有消费者）->
  `counts: cases=210 passed=210 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T131942Z-pattern-j3.txt`）；两支新判据各自
  `[MODULE] test_355... cases=7` / `[MODULE] test_356... cases=6 window_cold_starts=3 window_cold_start_budget=3`。
- `mise run lint` -> `[lint] python scripts/lint/source_hygiene.py --all`，一条命中也没有。
- `mise exec -- clang-format --dry-run --Werror <改过的十四个源码文件>` -> 一句也不说。
- 先红后绿走了两遍（第二遍用的是最终这版判据）：改前那一枚上 5 红 7 错 1 绿（RED-A），放回改动、重建之后
  转绿（上面那条 210 的计数）。

### 六、写下的注释与理由（每一条都上报）

- `src/session/phase_ledger.h`：那一格为什么存在（结构视图与时间视图读同一份、一次版本只付一次钱）。
  只看枚举名看不出它量的与别的相位是同一件事。
- `src/session/row_model.cpp`：拼装只在这一处，所以相位账那一格数的就是"一共拼了几份"。
- `src/session/app_session.h` 四处：键的构成与"为什么里面没有合并号"（这是本条最容易被后来的人改错的一处）；
  版号那一格为什么存在（命中不换号）；一格一份模型；以及"表与版号两个读者走同一个入口，所以键只比一遍"。
- `src/session/app_session_rows.cpp` 三处：两条注入各自冻住什么、其余每一格不变（这一族注入每一处都有这样
  一句）；"0 份模型时那一格装的是工程行与镜头行"——这是这一票唯一一处读代码看不出来的边界（首版正是在这里
  漏了 `test_277` / `test_285` / `test_286` 的三条，见第八节）。
- `src/gui/structure_view.cpp` / `src/session/row_model_operator.cpp`：两块视图 / 算子问的是同一个键下的同一格。
- `src/gui/structure_view.h` / `src/gui/time_view.h`（各一格）：`row_model_builds` 是什么、两块视图报的是同一个数。
- `src/gui/time_view.h` / `src/gui/time_view.cpp`（两处）：版号没换就不抄行；探针挂上自己那份会话（没有
  `AppSession`）时版号是它自己的编辑版本。同时把一句**过期的注释**（"行模型只在会话、模型号、编辑版本三个
  来源动过时重拼"）改成现在的来源。

### 七、那一枪 stash 事故与处置

造"改前那一版"时我跑了不带名字的 `git stash pop`。这个仓库的所有工作树共用一个 stash 栈，于是它弹出的是
`stash@{0}`——**属于 bp-physics2 的那一条**（`WIP on bp-physics2: 10df3412`），物理道的 diff 一度落进我的
工作树（三处冲突）。处置：`git checkout HEAD -- src` 把 src 恢复成基线的字节 →
`git stash pop 'stash@{1}'` 按名字取回属于这一票的那一条。核对：bp-physics2 的那一条仍在 `stash@{0}`
（从未 drop），它的工作树我一个字没动；我这一票的 `git diff --stat` 在事故前后是同一份（15 个修改 +
2 个新文件），逐处 `grep` 确认过。这一条也单独报给了主控。
第二遍 RED-A 改用 `git diff > build/red-a/before.patch` → `git checkout -- src` → 跑红 → `git apply`，
全程没碰 stash 栈。

### 八、留了什么旧账与判不了什么

- 键是人工列举的（与票 17 的戳同一种风险）：以后往行模型里读进一样**不由那几格推进**的东西，那一格会陈旧，
  而今天没有判据抓得住"漏了一格"。给后来的人：往 `RowModel` 里读新东西时先问"它由哪个号推进"，
  把那个号抄进 `the_row_model_slot()` 的键。
- 命中判定是"整份表"的：一次编辑碰到哪一格就整份重拼，没有"只重算变动的那几行"。这一票买的是"一份模型
  动一下不碰另一份"与"一次版本只拼一次"，不是增量拼装。
- 0 份模型那一格今天与带模型时同形（工程行 + 镜头行）：首版漏了它，被 `test_277` / `test_285` / `test_286`
  三条既有判据当场抓住（原话："the row model of an empty scene holds 0 row(s) ... (expected 2)"），
  修好之后那三条一个字没改。
- 不判窗口里"两块视图各问了几次"：`row_model_builds` 读的是会话那一格，问几次都只长拼装次数。
  "一块视图少问一次"要另立一格（每次问都记一格），这一票不留。
- 不判一拍的墙钟（时长只进 bench）；不判像素；不判"选择变化只重算可见行"（票面已写明不在这一票）。
- 两条注入的 `[WARN]` 行只有窗口进程读得到；`test_355` 因此不带注入臂（它的判定函数与 `test_356` 同一条），
  这一条与票 17 的 `test_331` 同一处境。
- 没有改 `docs/`、没有写 ADR、没有勾 `checklist.md`、没有动别的票、没有碰 `.scratch/performance/` 那两份依据。


## 主控改的票面一处（随 18 落地）

原第 2 条写“两块视图的行模型构建次数各加 0（今天各加 1）”。落地时量到的现场两边都不对：
结构视图在**每一次刷新**都重建自己那份（一次拖动 = 四个指针事件 = 四次以上的装配），而时间视图在拖动里本来就是 0
（它按合并编辑版本命中，而拖动不写键）。判据仍判“各 +0”，上改前的产品上它在结构视图那一半就已经是红的——正是
这一票要收的东西。另外：“谁问谁建”那条注入在一次拖动里量到每视图 +52 次装配（随刷新次数漂），
判据只判“0 与涨了”，不钉那个数。
