# 07b2 报告：值级编辑的十三条写门

分支 `stageii/07b2-the-value-edit-writes`，基线 `254eb95b`。两个提交：`operators_next: thirteen write doors hand the value back, cell for cell`（六份新源码 + 器械的第十一个探针）与本报告（`.scratch` 的进度表与它）。

## 一、十三条，一副骨架

十三条全部是纯四形参的实现（`Params`、三份 `const` 值），全部 `AnswerWith<EditData>`：写面只有编辑数据一格，所以答案的载荷是 `edit()` 一格，视图与编辑史由落地原样移过去。

新值一律由 `core/edit_data_write.h` 的门交回来，实现里没有一处自己拼 `EditData`：

| 算子 | 借的门 | 旧实现 |
| --- | --- | --- |
| `motion_set_key` | `write_a_bone_key` | `eval/motion_edit.cpp: apply_bone_key_edit` |
| `motion_delete_key` | `write_a_bone_key`（`has_key=false`） | 同上（`EditKind::Delete`） |
| `keypose` | `write_a_bone_key` | `operators/gizmo_actions.cpp: run_keypose_op` |
| `delete_key` | 三条门按行身份分派 | `operators/edit_actions.cpp: delete_key` |
| `set_key_curve` | `write_a_bone_key`（整条记录重写） | `eval/motion_curve_edit.cpp` |
| `motion_set_morph_key` | `write_a_morph_key` | `eval/motion_edit.cpp: apply_morph_key_edit` |
| `motion_restore_record` | `write_a_bone_key` + `write_the_motion`（丢空轨） | `apply_bone_key_restore` |
| `motion_restore_morph_record` | `write_a_morph_key` + `write_the_motion` | `apply_morph_key_restore` |
| `motion_set_camera_key` | `write_a_camera_key` | `operators/camera_edit.cpp` |
| `motion_delete_camera_key` | `write_a_camera_key`（`has_key=false`） | `operators/camera_key_edit.cpp` |
| `set_controller_value` | `write_a_bone_key` / `write_a_controller_key` / `drop_the_controller_track_named` | `eval/motion_edit.cpp: set_controller_value` |
| `set_profile` | `write_the_project` | `AppSession::set_profile` + `reload_with_profile` |
| `switch_physics` | `write_the_project` | `AppSession::switch_physics` |

拒绝时答案交回**进来时那一份值**（`keep_the_document`）：写面是类型说了算，落地跳不过答案写过的格子，所以"拒绝且什么都不改"的唯一写法是原值原样交回。器械第 5–13 步就是这条的读数：五次按名拒绝之后编辑数据身份逐字不动。

## 二、四份文件，一条族

一条 `edit_writes.cpp` 装不下（第一版 1720 行，上限 1500），于是按票面允许的三组拆开，票没拆：

| 文件 | 行 | 装什么 |
| --- | ---: | --- |
| `src/operators_next/edit_writes.h` | 12 | 族的唯一入口 `register_the_edit_writes_family()` |
| `src/operators_next/edit_writes_internal.h` | 125 | 十三扇门与它们共用的算术的声明（四份文件合成一族，不是四族） |
| `src/operators_next/edit_writes.cpp` | 714 | 共用的算术（模型寻址、名字清单、骨键写门、丢空轨、相机的几只帮手、记录读出）、两条 flag-scope 规则、十三条的注册 |
| `src/operators_next/key_writes.cpp` | 358 | 键：`motion_set_key` / `motion_delete_key` / `keypose` / `delete_key` / `set_key_curve` |
| `src/operators_next/record_writes.cpp` | 383 | 运动记录：`motion_set_morph_key` / 两条记录恢复 / 两条相机键 |
| `src/operators_next/value_writes.cpp` | 258 | 值：`set_controller_value` / `set_profile` / `switch_physics` |

骨键那三件事（写、删、钉住）共用一处实现 `the_bone_key_written`：模型自己的骨架（骨名、IK 链）与动作自己的开关只在那里判一次，`motion_set_key`、`motion_delete_key`、`keypose`、`set_controller_value` 的骨型那一支、`delete_key` 的骨行那一支都走它。`set_controller_value` 的"一个骨一个来源"（同名控制器轨跟着走）也在同一处收尾。

## 三、写面与纯度

```cpp
static_assert(writes_of_the_implementation<BoneKeySetWriter> == Writes{true, false, false});      // motion_set_key
static_assert(writes_of_the_implementation<BoneKeyDeleteWriter> == Writes{true, false, false});   // motion_delete_key
static_assert(writes_of_the_implementation<PoseWriter> == Writes{true, false, false});            // keypose
static_assert(writes_of_the_implementation<KeyDeleteWriter> == Writes{true, false, false});       // delete_key
static_assert(writes_of_the_implementation<CurveWriter> == Writes{true, false, false});           // set_key_curve
static_assert(writes_of_the_implementation<MorphKeyWriter> == Writes{true, false, false});        // motion_set_morph_key
static_assert(writes_of_the_implementation<RecordWriter> == Writes{true, false, false});          // motion_restore_record
static_assert(writes_of_the_implementation<MorphRecordWriter> == Writes{true, false, false});     // motion_restore_morph_record
static_assert(writes_of_the_implementation<CameraKeyWriter> == Writes{true, false, false});       // motion_set_camera_key
static_assert(writes_of_the_implementation<CameraDeleteWriter> == Writes{true, false, false});    // motion_delete_camera_key
static_assert(writes_of_the_implementation<ControllerWriter> == Writes{true, false, false});      // set_controller_value
static_assert(writes_of_the_implementation<ProfileWriter> == Writes{true, false, false});         // set_profile
static_assert(writes_of_the_implementation<PhysicsWriter> == Writes{true, false, false});         // switch_physics
```

十三条的纯度各一行 `static_assert(!touches_the_state_of_the_implementation<…>)`（同一批 `using`，共 26 行）。读派生存储不算碰状态：`the_asset_of`（模型文件解析过的骨架）与 `the_resolved_profile` 都在存储里，删掉存储答案一个字节都不变——与 09a1 的老账同一条口径。

器械从注册表读出十三条的写面，各一行：

```
face name=delete_key document=yes view=no history=no
face name=keypose document=yes view=no history=no
face name=motion_delete_camera_key document=yes view=no history=no
face name=motion_delete_key document=yes view=no history=no
face name=motion_restore_morph_record document=yes view=no history=no
face name=motion_restore_record document=yes view=no history=no
face name=motion_set_camera_key document=yes view=no history=no
face name=motion_set_key document=yes view=no history=no
face name=motion_set_morph_key document=yes view=no history=no
face name=set_controller_value document=yes view=no history=no
face name=set_key_curve document=yes view=no history=no
face name=set_profile document=yes view=no history=no
face name=switch_physics document=yes view=no history=no
```

## 四、与旧树的八处不同（各带理由）

1. **`keypose` 钉住的是这段动作自己说出的姿态，不是求值出来的姿态。** 旧入口 `run_keypose_op` 的"这一帧看见的姿态"是求值器的输出（动作采样 + 候选 + IK + append），求值器是 09a/07c 那台机器。这一票的十三扇门不收机器，所以 `keypose` 写的是 `MotionSampler` 在这一帧给出的那一份（平移 + 旋转 + 邻键的曲线 + 无 VMD 原块）：对没有候选、没有 IK 的骨，两者逐字相同；有候选/IK 的那一半随机器一起到 07c。参数表与拒绝文案照旧。
2. **两条记录恢复从史里读那份记录。** 旧树那条通道是 `ReadingContext::restore` / `morph_restore`，01 的死格表点名它"零写点；13 处读全在一个永远走拒绝的算子里"——也就是说旧实现对外**永远**是"没有载荷"。新层凑不到第五个形参，而记录住的最近的地方是史：`history.value_above()` 就是"最后一步之前的那一份值"，它里面那条键就是"被记下来的那条记录"（连 VMD 原块一起）。于是 `motion_restore_record(bone, frame)` 的意思是"把这条键按上一步之前的样子放回去"，而"上一步之前那里没有键"就是旧 `record_present=false` 那一支（删掉它）。器械第 38–45 步量的是这条：删掉骨键、恢复回 `d29bc19f…`；删掉形态键、恢复回 `d29bc19f…`，两次都回到逐字相同的身份。
3. **`delete_key` 只写编辑数据，不再顺手清掉"选中的那个键"。** 旧实现删完键还把 `selection.key` 清空——那是视图的格子，而这一票的写面是 `Writes{true,false,false}`。清选择归 06a 的 `select_key` / 选择那一族。
4. **`set_profile` / `switch_physics` 写的是文档自己的格，不是就地重建求值器。** 旧实现换档 = 一次 `switch_profile` + 世界重建；新层写的是那两格（外加档位解析出来的子步数与它声明的重力），世界归机器（09a1 已把世界放进存储，07c 用它）。落在值上的结果是同一个：同一份档位名、同一格物理、同一格子步数。器械第 28–32 步：`physics` 从 yes 变 no、档位名 `stable` → `stable` 一个字节没动；再 `set_profile stable` 把物理格翻回 on，编辑数据回到 `0db15396…`——与换档之前逐字相同，说明这两条写的是同一对格。
5. **IK 链那条拒绝的文案是本层自己的。** 行为照旧树：一条"这一帧由模型自带 IK 驱动"的骨，写旋转键按名拒绝；只写平移则放行并附一句 `ik_link_translation_only` 的告警。判断本身借旧树的 `ik_bone_driving`（求值层导出的事实），句子则不再引用求值器源码行号与票号——那是一份会过期的副本，而答案是自己说的那一句话。
6. **"会话"这个词从这几句拒绝里退出去。** 旧句 "...the session holds N model(s)"、"the interactive context carries no edit data" 之类说的是已经不存在的那个对象；新句说的是"this scene holds N model(s)"（与 07b1 同一处改动、同一个理由）。
7. **"没有载荷"的三个形参留在参数表里。** `motion_set_morph_key`、`motion_restore_morph_record`、`motion_restore_record`、`motion_set_camera_key` 的 `model` / `motion` / `output` 仍声明着，仍由 `rules_of_the_call` 按名拒绝（"窗口不收这个参数"）——参数表是产品承诺，不因为实现改了就把承诺删掉。
8. **`motion_set_key` 的帧上界与相机键的帧上界照旧是两条。** 骨键/形态键/控制器拒 1000000 以上（旧 `kTheAbsurdFrameBound`），相机键拒 2147483647 以上（旧 `kAbsurdFrame`）。两处常量现在都住在 `edit_writes_internal.h`。

另一处**没有**不同、但值得记下：`set_controller_value` 的骨型分支与 `motion_set_key` 走的是同一处实现，所以"同名控制器轨跟着丢"这件事只在那一处；`delete_key` 的形态分支丢掉空轨（旧 `drop_track_if_empty`），骨分支在记录恢复删到空轨时同样丢掉（旧 `BoneKeyRestore::drop_track_if_empty`）。

## 五、器械：第十一个探针 `probe_the_edit_writes`

自己一台 `SessionHost`：`new_project` → `add_model(assets/fixtures/chain-hang.pmx)`（**只用仓库追踪的资产**；这份 7 根骨、1 个形态、0 条 IK 轨，正好让 IK 那条守卫不被触发而其余每条都跑得到），然后把十三条各调一次、读三个身份。为了让"这一份值写进哪一份模型"与"选中的是哪个键"这两格有内容，探针注册了自己的两个视图写者（`instrument_stand_on_the_first_model`、`instrument_select_a_key`）——与器械此前那两个临时算子同一个形状：写视图的是器械自己，不是被测的族。

拒绝用的是"按名"那几条：一个不存在的骨名、一个不存在的形态名、一个不存在的档位、一帧没有相机键、一帧没有骨键。前两条的拒绝文案自带这个名字清单，于是探针从**拒绝自己的文字里**读出真骨名与真形态名（`the_first_name_listed`），不用把样本的 CJK 名字抄进器械。

```
probe=edit-writes host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
step=5 edit-writes when=refused-motion_set_key refused=yes same=yes
step=7 edit-writes when=refused-motion_set_morph_key refused=yes same=yes
step=9 edit-writes when=refused-set_profile refused=yes same=yes
step=11 edit-writes when=refused-motion_delete_camera_key refused=yes same=yes
step=13 edit-writes when=refused-set_key_curve refused=yes same=yes
step=15 edit-writes when=motion_set_key ok=yes moved=yes view_still=yes history_still=yes edit_before=48511d7811255fb4 edit_after=8591cfbd2bc912b4
step=17 edit-writes when=keypose ok=yes moved=yes view_still=yes history_still=yes edit_before=8591cfbd2bc912b4 edit_after=e3ec15939d4477ae
step=19 edit-writes when=set_key_curve ok=yes moved=yes view_still=yes history_still=yes edit_before=e3ec15939d4477ae edit_after=8c3d650f6e3538ed
step=21 edit-writes when=set_controller_value ok=yes moved=yes view_still=yes history_still=yes edit_before=8c3d650f6e3538ed edit_after=0db1539698251c35
step=23 edit-writes when=motion_set_camera_key ok=yes moved=yes view_still=yes history_still=yes edit_before=0db1539698251c35 edit_after=dced398c0ad287c4
step=25 edit-writes when=motion_delete_camera_key ok=yes moved=yes view_still=yes history_still=yes edit_before=dced398c0ad287c4 edit_after=0db1539698251c35
step=28 edit-writes when=switch_physics ok=yes moved=yes view_still=yes history_still=yes edit_before=0db1539698251c35 edit_after=31d525bca1532b05
step=30 edit-writes when=physics before=yes after=no profile_before=stable profile_after=stable
step=32 edit-writes when=set_profile ok=yes moved=yes view_still=yes history_still=yes edit_before=31d525bca1532b05 edit_after=0db1539698251c35
step=34 edit-writes when=motion_set_morph_key ok=yes moved=yes view_still=yes history_still=yes edit_before=0db1539698251c35 edit_after=d29bc19fd7e62581
step=35 edit-writes when=checkpoint depth=0 cursor=0
step=38 edit-writes when=motion_delete_key ok=yes moved=yes view_still=yes history_still=yes edit_before=d29bc19fd7e62581 edit_after=43597518e67f7ae3
step=40 edit-writes when=motion_restore_record ok=yes moved=yes view_still=yes history_still=yes edit_before=43597518e67f7ae3 edit_after=d29bc19fd7e62581
step=43 edit-writes when=delete_key ok=yes moved=yes view_still=yes history_still=yes edit_before=d29bc19fd7e62581 edit_after=0db1539698251c35
step=45 edit-writes when=motion_restore_morph_record ok=yes moved=yes view_still=yes history_still=yes edit_before=0db1539698251c35 edit_after=d29bc19fd7e62581
probe=edit-writes done steps=45 failures=0
instrument done steps=153 failures=0
```

读法：

- 每一条 `when=<算子>` 行都是它自己的三条读数：`moved=yes`（编辑数据身份变了）、`view_still=yes`、`history_still=yes`。十三条各一行，视图与史一个字节没动。
- 五次按名拒绝各一行 `same=yes`：拒绝之后编辑数据身份与拒绝之前逐字相同。
- 四次**往返**是同一件事的另一半：相机键加完 `dced398c…` 删掉又回到 `0db15396…`；物理 off 再 `set_profile stable` 回到 `0db15396…`；删掉骨键再按记录放回、删掉形态键再按记录放回，两次都回到 `d29bc19f…`。写与它的反面落在同一份值上，说明这几条写的是那一格而不是别的格。
- `switch_physics` 前后读 `state`：`physics before=yes after=no`，而 `profile` 那一格 `stable` → `stable`（02 的裁决：物理是 `bool physics` 那格，档位名永远是真名）。
- 第 35 步那个 `push_checkpoint` 是 08 的算子，不是十三条之一：它让"最后一步之前的那一份值"存在，好让两条记录恢复有东西可读。第 37 步的 `instrument_select_a_key` 是器械自己的视图写者，同理由。

**一处现场**：旧探针 `probe_the_scene` 用 `.dsh/tda/miku.pmx`（被 gitignore，任何新检出里都没有），本工作树里没有它，于是那一台探针在跑之前是 13 条红。我从主检出拷了一份到本工作树的 `.dsh/tda/`（未入库，与 07b1 报告里写的那一步相同），本票的十三步之外因此也是 0 红。**本票自己的探针不碰 `.dsh/`**：它只用 `assets/fixtures/chain-hang.pmx`，随检出就有。

## 六、注释（逐条理由）

规则是"只在看不出为什么必须这样写的地方写"。新增的地方分五组：

1. `edit_writes_internal.h` 两处：族为什么横跨四份文件（否则下一个人会以为这是四族）；`kTheCellsThisCallLeftAlone` 说的是哪两格（一句话解释十三条答案为什么都带它）。
2. `edit_writes.cpp` 五处：骨键规则为什么只写一处（四条路径共用，否则会各自漂走）；IK 那条守卫为什么在写之前判（写下去的键带不动读者看得见的姿态）；插入时"调用者没给的那一半取动作自己的采样"（这是"钉住这一帧"的定义）；物理格关掉时的子步数（旧 `kSubstepsWithoutPhysics`）；写面与纯度那两段 `static_assert` 的读法。
3. 三份组文件各一到四处：每组开头'这一组装什么'的一行（四份文件是同一族的分段，需要一句话把段名说出来），以及 `delete_key` 的三条写者、记录恢复的"记录住在史里"、相机轨那一节。
4. 器械四处：探针为什么从拒绝文案里读名字（不把样本的名字抄进器械）；它为什么自己写两个视图格（写编辑数据的调用不改视图）；`push_checkpoint` 那一步为什么在十三条之外；`switch_physics` 为什么前后读两次 `state`。
5. 没有一处注释引用票号或文档。

## 七、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；新增四份 TU 逐份 touch 后重编，0 error、0 warning。整份日志里那一条 `warning` 是 `core/persistent_key_map.h:91 -Wmissing-declarations`，基线那一次全量构建里就有、这一票没碰那个头文件 |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all`） |
| 2 | 十三条注册 | `registry names=…` 里十三条全在；器械 13 行 `face name=…` 见第三节 |
| 2 | 写面 13 条 + 纯度 13 条 `static_assert` | 第三节；分居三份组文件 |
| 3 | `./build/shadow_tree_runs.exe`（worktree 根） | exit 0，`probe=edit-writes done steps=45 failures=0`，`instrument done steps=153 failures=0`，读数见第五节 |
| 4 | `git diff --numstat 254eb95b -- src/session src/gui src/cli src/operators src/core src/control` | 零行（旧树一行未动） |
| 4 | `./build/mmdm.exe --api-json` | 73 条（`mmdm.api/26`） |
| 4 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`，与基线两条逐字相同（新层不进产品目标，静态库里没有符号被引用，两个 exe 没有重链） |
| 5 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0；本报告之前那一趟是 `dirty=no`、`stale=no`、exe 的 sha256 与第 4 条同一条（报告本身是最后一个提交，它不改任何源码） |
| 6 | 本文件与 `progress.md` | 45 / 28 |

## 八、下一票的接点

- **06a（视图写）**：`delete_key` 不再清 `selection.key`；`play_pause` 的"手势在路中间"那一问读的是视图的三格（候选、手势、播放），`keypose` 现在也只读不写视图。
- **07c（要机器）**：`keypose` 的候选/IK 那一半要 `edit_pose_pass`；`set_controller_value` 的非骨分支现在用 `sample_controller_track`（纯采样），世界那一半（`controller_in_world`）是机器的事。`camera_set_key`（= `motion_set_camera_key` 的会话动作壳）与 `edit_camera` 在 07c 那一张里，本票的相机写门已经是它们要调的那一处。
- **09a1**：`set_profile` / `switch_physics` 只写了两格 + 子步数 + 档位声明的重力；谁把世界搬到新档位上，是 09a1 之后机器那一侧的事。
- **11（前端搬家）**：十三条的参数表与旧树逐条相同（含"窗口不收 `model`/`motion`/`output`"那四条），搬到时候照抄即可；`delete_key` 的"没选中键"那一句指着时间视图的菱形，前端搬家时它是同一条承诺。
