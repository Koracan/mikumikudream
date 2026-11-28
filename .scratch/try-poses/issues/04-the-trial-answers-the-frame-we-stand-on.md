# 04: 试算：当前帧的真实报告

**What to build:** 一条新算子 `try_poses(frame, candidates)`，Visible 注册，参数类型的闭集加一格结构化的候选组。这一票只做 `candidates` 为空的那一半：答案报会话当前站着那一帧的真实报告——部位对自动成对、按顶点档位分三档、扣掉静置基线、每次穿透带归属。骨侧部位取表示枠，顶点侧取材质，档位由主导权重那根骨是不是物理骨骼决定；顶点到骨的反向索引、顶点侧部位、档位与静置基线都按资产版本算一次、住派生存储。帧不是当前帧、或会话不在导出预览时具名拒绝。

**为什么它是真事：** 这是整条判定的竖切。它一旦在，写脚本的人手上一把尺子就有了，而"降了多少"从此有一个能当分母的零点。

**Blocked by:** 02

**Status:** done

- [x] 空候选答出三档各三个数与归属，归属指向那一对部位、那个顶点与深度；数字与样机说明里手算的深度一致到小数点后两位。
- [x] 同部位内部的穿插不计——一样机场景判得出来。（「与被测顶点共用顶点的三角形不计」这半条按 tech lead 的裁决作废：换成顶点到三角形的有符号距离之后它恒为空，实现里不留这条条件。）
- [x] 顶点侧部位取**资产顺序里第一个引用该顶点的材质**——跨材质共用顶点的那份样机判出来了：帧 10 读到 1 个顶点、最深 1.00、平方和 1.00，`worst` 的两个部位是 (受け材質, 共有材質)、顶点 3。反证：把「先到先得」临时改成「后来者覆盖」，同一帧变成 0 个顶点、`worst` 是 null，几何一个数没变。落在 `tests/test_170` 里。
- [x] 扣基线：静置那一帧的答案里，天生交叠的那一对超阈顶点数为零。
- [x] 帧不是当前帧、会话不在导出预览，各是一次具名拒绝，名字说得出是哪一条。
- [x] 反证：把基线那一格换成零，判据必须红并点名是哪个数变了。

## Pinned by the tech lead（实现前已定，不要重新讨论）

同一条决定里没写到的三处空档，由我按 ADR 0061/0062/0063 的口径补齐；补的两条已写进 ADR 0062 的正文。

### 参数类型那一格：`TurnGroups`

- `ParamType` 闭集加一格 `TurnGroups`；`param_type_name` 答 `"turn groups"`；`type_expectation` 答英文一句（一条 turn 是五项：骨名、轴向三个数、角度）。
- 值是一个 trivially copyable 的定长结构：`kTurnGroupsAtMost = 32` 组、`kTurnsAtMost = 96` 条 turn（全场合计，组与组之间按边界切分）、一条 turn 固定五项 `bone, ax, ay, az, angle`。超出上限是**具名拒绝**，不是截断。
- **位置式，不是字典式**：一条 turn 在 Python 侧是一个五元列表 `["bone.leg", 0.0, 1.0, 0.0, 12.0]`，一个候选是若干条 turn 的列表，`candidates` 是这些列表的列表。理由：通道曲线的先例就是"四个数打包成一组"的位置式打包；而"骨名 + 轴向三个数 + 角度"这句话本身也是位置式的。不要给三项起名字（不起名字就没有第二份闭集要同步）。
- 取值格 `values` 留空（自由取值），一条 turn 的写进参数说明（`help`）里。
- 新增一个 `NativeValueKind`；`kind_of` 认得"列表的列表，每条是五项、首项 str、中间三项数、末项数"；`native_kind_problem` 为它加一格；`a_parameter_of_call` 加一个 case，逐项校验类别、按组切边界、最后一次 `put_param`。
- 既有那条 `ChannelCurves` 走过的坑要一起走：`put_param` 重载、`param_turn_groups` 读取器、`Registry::add` 的上限守卫、`ParamValue` 变体加一格、以及 `static_assert(std::is_trivially_copyable_v<ParamValue>)` 必须仍然成立。
- 包内散文 `tools/package_docs/api_doc_prose.md` 里那句"文本是 str、整数是 int……曲线是声明的通道名到四个数的字典"要就地改成也说到这一格。**不要**新增行：那份散文有 120 行的上限，现在用了 117 行。散文里不许点名任何东西（名字只能走 `{{parameter:x}}` 一类标记），也不许出现表格与裸数字。

### 答案的键名

照 spec 的接口契约，注册时照抄：

    frame: int
    model: string
    preview: string
    parts: { bone_groups: int, vertex_groups: int }
    approximation: {
      rigidly_followed_bones: int,
      bones_kept_at_truth: int,
      physics_stepped: bool,
      skipped_part_pairs: [ { a: string, b: string } ]
    }
    candidates: [
      {
        index: int,
        tiers: {
          hard_to_hard: { vertices: int, deepest: number, depth_squared_sum: number },
          hard_to_soft: { ... 同上三者 ... },
          soft_to_soft: { ... 同上三者 ... }
        },
        worst: { a: string, b: string, vertex: int, depth: number }   // 这个候选最深的那一次；一次都没有时是 null
      }
    ]

`skipped_part_pairs` 在这一票里是空表（这一票没有退路可走，全部部位对都要测）；它在票 06/08 才有内容。

### 部位与档位的两处空档（已写进 ADR 0062）

1. **三角形那一端的档位**：三个顶点里有一个是软的，这个面就是软的；三个都硬才是硬面。
2. **静置基线怎么扣**：按（顶点，部位对）逐条记静置姿态下的深度，判定时相减并在零处截断；截断之后**严格大于零**才算穿进去了。所以没有"阈值"这个参数，也没有一个魔法常数——静置那一帧的穿透数恒为零是靠这条代数关系，不是靠调参。三档里的三个数都只统计"算穿过"的那些顶点。

### 判定的两端都是顶点侧部位

穿透是"顶点 V 落进三角形 T 的内侧"，部位对是（V 的顶点侧部位，T 的顶点侧部位），两边都取材质。骨侧部位（表示枠）是另一个派生量，它的可观察面是 `parts.bone_groups` 与将来的"被跳过的部位对"；它**不参与**判定几何。这符合 ADR 0063 里"裙子的顶点当然挂腿骨上，只按骨分裙子就成了腿"那一段。


### 共用顶点那条规则为什么撤掉

票面原来有两条几何排除，现在只剩一条。

「与被测顶点共用顶点的三角形不算」按字面（三角形三个下标里含被测顶点下标）**恒为空**：同一个顶点、同一次蒙皮，位置逐位相同，角点到所在三角形的距离就是零，而判定是「截断后严格大于零」。它在任何样机、任何候选姿态上都不改变一个数。

往下追一层是它的来历：写这一轮 spec 的人在 Python 里用的是**最近顶点**那个度量——他的「有符号深度」其实是最近顶点法线的点积。在那个度量下，顶点到它自己、到它邻居的距离都是零，不排除就整片网格都在穿模。换成顶点到三角形的有符号距离之后，这条排除正好退化成恒等式，所以它是**被否掉的那个度量的残留**，不是这个度量需要的东西。ADR-0062 的正文已经改成这个说法。

所以不做它，也不留一条什么都不做的条件在代码里。网格接缝那一类天生的重叠由**静置基线**承担（ADR-0062 已经写着），不需要第二套排除。

**跨材质共用顶点那份样机仍然要造**，但主语换了：它判的是 ADR-0063 的另一半——一个顶点被多个材质的三角形共用时，取资产顺序里**第一个**引用它的那个材质。没有共用顶点时，每个顶点只被一个材质引用，这条规则一个字都用不到。

因此那份样机的两个可观察面是分开的：几何数（顶点数、最大深度、深度平方和）照常由深度那套算；**部位归属**（它落在哪一对部位里、`worst` 指向哪一对）由这条规则算。反证落在后者上——把「第一个引用它的材质说了算」临时改成「最后一个说了算」，归属必须变而几何数不变。


### 样机要改的那一处（已由 02b 落地）

`shared-corner-across-parts` 原来判不到那条规则，原因是**它的动作就是静置姿态**（一条 `bone_key` 在帧 0，位置原点、无父、无旋转）。判定扣掉静置基线之后，那份样机在任何帧都答全零——而「第一个引用它的材质说了算」这条规则的可观察面正是**归属**，没有非零的穿透就没有归属可看。

这不是判定的毛病，是样机的毛病：它要有一个**把两个面分开某一段**的帧。改法（我自己改）：在 `bone.sharer` 上加三个键，帧 0 与 20 在原点、帧 10 在 `(0,1,0)`。于是帧 10 上：

- 方片上抬到 y=1（内侧仍是 y<1），顶点 3（`holder` 的角，**不随 `sharer` 动**，因为它被第一个材质引用）在 y=-2 ⇒ 原始深度 3.0，减去静置基线 2.0 ⇒ **1.0**；
- 顶点 4、5 随方片上抬，它们到菱形那个 z=0 平面的深度仍是 1.0，减基线 1.0 ⇒ **0**；
- 顶点 0、2 同时在两个平面上 ⇒ 0；顶点 6、7 在外侧 ⇒ 0。

所以应当读到 `vertices 1 / deepest 1.0 / depth_squared_sum 1.0`，`worst = (受け材質, 共有材質, 顶点 3, 1.0)`。把规则临时换成「最后一个引用它的材质说了算」，顶点 3 就归 `sharer`，它到 `holder` 那个平面的深度是 0 ⇒ `vertices 0 / worst null`。这就是反证要看到的差别。

这份样机的字节要重造（它是这一轮新登记的，不冻结），`manifest.json` 的 `sha256` 与 `key_frames` 跟着变，`disciplines.md` 那一段的算式与数也要跟着改。
## Report

### 一句话

`try_poses(frame, model, candidates)` 在表里、Visible、三条参数（`frame` 必填、`model` 是钉、`candidates` 的类型是 `turn groups`）。这一票只答空候选：一次调用只答会话站着的那一帧，读导出预览在该帧已经模拟好的姿态，用渲染器那一条蒙皮算式蒙一次，按部位对量有符号距离、减掉静置基线、按三档分开，答出三个数、归属与近似自陈。

样机 `leg-through-skirt` 的三帧：第 0 / 24 帧三档全零、`worst` 是 null；第 12 帧 `hard_to_hard` = vertices 4 / deepest 0.75 / depth_squared_sum 2.25，`worst` = (脚, スカート地, 顶点 4, 0.75)。那两个名字是资产自己拼的 `material.name`，这个样机的材质名是日文的「脚」与「スカート地」。

### 改了什么（逐个文件）

- `src/operators/operator.h`：参数类型闭集加一格 `ParamType::TurnGroups`；值 `Turn`（骨名 + 轴向三个数 + 角度，骨名是 view）与 `TurnGroups`（`kTurnsAtMost` = 96 条 turn 平铺 + `kTurnGroupsAtMost` = 32 个组的边界 + 两个计数，定长、无堆，`std::is_trivially_copyable_v<ParamValue>` 仍然成立）；`ParamValue` 变体加一格；读取器 `param_turn_groups`；`NativeValueKind::TurnLists`；`put_param` 重载。`kTurnsAtMost` / `kTurnGroupsAtMost` 与 `TurnGroups::begin_of` / `end_of` 是那张平铺布局的唯一定义处。
- `src/operators/registry.cpp`：`type_expectation`（"a list of groups of turns, a turn a bone name, an axis of three numbers and an angle"）、`param_type_name`（"turn groups"）、`native_kind_problem` 的 `TurnGroups` 一格、`store_turn_groups` 与 `put_param`、`param_turn_groups` 读取器；`Registry::add` 的上限守卫照 `ChannelCurves` 那条改成同一条判据（一个参数声明的闭集不得宽过装它的值），`TurnGroups` 那一格用 `kTurnGroupsAtMost`。
- `src/host/python_module.cpp`：`kind_of` 认得"列表的列表的列表"（候选集 = 组的列表，组 = turn 的列表，turn = 列表；一层层只看形状，宽度与类别留给转换那一格，于是"一条 turn 是五项"这句话只有一处写）；`a_parameter_of_call` 加 `TurnGroups` 一格：先数总数，超 32 组 / 超 96 条各自具名拒绝，再逐项校验（五格、首项是 str、中间三项与末项是数）并按组切边界，最后一次 `put_param`；空列表被认成"空候选集"而不是"空的数表"。
- `tools/package_docs/api_doc_prose.md`：第 17 行那句枚举参数值的散文就地改成也说到这一格（"a turn group a list of groups where a group is a list of turns and a turn is a bone name and four numbers"）。行数仍是 117（上限 120），没有新名字、没有裸数字、没有表格：`tools/package_docs` 的两条文档自检因此都过。
- `src/eval/penetration_parts.h` / `.cpp`（新）：派生资产量的"标签"那一半——顶点侧部位、档位、顶点到骨的反向索引、骨侧部位。为什么不能塞进既有文件：它们是资产的两个分组的读法，既不是求值（`skeleton_evaluator` 已有 1374 行、只剩 126 行余量），也不是算子层的东西；`src/eval` 里今天没有这一份。
- `src/eval/penetration_depth.h` / `.cpp`（新）：判定的那一半——按部位一棵 AABB 树、到三角形的最近点与有符号距离、静置基线、逐（顶点, 部位对）的穿透清单。为什么不能塞进既有文件：仓库里今天没有任何 BVH 或自交代码，这是第一份；"几何索引 + 有符号距离 + 基线"是一个概念，和标签那一半分开住。
- `src/operators/derived_store.h` / `.cpp`：派生存储加一格 `PenetrationSlot`（键是资产的字节身份 `asset.key.text()`，照 `ChainPlanSlot` 的形状），`bytes()` / `let_it_go()` / 成员 / `DroppedCells::penetration` / `account()` 一行 / `order_a_cap_drops_them()` 一行 / `kDroppableCellCount` 9 → 10（`kDerivedCellCount` 因此 12）/ 那条次序注释加一句；新的门 `penetration_facts_of(asset)`；新的门 `skinned_positions_of(model, asset)`（`rig_machine()` 是 const，所以这个非 const 的门住在 store 上，里面调 `machine->skin_of(...)`；**没有**动 `derived_store.cpp` 里那条全局 `evaluate` 的 `SkinTheModels`）。
- `src/operators/ledger_family.cpp`：`kTheLedgerVersion` 11 → 12（多了一格）。
- `src/operators/trial_family.h` / `.cpp`（新）：算子与答案。为什么不能塞进既有文件：它是"试算"这一族的第一条，形状（参数、答案的键、近似自陈、两条具名拒绝）都是它自己的；`rig_family.cpp` 已经 930 行，而这条算子将来还要长出候选那一半。
- `src/operators/families.cpp`：`register_trial_family();` 一行。
- `tests/test_101_the_graph_leaves_the_edit_data.py`：`c_version` 的钉 11 → 12（那一格就是"逐格账的版本号跟着格子走"，多一格就得动它；判据的主语没变）。

### 派生量五样各自的形状

都住 `DerivedStore::PenetrationSlot` 一格，键是 `asset.key.text()`（路径 + 字节数 + 写盘时刻，照 `ChainPlanSlot`），值是 `std::shared_ptr<const PenetrationFacts>`，算一次、`builds` 只在新算时加一。

1. **顶点侧部位**：`std::vector<std::uint32_t> vertex_part`，每顶点一格 = 材质下标。按材质在资产里的顺序走 `vertex_index_count` 那几段索引，**先到先得**（后到的材质不覆盖），所以"被多个材质的三角形共用时取资产顺序里第一个引用它的材质"是这条推法的直接结果，不是第二处判断。没有任何材质的三角形引用到的顶点是 `kNoPart`（不进任何组、也不参与判定）。
2. **档位**：`std::vector<std::uint8_t> vertex_is_soft`，每顶点一格。主导权重 = `bone_weights` 里权重最大那一根（相等取先出现的），软 = `bone_is_driven_by_physics(asset, 那根骨)`（既有那一份，没有第二份）。同一趟里也留下 `vertex_bone`（每顶点主导权重落在哪根骨，-1 = 没有）。
3. **顶点到骨的反向索引**：CSR —— `bone_vertex_start`（`bones + 1` 格）+ `bone_vertices`（每根骨一段顶点下标）。它与 `vertex_bone` 是同一次扫描的两个写法（一个按顶点、一个按骨），不是两次推导。
4. **骨侧部位**：`std::vector<std::uint32_t> bone_part` 与 `bone_groups`。组 = **列了至少一根骨的**表示枠，按资产顺序编号；一根骨都没列的枠不成为组（"有骨的枠才是骨组"）；没进任何枠的骨归**组号最后一个**、只装这类骨的 unframed 组；一根 unframed 骨都没有时这一组不存在。骨侧的组数只出现在 `parts.bone_groups` 与将来的"被跳过的部位对"里，**不参与**判定几何。
5. **静置基线**：`rest_start`（`vertices + 1` 格）+ `rest`（`RestDepth{part, depth}`），每顶点一段。静置姿态 = 资产的绑定姿态：每根骨的世界矩阵就是它的绑定矩阵，于是每一条蒙皮矩阵是单位矩阵，走的是 `eval::skin_vertices` 那一条（渲染器的算式只有一份）；再跑**同一条**判定（`crossings_of_positions`），只留下真的穿进去的那些（顶点, 部位对）。没有交叠的顶点那一段是空的——记零与不记是一回事，所以不需要一个"零"的表示。

### 几何索引是什么

按部位一棵 AABB 树，一份：`PartMesh` 里有三角形槽（三个顶点下标）、叶子位置的槽排列（`order`）、节点数组（`Node{Vec3 lo, hi; first; count; second}`：`count > 0` 是叶子，它盖的是 `order[first .. first+count)` 那一段；`count == 0` 是内部节点，两个孩子在 `first` / `second`）、以及每槽一格的"这个面软不软"。

- 分裂按最长轴取中位（`nth_element`），叶子最多 4 个槽：**分裂由静置姿态定**，所以它是资产的函数，住在派生量里。
- **盒子不存**：每次判定用当时的姿势现摆一遍（`place_the_boxes`，逆序一趟 = 后序）。这是"一个索引服务每一个候选"的前提——姿势变了盒子就得变，而分裂不用变。
- 查询是"到这个部位最近的三角形 + 那个面的几何法线定正负"：深度优先 + 按盒距剪枝（`box_distance >= 最近距离` 就剪），所以它给的是**最近三角形**的有符号距离，不是"取最深的那个"。这一点是 ADR 0062 "量的是到那个三角形的距离"的直接读法，也是样机第 12 帧读到 1.00（不是 1.46）的原因。
- 面那一端的档位在索引里现成：三个顶点有一个软，这个槽就是软的。

**单次调用的实际耗时**（一次性的资产派生量不算：先跑一次让派生量与世界都落位，再量同一帧的 200 次）：min 0.014 ms / p50 0.040 ms / p90 0.065 ms / max 0.276 ms（`leg-through-skirt`，8 顶点、4 个三角形、2 个部位）。换一帧（世界要走一趟）另算：0.109 ms 冷、0.075 ms 再答一次。这与 spec 的 30 ms 门槛不可比——门槛说的是十八个候选、四十万面量级的模型，那是票 06/08 的 bench。

### 第 12 帧的完整读数

```
frame 12 hard_to_hard=(4, 0.75, 2.25) hard_to_soft=(0, 0.0, 0.0) soft_to_soft=(0, 0.0, 0.0)
worst={"a": "脚", "b": "スカート地", "vertex": 4, "depth": 0.75}
parts={"bone_groups": 4, "vertex_groups": 2}
approximation={"rigidly_followed_bones": 0, "bones_kept_at_truth": 6, "physics_stepped": false, "skipped_part_pairs": []}
```

- `parts.vertex_groups` = 2：两个材质各至少有一个顶点，所以是两个组；没有顶点的材质不是组（与"有骨的枠才是骨组"同一条判断）。
- `parts.bone_groups` = 4：资产里三个表示枠各自都列了骨（体 / 足 / 物理），加 `bone.loose` 所在的那个 unframed 组。**morph-only 的枠不算骨组**——这个样机没有那种枠，所以这条只在代码里成立，样机判不到它。
- `approximation.rigidly_followed_bones` = 0：这一票一步 turn 都不叠，没有骨是被另一个骨刚性带过来的。`bones_kept_at_truth` = 6：六根骨全部停在导出预览已经模拟好的真值上（这个数是该模型的骨数）。`physics_stepped` 恒 false（试算一步物理都不推）。`skipped_part_pairs` 空表：这一票每一对部位都测。

### 另外三根挂刚体的骨：实测被推动了

是的，被推动了，而且**答案里的数不受影响**。用 `dump_bones` 读同一帧的骨世界矩阵（平移那三格）：

```
--- frame 0
  スカート t= [0.0000, 8.0000, 0.0000]
  左足     t= [0.0000, 0.0000, 0.0000]
  布       t= [3.1343, 7.4988, 0.0000]      <- 刚体 rigid-body.ball（mode 1），被物理推走了
  袖       t= [4.0000, 8.0000, 0.0000]      <- rigid-body.capsule（mode 2）
  アンカー t= [5.0000, 8.0000, 0.0000]      <- rigid-body.plate（static）
  未登録   t= [6.0000, 8.0000, 0.0000]
--- frame 12
  スカート t= [0.0000, 8.0000, 0.0000]
  左足     t= [0.0000, 0.0000, 0.7500]      <- 骨键的位移，不是物理
  布       t= [3.1405, 7.4873, 0.0000]
  袖       t= [4.0000, 8.0000, 0.0000]
  アンカー t= [5.0000, 8.0000, 0.0000]
  未登録   t= [6.0000, 8.0000, 0.0000]
--- frame 24
  布       t= [3.1374, 7.4932, 0.0000]
```

`布`（cloth，动态刚体）确实被世界推动并从写回走到骨上，第 0 / 12 / 24 帧各在不同位置；`袖`（mode 2，physics_and_bone）与 `アンカー`（static）没动。**但这座样机的两根 quad 骨没有刚体，而 `布` / `袖` / `アンカー` / `未登録` 四根骨没有顶点**——所以物理推了这四根骨，一个顶点都没动，第 12 帧的答案仍然只有那四个腿顶点。这不是"判据写死成只有 4"，而是这个样机的几何恰好这样；将来给那几根骨挂上顶点，答案里就会多出别的档的读数（这也正是"导出预览在那一帧已经模拟好的姿态"该有的行为）。

### 反证（票面点名的那一条）：把基线那一格换成零

做法：在 `rest_depth_on` 开头直接 `return 0.0;`（一次性读数脚本里够不到派生量，所以临时改产品），重编，跑同一条判据。

红（原始输出）：

```
frame 0  hard_to_hard=(4, 0.25, 0.25) hard_to_soft=(0, 0.0, 0.0) soft_to_soft=(0, 0.0, 0.0) worst={"a": "脚", "b": "スカート地", "vertex": 4, "depth": 0.25}
frame 12 hard_to_hard=(4, 1.0, 4.0) hard_to_soft=(0, 0.0, 0.0) soft_to_soft=(0, 0.0, 0.0) worst={"a": "脚", "b": "スカート地", "vertex": 4, "depth": 1.0}
frame 24 hard_to_hard=(4, 0.25, 0.25) hard_to_soft=(0, 0.0, 0.0) soft_to_soft=(0, 0.0, 0.0) worst={"a": "脚", "b": "スカート地", "vertex": 4, "depth": 0.25}
[RESULT] RED
  frame 0 hard_to_hard: got {'vertices': 4, 'deepest': 0.25, 'depth_squared_sum': 0.25}, expected {'vertices': 0, 'deepest': 0.0, 'depth_squared_sum': 0.0}
  frame 0 worst: got {'a': '脚', 'b': 'スカート地', 'vertex': 4, 'depth': 0.25}, expected None
  frame 24 hard_to_hard: got {'vertices': 4, 'deepest': 0.25, 'depth_squared_sum': 0.25}, expected {'vertices': 0, 'deepest': 0.0, 'depth_squared_sum': 0.0}
  frame 24 worst: got {'a': '脚', 'b': 'スカート地', 'vertex': 4, 'depth': 0.25}, expected None
  frame 12 hard_to_hard: got {'vertices': 4, 'deepest': 1.0, 'depth_squared_sum': 4.0}, expected {'vertices': 4, 'deepest': 0.75, 'depth_squared_sum': 2.25}
  frame 12 worst depth: got 1.0, expected 0.75
```

第 0 帧那个数从 0 变成 4 个顶点、0.25（= 静置姿态下几何量本身就是 0.25 深），判据点名了是 `frame 0 hard_to_hard` 与 `frame 0 worst` 变；第 12 帧从 0.75 变成 1.00（几何量）——这正是"1.00 是几何量、0.75 是减过基线的量"那句话的两头。

还原（把那一行删掉）→ 绿：

```
frame 0  hard_to_hard=(0, 0.0, 0.0) ... worst=null
frame 12 hard_to_hard=(4, 0.75, 2.25) ... worst={"a": "脚", "b": "スカート地", "vertex": 4, "depth": 0.75}
frame 24 hard_to_hard=(0, 0.0, 0.0) ... worst=null
[RESULT] GREEN
```

### 反证（自测）：同部位内部不算

并行那棵工作树的样机还没落地，所以这条用一次性改动自测：把两个材质当成一个（顶点侧部位全给 0、所有三角形进同一个部位的索引），重编，跑第 12 帧。

```
try_poses 12 {..."hard_to_hard": {"deepest": 0.0, "depth_squared_sum": 0.0, "vertices": 0}, ..., "worst": null}
             "parts": {"bone_groups": 4, "vertex_groups": 1}
```

同一帧、同一副几何，从 4 个顶点 0.75 变成全零——布褶子互相穿那一条是真的。还原后仍是上面那份绿。

### 验收

- `mise run build` → OK。
- `--api-json`（GUI 那一份，以它为准）：

```
mmdm_gui.exe schema= mmdm.api/46 total= 116 visible= 73
mmdm.exe     schema= mmdm.api/46 total= 80  visible= 64
```

  主线是 GUI 115 / 72、CLI 79 / 63，各 +1；编号仍是 `mmdm.api/46`（这一轮的加号在第一张票，这一票不动它）。`try_poses` 在表里、`visible` 是 true、参数表是三条（`frame` required、`model`、`candidates`），`candidates` 的 `type` 是 `turn groups`、`values` 空。
- 两条具名拒绝（原文）：

```
frame is not the current frame -> RuntimeError | operator 'try_poses' failed: try_poses: refusing: this call answers the frame the session stands on, so --frame has to name it (this session stands on 12, the call named 13); nothing was done
session is not in export preview  -> RuntimeError | operator 'try_poses' failed: try_poses: refusing: a trial reads the pose the export preview has already simulated at this frame, and this session is in the 'real-time' preview (set_preview('export') puts it in the one a trial answers); nothing was done
```

- `mise run test --tier fast -j 8`：

```
[RESULT] passed 667, failed 0, errored 0, skipped 0, unknown 0
counts: cases=667 passed=667 failed=0 errored=0 skipped=0 unknown=0 => green
```

  （读数文件 `build/test-results/20261128T154733Z-fast-j8.txt`，跑在格式化之后的那一版源码上。）
- 包内文档的两条自检：`api_doc_problems` 与 `api_doc_internal_problems` 都是空表，散文 117 行。

### 两条"没做"的交代（直说）

1. **非空的 `candidates` 是第三条具名拒绝**，不是票面点的那两条之一：`"try_poses: refusing: this build answers the empty candidate set only, so --candidates has to be left out or left empty (it named N group(s)); nothing was done"`。票面说这一票只做空候选那一半，而静默把一组 turn 当没有会给出一个假的分——所以它按名拒绝。下一张票（候选那一半）把这条拒绝换成真的叠加即可。
2. **"与被测顶点共用顶点的三角形不算"没有实现**（tech lead 的裁决：换成有符号距离之后它恒为空）。我原来的实现里有一行 `skip_vertex`，已按裁决删掉，也没有为它留注释。

### 我够不着的文件

- `.worktree/02-fixture`（分支 `try-poses/02b-scenarios`）正在造"同部位内部不算"与"跨材质共用顶点"两份样机。前者我用一次性改动自测过（见上）；后者按裁决不再判"共用顶点不算"，而判 ADR 0063 的另一半——**顶点侧部位取资产顺序里第一个引用它的材质**。我这一侧的推法就是这条（按材质在资产里的顺序、先到先得），等那份样机落地后我会合 main 再判一次。
- 我这棵工作树的 `docs/adr/0062` 与票面正文还是旧的（tech lead 正在改）。实现按裁决走，文档那一侧等合 main。
- 这一票没有自己的测试文件：判据是 Python API 那一条接缝上的一次性读数脚本，读数不进产物（`.tmp/` 已 gitignore）。要不要把它落成 `tests/` 的一条，等 02b 的样机落地、两条规则都判得出来之后一次写。

### 想改的（没有动）

- `DerivedStore::PenetrationSlot` 现在是一次一算、按资产身份住一格；一个资产的 build 只在 cell 不命中时发生（`builds` 数得到）。派生量的字节进 `account()` 的 `penetration` 那一行，单独报。
- `place_the_boxes` 每个部位每次判定都重摆一遍盒子（`O(节点数)`，不是 `O(三角形数)`）。票 06/08 的"未受影响部位的几何索引"要摊掉的就是这一趟；这一票按"保持一份、简单、可测量"没有提前摊。

## 返工（验收后按 tech lead 的两条裁决改）

### 一、`model` 是**身份**，不是文件路径

改前：参数拿 `source_path()` 做字符串比较，答案也报 `source_path()`——那是这层"这次调用点的是哪个模型"的第二处。改后：参数照既有的那条门 `values::model_a_call_names(edit, view, param_named(...), param_text(...), &model, &refusal)` 解析（"没点名就站在选中的那个"与"点名了但不是身份就按名拒绝"都在门里，连拒绝的句子），答案报 `model_identity_cell(edit, model)`。

```diff
-    const std::size_t model = current_model(edit, view).index;
-    const ModelValue *held = model < edit.models() ? edit.model_at(model) : nullptr;
-    const std::string standing = held == nullptr ? std::string() : held->record().source_path();
-    const std::string pin{param_text(params, "model")};
-    if (!pin.empty() && pin != standing) { ... "is not the model this session stands on ('" ... }
+    std::size_t model = 0;
+    std::string refusal;
+    if (!model_a_call_names(edit, view, param_named(params, "model"), param_text(params, "model"), &model, &refusal)) {
+        answer.refuse(TextBuilder().literal("try_poses: refusing: ").literal(refusal).literal("; nothing was done"));
+        return answer;
+    }
@@ reading.model
-    reading.model = standing;
+    reading.model = model_identity_cell(edit, model);
```

实测（同一个样机、同一个场景）：

```
model left out     -> ok, data.model='#1'
model = #1         -> ok, data.model='#1'
model = a file path -> '...\leg-through-skirt.pmx' is not a model identity: a model is named the way the readings write it down (#3), and a position is not an identity (this scene holds 1 model instance(s): #1); nothing was done
model = #2         -> no model of this scene carries the identity #2 (the scene holds 1 model instance(s): #1); nothing was done
model = 0          -> '0' is not a model identity: ... (this scene holds 1 model instance(s): #1); nothing was done
```

（`model_cell` 不是我新写的，是 `values` 里既有的，那份"姿态与骨架对不上"的拒绝照旧用它。）

### 二、`vertices` 是**顶点数**，不是穿透次数

改前每一条 crossing 都 `vertices += 1`；一个顶点穿进**同一档的两个部位**时会被数两次。改后 `one_tier` 先按（顶点升序、深度降序）排，每个顶点只取它在这一档里最深的那一条：`vertices` = 去重后的个数、`deepest` = 那些数的最大、`depth_squared_sum` = 那些数的平方和。`worst` 仍是**所有 crossing 里最深的那一条**（不分档、不分顶点），没动；同一个顶点落在不同档里仍然各算一次（不同的部位对），也没动。

对照（同一个输入：临时让第 12 帧里顶点 4 多出一条同档的 crossing = 一个顶点穿进同一档的两个部位）：

```
改前 try_poses 12 ... "hard_to_hard": {"deepest": 0.75, "depth_squared_sum": 2.8125, "vertices": 5} ...
改后 try_poses 12 ... "hard_to_hard": {"deepest": 0.75, "depth_squared_sum": 2.25,   "vertices": 4} ...
```

（2.8125 = 5 × 0.75²、2.25 = 4 × 0.75²：差的正是被数了两次的那个顶点。样机本身只有一对部位，所以不带这个一次性改动时两次都是 (4, 0.75, 2.25)。）

### 三、真判据：`tests/test_170_the_trial_answers_the_frame_we_stand_on.py`

7 个用例，只走 Python API 这一条接缝：一次脚本跑（开空工程、加样机、点名它、装动作、0/12/24 三帧各答一次、三条具名拒绝各一次）加一次 `--api-json`。这条判据不依赖还没落地的那两份样机。

- `test_the_still_frame_reads_the_depth_less_the_rest_pose`：第 12 帧三档九个数（硬对硬 4 / 0.75 / 2.25，另两档全零）、`worst` 的三个格（顶点 4、深度 0.75、两个不同且非空的部位名）、`parts` 的两格（4 / 2）、答案的 `model` 以 `#` 开头；第 0 / 24 帧三档全零且 `worst` 是 null。
- `test_each_of_the_three_refusals_names_itself`：帧不是当前帧、非空候选、不在导出预览各被拒一次，并且那句话里点得出是哪一条（`--frame` 与那两个帧号 / `--candidates` / `preview` 与 `real-time`）——判的是参数名与那两个预览的名字（契约），不是整句散文。
- `test_the_table_promises_the_trial_and_its_turn_groups`：`--api-json` 里 `try_poses` 可见、参数名正好那三条、`frame` 必填、`candidates` 的 type 是 `turn groups` 且不声明闭集。
- 另四个用例是反证：只改这一侧手里的读数（第 12 帧换成扣基线之前的 1.00 / 4.00、第 0 帧的顶点数改成 4、`visible` 改成 false、一条拒绝换成一句点不出名字的失败），那一族各红一次并点出是哪一条。

**它拦的是哪件真实会出错的事。** 判定给的是"顶点到三角形的最近距离、用那个面自己的法线定正负、再减掉同一对在静置姿态下已有的深度"：正负搞反（第 12 帧读到零或负）、把几何量当成答案（1.00 而不是 0.75）、不扣基线（静置那一帧从 0 变成 4 个顶点 0.25）、部位分组读错（组数变）、答案里的模型不是身份、三条拒绝退化成一句笼统的失败或静默成功——每一样都会让写求解器的人拿到一把读错的尺子，而这一条把每一样都判到。

**产品换一种同样正确的写法时它为什么仍然绿。** 它只读算子表的声明与答案里的那些数，不读源码、不钉实现：换均匀网格或另一种 BVH、换一处蒙皮的调用、把派生量换成别的容器、把 `one_tier` 换成另一种去重写法——只要那九个数、`worst`、`parts`、三条拒绝与表的形状不变就仍然绿。它也不钉读数的格数（三档按名字读，多一档少一档它不管）、不钉散文（只认参数名、答案键与拒绝里点得出是哪一条的那几个词）、不读时钟、不设时长上界。

### 验收（返工后）

- `mise run test --tier fast -j 6`：

```
[RESULT] passed 674, failed 0, errored 0, skipped 0, unknown 0
counts: cases=674 passed=674 failed=0 errored=0 skipped=0 unknown=0 => green
```

  （667 = 原来的整档，+7 = 这一条新判据。）
- 单跑新判据：`passed 7, failed 0`；它自己印的三行读数：

```
[T170] frame 12: {'hard_to_hard': (4, 0.75, 2.25), 'hard_to_soft': (0, 0.0, 0.0), 'soft_to_soft': (0, 0.0, 0.0)} worst={'a': '脚', 'b': 'スカート地', 'depth': 0.75, 'vertex': 4} parts={'bone_groups': 4, 'vertex_groups': 2}
[T170] refused_frame: try_poses: refusing: this call answers the frame the session stands on, so --frame has to name it (this session stands on 12, the call named 13); nothing was done
[T170] table: visible=True params=[('frame', 'integer'), ('model', 'text'), ('candidates', 'turn groups')]
```
- `--api-json` 仍是 GUI 116 / 73、CLI 80 / 64，schema `mmdm.api/46`；包内文档两条自检仍空、散文 117 行。
- 单次调用耗时（返工后重测）：min 0.014 / p50 0.036 / p90 0.044 / max 0.189 ms。


## 返工二（tech lead 接样机时撞出的两个判定语义错误）

现场：`shared-corner-across-parts` 在帧 0 / 10 / 20 三个数全是 0。两个错都不是样机的，是判定自己的。

### 错误一：垂足落在三角形外面的点，被当成穿进去了

旧查询取的是「到三角形最近点」的欧氏距离，最近点落在边上也算——于是任何「站在某个部位平面的法线一侧、但投影落在该部位边界之外」的顶点都被编出一个正深度。真实模型上一个部位的三角形只覆盖它自己那一小块，所以这一条会把大片没穿模的顶点报成穿过。

改法：一个三角形算一次穿透，必须两半同时成立——点站在这个三角形自己法线的那一侧，**并且**它在三角形平面上的垂足落在这个三角形之内（重心坐标三个都非负）。垂足落在三角形外面就不是这个三角形的穿透。

```diff
-            const Vec3 across = cross(corner_c - corner_a, corner_b - corner_a);
-            const float across_length = length(across);
-            if (!(across_length > 0.0f))
-                continue;
-            const Vec3 nearest_point = closest_point_on_triangle(corner_a, corner_b, corner_c, point);
-            const Vec3 offset = point - nearest_point;
-            const double distance = std::sqrt(static_cast<double>(dot(offset, offset)));
-            if (distance >= nearest)
-                continue;
-            nearest = distance;
-            best.found = true;
-            best.distance = distance;
-            best.slot = slot;
-            best.behind = dot(point - corner_a, across) < 0.0f;
+            const Vec3 side = facing * (1.0f / facing_length);
+            const double towards_face = dot(point - positions[a], side);
+            const double depth = -towards_face;
+            if (!(depth > 0.0) || depth >= shallowest)
+                continue;
+            const Vec3 foot = point - side * static_cast<float>(towards_face);
+            if (!a_foot_falls_inside(positions[a], positions[b], positions[c], foot))
+                continue;
+            shallowest = depth;
+            best.found = true;
+            best.depth = depth;
+            best.slot = slot;
```

`closest_point_on_triangle` 整个删掉了（垂足在三角形之内时，平面距离**就是**最近的欧氏距离，最近点不再需要算）。

### 错误二：取「最近的那个三角形」，而不是取「最小的那个正深度」

样机里那条 `tri indices=(0,2,3)` 抖出了它：那条三角形属于 `sharer`，三个角就是 `holder` 的三个角，于是下标 3 到 `sharer` 那个部位的最近三角形是**它自己**（距离 0），把这个顶点在方片里穿进去的 3.00 遮住了。

改法：一个部位对一个顶点的深度取**该部位所有「垂足在三角形之内、平面距离严格大于零」的三角形里最小的那个**。距离为零的三角形（顶点自己所在的那几个）不参与——它们本来就不是穿进去。

```diff
-struct NearestTriangle {
-    bool found = false;
-    double distance = 0.0;
-    bool behind = false;
-    std::uint32_t slot = 0;
-};
+struct CrossingOfPart {
+    bool found = false;
+    double depth = 0.0;
+    std::uint32_t slot = 0;
+};
@@ 剪枝的下界不变，找的是最小正深度
-        if (box_distance(node.lo, node.hi, point) >= nearest)
+        if (box_distance(node.lo, node.hi, point) >= shallowest)
@@ 调用点
-            const NearestTriangle nearest = nearest_triangle_of(mesh, boxes, positions, positions[vertex]);
-            if (!nearest.found || !nearest.behind || !(nearest.distance > 0.0))
+            const CrossingOfPart crossing = shallowest_crossing_of(mesh, boxes, positions, normals, positions[vertex]);
+            if (!crossing.found)
                 continue;
@@ 有符号的深度就是「离表面最近的那一处有多远」，所以是最小正深度，不是最深那个
-            out.push_back(PenetrationCrossing{..., nearest.distance});
+            out.push_back(PenetrationCrossing{..., crossing.depth});
```

### 第三件：三角形的法线取资产自己声明的那一个，不从环绕方向算

改这两条的时候撞上一件事，必须一起交代：**「三角形的几何法线」不能从环绕方向算**。

字节实测（两份都是 `quad … winding=forward`，两条三角形的下标都是 `(0,1,2)`，投影到 xy 都是逆时针）：

| 样机 | `(0,1,2)` 的三个角 | 环绕方向算出来的 | 资产声明的法线 |
|---|---|---|---|
| `leg-through-skirt` 的裙 | (-2,6,0) (2,6,0) (2,10,0) | (0,0,-1) | **-z** |
| `shared-corner` 的菱形 | (2,0,0) (0,2,0) (-2,0,0) | (0,0,-1) | **+z** |

同一个环绕方向，两份样机的法线相反。`disciplines.md` 的表格写的是「每条 `quad` 的 `normal=` 与它自己的几何法线同向」，而两份样机要的数（裙腿 +1.00、共用顶点 +3.00）只有在取**顶点声明的那条法线**时同时成立。所以判定现在取三角形三个顶点声明法线之和（归一化）；三个角落的方向不一致时取它们的和，和为零时这个三角形不参与（资产没说哪一侧是外面）。

这一条也让「MMD 正面朝 CW」那个约定从这份文件里退场了：这里不再有第二处写环绕方向的地方。

### 改完的读数（三个样机）

```
shared-corner-across-parts 0  {'hard_to_hard': (0, 0.0, 0.0), ...} worst= None
shared-corner-across-parts 10 {'hard_to_hard': (1, 1.0, 1.0), ...} worst= {'a': '受け材質', 'b': '共有材質', 'vertex': 3, 'depth': 1.0} parts= {'bone_groups': 1, 'vertex_groups': 2}
shared-corner-across-parts 20 {'hard_to_hard': (0, 0.0, 0.0), ...} worst= None
fold-within-one-part 0        {'hard_to_hard': (0, 0.0, 0.0), ...} worst= None parts= {'bone_groups': 1, 'vertex_groups': 1}
fold-within-one-part 7        {'hard_to_hard': (0, 0.0, 0.0), ...} worst= None
leg-through-skirt 0          全零 worst=null
leg-through-skirt 12         {'hard_to_hard': (4, 0.75, 2.25), ...} worst= {'a': '脚', 'b': 'スカート地', 'vertex': 4, 'depth': 0.75} parts= {'bone_groups': 4, 'vertex_groups': 2}
leg-through-skirt 24         全零 worst=null
```

改前（同一个二进制、同一个场景，只有那两条查询规则还旧）：

```
shared-corner-across-parts 10 {'hard_to_hard': (0, 0.0, 0.0), ...} worst= None
```

`leg-through-skirt` 的三个数一个都没变（4 / 0.75 / 2.25，两帧全零）。

### 反证一：归属那条规则（第一个引用它的材质 vs 最后一个）

把 `name_the_vertex_parts` 里「先到先得」那半条临时改成「后来者覆盖」，别的一个字不动：

```diff
-                if (vertex < vertices && out->vertex_part[vertex] == kNoPart)
-                    out->vertex_part[vertex] = static_cast<std::uint32_t>(material);
+                if (vertex < vertices)
+                    out->vertex_part[vertex] = static_cast<std::uint32_t>(material);
```

```
改前（第一个引用它的材质）
shared-corner-across-parts 10 {'hard_to_hard': (1, 1.0, 1.0), ...} worst= {'a': '受け材質', 'b': '共有材質', 'vertex': 3, 'depth': 1.0}
改后（最后一个引用它的材质）
shared-corner-across-parts 10 {'hard_to_hard': (0, 0.0, 0.0), ...} worst= None
shared-corner-across-parts 0 / 20 与 fold、leg 两份样机：一个数都没变
```

几何一点没动，只是归属换了持有人，那份「1 个顶点 1.00」就没有了——归属这条规则的可观察面在这里。

### 反证二：同部位不成对

把 `crossings_of_one_pose` 里「`vertex_part[vertex] == part` 就跳过」整条拿掉：

```diff
         for (std::uint32_t vertex = 0; vertex < positions.size(); vertex++) {
-            if (facts.parts.vertex_part[vertex] == part)
-                continue;
             const CrossingOfPart crossing
```

```
改前（同部位不成对）：fold-within-one-part 0   (0, 0.0, 0.0)   worst= None
改后（拿掉那条规则）：fold-within-one-part 0   (2, 2.0, 8.0)   worst= {'a': '折り面', 'b': '折り面', 'vertex': 2, 'depth': 2.0}
```

**这里有一处必须交代**：只拿掉那条规则还不够，因为静置基线是**同一个判定**在同一对上的取值——这份样机的动作就是静置姿态，所以基线正好把那个 2.00 全部扣掉，读数仍然是零。要看见 2 / 2.00 / 8.00，得同时把基线那一格也换成零（把 `rest_depth_on` 直接返回 0.0）。也就是说：这份样机在「同部位不成对」这条规则下恒为零，是两件事叠出来的——规则本身，加上「基线是同一个判定」这条代数关系。`disciplines.md` 那一段写的 2 / 2.00 / 8.00 是**几何量**，答案要把它报出来必须是规则不在**并且**基线不在。

### 判定里改了哪几条（`penetration_depth` 逐条）

1. `penetration_crossings_of` 多收一条 `normals`（逐顶点的世界法线，和位置同一次蒙皮出来的）；两条流与资产对不上就一个穿透都不答。
2. 查询从「最近三角形 + 它所在那一侧」换成「**最小正深度**」：三个条件同时成立才算——点在三角形法线的背面（`depth = -dot(point - a, side)` 严格大于零）、垂足在三角形之内、并且这个 `depth` 比这个部位已经找到的更小。
3. 裁剪的下界仍然是盒距（`box_distance >= shallowest` 就跳过），只是量换成了「已找到的最小正深度」——一个三角形要到这个点的距离至少是盒距，而垂足在三角形之内时平面距离就是最近距离，所以这个下界仍然成立。
4. `closest_point_on_triangle` 删除；新增 `a_foot_falls_inside`（重心坐标，边与角算在内）。
5. 法线来源：三角形三个顶点声明法线之和；和为零的三角形不参与。
6. 静置基线：`rest_normals` 取资产自己的逐顶点法线（静置姿态不旋转法线，所以那就是同一次判定的法线）。
7. 分区树、盒子的摆放时机、档位、部位侧一条没动。`bytes_of_penetration_facts` 与派生的账没变（没有新增驻留数据）。
8. `penetration_depth.h` 那段说口径的注释按新口径重写了（这是必须写的注释：它记的是这条判据的正负与取舍，也是这一票唯一写取舍的地方）。

`skinned_positions_of` 换成 `skinned_of`，返回 `SkeletonEvaluator::SkinnedModel`（位置与法线两条流，同一次 `skin_of`）。

### 判据：`test_170` 扩到三个样机

9 个用例，三个样机各跑一次脚本（开空工程、装模型与动作、按帧问、再问三条具名拒绝）加一次 `--api-json`。判到的数：

- `leg-through-skirt` 帧 12 = (4, 0.75, 2.25)、`worst` 顶点 4 深度 0.75 两个不同部位、`parts` (4, 2)；帧 0 / 24 全零且 `worst` 是 null。
- `fold-within-one-part` 帧 0 / 7 全零、`worst` null、`parts` (1, 1)。
- `shared-corner-across-parts` 帧 10 = (1, 1.0, 1.0)、`worst` 顶点 3 深度 1.00 且两个部位**按名字**是 (受け材質, 共有材質)——这条规则判的就是「谁持有下标 3」，所以这两个名字是判据的一半；帧 0 / 20 全零且 null、`parts` (1, 2)。
- 三条具名拒绝在三个样机上各判一次（帧号按那份样机自己读的那一帧算，不钉数字）。
- 六个反证：扣基线之前的 1.00、静置帧的 4 个顶点、归属换成「最后一个」（读数零）、同部位凑成对（2 个顶点）、`visible` 改成 false、一句点不出名字的拒绝。

**它拦的是哪件真实会出错的事**：判定给的是「顶点到三角形的最近距离、用那个面自己的法线定正负、再减掉同一对在静置姿态下已有的深度」。正负搞反；**垂足落在部位外面却被当成穿进去**（真实模型上大片没穿模的顶点会被报成穿过）；**取最近三角形而不是最小正深度**（顶点自己所在的那个三角形把它在别处的穿透遮住）；不扣基线；部位归属取错材质；三条拒绝退化成一句笼统的失败——每一样都会让写求解器的人拿到一把读错的尺子。

**产品换一种同样正确的写法时它为什么仍然绿**：只读算子表的声明与答案里的数，不读源码、不钉实现（换均匀网格或另一种 BVH、换一处蒙皮的调用、换一种区间判定写法都行）；不钉读数格数（三档按名字读）、不钉散文（只认参数名、答案键、与拒绝里点得出是哪一条的那几个词）、不读时钟、不设时长上界。三个样机各自判的是一件**可以分开换掉的规则**：基线、同部位不成对、归属——反证各自只动一条，其余读数不动。

### 验收（返工二之后）

- `mise run test --tier fast -j 6`：

```
[RESULT] passed 676, failed 0, errored 0, skipped 0, unknown 0
counts: cases=676 passed=676 failed=0 errored=0 skipped=0 unknown=0 => green
```

  （674 = 合并主线之后的整档，+2 = `test_170` 从 7 个用例长到 9 个。）
- 单跑 `test_170`：`passed 9, failed 0`。
- `mise run lint` 通过；`--api-json` 未变（`try_poses` 仍可见、三条参数、`candidates` 是 `turn groups`）。

### 留给 tech lead 的两处（我不动）

- ADR-0062 正文那句「量的是它到那个三角形的距离」现在需要一个从句：垂足必须落在这个三角形之内、距离严格大于零，一个部位取这些里面**最小的**那个。这是你的文件。
- `assets/fixtures/disciplines.md` 的 `fold-within-one-part` 那一段说「拿掉规则之后给出 2 / 2.00 / 8.00」，严格说还要说明这是**几何量**：答案里要看见它，基线那一格也得不在（见反证二）。

### 附：一处想改的（没有动）

- `Params` 从 536 字节长到约 4.7 KB（`TurnGroups` 的 96 条 turn 是定长字段，这是票尾钉的形状）。调用链上没有任何一处按值传 `Params`，所以它只压栈不拷贝；如果将来有一处按值传，先看这里。


