# 09a: 时间线机器搬进算子层，编排重写

**What to build:** `TimelineSession` 那一台机器（求值、世界、帧记事本、末尾、拾取几何、视口装配的解法）搬进算子层，编排按新会话重写。它是票 09 切出的第一半；手柄机器是 09b。

**Blocked by:** 08（史三写者）落地

**Status:** ready-for-agent

- [ ] 机器住在算子层，它自己不再持有任何缓存（见下"机器不持缓存"）
- [ ] 世界那一格进 `DerivedStore`（`WorldKey` 命键）：`PhysicsStepper` + `PhysicsWorldReadings` + `WorldLedger`
- [ ] 求值器与姿态表也进存储（按编辑数据身份命键，当前帧在格内部）
- [ ] 三个范围/两条算子的债还清：`digest --scope frame`、`world_diagnostics`、`reset_physics`
- [ ] 旧树一行未动
- [ ] 器械加若干步：`set_frame` 走一步、世界重置一次、`digest --scope frame` 答得出

## 决策：机器不持缓存，缓存在存储里

机器是**编排**（先取哪一格、按什么顺序调、拿谁当主语）。每一份缓存都是 `DerivedStore` 的一格，理由有一条是决定性的：**预算只有一个主人**。存储的 `settle()` 在口的最外层收尾时结算；任何"住在机器身上的缓存"都看不见这份预算，也丢不掉——那就是无界内存。

于是：

| 现在住在 `TimelineSession` 身上的 | 新家 |
| --- | --- |
| `SkeletonEvaluator` + `PoseSet` + "resident 身份" | 存储的一格，键 = 编辑数据身份（当前帧在格内部，每步往前走格内的游标） |
| 世界（`PhysicsStepper` + 读数 + 账） | 存储的一格，键 = `WorldKey`（start/prev/now 那几格） |
| 帧记事本 | 存储已有的 `frames` 格（键是帧身份那五格，会话序号那格删） |
| 末尾、视口装配、拾取几何 | 算法搬；缓存（若有）也是存储的格 |

## 债（票 05a4 与 05a6 留下的，必须在这一票关上）

- [ ] `digest --scope frame` 重新答得出：键由帧号、起始帧、预览、视图帧键、编辑数据身份组成（**没有会话序号**）。
- [ ] `world_diagnostics`：读世界那一格的账（七格：world_builds / snapshot_restores / replayed_frames / hit / substeps / steps / elapsed_ms）。
- [ ] `reset_physics`：把那一格换掉（不是置一个"失效"旗子还留着载荷）。
- [ ] 通则：**票 10 之前，新层不许留下任何一条永久拒答的产品范围。**

## Comments

这一票最贵，也最容易走偏。走偏的样子：把 `TimelineSession` 整个搬过去改个名字。搬的是算法与它的编排，不是那个类——旧树那个类型的每一格都要在这一票里说清楚去了哪（表见上）。搬完旧树那一段仍在（票 11 删）。

切法：先世界（它最独立，且能立刻还 05a6 的两条债），再求值器与姿态表，最后拾取与视口装配。
