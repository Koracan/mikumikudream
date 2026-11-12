# 07c1 报告：两张图与一条镜头键

分支 `stageii/07c1-the-graphs-and-the-camera-key`，基线 `9e08b97a`。一次一个概念：`497d960c` 存储里多一格控制器图、`d707b424` 文档的"末尾"成为一个事实、`fdbe1418` 两张图各一族、`ef9abdfa` 镜头轨的写者、`6af0b71e` 器械的第十二个探针（连同共用件的搬家）、`d51e9111` 进度表与这份报告；最后两笔只改这份报告的文字（补上最终那一趟测试的读数与运行前要拷的那一份资产），不改任何源码。

## 一、三条的形状

| 算子 | 家 | 返回类型 | 写面 | 纯度 | 可见性 | 答案形状 |
| --- | --- | --- | --- | --- | --- | --- |
| `camera_set_key` | `camera_family.cpp` | `AnswerWith<EditData>` | `{document}` | `!touches_the_state` | Visible | Text |
| `build_ik_graph` | `graph_family.cpp` | `Answer` | `empty()` | `!touches_the_state` | Internal | Text |
| `build_controllers` | `graph_family.cpp` | `Answer` | `empty()` | `!touches_the_state` | Visible | Text |

注册的三条与写面/纯度自证：

```cpp
static_assert(writes_of_the_implementation<decltype(&the_camera_key_that_lands)> == Writes{true, false, false});
static_assert(!touches_the_state_of_the_implementation<decltype(&the_camera_key_that_lands)>);

static_assert(writes_of_the_implementation<decltype(&the_graph_derived)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_controllers_built)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_graph_derived)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_controllers_built)>);
```

两条 `build_*` 读的是派生存储，不是三份值；四形参不是漏了一个 `State &`——加它等于说这笔调用写这一层的状态对象，而它们只写这一层的存储。

## 二、camera_set_key

参数表照旧树的 `camera_set_key` 声明：`frame`（必填 Integer）、`look_at` / `angle`（必填 Numbers）、`distance` / `fov`（必填 Number）、`perspective`（可省 Switch，on/off）。新值由 `core/edit_data_write.h` 的 `write_a_camera_key` 交回来；这一层只填那一笔，再交回答案。

每一句拒绝照旧树：

- `camera_set_key: refusing: --frame must be a non-negative whole number (got '-1'); nothing was done`
- `camera_set_key: refusing: frame N is outside [0, 2147483647]: a camera key lands on a frame that can be walked to; nothing was done`
- `camera_set_key: refusing: --look_at needs x,y,z (…); nothing was written` / `--angle needs x,y,z in radians (…)`
- `camera_set_key: refusing: one of the six numbers is not a finite number: a camera key with a NaN in it would make every frame it drives unrenderable, so nothing was written`
- `camera_set_key: refusing: the camera track already carries N keys at frame F: the key at this frame is AMBIGUOUS, the evaluator would silently pick the later one, so this operator refuses instead of picking for you - nothing was written`
- 同一帧已经是这一条键：`camera_set_key: frame F already carries exactly this key; nothing was written and no edit was recorded`（Warn 一行，值原样交回，身份不动）

成功那一句说清六个数、线性曲线、整度视场角，以及"另一格是它自己的"：`… this call wrote the edit data and nothing else: the view, which is where the selection stands, and the undo history are the ones this session already had`。

**一处票面没写、探针逼出来的事：镜头键落地时要连文档的"末尾"一起写。** 值的 project 格里有三个与末尾有关的数：`timeline.end_pinned` / `timeline.pinned_end`、`end_record`、`end_live`，三者都是这个值的身份的一部分；`the_timeline_end` 与 `the_live_end_of` 各自从键算出来。第一版只写了 `CameraTrackValue`，存盘时 `save_project` 按 `the_timeline_end` / `the_live_end_of` 写文件（5/5），读回来装载器又按文件 settle 一次（`pinned_end=5`），而值的自己那一格还是 `pinned_end=0`——**存盘前后身份不同**。探针第 24 步第一版读到 `same=no`。修法是 `values` 里的 `the_project_with_its_ends` 把三个数当一件事写（它原先只写两个），镜头键落地之后过一次：`the_project_with_its_ends(project, the_timeline_end(edit), the_live_end_of(edit))`。之后第 24 步是 `same=yes`。装载器里那份手抄的同名帮手同时删掉，这一件事只有一处。

## 三、build_ik_graph 与 build_controllers

两条都是读数：把派生结果放进这一层的存储，答一份 JSON（`AnswerShape::Text`），三份值一格不写。

`build_ik_graph` 的 JSON：

```json
{"model":"#2","model_name":"…","source":"model","hit":false,"constraints":1,"stored_bytes":1458,"document":"none"}
```

- 键是**文件自己的身份**（`asset->key.text()`），格是 `DerivedStore::derived_graphs`，与 `ik_graph` 读数、`the_constraint_graph_of` 共用同一格：一个文件派生一次，谁问都一样。`hit` 说的是这一格在这次调用之前有没有答案。
- `document` 是值自己那一格（`none` / `same` / `different`）；文档持有另一张图、又没有 `force` 时按名拒绝。旧的拒绝说"ask for force to replace it as ONE undoable action"——现在没有可替换的写入，`force` 只让读数照答，文案改成了这件事。
- 派生失败（模型自带 IK 一条都没有、或某一条读不通）按旧树那句拒绝，点名是哪一条骨。

`build_controllers` 的 JSON：

```json
{"model":"#3","model_name":"…","source":"controller","hit":false,"constraints":4,"derived":2,"generated":2,"chains":2,"controllers":["left_arm_ik","left_elbow_pole","right_arm_ik","right_elbow_pole"],"stored_bytes":5213,"document":"none"}
```

- 格是它自己的 `DerivedStore::controller_graph`（票面允许"或它自己的格"）：派生的一半 + 每个认出来的链生成的那一条约束，加上随它们来的控制器轨。放进 `derived_graphs` 会污染 `ik_graph` 读数——那一格答的是"模型自己那条派生"，不是"派生 + 生成"。
- 键是 `(edit.identity(), model)`：这一读数的输入是这份值的图格与这份模型的链，值一动就重算（05a 的形状：格自带 `bytes()`、可丢、可丢的进丢弃表）。
- `hit` 是这一格之前有没有答案；`builds` 是它建过几次（与 `RowModelSlot` 同形），探针用它证明"第二次没重算"。
- 拒绝照旧树的意思：模型没有可用文件、派生读不通、一条链都认不出来（点名两侧的理由）、文档持有另一张图又没有 `force`。

**与旧树不同的两处，都是票面定的，不是省下来的：**

1. 旧树的这两条把图与控制器轨**写进值**，是一次可撤销的编辑；这一票的写面是 `empty()`。于是旧树里"问过再装"的三道门（生成的控制器名撞骨名、同名轨已带键、同名轨捕获在别处）不再在这条路上：它们问的是"装不装得下"，而这条调用不装。读数改为答计划本身（计划点名哪些控制器、几条链、派生几条、生成几条）。
2. 旧树装完控制器后拿 `ik_constraint_graph_matches_model` 对一次账；那一次对的是"已经装上轨道的值"。这一票不装轨道，生成的那些控制器名在动作里还解不开，硬对账必然红，所以不做；派生本身仍由 `ik_derive_constraints` 把住，链由 `ik_plan_controllers` 从骨架读。

## 四、存储那一格

`DerivedStore::ControllerGraphSlot`：

```cpp
struct ControllerGraphSlot {
    Identity edit_version;
    std::size_t model = 0;
    std::string asset_key;
    std::string text;
    std::shared_ptr<const IkConstraintGraph> graph;
    std::vector<std::string> controllers;
    std::size_t derived = 0;
    std::size_t generated = 0;
    std::size_t chains = 0;
    bool holds = false;
    long long builds = 0;

    long long bytes() const;
    bool let_it_go();
};
```

- `bytes()`：`sizeof(*this)` + 三段文本 + 控制器名 + `the_bytes_of_a_graph(*graph)`，空了算 0；与 `DerivedGraphSlot` 同一把尺子。
- `let_it_go()`：`*this = ControllerGraphSlot{}`，返回有没有东西可丢；它在丢弃表里排在 `derived_graphs` 之后（同一次骨架遍历，多一遍计划）。
- 账因此从 10 格变 11 格、可丢的从 8 格变 9 格（`kDroppableCellCount` 8→9，`kDerivedCellCount` 自动 11），`DroppedCells` 多 `controller_graph`，账多一行 `controller_graph`；账的 `version` 5→6。世界仍不在表里，状态快照仍是第二格不丢的。

## 五、器械：第十二个探针

`tests/the_shadow_tree_runs.cpp` 在基线时 1498 行，离 1500 只差两行；第十二个探针放不进去。所以先把共用件搬到 `tests/probe_kit.h`：`Probe`、`shape_name` / `yes_no`、器械自己的两个算子与它们的注册、三个读答案格的小帮手——一行行为都没改，只是换了家。之后 `probe_the_graphs` 是第十二个探针，自己一台 `SessionHost`：`new_project`，再用仓库追踪的四份资产 `chain-hang.pmx`、`single-leg-ik.pmx`、`arms-without-ik.pmx`、`chain-pinned.pmx` 造它要的那一份值。它开头清 `derived_graphs` 与 `controller_graph` 两格（理由与 rows/rig 两个探针同一句：第一次 `hit=no` 必须是它自己的读数）。

机读行（`build/tmp/07c1/instrument4.log` 摘录）：

```
probe=graphs host=new view_identity=16b22956… edit_identity=dd3072a7… history_cell=dd3072a7… models=0 depth=0 cursor=0
face name=camera_set_key document=yes view=no history=no
face name=build_ik_graph document=no view=no history=no
face name=build_controllers document=no view=no history=no
step=4 graphs when=chain-hang-has-no-ik refused=yes says-no-enabled-ik=yes
step=7 graphs when=after-a-second-model hit=no constraints=1 stored_bytes=1458 document=none
step=9 graphs when=leg-second hit=yes constraints=1 stored_bytes=1458
step=12 graphs when=controllers-first hit=no generated=2 chains=2 builds=1 controllers=["left_arm_ik","left_elbow_pole","right_arm_ik","right_elbow_pole"]
step=14 graphs when=controllers-second hit=yes builds=1
step=17 graphs when=controllers-after-a-value-move hit=no builds=2
step=20 graphs when=the-camera-key ok=yes edit_moved=yes view_same=yes history_same=yes keys=1 end=5
step=21 graphs when=the-key-cells frame=5 fov=30 perspective=yes distance=-45.0
step=24 graphs when=camera-round-trip identity=55015ed9d386dd4ecc7214e765d764ff25b6a6d9b9954558f0ae9c39da8cfd78 same=yes keys=1
step=26 graphs when=refused-a-frame-outside-its-interval refused=yes says-non-negative=yes same=yes
step=28 graphs when=refused-a-frame-outside-the-segment refused=yes says-not-in-the-segment=yes same=yes
probe=graphs done steps=28 failures=0
instrument done steps=207 failures=0
```

跑之前从主检出把 `.dsh/tda/miku.pmx` 拷进工作树：`scene` 与 `world` 两个既有探针读它（被 gitignore，任何工作树都没有），第十二个探针读的全是仓库追踪的资产——这条区分是票面写的，读数是它自己的。

读法：

- **两条图的第一次与第二次**：第 7/9 步是 `build_ik_graph` 的 `hit=no` → `hit=yes`（约束数、存储字节数两次相同）；第 12/14 步是 `build_controllers` 的 `hit=no` → `hit=yes`，`builds` 停在 1——第二次没有重算。
- **改一次值之后**：第 17 步是同一个模型、同一份值被加了一份模型之后的 `build_controllers`，`hit=no`、`builds=2`（它的键是值 + 模型）。`build_ik_graph` 的键是文件自己的身份，加一份别的模型不会让同一个文件的派生过期；所以"改一次值"在它那里读成"下一次点名的是新加进来的那份文件"：第 7 步就是这个读数（`hit=no`、`constraints=1`）。同一份文件第二次（第 9 步）是 `hit=yes`。这两条键各回答各的问题，报告里写在这里，不藏在代码里。
- **镜头键**：第 20 步 `edit_moved=yes`、`view_same=yes`、`history_same=yes`——落地只换了编辑数据那一格；一次调用在作用域收尾时由口的监听者推一格史，所以 `history_cell` 在调用返回时不动。第 21 步读回六个数（`fov=30`、透视 on、距离 -45）。第 24 步存盘再打开，身份逐字相同。第 26 步与第 28 步是两条按名拒绝：镜头键自己的帧区间（`non-negative whole number`）与时间线的段（`is not in [start, end]`），两次之后 `edit` 身份都与拒绝之前逐字相同。
- **一条反证**：第 4 步，`chain-hang.pmx` 的 PMX 里一条启用的 IK 都没有，`build_ik_graph` 按名拒绝并点名这件事——这条不是跳过，产品自己的句子就是读数。

## 六、共享文件的逐行理由

**`src/operators_next/derived_store.h`**（非动不可：票面要求新的一格按 05a 的形状住进存储）。

| 处 | 改了什么 | 为什么非动 |
| --- | --- | --- |
| `kDroppableCellCount` | 8 → 9 | 可丢的格多了一格，账的格数与丢弃表的大小都要跟着走 |
| `ControllerGraphSlot` | 新格：成员、`bytes()`、`let_it_go()`、`builds`、注释 | 票面允许"或它自己的格"；它不能进 `derived_graphs`（那一格答的是模型自己的派生） |
| 成员 `controller_graph` | 在 `derived_graphs` 之后 | 格子的家 |
| 两行声明 | `the_controller_graph_answers` / `hold_the_controller_graph` | 键的比较与落的门各一处，调用者不碰成员 |
| `DroppedCells::controller_graph` | 新计数 | 账的每一行都要一个丢弃计数 |
| `the_account()` 一行 | `controller_graph` 行 | 账与格一一对应 |
| 丢弃表一行 | 在 `derived_graphs` 之后 | 丢弃序就是表的序；它的重建代价与派生图同阶 |
| 表上那段注释 | 加一句"控制器图是同一遍骨架上的再加一遍计划" | 表里多一行，读表的人要看得到它为什么站在那儿 |

**`src/operators_next/derived_store.cpp`**：两个方法的定义，21 行，没有动任何既有的方法。

**`src/operators_next/values.h` / `values.cpp`**：各加一处。`the_project_with_its_ends` 原来是 `loaders_family.cpp` 的私有帮手（装载器用它 settle），这一票的镜头键也要用，于是搬到"值的算术"那一层；同时把 `timeline.pinned_end` 也当成同一个事实写（见第二节）。`loaders_family.cpp` 少了那 8 行，行为不变（它传进来的 `end` 本来就是它 settle 的那个末尾）。

**`src/operators_next/ledger_family.cpp`**：一行，`kTheLedgerVersion` 5→6。账的格数变了，版本号跟着走——一个数不动的账会让两次跑的读数混成一版。

**`tests/the_shadow_tree_runs.cpp`**：三行 include（`probe_kit.h`、两张图与镜头两族的头）、`using namespace instrument;`（共用件搬走之后用的名字）、搬走的部分（`Probe` 等，见第五节）、两行注册、`std::array<Probe, 11>` → `12` 与一行调用、`probe_the_writes` 清格子时多清新的一格、`probe_the_graphs` 本身。没有改任何一个既有探针的断言。

**`answer.h` / `reading_text.h`**：一行未动。

## 七、与票面的几处不同（每处都有据）

1. **探针用的模型。** 票面写 `add_model(assets/fixtures/chain-hang.pmx)`；这一份模型的 PMX 里一条启用的 IK 都没有，`build_ik_graph` 对它按名拒绝（产品自己的句子，第 4 步）。所以探针保留了它（作为第一份模型与一条拒绝的读数），另加两份同样被追踪的资产：`single-leg-ik.pmx`（一条自带 IK，派生非空）与 `arms-without-ik.pmx`（两条标准手臂链、没有手臂 IK，控制器计划非空）。全部只用仓库追踪的资产。
2. **"改一次值"是 `add_model`，不是 `set_controller_value`。** `set_controller_value` 在 07b2 上还没并进来；票面给了"或加一份模型"，探针用这一支。两份 `build_*` 的键不同，所以这一支在两条上读法不同（第三节），报告把它说出来，不把一条说成另一条。
3. **镜头键的"帧不在区间"有两条。** 旧树对 `camera_set_key` 自己的区间是 `[0, 2147483647]`（负帧与超界各一句），探针读负帧那一句；"不在 [start, end]"那句是 `set_frame` 的，探针也读了一次，因为票面写的是"帧不在区间"，而这两条区间在旧树里就不是一回事。两条之后 `edit` 身份都不动。
4. **`build_*` 不再写值**（票面的射程）。由此 `force` 的含义收窄成"让读数照答"，旧树那几句"ask for force to replace it as ONE undoable action"改成说明这件事；三道"装不装得下"的门不在这条路上（第三节）。
5. **存储多一格**：控制器图自己的格，账 10→11 格、可丢 8→9 格、账版本 5→6。

## 八、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；全档日志里编译器 `warning:` **0 条**（Qt 配置脚本自己那两行不在其内） |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all`） |
| 2 | 三条注册 + 写面/纯度自证 | 第一节；器械 `face name=…` 三行见第五节 |
| 3 | `./build/shadow_tree_runs.exe` | exit 0，`probe=graphs done steps=28 failures=0`，`instrument done steps=207 failures=0`；读数见第五节 |
| 4 | `git diff --stat 9e08b97a -- src/session src/gui src/cli src/operators src/core src/control` | 零行（空） |
| 4 | `build/mmdm.exe --api-json` / `sha256sum build/mmdm.exe build/mmdm_gui.exe` | **73** 条；`bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`，与基线同一条 |
| 5 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0；树干净（`dirty=no`、`stale=no`，`@d51e9111`）、`exe-sha256=bea4586b…`，结果文件 `build/test-results/20261112T211307Z-fast-j4.txt` |
| 6 | 本文件 | — |

进度表：已搬 **49** / 还剩 **24**（三条从 07c 那一行进"已搬"）。

## 九、下一票接点

- **07b2 / 10**：能让"键够到的末尾"动的写者不止镜头键这一条（`motion_set_key`、`motion_delete_key`、`motion_set_camera_key`、`motion_delete_camera_key`、`open_motion` 以及带动作的 `add_model` / `delete_model`）。它们落地时都要走 `values` 的 `the_project_with_its_ends`，否则"存盘再打开身份相同"这一条会在它们身上再破一次——这一票在镜头键上碰到的就是这件事。
- **09a2 / 06b**：`controller_graph` 这一格今天只有一个读者（`build_controllers`）与一个消费者（探针）；`ik_takeover` / `collapse_controllers` 接上时读的是同一格，不要再造一份计划。
- **10 前端搬家**：`build_controllers` 在旧树是 Visible、`build_ik_graph` 是 Internal；新的 `--api-json` 表里两条的 `writes` 都是空——前端那条"生成控制器"的入口要改成先读计划、再由一条真正的写者落地，否则它会看起来"成功但什么也没变"。
