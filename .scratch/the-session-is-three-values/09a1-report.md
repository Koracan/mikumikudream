# 09a1 报告：世界进存储，连同"有人能站上某一帧"

分支 `stageii/09a1-the-world-goes-into-the-store`，基线 `254eb95b`。八个提交，一次提交一个概念：

- `9c5ccfd7` 那个"会话站在哪一帧"的算法有了一个家（`values`）：两个族要同一个答案，不抄第二份。
- `aa76ab45` 一份模型站的那张图有了一个家（`model_graphs`）：世界那把钥匙要点名文档自己带的链，它不去抄骨架那一半。
- `fa7aa82f` 世界进了存储：一格、账里一行、丢弃表不认它。
- `512082df` 世界被带到某一帧：键、两套规则、快照回退、重放。
- `3bedcb4c` `world_diagnostics` 与 `reset_physics` 还上了 05a6 的债。
- `d6c8bb48` `set_frame` 与 `step_frame`：游标的落点，也是世界前进的入口。
- `949fb4d2` 器械的第十个探针。

旧树一个字节没动（第八节第 5 条）。

## 一、四条的形状

签名（都是四形参、都不收 `State &`）：

```cpp
Answer the_account_of_the_world(const Params &, const EditData &, const session::View &, const session::EditStack &);
Answer the_world_thrown_away(const Params &, const EditData &, const session::View &, const session::EditStack &);
AnswerWith<session::View> the_cursor_stands_on_the_frame(const Params &, const EditData &, const session::View &,
                                                         const session::EditStack &);
AnswerWith<session::View> the_cursor_steps_from_where_it_stands(const Params &, const EditData &, const session::View &,
                                                                const session::EditStack &);
```

| 算子 | 家 | 可见性 | 答案 | 形参 | 写面 |
| --- | --- | --- | --- | --- | --- |
| `world_diagnostics` | `ledger_family.cpp` | Internal | `Answer`（`Text`：七格） | 无 | 无 |
| `reset_physics` | `ledger_family.cpp` | Visible | `Answer`（`Text`） | 无 | 无 |
| `set_frame` | `frame_family.cpp` | Visible | `AnswerWith<View>` | `frame` 必填 Integer | 视图 |
| `step_frame` | `frame_family.cpp` | Visible | `AnswerWith<View>` | `frames` 必填 Integer | 视图 |

前两条住在账那一族（05a6 的约定），注册形状照它已有的 `a_ledger_reading`；后两条是一族新的（`register_the_frame_family()`），因为它们是"会话站在哪一帧"这一件事的入口。四条都不进 `--api-json` 的写面表以外的地方：产品那 73 条与两个 exe 是旧树给的，这一票没有把它们改指新层（第八节第 5 条）。

拒绝与参数照旧树：

- `set_frame` 的帧不在 `[start, end]` 里：`set_frame: refusing: frame N is not in [start, end] = [s, e] (the timeline has only that segment, and an out-of-range scrub must not be silently clamped); nothing was done`。这一句是旧树 `[FAIL] timeline: …` 那一段的散文，去掉的是旧树"load record 与 live range 差在哪里"那一截（跑记录的末尾在新层没有家）。
- `step_frame` 的 `--frames 0`：旧树原句 `step_frame: refusing: --frames 0 walks nowhere (a press that changes nothing is refused rather than counted as a step); nothing was done`。越界的相对步不拒绝：收进 `[start, end]` 并说出来（旧树的钳位与那句"clamped to the first / last frame"）。
- `reset_physics` 在存储里没有世界可换时按名拒绝（"there is nothing to reseed"）。这一句与旧树的 `this session has no physics world at all …` 同一条意思，主语换成"这一层的存储"（算子收不到会话）。
- 非整数的形参由门按旧文案拒（`validate_params`），与旧树同一处文本。

## 二、世界那一格

`DerivedStore::WorldSlot`（`derived_store.h`）：

```cpp
struct WorldSlot {
    std::unique_ptr<PhysicsStepper> stepper;   // 机器：留着
    session::WorldKey built_on;                // 它建在哪把键上
    bool walked_from_the_start_frame = false;  // 它是按哪一套规则走出来的
    bool hit = false;                          // 最后一次读：一步没走
    long long snapshot_restores = 0;            // 这一份世界的账
    long long replayed_frames = 0;
    long long substeps = 0;
    double elapsed_ms = 0.0;

    long long bytes() const;
};
```

- 键是 `session::WorldKey`（旧树那个值类型，`world_key.h`）：`inputs`（档位、帧率、子步、重力、预滚、每份模型的静态身份、种子帧，再加"这份文档跑不跑步进器"）与 `evaluation`（按物理骨集投影的求值）。两半都是值，所以"手边这份世界还答不答得了这份值"是一次比较，不另立计数器。
- **`bytes()`**：`stepper->snapshot_readings().bytes_retained`，且 `count == 0` 时算 0。理由写在那一段注释里：这一步自己的尺子量的是快照环（它报的字节数是上一次称的那一环），环空了就该重新归零；Bullet 世界自己的堆不是这一层的事，姿态通道是 `rig` 那一格、在那边记一次。
- **不带 `let_it_go()`**，**不在丢弃表里**。表照旧八档，一格没动：

```cpp
static const std::array<ADroppedCell, kDroppableCellCount> table = {{
    {[](DerivedStore &store) { return store.profile.let_it_go(); }, &DroppedCells::profile},
    {[](DerivedStore &store) { return store.timeline_end.let_it_go(); }, &DroppedCells::timeline_end},
    {[](DerivedStore &store) { return store.let_a_parsed_graph_go(); }, &DroppedCells::parsed_graphs},
    {[](DerivedStore &store) { return store.let_a_derived_graph_go(); }, &DroppedCells::derived_graphs},
    {[](DerivedStore &store) { return store.row_model.let_it_go(); }, &DroppedCells::row_model},
    {[](DerivedStore &store) { return store.let_a_frame_go(); }, &DroppedCells::frames},
    {[](DerivedStore &store) { return store.let_an_evidence_go(); }, &DroppedCells::product_evidence},
    {[](DerivedStore &store) { return store.rig.let_it_go(); }, &DroppedCells::rig},
}};
```

  表前那段注释这一票改成了三句：姿态表排最后是"丢答案不丢机器"；状态快照不进来是"下一次调用就问它"；**世界不进来是因为重建它最贵**——从种子帧一帧一帧走，每一帧的刚体、关节、接触流形与快照都重来一次。于是 `kDroppableCellCount` 仍是 8，`kDerivedCellCount` 从 8+1 变成 8+2（不丢的两格：状态快照与世界）。器械第 30 步把这条读出来：上限压到 1 字节、作用域收尾结算之后 `world=152808` 与压之前逐字相同、`dropped.world=0`，而同一次结算把 `row_model` 丢了一次。
- **账里多一行 `world`**：`the_account()` 的第十行（`profile … rig, state, world`），`DroppedCells::world` 是它的丢弃计数（永远是 0）。账的 `version` 因此 `4 → 5`（名字与内容一起变，号跟着走）。
- **`reset_physics` 换的是什么**：`stepper->reset_world()`（刚体、关节、接触、快照、`built` 全丢）加上 `built_on = WorldKey{}` 与这一份世界的账归零。留下的是 `stepper` 这个对象本身：`world_builds` 与 `steps` 是它"这一生"的数，不是这一份世界的数——所以"reset 之后下一帧重建（`world_builds` 加一）"是同一台机器数出来的下一次建造，而不是从 0 重新开始。

## 三、世界的账在哪一步动

**在 `set_frame` / `step_frame` 里动，不在 `properties` 里动。** 世界的输入是姿态通道，把世界带到某一帧就必须先把那一帧的姿态算出来交给它（`begin_frame` 读通道摆锚、`substep` 走、`end_frame` 写回），所以移动游标这一条路自己把这一段的每一帧都算上并把世界推过去。读（`properties` / `handles` / `model_usage`）仍然只在需要时算姿态，它不推世界、也不改世界的账。这一票没做的"懒推进"是另一条路（世界只在要画面时前进），票面允许它，但那样 `set_frame` 之后的 `world_diagnostics` 会是全零；探针实测的就是"移动帧这一条真的路"。

第十个探针 `probe_the_world`（自己一台 `SessionHost`）的机读行，逐行就是"账在哪一步动"：

```
probe=world host=new view_identity=16b22956… models=0 depth=0 cursor=0
face name=world_diagnostics document=no view=no history=no
face name=reset_physics document=no view=no history=no
face name=set_frame document=no view=yes history=no
face name=step_frame document=no view=yes history=no
step=4 world when=before-any-move world_builds=0 steps=0 substeps=0 hit=no
step=6 world when=reset-without-a-world refused=yes says-there-is-nothing-to-reseed=yes
step=9 world when=after-the-first-move world_builds=1 steps=242 substeps=22 hit=no
step=12 world when=after-the-reset world_builds=1 steps=242 substeps=0
step=15 world when=after-the-second-move world_builds=2 steps=244 substeps=24 hit=no
step=18 world when=the-same-frame-again world_builds=2 steps=244 substeps=0 hit=yes
step=21 world when=after-one-step cursor=12 world_builds=2 steps=246 substeps=2
step=24 world when=a-frame-behind snapshot_restores=1 replayed_frames=5 substeps=10 world_builds=2 cursor=5
step=26 world when=refused-a-frame-past-the-end refused=yes says-it-is-not-in-the-segment=yes
step=30 world when=a-cap-of-one-byte world=152808 world_before=152808 dropped_world=0 dropped_row_model=1 held_bytes=218495 budget_bytes=1
probe=world done steps=31 failures=0
instrument done steps=139 failures=0
```

七格在每一步的原文（`world_diagnostics` 自己的答案，探针从这段文本里读，不另存一份）：

```
{"world_builds":0,"snapshot_restores":0,"replayed_frames":0,"hit":false,"substeps":0,"steps":0,"elapsed_ms":0}
{"world_builds":1,"snapshot_restores":0,"replayed_frames":0,"hit":false,"substeps":22,"steps":242,"elapsed_ms":28.0657}
{"world_builds":1,"snapshot_restores":0,"replayed_frames":0,"hit":false,"substeps":0,"steps":242,"elapsed_ms":0}
{"world_builds":2,"snapshot_restores":0,"replayed_frames":0,"hit":false,"substeps":24,"steps":244,"elapsed_ms":27.5091}
{"world_builds":2,"snapshot_restores":0,"replayed_frames":0,"hit":true,"substeps":0,"steps":244,"elapsed_ms":0.0309}
{"world_builds":2,"snapshot_restores":0,"replayed_frames":0,"hit":false,"substeps":2,"steps":246,"elapsed_ms":0.2854}
{"world_builds":2,"snapshot_restores":1,"replayed_frames":5,"hit":false,"substeps":10,"steps":232,"elapsed_ms":1.9193}
```

读法：

- **开场**（第 4 步）：`open_session` + `add_model` 之后一份世界都没有（`world_builds=0`，`steps=0`）。世界的建是懒的：没有人站上某一帧，就没有世界。
- **第一次移动**（第 9 步）：`set_frame(10)` 一行把 `world_builds` 从 0 抬到 1、`substeps=22`（11 帧 × 每帧 2 子步）、`steps=242`。账在 `set_frame` 这一步动，不是 `properties`。
- **`reset_physics`**（第 12 步）：世界的载荷与它那一份账一起走了（`substeps=0`、`hit=no`），`world_builds` 还是 1、`steps` 还是 242——那两个数属于机器。
- **recovery**（第 15 步）：`set_frame(11)` 重建一次（`world_builds=2`，比 reset 之后那一个多一），并把 0..11 重新走了一遍（`substeps=24`）。**这就是票面那句"reset 之后下一帧重建、`world_builds` 涨一"。**
- **同一帧再来一次**（第 18 步）：`hit=true`、`substeps=0`、`world_builds` 不长：世界站在那一帧上，这一读一步没走。
- **相对一步**（第 21 步）：`step_frame(1)` 从 11 走到 12，`substeps=2`、`steps` 长了两步，世界不重建。
- **往回一帧**（第 24 步）：`set_frame(5)` 从快照环（每 10 帧一枚）取最新的一枚（帧 0），重放 1..5 五帧；`snapshot_restores=1`、`replayed_frames=5`、`steps` 退回 232——快照把世界自己的步数也放回去了，这正是"回退不是再往前推"。
- **一条反证**（第 26 步）：`set_frame(9999)` 按名拒绝，游标留在 5。
- **上限不认世界**（第 30 步）：见第二节。

`elapsed_ms` 是唯一一格时长，器械只打印、不判它（判据不读负载）；同一份工作它会随负载变，所以探针没有拿它当任何一条的期望值。

## 四、注册与自证

两条账的调用（`ledger_family.cpp`）：

```cpp
static_assert(writes_of_the_implementation<decltype(&the_account_of_the_world)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_world_thrown_away)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_account_of_the_world)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_world_thrown_away)>);
```

两条帧的调用（`frame_family.cpp`）：

```cpp
static_assert(writes_of_the_implementation<decltype(&the_cursor_stands_on_the_frame)> == Writes{false, true, false});
static_assert(writes_of_the_implementation<decltype(&the_cursor_steps_from_where_it_stands)> ==
              Writes{false, true, false});
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cursor_stands_on_the_frame)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cursor_steps_from_where_it_stands)>);
```

四条都纯：没有一条碰 `State`，没有一条写编辑数据或编辑史。两条世界调用"改了东西"改的是存储里那一格（与 `derived_store_budget` 同形：那是这一层的缓存，不是三份值），所以四形参不是漏了一个 `State &`——加它等于说"这笔调用写这一层的状态对象"，它不写。

器械的 `face` 四行就是这套自证的机器读数（第三节那四行），`world_diagnostics` 与 `reset_physics` 是 `document=no view=no history=no`，`set_frame` 与 `step_frame` 是 `view=yes`。

## 五、热点文件逐行理由

**`derived_store.h`**（这一票非动不可：票面要求 `WorldSlot` 进 `DerivedStore`）。

| 处 | 改了什么 | 为什么非动 |
| --- | --- | --- |
| include 两行 | `core/physics_stepper.h`、`session/world_key.h` | 格子持有 `unique_ptr<PhysicsStepper>`（析构要完整类型）与 `WorldKey`；键是值类型，不抄第二份 |
| `kDerivedCellCount` | `+1` → `+2`，注释改一句 | 不丢的格子从一格变两格（状态快照、世界），账的行数才与格数对得上 |
| `WorldSlot` | 新格：成员与注释 | 票面的射程 |
| `WorldSlot::bytes()` | 内联在头里，与其余格同形 | 一格自己报自己的字节，`derived_store.cpp` 一个字不用动 |
| `DroppedCells::world` | 新计数 | 账的每一行都要一个丢弃计数，这一行永远是 0 |
| 成员 `WorldSlot world;` | 在 `rig` 之后 | 格子的家 |
| 账那一段注释 | 改成"可丢的按丢弃序，后面跟着不丢的两格" | 行序就是丢弃序，多了一行要说清它站在哪 |
| `the_account()` 的第十行 | `{"world", world.bytes(), dropped.world}` | 账里多一行 |
| 丢弃表那段注释 | 加"世界不进来：重建它最贵" | 表里没有它，读表的人必须看得到理由 |
| `the_order_a_cap_drops_them()` | 一个字没动 | 世界不参与丢弃 |

**`values.h` / `values.cpp`**（各加一处，都是"两个族要同一个答案"）。

| 处 | 改了什么 | 为什么非动 |
| --- | --- | --- |
| `values.h` 一行声明 + 两行注释 | `the_frame_this_session_stands_on` | 游标收进时间线的范围、没有帧可站时落在起始帧——`step_frame` 与`rig` 那一族读的是同一个答案；`rig_family.cpp` 的私有副本删掉了，不然就是两处 |
| `values.cpp` 五行 | 它的定义 | 同一条 |

**没有动的热点**：`reading_text.h`、`answer.h`、`derived_store.cpp`（尺子与取用器都没变）、`operator.h`、`door.cpp`、`registry.cpp`。

## 六、注释逐处理由

只列"从这一行看不出为什么必须这样"的：

1. `derived_store.h` `WorldSlot` 上五行：键是哪两半、为什么两半都是值、以及"步进器是机器、活得比它建的世界长"——最后这句是 `reset_physics` 的全部理由，不看它就会把 `world_builds` 从 0 重新数。
2. `derived_store.h` `WorldSlot::bytes()` 两行：为什么 `count == 0` 要读一次（尺子的数是上一次称的）。
3. `derived_store.h` 丢弃表那段：为什么世界不在表里（重建最贵）。
4. `world.h` `WorldAccount` 三行：七格各是什么，以及"没有一格是三份值的格子"。
5. `world.h` `WorldRead` 三行：一次读做了什么，四个格各是什么意思。
6. `world.h` `the_world_stands_on_the_frame` 四行：世界是缓存（改的是下一次读的价钱，不进任何答案）、物理关掉时不建世界、帧的边界由移动游标的算子挡住。
7. `world.h` `reset_the_world` 两行：载荷与键一起走，下一读取建。
8. `world.cpp` 六处助手各两三行：两套规则是哪两套、键是哪两半、物理骨集回答什么、一帧是"先发布姿态再走世界"、重建是一次请求由下一帧的 `begin_frame` 兑现。
9. `world.cpp` 结尾那段 `reset_the_world`：机器留下哪两个数、其余全走。
10. `frame_family.cpp` 三处：一行账的散文、游标与候选姿态的关系、"世界是缓存"。
11. `ledger_family.cpp` 三处：七格的文本、那句一行、以及 reset 与 `world_builds` 的关系。
12. `model_graphs.h`/`.cpp` 三处：为什么这一半只读文档自己的格子（骨架派生的那一半不带控制器约束、驱动不了任何东西）、为什么两个键都不是指针。
13. 器械 `probe_the_world` 上四行：为什么用 `open_session`（`new_project` 的末尾就是它的起始帧）、为什么不先清任何格子、以及"上限那几步站在作用域外面（每次调用自己收尾结算）"。

## 七、与票面的几处不同（每处都有据）

1. **探针用 `open_session(start=0, end=30)` 而不是 `new_project`。** `new_project` 造出来的文档末尾就是它的起始帧（0 帧、0 键），`set_frame(10)` 会被按名拒绝（"frame 10 is not in [start, end] = [0, 0]"）。票面要的是"加一份模型 → 走一帧 → 七格有非零 → reset → 下一帧重建"，所以探针开一份自己点名了末尾的会话，其余三步照票面。`add_model` 的路与 07b1 的探针相同（`.dsh/tda/miku.pmx`，被 gitignore，跑之前从主检出拷进工作树）。
2. **`reset_physics` 没有旧前端"只在实时预览下做事"的那道拒绝。** 那道拒绝说的是"导出预览每读一次都从起始帧重放，它没有自己的历史可丢"。这一层里世界是一格，"换掉它"在两种规则下都是同一件事；而切预览的算子（`set_preview`）还没搬进新层，留这道门这一票里它不可达（硬规矩禁止留一条永久拒答的产品范围）。它保留的拒绝是另一条：存储里没有世界可换（物理关着，或者还没有一帧被走过）。
3. **世界的账在 `set_frame`/`step_frame` 里动，不在 `properties` 里动。** 见第三节：世界一帧一帧走，每一帧的姿态是它的输入，所以移动帧那一条路自己算姿态并推世界；`properties` 仍旧只在要姿态时算，不改世界的账。
4. **没有搬的那一条旧知识**：`seek_world` 在快照重放之后还有一段自证（重放出来的那一帧与已记下的答案不一致时只丢掉那一条记事，不重建世界）。它判的是帧记事本的一格，而那一格这一层今天没有读者；世界这一票搬的是快照环、回退与重放，这条自证随帧记事本一起等后续票（票 09a 的后半：`digest --scope frame` 与帧缓存）。
5. **`world_diagnostics` 的七格名照票面**（`world_builds` / `snapshot_restores` / `replayed_frames` / `hit` / `substeps` / `steps` / `elapsed_ms`），旧树那两条叫 `rebuilds` 与 `stepper_steps`；名字变了，内容一一对应，读数因此不混两版。
6. **旧树 `steps` 不是线性的**（242 → 244 → 246 → 232）：物理自己会让刚体睡下去，也会被快照把步数放回去，所以探针判的是"长没长 / 退没退"，不判它等于某个数。

## 八、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；这一票碰过的 12 个文件重新编译后 `warning:` **0 条**（全档日志里只剩 Qt 配置脚本与 vendored nanoem 的既有警告，改动之前就在） |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all` 零命中；先是 `world.cpp` 里一个局部类型 `TheReadIsTimed` 撞了冠词棘轮，改名 `ReadIsTimed` 之后干净） |
| 2 | 四条注册 + 写面/纯度自证 | 第一节与第四节；器械 `face` 四行见第三节 |
| 3 | `WorldSlot` 的形状 | 第二节（`bytes()` 与丢弃表原文） |
| 4 | `./build/shadow_tree_runs.exe` | exit 0，`probe=world done steps=31 failures=0`，`instrument done steps=139 failures=0`；红证：把"重建那一条"的期望改成 `+2`，同一支 exe 出 `[FAIL] the move after the reset built the world again: world_builds grew by one more`、`instrument done steps=139 failures=1`、exit 2；改回之后 exit 0、`failures=0` |
| 5 | 旧树零改动 | `git diff --stat 254eb95b -- src/session src/gui src/cli src/operators src/core src/control` 零行；产品 `./build/mmdm.exe --api-json` 仍 **73** 条（`mmdm.api/26`）；`ninja -t commands mmdm.exe` 里 `next` **0** 匹配；两个 exe 与基线同一条 sha256：`build/mmdm.exe` `bea4586b…`、`build/mmdm_gui.exe` `d73c62a1…` |
| 6 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`dirty=no`、`stale=no`、`exe-sha256=bea4586b…`；结论行写的是 `@c01ca7e5`（量的是这一笔报告**之前**的那一个提交，树已经是干净的；报告自己这一笔不改 exe 一个字节），结果文件 `build/test-results/20261112T195321Z-fast-j4.txt` |
| 7 | 本文件 | — |

## 九、下一票接点

- **09a 的另一半**（时间线机器余下的部分）：求值器与姿态表这一格已经在存储里（`RigSlot`：机器 + 姿态表 + 键），这一票只让世界去读它；接下去是帧记事本那一格（`frames`，键里删掉会话序号）与 `digest --scope frame`、末尾（`timeline_end` 已有）、拾取几何与视口装配。
- **06a**（值级视图写）：`set_preview` 搬过来之后，"导出预览里 reset 没有历史可丢"那句话可以重新成为一条拒绝（如果那时还要）；`play_pause` 与 `step_frame` 走同一个落点。
- **06b**（`pick` / `render_display`）：它们要的正是这一格世界与这一格姿态表；世界只在移动帧与要画面时前进，两者共用 `the_world_stands_on_the_frame`。
- **07b2**（`switch_physics`）：它改的是文档里那个 physics 格与档位名，两者都在 `WorldKey::inputs` 的摘要里，所以世界会在下一次读时按新输入重建，不需要给它开第二个写口。
- **07c**（`render_frame` / `model_usage` 的物理那一格）：`stepper->report()` 与 `feasibility()` 都还没有读者；读者进来时它们读的就是这一格。
