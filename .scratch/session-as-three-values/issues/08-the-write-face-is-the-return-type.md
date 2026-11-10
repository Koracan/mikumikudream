# 08: 写面等于返回类型

**What to build:** 算子的返回类型说出它写哪几份值（不写、写编辑数据、写视图、写两者、以及和编辑史有关的两种）。注册表那一格由类型算出来，注册只接受与声明相符的返回类型。今日用得上五种，另外三种要能说出它们是空的。

**Blocked by:** None (can start immediately)（实测修正：它是 07 的前提，不是 07 的结果）

**Status:** ready-for-agent

- [ ] 写面只有一处来源：类型。注册只接受与写面相符的返回类型（编译期），**不写「表等于类型」的普查判据**——那会为了比较两处而造出第二处
- [ ] 反证：把一份不写编辑数据的算子改成返回带编辑数据的形状，构建失败（原文贴出）
- [ ] `--api-json` 的写面从两格变三格，历史那两跑（有窗口与无窗口）的分布被解释

- [ ] 先做**壳**（无行为变化、独立可绿）：`Answer` / `AnswerWith<EditData>` / `AnswerWith<View>` / `AnswerWith<EditData, View>` 四种载荷 + 由返回类型算写面的 trait + 注册处 `static_assert`。一个算子都不换
- [ ] 再换实活：写编辑数据的算子返回 `AnswerWith<EditData>`；`take_the_edit` 那 14 处（11 在 `eval/motion_edit`、1 在 `motion_curve_edit`、各 1 在 `camera_edit` / `camera_key_edit`）改成把新值放进返回值，门把值交给会话，此时才删 `Session::take_the_edit`

## Comments

实测来源（票 07 第一步）：(s        ) => Q + s + Qtake_the_edit(s        ) => Q + s + Q 是 (s        ) => Q + s + QSession(s        ) => Q + s + Q 六个虚函数里唯一从实现体内部被调用的一个，14 处；其余五个只有门在调。所以返回类型是它唯一的替代品——08 必须先于 07。

