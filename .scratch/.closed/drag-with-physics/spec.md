# 带物理的拖动

拖动一根骨（属性面板的数值输入同样算）时，实时预览的物理世界要真的看见这次拖动：锚跟着走、骨骼带着惯性回应，
而不是像今天这样只在画面上被刚性搬过去。这条特性只在实时预览成立；导出预览、烘焙、物理探针一位不动。

产品那一半 +107/−1 / 11 个文件，判据那一半在 `test_265` 的两条臂上。本文是这条特性的口径、决定与判据。

## 口径

- **钟不变**：拖动帧不推世界，节拍照推（0019）。一拍一帧物理量、落后丢掉不补，这些都不动。
- **通道在"世界要被摆一遍"的那一刻前进**：换帧时的 `publish_pose`，以及同一帧上候选姿态动过之后的**那一拍**
  在摆锚之前的一次。其余时刻通道停在上一拍世界读过的那一份上。
- **世界按通道摆锚**：一拍推子步之前，跟随骨刚体按通道此刻的姿态摆一遍；目标与刚体手里那份逐位相同就一次也不摆。
- **候选姿态会在世界状态里留下痕迹**：松手之后惯性还在，世界不会恢复成没拖过的样子。这是特性，不是污染——
  候选姿态仍然不是编辑数据（不进撤销栈、不进工程、导出里看不见）。

## 已定的决定

1. **发布点是两处、规则只有一条**：`belongs_to_*` 只在"世界被摆过"的那一刻前进。拍以外任何一次发布都会让
   拍之间那几条拖动帧的刚性增量被吃掉（只剩最后一条），或者让松手那一格停在拖动的位置。
2. **松手之后的那一拍退回作者那一份**，不是松手那一帧。松手那一帧画面仍按 0040 的刚性增量显示（与今天逐位相同）。
3. **不重建世界、不限速、不擦除**：一次 +6.85 的拖动按 H1 的 `velocity_bounded` 是越界的（锚本身 205 单位/秒，
   物理骨 146）。那条界判的是烘焙/导出，不判交互输入；拖动是用户输入，限速只会让手感变怪。判据钉的是
   "有限 + 每拍位移不涨 + 四拍内收回静置"。
4. **门用逐位相等**：姿态没动的拍一个字节都不写、一次都不摆。这条门的代价是将来通道上若有"抖动"，它会退化成
   每拍都摆（2–13 μs，无害）。
5. **导出预览、烘焙、`physics_probe`、`physics_fast_path_probe` 都不经过这两个入口**：它们在 0019 的口径下
   该保持逐位可复现。

## 不做的事

- 非骨控制器（`goal.controller`）的拖动没有样机、没有读数：通道按 `results_` 写，所以它那条路上姿态也进通道，
  但"控制器把世界推起来"这件事没有判据。留缺口，不硬造样机。
- 播放中（每拍换帧）拖动：换帧那条路的发布在 IK 那一半之前，所以非骨控制器在播放中会差一拍。骨拖动不受影响。
- 帧缓存命中 + 拖动没有专门读数（`test_265`/`test_345` 覆盖到，但没有为它立见证）。

## 改动清单（11 个文件，+107/−1）

| 文件 | 改什么 |
| --- | --- |
| `src/core/physics_stepper.h` | 新入口 `place_the_anchors(const Scene &)`，默认空实现 |
| `src/physics/physics_stepper_impl.h`、`bullet_physics_stepper_internal.h` | Bullet 那一份的 override 与声明 |
| `src/physics/bullet_physics_stepper.cpp` | 转发（世界没建、pending rebuild 时不动） |
| `src/physics/bullet_physics_stepper_preroll.cpp` | 只摆 `kinematic_bindings`：目标 = `channel_bone_world * offset`，逐位相同不写 |
| `src/eval/skeleton_evaluator.h`/`.cpp` | 新公开入口 `publish_the_pose_the_world_reads(Scene &)`：刚体写回的行只换 `belongs_to_*`（取 `the_fk_pose_of_this_pass`），其余行换成这一趟显示的姿态（`results_`，含 IK 那一半解完的），逐位相同不写 |
| `src/session/timeline.h` | 一格 `the_channel_is_behind_the_picture_` |
| `src/session/timeline_gesture.cpp` | `republish_the_frame` 里候选变过（含被丢掉）就置起那一格，不发布 |
| `src/session/timeline_world.cpp` | `continue_the_world_one_beat`：置起则先发布、清掉，再摆锚、再推子步；`reset_physics` 与 `seek_world` 的整份求值之后清掉 |
| `src/session/timeline_frame_cache.cpp` | 帧缓存命中把通道整份放回来之后清掉那一格 |

产品里不留测试注入（`grep "TEST INJECTION" src/` 为空）。

## 判据（`test_265` 的两条臂 + 五格）

`KEEP` 行尾部五格，每个测点都打：`drag_root_channel_x`（拖动落的那根骨在通道里的世界 x）、`watch_channel_x`
（最深 mode-1 骨在通道里的世界 x）、`watch_picture_x`（它在画面里的世界 x）、`watch_is_the_picture`（通道位置与
画面位置逐位相同；只比位置，旋转要过 `quat_normalize`，比它会把归一化的舍入当成假红）、`watch_from_root`
（它到拖动骨的距离）。

- 臂 `dragworld`（单摆样机，一显示帧一拍：候选 → 拖动帧 → 这一拍，三拍之后松手再推一拍）：六个测点钉死
  （通道 0/0.5/1/1.5/**1.5**/0；物理骨通道 0.263307571/0.706318021/1.20067263/1.62745595/1.62745595/1.56233788；
  画面==通道 1/1/1/1/**0**/1；到拖动骨距离 0.71306324/0.368633538/0.291863978/0.210790753/0.210790753/1.59195793）。
  `dropped` 的 1.5 与 0 是"通道只在拍上前进"这一条的见证，`released` 的 0/1 是"松手之后的那一拍退回作者那一份"。
- 臂 `midframe`（单摆样机，同一帧上连喂三条拖动帧，中间不推拍）：被看的骨画面 x 的增量逐条等于喂的量，
  通道三条一动不动。
- 五条结构性判决各自点名它拦的是什么：候选真的落进通道；物理骨的通道至少跟着走一半；每一拍画面 == 通道；
  松手之后的那一拍通道退回起点；拍与拍之间画面跟着候选走而通道不动。
- 五个医生（把读数改坏 → 判决必须红）：`dropped` 那格改回 0、`after-2/3` 改回 `after-1`、`watch_is_the_picture`
  改成 1 等。
- 反证（已真跑，改产品跑完还原）：注释掉 `place_the_anchors` → `dragworld/beat-3` 的 `watch_channel_x`
  `1.62745595 → -0.120299086`；关掉拍前那次发布 → `drag_root_channel_x` 六格全 0、`watch_is_the_picture` 在
  beat-1..3 是 0。两条都要在实施时重跑一遍。

## 已钉的字节一位没动

`single-joint-pendulum beats/beat-3 = 2d53cbb1…`、`drag/dragged = a1aa8c23…`、`drag/dropped = b7e2ab37…`、
`deform-after-physics walk/frame-3 = 04504a19…`、`append-translate walk/frame-1..3` 与 `drag/dragged`。
直觉：没有候选姿态的拍旗帜永远不置位，导出预览根本不推世界，所以这些路上一个字节都不该变；变了一位就是
"发布点又跑到拍以外去了"。

## 落地与验收顺序

1. 物理层两个入口（`place_the_anchors`、`publish_the_pose_the_world_reads`）＋会话那三处接线。
2. `mise run test --tier fast -j 14`：无候选的那些钉住字节必须一位不变（先跑这一步再改判据）。
3. 加五格与两条臂，钉 `dragworld`/`midframe`；跑五个医生；重跑两条反证。
4. `mise run test --tier self-test`；`scripts/lint/source_hygiene.py --all`；`clang-format --dry-run -Werror`。
5. 文档：决定落在 `docs/adr/0041-a-drag-pushes-the-world.md`；
   0040 增补"写回属于'世界被摆过的那份姿态'"，0024 增补"拖动留下的是世界状态，不是编辑数据"；
   `docs/glossary/physics-time.md` 的**手势覆盖**与**节拍**、`docs/glossary/scene-editing.md` 的**姿态通道**各加一句。

## 数字

- miku + 一份真动作，每拍 +0.5 拖 `全ての親`：通道根骨 0.5/1/1.5/2/2.5（改前恒 0）；物理骨到根
  15.512→15.658→15.794→15.524→15.385→15.317（改前 15.512→15.524，冻着）。
- 一次 +6.85 然后四拍：全部有限，每拍最大位移 4.88/3.68/4.14/3.79（不涨），驱动骨离根最大
  24.90→21.79→19.46→17.97→17.85（收回静置值 17.938）。
- 成本：`place_the_anchors` 2.1–13 μs/拍（含逐位门，稳态 2–5），写通道 0.4–2.5 μs（真写 206 行时）；
  一拍整段 0.4–1.3 ms（这台机器同一份二进制的抖动 ±40%，所以这些数只当量级）。
- 快档：2478 例 / 2472 绿 / 0 红 / 6 跳过；`physics_fast_path_probe` 三条臂 `equal=yes`。

## 剩余风险

- `belongs_to` 有两个写者（换帧的 `publish_pose`、拍前的这一入口）。它们现在说的是同一条规则（"世界被摆过的
  那份姿态"），合并成一个调用点会多搬一次；合并若要动手，得先把刚性增量的锚换成"本趟 FK 姿态"。
- 通道在拍与拍之间比画面落后一帧。产品里只有物理读通道；将来若有别人在拍之间读它，要记得这一条。
- 逐位门与将来的"抖动"（见口径 4）。
- 两份模型的相互作用（同拍里两份都被拖）没有量；只量了"未被拖那一份逐位不动"。
