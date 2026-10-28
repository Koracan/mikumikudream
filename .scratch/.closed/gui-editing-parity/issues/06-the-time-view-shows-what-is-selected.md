# 06: 时间视图只显示选中的那几行（连同它们的组）

**What to build:** 时间视图的行集合从"选中的 + 有键的"改成"选中的那几行 + 它们的祖先聚合行"（模型 → 表示枠组 → 骨），于是二百多根骨里只看得到自己在编的那几根，上下仍然有参照。行过滤从复选改成三档：只看选中的（默认）、看有键的（今天那个默认）、看全部行。行序与身份不变，点菱形选键、跳帧、删键照旧。词汇表里时间视图那一条跟着改，并给版式那条决定加一段修订（默认行集合变了）。

**Blocked by:** 03

**Status:** resolved

- [x] 默认档：可见行 = 选中的那几行 + 从模型到它们的那条祖先链，行序与行模型一致
- [x] 多选三根骨时这一条同时显示三根（及其组行）
- [x] 没有选中任何骨时，可见行只有模型行（不是一片空白，也不是全部行）
- [x] 三档各显示正确的行集合；"有键的"这一档与今天的行为逐行一致
- [x] 切档之后点菱形选键、跳帧、删键照旧，行身份不变
- [x] 行过滤开关仍然不进撤销栈、不进工程文件
- [x] 词汇表的时间视图那一条跟着改，版式那条决定有一段修订，索引摘要各加一句

## Comments

### 先红后绿（原始读数）

1. 先红，用的是改动之前那棵树上 build 出来的同一个 exe（`git stash push -- src i18n` 之后 `mise run build`，`compiler cache: 20 requests: 20 hit`）：
   - `python tests/test_204_the_time_view_shows_the_selected_rows.py` -> `Ran 13 tests in 1.807s / FAILED (failures=9)`。红里点名的几句：
     `AssertionError: None != 'selected' : the time view's default row level is not the selected-rows one`；
     `the refusal does not name 'selected' as one of the levels: "ContextRefusedError: [FAIL] time_display: refusing: --filter must be all or with_keys (got 'everything'); nothing was done"`；
     `the three selected bones do not come with their groups and the model row in row order: ['model:0','group:1','bone:2','bone:1','group:3','bone:4','bone:5','group:ungrouped','bone:6','group:morph.eye','morph:0','ik:7']`（那一档当时摆出来的是"有键的"整个集合）。
     绿着的那四条是本来就成立、这一票要守住的：切档不是编辑、工程文件字节不变、点菱形选键、删键恰一条撤销项。
   - 同一跑 `python tests/test_194_the_time_view.py` -> `FAILED (failures=3)`，三条红的都读默认档：`None != 'selected'`（`filter` 那一格当时不存在）。
2. 两次注入（在产品里真的改一处 `src/gui/time_view.cpp` 的 `rebuild_rows`，看判据会不会红）：
   - "有键的"那一档去掉"选中的那几行"这一半 -> `Ran 13 tests / FAILED (failures=1)`：`test_the_rows_with_keys_level_is_the_row_set_the_product_had_before`，红里点名 `bone:5`（那根骨没有键，只能靠被选中进来）：
     `['model:0',...,'bone:4','group:ungrouped','bone:6',...] != ['model:0',...,'bone:4','bone:5','group:ungrouped','bone:6',...]`。
   - "只看选中的"那一档只留选中行、不带祖先链 -> `FAILED (failures=3)`：`['bone:2'] != ['model:0','group:1','bone:2']`（两条）与 `['bone:2','bone:4','bone:5'] != ['model:0','group:1','bone:2','group:3','bone:4','bone:5']`（一条）。
   - 两次都按原样改回；第二次之后重建并重跑：`Ran 13 tests / OK`，`Ran 29 tests / OK`。
3. 转绿（收尾的窄跑，-j 6）：
   - `mise run build` -> `[OK] ...\\build\\mmdm.exe`（绿）。
   - `mise run test --no-build -j 6 --pattern "test_194*|test_61*|test_62*|test_204*|test_82*"` -> `counts: cases=73 passed=73 failed=0 errored=0 skipped=0 unknown=0 => green`。
   - `mise run test --no-build -j 6 --pattern "test_82*|test_185*|test_15*|test_36*|test_64*|test_190*|test_199*"` -> `counts: cases=142 passed=135 failed=0 errored=0 skipped=7 unknown=0 => green`；那 7 条 skip 是 portable-build 缺产物的七条，本来就跳。

### 按设计改的既有判据（就地改新期望）

- `tests/test_194_the_time_view.py`：默认档变了，所以那一格从 `filter_all`（布尔）改成 `filter`（三档名字）。三条断言改新期望：默认档那一条（现在是"没选中任何骨时只有模型行"）、"切回默认档给回同样的行"那一条（脚本里那次调用从 `filter="with_keys"` 改成 `filter="selected"`，并补了一行 `VIEW back` 读数）、换会话回默认档那一条（`filter == "selected"`）。"有键的"那一档一条没动它今天的意思，改由 test_204 逐行判。

### 形状（票面没写死的那几处，取舍与理由）

- 三档做成三个可勾选的 `QToolButton`（互斥一组），控件名 `mmdm_time_view_filter_selected` / `mmdm_time_view_filter_with_keys` / `mmdm_time_view_filter`。第三个仍是原来那个名字，因为 `tests/test_82_i18n_catalog.py` 判"那个控件的文本 == 目录里 `time_view.filter_all` 那一行"，而那条判据不在本票边界里；于是"全部行"这个档留着原来那个控件名与那一行文案，另两档各自新增一行目录。
- `i18n/catalog.tsv` 加了四行（`time_view.filter_selected` / `time_view.filter_with_keys` 各 zh+en），改了 `time_view.filter_all_tooltip` 两行——它原来说"关闭时只显示选中的行与有键的行"，那句话已经不成立。这一份不在票面点名的可改清单里，但没有它新两档只会把键名渲染到屏幕上（test_82 的 raw-key 那一条会红）。
- 算子那一格：`time_display --filter` 的闭集从 `all` / `with_keys` 变成 `selected` / `with_keys` / `all`；拒绝话术是 `--filter must be one of selected / with_keys / all (got 'x'); nothing was done`。
- 读数：时间视图那条读数里 `filter_all`（布尔）换成 `filter`（三档名字）。探针那行 `[OK] gui time view: ... filter_all=0/1` 与 `widgets` 块里那一格 `filter_all` 保持原样：test_15 / test_36 / test_62 / test_64 / test_185 与 `tests/control_port_support.py` 的字段表按名字读它们，都在本票边界之外；它们仍然是"这一档是不是全部行"这一个投影。
- 祖先链的唯一实现是 `row_indices_with_ancestors`（`src/session/row_model`），只读 `Row::parent`，窗口那一侧不另拼一份。
- "有键的"那一档里的"选中的那几行"取整组（多选时是全部选中的骨，主选中与否不影响）；单根选中时与今天逐行一致。
- 新的判据模块是 `tests/test_204_the_time_view_shows_the_selected_rows.py`（一次窗口冷启，已在 `tests/window_ledger.py` 的两张表里登记）。

### 判不了什么

- 三个按钮的 checked 状态没有机读出口（`children` 只报名字与类名，`widgets` 的 time_view 块那几格被 test_185 钉死）。所以判据读的是产品自报的档位与它给出的行集合，不是按钮的按下/弹起；要判那一格得先给它一条读数。
- `src/gui/timeline_cli.cpp` 那张七行控件表里 `mmdm_time_view_filter` 的说明还是"all rows / the selected row and the rows with keys"，已经跟不上；那个文件不在本票边界里，没有动，也没有判据读它。
