# 05a3 报告：骨架读数在新树上重写

分支 `stageii/05a3-the-rig-readings`，基线 `aeea70bd`，已把 `main`（05a4 摘要、05a5 行模型、13 落地收成一个）合进
本分支。这一票只动新树：六条读数（`properties`、`handles`、`controller_value`、`ik_graph`、`model_usage`、
`dump_bones`）在 `src/operators_next/` 上按四形参纯签名重写，派生存储多了三格（骨架姿态、两种约束图），旧树一个
字节没动。

## 一、六条的签名与答案

六条是同一副签名，只有实现不同（`src/operators_next/rig_family.cpp`）：

```cpp
AnswerNothing the_properties_of_the_selection(const Params &, const EditData &edit, const session::View &view,
                                              const session::EditStack &);
AnswerNothing the_handles_over_the_selection(const Params &params, const EditData &edit, const session::View &view,
                                             const session::EditStack &);
AnswerNothing the_value_of_one_controller(const Params &params, const EditData &edit, const session::View &view,
                                          const session::EditStack &);
AnswerNothing the_graph_of_one_model(const Params &params, const EditData &edit, const session::View &view,
                                     const session::EditStack &);
AnswerNothing the_cost_of_each_model(const Params &, const EditData &edit, const session::View &view,
                                     const session::EditStack &);
AnswerNothing the_bones_of_one_frame(const Params &params, const EditData &edit, const session::View &view,
                                     const session::EditStack &);
```

签名里没有会话类型、没有宿主面、没有派生存储（存储经 `the_derived_store()` 在层内取）。手势直接读
`view.gesture()`（`frame`、`dragging`、`grab_spec`、`drag_controller` 四格是这一票读到的），一个字节都不写。

| 算子 | 答案形状 | 文本的家 | 可见性 | 参数 |
| --- | --- | --- | --- | --- |
| `properties` | `Properties` | `the_properties_text` | Internal | 无 |
| `handles` | `Handles` | `the_handles_text` | Internal | `width`、`height`（可选，Integer） |
| `controller_value` | `Text` | `the_controller_value_text` | Visible | `name`、`frame`、`model` |
| `ik_graph` | `Text` | `the_ik_graph_text` | Visible | `model` |
| `model_usage` | `Text` | `the_model_usage_text` | Visible | 无 |
| `dump_bones` | `Text` | `the_bones_text` | Visible | `model`（钉）、`output`（必填）、`format` |

答案的形状在 `the_reading_text.h`，按新裁的命名：读数的答案叫 `*Reading`（`PoseReading`、`MorphWeightReading`、
`CameraFramingReading`、`PropertiesReading`、`ViewCameraReading`、`CameraGizmoReading`、`HandlesReading`、
`ControllerValueReading`、`IkGraphReading`、`ModelUsageReading`、`BonesReading`），存储那一格叫 `RigSlot`。
没有一条借 `session/app_session.h` 里的 `AppProperties` / `AppGizmoReading`（那个头会把借条一起拉进来）。

注册（`rig_family.cpp` 的 `register_the_rig_family`，六条各一行 `add_operator`；函数名保留 `the_`，文件与类型不带）：

```cpp
void register_the_rig_family() {
    Operator properties = a_rig_reading("properties", OperatorVisibility::Internal, the_properties_of_the_selection);
    ...
    add_operator(properties);
    Operator handles = a_rig_reading("handles", OperatorVisibility::Internal, the_handles_over_the_selection);
    ...
    add_operator(handles);
    Operator controller_value = a_rig_reading("controller_value", OperatorVisibility::Visible,
                                              the_value_of_one_controller);
    ...
    add_operator(controller_value);
    Operator ik_graph = a_rig_reading("ik_graph", OperatorVisibility::Visible, the_graph_of_one_model);
    ...
    add_operator(ik_graph);
    Operator model_usage = a_rig_reading("model_usage", OperatorVisibility::Visible, the_cost_of_each_model);
    ...
    add_operator(model_usage);
    Operator dump_bones = a_rig_reading("dump_bones", OperatorVisibility::Visible, the_bones_of_one_frame);
    ...
    add_operator(dump_bones);
}
```

写面与纯度都由签名算，十二行 `static_assert` 钉住（`rig_family.cpp`）：

```cpp
static_assert(writes_of_the_implementation<decltype(&the_properties_of_the_selection)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_handles_over_the_selection)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_value_of_one_controller)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_graph_of_one_model)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_cost_of_each_model)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_bones_of_one_frame)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_properties_of_the_selection)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_handles_over_the_selection)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_value_of_one_controller)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_graph_of_one_model)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cost_of_each_model)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_bones_of_one_frame)>);
```

## 二、资产的键

- 资产只有一处：存储里的 `assets`（`session::ParsedAssetCache`），键是**盘上那个文件**（绝对化 + 规范化路径、
  大小、写入时刻），不是值的身份，也不是模型下标。
- 六个入口各先 `bind_the_assets(edit)` 一次（读门 `the_asset_of` 自己不解析，这是 05a2 立的形状）；同一次调用里
  重复 bind 是幂等的，缓存按文件身份命中。
- 模型身份（`#7` 那种）只用来认"哪一份模型"（`the_model_a_call_names`），不是资产的键：两份模型站同一个文件时
  共享一份资产。

## 三、图怎么进存储

派生存储多了两格，键都是**文本的身份**，都不是资产指针：

```cpp
struct ParsedGraphSlot {            //   文档自己带的那份图：键是那份文本的身份（GraphValue::identity()）
    Identity identity;
    IkConstraintGraph graph;
    bool holds = false;
};
struct DerivedGraphSlot {           //   从骨架派生出来的那一半：键是资产的文件身份（asset->key.text()）
    std::string asset_key;
    std::string text;               //   派生图的序列化文本（sha256 就是它的）
    std::shared_ptr<const IkConstraintGraph> graph;
    bool holds = false;
};
```

取用顺序（`the_constraint_graph_of`）：值自己那一格 `edit.graph_of(model)` 带图 → 按文本身份解析一次并留在
`parsed_graphs`；不带图 → 按资产的文件身份派生一次（`ik_derive_constraints` + `ik_constraint_graph_capture_model`），
图与文本一起留在 `derived_graphs`。`source` 由值自己的 `origin()` 答（空则 `none`），派生的那一半由本层答
`model`；`sha256` 是那份文本的 sha256，不另存一格。`matches_model` 只在解析到资产时判（没有骨架可比就不编一句
"不匹配"）。

## 四、骨架那一格（派生存储的第四个自证格）

```cpp
struct RigSlot {
    Identity edit_version;      //   这份姿态是按哪一份编辑数据算的
    Identity frame_key;         //   按哪一版视图的帧键（候选姿态在里面）
    FrameIndex frame = -1;      //   哪一帧
    bool holds = false;
    long long changes = 0;      //   算过几次：读一次不动
    std::string profile;        //   机器由文档自己的档位与子步建
    int substeps = 1;
    std::unique_ptr<SkeletonEvaluator> machine;
    PoseSet poses;
};
```

- `the_pose_at(edit, view, frame)`：先 bind 资产，档位或子步换了就换一台机器（旧机器算的是另一份值的答案），
  三格键有任一不等就求值一次（相位记在 `evaluation_replay` 那一格），否则把驻留那一份交回。
- `the_pose_stands_at(edit.identity(), view.frame_key(), frame)`：一次比较，答"这一帧算过没有"。
- `the_rig_machine()`：机器自己（`model_usage` 的账是它的），没算过时是空指针——不造一份"没装过的空表"。
- 预算：`held_bytes()` 把这一格算进去（每条结果的骨矩阵与形态权重按字节量）；`settle()` 的次序现在是
  档位 → 时间轴末尾 → 行模型 → 帧记事本 → 产物证据 → 姿态表，`settle()` 上面那段注释把这个次序说全了；
  丢姿态表丢的是**答案**（`holds=false`，一次求值就能重算），不丢机器——机器的账就是 `model_usage` 答的那份答案。
  状态快照与解析过的资产不丢（前者是下一次调用就问的那一份，后者没有自己的丢弃口）。
- 这台机器是"骨自己那份"：没有 `PhysicsStepper`，所以物理驱动的骨停在其动画姿态；世界是另一台机器（有它自己的
  历史与回退），不在这张票里。

## 五、不落地那条怎么保证

读数对三份值只读：六个实现只收 `const` 引用，写面由返回类型钉死为 `session::Nothing`（十二行 `static_assert`）。
新树里没有一道视图写门被读数用过：

```
$ git grep -n "write_the_gesture\|take_the_view" -- src/operators_next
（零匹配，rc=1）
```

老树里 `the_properties` / `the_handles` 写手势的两格，在新树里各归各处：

| 老树那一格 | 新树谁答 |
| --- | --- |
| `GizmoGesture::evaluated_frame`（读数写它） | 派生存储的 `RigSlot`：键（编辑数据身份、视图帧键、帧号）一次比较就答"这一帧算过没有"。`properties` 的 `computed` 与 `the_pose_answers_this_frame` 读它。手势里那一格在新树没有任何读者与写者。 |
| `GizmoGesture::site`（读数写它） | 这次调用自己的像素对：`handles` 的 `width` / `height` 形参。`view.gesture().site` 仍由手势算子（票 06/07 的写者）写给手势自己用，读数不碰。 |

于是 `picture_key`（读整格手势）不会被读数推动：读数一个字节都不往视图里写。

## 六、旧树零改动、产品不变、器械与测试

```
$ git diff --stat aeea70bd -- src/session src/gui src/cli src/operators src/core src/control
（空：旧树六个源码目录一个字节没动）

$ git diff --stat main -- tests
 tests/the_shadow_tree_runs.cpp | 62 ++++++++++++++++++++++++++++++++++++++++--
 1 file changed, 59 insertions(+), 3 deletions(-)
```

`tests/` 上那一支是器械 `the_shadow_tree_runs.cpp`（工具，不是判据）：`main` 上它已经在长（05a5 加了三步），这一票
加了 11 步（19 → 32），其余旧树判据一个都没碰。

```
$ sha256sum build/mmdm.exe build/mmdm_gui.exe
bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859 *build/mmdm.exe
d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9 *build/mmdm_gui.exe

$ ./build/mmdm.exe --api-json | py -c "import json,sys;print(len(json.load(sys.stdin)['operators']))"
73

$ mise run build      → [OK] build/mmdm.exe，exit=0
$ mise run lint       → [lint] python scripts/lint/source_hygiene.py --all，exit=0
$ ./build/shadow_tree_runs.exe
instrument done steps=32 failures=0
$ mise run test --tier fast --no-build -j 4
counts: cases=134 passed=134 failed=0 errored=0 skipped=0 unknown=0 => green
[FILE] build/test-results/20261112T160000Z-fast-j4.txt（HEAD f8f5ff69，dirty=no）
```

两个 exe 的 sha256 与基线同一条（这一票之前先跑了一趟 `mise run build`，读数就是上面这两行）；产品这一轮不链接
新层，所以六条只在影子里注册。红模块名清单：无（一趟零红）。

## 七、器械接上了（32 步 0 失败）

`tests/the_shadow_tree_runs.cpp` 现在也调 `register_the_rig_family()`，并加了 11 步（19 → 32）。加的那几行：

```cpp
        const OperatorResult properties = ask(host, "properties");
        std::printf("step=%d properties-cells pose_ok=%s problem=%s\n", ...);
        check(!truth_cell(properties.reading.text, "ok"), "the properties reading of an empty session answers no pose");
        check(text_cell(properties.reading.text, "problem") != "-", "the pose says why it is not there");

        Params the_pixels;  the_pixels["width"] = "800";  the_pixels["height"] = "600";
        const OperatorResult handles = ask_with(host, "handles", the_pixels);
        check(truth_cell(handles.reading.text, "camera_gizmo_ok"),
              "the camera gizmo answers a pixel when the call carried a pixel pair");
        const OperatorResult handles_without_pixels = ask(host, "handles");
        check(!truth_cell(handles_without_pixels.reading.text, "camera_gizmo_ok"),
              "the camera gizmo answers no pixel when the call carried none");
        check(text_cell(handles_without_pixels.reading.text, "camera_gizmo_problem").size() > 4,
              "the camera gizmo names the pixel pair it did not get instead of guessing one");

        const OperatorResult graph = ask(host, "ik_graph");
        check(graph.refused, "the graph reading of a session with no model is refused by name");
        Params the_product;  the_product["output"] = "build/test-tmp/instrument/bones.jsonl";
        const OperatorResult bones = ask_with(host, "dump_bones", the_product);
        check(bones.refused, "the bone exit of a session with no model is refused by name");

        ask(host, "model_usage");  ask(host, "model_usage");
        check(mmdm::operators::the_derived_store().rig.changes == 1,
              "two model usage readings asked the rig for one pose: the store answered the second");
        mmdm::operators::the_derived_store().rig.frame = 999;      // 键的一格，从外面伪造
        ask(host, "model_usage");
        check(mmdm::operators::the_derived_store().rig.changes == 2, "a forged key cell made the rig evaluate again");
```

读数（这台机器上跑的一趟）：

```
step=12 handles-cells families_drawn=0 camera_gizmo_ok=yes camera_gizmo_pixel=[400,300]
step=14 handles-cells camera_gizmo_problem=the real widget pixels of the viewport did not come with this call (now 0x0)...
step=15 reading name=ik_graph ... refused=yes refusal="ik_graph: refusing: nobody named a model and this scene has no current model..."
step=16 reading name=dump_bones ... refused=yes refusal="dump_bones: the bone exit: this scene holds no model..."
step=19 rig-evaluations changes=1
step=21 rig-evaluations after-forge=2
instrument done steps=32 failures=0
```

另有一个一次性程序（`build/smoke/`，不入库、不进口径）拿真 PMX 跑过六条，读数在下面这一节里；它证明的是同一批
读数在有模型时也答得出（姿态、两族手柄的屏幕几何、派生出来的那张图、求值器的账、写出的骨矩阵），不是只在空会话
上答"没有"。

## 八、真模型上的一次机读

`assets/fixtures/single-leg-ik.pmx` + 一条选中骨，经口调六条：

```
properties       ok=1  pose.ok=true，bone 0「全ての親」，can_translate=true can_rotate=true（computed 同样成立）
handles          ok=1  selected=1 can_translate=1 can_rotate=1 families_drawn=2，两族的 ok 都是 true（800x600，pivot_screen=[400,548.8]）
controller_value ok=1 kind=missing（没点名），model_identity=#7，model_name='左脚ＩＫ'
ik_graph         ok=1 constraints=1 derived=1 generated=0 source=model sha256=0c2c6e57… matches_model=yes
model_usage      ok=1 runtime_builds=1 sampler_builds=1 world_matrix_updates=10
dump_bones       ok=1 bones=5 bytes=417 sha256=35b187f0…
```

图那一格另跑一次：把派生出来的文本写回值的图那一格（`write_the_graph`，origin=`file`）再读两次，两次都答
`source=file constraints=1 sha256=0c2c6e57… matches_model=yes`——同一份文本解析一次，键是文本自己的身份。

## 九、合 main 时解掉的四处（并集）

| 文件 | 怎么解 |
| --- | --- |
| `derived_store.h` | 三格并存：我的 `RigSlot` / `ParsedGraphSlot` / `DerivedGraphSlot` 与 05a4 的 `TimelineEndSlot`、05a5 的 `RowModelSlot`。冲突区外面那个共享的 `bool holds = false; };` 给每个结构各写一次（不然两个结构会嵌套）。include 取并集（`session/view.h` 与 `session/row_model.h` 都要）。 |
| `derived_store.cpp` | 两边的函数都留；`held_bytes()` 把行模型与姿态表两项都算进去；`settle()` 的次序在注释里说全（档位 → 时间轴末尾 → 行模型 → 帧记事本 → 产物证据 → 姿态表），姿态表插在便宜那一侧的末尾。两个匿名 namespace 合成一个。 |
| `the_reading_text.h` | 文本出口取并集：`the_digest_text` / `the_timeline_text` / `the_rows_text` / 导出那几条 与 我这一族六条并存；结构那一段同样给每个结构各写一次共享的 `};`。 |
| `the_reading_text.cpp` | 同上，函数体取并集。 |

合完之后的读数：`mise run build` 全档绿、`mise run lint` 绿、器械 32 步 0 失败、fast 134 绿、两个 exe 的 sha256
与基线同一条、`--api-json` 仍 73。

## 十、偏离与理由

1. **`handles` 多了两个形参**（`width`、`height`）。新树没有借条，像素对只能随调用进来；旧树那条读数的像素对
   就住在借条上（`ticket.read.viewport`）。手势那一格 `site` 不拿来当来源：读数写它正是这一票要消灭的那件事，
   而"没装过就答一份静态空表"的取用点是被禁的。
2. **四条读数的形状用 `AnswerShape::Text`**（`controller_value`、`ik_graph`、`model_usage`、`dump_bones`）：
   旧树这四条把数据那一半塞进状态 JSON，没有自己的形状；`AnswerShape` 今天没有它们各自的格子，这一票不为它们
   开新枚举。
3. **`computed` 与 `pose` 同一趟里都成立**：`pose` 先算（求值一次），`computed` 再读键——旧树同一次调用里也是
   这个次序（`the_pose` 先 `evaluate_at`），所以两格同时成立不是新行为。
4. **`picking_camera_sha256` 用"手势站的那一帧"**（`view.gesture().frame`，没落帧就是文档记的那一帧，再没有就是
   会话站的那一帧）：旧树那一处读的是 `the_frame_of()`，同一套三档。装配那一格用会话站的那一帧。
5. **物理不在这台机器里**（第四节末）：`properties` / `handles` / `dump_bones` 答的是骨与形态自己那份姿态。
   世界（推进、回退、快照）是另一台机器，09 接它；接上之后这一格只换机器，不改读数的签名。
6. **命名照新裁**：文件 `rig_family.*`、类型 `*Reading` / `RigSlot`，函数名保留 `the_`。`main` 上那批 `The*` /
   `the_*` 文件由票 14 收回去，这一票只保证自己新加的不再添乱。
7. **注释**（AGENTS 要求逐处上报理由）：`rig_family.cpp` 约 34 行、`the_reading_text.*` 28 行、
   `derived_store.*` 约 48 行。五类，都是"代码自己看不出为什么必须这样"：① 像素对为什么随调用进来而不是写进手势；
   ② 图的两格键为什么是文本身份与文件身份（不是指针）；③ 这台机器为什么没有 stepper、预算为什么丢答案不丢机器、
   丢的次序为什么是这个次序；④ 手势站的那一帧为什么有三档来源；⑤ 写面与纯度为什么由签名算（`static_assert` 前
   那一句）。

## 十一、下一票从这里接

- 05a6（账）：照这六条写——四形参、`AnswerNothing`、入口先 `bind_the_assets`、机器要的格子进 `DerivedStore` 并带键。
- 09（机器搬与编排重写）：`RigSlot` 这一格是姿态机器的家；世界那台机器接进同一格（键加上世界要的那几格），
  `model_usage` 与 `dump_bones` 不用改签名。
- 06/07（视图写、编辑数据写）：`view.gesture().site` / `frame` 的写者在那里；这一票的读数只读它们。
- 10（前端改指新层）：`handles` 的 `width`/`height` 由界面层按视口控件的真实像素传。
- 14（名字收冠词）：这一票新加的名字已经照新裁取；`the_reading_text.*` / `the_rig_family`→`rig_family` 那一类
  改名票里没有我的东西了。
