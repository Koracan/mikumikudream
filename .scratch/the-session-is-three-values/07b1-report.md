# 07b1 报告：场景三兄弟（add_model / delete_model / move_model）

分支 `stageii/07b1-the-scene-trio`，基线 `0209ae11`。一个概念一个提交：共用的模型文件读取、场景这一族、答案层那一条"拒绝要交回原值"、装载器改调共用路径；随后并 `main`（16 的"一族一台探针"），把这一票的读数搬进 `probe_the_scene`，同一趟里改进度表与这份报告。最终 sha 见回报。

## 一、三条的签名与答案

新文件 `src/operators_next/scene_family.cpp` 与 `scene_family.h`。三条都是四形参那种（纯：不收 `State &`）：

```cpp
AnswerWith<EditData> the_model_file_added(const Params &, const EditData &, const session::View &,
                                          const session::EditStack &);
AnswerWith<EditData> the_model_taken_out(const Params &, const EditData &, const session::View &,
                                         const session::EditStack &);
AnswerWith<EditData> the_model_moved(const Params &, const EditData &, const session::View &,
                                     const session::EditStack &);
```

注册成 `add_model`（`path` 必填，Text）、`delete_model`（`model` 可省，Text）、`move_model`（`identity`、`to` 都必填，Text / Integer），三条都 `Visible`，`AnswerShape::Text`。

答案的形状一样：`reading.shape = Text`、一句英文散文、`log` 一行；载荷只有一格 `edit()`，视图与编辑史原样移过去。三条的散文都以同一句收尾："this call wrote the edit data and nothing else: the view, which is where the selection stands, and the undo history are the ones this session already had"。

三份答案各自说什么：

- `add_model`：`adding model '<路径>': it is model N (identity #K, M bones); the scene now holds X model instance(s) and its order is …; the models that were there keep their own identity, motion, transform and constraint graph, and the new one stands at the end of the order`。它不写视图：旧树的 `add_model` 顺手把"当前模型"挪到新加的那一份，那是视图的格子，这一票的写面只有编辑数据，所以那一下留给 06。
- `delete_model`：说出被拿走的是哪一份（位置、身份、记录里那一条引用）、它带走了多少键（骨 / 形态）、有没有约束图、身份退役、剩下几份与新的次序；最后一份被拿走时说"场景 0 份模型、次序空、空场景仍是一份工程"。
- `move_model`：说身份从哪个位置挪到哪个位置、挪之前与之后的次序各是那一串、以及"每一份模型保住自己的号、动作、静态半身与约束图"。挪到它已经站着的位置不是 ok：按名拒绝，文案是旧树那一句（第四节第 1 条）。

拒绝：

- `add_model` 没给路径 → "this call names no path, and a model is read from a file - name one (nothing was added: the scene is the one that was open)"；
- 文件读不通 → "adding model '<路径>' failed:<文件那一步说什么> (the scene is untouched: the file is read before anything is appended, and not one byte of the value was written)"；
- `delete_model` 空场景 → 旧树那一句："this scene holds 0 model instance(s) - there is nothing to take out (0 is a legal scene, not a missing model); nothing was done"；
- 按名拒绝（给位置、给不存在的身份）→ 走 `the_model_a_call_names`，文案就是旧树 `model_address.cpp` 里那一串（"… is not a model identity: a model is named the way the readings write it down (#3), and a position is not an identity …" 与 "no model of this scene carries the identity …"），前面加 "`<算子名>: refusing: `"、后面加 "; nothing was done"；
- `move_model` 没给身份 → 旧树那一句 "nobody named the model to move …"；`to` 为负 → "the position -1 is negative, and a position in the scene's order is a whole number from 0"；`to` 超出场景 → 旧树那一句 "the value holds N model instance(s) and only the positions 0..N-1 exist (asked for position T)"；`to` 就是它已经站着的位置 → 旧树那一句 "<身份> already stands at position T: that is where it already stands, so nothing was moved and no undo entry was made"。这三条的先后也是旧树的：越界先判，然后才是原地。

拒绝时答案交回**进来时那一份值**（`keep_the_document`）：写面是类型说了算，落地跳不过答案写过的格子，所以"拒绝且什么都不改"的唯一写法是把原值原样交回。器械场景探针第 4 步就是这条的读数：被拒的 `add_model` 之后编辑数据身份逐字不动。

## 二、写面与纯度

```cpp
static_assert(writes_of_the_implementation<decltype(&the_model_file_added)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_model_taken_out)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_model_moved)> == Writes{true, false, false});

static_assert(!touches_the_state_of_the_implementation<decltype(&the_model_file_added)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_model_taken_out)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_model_moved)>);
```

三条都纯：`add_model` 读盘、解析，但那两件事只走派生存储的资产格，改的是代价不是答案——把存储删掉，同一份文件得到的身份逐字相同（09a 那条"世界进存储"之后这是本层的老账，这里只是沿用）。`delete_model` 与 `move_model` 不读盘。

器械把写面从注册表读出来，三行（`face name=…`）：

```
face name=add_model document=yes view=no history=no
face name=delete_model document=yes view=no history=no
face name=move_model document=yes view=no history=no
```

## 三、装载器与 add_model 共用的那一段

新文件 `src/operators_next/model_files.h` / `model_files.cpp`，一个函数：

```cpp
struct ModelFileCells {          // 调用者知道的那几格：文件、记录里那一条引用、动作的来源、四个不认识段、
    std::string path;            // 静态半身、动作、图
    std::string reference;
    std::string motion_source;
    std::vector<ProjectUnknownMember> unknown;
    InstanceTransform transform;
    MotionValue motion;
    GraphValue graph;
};
struct ModelFileRead {           // 读出来的那一份：资产与值；号是号池的事，不在这里
    std::shared_ptr<const ModelAsset> asset;
    ModelValue model;
    std::string problem;
};
ModelFileRead the_model_a_file_holds(const ModelFileCells &cells);
```

里面只有三步：`asset_key_of` → 派生存储的资产格（`the_derived_store().assets.asset_for`）→ `ModelValue(…, ModelRecord(asset->key.path, …))`。这就是 07a 的 `open_project` 里"读工程里的模型"那一段里唯一与"模型"有关的部分；**解析的路只有这一条**：

- `add_model` 只填 `path` 与 `reference`（都写调用点名的那一条路径），其余是缺省；
- `open_project` 填的是文件说的那几格（解析过的引用、动作来源、静态半身、动作、图带着 `project` 那个来源、四个不认识段），并且仍然自己决定"文件点名的每一条引用都要读通，有一条读不通就整份拒绝"。

器械第 62、66 步是"同一条路"的读数：

```
step=62 scene when=assets parses=1 hits=0 assets=1
step=66 scene when=assets-after-the-open parses=1 hits=1 assets=1
```

第一行是 `add_model` 解析了一次、缓存里因此有一份资产；第二行是紧接着的 `save_project` → `open_project`：装载器读同一份文件**没有再解析**（`parses` 还是 1，`hits` 变成 1）。两次走的是同一个格、同一把钥匙。

顺带死掉的一处重复：装载器那个文件里的 `the_load_refused`（拒绝时交回原值）现在住在答案层，叫 `keep_the_document`（`answer.h` / `answer.cpp`）。理由是它说的是 `AnswerWith<EditData>` 这件事本身——落地跳不过答案写过的格子——两族（装载器、场景）都要用，留在任何一族里都只是"另一族抄一份"。

## 四、与票面的几处不同（每处都有据）

1. **`move_model` 挪到它已经站着的位置按名拒绝——与旧树一致；器械因此用两份模型。** 旧树在 `TimelineSession::move_the_model` 里拒绝（"<身份> already stands at position N: that is where it already stands, so nothing was moved and no undo entry was made"），`AppSession::move_model` 在外面套 "move_model: refusing: …; nothing was done"，新层的那一句一字不差。票面器械写的是"把那唯一的模型挪到位置 0"——那是场景里只有一份模型造成的贫乏，不是产品的缺陷；所以探针加第二份模型（`assets/fixtures/arms-without-ik.pmx`，仓库自带，不靠 `.dsh`），先真挪一次（`#1,#2` → `#2,#1`），再补一条"挪到它已经站着的位置"的拒绝。同源的一处：`to` 越界现在也走旧树那一句（"the value holds N model instance(s) and only the positions 0..N-1 exist (asked for position T)"），因为"越界"必须排在"原地"之前判——一份模型、`to=5` 说的是"没有这个位置"，不是"你已经在那儿"。
2. **删、挪的拒绝里说 "scene" 不说 "session"。** 旧树那句是 "this session holds 0 model instance(s)"；新层的算子收不到会话，它手里只有编辑数据，所以同一句话说的是场景。按名拒绝的那两串（位置不是身份 / 没有这一份身份）逐字照抄旧树。
3. **`add_model` 不把新模型变成"当前模型"。** 旧树顺手挪了选择，那是视图的格子；这一票的写面只有编辑数据（票面那张表），所以答案明说视图原样。
4. **`add_model` 不给"选文件"那一路。** 旧树 `add_model` 没给路径时弹文件框；新层没有对话框，答案按名拒绝并说"name one"。
5. **三份答案里不再出现"当前模型是第几份"。** 同上：那是视图的事实。

## 五、器械读数

`tests/the_shadow_tree_runs.cpp` 并了 16 之后是"每族一个探针、每族一台新 `SessionHost`"。这一票加的是第九个：`probe_the_scene`，自己 `new_project` + 两次 `add_model` 造它要的那一份值（两份模型：`.dsh/tda/miku.pmx` 与仓库自带的 `assets/fixtures/arms-without-ik.pmx`），不借别的探针留下的会话；`main` 里只多两行（`register_the_scene_family()` 与 `probe_the_scene(probes[8])`）。

**它不清任何别人的格子。** 派生存储是进程内一份，但这个探针读的两处（资产缓存与行模型）都按**差值**判：进它那一段时先记下 `parses + hits`，两次 `add_model` 之后要求这个和恰好涨 2；`open_project` 之后要求 `parses` 一个没涨、`hits` 涨 2。行模型那一格本来就是按（编辑数据身份、资产格）作键的缓存，键一样就是同一批行，所以前面哪个探针留下什么都不改变读数。于是"scene 之后没有探针再读这两格"不再是必要条件：探针重排也不会让它红或假绿。

整份器械：`instrument done steps=108 failures=0`，exit 0；这个探针自己是 `probe=scene done steps=28 failures=0`。

```
probe=scene host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
face name=add_model document=yes view=no history=no
face name=delete_model document=yes view=no history=no
face name=move_model document=yes view=no history=no
step=4 scene when=refused-a-missing-file refused=yes same=yes
step=9 scene when=added ok=yes models=2 identity_before=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 identity_after=65cced913bba4e60b2fac6be811aa37060494f67cc7f27658305146b6d2faf72 rows_total_before=1 rows_total_after=305 bone_rows=206 rows_total_with_both=339 order=#1,#2
step=10 scene when=assets parses=2 hits=0 assets=2 cache-calls=2
step=13 scene when=round-trip identity=65cced913bba4e60b2fac6be811aa37060494f67cc7f27658305146b6d2faf72 same=yes models=2
step=14 scene when=assets-after-the-open parses=2 hits=2 assets=2
step=16 scene when=moved identity=#2 order_before=#1,#2 order_after=#2,#1 ok=yes
step=18 scene when=refused-where-it-stands refused=yes says-it-already-stands-there=yes
step=20 scene when=refused-a-position refused=yes says-a-position-is-not-an-identity=yes
step=22 scene when=refused-a-stranger refused=yes says-no-model-carries-it=yes
step=24 scene when=one-left ok=yes models=1 order=#1
step=28 scene when=deleted ok=yes models=0 instances=0 rows_total=1
probe=scene done steps=28 failures=0
instrument done steps=108 failures=0
```

读法，逐条对票面那四件事：

- **加之前、加之后、`bones` 行数**：`rows_total` 1 → 305（第一份，`bone_rows=206`——这份 PMX 的 206 根骨），两份都在时 339；编辑数据身份 `dd3072a7…` → `65cced91…`。1 行是空场景只剩镜头那一行。
- **身份逐字相同**（第 13 步）：`new_project` + 两次 `add_model` 造出来的值，存盘再读回来，身份与存前**逐字相同**（`same=yes`，两份模型）。这是"装载器与 add_model 走同一条解析路径"的证明：身份里有模型的记录，而记录里的 `source_path` 两路都是同一条绝对路径（装载器把文件里那条相对引用解析回来，落到的正是 `asset_key_path`）。
- **挪**（第 16 步）：`#2` 从位置 1 挪到位置 0，次序 `#1,#2` → `#2,#1`，两份都还在。
- **三条按名拒绝**（第 18、20、22 步）：
  - 挪到它已经站着的位置（`#2` → 0）→ "move_model: refusing: #2 already stands at position 0: that is where it already stands, so nothing was moved and no undo entry was made; nothing was done"（旧树原文）；
  - 给位置（`identity=0`）→ "'0' is not a model identity: a model is named the way the readings write it down (#3), and a position is not an identity (this scene holds 2 model instance(s): #2,#1); nothing was done"；
  - 给不存在的身份（`#99`）→ "no model of this scene carries the identity #99 (the scene holds 2 model instance(s): #2,#1); nothing was done"。
  三条之后次序与挪完那一刻逐字相同（`model_order` 还是 `#2,#1`）。
- **删**（第 24、28 步）：先删 `#2` → `models=1`、次序 `#1`；再删 `#1` → `models=0`，`state` 的 `instances=0`，`row_model` 的 `rows_total` 回到 1（与加之前同一个数）。
- **反证**（第 4 步）：从外面伪造一个不存在的路径，`add_model` 按名拒绝，且编辑数据身份与拒绝之前逐字相同（`same=yes`）。

第一份模型按票面是仓库相对的 `.dsh/tda/miku.pmx`（被 gitignore，1.8 MB）。工作树里没有 `.dsh`，所以跑之前从主检出拷了一份进去（`mkdir -p .dsh/tda && cp <main>/.dsh/tda/miku.pmx .dsh/tda/`）。第二份是仓库自带的 `assets/fixtures/arms-without-ik.pmx`，随检出就有。文件不在时这一条不跳过：`add_model` 拒绝、器械报红并点名是哪个路径读不通——与仓里其他"少了这个资产就是红"的判据同一条口径。

## 六、注释（逐条理由）

新写的地方只有六处，都是"从这一行看不出为什么必须这样"：

1. `model_files.h` 上 `ModelFileCells` 那两行：说清这结构是"调用者知道的那几格"，所以两条调用者填不同的格、解析的路只有一条。
2. 同文件 `ModelFileRead` 上两行：说清"号是号池的事，不在这里"——否则下一个人会想把 `identity` 塞进来，而写值门根本不用它。
3. 同文件函数上三行：说清"唯一的路"与"同一份文件只解析一次"（缓存那一格才是它读盘的唯一去处）。
4. `scene_family.cpp` 里 `kTheCellsThisCallLeftAlone` 上两行：说清这句为什么三条答案都带——视图与史不是这一族写的，答案里说清楚才不会有人以为它顺手改了选择。
5. `answer.h` 的 `keep_the_document` 上两行：说清"落地跳不过答案写过的格子"，所以拒绝只能交回原值（下一次改动最容易改坏的一处）。
6. 器械 `probe_the_scene` 上四行：说清这个探针为什么**不清**派生存储的那两格而按差值判——否则下一个人照抄时会把"清别人的格子"当成这套探针的规矩。

族里的 `static_assert` 两段与其余六族同一句话、同一条理由。

## 七、动了哪几个文件

- `src/operators_next/model_files.h`、`model_files.cpp`（新）：第三节那条共用的路。
- `src/operators_next/scene_family.h`、`scene_family.cpp`（新，237 行）：三条算子、三条写面断言、三条纯度断言、注册钩子。`move_model` 的三条拒绝（越界、原地、名字）按旧树的顺序与文案排。
- `src/operators_next/answer.h`、`answer.cpp`：只多 `keep_the_document` 这一个自由函数（声明四行含三行注释，定义六行），**没有加新的 `AnswerShape`**，也没有动 `Answer` / `AnswerWith` / `writes_of` / 那三条形状断言里的一个字——`--api-json` 的 `shape` 那一格读的是各算子声明里的那一个枚举，与这里无关（产品仍是 73 条、两个 exe 的字节与基线相同）。它换掉的是装载器里那六行同名同义的私有帮手，于是"拒绝交回原值"只有一处；不放进 `scene_family.h` 是因为装载器不该为一个帮手去依赖场景那一族，而它说的是 `AnswerWith<EditData>` 这件事本身。
- **热点文件 `loaders_family.cpp`**（逐行理由）：这一票的靶子就是它那一段"读工程里的模型"，所以非动不可。改动分三块：
  - include 五行去、一行来：`core/model_asset.h`、`io/pmx_reader.h`、`operators_next/derived_store.h`、`<algorithm>`、`<memory>` 在这一份里已经没有读者（资产类型、`asset_key_of`、`the_derived_store()`、`std::shared_ptr` 全跟着那一段搬进了 `model_files`）；来的一行是 `operators_next/model_files.h`。
  - 循环体：`asset_key_of` + 资产格 + `ModelValue`/`ModelRecord` 的构造搬走，留在这里的是只有工程文件才说得出的那几格（两条引用的解析、图那个 `project` 来源、文件给这一份模型的号），以及"有一条读不通就整份拒绝"那一条规则。行为逐字不变：错误句子、拒绝的理由、号与位置都对得上。
  - `the_load_refused` 那六行删掉（它的家在答案层了），三处调用点改叫 `keep_the_document`。
- `tests/the_shadow_tree_runs.cpp`：并 `main` 时整份取 16 的探针结构（冲突按"以 main 为准"解），这一票只加 `probe_the_scene` 一个函数、两个读格子的小帮手（`the_count_cell` / `the_order_cell`）、两行 include、`main` 里两行（注册与调用）与 `std::array<Probe, 9>` 那个数。没有往 `main` 里加有状态的步骤；这个探针也不清派生存储的任何一格（第五节）。
- `.scratch/the-session-is-three-values/progress.md`（采用 main 那一版的新形状；29→32、44→41，`add_model` / `delete_model` / `move_model` 进"已搬"、去掉"07b1 场景三兄弟"那一行）与本报告。

并 `main` 时另外两处冲突：`src/operators_next/reading_text.cpp`（16 加的那几处防御，这一票没碰过它，取 main）与 `.scratch/.../07a-report.md`（07a 的补记，取 main）。`loaders_family.cpp` 的 add/add 冲突取这一边的：main 上那一份与分支点逐字相同，这一票改的就是它。

`values.h`、`reading_text.h`、`derived_store.h` 一行都没动。旧树一行未动（第八节第 4 行）。新层里没有 `next` 后缀的类型或函数名，没有忘记删的兼容口，没有 TODO 与欠账注释，字符串字面量全英文，CJK 一个字都没有加。

## 八、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；并 main 之后那一次是 15 条编译请求（14 miss / 1 hit），编译器 `warning` 0 条（日志里那三行 `warning` 是 Qt 的配置脚本自己打的，改动之前就在） |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all`） |
| 2 | 三条注册 + 三条写面断言 + 三条纯度断言 | 第一、二节；器械 `face name=…` 三行 |
| 3 | `./build/shadow_tree_runs.exe` | exit 0，`probe=scene done steps=28 failures=0`，`instrument done steps=108 failures=0`，读数见第五节 |
| 4 | `git diff --stat 0209ae11 -- src/session src/gui src/cli src/operators src/core src/control` | 零行（空）；对并进来的 `main`（`2c91183e`，两棵树的合并基）同样是零行 |
| 5 | `./build/mmdm.exe --api-json` / `sha256sum build/mmdm.exe build/mmdm_gui.exe` | 73 条（`mmdm.api/26`）；`bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`，与 07a / 08 报告里记的基线两条逐字相同（两个 exe 这一票没有被重链） |
| 6 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`dirty=yes`、`stale=no`、exe 的 sha256 与第 5 条同一条 |
| 7 | 本文件 | — |

## 九、下一票接点

- **06（视图写）**：`add_model` 不把新模型变成当前模型、`delete_model` 不清选择、`move_model` 不让选择跟着走。旧树这三件事都在 `gizmo().stand_on_the_model` 那一条上，"当前模型是实例不是位置"那套接替规则（拿走站着的那一份时同下标接替、拿走最后一份由前一个接、拿走别的那一份选择不动）写在 `app_session_edit.cpp:166-203` 与 `app_session_load.cpp:357-371`，是 06 的输入。`select_model` 与它同一张票。
- **07 其余写**：它们要的形状这一票已经跑通了一次——写值门（`add_a_model` / `remove_a_model` / `move_a_model`）+ `AnswerWith<EditData>` + 拒绝时 `keep_the_document` + 位置与身份分开（`the_model_a_call_names`）。`set_frame` / `open_motion` / `camera_set_key` 这些只要不再多出第五形参，就都是同一副骨架。
- **08（史）**：这三条都不写史；一步一层由宿主那个监听者按 `writes.document` 推。被拒的挪与删、被拒的加都交回原值，身份不动，检查点因此不压。
- **09a1（世界进存储）与带模型的求值**：器械场景探针第 9 步那一份值（2 份模型，第一份 206 根骨、305 行；两份 339 行）是新层第一次真的有一个带模型的编辑数据可以喂给 `world_diagnostics` / `set_frame` / `ik_takeover` / `collapse_controllers` 的地方；那一族接上时把这一段的 `new_project` + `add_model` 两步抄过去就是它的起点（不要另造一份"造模型"的器械）。
- **16（一族一台探针）之后**：这一票的读数是第九个探针 `probe_the_scene`，`main` 里只多注册一行与调用一行。它不清派生存储的任何一格：资产缓存按 `parses + hits` 的差值判，行模型那一格本来就是按（编辑数据身份、资产格）作键的缓存。别的族要"一份带模型的会话"时，照它这几步（`new_project` → `add_model`）自己造，别再共享一台 `SessionHost`；读缓存时也照它这样判差值，别去清。
- **11（前端搬家与接口表）**：`add_model` 的参数表与旧树同一个 `path`；`delete_model` 的 `model` 可省（省略 = 选择站着的那一份）；`move_model` 的 `identity` / `to` 都必填。前端那条"没给路径就弹文件框"的路在新层没有位置，搬家时归前端。
