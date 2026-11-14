# 09a3 报告：物理写回折回求值结果

分支 `stageii/09a3-the-physics-folds-back`，基线 `e434aca5`。三个提交，一次一个概念：

- `a03e55a9` 那一折：世界写回的那几行折回求值结果，读姿态的人拿到的就是结算后的那一份。
- `46382b5c` 器械的第十八台探针：两份样机，各读一对读数。
- 本文件。

旧树一个字节没动（第七节第 4 条）；产品 73 条、两个 exe 的 sha256 与基线逐字相同。

## 一、那一折在哪、按什么判"这一帧结算过"

### 1.1 搬过来的是哪一段

旧树那一折有两条入口，核心是同一个 `SkeletonEvaluator::republish_after_physics`
（`src/eval/skeleton_evaluator.cpp:1107`）：把姿态通道里刚体写回的那几行读到求值器的状态上，再跑"物理之后那一趟"
（`the_trip_after_the_write_back`），于是 `results()` 就是结算后的姿态。旧树在
`seek_world` 的每一帧（`evaluate` 里）、`continue_the_world_one_beat`（`timeline_world.cpp:441`）与
`republish_the_frame`（`timeline_gesture.cpp:76`）三处叫它。

新层的世界由 `world.cpp` 一步一步走（`the_world_steps_one_frame`：`begin_frame` → `substep` × n → `end_frame`），
写回落在 `DerivedStore::rig.poses` 这条通道里；**折**就是在这条写回之后补的那一句：

```cpp
world.stepper->end_frame(models, store.rig.poses, frame);
world.substeps += substeps;
if (world.stepper->last_frame_advanced() && world.hold_the_write_back(store.rig.poses, frame))
    the_write_back_folds_into_the_pose(edit, view, frame);
```

`the_write_back_folds_into_the_pose`（`world.cpp` 的匿名命名空间里，一个概念一处）：

1. 把世界记下的那几行放进姿态通道（物理自己的那一趟读的就是这条通道）；
2. `republish_the_physics_pass(models, poses)` —— 状态就是这一帧的 FK 趟，所以走便宜的那一半；它说状态不再成立时退到
   `republish_after_physics(...)`（旧树同一条退路，`continue_the_world_one_beat` 里那句 `if (!fast)`）；
3. 把通道原本那几行放回去。

第 3 步是这一折与旧树唯一形状不同的地方：旧树的通道里本来就只有世界写回的那一份（它的 `evaluate` 只在每帧发布一次），
新层的 `the_pose_at` 每算一次就发布一次，而通道是**世界摆锚的输入**（`begin_frame` → `refresh_bone_poses` →
`place_kinematic_bodies`）。折进来的行若不拿走，下一次同帧的步进就会把"结算后的姿态"当成这一帧的动画姿态去摆锚。
所以折的输入是存储那一格（第二节），折完通道回到它原来的样子，世界读到的仍是这一帧自己的动画姿态。

**`the_pose_at(...)` 与 `RigSlot` 之后的那一份。** 折写的是 `rig.machine->results()`，也就是
`the_derived_store().the_pose_at(edit, view, frame)` 交出的那一份、`picture.cpp` 的
`the_pose_the_picture_stands_on` 读的那一份。`picture.cpp` 一行未改（06b 报告第十节那句话成立）。

### 1.2 判据（旧树照搬）

世界的账自己说这一帧结算过没有：

- **结算过** = `world.stepper->last_frame_advanced()`，即 `PhysicsWorldReadings::advanced_this_frame`。它由
  `BulletPhysicsStepper::substep` 写（`performed > 0`，`bullet_physics_stepper.cpp:262`），`end_frame` 只在它为真时写回
  （同文件 `:271`）。旧树读的是同一个数：`the_world()->last_frame_advanced()`（`timeline_world.cpp:433`、
  `timeline_gesture.cpp:84`、`timeline.cpp:1021` 的 `physics_advanced`）。
- **没结算过** = 世界这一步一步都没走（文档的 physics 关着，或者这一读是命中）：写回一个字节也没写，于是
  `hold_the_write_back` 收不到任何一行、返回 false —— 那一帧的姿态就是动画姿态，与本票之前一样。

还有一处按同一个判据折：**世界站在这一帧、而姿态为另一个键又算了一遍**（拖动、数值输入、预览切换、一次不改变世界键的编辑）。
旧树那一条是 `republish_the_frame`；新层在 `the_world_stands_on_the_frame` 的命中分支里：

```cpp
const bool the_pose_was_already_here = store.the_pose_stands_at(edit.identity(), view.frame_key(), frame);
store.the_pose_at(edit, view, frame);
if (!the_pose_was_already_here)
    the_write_back_folds_into_the_pose(edit, view, frame);
```

世界成立（键、规则、帧都对）才走到这一支，所以折的输入一定是**这个世界**的账，而不是一份过期的姿态。

## 二、缓存进了哪一格

折出来的东西（世界写回的那几行：哪一份模型、哪一根骨、那一行的位置/旋转与"它是照着哪一份姿态写的"）要留住，
否则同一帧的姿态一重算就只剩动画姿态。它住在**世界那一格里**（`DerivedStore::WorldSlot`），不是机器上，也不是新开一格：

```cpp
//   One bone the world's write-back wrote: the model it stands in, the bone, and the row it wrote. ...
struct WrittenBackBone {
    std::size_t model = 0;
    std::size_t bone = 0;
    BonePoseSample sample;
};
...
struct WorldSlot {
    std::unique_ptr<PhysicsStepper> stepper;
    session::WorldKey built_on;
    bool walked_from_the_start_frame = false;
    //   The frame the write-back settled and the rows it wrote there. ...
    FrameIndex settled_frame = -1;
    std::vector<WrittenBackBone> written_back;
    ...
    long long bytes() const;
    bool hold_the_write_back(const PoseSet &poses, FrameIndex frame);
    void let_the_write_back_go();
};
```

三条纪律：

- **`bytes()`**：`WorldSlot::bytes()` = 写回那几行（`size * sizeof(WrittenBackBone)`）+ 步进器自己报的快照环。所以
  `held_bytes()` 仍是"账的总和"一行，尺子没多一处。
- **`let_it_go()`：不带**，也**不在丢弃表里**。理由与世界本身同一条（`derived_store.h` 表头那句）：丢它等于让下一读
  回到动画姿态，而要重建它得把整个世界从种子帧再走一遍。世界重建（`the_world_is_built_again`）与
  `reset_the_world` 都会 `let_the_write_back_go()` —— 那是"这一份世界没了"，不是上限丢的。
- **进账**：账的那一行 `world` 同时装了快照环与写回那几行（`kDerivedCellCount` 仍 12，`kDroppableCellCount` 仍 10，
  账的 `version` 仍 7 —— 行没多、名字没改）。

存储的格表（`the_account()` 的 12 行）与这一次运行的账（探针第七次读，逐字）：

```
{"version":7,"budget_bytes":268435456,"held_bytes":17822,
 "held":{"gesture":958,"profile":120,"timeline_end":36,"parsed_graphs":1493,"derived_graphs":1663,
         "controller_graph":5213,"row_model":3414,"frames":0,"product_evidence":0,
         "rig":1418,"state":339,"world":3168},
 "dropped":{"gesture":0,"profile":2,"timeline_end":1,"parsed_graphs":0,"derived_graphs":0,
            "controller_graph":0,"row_model":3,"frames":2,"product_evidence":0,
            "rig":1,"state":0,"world":0},
 "frames_held":0,"evidence_slots":0,"states_computed":11}
```

`world=3168` 是那一份世界的快照环加它写回的一行；`dropped.world` 永远是 0（表里没有它）。

## 三、共享文件逐行理由

这一票只动了 `derived_store.h` 这一份共享文件（`values.h`、`reading_text.h`、`answer.h` 零行）。

| 处 | 改了什么 | 为什么非动 |
| --- | --- | --- |
| `WorldSlot` 之前 8 行 | 新类型 `WrittenBackBone`（model / bone / sample）与三行注释 | 折的输入要有家：一行就是"哪一份模型的哪一根骨、写回的那一行"。它必须是值（`BonePoseSample` 带着 settle 时的位置旋转与 `belongs_to_*`），因为再次折时要按旧树那套刚性增量把它搬到新算出来的姿态上 |
| `WorldSlot` 成员 2 行 | `settled_frame`、`written_back`，以及上面三行注释 | 判据与载荷：没有 `settled_frame`，"这一帧结算过"就答不了；没有行，重算一次就丢 |
| `WorldSlot::bytes()` 2 行 | 加上写回那几行的字节 | 尺子与格子同头（04 票立的规矩），`derived_store.cpp` 的 `settle()` 一个字不用动 |
| `WorldSlot` 的两个方法声明 4 行 + 两行注释 | `hold_the_write_back` / `let_the_write_back_go` | 收（世界写回之后）与丢（世界重建、reset）各一处；`let_it_go()` 那个名字是丢弃表用的"上限可以丢"，这两格不在表里，名字要说得清 |

`derived_store.cpp` +22 行就是这两个方法的实现（收 `physics_driven` 的行；清空），没有别的。

## 四、注释逐处理由

只列"从这一行看不出为什么必须这样"的：

1. `derived_store.h` 的 `WrittenBackBone` 三行：一行装的是什么，以及**为什么它必须是值**（"再次折时按刚性增量搬过去"是这个类型存在的全部理由）。
2. `WorldSlot` 的 `settled_frame` / `written_back` 四行：折按什么认这一帧（"这一帧的姿态被重算时折到这些行上"），以及"世界重建就没了"。
3. `WorldSlot::bytes()`：没有新话（原有那两句仍在）。
4. `world.cpp` `the_write_back_folds_into_the_pose` 四行：三件事各自的名字（放进通道、跑物理之后那一趟、把通道原本那几行放回去），
   最后那句是**这一折与旧树唯一的形状差异**（通道是世界摆锚的输入），不说清就会有人把"放回去"当多余。
5. `the_world_steps_one_frame` 上四行：为什么写回之后才折、为什么判据是 `last_frame_advanced`、以及"没结算过就照动画姿态"。
6. 命中分支那句：为什么重算过才折（重算的是动画姿态，世界还站在这一帧）。
7. `the_world_is_built_again` / `reset_the_world` 各一句：世界没了，它结算过的那一帧也就没了。

没有 TODO、FIXME、欠账注释；字符串字面量全英文；非 `.md` 没有 Markdown；两个新文件没有 CJK。

## 五、器械：第十八台探针

`tests/probes/probe_the_fold.{h,cpp}`（192 行），注册在 `main` 的探针表最后一行（`std::array<Probe, 18>`）。
两份样机各一台宿主；每台都先 `new_project` → `open_session(0, 30)` → `add_model` → `select_row(model:0)` →
`open_motion` → 视口 256×256 → `move_view(pan, dy=-96)` → `move_view(zoom, 7)`（样机只有两个单位高，默认相机是十个
单位高的场景的取景：不摆不推，画面里那条链只有几个像素，读数就是空判）。

**"折之前"是产品自己给的**：文档的 physics 关着 → 世界一格不建、一帧不结算 → `the_pose_at` 算出来的就是动画姿态，
于是 `pick` / `render_frame` 读到的正是折之前那一份。**"折之后"**：同一个文档把 physics 打开，同一个帧走一趟，
世界结算了它 → 读数换成结算后的那一份。两行原文：

```
step=34 reading name=pick ... text={"frame":15,"pixel":{"x":116,"y":180},"viewport":{"width":256,"height":256},"model_index":0,"model_identity":"#1","model_name":"単関節振り子","hit":false,"handle":"","shape":"","bone":-1,"bone_name":"","controller":"","t":null,"depth":0,"pixel_distance":0,"marker_reach":0,"candidates":3,"hits":0,"camera_source":"editor-camera","problem":""}
step=42 reading name=pick ... text={"frame":15,"pixel":{"x":116,"y":180},"viewport":{"width":256,"height":256},"model_index":0,"model_identity":"#1","model_name":"単関節振り子","hit":true,"handle":"marker","shape":"square","bone":3,"bone_name":"先端","controller":"","t":10.1962738,"depth":10.1351662,"pixel_distance":0.964240491,"marker_reach":7.5,"candidates":3,"hits":1,"camera_source":"editor-camera","problem":""}
```

两个画面（`render_frame` 的答案自己报的盘上字节与 sha256）：

```
step=13 ... text=render_frame: path='build/tmp/09a3/chain-hang.png' bytes=196947 sha256=1001887778bf0a65377e8b1df898e776168ff9efacf9042d573f1602fbee6041 width=256 height=256 frame=15 models=1 camera=editor-camera renderer=cpu; ...
step=19 ... text=render_frame: path='build/tmp/09a3/chain-hang.png' bytes=196947 sha256=99e6f38d6104ed629cbddc07a55381e6e76959715cab08fcc44d24380b2386a8 width=256 height=256 frame=15 models=1 camera=editor-camera renderer=cpu; ...
```

（单摆那一对是 `9b24526447f8f767861fe05bf8235806bb09ad3e699e58ca29361f32b7c5f03b` →
`5200d437c1bd481ca70985a8a4d5d8f2a62a10eb1ba028a590d574f32b0133c4`。）

世界的账在两边各读一次（判据的读数，不是探针自己数的）：

```
step=11 ... {"world_builds":5,"snapshot_restores":0,"replayed_frames":0,"hit":false,"substeps":0,"steps":222,"elapsed_ms":0.014}
step=17 ... {"world_builds":6,"snapshot_restores":0,"replayed_frames":0,"hit":false,"substeps":32,"steps":252,"elapsed_ms":2.4105}
```

折之前 `substeps=0`（这一帧没结算过），折之后 `substeps=32`（16 帧 × 2 子步）。

### 5.1 红绿

**绿（本提交）**：

```
step=21 fold when=the-two-chain-pictures same=no
[ ok ] a chain that hangs is not drawn the same before and after the fold: the frame the world settled draws other bytes than the frame it did not
step=46 fold when=the-two-pendulum-pictures same=no
[ ok ] a pendulum is not drawn the same before and after the fold: ...
[ ok ] one pixel of one frame reads two ways: the animation pose leaves it empty, and the pose the world settled puts the tip's marker under it
[ ok ] the pixel is under no marker before the fold and under the tip's marker after it
step=51 fold when=after-a-pose-computed-again pick x=116 y=180 hit=yes bone=3 bone_name=先端 t=10.1962738 depth=10.1351662
[ ok ] a pose computed again for another view key is folded onto the rows the world wrote once more: the same pixel reads the same bone, and not the animation pose's empty answer
probe=fold done steps=54 failures=0
instrument done steps=442 failures=0
```

**红 1：把折关掉**（`the_world_steps_one_frame` 里那一句的判据前加一个假条件，编译、跑、改回、`touch`、重链）：

```
step=21 fold when=the-two-chain-pictures same=yes
[FAIL] a chain that hangs is not drawn the same before and after the fold: ...
step=43 fold when=the-pendulum-after-the-fold pick x=116 y=180 hit=no bone=-1 bone_name= t=null depth=0
step=46 fold when=the-two-pendulum-pictures same=yes
[FAIL] a pendulum is not drawn the same before and after the fold: ...
[FAIL] one pixel of one frame reads two ways: ...
[FAIL] the pixel is under no marker before the fold and under the tip's marker after it
probe=fold done steps=54 failures=4
instrument done steps=442 failures=4
```

**红 2：只把"重算之后的那一折"关掉**（命中分支里那一句，其余不动）：上一条读数变成 `hit=no`（动画姿态那份空答案），
只有它红：

```
step=51 fold when=after-a-pose-computed-again pick x=116 y=180 hit=no bone=-1 bone_name= t=null depth=0
[FAIL] a pose computed again for another view key is folded onto the rows the world wrote once more: ...
probe=fold done steps=54 failures=1
instrument done steps=442 failures=1
```

两次都改回、重建、`failures=0`。

## 六、与票面的几处不同（每处都有据）

1. **`pick` 那一半换了样机，换成 `single-joint-pendulum.pmx` + `single-joint-pendulum.vmd`。** 票面点名 `chain-hang`；
   实测它上面的 `pick` 是空判：这个模型 7 根骨里，指针拿得住的两根是 `全ての親`（根）与 `アンカー`（链挂的那根锚），
   而物理驱动的是 `リンク0..4` 五根，`the_bone_can_be_handled` 把"有刚体的骨"整批排除（`selection.cpp:102`）。
   于是折之前/折之后，这两根的标记一个像素都不动：**把 64×64 那一帧的每一个像素都用 `pick` 读了一遍，折开与折关两次
   逐字相同（120 个格点，差异 0 条）**。单摆的 `先端` 是"没有自己的刚体、挂在被驱动的 `棒` 下面"的骨，它跟着物理走，
   同一个像素的读数才真的分得开（0.96 像素对 41.8 像素，判据的两边都不是边缘）。
   `chain-hang` 仍然按票面留在器械里——它读那一对画面。
2. **画面读数用 256×256 与一次 pan + 一次 zoom。** 两份样机都只有两个单位高（MMD 的默认取景是十个单位高的场景），
   不摆不推的话，画面里那条链只占几个像素，折之前/之后差异落在同一个像素里（实测 64×64 下 `chain-hang` 的两张画面
   sha256 相同）。摆到模型上、推近之后两张画面就分开了（第五节）。两次视图写都是探针自己的写法（`new_project`
   之后的空视图），不借产品任何一条写。
3. **"折之前"的读数是"文档的 physics 关着"那一份**，不是"把代码里的折关掉"那一份。前者是产品给的、可复算的读数
   （票面第 2 条判据本身就是它：没结算过就照动画姿态），后者是第 5.1 节的红证。两者合起来才是"折真的把姿态换掉了"。
4. **重算之后的那一折（旧树的 `republish_the_frame`）也搬了**，票面只写了 `go_to` 那一折。理由不是顺手：新层的
   `the_pose_at` 每算一次就发布一次姿态通道，而"世界站在这一帧、姿态为另一个键又算了一遍"这条路（拖动、数值输入、
   预览切换）在旧树里由 `republish_the_frame` 折回去；不搬，那条路之后 `pick` 读到的就是动画姿态——红 2 就是这条读数
   （`hit=no`）。它比票面多出来的只有"把世界写回的那几行留住"这一格，第二节那一格就是为它留的。
5. **缓存不是新开的一格，是世界那一格里的载荷。** 票面说"若需要缓存，进存储的一格"；这里需要的正是它，而它的家是
   世界自己的答案（写回写了什么），所以并进 `WorldSlot`：一个 `bytes()`、进账的 `world` 那一行、不在丢弃表里
   （理由与世界同一条：丢它等于让下一读回到动画姿态，重建它要把整个世界重走一遍）。

## 七、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；`[OK] build\mmdm.exe`；`world.cpp` / `derived_store.cpp` / `derived_store.h` / `probe_the_fold.cpp` / `the_shadow_tree_runs.cpp` 重新编译后 `warning:` **0 条**（其余日志里只剩既有的 `persistent_key_map.h` 与 vendored nanoem 那几条，改动之前就在） |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all` 零命中） |
| 1 | `clang-format --dry-run --Werror`（本票碰过的五个文件） | exit 0 |
| 2 | 折在哪、判据、缓存格 | 第一节与第二节 |
| 3 | `./build/shadow_tree_runs.exe` | exit 0，`probe=fold done steps=54 failures=0`、`instrument done steps=442 failures=0`；两次红证见第 5.1 节 |
| 4 | 旧树零改动 | `git diff --stat e434aca5 -- src/session src/gui src/cli src/operators src/core src/eval src/physics src/cpu_render src/render src/bake` 零行 |
| 4 | `./build/mmdm.exe --api-json` | 73 条（未变） |
| 4 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`，与基线逐字相同 |
| 5 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0，`dirty=no`、`stale=no`、`exe-sha256=bea4586b…`；结论行写的是 `@46382b5c`（量的是本文件之前那一个提交，树干净），结果文件 `build/test-results/20261112T231111Z-fast-j4.txt` |
| 6 | 本文件 | — |

## 八、下一票接点

- **帧记事本（09a2）**：世界的账今天只有"最后一次读"那一格（`hit` / `substeps`），"这一帧结算过"按
  `last_frame_advanced` 当场读。帧记事本进来后那一格记下每帧的 `physics_advanced`（旧树
  `TimelineFrameState::physics_advanced`），`digest --scope frame` 于是有了第二半；这一票不预先占那一格。
- **`dump_bones`** 读的也是 `results()`，所以它交出的是同一份结算后的骨矩阵；它自己不叫世界
  （不 `the_world_stands_on_the_frame`），要它也保证"这一帧结算过"就是它自己的判据。
- **`the_world_steps_one_frame` 的签名**多了一个 `view`（折要读候选手势，`republish_after_physics` 的老形参）：
  下一处要按帧走世界的地方照这个签名收视图，不再自己拼一份。
