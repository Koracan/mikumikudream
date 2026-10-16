# a-verdict-must-not-depend-on-load：落地编排与现场

口径、清点、票面全在 `spec.md` / `census/` / `issues/`（上一棒已提交 `ff9a52d2`）。本文件只记**这一棒怎么派、落在哪、到哪了**。

## base 与工作树

- base 提交：`06a88211`（写这份文件时的 main）。开工时工作树不干净，那两处（`src/control/control_port_declaration.cpp`、`tools/control_port_prose.md`）是 **cli-session-host 票 17 在飞的活**，不属于本族：不碰、不提交、不 rewind。
- 一票一工作树：`git worktree add -b load/NN ../mmdm-wt-load-NN 06a88211`；一票一 commit，前缀 `load:`。
- 集成在主树（跑档位）；工作树做完就退休。

## 波次（编号即依赖序，票面里写 Blocked by）

1. **01 / 04 / 07**（blockers 全空，三棵互不相干的树）
2. **02 / 05 / 10**（← 01、01、04）
3. **03 / 08**（← 02、05+07）
4. **06 / 09**（← 05、08；06 那条扫全仓的活排在 08/09 之后，免得两边改同一批模块）
5. **11**（← 05/06/07/08/09/10，结构判据排在所有转换之后，不放豁免名单）
6. **12**（← 11：ADR + 测试准则 + 集成读数 + 同机两棵树并行的读数）

## 临时纪律（随本族落地退场）

- **整跑使用权只有一份**，由 lead 分配：谁握着跑整跑，同机别人不跑整跑（本族自己的 ticket 12 要交一份「两棵树并行各跑一趟」的读数 = 这条纪律退场的现场）。
- 在飞的整跑期间，各工作树**只用窄 pattern**（`mise run test --pattern <模块>`）与只读检查；要跑整跑先向 lead 报一声。
- `mise run bench` 要在**安静**的时候跑（它自己就是那个安静括号），不与任何整跑并排。
- 工作树的 `mise run build` 是各树自己的 `build/`；整跑锁按 checkout 分，两棵树互不挡。

## 进度

| 票 | 状态 | 分支/commit | lead 读数 |
| --- | --- | --- | --- |
| 01 停滞检测成为唯一那道界 | dispatched | `load/01` | |
| 04 负载声明退场 | dispatched | `load/04` | |
| 07 产品侧一条具名的按住缝 | dispatched | `load/07` | |
| 02 死得看得见 | blocked (01) | | |
| 03 未判定 ≠ 判定为否 | blocked (02) | | |
| 05 等待原语去掉数字 | blocked (01) | | |
| 06 调用点跟随 | blocked (05) | | |
| 08 抢时间窗的那几条按构造改写 | blocked (05,07) | | |
| 09 共享资源每臂独占 | blocked (08) | | |
| 10 计时读数住进 bench | blocked (04) | | |
| 11 自检档那条结构判据 | blocked (05-10) | | |
| 12 口径与纪律落纸 | blocked (11) | | |
