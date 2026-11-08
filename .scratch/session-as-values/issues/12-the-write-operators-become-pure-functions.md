# 12: 写算子成为值的纯函数（eval 的写点与借条）

**What to build:** `src/eval` 里今天原地改 `ModelInstance` 的那 63 处写点与 8 处约束图写点，改成对不可变值的纯函数：读旧值与一次编辑，造出新值，交出这一笔的 delta 与`removed`。借条（`InteractionContext`）跟着从"带可写 `Scene`/`Scene*`/`ik_graph*`/`EditJournal*`"换成"const 编辑数据 + 可写的那一份 + 派生量与其键"，于是"只读的调用写不了输入"由类型保证，而不是由纪律保证。

这一票是票 02 删掉 `Scene`/`ModelInstance` 的前置：不先把它做完，02 的"整树零命中"与"一次编译通过"不可能同时成立。

**Blocked by:** 01

**Status:** resolved

- [x] 借条那一格（`ctx.scene` 与 `ctx.ik_graph` 归零）并进票 02：它要求会话手上有 `EditData`，与票 02 的 B1 互为前提
- [x] 每一条写算子都是纯函数：同一条调用落在同一份旧值上造出同一份新值（同身份），旧值一个字节不变
- [x] 逐字保留今天的拒绝文本（例如 `motion_edit.cpp` 那条同名骨键的 AMBIGUOUS 拒绝）、`stale_max_frame_warning` 的读法与图经文本往返的那条路
- [x] `MotionSampler` 不再按"某一格表的指针"记有序帧表，改为按值取"这一帧两侧最近的一对键"（键图给这一条查询）
- [x] 借用签名里没有 `ParsedAssetCache`（`src/eval` 与 `src/physics` 在 `src/session` 之下）：资产按位置以只读表（`const ModelAsset *` 的序列）交进来
- [x] 本票自己写进迁移账本的第四节：`src/eval`（含 `src/core` 里被改到的写点）的每一行「位置｜旧写法｜新写法｜归属批次」，与本票同一次提交
- [x] `mise run build` 绿、`mise run test --tier fast` 绿

## Comments

范围裁定（领队）：允许在同一分支上连续提交、合并前 squash 成一条；每一次提交都必须编译与快档绿，且只让旧写法变少。写门的 delta 不要求与今天算子产生的 delta 逐格相同——撤销史是一串旧值（票 02 的 B2），delta 只喂读数；判据上以"撤销/重做后状态逐字节相同"为准。
(End of file - total 21 lines)

分层裁定（领队）：值层的叶子搬进 `src/core`，仍是既有库，不新开层。`merkle`、`CanonicalBytes`、`PersistentVector`、`PersistentKeyMap`、`VectorElementBytes` 的六族特化、四种轨道值与 `MotionValue`/`StaticValue`/`GraphValue`/`CameraTrackValue` 归 core（`src/eval` 与 `src/physics` 在 `src/session` 之下，看不见 session 的类型，而采样器与写算子必须在值上工作）。`EditData`/`ModelValue`/`ProjectValue`/`ModelRecord` 留在 session。搬家是一次纯搬：只改 include、文件路径与 CMake，不改一处行为，一次提交。

命名空间裁定：搬进 `src/core` 的值层叶子不许继续住在 `mmdm::session`——目录与命名空间说的是两件事会迟早骗人。搬完单独来一条纯改名提交（改到 `mmdm`），只改限定名与 include，不改行为，然后才动 `ModelInstance::motion`。

遍历裁定：值容器不给 `begin()/end()`。整条轨走一遍写成 `for_each`，要某一帧的键写 `find` 或 `neighbourhood_of`，按下标取写 `at`，只有确实要一份拷贝的地方（编码、交换格式、器械里的定义）才用 `to_a_sequence`。理由：范围 for 在一棵树上意味着一次遍历，而它的代价在调用处看不见；`for_each` 把这层意思写出来。它不是禁令那五种，但它会让「整条轨走一遍」看起来像 O(1)。

临时分支裁定：一次原子改动跨轮时，允许在 `mig/core-motion-wip` 这类临时分支上连续提交，条件是 `mig/core` 永远停在最后一个绿提交上；临时分支上每个提交的信息要写清「现在还编不过/还差哪几组」；回到 `mig/core` 时用 `merge --squash` 落成一条绿提交，判据要在那一条上跑过。不准把临时分支当长期分支留着：那一条落地后删掉它。

追补裁定（票 02 的 B1 开工时）：`EditData` 与十五道写门下移到 `src/core`。理由是它顶替的那个类型（`Scene`）本来就在 core，而 ADR 0049 与 0054 要求「读上下文只含 const 编辑数据」——类型不可见就写不出这句话。一起下移的还有 `ModelValue`/`ModelRecord`/`ProjectValue` 与 `PhysicsProfile` 这类纯值头；工程文档（`ProjectDocument`）留在 session，它只服务装载与存盘。这句覆盖上文「留在 session」那一句。
