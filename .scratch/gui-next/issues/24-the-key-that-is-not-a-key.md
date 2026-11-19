# 24: 点模型行的菱形会打一行 FAIL

**What to build:** 在时间视图里点**模型行 / 组行**的菱形，现在什么都不发生，还打一行 FAIL。

**Evidence（票 22 实现者顺手看到，我复核了路径）**：指针按下走 `press_the_grid → cell_clicked_ → select_key`，而 `select_key` 对这类行是拒绝（"a key belongs to a bone or a morph"）；`time_cell` 那条门处理得对（记下 row+frame、`present=false`），所以两条门说了两件事。

**Blocked by:** 22

**Status:** ready-for-agent

- [ ] 指针那条路改走 `click_cell`（或与 `time_cell` 同一条路），两条门对同一件事给同一个答案。
- [ ] 点模型行的菱形：**0 行 FAIL**，`time_view` 的 `selected_key_present` 为 false（不点亮红），播放头按规则移动。
- [ ] 点骨头/表情行的菱形：仍按票 22 的样子变红、`present=true`、row/frame 对得上。
- [ ] `readings/16`–`23` 八套仍全过；像素基线不变。

## 不许碰

`select_key` 对行种类的语义（那是对的，错的是谁在调它）、时间视图的绘制、属性格、面板开合、算子表（不新增算子）。

