# 24: 点模型行的菱形会打一行 FAIL

**What to build:** 在时间视图里点**模型行 / 组行**的菱形，现在什么都不发生，还打一行 FAIL。

**Evidence（票 22 实现者顺手看到，我复核了路径）**：指针按下走 `press_the_grid → cell_clicked_ → select_key`，而 `select_key` 对这类行是拒绝（"a key belongs to a bone or a morph"）；`time_cell` 那条门处理得对（记下 row+frame、`present=false`），所以两条门说了两件事。

**Blocked by:** 22

**Status:** done（读数在下面）

- [x] 指针那条路改走 `click_cell`（或与 `time_cell` 同一条路），两条门对同一件事给同一个答案。
- [x] 点模型行的菱形：**0 行 FAIL**，`time_view` 的 `selected_key_present` 为 false（不点亮红），播放头按规则移动。
- [x] 点骨头/表情行的菱形：仍按票 22 的样子变红、`present=true`、row/frame 对得上。
- [x] `readings/16`–`23` 八套仍全过；像素基线不变。

## 不许碰

`select_key` 对行种类的语义（那是对的，错的是谁在调它）、时间视图的绘制、属性格、面板开合、算子表（不新增算子）。

## 这一条被 29 取代

用户定的规则（29）：只有视图头（帧标尺）移动播放头；网格里的空白与空心菱形清空键选中、播放头不动。所以「点聚合行的菱形把播放头挪到那一帧」不再成立：聚合行现在是空心，点它等同空白。`readings/24` 的期望已按此改（播放头仍 0、菱形内部是行底色），其余判据不变。

## 落地记录（分支 `gui-next/24-the-key-that-is-not-a-key`，从 `integrate` 起）

一条命令重跑读数（16 条判据）：

    python .scratch/gui-next/readings/24/the_readings.py build/mmdm_gui.exe .scratch/gui-next/readings/24 build

一个真窗口（1280×800 逻辑，DPR 2），content-rich.pmx + append-keys.vmd，`with_keys` 筛出四行
（`model:0`、`group:ungrouped`、`bone:7`、`bone:8`）。改前那一份在 `before/`（同一支脚本跑在
`ba5cbc8a` 的构建上，6 条红）。

### 改法：指针不再另开一条门

指针按下一向只做几何判断（落在哪一行、哪一帧、那里有没有菱形），然后把 row/frame 交给窗口；窗口原来把这对参数
递给 `select_key`。改成递给 `time_cell` 之后，指针与 `time_cell` 算子走的是同一个 `TimeView::click_cell`：
组行/模型行只移动播放头并记下 `present=false` 的 row/frame，骨头/表情行记下 `present=true` 的那一个键。

`click_cell` 自己不再反过来通知 `cell_clicked_`：它现在只回答这次点击落在哪一档（`Unknown` / `Aggregate` /
`Selected`），写视图的是 `time_cell` 算子；否则 `指针 → time_cell → click_cell → 指针` 会绕回自己。
`press_the_grid` 的几何门（没有菱形就不发这次点击）原样保留。`select_key` 一个字没动。

### 读数

| | 改前 | 改后 |
| --- | --- | --- |
| 点 `model:0` 第 20 帧菱形的日志 | 1 行 `[FAIL] select_key: refusing: ... is an aggregate row ...` | 0 行 FAIL，`{"operator": "time_cell", "ok": true, "data": {"row": "model:0", "frame": 20, "aggregate": true}}` |
| `selected_key` 三元组（press? / row / frame） | `[true, "bone:7", 20]`（上一次选中的骨头键留在原处） | `[false, "model:0", 20]` |
| 播放头 | 停在 0，没动 | 0（29 起不挪：聚合行的菱形是空心的空白） |
| 上一次选中的 `bone:7` 第 20 帧菱形 | 仍是 `[224, 32, 64]` | `[153, 235, 255]` |
| 模型行自己的菱形 | `[153, 235, 255]` | 空心（29）：中心 `[45, 45, 45]`、描边 `[153, 235, 255]` |
| 点 `bone:8` 第 0 帧菱形 | `[true, "bone:8", 0]`，菱形 `[224, 32, 64]` | 同左 |
| `time_cell` 门给的三元组 | `[false, "model:0", 20]` | `[false, "model:0", 20]`（与指针同） |

改前 16 条判据 6 红（播放头没动、三元组仍是骨头键、红没走、两处 FAIL 行、两条门不一致）；改后 16 条全绿。
放大图 `the_bone_key_selected_at_4x.png`、`the_models_diamond_at_4x.png`，整窗图五张，`the_readings.json` 在同目录。

### 验收

- `mise run build` 绿；`mise run test --tier fast` 89 passed / 0 failed；`mise run lint` rc=0；
  `clang-format --dry-run --Werror` 干净。
- 七步（`harness/window.py walk`）：七步全 ok，`EXITCODE: 0 (0x0)`。
- 像素基线：`empty` = `6dbc050f…`、`posed` = `8cad552d…`，两例 same。
- `readings/16`–`23` 重跑全过：16 22 条、17 20 条、18 201 条、19 16 条、20 11 条、21 22 条、22 21 条、
  23 25 条，各 0 失败。输出目录用的是 `build/readings/N`。
