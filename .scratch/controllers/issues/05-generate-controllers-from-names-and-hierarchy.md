# 05: 按骨名与层级认出链，合成约束与控制器

**What to build:** 一条会话算子：按 MMD 的标准骨名与层级认出可用的链，为没有 IK 的部位（手臂）合成 IK 约束、
目标控制器与极向量，装进会话的约束图。模型自带 IK 的链不碰；名字含「捩」的骨排除出链；左右按名字自动派生；
认不出的部位点名而不是静默跳过。整件事是一次可撤销的事务。

**Blocked by:** 01, 02, 03, 04

**Status:** resolved

- [x] 在 01 的样机上生成后，读数报出「合成了几条约束、分别是哪些骨的链、每条的来源是生成」
- [x] 模型自带的腿 IK：生成前后逐字节相同（条数、链、限位都没变）
- [x] 左腕捩 不在任何链里；链是 腕 → ひじ → 手首，末端是 手首
- [x] 左右两处都生成到，且两处的链长与限位设置对称
- [x] 在 miku 上生成：手臂那一对出现，腿的一字不变
- [x] 认不出链的模型（没有手臂骨名）点名拒绝、什么都不写
- [x] 撤销一次，图与动作都回到生成之前
- [x] 生成完立刻折叠与源动作逐字节相同（与 07 联测，票里写明这一条跨票）

## 票面：生成规则

- 认链：链是「腕 → ひじ → 手首」，末端是手首，肩在链之外；左右按名字里的「左 / 右」派生（两侧的标准骨名就是
  `src/mmd/names.h` 里那几对常量）。层级必须对得上：从手首沿父骨往上走到腕，中间的骨只许是ひじ（正好一次）与
  捩り骨，其余一律按名拒绝。链的 links 是 [腕, ひじ]，末端是 手首。
- 捩り骨：名字含「捩」的骨留在层级里，不进任何一条链。这个记号不是新写一个字面量，而是
  「标准骨名 左腕捩 比 左腕 多出来的那几个字」，所以它与 names.h 那一份同源。
- 模型自带的 IK 不碰：装进会话的图 = 模型自己那一条派生（构造函数、骨数、限位一格不改） + 这一批合成的。
  一条链上的任何一根骨（腕、ひじ、手首、以及中间那些捩り骨）被模型自己的某条派生约束覆盖、或者它自己就带
  `ik.enabled`，这一侧就不生成，并在答案里点名是哪一条自带 IK 挡住了哪一根骨。
- 认不出的部位点名，不猜：三根标准骨名缺哪一根、或者层级对不上（链上出现既不是ひじ也不是捩り骨的骨、
  ひじ不在链上、腕没有父骨读不出捕获空间、链在静息时有长度为零、极向量两侧都无从取值），都按名拒绝。
  两侧都认不出来时整件事按名拒绝、一个字节都不写。

### 命名规则（本票写入的契约）

控制器名是 ASCII、稳定、由「侧」派生，且不许与任何一根骨同名：

| 侧 | 目标控制器（IK 目标） | 极向量控制器 |
|---|---|---|
| 左 | `left_arm_ik` | `left_elbow_pole` |
| 右 | `right_arm_ik` | `right_elbow_pole` |

- 一根骨叫这个名字时按名拒绝（不改名硬上）：名字与骨同名就把 04 的「名字是不是骨」判成骨，值会跑进骨键里。
- 动作里已经有同名控制器轨道时：它带着键 → 按名拒绝（生成绝不改动作，也绝不丢键）；它不带键但捕获位置不一样
  → 按名拒绝，`force` 才替换（整体仍是一次事务）；它不带键且捕获位置一模一样 → 认作已经在那里，不重造。
- 约束名是 `arm_ik.<侧>`（`arm_ik.left` / `arm_ik.right`），`source=controller`。

### 两个控制器与它们的 rest

每条链两条控制器轨道（票 04 的 `ControllerTrack`），都不写任何键：

- `parent_bone` = 链根骨（腕）的父骨（样机上就是肩）。
- 目标控制器的 `rest` = 末端（手首）的静息世界位置在父骨空间里的坐标，即 `inverse(parent_world) * 手首位置`。
  于是零偏移就是手臂此刻的姿势：抓它、拖它，链才动。
- 极向量的 `rest` 取在**能让肘朝外拐的那一侧**，用链的几何算，不写死某个数：
  1. 先取肘此刻相对链线（腕→手首）的那一侧（链在静息时已经有弯，就保持它，静息姿态仍是不动的解）；
  2. 链是直的（垂足长度低于链长与服务骨偏移的 1e-3 相对阈值）就取**链根相对于肩的那一侧**——这就是「朝外」；
  3. 两侧都退化（肩正好落在链线上）就按名拒绝，不猜一个方向。
  极向量的世界位置 = 腕的位置 + 那个方向 × 链长（腕→手首），再按同一条 `inverse(parent_world)` 捕获。
  样机上（臂长 2.8）：左 `rest`=(3.8, -0.2, 0)、右=(-3.8, -0.2, 0)（左肩 / 右肩的空间里）。

## 票面：读数与拒绝词

- 算子的答案里带 `ik_graph` 那条阅读的五格，与单独点 `ik_graph` 读到的一样：
  `ik_graph_constraints`（图里几条）/ `ik_graph_derived`（几条来自模型派生）/ `ik_graph_generated`
  （**几条是这里合成的**）/ `ik_graph_driven_frames`（这一份动作里被控制器键驱动的帧）/ `ik_graph_source`。
  这个动作装进来的图 `ik_graph_source=controller`（既有的一半来自模型、又有生成的一半，来源说的是「谁装的」）。
  样机上：constraints=4、derived=2、generated=2、driven=0、source=controller；miku 上：12 / 10 / 2 / 0 / controller。
- 答案那一句自报「合成了几条、哪几条链（两侧的骨名）、造了哪几个控制器、模型自带的那几条没动」，拒绝时列出每一侧
  点名的理由。状态格：`undo_depth` 加 1（整件事一次事务），`dirty`=true，动作本身一个键都不写。
- 拒绝词（都点名、都不写）：没有标准骨名 / 层级对不上 / 被模型自带 IK 覆盖 / 控制器名与骨同名 / 同名轨道带键 /
  同名轨道捕获位置不同（未 `force`）/ 手上这份图不是「派生 + 这一批合成」的那一份（未 `force`）。

## 票面：给 06 / 07 / 08 的契约

- **06（拖控制器）**：生成的控制器就是 `left_arm_ik` / `left_elbow_pole` 这两对名字；它们不是骨，值住在
  `controller_tracks` 里，键是相对 `rest` 的偏移（父骨空间），零键 = 停在捕获位置。写入只有
  `set_controller_value(name, frame, position, rotation)` 一处；它现在把非骨控制器的写入记成一笔
  `EditDeltaKind::ControllerKeys`（`had_track/has_track`、捕获形状的前后、`frame` 与 `had_key/has_key`、
  键的前后），所以**一次拖拽一次撤销**直接用这一档，不必新造。约束上的 `goal_controller` / `pole_controller`
  就是这两个名字，解算时用 `read_controller_value` + `controller_in_world` 拿到世界位置。
- **07（折叠）**：折叠要从**会话的动作**里读控制器的键（`Motion::controller_tracks`），不是从 VMD 里读——
  VMD 没有控制器轨道的位置，所以 CLI 那条 `collapse` 对生成的图按名拒绝（拒词点名解析不到的控制器；本票把
  这条拒词也钉住了）。要读什么：控制器 → 这一帧的值（`sample_controller_track`）→ 父骨这一帧的世界变换
  （`controller_in_world`）→ 解 `solve_internal_ik`（极向量作为 `IkPole` 输入）→ 把结果写成链上的骨键
  （腕、ひじ，末端由求值跟出来），然后删掉这一段里那些控制器的键。驱动帧 = 这张图的控制器在这一份动作里有键的帧
  （`ik_constraint_graph_driven_frames`，今天既数骨键也数控制器键）。
- **08（菜单）**：菜单行 `mmdm_action_build_controllers` 接到算子 `build_controllers`（会话动作，`--force` 一个开关，
  取值 on/off）；动作 id 与 `mmdm_action_build_ik_graph` 同一张表、同一个 landing（`AppActionLanding::Operator`）。
  算子这一侧已经可点（`session_decls` 里新增的那一行，`SessionLibraryDoor::build_controllers`）。

## Comments

做了什么：

- 新增 `src/eval/ik_generate.{h,cpp}`：只读模型，按标准骨名与层级认链、算极向量那一侧、拼出约束与两条控制器
  （都不带键）；被模型自带 IK 覆盖的一侧点名跳过。
- 新增 `src/session/timeline_controllers.cpp`（`TimelineSession::build_controllers_from_model`）：派生 + 合成装成一份图、
  名字冲突与「图不是这一份」的拒绝、写前的模型对账（在带计划轨道的模型副本上过一遍
  `ik_constraint_graph_matches_model`）、一次 `EditGesture` 里写 2~4 条控制器轨道 + 图并记成 4~5 笔 delta。
- 两个口子（04 留的旧账）：`add_controller_track(motion, name, parent_bone, rest)` 是唯一的建轨入口，
  `set_controller_value` 仍然按名拒绝、不造壳；`EditDeltaKind::ControllerKeys` + `apply_controller_key_restore`
  让非骨控制器的写入与整条轨道的丢掉都进撤销账（`set_controller_value` 那一半也接了，06 直接复用）。
- `ik_constraint_graph.cpp`：控制器名现在按 `locate_controller` 解析（骨，或动作里的控制器轨道），旧拒词里
  「this build has no controller store yet」不再成立；驱动帧既数骨键也数控制器键。
- 会话面：`session_decls` 只加 `build_controllers` 这一行（参数 `force`），`session_rows`/`app_session_edit` 各加
  一条实现，答案带 `ik_graph` 五格。没有动 `app_session.cpp` 的动作表。

在哪被判：`tests/test_242_generate_controllers_from_names_and_hierarchy.py`（31 例，全绿；跑法与读数见 Comments 末尾）。期望值来自样机自己的
骨表与静息坐标（`inspect`）、MMD 标准骨架的名字与票面的命名规则，不来自被测实现。先红后绿跑了四次注入
（故障从副本注入、从副本还原）：

1. 把捩り骨塞进 links → 4 例红：`'左腕捩' unexpectedly found in ...`、`the chain links are ['左腕', '左腕捩', '左ひじ']`
   （期望 `['左腕', '左ひじ']`）。
2. 装图时丢掉派生那一半 → 4 例红：`the derivable constraints changed name set ... ['pmx_ik.20.左足ＩＫ', ...] -> []`、
   `the reading says 0 are derived from the model`（期望 2）。
3. 生成的那几笔不进撤销账 → 2 例红：`undoing the generation did not put the project back (graph + controller tracks
   together): 3948 vs ...`、`the controller 'left_arm_ik' outlived the undo`（期望 `missing`）。
4. 极向量取到内侧 → 1 例红：`right: the pole vector is on the wrong side of the chain (cosine ... is -1.000000)`。
5. 把「图不是这一份」的守门关掉（未 `force` 也覆盖）→ 2 例红：`a graph that is not the one this action produces
   was replaced without force`、以及强制那一笔的撤销对比（它把 41 那一条当成「之前那一份」）。

判不了什么（写清，不改宽成永远绿）：

- **整份带生成控制器的图经 CLI `collapse` 折叠**：VMD 没有控制器轨道的位置，所以那条路对生成的图按名拒绝
  （模块里把拒词与「什么都没写」钉住了）。因此第 8 条今天判的是：生成一个键都没写（`ik_graph_driven_frames`=0、
  动作那一节前后逐字节相同），并且用现成 `collapse` 折这一份动作 + 同一会话派生出来的那份图，得到源动作的字节。
  「折叠看得见生成的控制器」这件事的判据在 **07 的会话折叠**上，它与本模块的联测点在契约那一节写清了。
- 「已被模型自带的 IK 覆盖的手臂链不碰」那条分支：仓里没有一份「手臂自带 IK」的样机（miku 与 arms-without-ik
  都声明手臂没有 IK），所以这一支只由实现自己的拒绝词覆盖，**没有判据**。要判它得加一份这样的样机，或让
  test_236 那一份规格长出第二个变体。
- 极向量在链本来就有弯的模型上的取法（第 1 条优先）：miku 的手臂链有弯，但它只判到「捕获在肩的空间里、
  且是控制器」。弯链上「肘还是朝原来那一侧」没有单独判据。
- `force` 换掉一条**捕获位置不同**的同名轨道：没有判据造这种现场（模块判的是「图不是这一份」时未 `force`
  按名拒绝、`force` 覆盖、撤销把那一份还回来；这条在 `AGraphThatIsNotThisOneIsRefusedUnlessForcedTest` 里）。

留了什么旧账：

- `ik_graph` 那条阅读的声明文本（`session_decls` 里别人的行）还写着来源是 none / model / project / file，
  而这个动作装进来的图来源是 `controller`。改那一行属于 08 的地盘（它要动菜单与那几条说明），本票只加自己那一行。
- CLI `collapse` 的控制器目标分支仍然按 `skeleton.find(goal_controller)` 取目标骨的世界位置；生成出来的控制器
  不是骨，今天到不了那一条（对账先按名拒绝）。07 的会话折叠要改成读控制器自己的值，否则「折叠看见生成的控制器」
  永远只有一条腿。
- 「同名轨道带键时按名拒绝」没有判据（没有一份样机让生成的名字先被别的东西占住）。

给后面票的契约：见上面那一节（06 / 07 / 08 各一条）。

跑法与读数（在本工作树 `c05/build-controllers` 上真跑）：

- `mise run build` → 绿。
- `mise run test --pattern 'test_242*' --no-build -j 7` → `passed 31, failed 0, errored 0, skipped 0, unknown 0`。
- 整档快档 `mise run test --no-build -j 7`（收尾那一次，跑在提交 f903384f 上、`dirty=no`）
  → `cases=1754 passed=1754 failed=0 errored=0 skipped=0 unknown=0 => green`，读数在
  `build/test-results/20261026T202458Z-fast-j7.txt`。
- `mise run lint` → 干净。
