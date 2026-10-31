# 18: 一拍不再重建那些本该留住的东西

**What to build:** 动作与模型身份没变时不再重建求值运行态与采样器指纹；蒙皮不再为每个顶点现造一个容器；姿态真的没变的一拍不重蒙皮、不重传。

**Blocked by:** 16

**Status:** resolved

- [x] 同一帧连推若干拍：运行态重建次数不再按拍增长（读数可判）
- [x] 换帧：运行态按需重建一次，不是每拍一次
- [x] 蒙皮的每拍分配次数不随顶点数增长（读数可判）
- [x] 姿态逐位没变的一拍：重蒙皮次数与上传字节数都是 0
- [x] 画面逐像素相同：拖动、播放、切帧三种情形下与改前一致
- [x] 满帧样本上 `one_beat_occupancy` 的求值相位与装配相位占用下降（只记，不判）

## 今天的样子

求值每帧全骨重算、无脏标记（`src/eval/skeleton_evaluator.cpp:710-771`）：每模型新建运行态（`:735-740` → `:194-279`，含每骨上溯查环与 `stable_sort`）、采样遍历全部轨道、全骨 local+world+付与+IK、`collect_poses` 每骨 11 个字段、`publish_pose` 全骨；蒙皮每帧造一份"每顶点一个 vector"的容器（`src/eval/skinning.cpp:62-79`）；装配每拍把整条顶点流重写并整条重传。

## Comments

### 做了什么

- 求值运行态留在原处：`Resident` 自己握着每份模型的 `Runtime`，`keep_the_state()` 只在"这几份模型 + 这几份动作"
  变了时才重建（每骨上溯查环、`deform_layer` 的 `stable_sort`、IK 链全在这一步里），一拍只把每根骨的状态清成
  一格空状态再填这一帧。`initial_translate`（相对父骨的那个位移）从 `BoneState` 搬到 `Runtime` 上：它随骨表来，
  不随一帧来；清成空状态是为了物理写回留下的 `has_physics_world` 与那几个矩阵绝不带进下一拍。
- 采样器的绑定不再每拍采一遍名字：`SamplerCache` 的身份换成一份容器身份（模型地址 + 骨表／形态表／三条轨道表
  的地址与条数），比对是十次指针与条数。键自己的值不在身份里 —— 采样每拍都从这些容器里按键读，容器里改一个键
  不需要重新绑定（`locate_span_in` 按表地址与条数自检，容器换了它会退回扫描）。
- 蒙皮不再为每个顶点现造一个容器：形态的顶点偏移按顶点聚成一条扁平的 CSR 流（先数、再前缀和、再填），
  每个顶点那一段的先后就是形态声明的先后，于是加法顺序与逐顶点容器时逐位相同。容器归调用方
  （`SkinScratch`，每份模型一格，`grow_to` 只在容量不够时分配），第二拍起一个也不新建。绑定的世界矩阵只由
  rest 位置决定，跟着 `bind_origins_` 一起留（`bind_worlds_`），不再每拍现算一遍。
- 姿态逐位没变的那一拍不重蒙、不重传：求值在发布姿态的那一个循环里顺手判"这一份与上一份逐位相同吗"
  （`memcmp`，`BonePose` 有一条编译期断言保证它没有填充），发布号 `pose_serial` 只在真的变了时往前走。
  装配的姿态身份（`viewport_pose_identity`）与批身份的 `sequence` 域都读这一个号：姿态没变 = 同一批 =
  渲染核走"顶点流命中、一个字节也不传"那一条。两处读的是同一个事实，不再有第二条账。
- `TimelineSession::content_sequence_` 删掉：它记的是"驻留字节动过没有"，而这件事现在是求值发布出去的那一份
  姿态的号，读它的本来只有上面那两处身份；留着它就是同一个事实的第二个来源（它的三处手势落点、三处世界
  落点、与"编辑数据可能变了"那一处一并删掉）。
- 换一份会话时 `ViewportAssembly::forget_the_batch()`：交出去的实例与姿态身份作废（上一份会话的那一批不
  属于新会话），顶点流池与资产几何留着 —— 它们按资产说话，不按会话（一开始我连资产几何一起扔了，
  `test_175` 的"换一份动作还是同一份资产几何"当场红，那一格就是这条界线）。
- 读数：求值器新增 `runtime_builds()` / `sampler_builds()` / `pose_serial()` / `skinned_vertices()` /
  `skin_containers()`，与既有的 `fk_passes()` / `write_backs()` / `after_physics_passes()` 住在一起；
  它们由器械自报，不进任何一档的产品面。

### 判据在哪

- `tests/test_265_the_beat_stops_rebuilding_what_it_could_keep.py`（11 条），读数来自器械
  `tests/test_265_the_beat_keeps_its_state.cpp`（`beat_keeps_its_state_test.exe`，在 `src/session/CMakeLists.txt` 里声明）。
  行形 `KEEP` 已进 `docs/agents/instrument-self-report.md` 与 `tests/instrument_self_report.py`（唯一读者）。
- 器械让同一份会话走三趟"这一拍"：同一帧连推三拍（实时预览，物理每拍真的往前走）、换三帧（导出预览）、
  一条候选姿态落在一根骨上（拖动喂给求值的那一格）；四份样机各跑一遍：`single-leg-ik`（刚体为 0，世界每拍
  往前走而姿态逐位不动）、`single-joint-pendulum`（物理真的在推骨，对照臂）、`arms-without-ik`（4 顶点）、
  `content-rich`（24 顶点）；画面那一组另跑一份 `deform-after-physics`（它的三帧逐帧不同）。
- 五格判据与那几条读数一一对应：运行态与采样器建了几次（一、二）、蒙了几次与批身份换过几次（三）、
  蒙到几个顶点与为它们新建了几个容器（四）、顶点流的摘要（五）。每一条都带一条"把那一格改坏就得红"的反证。

### 正控（这一跑读到的）

`mise run test --no-build --pattern 'test_265_*' -j 3` → `passed 11, failed 0, errored 0, skipped 0, unknown 0`。模块自己印的四行：

```text
[t265] A: after 3 frame(s) runtime_builds=1 sampler_builds=1 fk=4; after 3 beat(s) runtime_builds=1 fk=1 write_backs=4
[t265] C: 'single-leg-ik' skins per beat [0, 0, 0] (streams 1); 'single-joint-pendulum' skins per beat [1, 1, 1] (streams 4)
[t265] D: 'arms-without-ik' opened containers=3 for 4 vertex/vertices, dragged containers=0; 'content-rich' opened containers=3 for 24 vertex/vertices, dragged containers=0
[t265] E: [('beats/beat-3', '2fc47e70…'), ('drag/dragged', '2464ceea…'), ('drag/dropped', '94fe72f5…'), ('walk/frame-3', '533c5b15…')]
```

- 一 / 二（运行态与采样器只建一次）：换三帧之后 `runtime_builds=1`，而 `fk=4`（四帧真的各算了一遍）；同帧连推三拍
  之后 `runtime_builds=1`、`fk=1`（整趟求值一次也没重跑）、`write_backs=4`（三拍真的走了）。四份样机、十一个测点
  逐格都是这一份形状。
- 三（姿态没变的一拍）：`single-leg-ik`（刚体为 0）三拍 `skin_count=[0,0,0]`、`streams=1`、`pose_serial=1`；
  对照臂 `single-joint-pendulum`（物理真的在推骨）`[1,1,1]`、`streams=4`。
- 四（不按顶点数建容器）：两份差 6 倍的样机第二拍起 `skin_containers=0`（4 顶点与 24 顶点一样），而
  `skinned_vertices` 就是 4 与 24；第一拍各是 3（那三条容器第一次长到那么大）。
- 五（画面）：四条摘要与改前逐字节相同（见下）。

### 先红（五处，各改一处、重编、跑本模块，跑完改回去）

| 改的那一处 | 红在哪一行（原文） |
| --- | --- |
| `keep_the_state` 的"留着"一条（`if (false && …)`，等于改前的每趟都建） | `single-leg-ik: at 'drag/dragged' the per-model evaluation state was built 2 time(s), expected 1: a trip on the same model and the same motion keeps it` |
| `MotionIdentity::holds` 恒 false（绑定认不出自己的动作） | `deform-after-physics: at 'walk/frame-2' the sampler was bound to a motion 3 time(s), expected 1: the motion and the model did not change`（同一跑里还有 `the same-frame beat N ran the whole evaluation's FK pass`） |
| 姿态身份改成每次装配一个号（等于改前"每拍身份都动"） | `the beat 1 of 'single-leg-ik' skinned 1 time(s), expected 0: that model has no rigid body on a bone, so the beat leaves every pose value bit for bit where it was` / `the beat 1 of 'single-leg-ik' wrote 24 vertex/vertices of the skinned stream, expected 0` |
| 蒙皮恢复"每顶点一个容器"并把它们记进 `skin_containers` | `arms-without-ik: the point 'drag/dragged' built 4 container(s) for 4 vertex/vertices, expected 0`、`content-rich: … built 24 container(s) for 24 vertex/vertices, expected 0` |
| 蒙皮的两个权重和倒过来加（画面真的变了） | `content-rich at 'drag/dragged': the vertex stream is 2d63a063…, and it was 2464ceea… (the picture moved)`（四条摘要逐条点名） |

模块里另有六条"把那一格读数改坏就得红"的反证（`doctor`），与上面那五处同一批格子：每一格都答得出"改坏它，判决红在哪"。

### 画面与改前一致（切帧 / 播放 / 拖动三条路）

判据里钉的是四条顶点流摘要，而我拿**改前那一版产品**（`git archive 41e5cc08` 到 `build/baseline/`，用同一台
机器、同一份样机、同一条 preview/profile/frame 的独立编译产物）把同样三趟跑了一遍，逐条比：

```text
== single-leg-ik SAME (11 lines)
== single-joint-pendulum SAME (11 lines)
== arms-without-ik SAME (11 lines)
== material-facts SAME (8 lines)
== deform-after-physics SAME (11 lines)
== content-rich SAME (11 lines)
```

六份样机 × 三趟（11 / 11 / 11 / 8 / 11 / 11 个测点）的 `batch` 摘要逐条相等 —— 播放的每一拍、换的每一帧、
拖动那一份候选姿态与松手之后的那一批，一个字节也没动。

### 满帧样本（只记不判）

`mise run bench --no-build -- --label t265-beat-keeps`：13 条待测项 13 measured、0 void、0 invalid，本次自己的标定
= 27.0 ms（同一台机器，同时还有别的活）。`one_beat_occupancy` 两臂（本次跑，ms/拍，pass 1 / pass 2）：

| 相位 | light 15038 键 | dense 1481552 键 | 票 16 那次（light / dense） |
| --- | --- | --- | --- |
| real_time_world_advance | 0.789 / 0.742 | 0.832 / 0.679 | 0.645 / 0.705 |
| viewport_assembly | 2.157 / 2.191 | 2.317 / 2.024 | 2.180 / 2.230 |
| viewport_beat_hand_over | 0.034 / 0.033 | 0.039 / 0.034 | 0.138 / 0.054 |
| viewport_beat_upload_and_draw | 0.534 / 0.550 | 0.610 / 0.569 | 0.512 / 0.521 |
| 一拍（四格之和） | 3.514 / 3.516 | 3.799 / 3.459 | 3.475 / 3.509 |

这一跑**量不出下降**：装配那一格 2.157 vs 票 16 的 2.180，差值比同臂两遍之间的抖动还小，而两次跑不是同一跑
（标定 27.0 vs 19.1..30.0，机器上同时有别的活），绝对读数只记不判。这一份样机上本票拿走的是**计数**而不是毫秒：
同一条器械在同一条满帧样本（`../../tda/miku.pmx`，25164 顶点，`bench-one-beat` 生成的那份 light.vmd）上读到
`skinned_vertices=25164` 而 `skin_containers=0`（改前是每顶点一个容器，25164 个），换三帧 `runtime_builds=1`
（改前每帧建一次，4 次），三拍 `runtime_builds=1`，`drag/dropped` 的摘要等于 `drag/opened` 的。
上传账那三笔这一跑仍是 `uploaded_vertex_bytes=805248`、`skin_count=1`、`created_vertex_buffers=0`：满帧样本上
物理每一拍真的在推骨，姿态每一拍都在变，所以它照旧整条重传 —— 那一格要的是"姿态真的没变"，不是"没有编辑"。

### 判不了什么

- 上传字节数那一格要真窗口的 RHI：本模块判的是它的上游那一格（批身份没换 = 渲染核走"顶点流命中、一个字节也
  不传"），字节本身由 `test_178` 在同一台真窗口上判同一条规则（`uploaded_vertex_bytes == 0`）。
- 采样器指纹的比较本身没有一格读数：这一条判的是"绑定没有重建"，不判那次比较原来花了多少。
- 一拍的墙钟：时长只进 bench。
- `drag` 那一趟喂的是候选姿态（求值读的那一格），不是真实窗口里的指针拖动；指针那一路由 `test_192` 判。
- 满帧样本的绝对毫秒：这一跑不空，只记不判。

### 越界与跨票

- 改了一条既有判据：`test_192` 的"每拍 skin_count 是 1"现在要求"至多 1"。回车那一拍从 1 变成 0 —— 它写下的键
  复现的就是屏幕上看过的那一份姿态（同模块里另一条判的正是这件事），所以那一批顶点字节已经在设备上。老判据
  钉的是改前的浪费（`skin_count=[1,1,1,1]`），按"判据为产品让路"改成 `[1,1,1,0]` 并补了两条配对事实：
  前三个点各 1（计数器活着）、回车 0（画面已经画过）。这一处是本票唯一被我改掉的既有判据。
- 批身份那一串的形状没变（8 个域、同一个顺序、同一个 `sequence:` 域），但 `sequence` 的值现在是"第几份**不同的**
  姿态"（改前是"内容动过几次"，每拍都涨）。读它的模块（`test_15` / `test_59` / `test_62` / `test_106` / `test_107` /
  `test_110` / `test_175` / `test_177` / `test_178` / `test_192`）都跑过：形状没变，值只在姿态真的变了时才动。
- 一次编辑之后那一批身份仍会动（`edit:` 在身份里），所以编辑之后的第一批照旧整条重传；本票判的是"拍"。
- 17 号票（时间视图的格子）没碰；`test_176` 的那三个计数没被本票改动（同帧续走仍是 FK 0 次、写回 1 次）。
- 新器械 `beat_keeps_its_state_test.exe` 进了 `src/session/CMakeLists.txt`、`tests/run_all_graph.py` 的八块与
  `tests/test_85_link_determinism_flag.py` 的链接边表（它链 `mmdm_session`，所以跟着 `same_frame_beat_test` 走）。


### 全量档收尾抓到的付与回归：现象 / 根因 / 修法 / 红转绿

**现象**（调度者在主检出 `9d5534fd` 上跑 `--tier full`：2166 例 2161 绿 5 红，其中两条是付与求值）：

```text
test_45_append_source_written_back.ReplayFidelityTest.test_the_product_replays_into_the_same_world_matrices:
  append-physics-host: max world-matrix deviation 3.000e+00 at (0, 'mode1_move') over 217 samples (tol 1.5e-05)
test_c3_append_translate.EvalAppendTranslateTest.test_matches_the_real_mmd_truth_all_four_bones:
  the largest world position difference against the real MMD v9.32 is 1.000e+00 (at (0, '移動付与子1')), above 1.0e-05
```

在我这棵树上复现同形：`mise run test --no-build --pattern 'test_45_*|test_c3_*' -j 3` →
`passed 3, failed 2`，两条理由逐字相同（3.000e+00 / 1.000e+00）。

**根因**：我把 `BoneState::initial_translate`（这根骨相对它父骨的那个位移）搬到了 `Runtime::initial_translate`
（它随骨表来，不随一帧来），却漏了它的第二个读者：`apply_append()` 把**父骨**的那一格交给
`AppendSourcePose::initial_translate`，改成 Runtime 之后那一处读的是骨状态里已经不再被写的字段 = 恒 0。
于是 `append_translate_from()` 里的 `parent.anim_translate + (parent.base_translate - parent.initial_translate)`
少减了一个 rest 位移，付与子骨每一拍都多吃进父骨相对祖父骨的偏移 —— 最大正好是 3.0 单位（世界矩阵）与
1.0 单位（世界位置）。候选姿态、切帧、播放三条路都走同一个 `apply_append`，所以两条判据一起红。

**修法**：`source.initial_translate = initial_translate[pi];`，并把 `BoneState::initial_translate` 这个字段整个删掉 ——
同一个事实只留一处，第二个读者不可能再读到一格恒 0 的副本。（`Vec3 initial_translate` 在 `AppendSourcePose`
里仍然是那一份输入，住 `src/eval/append_source.h`。）

**为什么我的判据没抓到**：`test_265` 的四份样机里没有一根"付与骨的平位移进画面"的骨 —— `single-leg-ik` /
`single-joint-pendulum` / `arms-without-ik` / `content-rich` 都不是付与模型，而画面钉的那四格也没落在付与模型上。
这是覆盖的缺口，不是"判据没错"：补的是把 `append-translate`（`test_c3` 用的那一份）的画面钉进同一张表 ——
`walk/frame-1`、`walk/frame-2`、`walk/frame-3`、`drag/dragged` 四格，钉的仍是**改前那一版产品**的字节
（`build/baseline/` 的探针跑出来的），与现在这一版逐字节相同。

**红转绿原始输出**（三份）：

```text
# 一、修之前（两条既有判据）
[FAIL] test_45_append_source_written_back…test_the_product_replays_into_the_same_world_matrices:
       2.9999997599999997 not less than 1.501672459e-05 : append-physics-host: max world-matrix deviation
       3.000e+00 at (0, 'mode1_move') over 217 samples (tol 1.5e-05)
[FAIL] test_c3_append_translate…test_matches_the_real_mmd_truth_all_four_bones:
       1.0 not less than 1e-05 : the largest world position difference against the real MMD v9.32 is
       1.000e+00 (at (0, '移動付与子1')), above 1.0e-05
[RESULT] passed 3, failed 2

# 二、修之后（同一条命令）
[RESULT] passed 5, failed 0

# 三、把那个 bug 注回去（source.initial_translate 恒零），补上的那四格必须红（修之后是绿的）
append-translate at 'walk/frame-1': the vertex stream is eb19a769…, and it was 3109e241… (the picture moved)
append-translate at 'walk/frame-2': the vertex stream is a166634e…, and it was 1edbc4ba… (the picture moved)
append-translate at 'walk/frame-3': the vertex stream is 646cd53a…, and it was 079d79e2… (the picture moved)
append-translate at 'drag/dragged': the vertex stream is 1d1a3212…, and it was 1071a9bf… (the picture moved)
Ran 11 tests … FAILED (failures=1)
```

**修之后跑过的**：`test_45`＋`test_c3`＋`test_265`＋`test_176`＋`test_175`＋`test_177`＋`test_178`＋`test_192`＋
`test_62`（`-j 3`，58 passed / 0 failed）、付与与求值那一族 `test_04_*`＋`test_25_*`＋`test_30_*`＋`test_45_*`＋`test_c3*`
（43 passed / 4 skipped / 0 failed）。提交 `e24c3b0c`。

### 跑过的相邻模块

`test_265`（11）、`test_176`＋`test_175`＋`test_126`＋`test_107`＋`test_110`＋`test_106`（42）、
`test_177`＋`test_178`＋`test_192`＋`test_62`（32）、`test_59`＋`test_15`＋`test_14`＋`test_110`（57 passed / 7 skipped）、
跑机器那一族 `test_85_*`＋`test_run_all_*`＋`test_readings_*`（197）。全绿。

- 帧缓存在实时预览下失效（`src/session/timeline.cpp:782,824-831`）是 ADR 0019 的选择，本票不动它。
