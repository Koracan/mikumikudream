# 06: 编辑读的是物理写回之前那一遍姿态

**What to build:** 视口里"拿鼠标改"的动作（拖拽、抓取及其命中测试），其**手柄落点、枢轴、局部空间的基**统统取**物理写回之前那一遍**姿态（键空间那一层的世界姿态）。于是同一次编辑写出的字节与模式无关，实时那份一个字节都不进产物从约定变成结构。

**Blocked by:** 01, 03

**Status:** done（2026-10-10，分支 rtp/06-edits-read-the-pose）

- [x] 手柄落点、枢轴、局部空间的基、命中测试都取物理写回之前那一遍；**同一处的重复一起搬**（抓取那条路两处都走）。
- [x] 一条判据钉住"这一处只有一处"（或至少钉住两处一致），因为只搬一半不会有任何判据会红。
- [x] 同一次编辑在两种模式下写出的**字节逐位相同**——**属性面板与拖拽各一条**（今天只有前者被覆盖）。
- [x] 物理关的时候、以及那些与物理无关的骨上，行为与改动前**逐位相同**。
- [x] 不给骨头分类：不引入"控制骨"集合、不读模型文件、不逐帧判写回位（一条判据/结构声明钉住这一点）。

## 先读出来的那份账：BonePose 的哪几个字段是哪一遍（不是按名字猜的）

* translate / rotate / local / world 是 Runtime::collect 从 BoneState 抄出来的**当前**那一遍：在
  evaluate_pass(false) 之后是键空间（FK + IK + 付与）的那一份，在 apply_physics_pose() 之后是物理写回
  的那一份（写回的骨，以及它们的子树，world 都换了）。
* anim_translate / anim_rotate 是 VMD 采样值；base_* / append_* / ik_rotate 是同一遍的中间量。
  apply_physics_pose() 与 evaluate_pass(true) 都**不碰**它们 ⇒ 这两类字段在两遍里逐位相同。所以
  key_space_translation() / key_space_rotation()（打键与属性面板读的那两个数）本来就是两遍同一份；
  但把它们也搬到"编辑那一份"上，"编辑侧只读一处"这条规则才只有一条。
* 于是：results() = **写回之后**那一遍（画的人读的），新加的 poses_before_write_back() = **写回之前**
  那一遍（编辑读的）。两遍只差"贴没贴写回"，所以 --profile none（空步进器）那一档里两遍逐位相同 ——
  它同时就是"改动前"的独立参照（改动前编辑读的就是画的那一份）。

## 落在哪儿

* src/eval/skeleton_evaluator.{h,cpp}：Runtime::collect 的调用抽成 **collect_poses(runtimes, results)**
  ——"收集那一半只有一处实现"（票 04 刚立的纪律）现在连两遍一起管住：同一个函数填 results_ 与
  before_write_back_，逐骨**一条判据都没有**（两遍收的是同一批骨、同一批字段）。evaluate() 在
  evaluate_pass(false) 之后、publish_pose() 之前收一份 before_write_back_；republish_after_physics()
  在同一时刻也收一份（常驻那一拍之后手柄不会落在上一拍的姿态上）。访问器 poses_before_write_back()。
* src/gui/gizmo_session.cpp：新增匿名命名空间的 **edit_pose_pass(session)** —— 编辑读的那一份姿态的
  **唯一**入口（函数体只有一行：session.evaluator().poses_before_write_back()）。**五个**编辑侧的读点
  都走它：
  · begin_drag：枢轴 / 局部空间的基 / 起手变换（一次拖拽的**那一处**）；
  · hit_test：枢轴 / 局部空间的基 / 命中测试（**同一处的重复** —— 抓取那条路这两处都走）；
  · run_keypose_op / pose_fields / edit_pose_component：打键与属性面板读的那几个键空间数（同一层）。
  剩下的 timeline().evaluator().results() **恰好三处**，都在"描述你看见的那份"的函数里：
  project_bone_pixel（骨投影到哪一像素）、pose_fingerprint_at（姿态指纹）、press（按像素找骨 = 拾取）。
* tests/test_116_edits_read_the_pose_before_physics.py（占位文件填上，号与名没改）：20 条，7 台窗口进程。
* tests/run_all_collect.py：只加 test_116 那一行冷启预算（**7**）。

## 实测读数（真资产 miku.pmx + lamb-long.vmd，视口 1280x800，帧 6，机器 Windows-11-10.0.29683-SP0 / AMD64 / 14 cpus）

每一台臂都先跑同一串 op：setkey:センター:6:0.5,1.5,2.5:0,0,0.0871557,0.9961947（让两种预览的世界**真的
分开**：导出那条路重建、实时那条路接着走）、pick:1,1（读"画的那一份"：拾取候选里每根骨的世界位置）、
然后 select:<骨> + hit:translate:640,300。读数 = 报告里 handle_hit.pivot（手柄的枢轴）。

| 骨 | --profile none（参照） | stable/export | stable/real-time | 画的那一份（export / real-time） |
|---|---|---|---|---|
| #2 センター | [0.5, 9.5, 2.5] | **同左** | **同左** | 同左 / 同左 |
| #19 頭 | [-1.04846931, 18.5537014, 1.55673289] | **同左** | **同左** | 同左 / 同左 |
| #128 右髪４ | [0.213011146, 15.2878189, 1.36040211] | **同左** | **同左** | [1.28991258, 20.4736938, -4.52925777] / [-0.205860496, 15.6161919, -0.53000772] |
| #138 左髪４ | [-1.25680435, 15.1962395, 1.47107124] | **同左** | **同左** | [-3.33061647, 17.0025787, 3.55953169] / [-3.27034044, 15.0936012, 2.5859108] |
| #153 腰パーツ親 | [-0.177430809, 13.1698523, 1.71328425] | **同左** | **同左** | 同左 / 同左 |

* 五种骨、三台臂的枢轴**逐位相同**（15 个三元组全等），而且与 --profile none 那一份相同。
* #2 / #19 / #153 是**与物理无关的骨**（读数判出来的：画的那一份在 none 与两种预览下逐位相同）—— 它们
  的枢轴照样落在画的那一份上、逐位相同：物理关的时候、以及与物理无关的骨上，行为与改动前一样。
* 同一个场景在**基线二进制**上量的（改动前）：#128 的枢轴 export = [1.28991258, 20.4736938, -4.52925777]、
  real-time = [-0.205860496, 15.6161919, -0.53000772] —— 两边不同、也都不是 none 那一份。
* 同一个场景在几何那条路上还比了落点像素（handle_hit.pivot_screen）：三台臂逐位相同。

同一个抓取手势（select:128 + grab:translate:local:axis:0:647,230:707,270，像素取自报告自己交出来的落点）：

| 读数 | export | real-time |
|---|---|---|
| 命中那根手柄 | translate_z | translate_z |
| 局部空间那三个轴 | [-0.866429865, 0.482511818, -0.128380701] / [0.485175252, 0.752891541, -0.444701463] / [-0.117916927, -0.447589636, -0.886430562] | **逐位相同** |
| amount | 2.20965958 | 2.20965958 |
| 编辑数据摘要 after_sha256 | 80d4bd22631a3fbc... | 80d4bd22631a3fbc... |
| 产物 sha256 | c48662326e6289c5... | c48662326e6289c5... |
| 装配指纹（**画的那一批字节**） | fb9788d2b6acb8cd... | 4197a24950bf8dc1...（**不同**） |

* 改动前那一跑（基线二进制，像素用那一跑自己的落点）：export 命中 translate_x、产物 fd9e0a195d2dc698...；
  real-time 命中 translate_x、产物 a4d7bfd4979b3069...；而 --profile none 那一跑命中 translate_z、产物
  c48662326e6289c5...。改动后两台 --profile stable 的读数与 none 那一跑**逐位相同**（含产物 sha256）。
* 属性面板那条（脚本入口 edit_pose("py", 1.0)，帧 6，骨 #128）：两台臂的产物 sha256 =
  ed216c96c296d11169b3663460cb0f39...、product_bytes = 1718259、edit_digest = e6644ea2af999157...
  **逐位相同**；而装配指纹 92fe360e6629f3d8... / b16ad3ec709e31ea... **不同**（两个世界确实不同）。

## 反证在哪里红的（判据自己带的那几条）

* 手柄那五条：把任一台臂的枢轴换成"画的那一份"（= 改动前的读数）⇒ 红，点名 bone #128 ... the pivot of
  the export preview = ... while the pivot of the real-time preview = ...（并点名差在第几个分量上）。
* "物理关 ⇒ 落在画的那一份上"：把枢轴挪 1.0 ⇒ 红，点名 the handle / the drawn pose。
* 抓取手势：把一台臂的 pivot / amount 换成另一份 ⇒ 红并点名 pivot / amount / 是哪一份预览；两条臂画出来的
  字节一样 ⇒ 红并点名 did not diverge（控制组那条：没有它，"字节一样"可能只是"什么都没发生"）。
* 真搬一半（把 begin_drag 那一处的 edit_pose_pass(timeline()) 换回 timeline().evaluator().results()、重建）：
  test_116 = 4 条红 —— 结构那条**点名 begin_drag**（"gizmo_session.cpp's begin_drag reads the
  drawn pass ..."），行为那条点名 amount = -2.05576... vs 2.20965958（两边的枢轴不同 ⇒
  抓到的量与轴都不一样）。把源码换回来、重建 ⇒ 20 条全绿。
* 结构那条（"这一处只有一处" + "不给骨头分类"）：
  · 把 begin_drag 或 hit_test 里的 edit_pose_pass(timeline()) 换回 timeline().evaluator().results()
    （**只搬一半**）⇒ 红并点名那个函数；
  · 在别处（run_hit_op）再读一次编辑那一份 ⇒ 红并点名 run_hit_op；
  · 在 begin_drag 里再插一次画的那一份 ⇒ 红并点名 begin_drag + the drawn pass；
  · 给 Runtime::collect 的逐骨循环塞一条逐骨判据（if (state[i].has_physics_world) continue;）⇒ 红并点名
    has_physics_world（"逐骨判写回位"这件事没有地方可写）。

## 边界（如实记下，给下一条车道）

* press 的**拾取**读的仍然是**画的那一份**（results()）。它是"点你看见的那根骨"，是**选择**、不是编辑的
  几何输入；把它也搬过去要另加一遍蒙皮（拾取的包围盒来自 skinned_positions：那份读数是
  SkeletonEvaluator::skin 现算的）。后果也量在读数里：两个世界不同的时候，同一个 drag: 像素在两边可以拾到
  **不同的骨**（实测 export 拾 #153 腰パーツ親、real-time 拾 #128 右髪４），所以 drag: 那条 op 在这种场景
  下的"同一次编辑"不成立 —— 本票那两条字节判据因此用**点名了骨**的 grab:（手势一模一样、骨一模一样，
  差的只有预览这一格）。这一条要改的话是下一张票的事（它会动到拾取的读数）。
* 装配 / 渲染那条路一个字没动：results() / viewport_scene / 视口指纹 / 帧指纹读的还是写回之后那一遍
  （上面那两条"装配指纹不同"就是它的读数）。

## 验收线（逐条跑过，都是这一棵树上的读数）

| 命令 | 结果 |
|---|---|
| mise run build | rc=0 |
| python tests/test_116_edits_read_the_pose_before_physics.py | 20 passed / 0 failed |
| python tests/test_113_the_viewport_entries_take_the_preview.py | 12 passed / 0 failed |
| python tests/test_19_ik_grab_key_space.py | 9 passed / 0 failed |
| python tests/test_18_keyframing_loop.py | 22 passed / 0 failed |
| python tests/test_33_write_back.py | 22 passed / 0 failed |
| python tests/test_38_append_translation_key_space.py | 4 passed / 0 failed |
| python tests/test_04_eval.py | 47 passed / 0 failed（**要 mise 的环境**：直接 python 跑那 5 条 saba 对照会因为没有 MMDM_PYTHON_ROOT 而红；mise exec -- python tests/test_04_eval.py 是 OK）|
| mise run test --pattern（六个模块：test_16 / test_19 / test_40 / test_88 / test_113 / test_116） | passed 140, failed 0, errored 0, skipped 0, unknown 0 |

冷启那一笔（worker 里真的数出来的）：test_116 = **7** = 3（几何那三条：两次 --profile stable 的两种预览 +
一次 --profile none）+ 2（同一个抓取手势的两种预览）+ 2（属性面板那条编辑的两种预览）。几何那三台臂由
两个判据类共用同一批读数（手势那一条要用的像素就是它交出来的落点）—— 所以没有第八台。

## §10 独立复核（tech lead，合并进 main 之后）

* **源码复核**：`SkeletonEvaluator` 新收一遍 `before_write_back_`（`evaluate()` 在 `evaluate_pass(false)` 之后、
  `publish_pose()` **之前**收；`republish_after_physics()` 同一时刻也收 —— 常驻推进之后手柄不会落在上一拍的姿态上），
  两遍都走**同一个** `collect_poses`（逐骨一条判据都没有 ⇒ "给骨头分类"这件事没有地方可写）；
  `gizmo_session.cpp` 里 `edit_pose_pass(timeline())` 是编辑侧读姿态的**唯一**入口，五个读点走它
  （`begin_drag` / `hit_test` / `run_keypose_op` / `pose_fields` / `edit_pose_component`），
  剩下的 `results()` 恰好三处（`project_bone_pixel` / `pose_fingerprint_at` / `press`）——
  都是"描述你看见的那份"。装配那条路（`viewport_scene` / 视口指纹 / 帧指纹）一个字没动。
* **我自己跑过的**（车道工作树里）：`test_116` = **20 OK**；读数我自己看了一遍：同一批采样骨
  （#2 / #19 / #128 / #138 / #153）在 `--profile none` / `stable+export` / `stable+real-time` 三台臂上
  **枢轴逐位相同**（都是写回之前那一份），而同一批骨"画的那一份"在 export 与 real-time 上确实不同
  （#128：draw`[1.28991258, 20.4736938, -4.52925777]` vs `[-0.205860496, 15.6161919, -0.53000772]`）——
  两个世界真的分开了，而编辑那一侧读的是同一份。点名了骨的抓取手势：`amount / 三轴 / edit_after_sha256 /
  product_sha256` 两台逐位相同，而 `assembly_fingerprint` 不同；属性面板那条同样
  （`edit_digest / product_bytes / product_sha256` 相同、装配指纹不同）。
* **合并进 main 之后**：`1fb963a`（快档整跑见票 05 那一轮，本票的模块与既有的手柄族一起在那里跑）。
* **一条判断，如实记下来（不挡合并，但请下一个决定的人知道）**：票面第三条要求"属性面板与**拖拽**各一条"，
  而这里交出的是"**同一批几何读数 + 点名了骨的抓取手势**"两条（外加一条属性面板）。
  原因（票面 §边界 已写、我复核过）：`press` 的**拾取**读的还是"画的那一份"—— 两个世界不同时，
  同一个 `drag:` 像素在两边会拾到**不同的骨**（实测 export 拾 #153 / real-time 拾 #128），
  所以"同一次拖拽"在那种场景下不成立。把拾取也搬过去要另加一遍蒙皮（拾取的包围盒来自 `skinned_positions`），
  而且会让"点选"跟着模式走（今天它服从"点你看见的那根骨"）。我的判断：票面那四项是**手柄**的几何输入
  （落点 / 枢轴 / 基 / 手柄命中），拾取是"选哪一根骨"，不在那四项里；拖拽与抓取共用 `begin_drag`
  （复核过调用点），所以那条强臂确实走在拖拽同一条路上。**若要把拾取也搬过去，那是一条新活儿**
  （动拾取的读数与多一遍蒙皮），不在本票射程内 —— 已登记在这里，等用户定。

