# 32: select_key 也收成「只选不挪」

**What to build:** 一条规则：**选键不挪播放头**。界面已经不走 `select_key`（指针与框选都走 `time_cell`），但 `select_key` 仍写 cursor，而且它的 summary 仍承诺「选这个键并把光标挪过去」。

**Evidence（票 30 报告，我核过）**：`src/operators/view_writes.cpp` 的 `select_key` 在选完之后写 cursor；它的 summary 就是那条承诺。

**Blocked by:** 30

**Status:** ready-for-agent

- [ ] `select_key` 不再写 cursor；行为与 `time_cell` 的选择一支一致（同样的 mode/extend 语义）。
- [ ] summary 与参数说明改成「选这个键，不动当前帧」，并写清理由（为什么这条规则是唯一的：同一件事只有一条规则）。
- [ ] 这是一次**对外承诺的改动**（`select_key` 是 Visible）：票面写清旧承诺、新承诺，以及为什么现在改（界面已不依赖旧的那半，且留着两套规则就是两处说两件事）。
- [ ] 读数：`select_key` 选键后 `frame` 不变、`selected_keys` 有它；`--api-json` 里那条 summary 变了吗（给前后对照）。
- [ ] `readings/16`–`31` 仍全过（有脚本用 `select_key` 挪过光标的，按其主语已改的规则调整，并在票面写明）。
- [ ] 像素基线不变；不新增算子。

## 不许碰

`time_cell` 的时序与命中（票 27/29/30）、时间视图绘制、结构视图、属性格、面板开合。

