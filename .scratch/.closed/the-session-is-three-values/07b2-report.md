# 07b2 报告：值级编辑的十三条写门

分支 `stageii/07b2-the-value-edit-writes`，基线 `254eb95b`，随后并 `main`（`9e08b97a`：06a 的十条视图写、09a1 的世界与站帧）。提交：`operators_next: thirteen write doors hand the value back, cell for cell`、`scratch: the value-edit writes are thirteen doors…`、`merge main: …`、以及并 main 之后这一轮的收尾（第七、九节）。

## 一、十三条，一副骨架

十三条里有十二条是纯四形参的实现（`Params`、三份 `const` 值），返回 `AnswerWith<EditData>`；`delete_key` 返回 `AnswerWith<EditData, View>`（见第四节第 3 条）。新值一律由 `core/edit_data_write.h` 的门交回来，实现里没有一处自己拼 `EditData`：

| 算子 | 借的门 | 旧实现 |
| --- | --- | --- |
| `motion_set_key` | `write_a_bone_key` | `eval/motion_edit.cpp: apply_bone_key_edit` |
| `motion_delete_key` | `write_a_bone_key`（`has_key=false`） | 同上（`EditKind::Delete`） |
| `keypose` | `write_a_bone_key` | `operators/gizmo_actions.cpp: run_keypose_op`、`AppSession::keypose` |
| `delete_key` | 三条门按行身份分派 + `write_the_selection`（清选择） | `operators/edit_actions.cpp: delete_key` |
| `set_key_curve` | `write_a_bone_key`（整条记录重写） | `eval/motion_curve_edit.cpp` |
| `motion_set_morph_key` | `write_a_morph_key` | `eval/motion_edit.cpp: apply_morph_key_edit` |
| `motion_restore_record` | `write_a_bone_key` + `write_the_motion`（丢空轨） | `apply_bone_key_restore` |
| `motion_restore_morph_record` | `write_a_morph_key` + `write_the_motion` | `apply_morph_key_restore` |
| `motion_set_camera_key` | `write_a_camera_key` | `operators/camera_edit.cpp` |
| `motion_delete_camera_key` | `write_a_camera_key`（`has_key=false`） | `operators/camera_key_edit.cpp` |
| `set_controller_value` | `write_a_bone_key` / `write_a_controller_key` / `drop_the_controller_track_named` | `eval/motion_edit.cpp: set_controller_value` |
| `set_profile` | `write_the_project` | `AppSession::set_profile` + `reload_with_profile` |
| `switch_physics` | `write_the_project` | `AppSession::switch_physics` |

拒绝时答案交回**进来时那几份值**：写面是类型说了算，落地跳不过答案写过的格子，所以"拒绝且什么都不改"的唯一写法是原值原样交回。十二条用 `keep_the_document`，`delete_key` 用同一处新增的 `keep_both`（EditData + View）。器械第 5–17、46 步就是这条的读数：六次按名拒绝之后编辑数据身份逐字不动。

## 二、四份文件，一条族

一条 `edit_writes.cpp` 装不下（第一版 1720 行，上限 1500），于是按票面允许的三组拆开，票没拆：

| 文件 | 行 | 装什么 |
| --- | ---: | --- |
| `src/operators_next/edit_writes.h` | 12 | 族的唯一入口 `register_the_edit_writes_family()` |
| `src/operators_next/edit_writes_internal.h` | 128 | 十三扇门与它们共用的算术的声明 |
| `src/operators_next/edit_writes.cpp` | 710 | 共用的算术（模型寻址、名字清单、骨键写门、丢空轨、相机的几只帮手、记录读出）、两条 flag-scope 规则、十三条的注册 |
| `src/operators_next/key_writes.cpp` | 378 | 键：`motion_set_key` / `motion_delete_key` / `keypose` / `delete_key` / `set_key_curve` |
| `src/operators_next/record_writes.cpp` | 382 | 运动记录：`motion_set_morph_key` / 两条记录恢复 / 两条相机键 |
| `src/operators_next/value_writes.cpp` | 260 | 值：`set_controller_value` / `set_profile` / `switch_physics` |

骨键那三件事（写、删、钉住）共用一处实现 `the_bone_key_written`：模型自己的骨架（骨名、IK 链）与动作自己的开关只在那里判一次；`motion_set_key`、`motion_delete_key`、`keypose`、`set_controller_value` 的骨型那一支、`delete_key` 的骨行那一支都走它。

## 三、写面与纯度

十二条的写面是 `Writes{true, false, false}`，`delete_key` 的写面是 `Writes{true, true, false}`——每一行都是 `static_assert(writes_of_the_implementation<…> == Writes{…})`，写面由返回类型算出；纯度各一行 `static_assert(!touches_the_state_of_the_implementation<…>)`（共 26 行，分居三份组文件）。两条断言都写在实现旁边，所以"声明与真实"没有第二个地方可以写错。

读派生存储不算碰状态：`the_asset_of`（模型文件解析过的骨架）与 `the_resolved_profile` 都在存储里，删掉存储答案一个字节都不变。

器械从注册表读出十三条的写面，各一行：

```
face name=delete_key document=yes view=yes history=no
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

1. **`keypose` 钉住的是这段动作自己说出的姿态，不是求值出来的姿态。** 旧入口的"这一帧看见的姿态"是求值器的输出（动作采样 + 候选 + IK + append），求值器是 07c 那台机器。这一票的十三扇门不收机器，所以 `keypose` 写的是 `MotionSampler` 在这一帧给出的那一份（平移 + 旋转 + 邻键的曲线 + 无 VMD 原块）。参数表与拒绝文案照旧。**读数不空**：第 25 步在 frame 10 = (1,2,3) 与 frame 12 = (4,5,6) 之间钉 frame 11，答案报的数是 `(2.5, 3.5, 4.5)`——两个邻键都不是这个数，它只可能来自采样。**这一票没覆盖的**：候选姿态与 IK 驱动的姿态；那两样随 `edit_pose_pass` 一起到 07c。
2. **两条记录恢复从史里读那份记录。** 调查结论见 4.1。
3. **`delete_key` 仍然清选择，但写面现在说出真话。** 旧实现删完键把 `selection.key` 清空（`operators/edit_actions.cpp:328-330`），而旧声明表给这一条记的是 `kWritesTheDocument`——**旧表把它记成只写文档，那是谎**。这一轮的做法不是把行为削到与旧表一致，而是让写面与行为一致：`delete_key` 的返回类型是 `AnswerWith<EditData, View>`，写面 `Writes{true, true, false}`；清选择走视图的写门（`session::write_the_selection` + `session::the_selection_cleared`，与 `select_model` 同一处知识），实现里没有一处自己拼 `View`。器械第 49 步读三样：`moved=yes view_moved=yes history_still=yes`，外加 `selected_key=held->empty`。
4. **`set_profile` / `switch_physics` 写的是文档自己的格，不是就地重建求值器。** 旧实现换档 = 一次 `switch_profile` + 世界重建；新层写的是那两格（外加档位解析出来的子步数与它声明的重力），世界归机器。落在值上的结果是同一个：同一份档位名、同一格物理、同一格子步数。器械第 32–36 步：`physics` 从 yes 变 no、档位名 `stable` → `stable` 一个字节没动；再 `set_profile stable` 把物理格翻回 on，编辑数据回到 `4cf37012729275e6…`。
5. **IK 链那条拒绝的文案是本层自己的。** 行为照旧树：一条"这一帧由模型自带 IK 驱动"的骨，写旋转键按名拒绝；只写平移则放行并附一句 `ik_link_translation_only` 的告警。判断本身借旧树的 `ik_bone_driving`（求值层导出的事实），句子不再引用求值器源码行号与票号。
6. **"会话"这个词从这几句拒绝里退出去。** 旧句 "...the session holds N model(s)"、"the interactive context carries no edit data" 说的是已经不存在的那个对象；新句说 "this scene holds N model(s)"（与 07b1 同一处改动、同一个理由）。
7. **"没有被载荷"的三个形参留在参数表里。** `motion_set_morph_key`、`motion_restore_morph_record`、`motion_restore_record`、`motion_set_camera_key` 的 `model` / `motion` / `output` 仍声明着，仍由 `rules_of_the_call` 按名拒绝（"窗口不收这个参数"）——参数表是产品承诺。
8. **`motion_set_key` 的帧上界与相机键的帧上界照旧是两条。** 骨键/形态键/控制器拒 1000000 以上（旧 `kTheAbsurdFrameBound`），相机键拒 2147483647 以上（旧 `kAbsurdFrame`）。

### 4.1 两条记录恢复：旧树到底有没有写者（补证）

- **骨的那条（`motion_restore_record`）：零写者，是一个死动词。** 载荷格是 `ReadingContext::restore`（`src/core/__TO_REMOVE_operator_call.h:54`），全仓没有一处给它赋值；唯一的读者是 `src/operators/motion_edit_operator.cpp:187`——`if (ctx.read.restore == nullptr) return fail("… carries no restore payload …")`。`git grep -n 'BoneKeyRestore' -- src/` 除声明、类型、`apply_bone_key_restore` 与那个读者之外没有赋值点。
- **形态的那条（`motion_restore_morph_record`）：一个写者，而且只有这一个。** `src/operators/edit_actions.cpp:151`：`ctx.read.morph_restore = &restore;`，写在 `apply_morph_restore_request` 里，它唯一的调用者是 `edit_actions.cpp:309`——旧 `delete_key` 的形态分支（`record_present = false`、`drop_track_if_empty = true`）。所以按名字调用（脚本、控制端口、命令行）在旧树里两者都只会撞上"没有载荷"，但形态那条在产品里有一个内部用法：删一条形态键。
- **为什么新写法是对的。** 一份记录的家只能是它自己被写进去的那份值。旧的形态载荷是调用方在栈上造出来、顺手塞进借条的临时件——它不是记录的一部分，而是"这次的记录是什么"的第二个来源；而 `delete_key` 用它，等于让"删一条键"绕过写门、由另一条路把记录塞进算子。`history.value_above()` 就是"最后一步之前的那一份值"：里面那条键就是被记下来的那条记录（连 VMD 原块一起），`record_present` 就是"那份值里有没有这条键"。于是新树里 `delete_key` 的形态分支直接用写门删（记录不必经过任何人），两条恢复变成按名字真能用的动词。
- **能成与不能成两面都读过了。** 能成：第 44 步把删掉的骨键按记录放回，回到 `0936ca550fdf4342…`；第 51 步把 `delete_key` 删掉的形态键按记录放回，也回到 `0936ca550fdf4342…`。不能成（按名拒绝，且拒绝之后值不动）：第 15、17 步——此时史里还没有一格，"没有可退回的那一格"，两条各一行 `refused=yes same=yes`；第 46 步——frame 40 既不在当前值里也不在记录里，"这条键没有，记录里也没有"，`refused=yes same=yes`。三条拒绝的文案分别点名缺的是哪一样。
- **这一条写进了规格**：`spec.md` 的「产品在这一轮变了什么」一节，与 `delete_key` 的写面、`keypose` 的采样、`set_profile` 的两格并列。
- **代价，说清楚**：这是产品行为的变化（从"按名字调用永远拒绝"变成"能成"）。若更愿意保住旧的可观测行为，把这两条的实现换成一句恒拒绝即可（两条函数体），但那样它们就是登记着的死动词，而票面要求这十三条都在。

## 五、器械：第十一个探针 `probe_the_edit_writes`

自己一台 `SessionHost`：`new_project` → `add_model(assets/fixtures/chain-hang.pmx)`（**只用仓库追踪的资产**），然后把十三条各调一次、读三份值。"这一份值写进哪一份模型"用器械自己的一个视图写者（`instrument_stand_on_the_first_model`）——模型的号只有在 `add_model` 落地之后才知道；"选中的是哪个键"用**产品的 `select_key`**（06a 的那条算子）。

拒绝用的是"按名"那几条：一个不存在的骨名、一个不存在的形态名、一个不存在的档位、一帧没有相机键、一帧没有骨键，再加两条记录恢复的两面（史里还没有一格；那一格与当前值都没有这条键）。前两条的拒绝文案自带名字清单，于是探针从**拒绝自己的文字里**读出真骨名与真形态名（`the_first_name_listed`），不用把样本的 CJK 名字抄进器械。

```
probe=edit-writes host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
face name=delete_key document=yes view=yes history=no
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
step=5 edit-writes when=refused-motion_set_key refused=yes same=yes
step=7 edit-writes when=refused-motion_set_morph_key refused=yes same=yes
step=9 edit-writes when=refused-set_profile refused=yes same=yes
step=11 edit-writes when=refused-motion_delete_camera_key refused=yes same=yes
step=13 edit-writes when=refused-set_key_curve refused=yes same=yes
step=15 edit-writes when=refused-motion_restore_record refused=yes same=yes
step=17 edit-writes when=refused-motion_restore_morph_record refused=yes same=yes
step=19 edit-writes when=motion_set_key ok=yes moved=yes view_still=yes history_still=yes edit_before=48511d7811255fb4 edit_after=8591cfbd2bc912b4
step=21 edit-writes when=set_key_curve ok=yes moved=yes view_still=yes history_still=yes edit_before=8591cfbd2bc912b4 edit_after=2327791c68a2d6a1
step=23 edit-writes when=set_controller_value ok=yes moved=yes view_still=yes history_still=yes edit_before=2327791c68a2d6a1 edit_after=c9e63c512133b214
step=25 edit-writes when=keypose ok=yes moved=yes view_still=yes history_still=yes edit_before=c9e63c512133b214 edit_after=4cf37012729275e6
step=27 edit-writes when=motion_set_camera_key ok=yes moved=yes view_still=yes history_still=yes edit_before=4cf37012729275e6 edit_after=20f237b387d92700
step=29 edit-writes when=motion_delete_camera_key ok=yes moved=yes view_still=yes history_still=yes edit_before=20f237b387d92700 edit_after=4cf37012729275e6
step=32 edit-writes when=switch_physics ok=yes moved=yes view_still=yes history_still=yes edit_before=4cf37012729275e6 edit_after=65e8a2bd7cd9012c
step=34 edit-writes when=physics before=yes after=no profile_before=stable profile_after=stable
step=36 edit-writes when=set_profile ok=yes moved=yes view_still=yes history_still=yes edit_before=65e8a2bd7cd9012c edit_after=4cf37012729275e6
step=38 edit-writes when=motion_set_morph_key ok=yes moved=yes view_still=yes history_still=yes edit_before=4cf37012729275e6 edit_after=0936ca550fdf4342
step=39 edit-writes when=checkpoint depth=0 cursor=0
step=42 edit-writes when=motion_delete_key ok=yes moved=yes view_still=yes history_still=yes edit_before=0936ca550fdf4342 edit_after=580a28d9d24b52bb
step=44 edit-writes when=motion_restore_record ok=yes moved=yes view_still=yes history_still=yes edit_before=580a28d9d24b52bb edit_after=0936ca550fdf4342
step=46 edit-writes when=refused-motion_restore_record refused=yes same=yes
step=49 edit-writes when=delete_key ok=yes moved=yes view_moved=yes history_still=yes selected_key=held->empty edit_before=0936ca550fdf4342 edit_after=4cf37012729275e6
step=51 edit-writes when=motion_restore_morph_record ok=yes moved=yes view_still=yes history_still=yes edit_before=4cf37012729275e6 edit_after=0936ca550fdf4342
probe=edit-writes done steps=51 failures=0
instrument done steps=230 failures=0
```

读法：

- 每一条 `when=<算子>` 行都是它自己的那几格：十二条 `moved=yes view_still=yes history_still=yes`，`delete_key` 是 `moved=yes view_moved=yes history_still=yes selected_key=held->empty`。
- 六次按名拒绝各一行 `same=yes`：拒绝之后编辑数据身份与拒绝之前逐字相同（`delete_key` 的拒绝也交回两份值，所以它的"不变"包含视图）。
- 四次**往返**：相机键加完 `20f237b3…` 删掉又回到 `4cf37012729275e6…`；物理 off 再 `set_profile stable` 回到 `4cf37012729275e6…`；删掉骨键再按记录放回、删掉形态键再按记录放回，两次都回到 `0936ca550fdf4342…`。
- `switch_physics` 前后读 `state`：`physics before=yes after=no`，而 `profile` 那一格 `stable` → `stable`（02 的裁决：物理是 `bool physics` 那格，档位名永远是真名）。
- 第 25 步的 `keypose` 答案是这一族的自证：`translation (2.5, 3.5, 4.5)`——夹在 frame 10 的 (1,2,3) 与 frame 12 的 (4,5,6) 之间。
- 第 39 步那个 `push_checkpoint` 是 08 的算子，不是十三条之一：它让"最后一步之前的那一份值"存在，好让两条记录恢复有东西可读。

## 六、注释（逐条理由）

规则是"只在看不出为什么必须这样写的地方写"。新增的地方分五组：

1. `edit_writes_internal.h` 两处：族为什么横跨四份文件；`kTheCellsThisCallLeftAlone` 说的是哪两格。
2. `edit_writes.cpp` 五处：骨键规则为什么只写一处；IK 那条守卫为什么在写之前判；插入时"调用者没给的那一半取动作自己的采样"；物理格关掉时的子步数；两段 `static_assert` 的读法。
3. 三份组文件：每组开头"这一组装什么"一行；`delete_key` 为什么是本族唯一写两份值的门（否则下一个人会把它改回只写文档）；`delete_key` 里那一格视图写门与 `select_model` 同源（否则会有人就地拼一个 `View`）；记录恢复的"记录住在史里"；相机轨那一节；写面断言里 `Writes{true, true, false}` 那一条为什么要单独说一句。
4. 器械：探针为什么从拒绝文案里读名字；它为什么自己写一个视图格、而选键用产品的 `select_key`；`keypose` 那一步为什么排在两个邻键之后；`push_checkpoint` 为什么在十三条之外；`delete_key` 为什么读三样而不是两样。
5. 没有一处注释引用票号或文档。

## 七、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；新增四份 TU 逐份 touch 后重编，0 error、0 warning。整份日志里那两条 `warning` 是 Qt 的 CMake 私有模块提示与 `core/persistent_key_map.h:91 -Wmissing-declarations`（都基线就有，这一票没碰那个头文件） |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all`） |
| 2 | 十三条注册 | 器械 13 行 `face name=…`，见第三、五节 |
| 2 | 写面 12 条 `Writes{true,false,false}` + 1 条 `Writes{true,true,false}` + 纯度 13 条 `static_assert` | 第三节；分居三份组文件 |
| 3 | `./build/shadow_tree_runs.exe`（**本工作树根**，且树上没有 `.dsh/`） | exit 0，`probe=edit-writes done steps=51 failures=0`，`instrument done steps=230 failures=0` |
| 4 | `git diff --numstat 254eb95b -- src/session src/gui src/cli src/operators src/core src/control` | 零行（旧树一行未动）；`git diff --name-only main -- src/ | grep -v operators_next` 也为空（本票不碰产品源码） |
| 4 | `./build/mmdm.exe --api-json` | 73 条 |
| 4 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`：与基线逐字相同 |
| 5 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0 |
| 6 | 本文件与 `progress.md` | 59 / 14 |

## 八、下一票的接点

- **07c（要机器）**：`keypose` 的候选/IK 那一半要 `edit_pose_pass`；`set_controller_value` 的非骨分支现在用 `sample_controller_track`（纯采样），世界那一半（`controller_in_world`）是机器的事。`camera_set_key` / `edit_camera` 在 07c 那一张里。
- **09a1 / 世界**：`set_profile` / `switch_physics` 只写了那两格 + 子步数 + 档位声明的重力；把世界搬到新档位上归机器那一侧。
- **10 / 11（前端搬家）**：十三条的参数表与旧树逐条相同（含"窗口不收 `model`/`motion`/`output`"那四条）。`delete_key` 的写面现在是"编辑数据 + 视图"，接口表会照实报两格。

## 九、合并 main 之后改了什么

1. **冲突怎么解。** `tests/the_shadow_tree_runs.cpp` 两边都在同一处追加，git 把两段探针的循环体当成公共上下文切成了五段。解法是取 `main` 的那一份，再把本票的探针整段插回去（`probe_the_view_writes` 之后、`}` 之前），只调自己的下标与总数：`std::array<Probe, 12>`、`probe_the_edit_writes(probes[11])`、`register_the_edit_writes_family()` 排在 `register_the_scene_family()` 之后。别人的探针内容与 `main` 相同。
2. **`.dsh/tda/miku.pmx` 那份现场件删掉了。** 本工作树现在没有 `.dsh/`；器械从本工作树根跑 `steps=230 failures=0`——这才是"器械只依赖被追踪的文件"的证据。本票的探针只用 `assets/fixtures/chain-hang.pmx`。
3. **发现并修掉的一处基线缺陷（09a1 的 `probe_the_world`）。** 06a 的 `f3bb0a3e` 只把 `probe_the_scene` 换成了被追踪的两个 fixture（`main` 第 895、903 行），而 09a1 的 `probe_the_world` 仍读 `.dsh/tda/miku.pmx`（`main` 第 1095 行）。删掉那份拷贝之后它在**任何干净检出**里都红，红的样子是：

   ```
   step=5 reading name=add_model ... refusal="adding model '.dsh/tda/miku.pmx' failed: cannot measure '.dsh/tda/miku.pmx': The system cannot find the path specified. (the scene is untouched: ...)"
   [FAIL] the session this probe moves holds the one model it added
   instrument done steps=224 failures=1
   ```

   把它那一行换成 `assets/fixtures/chain-hang.pmx`（同一份带物理的样本：6 刚体、5 关节）之后：

   ```
   step=14 world when=after-the-first-move world_builds=1 steps=242 substeps=22 hit=no
   probe=world done steps=40 failures=0
   instrument done steps=230 failures=0
   ```

   世界的七格读数与 miku 那一版逐字相同（步数是按帧与子步算的，与刚体数无关）。这是本票之外的一行，理由只有一条：**器械必须能在任何干净检出里 0 红**，这一条压过"别动别人的探针"；要回退就是那一行（`the_character_file["path"]`）。
4. **探针省掉一个自带算子。** 06a 之后 `select_key` 是真算子，于是 `instrument_select_a_key` 删掉，探针直接用产品自己的 `select_key(row, frame)`；器械只剩一个自带视图写者（`instrument_stand_on_the_first_model`）。
5. **`keypose` 那一步挪了位置。** 排到 `set_key_curve` 与 `set_controller_value` 之后：frame 10 = (1,2,3)、frame 12 = (4,5,6) 都在轨上了，于是 frame 11 钉出来的是 `(2.5, 3.5, 4.5)`。
6. **`delete_key` 改回"也清选择"，并把写面写进类型。** 返回类型 `AnswerWith<EditData, View>`、写面 `Writes{true,true,false}`；清选择走 `session::write_the_selection` + `session::the_selection_cleared`。为此在答案层加了一处 `keep_both`（见第 7 条），器械多一条两格读数与 `selected_key=held->empty`。
7. **共享文件的两处改动及其理由**（"非动不可"的逐行交代）：`src/operators_next/answer.h` 加 5 行（两行注释、一个空行、声明的两行）、`src/operators_next/answer.cpp` 加 9 行（`keep_both` 的实现）。理由：`delete_key` 是第一个写两份值的门，而"拒绝把进来的几份值原样交回"这件事已经有一个家（`keep_the_document`）——第二个写在组文件里就是两处来源；`keep_both` 与它并列，五行的形状逐字对应。
8. **探针补了两面。** 两条记录恢复的拒绝路：史里还没有一格（第 15、17 步）、那一格与当前值都没有这条键（第 46 步），三条都 `refused=yes same=yes`。
9. **规格补了一节。** `spec.md` 的「产品在这一轮变了什么」：`delete_key` 的两格写面、两条记录恢复从"永远拒绝"到"按名字可用"（骨那条从死动词、形态那条从内部旁路）、`keypose` 的采样、`set_profile` / `switch_physics` 的两格。
10. **进度表重算。** 73 条里已搬 **59**、还剩 **14**（07c 9 条、06b 2 条、07a 的另一半 2 条、`status` 1 条），测量命令见 `progress.md`。
