# 07c1 报告：两张图、一条镜头键，与文档的末尾

分支 `stageii/07c1-the-graphs-and-the-camera-key`，基线 `9e08b97a`，合并 `main` 到 `cca39cf3`。三段历史：

- `8faf1233` `merge main`：07b2 的十三条写者与 09b 的两台机器进来；两处冲突（存储的格数与丢弃表、进度表）在这里解掉，账变成 12 格 / 可丢 10 格。
- `ce8817e3` 一个改动提交：所有会动"键够到的末尾"的写者都走同一个 settle；两张图与镜头键的三族仍在这里；器械多第十四个探针。
- 本文件与进度表的最后读数。

## 一、三条的形状

| 算子 | 家 | 返回类型 | 写面 | 纯度 | 可见性 | 答案形状 |
| --- | --- | --- | --- | --- | --- | --- |
| `camera_set_key` | `camera_family.cpp` | `AnswerWith<EditData>` | `{document}` | `!touches_the_state` | Visible | Text |
| `build_ik_graph` | `graph_family.cpp` | `Answer` | `empty()` | `!touches_the_state` | Internal | Text |
| `build_controllers` | `graph_family.cpp` | `Answer` | `empty()` | `!touches_the_state` | Visible | Text |

写面与纯度由实现的签名算出来，注册处一行手写都没有：

```cpp
static_assert(writes_of_the_implementation<decltype(&the_camera_key_that_lands)> == Writes{true, false, false});
static_assert(!touches_the_state_of_implementation<decltype(&the_camera_key_that_lands)>);

static_assert(writes_of_the_implementation<decltype(&the_graph_derived)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_controllers_built)>.empty());
static_assert(!touches_the_state_of_implementation<decltype(&the_graph_derived)>);
static_assert(!touches_the_state_of_implementation<decltype(&the_controllers_built)>);
```

## 二、文档的末尾是一个事实

值的 project 格里有三个与末尾有关的数：`timeline.end_pinned` / `timeline.pinned_end`、`end_record`、`end_live`。三者都进这个值的身份；`the_timeline_end` 与 `the_live_end_of` 各自从键算出来，而存盘读的是格里的数。**一笔写只动键、不动这三格，值就会与自己的键不一致：存盘按键写，读回来按文件 settle，身份就变了。**

这一票把这个事实收成一处：

```cpp
// values.h
ProjectValue the_project_with_its_ends(const ProjectValue &project, FrameIndex end_record, FrameIndex end_live);
EditData the_value_with_its_ends_settled(const EditData &edit);
```

- `the_project_with_its_ends` 一次写三个数（`pinned_end` 取"文档站着的末尾"，`end_record` 同它，`end_live` 取"键够到的末尾"）。装载器 `open_project` / `open_session` 原来就有一份私有的同名帮手，现在用这一处。
- `the_value_with_its_ends_settled` 是写者落地要过的那一道：同一个值，project 格 settle 到它自己的键此刻给出的两个末尾；已经一致的值回来时身份不动。

走这道门的写者：

| 写者 | 怎么走 |
| --- | --- |
| 07b2 的十三条（`motion_set_key` / `motion_set_camera_key` / `motion_set_morph_key` / `set_key_curve` / `set_controller_value` / `motion_delete_key` / `motion_delete_camera_key` / `keypose` / `motion_restore_record` / `motion_restore_morph_record` / `delete_key` / `set_profile` / `switch_physics`） | 它们共用 `edit_writes.cpp` 的 `an_answer`；这一个函数现在 settle 每一次落地 |
| `add_model` / `delete_model` | `scene_family.cpp` 的两处落地各自 settle：一份带动作的模型进来会推远末尾，拿走一份会缩短它 |
| `camera_set_key` | `camera_family.cpp` 的落地 settle（这一票第一版只写了镜头轨，那天的探针读到 `same=no`；修好后同一步读到 `same=yes`，见第六节第 25 步） |
| `move_model` | 不动键，落地原样（不必 settle） |
| `open_project` / `open_session` / `new_project` | 装载器自己 settle（`the_project_with_its_ends`） |

镜头键那一条的拒绝与成功都照旧树（下一节）；它现在与其余写者共用同一处 settle，不再有第二份"顺手写末尾"的代码。

## 三、camera_set_key

参数表照旧树的声明：`frame`（必填 Integer）、`look_at` / `angle`（必填 Numbers）、`distance` / `fov`（必填 Number）、`perspective`（可省 Switch，on/off）。新值由 `core/edit_data_write.h` 的 `write_a_camera_key` 交回来。

每一句拒绝照旧树：

- `camera_set_key: refusing: --frame must be a non-negative whole number (got '-1'); nothing was done`
- `camera_set_key: refusing: frame N is outside [0, 2147483647]: a camera key lands on a frame that can be walked to; nothing was done`
- `camera_set_key: refusing: --look_at needs x,y,z (…); nothing was written` / `--angle needs x,y,z in radians (…)`
- `camera_set_key: refusing: one of the six numbers is not a finite number: a camera key with a NaN in it would make every frame it drives unrenderable, so nothing was written`
- `camera_set_key: refusing: the camera track already carries N keys at frame F: the key at this frame is AMBIGUOUS, the evaluator would silently pick the later one, so this operator refuses instead of picking for you - nothing was written`
- 同一帧已经是这一条键：`camera_set_key: frame F already carries exactly this key; nothing was written and no edit was recorded`（Warn 一行，值原样交回，身份不动）

成功那一句说清六个数、线性曲线、整度视场角、以及"末尾现在站在哪一帧"：`… the six curves are VMD's linear ones, and the end this document stands on is now frame 5; …`。

## 四、build_ik_graph 与 build_controllers

两条都是读数：把派生结果放进这一层的存储，答一份 JSON（`AnswerShape::Text`），三份值一格不写。

`build_ik_graph` 的 JSON：

```json
{"model":"#2","model_name":"…","source":"model","hit":false,"constraints":1,"stored_bytes":1458,"document":"none"}
```

- 键是文件自己的身份（`asset->key.text()`），格是 `DerivedStore::derived_graphs`，与 `ik_graph` 读数、`the_constraint_graph_of` 共用同一格：一个文件派生一次，谁问都一样。`hit` 说的是这一格在这次调用之前有没有答案。
- `document` 是值自己那一格（`none` / `same` / `different`）；文档持有另一张图、又没有 `force` 时按名拒绝。旧的拒绝说"ask for force to replace it as ONE undoable action"——新树没有可替换的写入，`force` 只让读数照答，文案改成说明这件事。
- 派生失败（模型自带 IK 一条都没有、或某一条读不通）按旧树那句拒绝，点名是哪一条骨。

`build_controllers` 的 JSON：

```json
{"model":"#3","model_name":"…","source":"controller","hit":false,"constraints":4,"derived":2,"generated":2,"chains":2,"controllers":["left_arm_ik","left_elbow_pole","right_arm_ik","right_elbow_pole"],"stored_bytes":5213,"document":"none"}
```

- 格是它自己的 `DerivedStore::controller_graph`：派生的一半 + 每个认出来的链生成的那一条约束，加上随它们来的控制器轨。放进 `derived_graphs` 会污染 `ik_graph` 读数——那一格答的是"模型自己那条派生"，不是"派生 + 生成"。
- 键是 `(edit.identity(), model)`：这份值的图格与这份模型的链是它的输入，值一动就重算（05a 的形状：格自带 `bytes()`、可丢、可丢的进丢弃表）。
- `hit` 是这一格之前有没有答案；`builds` 是它建过几次（与 `RowModelSlot` 同形），探针用它证明"第二次没重算"。
- 拒绝照旧树的意思：模型没有可用文件、派生读不通、一条链都认不出来（点名两侧的理由）、文档持有另一张图又没有 `force`。

**旧树那三道安装期检查去哪了：它们守的是安装，新树没有安装。** 旧树的这两条把图与控制器轨写进值，所以装之前要问"这个名字撞不撞骨"、"同名轨有没有键"、"同名轨是不是捕获在别处"；这一票的写面是 `empty()`，装的那一步不在这条调用上。这不是"把检查删了"：检查要跟着安装那一步走，等一条真正装轨道的写者落地时，它回到那条路上。另一个同类的检查 `ik_constraint_graph_matches_model` 对的是"已经装上轨道的值"——不装的读数硬对账必然红（生成的控制器名在动作里还解不开），所以这条读数不做它；派生本身仍由 `ik_derive_constraints` 把住，链由 `ik_plan_controllers` 从骨架读。

## 五、存储那一格

合并后存储的账是 12 格、可丢 10 格：09b 的 `gesture` 与这一票的 `controller_graph` 各占一格。`kDroppableCellCount` 8→9（09b）→10（这一票），`kTheLedgerVersion` 5→6（09b）→7（这一票）。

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

- `bytes()`：`sizeof(*this)` + 三段文本 + 控制器名 + `the_bytes_of_a_graph(*graph)`，空了算 0。
- `let_it_go()`：`*this = ControllerGraphSlot{}`，返回有没有东西可丢；在丢弃表里排在 `derived_graphs` 之后（同一次骨架遍历，多一遍计划）。
- 账多一行 `controller_graph`，`DroppedCells` 多一个计数；世界仍不在丢弃表里，状态快照仍是第二格不丢的。

## 六、器械：第十四个探针

09b 已经把共用件搬进 `tests/the_probe.h`、把器械按族拆到 `tests/the_gizmo_probe.*`；这一票沿用那个形状：新增 `tests/the_graphs_probe.h/.cpp`（声明与实现在一处，注册也在这里），在 `tests/the_shadow_tree_runs.cpp` 里几行接线（include、注册、数组 13→14 与一次调用），并把新格加进 `probe_the_writes` 清格子的那张表。探针文件 300 余行，主器械不越过它原有的长度。

探针自己一台 `SessionHost`：`new_project`，用仓库追踪的四份资产（`chain-hang.pmx`、`single-leg-ik.pmx`、`arms-without-ik.pmx`、`chain-pinned.pmx`）造它要的值。开头清 `derived_graphs` 与 `controller_graph` 两格，第一次 `hit=no` 是它自己的读数。运行前仍要从主检出拷 `.dsh/tda/miku.pmx`：`scene` 与 `world` 两个既有探针读它（被 gitignore），新探针读的全是追踪资产。

机读行（`build/tmp/07c1/instrument-change.log` 摘录）：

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
step=16 graphs when=a-value-moved ok=yes bone_keys=1
step=18 graphs when=controllers-after-a-value-move hit=no builds=2
step=20 不单独印行：同一次计划再问一遍是 hit=yes、builds 停在 2
step=21 graphs when=the-camera-key ok=yes edit_moved=yes view_same=yes history_same=yes keys=1 end=5
step=22 graphs when=the-key-cells frame=5 fov=30 perspective=yes distance=-45.0
step=25 graphs when=camera-round-trip identity=9323384489edd2233fe680f934cfd597a5f3ced76c85b4013561631765f65274 same=yes keys=1
step=27 graphs when=refused-a-frame-outside-its-interval refused=yes says-non-negative=yes same=yes
step=29 graphs when=refused-a-frame-outside-the-segment refused=yes says-not-in-the-segment=yes same=yes
step=31 reading name=state … "end_frame":5 …
step=33 reading name=state … "end_frame":40 …
step=34 graphs when=a-key-past-the-end ok=yes end_before=5 end_after=40
step=38 graphs when=far-key-round-trip identity=3055fc6ba84ce320bc33d3b974080159307b093d5251343eba7ee7f7502868fe same=yes end=40
step=40 reading name=state … "end_frame":5 …
step=41 graphs when=a-model-taken-out ok=yes end=5
step=45 reading name=state … "end_frame":5 …
step=46 graphs when=a-model-added ok=yes end=5
probe=graphs done steps=48 failures=0
instrument done steps=298 failures=0
```

读法：

- **两条图的第一次与第二次**：第 7/9 步是 `build_ik_graph` 的 `hit=no` → `hit=yes`（约束数、存储字节数两次相同）；第 12/14 步是 `build_controllers` 的 `hit=no` → `hit=yes`，`builds` 停在 1。
- **改一次值**：第 16 步用 `set_controller_value` 写模型 #3 的一根骨的键（`bone_keys=1`，值真的动了）；第 18 步同一个模型的 `build_controllers` 是 `hit=no`、`builds=2`；再下一次（第 20 步）是 `hit=yes`、计数不动。这里没有用 `add_model` 冒充改值。
- **镜头键**：第 21 步 `edit_moved=yes`、`view_same=yes`、`history_same=yes`——一次调用在作用域收尾时由口的监听者推一格史，所以 `history_cell` 在调用返回时不动；第 22 步读回六个数；第 25 步存盘再打开身份逐字相同；第 27/29 步两条按名拒绝之后身份都不动。
- **末尾跟着键走**：第 31 步 `state` 的 `end_frame` 是 5；第 32 步 `motion_set_key` 在 **frame 40** 加一根骨的键；第 33 步 `end_frame` 是 40；第 34 步把前后印在一行。第 38 步存盘再打开，身份 `3055fc6b…` 逐字相同，`end=40`。这条正是"用户第一次加一个远处的键、存盘、再打开"。
- **另一个方向**：第 39 步 `delete_model` 拿走那根带键的模型，第 40 步 `end_frame` 回到 5（第 41 步），第 43 步的存盘/打开身份相同。
- **一份没有动作的模型进来**：第 44 步 `add_model` 把 `chain-pinned.pmx` 加进来，第 45 步 `end_frame` 仍是 5，第 47 步的存盘/打开身份相同——落地写了末尾这一格，但值说它没有动。
- **一条反证**：第 4 步，`chain-hang.pmx` 的 PMX 里一条启用的 IK 都没有，`build_ik_graph` 按名拒绝并点名这件事。

### 红证

把 settle 从 `an_answer` 拿掉（只拿这一行），重建再跑：

```
step=38 graphs when=far-key-round-trip identity=3055fc6b… same=no end=40
[FAIL] a key past the old end saves and loads back as the same edit data, byte for byte
[FAIL] instrument: 1 step(s) reported failure
```

把它放回去、改为拿掉 `scene_family.cpp` 两处落地的 settle：

```
[FAIL] a model taken out settles the end too: the value saves and loads back byte for byte
[FAIL] instrument: 1 step(s) reported failure
```

两次都恢复后是 `probe=graphs done steps=48 failures=0`。

### `add_model` 那一条的边界

票面要的第二条是"`add_model` 一份带动作的模型把末尾推远"。今天够不到：`add_model` 只收一个 `.pmx`，而 PMX 自带的是骨架不是动作，所以它放进来的模型动作是空的，推不远末尾。带动作的模型今天只从 `open_project` 进来（装载器末尾自己 settle），以及将来 `open_motion` 进来。所以：

- `add_model` / `delete_model` 的落地**都**走 settle（上表第二行），因为 `add_a_model` / `remove_a_model` 是带动作的模型进来的那道门；
- 探针能读的两条是：推远（`motion_set_key` 到 40，第 31–38 步）与缩短（`delete_model`，第 39–43 步），再加上"没有动作的 `add_model` 不改末尾、往返仍相同"（第 44–47 步）。
- 这条不是欠账：等 `open_motion` 落地时，它落的还是 `add_a_model` 这道门，settle 已经在门上。

## 七、共享文件的逐行理由

| 文件 | 改了什么 | 为什么非动 |
| --- | --- | --- |
| `src/operators_next/values.h` | 加 `#include "core/project_value.h"`（返回类型）；加 `the_project_with_its_ends` 与 `the_value_with_its_ends_settled` 两行声明与注释 | 末尾这一个事实的算术只有一处；写者与装载器都读它 |
| `src/operators_next/values.cpp` | 加 `#include "core/edit_data_write.h"`；两个定义 | 同上 |
| `src/operators_next/derived_store.h` | `kDroppableCellCount` 9→10；新 `ControllerGraphSlot`；成员 `controller_graph`；两行访问器；`DroppedCells::controller_graph`；账一行；丢弃表一行；表上注释一句 | 票面允许"或它自己的格"；05a 的形状要求格自带 `bytes()`、可丢的进表 |
| `src/operators_next/derived_store.cpp` | 两个方法 | 键的比较与落的门各一处 |
| `src/operators_next/ledger_family.cpp` | 版本 6→7 | 账的格数变了，版本跟着走 |
| `src/operators_next/edit_writes.cpp` | `an_answer` 落地前过 `the_value_with_its_ends_settled`（一行 + 三行注释） | 十三条写者只经过这一个落地函数，一处就够；否则每一条都要记得写末尾 |
| `src/operators_next/scene_family.cpp` | `add_model` / `delete_model` 两处落地过 settle（各一行 + 两行注释） | 带动作的模型进来/拿走会动末尾 |
| `src/operators_next/camera_family.cpp` | 落地改走同一个 settle（原来的两行换成一行 + 两行注释） | 镜头键也动末尾，且不该有第二份 settle |
| `src/host_next/CMakeLists.txt` | `shadow_tree_runs` 多一个源文件 `tests/the_graphs_probe.cpp` | 第十四个探针按 09b 的形状单独成文件，主器械不再变长 |
| `tests/the_shadow_tree_runs.cpp` | include 一行、注册一行、`std::array<Probe, 13>`→`14`、调用一行、`probe_the_writes` 清格子多一行 | 接线；共享件仍用 09b 的 `tests/the_probe.h`，这一票没有再动它 |
| `tests/the_graphs_probe.h` / `.cpp` | 新文件 | 探针本体与它的注册 |
| `.scratch/…/progress.md` | 已搬 59→62、还剩 14→11；去掉"07c1 在飞"那一行 | 三条搬进来了 |

没有动 `tests/the_probe.h`、`answer.h`、`reading_text.h`。

## 八、与票面的几处不同（每处都有据）

1. **探针用的模型。** `chain-hang.pmx` 的 PMX 里一条启用的 IK 都没有，`build_ik_graph` 对它按名拒绝（第 4 步）；它留作第一份模型与一条拒绝的读数，派生用 `single-leg-ik.pmx`，控制器计划用 `arms-without-ik.pmx`（都是追踪资产）。
2. **"改一次值"用 `set_controller_value`。** 它拒绝凭空创建控制器轨（"A write never creates a controller track"），所以走它的**骨**分支：写模型 #3 的一根骨的键。这一支同样会动"键够到的末尾"，正是要测的东西；探针第 16 步的 `bone_keys=1` 是它真的动了的读数。
3. **"帧不在区间"有两条。** 镜头键自己的区间是 `[0, 2147483647]`（探针读负帧那一句）；"不在 [start, end]"那句是 `set_frame` 的。两条之后 `edit` 身份都不动。
4. **`build_*` 不再写值**（票面的射程）：安装期检查跟着安装那一步走（第四节的措辞），不是被删掉。
5. **`add_model` 今天推不远末尾**（第六节末）：它只收 PMX，动作是空的；settle 仍在那道门上，给 `open_project` 与将来的 `open_motion` 用。
6. **存储多一格**：账 12 格 / 可丢 10 格 / 版本 7（09b 的 `gesture` 与这一票的 `controller_graph` 各一格）。

## 九、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；编译器 `warning:` **0 条**（全档；Qt 配置脚本自己那两行不在其内） |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all`） |
| 2 | 三条注册 + 写面/纯度自证 | 第一节；器械 `face name=…` 三行见第六节 |
| 3 | `./build/shadow_tree_runs.exe`（worktree 根） | exit 0，`probe=graphs done steps=48 failures=0`，`instrument done steps=298 failures=0` |
| 4 | `git diff --stat 9e08b97a -- src/session src/gui src/cli src/operators src/core src/control` | 零行（空） |
| 4 | `build/mmdm.exe --api-json` / `sha256sum` | **73** 条；`bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`，与基线同一条 |
| 5 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0；`@ce8817e3`、`dirty=no`、`stale=no`、`exe-sha256=bea4586b…`；结果文件 `build/test-results/20261112T213647Z-fast-j4.txt` |
| 6 | 本文件 | — |

进度表：已搬 **62** / 还剩 **11**（07c1 的三条从"在飞"那一行搬进"已搬"）。

## 十、下一票接点

- **07c2 / 09b 的手势**：手势那五条已是读数，装的写者还没来；它们落地时如果动键，走的仍是 `an_answer` / `the_value_with_its_ends_settled`。
- **`open_motion` / `open_camera`**：带动作的模型/镜头轨从装载器进来时，末尾由装载器 settle；不要另开一处。
- **09a2 / 06b**：`controller_graph` 这一格今天只有 `build_controllers` 与探针两个读者；`ik_takeover` / `collapse_controllers` 接上时读同一格，不要再造一份计划。
- **10 前端搬家**：`build_controllers` 在旧树是 Visible、`build_ik_graph` 是 Internal；新的 `--api-json` 表里两条的 `writes` 都是空——前端那条"生成控制器"的入口要改成先读计划、再由一条真正的写者落地。
