# 05: 世界成为资源

**What to build:** 内存里只剩一份世界；它是资源不是值，位置是它的内部账。世界键是两把：物理输入摘要与按物理骨集投影的求值。世界与求值交出来的单位是姿态，画面、装配、骨矩阵流只吃姿态。快照环只服务导出预览。诊断读数成形。

**Blocked by:** 04

**Status:** resolved

- [x] 世界只有一份，"站在哪一帧"与"结果旧不旧"这两格删除，位置只在世界内部
- [x] 世界键是两把；物理骨集在读的时候算并按哈希备忘，写门不付它
- [x] 写一个物理碰不到的键不重建世界；写一根带刚体的骨一定重建
- [x] 画面、装配与骨矩阵流不碰世界，只吃姿态
- [x] 命中时世界一步都不走
- [x] 快照环只服务导出预览；自证失败只丢该一条，不上升为错误
- [x] 诊断读数给出重建次数、快照恢复、重放帧数、命中与否、耗时，且只报这些，不报位置

## Comments

落地：`faf8ef5d`（59 文件 +1180/−774）。两把键是 `WorldKey{inputs, evaluation}`：inputs 是物理输入的摘要（含起始帧——另起一个起始帧就是另一个世界），evaluation 只对**物理骨集**投影，骨集在读的时候算、按资产与图身份备忘（上限 4 条）。位置只在 `PhysicsStepper::readings()` 里；`state` 的 `world_frame` 与 `world_results_stale` 两格已删。

读数：`[T417] A: rebuilds tip 1 -> 1, rod -> 2`（写物理读不到的骨不重建、写带刚体的骨重建一次）、`[T417] B: miss substeps=50 hit substeps=0 elapsed_ms=0.0407`、`[T417] C: straight=ffcb467c653eca17 by the way=ffcb467c653eca17`。两条反证真红过：键退回整份编辑数据身份 → `writing a key on 先端 ... rebuilt the world: rebuilds 1 -> 2`；命中照样推一拍 → `the world took 1 substep(s) on a hit: a frame the cache answers does not walk the world`。

收尾时抓到一处产品侧回归（不是判据不灵）：实时预览把整把键都采纳了，于是「输入那一半」（装着哪些模型）也被悄悄换掉，一份在空工程上建出来的世界此后永不重建——`test_174` 的红就是它。修法是只采纳求值那一半、输入那一半不同就重建；判据一个字没改，改回产品侧三跑三红、修好后六跑六绿。

留三件事给后面：①`wanted_world_inputs` 把起始帧与预览起点文本混进 inputs 摘要，所以每次换预览都会重建一次世界——若这条成本在读数上露头，应把这两格拆成键的第三个字段；②`timeline_edit.cpp:490` 与 `timeline_gesture.cpp:82` 仍按 `world_readings().world_frame` 做判断，那是位置从后门回到「会话的坐标」，应收成按键判；③`[RERUN]` 那一行仍打印 `world_frame=…->…`，它是世界自己对自己这一跳的交代，可以留，但要想清它与「位置不是读数」的边界（留给票 10）。
