# 05: 切模式与重置物理

**What to build:** 两条把人从"奇怪的状态"里救出来的路：**切到导出预览**（同步重建 + 从起始帧连续跑到你站的那一帧，含预滚，当下给一句具名的话）、**切回实时**（接着那份世界继续走，不重新播种）、以及一个**重置物理**（在当前帧重新播种：丢弃历史、不动动作、不动帧号）。

**Blocked by:** 01, 02, 04

**Status:** done（2026-10-10，分支 rtp/05-switching-and-resetting）。**收尾补丁**（预滚只属于导出那一份 +
  重置落在游标那一帧）在分支 **rtp/05b-preroll-and-frame**（基线 = 合并本票之后的 main）上，见文末那一节。

- [x] 切到导出预览：**同步**完成（切完"我在导出预览"就是真的）；当下有一句具名的话（读数与日志），不静默卡住。
- [x] 切到导出预览之后，点名读到的证据与"从会话一开始就在导出预览"**逐位相同**。
- [x] 切回实时接着走；**切来切去幂等**（切去导出 → 切回实时 → 再切去导出，第三次与第一次逐位相同）。
- [x] 重置物理：动作的字节与它的摘要**一个字节都不变**、帧号不变、而世界确实变了（重建发生了）。
- [x] 重置物理不进撤销栈、不改脏；它只在实时预览下出现。
- [x] 重置物理是**一条"请求重建"流过那一处缝**，不是第二处"决定世界要不要从头再来"的判断（一条判据钉住"只有一处"）。
- [x] 实时预览下改起始帧照旧成功，并给一句具名提示（它此刻不改变你看见的那一份）。

## 落在哪儿

- `src/gui/timeline.h/.cpp`：`TimelineSession::switch_preview(WorldStartPoint)` 与
  `TimelineSession::reset_physics()`（各自的读数结构 `PreviewSwitchReadings` /
  `PhysicsResetReadings`）。
  - **切到导出**：把这一格换成新答案之后把世界作废（`world_frame_ = -1`），然后走**既有那条**
    重放路 `go_to()` → `seek_world()`：重建**不是**这里判的 —— 重放的第一帧上，
    导出策略照它那三条判定看见"帧号倒回去了"（旧世界还站在那一帧上，而这一趟从起始帧开始），于是自己显式
    `request_rebuild(seed, note)`。顺带把两份"属于上一份世界"的记账扔掉：帧缓存（按帧号作答的
    那些答案）与"每一帧最后一次看到的指纹"（`frames_`），否则切完那一下会把正当的另一份字节判成
    `frame_mismatch`。
  - **切回实时**：只换答案 —— **不重建、不重播种、不动世界帧号**、一笔求值都不跑。
  - **重置物理**：`owned_stepper_->request_rebuild(frame, note)`（**那一条**显式请求，带它自己核得
    过来的 previous/wanted 水印）＋ `evaluator_->evaluate(scene_, frame)` —— 请求在下一次
    `begin_frame` 执行（世界的种子是求值器为那一帧发布的姿态），紧接着那一次求值把这一帧照常走完
    （"接着往下走"）。这一笔工时记在 `Phase::RealTimeWorldAdvance`（**不是** `evaluation_replay`：
    这里没有从起始帧重放任何东西），并把这一帧的指纹算一次存下来（与常驻那一拍同一个形状，免得紧接着的点名
    再哈希一遍）。
  - `rebuild_requests_` 这个新计数格：那条缝上"显式请求重建"流过几笔（策略判出来的 + 人点名要求的
    那一次）。
- `src/gui/app_session.h/.cpp`：`set_preview()` 现在先把世界带过去、成功了才把这一格
  落下去（世界没跟上就具名拒绝、这一格**不动** —— "说是在导出、交出来的却是另一份"正是要消灭的那种读数）；
  新增 `AppSession::reset_physics()`（**只在实时预览下做事**，别处具名拒绝并说清这一格此刻是什么）。
- `src/gui/app_session.cpp` 的 `app_actions()`：多一条 `mmdm_action_view_reset_physics`
  （菜单项挂的命令名就是 `reset_physics`，与端口 / 脚本走的是同一处实现）。
- `src/cli/embedded_python.cpp`：会话命令声明表多一条 `reset_physics`（于是
  `--api-json` 报得出它、端口 / 脚本 / MCP 自动可用：会话命令 21 → 22 条）。
- `i18n/catalog.tsv`：`action.view_reset_physics` / `action_tip.view_reset_physics` /
  `readme.walkthrough.note.view_reset_physics` 各 en+zh 两行（动作标签走目录那一份的唯一来源；
  README「怎么用」那一节按稳定名生成，所以它也要一句）。
- **实时下改起始帧的具名提示**：`AppSession` 的装载结论（`open_model` /
  `open_motion` / `open_project` / 脚本入口的 `open_request`）在**实时预览**下多一句
  `start_frame_hint=timeline.start_frame_does_not_decide_the_copy start_frame=<n> world_start=current-state`；
  导出预览下它**不出现**（那条路上起始帧就是决定性的那一格）。今天起始帧只有"开场声明"（`--start`）
  这一条路能改（让会话命令也能设它是本族的登记项，不在票内），所以这条提示落在装载那一格上。提示是
  **具名 + 带数**的：判据按名字与数读它，不判措辞。
- `tests/test_115_switching_and_resetting.py`（新，20 条）+ `tests/run_all_collect.py` 一行
  冷启预算（**5** 次：一台离屏控制端口窗口 + 三次脚本入口 + 一次窗口探针）。
- **菜单那一面**（同一份判据文件里的 `TheMenuFaceTest`）：一次 `window_probe` 装载夹具、切到实时、点
  `mmdm_action_view_reset_physics`（真做事：`status=ok`、日志正好多一行、结论里带 `reseeded_at=`）、切回导出、
  再点一次（`status=refused`，那句拒绝里点名 `export` 与 `real-time`）。它读的是**窗口动作表**那条路（不是会话
  命令那条），所以两张声明表都真的被读到了 —— 一份声明不能按时态变化，于是「只在实时下出现」落在「它只在那里
  做事、别处具名拒绝」这一条上。
- 名单数跟着改（票面预告过的那几处，**按实测改数、不放松判据**）：GUI 动作表 18 → **19**
  （`tests/test_61` / `test_62` / `test_64` / `test_66` 各一处，外加
  `tests/test_59` 的 `ACTIONS` 表多一行）。会话命令那一侧（`test_87` /
  `test_90` / `test_91`）**一个数都不需要改**：`test_91` 的名单是从声明表**读**出来的，
  `test_87` / `test_90` 的预算按长名字与入口参数计，会话命令多一条不进那两笔。

## 实测读数（机器：Windows-11-10.0.29683-SP0 / AMD64 / 14 cpus；夹具 single-joint-pendulum.pmx/.vmd，4 根骨、0..40 帧）

**一台离屏控制端口窗口**（`tests/test_115` 的那一条会话）：实时预览下走 `5 → 2 → 5`
（世界带着自己的历史走），然后切来切去、再重置。读数就是那两条命令**自己的命令日志那一行**里的 token：

| 命令 | 那一行日志里的读数 |
|---|---|
| `set_preview('export')`（第一次） | `world_rebuilt=1 rebuild_requests=1 rebuild_reason=frame-rewound replayed=0->5 world_frame=5->5 stepper_steps=270->232 evaluations=10->16 rewinds=0->1 has_world=1 world_start=start-frame` |
| `set_preview('real-time')` | `world_rebuilt=0 rebuild_requests=0 rebuild_reason=none replayed=none world_frame=5->5 stepper_steps=232->232 evaluations=16->16 rewinds=1->1 has_world=1 world_start=current-state` |
| `set_preview('export')`（第二次） | 与第一次**逐格相同**（`frame-rewound` / `0->5` / `world_rebuilt=1` / `rebuild_requests=1`；`stepper_steps` 的**差**也相同） |
| `reset_physics()` | `reseeded_at=5 rebuild_requests=1 requests_total=3 world_frame=5->5 stepper_steps=242->222 evaluations=22->23 world_start=current-state` |
| `reset_physics()`（导出预览下） | 具名拒绝、`rc=2`、什么都不做（`frame` / `world_frame` / 撤销栈一个字不动） |

（`stepper_steps` / `evaluations` 的**左边那几个数**会随常驻那一拍跑了几拍而变（这一跑 `stepper_steps=270->232`，
另一跑 `268->232`）：这一台离屏窗口在实时预览下**真的**按节拍往下走 —— 判据只比那一对的差、比切完之后的
字节，不比那几个绝对数。）

点名读到的**字节**（`dump_bones` 写下来的那份骨矩阵文件的 sha256，前 16 位；这一族里它就是"帧指纹那一档"）：

| 读的是哪一份 | 帧 5 的 sha256 |
|---|---|
| 实时预览那一份（走完 5→2→5 之后） | `5e37df028c611ecb…` / `e3c95b196e0f90ee…`（**每一跑都不同**：世界带着自己的历史走，这一份本来就不可复现 —— 与导出那份**不同**这一点才是控制组要的） |
| 切到导出之后的那一份（第一次） | `03c1e90797d444b4…` |
| 切回实时、再切到导出（第三次） | `03c1e90797d444b4…`（与第一次**逐位相同**） |
| "从会话一开始就在导出预览"那一跑（同一串走法） | `03c1e90797d444b4…`（与切过来的那一份**逐位相同**） |
| 重置物理之后那一帧 | `2128697759702034…`（与切过来的那一份不同 —— 世界真的被丢掉了、重新种了） |

- 切到导出之后 `evidence()` 的两条（编辑数据摘要 / 产物 sha256）与**切之前**逐位相同 —— 产物与模式
  无关，那正是那两条读数的意义（同一次真跑里 `edit_digest` 与 `product_sha256` 前后一字不差）。
- 重置物理前后：`frame` 5 → 5、`world_frame` 5 → 5、`undo_depth/undo_cursor`
  0/0 → 0/0、`edit_digest` 与 `product_sha256` 一字不差、而那一帧的 sha256 换了；重置之后
  `undo()` **具名拒绝**（栈上什么都没有）。
- 实时下改起始帧（脚本入口 `--preview real-time --start 5`，`rc=0`）：`state` 里
  `preview=real-time start=5 frame=5`，而装载那一行带着
  `start_frame_hint=timeline.start_frame_does_not_decide_the_copy start_frame=5 world_start=current-state`
  （另一跑 `--preview export --start 5` 里**没有**这一句）；两跑的 `start=5` /
  `frames 5..40` 都照旧。
- 形状那一条（读 `src/` 的两处文本）：`request_rebuild(` 在这棵树上**恰好两个调用点** ——
  `src/gui/timeline.cpp:667`（`ExportWorldPolicy::apply`，策略自己判出来的那一笔）与
  `src/gui/timeline.cpp:1480`（`TimelineSession::reset_physics`，人点名要求的那一笔）；
  重置那一段的函数体里没有 `rebuild_reason(` / `advance_world_policy(` /
  `WorldRebuildReason` / `starts_over(`（**一个判定的字都没有**）；
  `src/core/physics_stepper.h` 里没有模式名。

## 反证（喂给弄坏的读数必须红；控制臂先自证真读数本来是绿的 —— 全部在 `tests/test_115` 里）

1. **只换了这一格、世界没跟上**：把切完那一格写成 `world_frame=0` ⇒ 红（点名 `world_frame`
   那两格：世界的 `0` 与游标的 `5`）；把那一行里的 `world_rebuilt=` 抠掉 ⇒ 红并点名
   这一格；把 `replayed=` 抠掉 ⇒ 红。
2. **切到导出读到的不是导出那一份**：把"实时那一份"的 sha256 喂给"与从头就在导出的那一份逐位相同"这条 ⇒ 红
   （红里两边都点名）；两份相同的读数喂给"这两份必须不同"那条 ⇒ 红。
3. **切回实时时重建了**：把那一行里的 `world_rebuilt=0` 改成 `1` ⇒ 红；把切完之后的
   `world_frame` 挪到 8 ⇒ 红。
4. **第三次与第一次不同**：把第二次切到导出那一行里的 `rebuild_reason=frame-rewound` 改成
   `same-frame-rerun` ⇒ 这一对读数当场不同（点名的就是这两个值）。
5. **重置什么都没丢**：`rebuild_requests=1 → 0` ⇒ 红；步数账改成 `232->234`（没落回去）⇒ 红；
   编辑摘要挪一格 ⇒ 红；那一帧的字节前后相同（世界没变）⇒ 红；撤销栈深度写 1 ⇒ 红。
6. **导出预览下也接受重置**：把那条拒绝的答案改成 `ok=True / exit_code=0` ⇒ 红（点名 `export` 这一格）。
7. **多了一处"决定世界要不要从头再来"**：在 `seek_world` 里插一个 `->request_rebuild(` ⇒ 红并
   点名第三个宿主 `TimelineSession::seek_world`；让重置自己判一次
   （`if (world_policy_.starts_over())`）⇒ 红并点名 `starts_over(`。
8. **公共结构里出现模式名**：往 `src/core/physics_stepper.h` 里插一个 `kPreviewExportMode` ⇒
   红并点名那个文件。
9. **菜单那一项挂错了命令 / 点了什么都不做 / 在导出下被接受**：把动作行里的 `command=reset_physics` 改成
   `set_preview` ⇒ 红并点名两个命令名；把实时那一次点击的结论里的 `reseeded_at=` 抠掉 ⇒ 红并点名它；把导出那一次
   点击的 `status=refused` 改成 `ok` ⇒ 红并点名 `export` 这一格。
10. **起始帧提示那两臂对调**：把导出那一跑的 blob 喂给"实时那一臂" ⇒ 红（点名没有 `start_frame_hint`
   这一行）；把实时那一跑的 blob 喂给"导出那一臂" ⇒ 红（那条路上这句话是假话）；把提示里的
   `start_frame=5` 改成 6 ⇒ 红。

## 买下的与没买下的边

- **买下的**：票面七条全部有判据（每条都有反证，控制臂先自证真读数本来是绿的）；两张声明表都进了
  （会话命令声明表 + GUI 动作表，人点得到同一个命令名）；公共结构里仍然一个模式名都没有。
- **没买下的一条（明说）**：规格 §二 / ADR-0036 第 4 条那条"**实时那份在建世界前把预滚两段置 0**"当时
  **还没有落地**（票 01..04 都没做，本票也没有做）→ **已由收尾补丁买下**（见文末那一节）。当时的形状是：
  步进器手里那一份 profile 的预滚仍是 20 + 200 步，所以
  **重置物理那一趟重建会照常跑预滚**（实测记账 `stepper_steps` 落到 `220 + N = 222`，
  而不是 `N = 2`）。本票的判据不判它（票面七条里没有这一条），而且它不是"再多写一句 if"能补的：
  世界输入水印（`physics_world_digest`）把预滚两段算进世界输入，而"实时那份的输入"与"导出那份的
  输入"在**同一次会话里先后存在**（切来切去）—— 让水印跟着模式走，切回实时那一下就会让下一次擦洗看见
  "输入换了"而把世界再重建一遍，正好违反本票"切回实时接着走"那一条。补它要给世界输入一个不随模式漂的身份，
  那是一件独立的事。
- **一条边界**：菜单上那一项**始终在**（一份声明不能按时态变化），"只在实时预览下出现"落在"它只在那里做事、
  别处具名拒绝"这一条上；把那一项在导出预览下 `setEnabled(false)`（灰掉）**没有做**，也没有判据读它
  （探针的动作清单不报 enable 态）。
- **另一条边界**：起始帧那条提示落在**装载**那一格（今天唯一能改起始帧的路），不是"会话中途改起始帧"——
  后者是本族的登记项（会话命令能设起始帧），不在票内。
- 本票**没有**动另一条车道（票 06）的文件（`gizmo.*` / `gizmo_session.*` /
  `viewport.*` / `edit_seam.*` / `pose_components.h` /
  `skeleton_evaluator.*`）。

## 本轮跑过的模块（每条都真跑，退出码 0）

| 命令 | 结果 |
|---|---|
| `mise run build` | 绿（`build/mmdm.exe` 重新落地，i18n 目录也跟着重新部署到 exe 旁边） |
| `python tests/test_115_switching_and_resetting.py` | 20 条全绿（18 条是切换/重置那一族，2 条是菜单那一面） |
| `python tests/test_114_the_world_keeps_running.py` | 25 条全绿 |
| `python tests/test_112_the_mode_is_a_session_cell.py` | 23 条全绿 |
| `python tests/test_103_world_start_points.py` | 11 条全绿 |
| `python tests/test_111_one_world_machinery_two_policies.py` | 15 条全绿 |
| `python tests/test_107_nothing_replays_unless_someone_names_it.py` | 10 条全绿 |
| `python tests/test_61_outliner_and_properties.py` | 40 条全绿 |
| `python tests/test_87_gui_entries.py` | 35 条全绿（那笔 532 的预算够用，一个数都没改） |
| `python tests/test_90_help_matches_the_binary.py` | 10 条全绿 |
| `python tests/test_91_console_and_executor.py` | 61 条全绿 |
| `mise run test --no-build --pattern "test_115_*"` | 20 通过 / 0 失败；`window_cold_starts=5 window_cold_start_budget=5` |
| 名单数那几处（`test_59`/`61`/`62`/`64`/`66`/`82`）+ `test_60`/`test_63` | 全绿 |
| 顺手跑过的邻居（`test_36`/`test_105`/`test_104`/`test_102`/`test_106`） | 全绿 |
| `mise run test --no-build`（整条快速档） | **2295 通过 / 0 失败 / 0 错误 / 0 未知**（全量档 397 条与自检档 217 条按惯例不在本票的收尾里跑） |

- **票 02 漏掉的两份动作账**：`tests/test_60_file_actions.py` 与 `tests/test_63_export_baked_vmd.py`
  各有一份"动作表"账（与 `test_59/61/62/64/66/82` 同形，两条都在**全量档**），票 02 加那两条预览
  格子动作时没有跟上 —— 本票在基线上独立复现了它们红（`test_60`：
  `the window has these extra actions: ['mmdm_action_view_preview_export', 'mmdm_action_view_preview_real_time']`），
  顺手把三行补上、把 `ticket==0` 的计数 16 → 19。这不是本票买的东西，是本票改声明表**必须**经过的那几处账。

## 收尾补丁（rtp/05b-preroll-and-frame）：预滚只属于导出那一份 + 重置落在游标那一帧

两条都是"既定决定没落地"：规格 §二 / ADR-0036 第 4 条那条**实时那份不带播种暂态**（上面「买下的与没买下的边」
里如实报过），以及票面第 4 条那句"**在当前帧**重新播种"在"世界落后游标"那一格上落错了地方（实测：会话停在
游标 5、世界还在 0 时，重置在 **0** 重新播种 —— 那不是用户站着的那一帧）。

### A. 实时那份不跑预滚（预滚只属于导出那一份的世界种子）

**形状**：这个决定是**策略向下交的一个显式输入**，物理层不知道有"模式"这回事：

- `src/core/physics_stepper.h`：新增 `virtual void set_seed_preroll(int blend_steps, int hold_steps)`
  —— 与 `set_substeps(N)` 同一个形状（谁要在下一次建世界 / 重建**之前**说一次，说完由
  `build_world` / `request_rebuild` 那两条路用它），交下来的只有**两段长度**：公共结构里
  没有一个模式名、也没有一个模式值。默认实现什么都不做（空步进器没有世界可建）。
- `src/physics/physics_stepper_impl.h` / `bullet_physics_stepper.cpp`：
  `BulletPhysicsStepper` 记住有效那两段（**缺省 = 构造时 profile 自己那两段** ⇒ 没人调这一口时
  逐位不变），建世界时用 `seeded_profile()`（与 `profile_` 逐字段相同，只有预滚两段换成
  有效值）。于是"带不带种子的暂态"只有一处答案：`build_world` / `perform_rebuild` /
  单独的 `preroll()` 三条路都从它走。
- `src/gui/timeline.h/.cpp`：`seed_preroll_for(WorldStartPoint, const PhysicsProfile&)` ——
  「世界的起点那一个答案」在这里变成两段长度（起始帧 ⇒ profile 自己那两段；当前状态 ⇒ 0/0），
  `TimelineSession::apply_seed_preroll()` 把它交给步进器，三个**可能建世界**的入口在动手之前各说一次：
  装载（`open`）、策略的每一次应用（`advance_world_policy`）、重置物理（`reset_physics`）。
- **水印那一关（为什么不会每次读都重建）**：`physics_inputs_digest_of` 仍然混 **profile 自己那两段**，
  "这一次建法带不带暂态"**不进**水印。理由是水印量的是"**会话级世界输入**"（profile 身份 / 重力 / N / dt /
  参与实例身份），而暂态的选择是每条策略建世界时的**建法常数**（导出那份照 profile 跑、实时那份不带），
  不是用户能改的输入。若把它混进水印：切到导出（那一趟重建带预滚）之后切回实时（那一趟**不重建**、接着那份
  世界继续走）会留下一个"水印与实时那份要的不一样"的世界，于是**下一次点名读**就会看见"输入换了"而把世界
  重建一次 —— 正好打红票 05 第 3 条（"切回实时接着那份世界继续走"）与票 04 的"实时下擦洗不重置世界"。
  这条决定写在 `src/physics/physics_inputs.h` 里那段注释上（连同后果），并由一条判据钉住：
  切到导出 → 切回实时之后那条会话上**一笔重建请求都没有**（`world_rebuilt=0 rebuild_requests=0`，
  `test_115` 原有那一条判据）。
- 一条边界（判据自己钉住）：那条"步数账 = 求值次数 × N + 那两段"的算术读的是**一次请求、只建一次世界**
  （`rewinds=0`）的臂 —— 多次请求里有重建、有缓存命中，那几个读数是累计的。

**实测读数**（小夹具 single-joint-pendulum，`--scrub 5`，N=2）：

| 那一跑 | 世界的步数账 | 这一次建世界带的那两段 | 求值次数 × N |
|---|---|---|---|
| `timeline_dump --preview real-time` | **12** | **0 + 0** | 6 × 2 = 12 |
| `timeline_dump --preview export` | **232** | **20 + 200** | 6 × 2 = 12 |

- 重置物理那一趟（同一台离屏控制端口窗口，实时预览）：`stepper_steps=240->2`（第一次）与
  `stepper_steps=248->2`（世界落后游标那一次）—— **落到 N = 2**，不是 220 + N = 222。
- 实时那份与导出那份**第一帧就不同**（规格 §二那句话）：小夹具帧 5 的指纹 `5c564e357ce9…` vs
  `b2e147853ad1…`；真夹具（miku + lamb）`7247f3a31b59…` vs `845862128b69…`。
- **导出那条路一字不变**（本族的硬约束，逐位对照过）：同一个夹具、同一串请求（`--scrub 5,2,5`）在
  **补丁前 / 补丁后**两棵树里跑 `timeline_dump --preview export`，三条指纹逐位相同 ——
  小夹具 `b2e147853ad1 / 72b50d85f5f1 / b2e147853ad1`，真夹具
  `845862128b69 / 6514d4e4bb17 / 845862128b69`；`mmdm.exe bake`（小夹具，物理开）的产物
  （manifest + baked vmd）sha256 也逐位相同（`292861c24d0c…` / `19aa3681da04…`）。

**反证**（"预滚只属于导出"）：把导出那一跑的读数喂给"实时那一臂" ⇒ 红并点名
`seed_preroll_blend_steps` / `seed_preroll_hold_steps`（两段不是 0+0）；反过来把导出那一跑
的两段抹成 0+0、步数账跟着改成可见帧那些 ⇒ 红并点名那两段。另外：重置那一趟若跑过预滚（步数账落在 220+N）
⇒ 红并点名 `stepper_steps` 那一对（"比的是 N 与 220+N 这两个数"）。

### B. 重置物理落在**游标那一帧**上

**形状**：`TimelineSession::reset_physics()` 现在按**游标那一帧**（`display_frame_`）种，
而不是按"世界碰巧停在哪一帧"（`world_frame_`）。请求记在游标那一帧上，紧接着的那一次求值把那一帧的
姿态发布出来，请求就在那一次 `begin_frame` 里执行 —— **中间那些帧一帧都不跑**（求值只多一次，
不重放 0..F）。世界还没站到任何一帧上（`world_frame_ < 0`）时照同一个规矩种（那一下就是"在这一帧把
世界建起来"，没有历史可丢）；没有世界可建（profile none）照旧具名拒绝。**帧号 / 动作字节与摘要 / 撤销栈
一个都不许动**这一条一字未松。

顺带一处诚实：步进器那条重建请求在没有旧世界时（`previous_frame < 0`）不再报
`world_rewound=true`、也不再说"世界输入换了"（那两句话都不是真的）—— 新报一条具名警告
`world-first-build`。

**实测读数**（同一台离屏控制端口窗口；先读一帧让世界停在第 0 帧，再**只挪游标**到 5）：

| 读数 | 值 |
|---|---|
| `reseeded_at` | **5**（游标那一帧，不是世界那一帧 0） |
| `world_frame` | **0 -> 5**（世界被带到游标那一帧） |
| `evaluations` | **30 -> 31**（只多一次 —— 一次求值就是"在这一帧重新种下"；重放 0..5 会多出 6 次） |
| `stepper_steps` | **248 -> 2**（世界真的被丢掉，而且不带种子的暂态：落到 N） |
| 游标 / 撤销栈 | 5（不动）/ 0,0（不动）；紧接着的 `undo` **具名拒绝** |
| 那一帧的字节 | `11345c9c5e8b8e99…` = **一个从那一帧起跑的实时会话**（同一条开场声明、第一次点名读就在那一帧）的字节 `11345c9c5e8b8e99…`；而"世界还在原处那一帧"的字节是 `d289184fcebf9e0d…`（不同） |

**反证**：`reseeded_at` 写成旧世界那一帧（0）⇒ 红并点名那两帧；`world_frame` 那对写成
`0->0`（世界没被带过去）⇒ 红并点名 `world_frame`；`evaluations` 写成 +6
（重放了中间那些帧）⇒ 红并点名 `evaluations` 那一对；`stepper_steps` 落地那一个数写成
`N+220`（预滚跑过了）⇒ 红并点名 `stepper_steps`；把"世界还在原处那一帧"的字节喂给
重置那一帧 ⇒ 红并点名两份 sha256。

### 跟着改齐的两处既有判据（**不是**本补丁买的东西，是本补丁的定义**必须**经过的那几处）

实时那份不再带种子的暂态之后，"实时那份与导出那份是同一份世界"这条**前提**在两条既有判据里不再成立
（规格 §二自己写着"与导出那份第一帧就不同"）。两处都按**同一条原则**改：把参照臂换成**同一个世界的孪生**
（同一条路、同一份建法），而不是另一条预览 —— 判据的目的（"世界真的接着走 / 编辑之后世界在它站的那一帧上
被重新种下"）一字未松，反而更硬（同一个世界的前后对照，而不是跨预览对照）：

- `tests/test_103_world_start_points.py`（11 → 12 条，冷启 11 → 13）：
  - `test_the_world_really_keeps_going`：控制组从"两条路的第一段是同一批字节"改成
    "**同一条路**的两条走法" —— 实时那份"一路往前跑到那一帧"与"往后擦到那一帧"必须不同（世界带着历史走），
    导出那份"往后擦到那一帧"与"往前跑到那一帧"必须**相同**（那一份的定义就是可复现）；外加一条新读数：
    两条预览**第一帧就不同**（实时那份没有播种暂态）。两条"往前走"的臂是新加的（+2 冷启）。
  - 编辑那一族：参照臂从"起始帧 = 20 的**导出**"换成"起始帧 = 20 的**实时**"（同一个世界的一份孪生）；
    `test_the_control_arm_is_the_same_world_before_the_edit` 拆成两条：一条读"两条预览第一帧就不同"，
    一条读"参照臂与实时那一臂改之前**不是**同一批字节"（否则改之后那句等式在空转）。
- `tests/test_111_one_world_machinery_two_policies.py`（15 → 16 条，冷启不变 —— 参照臂换了一条声明，
  没有多起一个进程）：同一个形状 —— 孪生臂从"起始帧 = 编辑那一帧的**导出**"换成"……的**实时**"，
  控制组拆成"两条预览第一帧就不同"+"孪生臂不是平凡的同一份世界"。实测：实时那一臂改之后
  `13467af2b38d5efd…` = 孪生臂 `13467af2b38d5efd…`；导出那一臂
  `21fe17e11d508a53…`；弱化那条判定的反证 `a32c7bc4c0480a62…`（三条互不相同 ⇒ 判据看得见）。

### 这一轮跑过的模块（每条都真跑，退出码 0）

| 命令 | 结果 |
|---|---|
| `mise run build` | 绿 |
| `python tests/test_115_switching_and_resetting.py` | **27 条全绿**（20 条原有 + 7 条新：种子暂态那一族 4 条 + 世界落后游标那一族 3 条） |
| `python tests/test_114_the_world_keeps_running.py` | 25 条全绿 |
| `python tests/test_103_world_start_points.py` | 12 条全绿（含改齐的两条） |
| `python tests/test_107_nothing_replays_unless_someone_names_it.py` | 10 条全绿 |
| `python tests/test_111_one_world_machinery_two_policies.py` | 16 条全绿（含改齐的两条） |
| `python tests/test_112_the_mode_is_a_session_cell.py` | 23 条全绿 |
| `python tests/test_33_write_back.py` | 22 条全绿 |
| `python tests/test_18_keyframing_loop.py` | 22 条全绿 |
| `mise run test --no-build --pattern "test_115_*"` | 27 通过 / 0 失败；`window_cold_starts=8 window_cold_start_budget=8` |
| `mise run test --no-build`（整条快速档） | **2323 通过 / 1 失败 / 0 错误 / 0 未知**：那一条失败是 `test_71_comments_carry_no_ticket_or_doc_pointer`（`src/gui/gizmo_session.cpp:62` 那句注释里写着 `ADR-0036`），**不是本补丁的** —— 那个文件是票 06 车道的（基线 `073e2f2` 里就有：票 06 的 `d20c7e4` 是它的祖先，而票 05 的分支 `9d02dc5` 里没有这一句），本补丁一个字没动它。 |

- 冷启预算：`test_115` 5 → **8**（+2 条 timeline_dump 的臂 +1 条"世界落后游标时重置"的脚本臂），
  `test_103` 11 → **13**（+2 条"往前走"的臂）；`test_111` 不变（参照臂换了声明、没有多起进程）。
  两处预算的理由都按上面那几句写进 `tests/run_all_collect.py` 了。

### 这一轮**没有**买下的边

- 实时那份**第一次建世界**仍然从起始帧连续跑到你站的那一帧（只是不带种子的暂态）：本补丁没有改"第一次
  建世界从哪一帧起"这条规则（规格 §二/§四没有要求改它，票 05 第 3 条与票 04 的读数都建立在它上面）。
- 预滚那两段的**有效值**没有进世界输入水印（上面写了为什么）；水印量的仍然是"会话级世界输入"。
- `test_117` / `test_15` 与 `tests/run_all_collect.py` 里 `test_117`
  那一行是票 07 车道的，本补丁一个字没动。

## §10 独立复核（tech lead）

* **源码复核**：切到导出**不自己判**"要不要重建" —— 它把 `world_frame_ = -1` 交给 `seek_world()` 那条既有的重放路，
  让导出策略照它那三条判定看见"帧号倒回去了"再显式请求（同一条缝、同一个判定，不是第二处）；
  切回实时**什么都不做**（世界带着此刻的状态继续走）；`reset_physics()` 是一条 `request_rebuild()` 显式请求
  流过那条缝（这里不判"要不要重建"），并且记在 `Phase::RealTimeWorldAdvance` 上而不是重放那一相；
  公共结构（`physics_stepper.h`）里仍然一个模式名都没有；两张声明表都进。
* **我自己写的探针**（不用车道的判据；离屏控制端口窗口 + 自己读点名证据与外观，脚本留在
  `C:/Users/korac/.playground/real-time-preview-scratch/verify-05/probe_t05.py`）：
  * 帧 5 上三台窗口：**从没切过**（导出）/ **一直实时** / **切实时再切回导出** ——
    三台的 `dump_bones` sha256 都相同（编辑侧那份与模式无关），而 `appearance().upload_fingerprint`
    在两份预览之间不同：切回来那台的指纹与"从没切过"那台**逐位相同**。
  * 重置物理：那一帧的字节换了（世界真的被丢掉重种），而 `frame / undo_depth / undo_cursor` 一格不动、
    点名的 `edit_digest / product_sha256` 一字不变；导出预览下 `reset_physics()` 是 `ok=false / exit_code=2` 具名拒绝。
  * `test_115` 我自己跑过（当时那一版）：**20 OK**。
* **我自己量到的两处反例**（都写进了收尾补丁那一节的派单）：
  1. **实时那份还在跑预滚**（spec §二 / ADR-0036 第 4 条没落地）：重置那趟 `stepper_steps` 落到 220+N 而不是 N。
  2. **重置落在世界那一帧、不是游标那一帧**：会话停在游标 5、世界还在 0 时 `reseeded_at=0`，而 5 才是用户站着的那一帧。
* **收尾补丁（05b）的独立复核**（我自己量的，不是复跑车道那几条）：
  * **A 预滚只属于导出**：`mmdm_gui timeline_dump --output` 两条臂（小夹具与真资产各一遍，同机同输入）——
    导出 `world_steps=226 / seed_preroll=20+200`，实时 `world_steps=20 / seed_preroll=0+0`
    （20 = 可见帧 10 × N 2，一个预滚子步都不跑）。**导出那条路逐位不变**：把这一票新增的那三格剔掉之后，
    补丁前/后两棵树每一格都相同（唯一动过的是 `log` 里两次解析耗时与 profile 的来源路径 —— 那是跨树对照
    自己的产物，不是读数）。
  * **A 行为面**：同一个种子帧、两种预览在同一帧上**字节不同** —— `--start 5 --preview real-time --frame 5` 给
    `1534e6ff…`，`--start 5 --preview export --frame 5` 给 `110d1a48…`：实时那份真的没有播种暂态，导出那份真的有。
  * **B 重置落在游标那一帧**：两条**同类**臂（都走脚本入口）—— "世界从 0 走到 5、然后重置"给出的外观指纹
    `1534e6ff…` 与"从第 5 帧起跑的那条实时会话"**逐位相同**；读数里 `world_frame 0 -> 5`、游标 5 与撤销栈 0 一格不动。
  * 车道那几条模块我自己也跑过一遍：`test_115` 27 / `test_103` 12 / `test_111` 21 / `test_112` 23 /
    `test_114` 25 / `test_107` 10 / `test_18` 22+2 / `test_33` 22 ⇒ **164 cases / 164 pass / 0 fail**
    （`build/test-results/20261010T155154Z-pattern-j8.txt`）。
* **合并**：`073e2f2`（本票入 main）+ 收尾补丁那一次合并（本文件这一节与 §10 同在那一次里）。
  整条快档与家族收尾那一轮见票 09 的读数。
