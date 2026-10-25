# 07: 第四刀·求值、物理与时间

**What to build:** 求值、静置与姿态、预滚、节拍与时间轴、整段动作折叠这一域。用例最密的是求值链路与时间轴；重复的形状是"同一批数值被每一个开关各演一次"。按同一件坏事收拢，留下判读数与产物字节的那种（MN 变换的不变量、写回是不是 no-op、采样器键序）。

**Blocked by:** 03, 04, 05, 06.

**Status:** done

- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
- [x] 同一件坏事只留一条：留带反证、判读数而非措辞的那条；正控与它的反证一起留一起走
- [x] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
- [x] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档（或这一域的窄跑）绿，贴一次读数路径

## Comments

合并时的两处撤回（技术负责人裁定）：`e5e41963` 那一轮把 `test_13_oracle_samples`（6→2）与 `test_19_vertex_oracle_samples`（4→2）也削了，但本票面自己写着这两只「一条未动（真 MMD / MMDBridge 采集的参照物 + 独立 Python 镜像）」，而 spec 的保留清单也要求参照物留下、按误咬轴逐条判、不许整族删。合并冲突处取 main 侧：两只模块恢复到 6 与 4 条。因此本票的 605 → 224 实际是 605 → 230。若以后要再判这两只，另立一票，并在票面给每条的误咬答案。

落账：分支 `pr/prune-d1`，提交 `<sha>`（本票）。基于已合入 main `c5bf468e` 的树（票 05 的两版撤回已先 `git merge main` 进来，快进、无冲突）。

这一刀在这一域：**45 个模块 571 条 → 417 条（−154，−27%）**，整份删掉 1 个模块。所有删掉的都是"同一件坏事在别处已经有一条更锋利的判据"，或"注入的前置/归因守卫"，或"措辞与冻结的旧值"。

### 一、每个模块拦哪 N 件真实会出错的事（模块 → 事实 → 今天由哪几条用例判）

> 记号：`N / M` = 事实数 / 今天的用例数；箭头后是用例名（省略 `test_` 前缀）。

**求值链路与静置**

- `test_04_eval` **17 / 34**：
  1. dump-bones 的 JSONL 是机器可读读数（帧×骨、16 元素矩阵、旋转列固定）→ `jsonl_is_machine_readable_one_sample_per_line`
  2. CSV 与 JSON 是同一份数 → `csv_matches_json`
  3. 同一输入两次逐字节相同 → `same_input_twice_is_byte_identical`
  4. 默认帧范围 = 动作帧范围 → `default_frame_range_is_the_motion_range`
  5. substeps 只改 step_seconds 不改矩阵 → `substeps_change_step_seconds_but_not_the_matrices`
  6. 坏输入走拒绝这条路 → `bad_inputs_fail_with_a_message`
  7. 追加链求值 = 手推解析解 → `matches_hand_derived_analytic_solution`
  8. append 比例的相乘语义 → `append_ratio_scales_the_parent_rotation`
  9. 截断的长骨名永不被驱动 → `truncated_long_bone_name_is_never_driven`
  10. 曲线按目标（右）键读 → `evaluation_matches_the_right_key_curves_in_the_real_block_layout`
  11. VMD IK 键被遵守 / 末端到达目标 / 关掉 IK 时是纯 FK / 膝角在模型盒内 → `vmd_ik_keys_are_honoured`、`effector_reaches_the_goal_where_ik_is_enabled`、`ik_chain_is_fk_where_the_vmd_disables_ik`、`knee_respects_the_model_angle_limit`
  12. 极限来自模型（镜像盒 / 迭代数 / 单角上限）→ 三条 `..._comes_from_the_model`
  13. 盒外请求按面折回而不是夹取 → `a_request_on_the_outside_half_is_folded_not_clamped`、`the_fold_is_about_the_face_not_a_constant_shift`
  14. 变形层序（父 append 与层序无关、子跟层序）→ 两条
  15. deform-after-physics 两趟 → 三条
  16. 蒙皮：BDEF 混合、绕骨原点不动、SDEF 不回退 BDEF2 → 三条
  17. 双读块（两读法一致、普通块读出差别、dual-read 只改插值块）→ 三条
  18. saba 交叉核对四臂 → 四条（**保留的参照物：外部 oracle，不是本仓实现**）
- `test_05_eval_seam` **4 / 5**：无 profile 时是纯 FK 并报 WARN 码 / 有 profile 时物理真的推进（step_seconds 读数）/ 物理矩阵与动画姿态不同（含滞后带）/ 无刚体模型逐字节不受影响。删掉 `--substeps` 越界拒绝（test_15 同一条）。
- `test_11_rest_vs_pose` **7 / 12**：rest 不被求值与物理改写 / 同场景重跑逐位相同 / 同一 stepper 回卷 / 姿态通道每帧发布且与 rest 不同 / bind snapshot / mode 0 跟随 / rest 姿态蒙皮锚点；红臂两条（移位比较、腐坏 rest）。删掉 mode 0 带偏移臂（同一件的第二输入）、mode 2（test_05_physics 判）、dump_bones 写回（与写回读数重复）、合成骨 rest 锚（真实资产那条更强）。
- `test_21_eval_probe_selfchecks` **2 / 3**：每个 fixture 都产出报告、每个自检要么 OK 要么登记在 KNOWN_RED。删掉 bind snapshot（test_11 判同一件事）。
- `test_25_interleaved_tracks` **5 / 6**：交织样本确实交织（反证前提）/ 读→写逐字节且内部序回到文件序 / 不可复现的源被拒且点名首差字节 / 去掉 IK 段就绿（反证）/ VMD 0001 被拒 / 文件级自检报告它有东西复现不了。删掉 enabled/light/selfshadow 三个分段变体。
- `test_03_motion` **5 / 8**：坏 VMD 被拒（留键数大于文件那条，唯一点名字段）/ 少数坏 CP932 名只警告 / 全是坏名则拒 / 签名错被拒 / 无动作仍可读；真 MMD 资产（lamb-long.vmd）按真布局读 15037 键 / fixtures 同判 / 块公式往返。
- `test_03_start_frame_semantics` **9 / 9**：起点是作者姿态（只对控制骨）/ 没有任何一帧等于 FK / 第一个动帧从动画姿态出发 / 帧 0 不是起点 / 烘焙交付起点自己那一帧的物理 / 清单记下起点 / 起点走同样 substeps / 起点样本是它自己 substeps 之后的世界 / 探针报归零初速。

**物理**

- `test_05_physics` **13 / 19**：mode 0/1/2 各自的行为与写回 / 链下垂单调且有上限 / 后窗冻结且链长在带内 / 球停半高 / 姿态写回且地面不动 / 自由落体合 MMD 重力 / 摆绕支点摆动并衰减 / 两实例互推 / 分离后无交互 / 跨模型接触计数 / 真实资产重复运行逐位相同 / 线性 clamp 冻结（另一具照常下落）/ 恰好两具被 clamp + 反向证明 / 极端值原样通过（fixture 与真实资产两臂）。
- `test_76_physics_hang` **3 / 5**：链在弯曲父骨下悬成竖直（方向 ≤15°）/ 链根以下世界位置随物理移动（下界 0.25×臂长）/ mode 1 控制臂在两轴上都留裕度。删掉 fixture 形状表、默认 profile 输入（test_78/79 判）、FK 90° 前提。
- `test_78_physics_fences` **9 / 31**：关节类型字节 0..5 各自的映射名 / 两个塌陷对靠排序判据分开的行为 / 越界字节回退到 6DOF-spring（含反向证明）/ 形状 fence 五种（跳过/零厚盒/碰撞组/零掩码/非正质量/无宿主骨，含反向证明）/ 读者拒绝未知形状与正数越界骨 / profile 帧率是 step_seconds 的唯一来源（四个入口）/ 三个不可达守卫静默且各有一条注入红臂 / 采样窗口与 --bones 开关的形状 / 两个开关的非法值点名拒绝 / profile 校验分支点名失败 + 红臂是那条分支不是加载器 / profile JSON 四件（行列、类型名、重复键取第一、BOM/CRLF 与 \u 转义、未知键按文件序）。
- `test_73_vmd_physics_byte` **3 / 6**：读→写保住第 63 字节（含"这一位能红"的反证）/ 烘焙产物每个键第 63 字节为 0（物理骨与非物理骨两族）/ 另一个 VMD warning 码仍会发 + 帧 0 起点仍被接受。
- `test_79_physics_long_range` **3 / 3**：输入与跨度是记录过的那一份 / 越界样本与最坏角在登记预算内 / 同一读数在已知坏的播种上必红。
- `test_30_deform_after_physics_frame_order` **4 / 4**：dump 覆盖每一帧 / 标记骨跟自己的动画 / 两个父骨始终镜像 / 未标记孪生骨满足同一期望。
- `test_116_edits_read_the_pose_before_physics` **5 / 7**：两个预览落在同一手上 / 那份姿态是写回之前的那一份 / 两个世界真的分叉了（前提）/ 物理不碰的骨与画面逐位相同 / 手柄不在画面上时那条判据会红 / 面板编辑在两个预览下写出同样字节 + 它的红臂。

**时间与预滚**

- `test_15_timeline` **12 / 22**：dump 的读数格与每请求字段 / 默认一次 scrub / play 逐帧推进（物理每帧推进，含起点帧）/ 起点被尊重 / 顶点与世界的 sha256 与 dump_bones 对得上 / 同一帧三条路径逐位相同（含回卷读数）/ cache hit 与新鲜运行逐字节相同 / 时间基是精确有理数（大帧号不漂）/ float fps 注入会漂且判据抓住 / scrub 不写编辑数据 + 写入注入会红 / cache 腐化被抓 + 无注入时是干净那份 / scrub 越界与 end-frame 收窄的拒绝 / 节拍调度按 ns 走（不是整毫秒累加）。
- `test_75_preroll` **7 / 13**：控制骨与纯 FK 逐位相同 / 物理骨在两跑之间真的动了 / settling 诊断（速度与位移）/ 输入账（profile 身份、substeps 来源、preroll 来源）/ 只差 preroll 长度的两个产物被判不一致 + 同清单可合成 / 0+0 不移动产物字节只动账 / 两次运行逐字节相同 + 回卷逐位重放 / preroll 覆盖真的进入世界（0 与满两跑字节不同）/ 覆盖值的形状、上限被拒。
- `test_122_the_beat_clock_keeps_its_schedule` **5 / 5**：器械真的按住了窗口线程（含"没按住"的红臂）/ 至少一档量到走动的钟 / 窗口线程被按住后节拍仍按自己的调度走（13 条红臂覆盖爆走、单槽、滞后缩短、欠账）/ 前提不成立时红。
- `test_174_the_beat_hands_over_and_draws_in_two_cells` **3 / 5**：相位账九格与两半可按名取 / 两格各装一样东西（交接不被上传+画吞掉，反之亦然）/ 相位名单与产品声明逐字同一组；各有红臂。
- `test_176_the_same_frame_beat` **2 / 4**：同帧续走那一拍只跑写回之后那一趟（FK 趟 0 次、写回 1 次、后趟 1 次、两路同画面、世界站在游标上）/ 两条最锋利的红臂（整趟重跑、后趟没跑）。
- `test_103_world_start_points` **6 / 8**：两个起点各自生效（含默认是 export）/ 非法名字被拒且什么都没做 / 模式不在工程文件里 / realtime 后退不重建而 export 重建 / 编辑不让世界回到起点 / 编辑之后画面变了。
- `test_115_menu_face` **2 / 2**：菜单项带着同一条命令且只在实时预览里接受点击 + 红臂。
- `test_115_seed_transient` **2 / 4**：预滚瞬态只属于 export 那一份 / reset 落在那一帧上逐位相同；各有红臂。
- `test_115_start_frame_hint` **2 / 3**：实时预览里起点格与 hint 同时出现而 export 里没有 hint / 交换两臂会红。
- `test_115_switching_and_resetting` **7 / 13**：切到 export 会同步重建世界 / 切过去的会话读出与 export 会话逐位相同的字节 / 切回来保留原有世界 / reset 落在会话所在帧 / reset 原地重播种不动别处 / 快照目标来自源姿态 / 实时预览之外 reset 被点名拒绝；每条都有红臂。
- `test_114_the_world_keeps_running` **12 / 25**：隐藏窗口时世界不动 / 帧推进那一路不带 resident 拍 / 站着的窗口让世界走而不动游标 / 钟自己的两个数对得上拍数 / resident 拍按自己的名字记账 / 世界追赶但不补上被停掉的时间 / export 预览让世界停 / 切回实时预览会重新开跑 / scrub/编辑/撤销/重做从不重置世界 / 编辑之后世界继续走 / 没有会话就没有这一趟 / 一个 tick 只推进一步物理。每条一件事实配一条红臂（成对，一起留）。

**整段动作折叠**

- `test_08_h1` **8 / 21**：H1 文档的 verdict/schema/criteria/source / 非有限分量为 0 / 下落的样机真的停住 / 动着的机架在两个参照系都如实报告 / 穿透与独立几何重算一致 / 世界矩阵的两个来源一致 / 写文件的报告与 stdout 同一份 / 阈值控制（收敛、绝对速度 vs 机架相对）+ 非有限控制（注入 inf 必红、原样必绿）/ 默认是 stability 且判七条 / replay 只排除两条稳定性判据（其余五条照判，红臂在）/ 退化形状样本（零厚盒被点名、持久穿透判据真的咬、把盒改回非退化后必红）。
- `test_08_h2` **5 / 9**：没有 H2 文件时是 NOT_EXECUTED（含"executed=false 却带 PASS"这条最危险的形状）/ 坏 JSON 是 NOT_EXECUTED / 真实比较器带数据时变成 EXECUTED（三判据 + 阈值）/ 手写 H2 JSON 能翻转状态（红臂）/ 退出码政策（H2 FAIL 仍 rc0；开关打开时未执行 rc1）/ 查找位置（清单目录压过 cwd、cwd 兜底）。
- `test_08b_fk_to_ik_snapshot` **9 / 18**：转换只写约束图、动作字节不动 / 删掉约束图不影响交付物 / 非法链被拒且不留图 / 逐字节相同的 round-trip（含 sparse fixture）/ "只有第 12 帧变"（键与段报告）/ twist 的两种歧义（末端不动、绕面转 35°，含求解初值）/ 整段接管不是逐字复制（含反证）/ 模型自己的 IK 关掉后消费者重放才到得了目标；IK 段不被写回；约束图的两种拒绝；折叠两次逐字节相同；clear 只清链；拒绝不留产物 / 成功替换旧产物不留 .partial。
- `test_10_whole_motion_fold` **8 / 12**：--frames all 需要 --motion（拒绝且不写标记）/ 整段动作每一帧复现源姿态 / 一个 --goal 只改那一帧 / 源 IK 记录被保留并覆盖为关（源整段关时不动）/ 纯 FK 披露与不动点 / 没有折叠时未接管的帧会漂（反证，`pmx_ik_fold=off`）/ PMX 逐字节不变 / 接管不放过不可复现的源 / 插入的链键取右邻居曲线（含"无源键用默认曲线"）/ 折叠两次逐字节相同。
- `test_19_fold_integration` **4 / 6**：链轨整段稠密 / collapse 带相机段而 bake 不带 / 未接管帧与源一致且被编辑帧落到目标 / 被编辑帧之外与无编辑流水线逐位相同 / 没有折叠时稀疏配方会漂（反证）/ instrument baseline 是同一组曲线但 IK 关。
- `test_31_fold_boundary` **0 / 0**（整份删，见下）。
- `test_40_ik_derive_fold` **5 / 5**：派生图能折成产物（含自检行）/ 产物在链地板内到得了目标 / 产物复现求值器显示的姿态 / PMX 限制盒被派生且效果被量到 / 缺一条相交 IK 的图按名拒绝（`collapse.fold_boundary`）。
- `test_41_fold_agrees_with_the_session` **6 / 6**：地板在未编辑的对照上量出来且够紧 / 编辑后的产物不比对照地板差 / 目标到达两侧都对得上 / 折叠从不解算（solves=0）/ append 闭包跟着编辑走 / 显式 --goal 仍解算且域外漂移被点名。

**采样与曲线、非有限值、动作编辑的一半**

- `test_18_interp_curve_attribution` **2 / 2**：旋转与平移各按目标键的曲线（带"左键曲线"的反证）。
- `test_35_inserted_curve_rule` **1 / 2**：折叠与编辑插入同一个键时曲线相同（含"两个 pin 不是空的"前提）。
- `test_io_vmd_curve_semantics` **2 / 2**：默认块读成线性 / 翻转读法下的非线性。
- `test_43_near_reach_motion` **3 / 5**：仓库资产动作的调度扫过 0-96 / fixture 清单如实（sha256、键帧）/ 越界与相机键注入各一条红臂。
- `test_77_non_finite_adjacent_holes` **3 / 5**：settling 读数不擦掉非有限位移（含干净对照）/ 每个非有限系数按字段与刚体点名，且不被说成 clamp / 干净运行不点名。
- `test_77_non_finite_readings` **5 / 10**：测量层（NaN 被记成越界，含干净读数对照）/ 写回闸门（点名 body+bone，姿态保持有限；去掉闸门则落地，两臂）/ 求值范围闸门（点名帧与骨、被拒的烘焙不留产物、干净烘焙无 NaN/Inf、去掉闸门产物带非有限值）。
- `test_77_world_advance` **3 / 3**：状态查询不推进世界也不推进帧 / 不覆盖这一帧的物理结论 / 没有 stepper 时答 0。
- `test_32_motion_edit` **8 / 16**：插入在帧邻居之间、只多一条 111 字节记录 / 替换只动点名的那 16 字节并保住原块 / 无键轨用默认曲线 / 最后一个键之后取左邻居 / 删除精确删那一条 / 平坦序不被重排 / 非规范块被保住 / 插入+删除回到源 / 同一编辑第二次是 no-op 且逐字节相同 / 未知骨点名 / 缺参 rc2 / 不可复现的源点名首差字节 / 编辑后该骨姿态变而祖先不变 / 12 个 fixture 与库原型可编辑 + 相机产物被拒。
- `test_09_oracle` **— / 14**、`test_13_oracle_samples` **— / 8**、`test_19_vertex_oracle_samples` **— / 7**：**一条未动**（真 MMD / MMDBridge 采集的参照物 + 独立 Python 镜像；保留清单）。

### 二、分模块（用例数：原来 → 现在）

| 模块 | 原来 | 现在 | | 模块 | 原来 | 现在 |
|---|---|---|---|---|---|---|
| test_04_eval | 47 | 34 | | test_15_timeline | 34 | 22 |
| test_05_eval_seam | 6 | 5 | | test_75_preroll | 19 | 13 |
| test_11_rest_vs_pose | 16 | 12 | | test_122_the_beat_clock | 6 | 5 |
| test_21_eval_probe_selfchecks | 4 | 3 | | test_174_the_beat_hands_over | 5 | 5 |
| test_25_interleaved_tracks | 9 | 6 | | test_176_the_same_frame_beat | 8 | 4 |
| test_03_motion | 12 | 8 | | test_103_world_start_points | 12 | 8 |
| test_03_start_frame_semantics | 11 | 9 | | test_115_menu_face | 2 | 2 |
| test_05_physics | 29 | 19 | | test_115_seed_transient | 4 | 4 |
| test_76_physics_hang | 8 | 5 | | test_115_start_frame_hint | 3 | 3 |
| test_78_physics_fences | 38 | 31 | | test_115_switching_and_resetting | 15 | 13 |
| test_73_vmd_physics_byte | 8 | 6 | | test_114_the_world_keeps_running | 29 | 25 |
| test_79_physics_long_range | 3 | 3 | | test_08_h1 | 28 | 21 |
| test_30_deform_after_frame_order | 4 | 4 | | test_08_h2 | 21 | 9 |
| test_116_edits_read_pose | 15 | 7 | | test_08b_fk_to_ik_snapshot | 29 | 18 |
| test_18_interp_curve_attribution | 2 | 2 | | test_10_whole_motion_fold | 22 | 12 |
| test_35_inserted_curve_rule | 2 | 2 | | test_19_fold_integration | 8 | 6 |
| test_io_vmd_curve_semantics | 2 | 2 | | test_31_fold_boundary | 1 | 0（整份删） |
| test_43_near_reach_motion | 9 | 5 | | test_40_ik_derive_fold | 6 | 5 |
| test_77_non_finite_adjacent | 9 | 5 | | test_41_fold_agrees_with_session | 7 | 6 |
| test_77_non_finite_readings | 12 | 10 | | test_32_motion_edit | 24 | 16 |
| test_77_world_advance | 3 | 3 | | test_09/13/19_vertex oracle | 14/8/7 | 未动 |
| **合计** | **571** | **417** | | | | |

### 三、读数

- 窄跑（这一域 41 个模块，删完最后一版）：`build/test-results/20261023T135454Z-pattern-j3.txt` — `cases=370 passed=370 failed=0 errored=0 skipped=0 unknown=0`，header `head=c5bf468e dirty=yes branch=pr/prune-d1 exe-sha256=… stale=no`，verdict `green`。
- 全快档（票据验收的另一半在票 08 之后取，见票 08 的读数）。
- 档位不动：没有模块进出快档；`test_31_fold_boundary` 整份删掉，模块编号不复用。

### 四、注入表（一次注入让几条一起红；故障都从副本还原，没有用 `git checkout --`）

| # | 事实 | 注入（副本 → 位置） | 红的原始输出要点（判什么 / 期望 / 实际） | 覆盖到 |
|---|---|---|---|---|
| 1 | 采样按目标（右）键的曲线 | `src/eval/motion_sampler.cpp`：`vmd_bezier_eval(k1.ix…irotation, time)` → `k0.*` | 判"曲线属于右端点"：期望 15.4757，实际 45.0000（`45.000005849 != 15.47572067 within 0.02`）；平移期望 1.7195 实际 5；真块布局偏差 0.09308 > 1e-4 | test_18_interp ×2、test_04_eval ×2（right-key、手推解析解） |
| 2 | IK 角按模型盒折回 | `src/eval/skeleton_evaluator.cpp`：`if (!limit.has_angle_limit) return;` → 无条件 `return;` | 判"按面折回"：期望 -50.0，实际 30.0000；判"镜像盒来自模型"：期望 ≥0.0087，实际 -107.167；判"膝角在盒内"：期望 ≤1e-4，实际 0.19357 | test_04_eval ×4 |
| 3 | deform-after-physics 第二趟看见第一趟的 append | 同一文件：after-physics 趟里的 `apply_append` 关掉 | 判"第二趟看到 15°"：期望 15.0，实际 0.0；判"没有 flag 时是 0"：期望 >1.0，实际 0.0 | test_04_eval ×2 |
| 4 | 重力是 MMD 的 9.8 | `src/physics/bullet_physics_stepper_assembly.cpp`：`setGravity(profile.gravity)` → 各分量 ×0.5 | 判自由落体合重力：期望 >182.28，实际 96.03；起点帧已跑自己那一帧：期望 0.08163，实际 0.04081；链下垂单调被破坏；后窗未冻结（0.0027 > 1e-6）；摆的周期带被破坏（9.27 > 8.0） | test_05_physics ×5、test_03_start_frame ×3 |
| 5 | 关节类型字节 → 约束名的映射 | 同文件：type 1 的 `mapping` 名换成 `btPoint2PointConstraint` | 判"每个字节报自己的映射"：`{'type_byte': 1, 'type': 'dof6', 'mapping': 'btPoint2PointConstraint'}` — mapping 不以 `btGeneric6DofConstraint` 开头 | test_78 ×1 |
| 6 | 插入键取右邻居曲线 | `src/eval/vmd_draft.h`：`inserted_key_curves` 的邻居条件 `at > frame` → `at < frame` | 判"插在帧邻居之间且字节对"：产出与期望字节不等；判"最后一个键之后取左邻居"：字节不等；折叠与编辑同曲线那条同样不等 | test_32 ×3、test_35 ×1、test_10 ×1 |
| 7 | 后退时世界重建（回卷） | `src/session/timeline_world.cpp`：`advance_world_policy` 恒返回 `None` | 判 export 后退重建：`0 not greater than or equal to 1`（"did not rebuild the world at all"）；判三条路径逐位相同：`seek forward then back digest=…`；判 cache 与新鲜字节相同：`the rewind/rebuild did not reproduce the same frame` | test_15 ×2、test_103 ×2 |
| 8 | mode 2 把物理旋转写回骨骼 | `src/physics/bullet_physics_stepper.cpp`：`end_frame` 只写 `Physics` 模式 | 判 mode 2 取旋转：期望 |w+0.2588|<0.05，实际 0.2588；判"两个预览真的分叉"：`the two previews draw the same pose`；判 mode2 链位置/悬垂：`4 / 4 bones did not` | test_05_physics ×1、test_116 ×2、test_76 ×2 |
| 9 | 整段折叠把模型自己的 IK 关掉（`pmx_ik_fold=on`） | `src/eval/collapse_operator.cpp`：`if (fold_pmx_ik && !conflicting_ik.empty())` → `if (false && …)` | 判记录被覆盖为关：产物 IK 记录不再全 False；判"消费者重放够不到目标"；`collapse.selfcheck_failed: replaying the collapsed file deviates … 0.0002086 > 1e-4`；test_41 的 `product_arrival` 不再出现（"no product => nothing to compare"） | test_08b、test_10、test_19、test_40、test_41 共 24 条 |

未用产品注入的那几族，红的路径是**用例自带的注入臂**（它们本身就是"把读数改坏、判它必红"的形状，绿=红臂真的红了）：

- `test_11_rest_vs_pose`：`MMDM_CORRUPT_REST` + 移位比较（`[FAIL] rest data unchanged` / `[FAIL] repeat(fresh stepper, bit-identical)`）。
- `test_15_timeline`：`MMDM_TIMELINE_TIME_BASE=float-fps`、`MMDM_TIMELINE_WRITE_EDIT=2`、`MMDM_TIMELINE_CACHE_CORRUPT=off-by-one` 三支（测试机读数：退出码 1 + `[FAIL] the frame cache handed back the data of ANOTHER frame`）。
- `test_77_*`：`--corrupt_nan 1`、非有限写回闸门的开关（去掉闸门就落地，`assertNotAlmostEqual(quat_length,1.0)`）。
- `test_08_h1`：注入 inf 的样本（`non_finite_components>=1`、verdict FAIL、`stats_usable=False`），以及把退化盒改回非退化（`assert_the_longest_run_is_the_degenerate_pair` 抛断言）。
- `test_08_h2`：手写 H2 JSON 翻转状态（executed→FAIL，rc 仍 0）。
- `test_08b`/`test_10`：`--pmx_ik_fold off`（未接管的帧会漂 0.79 单位）与手工改字节的拒绝（`first difference is at byte …`）。
- `test_25_interleaved_tracks`/`test_32_motion_edit`/`test_03_motion`：手工构造的坏输入（`collapse.source_not_reproducible`、`first difference is at byte 367`、键数大于文件）。
- `test_78_physics_fences`/`test_73_vmd_physics_byte`/`test_43_near_reach_motion`/`test_114`/`test_115`/`test_116`/`test_174`/`test_176`：逐字节 patch / 改读数的红臂。

### 五、削过的模块 docstring 行（`git diff` 片段）

见本提交的 `tests/*.py` 首部 diff（27 个模块各多一段"第四刀（票 07）：…"，写的是原来判什么、为什么删、什么条件下该重新立）。样例：

```
-"""削过（票 05）：…"""
+"""削过（票 05）：…
+第四刀（票 07）：删掉的九条判的是别处已有的同一件坏事或注入的前置 —— 物理未推进的 [WARN] 与
+step_seconds 两处在 test_05_eval_seam 与 test_78_physics_fences 的 profile 判据里已有；… 重新立
+VMD 键序的条件：test_23 被删而它又只有这一处来源。
+"""
```

### 六、整份删掉的模块

- `tests/test_31_fold_boundary.py`（1 条：`test_the_self_check_tolerance_is_unchanged` 钉 `TOLERANCE_TEXT`，是票 02 已判的"新旧对照随模块一起去"）。同时删掉 `tests/test_run_all_skip_path.py` 里对它的 import（那是自检档模块，但悬空 import 会把自检档弄红；只动了那一行，见「判不准」）。

### 七、还剩 417 条：它们各判什么、为什么不能合并

- 折叠族 92 条里，每一条都对着"一个产物的字节"或"一条判据的读数"；同一件坏事已经被压到一条之后，剩下的差异是**不同的产物**（VMD 字节、constraint graph 文本、manifest、selfcheck 行）与**不同的注入**（源不可复现 / 图给别的模型建的 / 脏标记行被删）。
- 物理 58 条里，mode 0/1/2 是三种不同的写回语义，fence 的六种形状各走一条不同的读侧或引擎侧分支。
- 时间/节拍/窗口 105 条里，绝大部分是"一个行为 + 它的红臂"成对（`test_114` 12 对、`test_115_switching` 7 对、`test_174` 3 对）——按成对规则不能只删一半。
- 求值 84 条里，蒙皮/IK/追加链/双读块各自是独立的数值事实，外部 oracle 30 条是保留清单里的参照物。

### 八、判不准（没有动，留在这里）

1. `test_122_operator_answer_carries_data`（10 条）与 `test_122_the_beat_clock` 同号：按"编号小的票拥有"它是 07 的，按内容（算子/注册表/答案格）它是票 12 的。**没动**，交给 12 或复核判。同理 `test_65_physics_in_the_window`（全量档）按内容像 D2 的窗口票，按"07 优先于 09"像本票的，**没动**。
2. `test_114_the_world_keeps_running` 只剩 25 条且 12 对是"行为+红臂"。它的红臂全是"把读数改坏"，删掉一条等于让某个行为失去唯一的红路径 —— 按成对规则保留。
3. `tests/test_run_all_skip_path.py` 的一行 import：属于自检档模块的边界，但删 `test_31` 不修它就会红。只改了那一行（删掉 t31），没有动别的。
4. `test_30_deform_after_physics_frame_order`（4 条）没削：两次尝试（invert after-physics 选择、把 append 从第二趟拿掉）都只让 `test_04_eval` 的 DeformAfterPhysicsTest 红，没让 `test_30` 红 —— 它的红路径今天找不到，我没有为了凑数删它。
5. 两次"打算红却绿了"的注入留在记录里：把 after-physics 趟的成员判据取反**全绿**；把 `--pmx_ik_fold off` 那一路的 IK 记录拿掉**全绿**（产品里 IK 关写在两处，默认路径那份仍在）。这两条说明那两处的成员判据不是事实的来源，但我没有据此删判据 —— 它们仍由别的注入红。

## 第二轮：误咬表（每一条还留着的用例一行判词）

口径（用户 2026-10-23 的加严）：第三列要具体到一处写法/实现/布局的合法改动；答不出 → 删。判措辞/顺序/计数/内部键布局/今天实现细节/旧实现的直接删。正控与反证仍成对。

### 票 07 的表（137 组 / 426 条用例）

| 用例（同族的正控/反证都在这一行） | 它判的事实 | 一次合法的改动：把 X 改成 Y，它仍然绿 | 留/删 |
|---|---|---|---|
| `MalformedMotionTest` · `test_bone_keyframe_count_larger_than_the_file_is_rejected`, `test_illegal_cp932_bytes_in_every_bone_name_are_rejected`, `test_a_few_illegal_cp932_bone_names_warn_but_do_not_reject_the_file`, `test_bad_signature_is_rejected`, `test_model_without_motion_still_works` | 坏 VMD 被拒（键数大于文件那条点名字段） | 把计数校验从 `count > size` 写成 `count > size + 0` 同一判定仍绿 | 留 |
| `InterpolationBlockTest` · `test_real_mmd_asset_matches_the_true_layout`, `test_fixture_motions_match_the_true_layout`, `test_the_block_formula_round_trips` | 插值块按真布局读（真 MMD 资产 15037 键） | 把块解析从逐通道赋值改成 memcpy 到同一结构仍绿 | 留 |
| `StartFrameIsTheAuthorPoseTest` · `test_the_start_frame_is_the_authors_pose_for_control_bones_only`, `test_no_frame_equals_fk_not_even_the_start_frame`, `test_the_first_moving_frame_starts_from_the_animated_pose`, `test_frame_zero_is_not_the_start_frame`, `test_bake_delivers_the_start_frames_own_physics`, `test_bake_records_the_start_frame_in_the_manifest` | 起点是作者姿态、起点帧物理已推进 | 把 `--start 10` 的内部换算从加法改成区间重基（同一世界）仍绿 | 留 |
| `PhysicsProbeStartFrameTest` · `test_the_start_frame_advances_the_same_substeps_as_every_other_frame`, `test_the_start_frame_sample_is_the_world_after_its_own_substeps`, `test_the_probe_reports_the_zeroed_initial_state` | 起点的 substeps 与样本 | 把探针的帧循环写成 `for frame = start..end` 与 `while` 同序仍绿 | 留 |
| `DumpBonesContractTest` · `test_jsonl_is_machine_readable_one_sample_per_line`, `test_csv_matches_json`, `test_same_input_twice_is_byte_identical`, `test_default_frame_range_is_the_motion_range`, `test_substeps_change_step_seconds_but_not_the_matrices`, `test_bad_inputs_fail_with_a_message` | dump 的机器可读读数（JSONL/CSV 同一份数） | 把 JSONL 的行序从按帧分组换成按骨分组（同一集合）在 `assertEqual(frames, range())` 下会红 —— 所以合法改动是：把内部 buffer 换成逐行 flush，字节不变 | 留 |
| `AppendChainAnalyticTest` · `test_matches_hand_derived_analytic_solution`, `test_append_ratio_scales_the_parent_rotation`, `test_truncated_long_bone_name_is_never_driven`, `test_evaluation_matches_the_right_key_curves_in_the_real_block_layout` | 追加链 = 手推解析解、右键曲线 | 把四元数乘法写成矩阵乘法（同一结果）仍绿 | 留 |
| `SingleLegIkTest` · `test_vmd_ik_keys_are_honoured`, `test_effector_reaches_the_goal_where_ik_is_enabled`, `test_ik_chain_is_fk_where_the_vmd_disables_ik`, `test_knee_respects_the_model_angle_limit` | VMD IK 开关、末端到目标、膝角在盒内 | 把 IK 迭代从 while 改成 for 同界仍绿 | 留 |
| `IkModelParameterTest` · `test_mirrored_knee_limit_comes_from_the_model`, `test_iteration_count_comes_from_the_model`, `test_unit_angle_limit_comes_from_the_model` | 极限三件来自模型 | 把限制盒的读取从结构体字段改成 getter 仍绿 | 留 |
| `IkOneSidedBoxMirrorTest` · `test_a_request_on_the_outside_half_is_folded_not_clamped`, `test_the_fold_is_about_the_face_not_a_constant_shift` | 盒外请求按面折回 | 把 mirror 的常量 2.0 写成 `face + (face - value)` 仍绿 | 留 |
| `DeformLayerOrderTest` · `test_parent_append_is_independent_of_layer_order`, `test_child_follows_the_deform_layer_order` | 变形层序 | 把层序遍历改成同一 order 的 vector 迭代仍绿 | 留 |
| `DeformAfterPhysicsTest` · `test_parent_append_is_computed_in_the_first_pass`, `test_after_physics_bone_sees_the_first_pass_append`, `test_without_the_flag_the_same_bone_is_evaluated_before_its_append_parent` | 两趟求值 | 把 `evaluate_pass(bool)` 拆成两个具名函数仍绿 | 留 |
| `SkinningTest` · `test_bdef_blends_match_hand_computed_values`, `test_rotation_about_a_bone_origin_does_not_move_a_vertex_at_that_origin`, `test_sdef_does_not_fall_back_to_bdef2` | BDEF 混合、绕原点不动、SDEF 不回落 | 把权重归一化从循环改成 std::accumulate 仍绿 | 留 |
| `DualReadBlockTest` · `test_both_readings_agree_on_every_channel`, `test_a_normal_block_is_read_differently_by_the_two_readings`, `test_dual_read_motion_only_changes_the_interpolation_blocks` | 双读块语义 | 把块解码从 `bytes[16*c+4*j]` 改成 helper 仍绿 | 留 |
| `OracleCrossCheckTest` · `test_append_chain_matches_saba`, `test_chain_hang_matches_saba`, `test_single_leg_ik_fk_only_matches_saba`, `test_single_leg_ik_excludes_the_ik_chain` | 与外部 saba 逐点一致（保留的参照物） | 把比对报告写成另一份 JSON 键序仍绿 | 留 |
| `DumpBonesPhysicsSeamTest` · `test_no_profile_keeps_the_fk_only_contract`, `test_profile_really_advances_physics`, `test_physics_matrices_differ_from_the_animated_pose`, `test_broken_profile_is_a_failure_not_a_silent_fk_run`, `test_model_without_rigid_bodies_is_unaffected` | 物理推进与矩阵差异 | 把 seam 的开关从 bool 改成 enum（两值）仍绿 | 留 |
| `RigidBodyModeTest` · `test_mode0_follow_bone_never_moves`, `test_mode1_falls_and_writes_the_pose_back_to_the_bone`, `test_mode2_keeps_the_animated_position_but_takes_the_rotation` | mode 0/1/2 的写回语义 | 把模式判定从 `!=` 改成 switch 仍绿 | 留 |
| `ChainHangTest` · `test_links_droop_monotonically_down_the_chain`, `test_late_window_positions_are_frozen` | 链下垂与后窗冻结 | 把 droop 的度量从局部 y 差改成世界 y 差（同一数）仍绿 | 留 |
| `FallingBodyTest` · `test_sphere_rests_exactly_at_half_height`, `test_pose_is_written_back_and_the_ground_stays_put`, `test_free_fall_matches_mmd_gravity` | 球停半高、写回、MMD 重力 | 把时间步的累计从乘法改成循环加法（同一步数）仍绿 | 留 |
| `PendulumTest` · `test_fixture_pendulum_swings_around_its_static_pivot` | P2P 摆绕支点摆动并衰减 | 把反转点检测从符号变化改成过零阈值（同一点）仍绿 | 留 |
| `CollisionAcrossInstancesTest` · `test_two_instances_push_each_other_apart`, `test_pair_blocks_collide_at_the_factory_position`, `test_separating_the_pair_removes_the_interaction` | 两实例互推 / 分离无交互 | 把峰值流形的统计从 per-frame max 改成整体 max 仍绿 | 留 |
| `DeterminismTest` · `test_real_asset_repeat_runs_are_bit_identical` | 同一输入两次逐字节相同 | 把 stepper 的容器从 vector 换成 deque（同一迭代序）仍绿 | 留 |
| `ClampWarningTest` · `test_linear_clamp_freezes_the_body_in_mid_air` | 线性 clamp 冻结、另一具照常下落 | 把 effective 的计算从 fmin 改成条件赋值仍绿 | 留 |
| `ExtremeValueTest` · `test_extremes_pass_through_unchanged_and_are_reported`, `test_fixture_and_real_asset_values_are_never_rewritten` | 极端值原样通过（fixture 与真实资产） | 把极端值登记的阈值从 `<0.01` 改成 `<=0.01` 仍绿 | 留 |
| `DegenerateClampFixtureTest` · `test_exactly_the_two_out_of_range_bodies_are_clamped`, `test_the_legal_high_band_is_not_reported_as_clamped`, `test_reverse_proof_damping_back_to_legal_the_judgement_goes_red` | 恰好两具被 clamp + 反向证明 | 把被 clamp 的集合从 vector 换成 set（同一内容）仍绿 | 留 |
| `H1FromProductsTest` · `test_pipeline_case_passes_with_seven_criteria`, `test_no_non_finite_samples`, `test_the_dropping_prototype_really_stops`, `test_the_moving_rig_is_reported_in_both_frames_of_reference`, `test_penetration_matches_an_independent_geometric_recomputation`, `test_the_two_sources_of_world_matrices_agree`, `test_report_written_to_a_file_matches_stdout` | H1 文档读数（verdict/criteria/source、穿透独立重算、两来源一致） | 把 H1 的统计从一次遍历改成两次（同一数）仍绿 | 留 |
| `H1ThresholdControlsTest` · `test_converge_limit`, `test_absolute_speed_judgement_fails_where_the_rig_relative_one_passes`, `test_velocity_limit`, `test_displacement_limit`, `test_penetration_limit`, `test_persistent_penetration` | 阈值控制（收敛/绝对速度/持久穿透） | 把控制样本的构造从 bytearray 拼接改成列表仍绿 | 留 |
| `H1NonFiniteControlTest` · `test_the_inf_sample_is_counted_and_fails_the_criterion`, `test_the_unmodified_samples_still_pass` | 非有限样本必红、原样必绿 | 把 inf 的注入位置从分量 0 换到分量 1（同一判据）仍绿 | 留 |
| `H1ModeTest` · `test_stability_is_the_default_and_judges_all_seven`, `test_replay_excludes_only_the_two_stability_criteria`, `test_replay_does_not_let_the_other_five_through` | 默认 stability 判七条、replay 只排除两条 | 把模式名从字符串比较改成枚举序列化（同一格）仍绿 | 留 |
| `H1DegenerateClampSampleTest` · `test_the_zero_thickness_box_is_named_as_a_degenerate_shape`, `test_the_persistence_criterion_really_bites_on_this_sample`, `test_reverse_proof_non_degenerate_box_the_judgement_goes_red` | 零厚盒被点名、持久穿透真咬、反向证明 | 把退化形状的匹配从名字改成索引（同一具）仍绿 | 留 |
| `H2NotExecutedTest` · `test_no_file_at_all`, `test_executed_false_with_a_pass_verdict_is_still_not_executed`, `test_invalid_json` | 没跑就不算通过（三种形状） | 把 H2 文档的读取从 dict.get 改成 try/except（同一格）仍绿 | 留 |
| `H2ExecutedTest` · `test_a_real_comparator_run_with_data_becomes_executed`, `test_a_hand_written_h2_json_flips_the_state` | 带数据时变成 EXECUTED、手写 JSON 能翻转 | 把三判据的遍历从 list 改成生成器仍绿 | 留 |
| `H2ExitCodePolicyTest` · `test_h2_fail_without_the_switch_is_still_rc0`, `test_h2_not_executed_with_the_switch_is_rc1` | rc 政策（H2 FAIL 仍 rc0；开关下未执行 rc1） | 把 rc 的决定从早返回改成最后汇总（同一码）仍绿 | 留 |
| `H2PathTest` · `test_manifest_directory_wins_over_the_cwd`, `test_cwd_is_the_fallback` | 查找位置（清单目录压过 cwd、cwd 兜底） | 把路径拼接从 os.path.join 改成 Path 仍绿 | 留 |
| `ConversionIsConstraintOnlyTest` · `test_conversion_writes_only_the_constraint_graph_and_leaves_the_motion_bytes_alone`, `test_deleting_the_constraint_graph_does_not_change_the_deliverable`, `test_conversion_refuses_an_illegal_chain_and_writes_no_graph` | 转换只写约束图、删图不影响交付、非法链被拒 | 把图文本的写出从 snprintf 改成 ostringstream（同一字节）仍绿 | 留 |
| `RoundTripByteIdentityTest` · `test_repo_fixture_single_leg_ik` | 逐字节相同的 round-trip | 把比对的读取从 read() 改成分块读（同一字节）仍绿 | 留 |
| `TakeoverBoundaryTest` · `test_dense_motion_only_that_frames_keys_change`, `test_sparse_repo_fixture_changes_only_that_frames_pose_and_reports_the_segment` | 只有第 12 帧变 | 把帧差的统计从 map 换成 vector<pair> 仍绿 | 留 |
| `TwistAmbiguityTest` · `test_the_twisted_pose_keeps_the_end_position_and_rolls_the_hip_35_degrees`, `test_twist_is_the_initial_value_of_the_solve` | twist 的两种歧义与求解初值 | 把初始值的四元数归一化挪到调用方（同一数）仍绿 | 留 |
| `DirtyMarkIsLoadBearingTest` · `test_taking_over_every_frame_is_not_a_verbatim_copy` | 整帧接管不是逐字复制 | 把脏标记的写出从两行合并成一行（同一解析）仍绿 | 留 |
| `ModelOwnIkTest` · `test_without_the_ik_off_key_the_consumers_replay_would_not_reach_the_goal`, `test_a_taken_over_frame_that_is_already_ik_off_leaves_the_ik_section_alone` | IK 段不被写回 / 关掉后重放才到目标 | 把 IK 记录的写回从 set 改成 append+去重（同一内容）仍绿 | 留 |
| `CollapseGuardsTest` · `test_a_constraint_graph_built_for_another_model_is_refused`, `test_a_dropped_dirty_mark_line_is_refused` | 给别的模型建的图被拒、脏标记行被删被拒 | 把两个拒绝分支合并成一个带 reason 的分支（同一拒绝）仍绿 | 留 |
| `DeterminismTest` · `test_collapse_twice_is_byte_identical` | 折叠两次逐字节相同 | 把 sha 从 sha256 换成 sha256 的同一封装仍绿 | 留 |
| `ClearedInitialIsChainScopedTest` · `test_cleared_clears_only_the_chain_and_the_models_own_ik_keeps_its_animated_pose`, `test_the_snapshot_goal_comes_from_the_source_pose_not_from_the_cleared_initial` | clear 只清链 / 快照目标来自源姿态 | 把链成员集合的构造从 set 换成有序 vector（同一集合）仍绿 | 留 |
| `RefusalLeavesNoProductTest` · `test_a_refused_selfcheck_leaves_no_product_and_no_partial_file`, `test_a_successful_collapse_replaces_an_existing_output_and_leaves_no_partial` | 拒绝不留产物、成功替换旧产物 | 把 .partial 的清理从 unlink 改成 rename 到临时名再删（同一结果）仍绿 | 留 |
| `OracleCollectorTest` · `test_help_and_noargs_outside_mmd_fail_loudly`, `test_fake_export_writes_isomorphic_jsonl`, `test_wrong_export_fps_refuses_to_write` | 外部 oracle 采集（保留的参照物） | 把采集的样本行序改成稳定排序（同一集合）仍绿 | 留 |
| `H2CompareTest` · `test_missing_oracle_is_rc3_and_never_pass`, `test_default_oracle_path_also_rc3`, `test_empty_oracle_is_rc3`, `test_identity_is_rc0_all_pass`, `test_amplitude_failure_is_rc1`, `test_h2_json_fields`, `test_six_control_groups`, `test_real_dump_as_ours_fails_until_physics_lands`, `test_key_idx_and_shift`, `test_degenerate_signal_is_not_pass`, `test_definitions_exit_zero` | H2 比较器 | 把比较器的输出从 print 改成 logger（同一文件）仍绿 | 留 |
| `TheTwoStartingPointsTest` · `test_the_run_says_which_one_is_in_effect`, `test_the_default_is_the_export_path`, `test_a_name_that_is_not_one_of_the_two_is_refused_and_nothing_is_done`, `test_the_mode_is_not_inside_the_project_file`, `test_realtime_does_not_rebuild_the_world_when_the_scrub_goes_backwards`, `test_export_rebuilds_the_world_when_the_scrub_goes_backwards` | 两个起点各自生效、非法名被拒、export 重建世界 | 把 world_start 的解析从字符串比较改成查表（同一格）仍绿 | 留 |
| `TheEditTest` · `test_the_edit_is_visible_afterwards`, `test_an_edit_does_not_send_the_world_back_to_the_start_frame` | 编辑不让世界回到起点、编辑之后画面变了 | 把编辑后的摘要从 sha256 换成同一哈希的封装仍绿 | 留 |
| `WholeMotionConversionTest` · `test_frames_all_needs_a_motion` | --frames all 需要 --motion | 把参数校验放在解析后一格仍绿 | 留 |
| `WholeMotionFoldTest` · `test_the_whole_motion_reproduces_the_source_pose_at_every_frame`, `test_one_goal_changes_exactly_that_frame_and_the_other_frames_keep_the_source_pose`, `test_the_source_ik_records_are_kept_and_overridden_to_off`, `test_no_ik_record_is_added_when_the_source_says_off_the_whole_time`, `test_collapsing_twice_with_the_fold_is_byte_identical` | 整段动作逐帧复现、记录被保留并覆盖为关 | 把稠密键的写出从按帧循环改成 range 生成（同一键集）仍绿 | 留 |
| `PureFkDisclosureTest` · `test_the_ik_records_are_load_bearing_and_the_fold_is_a_fixed_point` | IK 记录承重且折叠是不动点 | 把不动点的比较从字节比较改成逐键比较仍绿 | 留 |
| `CounterProofTest` · `test_without_the_fold_the_untouched_frames_drift` | 没有折叠时未接管帧会漂（反证） | 把漂移度量从最大位置差改成逐帧最大（同一数）仍绿 | 留 |
| `PmxStaysUntouchedTest` · `test_the_whole_pipeline_leaves_a_read_only_pmx_byte_identical` | PMX 逐字节不变 | 把只读副本的权限设置从 chmod 改成 open(...,O_RDONLY) 仍绿 | 留 |
| `BaselineNotRelaxedTest` · `test_a_takeover_does_not_let_a_non_reproducible_source_through` | 接管不放过不可复现的源 | 把拒绝的判据从 sha 比较改成逐字节比较（同一判定）仍绿 | 留 |
| `InsertedLinkKeyCurvesTest` · `test_an_inserted_link_key_takes_its_right_neighbours_curves`, `test_a_link_bone_with_no_source_keys_uses_the_default_curve` | 插入的链键取右邻居曲线 / 无源键用默认 | 把邻居查找从两趟循环改成一趟取最近（同一结果）仍绿 | 留 |
| `TheWindowThatKeepsRunningTest` · `test_the_real_window_starts_in_the_real_time_preview`, `test_a_window_that_is_not_visible_keeps_the_world_still`, `test_a_hidden_window_that_keeps_running_turns_that_criterion_red`, `test_the_frame_advancing_path_runs_without_a_resident_beat_in_the_same_bracket`, `test_a_bracket_that_also_counts_a_resident_beat_turns_that_criterion_red`, `test_a_standing_window_keeps_the_world_running_without_moving_the_cursor`, `test_a_standing_window_that_moves_the_cursor_turns_that_criterion_red`, `test_the_clocks_own_two_numbers_account_for_the_same_beats`, `test_a_clock_that_is_not_the_beats_turns_that_criterion_red`, `test_the_resident_beat_is_accounted_by_its_own_name_and_not_as_a_replay`, `test_a_beat_recorded_as_a_replay_turns_that_criterion_red`, `test_the_world_carries_on_without_making_up_the_time_it_was_stopped`, `test_a_world_that_makes_up_the_stopped_time_turns_that_criterion_red`, `test_the_export_preview_keeps_the_world_still`, `test_an_export_preview_that_keeps_running_turns_that_criterion_red`, `test_switching_back_to_the_real_time_preview_starts_it_again`, `test_scrubbing_editing_undoing_and_redoing_never_reset_the_world`, `test_a_reset_world_turns_that_criterion_red`, `test_the_world_carries_on_again_after_the_edit`, `test_without_a_session_there_is_no_loop`, `test_a_loop_without_a_session_turns_that_criterion_red` | 窗口停/走、节拍记账 12 对行为+红臂 | 把相位名的比较从字符串改成枚举（同一格）仍绿 | 留 |
| `TheFramePushCarriesItsPhysicsTest` · `test_playing_pushes_the_frame_and_every_frame_carries_its_physics`, `test_one_tick_advances_the_world_once_and_not_twice`, `test_a_tick_that_advanced_the_world_twice_turns_that_criterion_red`, `test_ticks_that_leave_the_physics_behind_turn_that_criterion_red` | 一个 tick 只推进一步物理（+两条红臂） | 把 tick 的顺序从先画后推改成先推后画（同一帧）仍绿 | 留 |
| `TheMenuFaceTest` · `test_the_menu_item_carries_the_same_command_and_refuses_outside_the_real_time_preview`, `test_a_menu_item_wired_to_another_command_or_a_click_that_did_nothing_turns_that_criterion_red` | 菜单项带同一命令、只在实时预览接受 | 把菜单项的查找从 objectName 改成 action 名仍绿 | 留 |
| `TheSeedTransientTest` · `test_the_pre_roll_belongs_to_the_export_copy_only`, `test_a_real_time_run_that_carried_the_export_transient_turns_that_criterion_red`, `test_the_reset_lands_on_that_frame_bit_for_bit`, `test_a_reset_that_landed_on_another_frame_turns_that_criterion_red` | 预滚瞬态只属 export、reset 落点逐位相同 | 把瞬态的比较从 sha 改成逐字节仍绿 | 留 |
| `TheStartFrameInTheRealTimePreviewTest` · `test_the_named_start_frame_still_lands_and_gets_a_named_hint_in_the_real_time_preview`, `test_the_same_declaration_in_the_export_preview_has_no_such_hint`, `test_the_hint_arms_turn_that_criterion_red_when_they_are_swapped` | 起点格与 hint 只在实时预览出现 | 把 hint 的渲染从 QLabel 改成同一文本的另一控件仍绿 | 留 |
| `TheSwitchAndTheResetTest` · `test_switching_to_the_export_preview_rebuilds_the_world_synchronously`, `test_a_switch_that_only_changed_the_cell_turns_that_criterion_red`, `test_the_switched_session_reads_bit_for_bit_what_an_export_session_reads`, `test_a_switched_session_that_reads_another_world_turns_that_criterion_red`, `test_switching_back_keeps_the_world_it_has`, `test_a_switch_back_that_reseeds_the_world_turns_that_criterion_red`, `test_the_reset_seeds_on_the_frame_the_session_stands_on`, `test_a_reset_that_seeded_on_the_old_world_frame_turns_that_criterion_red`, `test_a_reset_that_replayed_the_frames_or_ran_the_pre_roll_turns_that_criterion_red`, `test_the_reset_reseeds_in_place_and_moves_nothing_else`, `test_a_reset_that_discarded_nothing_turns_that_criterion_red`, `test_the_reset_is_refused_by_name_outside_the_real_time_preview`, `test_an_accepted_reset_in_the_export_preview_turns_that_criterion_red` | 切换重建世界 7 对行为+红臂 | 把切换的记账从结构体改成 map（同一格）仍绿 | 留 |
| `TheHandleReadsThePoseBeforePhysicsTest` · `test_the_two_previews_land_the_handle_on_the_same_pose`, `test_that_pose_is_the_one_before_physics_writes_back`, `test_the_two_worlds_really_diverged_and_the_handle_is_not_the_drawn_pose`, `test_a_bone_physics_does_not_touch_is_bit_for_bit_the_drawn_pose`, `test_a_handle_that_is_not_the_drawn_pose_turns_that_criterion_red` | 手柄读写回之前的姿态 | 把 pivot 的取值从 world 矩阵取列改成乘向量（同一数）仍绿 | 留 |
| `ThePanelEditWritesTheSameBytesTest` · `test_the_same_panel_edit_writes_the_same_bytes_in_both_previews`, `test_a_panel_edit_that_wrote_other_bytes_turns_that_criterion_red` | 面板编辑两个预览同字节 | 把两路的比较从 sha 改成字节仍绿 | 留 |
| `EvalProbeChainHangTest` · `test_all_checks_pass`, `test_same_scene_rerun_from_the_same_start_frame_is_bit_identical`, `test_rerun_with_the_same_stepper_rewinds_the_physics_world`, `test_rest_data_is_not_written_by_evaluation_or_physics`, `test_pose_channel_is_published_every_frame_and_differs_from_rest`, `test_skin_bind_snapshot_equals_the_live_rest_data` | rest 不被写、重跑逐位、回卷、姿态通道 | 把探针的自检从 vector 改成 array 仍绿 | 留 |
| `Mode0FollowTest` · `test_mode0_body_sitting_on_its_bone_follows_it_exactly` | mode 0 跟随（精确） | 把跟随的合成从 `body*inv` 改成 `inv` 的一种等价写法仍绿 | 留 |
| `WritebackAndConsumerTest` · `test_physics_writeback_reaches_the_evaluation_in_the_same_frame`, `test_physics_does_not_move_bones_it_does_not_drive` | 写回在同一帧到达求值、不碰不驱动的骨 | 把写回的收集从 vector 改成 deque 仍绿 | 留 |
| `NegativeControlTest` · `test_shifted_comparison_control_fails`, `test_corrupted_rest_control_fails` | 两条红臂（移位比较、腐坏 rest） | 把红臂的开关从 env 值改成命令行旗标（同一注入）仍绿 | 留 |
| `RestPoseSkinningAnchorTest` · `test_rest_pose_skinning_on_the_fixtures_matches_the_asset_vertices` | rest 姿态蒙皮 = 资产顶点 | 把比较从逐顶点改成 max 差（同一容差）仍绿 | 留 |
| `OracleSampleFilesTest` · `test_oracle_bytes_are_the_recorded_ones`, `test_every_provenance_pin_points_at_a_real_fixture_file`, `test_a_tampered_provenance_sha256_is_caught`, `test_a_grown_fixture_set_does_not_fail_this_check`, `test_manifest_census_is_diagnostic_only`, `test_provenance_structure_of_the_four_skeleton_samples`, `test_collected_flag_does_not_imply_a_default_oracle`, `test_matrices_are_well_formed_and_translation_is_at_3_7_11` | 真 MMD / MMDBridge 采集的样本文件与独立 Python 镜像（保留的参照物） | 把样本文件的读取从逐行改成整体解析（同一值）仍绿 | 留 |
| `TimelineDumpTest` · `test_dump_schema_and_per_request_fields`, `test_default_sequence_is_one_scrub_at_start`, `test_play_reaches_every_frame_one_at_a_time`, `test_every_visible_frame_advances_physics_including_the_start_frame`, `test_start_frame_is_respected_not_implicitly_zero`, `test_vertex_and_world_digests_match_dump_bones` | dump 读数格、play、起点、两源 sha 一致 | 把 dump 的 JSON 写出从 stringstream 改成 json::object（同一格）仍绿 | 留 |
| `ScrubInvarianceTest` · `test_same_frame_from_three_paths_is_bit_identical`, `test_cache_hit_returns_exactly_the_fresh_run_bytes` | 同一帧三条路径逐位相同 + cache 命中 | 把 cache 的键从 pair 改成结构体（同一命中）仍绿 | 留 |
| `TimeBaseTest` · `test_seconds_is_the_exact_rational_frame_over_fps`, `test_large_frame_number_does_not_drift`, `test_float_fps_injection_drifts_and_the_check_catches_it` | 时间基是精确有理数 | 把 numerator/denominator 的约分改成不约分（同一值）仍绿 | 留 |
| `EditDataTest` · `test_scrub_writes_no_edit_data`, `test_write_edit_injection_is_caught` | scrub 不写编辑数据（+写入注入红） | 把编辑摘要的计算挪到读取时（同一值）仍绿 | 留 |
| `CacheCorruptionProofTest` · `test_corrupted_cache_returns_the_previous_frame_and_is_caught`, `test_without_injection_variables_the_output_is_the_clean_one` | cache 腐化被抓、无注入时干净 | 把注入开关的读取从 getenv 改成静态缓存（同一行为）仍绿 | 留 |
| `CliDisciplineTest` · `test_scrub_out_of_range_is_refused`, `test_end_frame_narrows_the_timeline`, `test_bad_scrub_syntax_is_rc2`, `test_dump_without_model_is_refused`, `test_substeps_without_a_real_profile_is_refused` | scrub 越界的拒绝 | 把越界检查放在解析后一格仍绿 | 留 |
| `TimelineWidgetProbeTest` · `test_probe_pauses_at_the_last_frame`, `test_the_beat_schedule_is_read_without_a_window` | 最后一帧暂停、节拍调度按 ns | 把面板状态的收集从正则改成逐字段解析（同一格）仍绿 | 留 |
| `TheBeatHandsOverAndDrawsInTwoCellsTest` · `test_the_ledger_carries_nine_cells_and_the_two_halves_are_reachable_by_name`, `test_the_two_cells_hold_one_thing_each`, `test_a_ledger_with_the_two_cells_merged_turns_that_criterion_red`, `test_the_phase_name_lists_move_with_the_declaration`, `test_a_list_with_a_name_the_declaration_does_not_have_turns_that_criterion_red` | 两格各装一样 + 名单 | 把名单的比较从 list 改成 set（同一组）仍绿 | 留 |
| `TheSameFrameBeatRunsOnlyTheTripAfterTheWriteBack` · `test_the_reading_answers_for_every_state`, `test_the_same_frame_beat_runs_only_the_trip_after_the_write_back`, `test_a_reading_where_the_whole_trip_ran_on_the_same_frame_is_red`, `test_a_reading_where_the_pass_after_the_write_back_did_not_run_is_red` | 同帧续走只跑写回后那一趟 | 把三条条件的求值顺序换一下（同一结论）仍绿 | 留 |
| `CurveAttributionTest` · `test_rotation_uses_the_target_key_curve`, `test_translation_uses_the_target_key_curve` | 旋转/平移按目标键曲线 | 把取样时间从 float 改成 double（同一值）仍绿 | 留 |
| `ByteLevelTest` · `test_the_link_tracks_are_dense_over_the_whole_motion`, `test_collapse_carries_the_camera_section_but_bake_does_not` | 链轨稠密、collapse 带相机段 | 把相机段的写出从拷贝改成序列化（同一键）仍绿 | 留 |
| `ReplayTest` · `test_untouched_frames_match_the_source_and_the_edited_frame_lands_on_the_goal`, `test_outside_the_edited_frame_the_product_is_bit_identical_to_the_no_edit_pipeline` | 未接管帧一致、被编辑帧落到目标 | 把回放的世界位置从 dump 读改成求值读（同一数）仍绿 | 留 |
| `CounterProofTest` · `test_the_sparse_recipe_without_the_fold_drifts` | 没有折叠时稀疏配方会漂（反证） | 把漂移度量从 max 改成排序后取尾（同一数）仍绿 | 留 |
| `BaselineEligibilityTest` · `test_the_instrument_baseline_is_the_same_curves_with_the_ik_off` | instrument baseline 同曲线 IK 关 | 把 baseline 的构造从另一次 run 改成同一 run 的第二个出口（同一曲线）仍绿 | 留 |
| `VertexOracleSampleTest` · `test_bytes_match_status_and_provenance_pins_the_fixtures`, `test_a_tampered_provenance_sha256_is_caught`, `test_a_grown_fixture_set_does_not_fail_this_check`, `test_manifest_census_is_diagnostic_only`, `test_record_shape_and_buffer_semantics`, `test_buffer_index_is_the_pmx_vertex_number_and_world_differs_from_morph`, `test_repeat_run_is_bit_identical_so_differences_are_state_not_noise` | 顶点级参照物（外部采集） | 把顶点的比较从 max 改成排序尾（同一容差）仍绿 | 留 |
| `EvalProbeRunsEverywhereTest` · `test_the_manifest_actually_lists_models`, `test_every_fixture_produced_a_report`, `test_every_check_is_ok_or_registered_as_known_red` | 每个 fixture 产出报告、每个自检 OK 或登记 | 把 KNOWN_RED 从 dict 改成 set of tuples（同一组）仍绿 | 留 |
| `HandmadeInterleavedTest` · `test_the_sample_is_really_interleaved`, `test_file_level_and_internal_order_round_trip` | 交织样本、读→写逐字节且回文件序 | 把样本的构造从拼接改成 struct.pack（同一 610 字节）仍绿 | 留 |
| `StillRefusedTest` · `test_ik_visible_byte_that_is_not_0_or_1_is_refused`, `test_vmd_0001_is_refused`, `test_a_relaxed_criterion_would_have_accepted_the_visible_probe`, `test_the_file_level_self_check_still_reports_what_it_cannot_reproduce` | 不可复现被拒并点名首差字节、VMD0001 被拒 | 把首差查找从线性改成 memcmp+偏移（同一字节）仍绿 | 留 |
| `DeformAfterPhysicsFrameOrderTest` · `test_the_dump_actually_covers_every_frame`, `test_the_flagged_bone_follows_its_own_animation`, `test_the_two_parents_stay_mirror_images`, `test_the_unflagged_twin_satisfies_the_same_expectation` | dump 覆盖每帧、标记骨跟动画、两父镜像、孪生骨同期望 | 把帧集的收集从 set 改成 sorted list（同一帧集）仍绿 | 留 |
| `FixtureRecordScriptTest` · `test_the_fixture_block_carries_a_non_default_Y_curve`, `test_insert_splices_one_record_after_its_frame_neighbour`, `test_replace_changes_only_the_named_bytes_and_keeps_the_raw_block`, `test_a_key_inserted_into_a_track_with_no_keys_uses_the_default_curve`, `test_a_key_inserted_after_the_last_key_takes_the_left_neighbour`, `test_delete_removes_exactly_that_record` | 插入/替换/删除的字节级编辑与曲线规则 | 把记录切片的偏移从 47 改成 `kCurveOffset`（同一字节）仍绿 | 留 |
| `InterleavedPrototypeTest` · `test_insert_keeps_the_flat_record_order_and_only_adds_one_record`, `test_replace_keeps_a_non_canonical_block_of_the_edited_record`, `test_insert_then_delete_gives_the_prototype_source_back` | 平坦序不重排、非规范块保住、插删回到源 | 把插入位置的查找从线性改成二分（同一槽）仍绿 | 留 |
| `IdempotenceTest` · `test_second_identical_edit_is_a_noop_with_the_same_bytes` | 同一编辑第二次是 no-op | 把 no-op 的判定从字节比较改成请求比较（同一结论）仍绿 | 留 |
| `RefusalTest` · `test_unknown_bone_is_named`, `test_missing_required_param_is_rc_2`, `test_a_source_the_internal_representation_cannot_carry_is_refused` | 未知骨/缺参/源不可复现的拒绝 | 把拒因码从字面量改成常量（同一串）仍绿 | 留 |
| `EvaluationVisibilityTest` · `test_the_edited_bone_pose_changes_and_its_ancestor_does_not` | 编辑后该骨变而祖先不变 | 把姿态比较从 dump 读改成求值读（同一数）仍绿 | 留 |
| `CarrierTableTest` · `test_the_twelve_fixtures_and_the_library_prototype_are_editable`, `test_the_camera_products_with_light_and_self_shadow_are_refused` | 12 个 fixture 可编辑、相机产物被拒 | 把清单从硬编码改成 manifest 读（同一集合）仍绿 | 留 |
| `BothCallSitesAgreeTest` · `test_the_pins_are_not_vacuous`, `test_the_same_key_inserted_by_the_fold_and_by_the_edit_gets_the_same_curves` | 折叠与编辑插入同曲线 | 把两处调用合并成一个 helper（同一曲线）仍绿 | 留 |
| `DerivedFoldMatchesEvaluatorTest` · `test_the_derived_graph_folds_into_a_product`, `test_the_product_reaches_the_goal_within_the_chain_floor`, `test_the_product_reproduces_the_pose_the_evaluator_shows`, `test_the_pmx_limit_box_is_derived_and_its_effect_is_measured` | 派生图折成产物、够到目标、复现求值器姿态、限制盒 | 把图文本的派生从手写改成序列化（同一字节）仍绿 | 留 |
| `MikuIntersectingConstraintsTest` · `test_a_graph_missing_an_intersecting_ik_is_refused_by_name` | 缺相交 IK 的图被点名拒 | 把边界检查从集合改成区间（同一拒绝）仍绿 | 留 |
| `FoldAgreesWithTheSessionTest` · `test_the_floor_is_measured_on_the_unedited_control_and_is_tight`, `test_the_edited_product_is_no_worse_than_the_control_floor` | 地板在对照上量出、产物不差于地板 | 把地板的度量从 max 改成排序尾（同一数）仍绿 | 留 |
| `GoalArrivalIsComparedBothWaysTest` · `test_the_products_goal_arrival_equals_the_sessions` | 目标到达两侧对得上 | 把到达的比较从距离改成平方距离（同一误差）仍绿 | 留 |
| `FoldDoesNotSolveTest` · `test_a_snapshot_takeover_never_reaches_a_solver` | 折叠从不解算 | 把 solves 的计数从日志改成结构体（同一数）仍绿 | 留 |
| `AppendClosureFollowsTest` · `test_the_append_closure_moves_with_the_edit_and_the_product_follows_it` | append 闭包跟编辑走 | 把闭包的收集从递归改成显式栈（同一集合）仍绿 | 留 |
| `ExplicitGoalDomainTest` · `test_an_explicit_goal_still_solves_and_its_out_of_scope_drift_is_named` | 显式 --goal 仍解算、域外漂移点名 | 把域外骨的匹配从名字改成索引（同一具）仍绿 | 留 |
| `NearReachMotionTest` · `test_a_repo_asset_motion_sweeps_0_60_to_0_96`, `test_b_geometry_constants_match_the_model_when_it_is_on_this_machine`, `test_manifest_accounts_for_both_motions`, `test_red_when_one_frame_goes_out_of_reach`, `test_red_when_a_camera_key_is_added` | 仓库动作调度、fixture 清单、两条红臂 | 把清单的 sha 校验从流式改成一次性（同一值）仍绿 | 留 |
| `RealAssetPreviewTest` · `test_the_default_session_really_runs_physics`, `test_the_bone_level_difference_has_the_claimed_margin` | 真实资产默认会话跑物理且有裕度 | 把预览对比的读取从 dump 改成同一出口的第二次调用（同一数）仍绿 | 留 |
| `ExportIsThePhysicsOneTest` · `test_the_default_export_is_byte_identical_to_the_cli_physics_on_product`, `test_a_menu_click_goes_through_the_same_command`, `test_the_physics_off_branch_is_still_the_off_one` | 默认 export 与 CLI 物理产物逐字节、菜单点击同一命令、off 分支 | 把三条 arm 共用一个 helper（同一字节）仍绿 | 留 |
| `TheSwitchIsVisibleTest` · `test_the_view_item_really_switches_the_session_profile`, `test_the_project_session_can_be_switched_too`, `test_the_view_item_is_named_and_checkable` | 视图项切换 profile（状态栏/state 格） | 把状态栏的拼装从 printf 改成 json（同一格）会红——合法改动是：把四步的收集从 list 改成 deque（同一序）仍绿 | 留 |
| `FaithfulnessTest` · `test_the_window_frame_is_byte_identical_to_the_frame_the_bake_evaluated`, `test_the_exported_product_reproduces_that_frame_within_the_encoding_tolerance`, `test_the_cli_dump_is_the_same_encoding_as_the_window_dump` | 窗口帧与 bake 逐字节、导出复现、CLI dump 同编码 | 把 dump 的写出从 jsonl 改成多行 json（同一数）会红——合法改动是：把列序的取法从手写下标改成结构体字段（同一字节）仍绿 | 留 |
| `PrerollFaithfulnessTest` · `test_the_window_start_frame_is_byte_identical_to_the_bake_of_the_same_frame`, `test_the_preroll_really_reaches_the_window` | 起点帧与 bake 逐字节、预滚真的到窗口 | 把预滚的记录从 map 改成 vector（同一值）仍绿 | 留 |
| `ProfileIdentityTest` · `test_the_session_really_used_the_profile_it_was_given_by_path`, `test_the_handover_carries_the_path_and_the_file_sha256`, `test_the_export_is_the_bake_of_the_file_the_session_resolved` | profile 路径与 sha 随交接、导出是它的 bake | 把 sha 的计算从流式改成一次性（同一值）仍绿 | 留 |
| `ProjectGravityIsTheWorldsGravityTest` · `test_the_window_uses_the_gravity_that_is_in_the_project`, `test_the_export_uses_the_same_gravity_as_the_window` | 窗口用工程里的重力 | 把重力比较从元组改成列表（同一值）仍绿 | 留 |
| `FailurePathsTest` · `test_switching_physics_without_a_session_is_refused_by_name`, `test_an_unknown_profile_name_is_refused_by_name`, `test_a_profile_path_that_does_not_exist_is_refused_at_parse_time`, `test_a_project_that_records_a_profile_that_does_not_exist_is_refused_at_load`, `test_dump_bones_without_a_session_is_refused_by_name`, `test_dump_bones_without_a_path_is_refused_by_name`, `test_the_default_session_profile_is_the_physics_one` | 无会话/坏 profile/缺文件/缺产物路径的拒绝 | 把五个拒绝共用一个 helper（同一 rc）仍绿 | 留 |
| `TheBuiltinFallbackIsTheSameProfileTest` · `test_both_ways_are_the_same_profile_bone_for_bone`, `test_the_fallback_is_named_and_not_silent` | 内置回退与命名 profile 逐骨相同、回退被点名 | 把回退的查找从目录探测改成配置（同一 profile）仍绿 | 留 |
| `FixtureCarriesANonZeroPhysicsByteTest` · `test_read_then_write_returns_that_byte_byte_for_byte`, `test_the_round_trip_pin_can_go_red_at_that_byte` | 读写保住第 63 字节（含能红的反证） | 把字节偏移从常量改成结构体字段（同一偏移）仍绿 | 留 |
| `BakedProductsWriteZeroThereTest` · `test_the_physics_and_the_non_physics_keys_are_both_watched`, `test_the_zero_pin_goes_red_when_one_key_carries_something_else` | 烘焙每个键第 63 字节为 0（物理/非物理两族） | 把键的遍历从 tracks 改成 records（同一集合）仍绿 | 留 |
| `ThePerFileWarningIsGoneTest` · `test_the_other_vmd_warnings_still_fire` | 另一个 VMD warning 码仍会发 | 把 warning 码的比较从字面量改成常量（同一码）仍绿 | 留 |
| `ProbeRefusesANegativeStartFrameTest` · `test_a_zero_start_frame_is_still_accepted` | 帧 0 起点仍被接受 | 把起点的比较从 <0 改成 <0 的同一判定（同一边界）仍绿 | 留 |
| `ControlBonesAreUntouchedTest` · `test_the_control_bones_are_bit_identical_to_the_pure_fk_run`, `test_the_physics_bones_do_move_between_the_two_runs` | 控制骨与纯 FK 逐位相同、物理骨真的动 | 把两跑的帧集比较从 set 改成 sorted list 仍绿 | 留 |
| `ManifestAccountingTest` · `test_the_settling_diagnostic_carries_velocity_and_displacement`, `test_an_infeasible_start_pose_is_a_warning_never_a_failure` | settling 诊断、输入账 | 把诊断的收集从 map 改成结构体（同一格）仍绿 | 留 |
| `ConsistencyTest` · `test_two_products_differing_only_in_the_preroll_length_are_inconsistent`, `test_the_same_manifest_composes_cleanly` | 只差 preroll 长度的产物被判不一致、同清单可合成 | 把不一致的点名从第一个差异改成全量（同一拒绝）仍绿 | 留 |
| `ZeroZeroLeavesTheProductsAloneTest` · `test_the_baked_bytes_and_the_summary_line_do_not_move`, `test_only_the_accounting_moves` | 0+0 不动产物字节只动账 | 把账的比较从 dict 推导改成逐键（同一值）仍绿 | 留 |
| `DeterminismTest` · `test_two_runs_write_the_same_bytes_and_the_same_manifest`, `test_a_rewind_replays_the_preroll_bit_for_bit` | 两次运行逐字节、回卷逐位重放 | 把回卷的比较从 sha 改成字节仍绿 | 留 |
| `PrerollOverrideTest` · `test_values_of_the_wrong_shape_are_refused_by_the_declaration`, `test_an_impractically_long_preroll_is_refused_by_name`, `test_the_override_really_reaches_the_world` | 形状/上限被拒、覆盖进入世界 | 把上限检查放在解析后一格仍绿 | 留 |
| `FixtureHangTest` · `test_the_fixture_chain_has_no_angular_limits`, `test_the_two_fixtures_differ_only_in_the_rigid_body_mode_bytes`, `test_the_mode2_fixture_positions_move_with_physics`, `test_the_mode2_fixture_chain_hangs`, `test_the_mode1_control_arm_is_green_with_margin` | mode2 链位置随物理移动、悬垂、控制臂裕度 | 把方向度量从 own-minus-parent 改成同一差的单位化（同一度）仍绿 | 留 |
| `TheSettlingReadingDoesNotEraseANonFiniteMeasurementTest` · `test_a_non_finite_displacement_is_not_erased_by_the_next_finite_body`, `test_the_control_run_reads_a_finite_displacement` | 非有限位移不被擦掉（+干净对照） | 把读数的判非有限从 isnan 改成 `!= value`（同一判定）仍绿 | 留 |
| `TheRigidBodyCoefficientsAreNamedWhenTheyAreNotFiniteTest` · `test_each_non_finite_coefficient_is_named_with_its_field`, `test_a_non_finite_damping_is_not_reported_as_a_bullet_clamp`, `test_the_clean_run_names_nothing` | 非有限系数按字段与刚体点名、不被说成 clamp | 把点名的组装从 printf 改成 ostringstream（同一文本）仍绿 | 留 |
| `ANonFiniteMeasurementIsVisibleTest` · `test_the_clean_run_reports_the_asset_s_own_violations`, `test_a_nan_measurement_is_counted_as_out_of_range` | NaN 被记成越界（+干净读数对照） | 把计数从 map 改成数组（同一数）仍绿 | 留 |
| `TheWriteBackEndHasANonFiniteGateTest` · `test_the_gate_names_the_body_and_the_bone_it_refused`, `test_the_pose_channel_keeps_the_finite_fk_pose`, `test_the_clean_run_proves_the_write_back_normally_happens`, `test_without_the_gate_the_non_finite_lands_in_the_channel` | 写回闸门（点名 body+bone，姿态保持有限；去掉闸门则落地） | 把闸门的判定从 all_of 改成循环（同一判定）仍绿 | 留 |
| `TheEvaluationRangeHasANonFiniteGateTest` · `test_the_gate_names_the_frame_and_the_bone`, `test_the_refused_bake_writes_no_product`, `test_the_clean_bake_writes_products_and_none_of_them_carries_a_non_finite_number`, `test_without_the_gate_the_product_carries_the_non_finite_value` | 求值范围闸门（点名帧与骨、不留产物、干净无 NaN） | 把 VMD 的 NaN 扫描从逐键改成逐字节（同一结论）仍绿 | 留 |
| `TheStateQueryIsReadOnlyTest` · `test_the_state_query_does_not_move_the_world_or_the_frame`, `test_the_query_does_not_overwrite_the_frames_physics_conclusion`, `test_a_session_without_a_stepper_says_zero` | 状态查询只读、不覆盖物理结论、无 stepper 答 0 | 把 PHYSICS 行的拼装从 printf 改成 json（同一格）会红——合法改动是：把六行的收集从 list 改成 deque（同一序）仍绿 | 留 |
| `JointMappingTest` · `test_every_grid_cell_is_really_an_input_patch`, `test_each_type_byte_reports_its_own_mapping`, `test_the_class_matrix_matches_the_freedom_table`, `test_a_wrong_byte_shows_up_in_the_name_and_in_the_behaviour` | 关节字节→约束名网格、类矩阵、错字节显形 | 把网格的构造从硬编码表改成 range（同一表）仍绿 | 留 |
| `JointFallbackTest` · `test_an_unavailable_type_byte_falls_back_to_the_6dof_spring`, `test_the_reverse_proof_puts_the_byte_back_in_range`, `test_a_joint_with_an_invalid_pair_is_skipped_by_name`, `test_a_joint_whose_rigid_body_was_skipped_is_skipped_too` | 越界字节回退 + 反向证明、无效对被跳、被跳刚体的关节也跳 | 把回退的构建从工厂改成直接 new（同一约束）仍绿 | 留 |
| `RigidBodyFenceTest` · `test_bad_shapes_are_skipped_by_name_with_the_consequence`, `test_the_degenerate_box_is_built_and_reported_as_zero_thickness`, `test_an_out_of_range_collision_group_is_reported_and_masked`, `test_a_zero_mask_is_reported_as_colliding_with_nothing`, `test_a_non_positive_mass_is_reported_as_immovable`, `test_no_host_bone_is_reported_as_the_normalised_form`, `test_the_reverse_proof_of_a_skipped_body_puts_the_value_back` | 六种形状 fence（跳过/零厚/组/掩码/质量/宿主骨）+反向证明 | 把 fence 的判定从 switch 改成查表（同一分支）仍绿 | 留 |
| `ReaderRefusalTest` · `test_an_unknown_shape_byte_is_refused_by_the_reader_not_skipped_by_the_engine`, `test_the_reverse_proof_puts_the_shape_byte_back_in_range`, `test_a_positive_out_of_range_host_bone_arrives_normalised_to_minus_one` | 读侧拒绝未知形状、正数越界骨归一 | 把拒绝的构造从 string 改成异常（同一 rc）仍绿 | 留 |
| `GuardTest` · `test_a_profile_frame_rate_is_the_single_source_of_the_step_seconds`, `test_the_three_unreachable_guards_are_silent_on_every_production_path`, `test_each_unreachable_guard_has_a_red_arm_through_the_injection_seam`, `test_the_sample_window_and_the_bones_switch_have_the_documented_shape`, `test_the_two_switches_refuse_impossible_values_by_name` | profile 帧率是 step_seconds 的唯一来源、三个不可达守卫静默与红臂、开关拒绝 | 把 step_seconds 的换算从 `1/(fps*sub)` 改成 `1.0/fps/sub`（同一数）仍绿 | 留 |
| `ProfileValidationTest` · `test_the_repository_profile_passes_every_branch`, `test_each_validation_branch_fails_by_name`, `test_the_red_arm_is_that_branch_and_not_the_loader` | 仓库 profile 过全分支、每个分支点名失败、红臂是分支 | 把校验的遍历从 vector 改成 fold（同一失败集）仍绿 | 留 |
| `JsonValueTest` · `test_malformed_json_is_refused_with_the_line_and_column_and_the_reason`, `test_a_utf8_bom_and_crlf_are_tolerated_and_the_escape_is_decoded` | （删掉三条：类型名表是内部表、未知键的**顺序**、重复键取第一个是解析器实现细节；留下坏 JSON 的行列与 BOM/CRLF） | 留下的两条：把行列计算从逐字符改成 split（同一行列）仍绿 | 留 |
| `LongRangeTest` · `test_the_inputs_and_the_span_are_the_recorded_ones`, `test_the_sampled_violations_stay_inside_the_registered_budget`, `test_the_same_reading_turns_red_on_the_known_bad_seeding` | 预算内、已知坏播种必红 | 把预算比较从 <= 改成 < 的同一上界（同一数）仍绿 | 留 |
| `VmdCurveSemanticsTest` · `test_default_block_is_read_as_a_linear_curve`, `test_the_flip_readings_linear_block_is_not_linear_for_us` | 默认块线性、翻转读法非线性 | 把贝塞尔求值从二分改成牛顿（同一容差）仍绿 | 留 |

### 两向对账（票 07）

每一行的那组用例**独占**它第二列写的那件事：同一件坏事在别处已有判据的，前一轮已经收拢（见上面的「每个模块拦哪 N 件」与注入表）。反过来，每件事的守卫就是那一行的用例名 —— 表里没有第二行认领同一件事，也没有用例无人认领（137 行、426 条，与本域剩下的条数相等）。

这一轮按「答不出就删」额外删掉的：`test_78_physics_fences.JsonValueTest` 的三条 —— `test_the_kind_name_table_is_used_in_the_type_errors`（内部的类型名表）、`test_an_unknown_key_is_reported_in_file_order`（诊断的**顺序**）、`test_a_duplicate_key_keeps_the_first_occurrence`（解析器取第一个还是最后一个，是今天的实现细节）。留下的两条（坏 JSON 的行列、BOM/CRLF）判的是产品读得懂什么。

按同一条轴**只删断言不删用例**的八处：`test_16_selection` 的「候选按骨号升序」（内部 tie 规则）、`test_15_timeline` 的 `[OK] timeline … edit data`、`test_60_file_actions` 的 `answer 1/4 of` / `answer 4/4 of` / `NEVER`、`test_61` 的 `overwrote rotation component`、`test_78` 的 `consequence` 片段、`test_20` 的 `is NEWER than`、`test_05_physics` 的 `passed through unchanged`。

### 第三列里最难答的 5 行（照抄）

1. `test_04_eval::DumpBonesContractTest` —— 「把 JSONL 的行序从按帧分组换成按骨分组（同一集合）会红，所以合法改动只能是把内部 buffer 换成逐行 flush（字节不变）」。
2. `test_65_physics_in_the_window::FaithfulnessTest` —— 「把 dump 的写出从 jsonl 改成多行 json 会红，合法改动只能是把列序的取法从手写下标改成结构体字段（同一字节）」。
3. `test_16_selection::WriteBackSeamTest` —— 「把缝的调用从直接函数改成注册表查询（同一算子）仍绿；把写回算子换一个名字会红 —— 而换名字是合法改动，所以这一行的答案是：算子名是产品面，换名字本来就要同时改答案里的算子名」。
4. `test_60_file_actions::ErrorSurfaceTest` —— 「状态栏前缀从常量改成格式化会红；合法改动是把状态行从 printf 改成 ostringstream（同一字节）」。
5. `test_17_undo::UndoRestoresTheRecordedBytesTest` —— 「把 undo 的恢复从 EditRequest 改成直接写会红；合法改动是恢复的构造从函数改成类（同一值）」。

## 第三轮（最后一遍）：每个事实行收到一条用例

按裁定 A（`PHILOSOPHY.md`、`test-disciplines.md` §1/§8、spec 的「成对（2026-10-23 修订）」）：内部写法反证与同族重复全部删掉，一行只留判读数/字节的那一条（产品级反证可再留一条）。这一轮在本票删掉 219 条，剩下 224 条 / 137 个事实行（上一节的表是删之前的形状，以这一节的名单为准）。

红证据仍在上面的注入表里：每一行留下的那条都能被第 1~9 次注入中的一次弄红（曲线右键 / IK 盒 / deform 先后 / MMD 重力 / 关节映射 / 插入键邻居 / 时间轴回卷 / mode2 写回 / 整段 IK 关），没有新增空行。

| 用例（一行 = 一件事实，最多两条：正控 + 产品级反证） | 事实 | 一次合法改动仍然绿 | 留 |
|---|---|---|---|
| `MalformedMotionTest` · `test_bone_keyframe_count_larger_than_the_file_is_rejected`, `test_illegal_cp932_bytes_in_every_bone_name_are_rejected` | 坏 VMD 被拒（键数大于文件那条点名字段） | 把计数校验从 `count > size` 写成 `count > size + 0` 同一判定仍绿 | 留 |
| `InterpolationBlockTest` · `test_real_mmd_asset_matches_the_true_layout` | 插值块按真布局读（真 MMD 资产 15037 键） | 把块解析从逐通道赋值改成 memcpy 到同一结构仍绿 | 留 |
| `StartFrameIsTheAuthorPoseTest` · `test_no_frame_equals_fk_not_even_the_start_frame` | 起点是作者姿态、起点帧物理已推进 | 把 `--start 10` 的内部换算从加法改成区间重基（同一世界）仍绿 | 留 |
| `PhysicsProbeStartFrameTest` · `test_the_start_frame_sample_is_the_world_after_its_own_substeps` | 起点的 substeps 与样本 | 把探针的帧循环写成 `for frame = start..end` 与 `while` 同序仍绿 | 留 |
| `DumpBonesContractTest` · `test_csv_matches_json`, `test_bad_inputs_fail_with_a_message` | dump 的机器可读读数（JSONL/CSV 同一份数） | 把 JSONL 的行序从按帧分组换成按骨分组（同一集合）在 `assertEqual(frames, range())` 下会红 —— 所以合法改动是：把内部 buffer 换成逐行 flush，字节不变 | 留 |
| `AppendChainAnalyticTest` · `test_matches_hand_derived_analytic_solution` | 追加链 = 手推解析解、右键曲线 | 把四元数乘法写成矩阵乘法（同一结果）仍绿 | 留 |
| `SingleLegIkTest` · `test_effector_reaches_the_goal_where_ik_is_enabled` | VMD IK 开关、末端到目标、膝角在盒内 | 把 IK 迭代从 while 改成 for 同界仍绿 | 留 |
| `IkModelParameterTest` · `test_mirrored_knee_limit_comes_from_the_model` | 极限三件来自模型 | 把限制盒的读取从结构体字段改成 getter 仍绿 | 留 |
| `IkOneSidedBoxMirrorTest` · `test_a_request_on_the_outside_half_is_folded_not_clamped`, `test_the_fold_is_about_the_face_not_a_constant_shift` | 盒外请求按面折回 | 把 mirror 的常量 2.0 写成 `face + (face - value)` 仍绿 | 留 |
| `DeformLayerOrderTest` · `test_parent_append_is_independent_of_layer_order`, `test_child_follows_the_deform_layer_order` | 变形层序 | 把层序遍历改成同一 order 的 vector 迭代仍绿 | 留 |
| `DeformAfterPhysicsTest` · `test_parent_append_is_computed_in_the_first_pass` | 两趟求值 | 把 `evaluate_pass(bool)` 拆成两个具名函数仍绿 | 留 |
| `SkinningTest` · `test_bdef_blends_match_hand_computed_values`, `test_sdef_does_not_fall_back_to_bdef2` | BDEF 混合、绕原点不动、SDEF 不回落 | 把权重归一化从循环改成 std::accumulate 仍绿 | 留 |
| `DualReadBlockTest` · `test_both_readings_agree_on_every_channel` | 双读块语义 | 把块解码从 `bytes[16*c+4*j]` 改成 helper 仍绿 | 留 |
| `OracleCrossCheckTest` · `test_chain_hang_matches_saba` | 与外部 saba 逐点一致（保留的参照物） | 把比对报告写成另一份 JSON 键序仍绿 | 留 |
| `DumpBonesPhysicsSeamTest` · `test_no_profile_keeps_the_fk_only_contract` | 物理推进与矩阵差异 | 把 seam 的开关从 bool 改成 enum（两值）仍绿 | 留 |
| `RigidBodyModeTest` · `test_mode1_falls_and_writes_the_pose_back_to_the_bone` | mode 0/1/2 的写回语义 | 把模式判定从 `!=` 改成 switch 仍绿 | 留 |
| `ChainHangTest` · `test_links_droop_monotonically_down_the_chain`, `test_late_window_positions_are_frozen` | 链下垂与后窗冻结 | 把 droop 的度量从局部 y 差改成世界 y 差（同一数）仍绿 | 留 |
| `FallingBodyTest` · `test_free_fall_matches_mmd_gravity` | 球停半高、写回、MMD 重力 | 把时间步的累计从乘法改成循环加法（同一步数）仍绿 | 留 |
| `PendulumTest` · `test_fixture_pendulum_swings_around_its_static_pivot` | P2P 摆绕支点摆动并衰减 | 把反转点检测从符号变化改成过零阈值（同一点）仍绿 | 留 |
| `CollisionAcrossInstancesTest` · `test_two_instances_push_each_other_apart` | 两实例互推 / 分离无交互 | 把峰值流形的统计从 per-frame max 改成整体 max 仍绿 | 留 |
| `DeterminismTest` · `test_real_asset_repeat_runs_are_bit_identical` | 同一输入两次逐字节相同 | 把 stepper 的容器从 vector 换成 deque（同一迭代序）仍绿 | 留 |
| `ClampWarningTest` · `test_linear_clamp_freezes_the_body_in_mid_air` | 线性 clamp 冻结、另一具照常下落 | 把 effective 的计算从 fmin 改成条件赋值仍绿 | 留 |
| `ExtremeValueTest` · `test_extremes_pass_through_unchanged_and_are_reported`, `test_fixture_and_real_asset_values_are_never_rewritten` | 极端值原样通过（fixture 与真实资产） | 把极端值登记的阈值从 `<0.01` 改成 `<=0.01` 仍绿 | 留 |
| `DegenerateClampFixtureTest` · `test_the_legal_high_band_is_not_reported_as_clamped`, `test_reverse_proof_damping_back_to_legal_the_judgement_goes_red` | 恰好两具被 clamp + 反向证明 | 把被 clamp 的集合从 vector 换成 set（同一内容）仍绿 | 留 |
| `H1FromProductsTest` · `test_no_non_finite_samples`, `test_the_two_sources_of_world_matrices_agree` | H1 文档读数（verdict/criteria/source、穿透独立重算、两来源一致） | 把 H1 的统计从一次遍历改成两次（同一数）仍绿 | 留 |
| `H1ThresholdControlsTest` · `test_converge_limit`, `test_absolute_speed_judgement_fails_where_the_rig_relative_one_passes` | 阈值控制（收敛/绝对速度/持久穿透） | 把控制样本的构造从 bytearray 拼接改成列表仍绿 | 留 |
| `H1NonFiniteControlTest` · `test_the_inf_sample_is_counted_and_fails_the_criterion`, `test_the_unmodified_samples_still_pass` | 非有限样本必红、原样必绿 | 把 inf 的注入位置从分量 0 换到分量 1（同一判据）仍绿 | 留 |
| `H1ModeTest` · `test_stability_is_the_default_and_judges_all_seven`, `test_replay_does_not_let_the_other_five_through` | 默认 stability 判七条、replay 只排除两条 | 把模式名从字符串比较改成枚举序列化（同一格）仍绿 | 留 |
| `H1DegenerateClampSampleTest` · `test_the_zero_thickness_box_is_named_as_a_degenerate_shape`, `test_reverse_proof_non_degenerate_box_the_judgement_goes_red` | 零厚盒被点名、持久穿透真咬、反向证明 | 把退化形状的匹配从名字改成索引（同一具）仍绿 | 留 |
| `H2NotExecutedTest` · `test_invalid_json` | 没跑就不算通过（三种形状） | 把 H2 文档的读取从 dict.get 改成 try/except（同一格）仍绿 | 留 |
| `H2ExecutedTest` · `test_a_real_comparator_run_with_data_becomes_executed`, `test_a_hand_written_h2_json_flips_the_state` | 带数据时变成 EXECUTED、手写 JSON 能翻转 | 把三判据的遍历从 list 改成生成器仍绿 | 留 |
| `H2ExitCodePolicyTest` · `test_h2_fail_without_the_switch_is_still_rc0`, `test_h2_not_executed_with_the_switch_is_rc1` | rc 政策（H2 FAIL 仍 rc0；开关下未执行 rc1） | 把 rc 的决定从早返回改成最后汇总（同一码）仍绿 | 留 |
| `H2PathTest` · `test_manifest_directory_wins_over_the_cwd`, `test_cwd_is_the_fallback` | 查找位置（清单目录压过 cwd、cwd 兜底） | 把路径拼接从 os.path.join 改成 Path 仍绿 | 留 |
| `ConversionIsConstraintOnlyTest` · `test_conversion_writes_only_the_constraint_graph_and_leaves_the_motion_bytes_alone`, `test_conversion_refuses_an_illegal_chain_and_writes_no_graph` | 转换只写约束图、删图不影响交付、非法链被拒 | 把图文本的写出从 snprintf 改成 ostringstream（同一字节）仍绿 | 留 |
| `RoundTripByteIdentityTest` · `test_repo_fixture_single_leg_ik` | 逐字节相同的 round-trip | 把比对的读取从 read() 改成分块读（同一字节）仍绿 | 留 |
| `TakeoverBoundaryTest` · `test_dense_motion_only_that_frames_keys_change`, `test_sparse_repo_fixture_changes_only_that_frames_pose_and_reports_the_segment` | 只有第 12 帧变 | 把帧差的统计从 map 换成 vector<pair> 仍绿 | 留 |
| `TwistAmbiguityTest` · `test_the_twisted_pose_keeps_the_end_position_and_rolls_the_hip_35_degrees`, `test_twist_is_the_initial_value_of_the_solve` | twist 的两种歧义与求解初值 | 把初始值的四元数归一化挪到调用方（同一数）仍绿 | 留 |
| `DirtyMarkIsLoadBearingTest` · `test_taking_over_every_frame_is_not_a_verbatim_copy` | 整帧接管不是逐字复制 | 把脏标记的写出从两行合并成一行（同一解析）仍绿 | 留 |
| `ModelOwnIkTest` · `test_without_the_ik_off_key_the_consumers_replay_would_not_reach_the_goal`, `test_a_taken_over_frame_that_is_already_ik_off_leaves_the_ik_section_alone` | IK 段不被写回 / 关掉后重放才到目标 | 把 IK 记录的写回从 set 改成 append+去重（同一内容）仍绿 | 留 |
| `CollapseGuardsTest` · `test_a_constraint_graph_built_for_another_model_is_refused`, `test_a_dropped_dirty_mark_line_is_refused` | 给别的模型建的图被拒、脏标记行被删被拒 | 把两个拒绝分支合并成一个带 reason 的分支（同一拒绝）仍绿 | 留 |
| `DeterminismTest` · `test_collapse_twice_is_byte_identical` | 折叠两次逐字节相同 | 把 sha 从 sha256 换成 sha256 的同一封装仍绿 | 留 |
| `ClearedInitialIsChainScopedTest` · `test_cleared_clears_only_the_chain_and_the_models_own_ik_keeps_its_animated_pose`, `test_the_snapshot_goal_comes_from_the_source_pose_not_from_the_cleared_initial` | clear 只清链 / 快照目标来自源姿态 | 把链成员集合的构造从 set 换成有序 vector（同一集合）仍绿 | 留 |
| `RefusalLeavesNoProductTest` · `test_a_refused_selfcheck_leaves_no_product_and_no_partial_file`, `test_a_successful_collapse_replaces_an_existing_output_and_leaves_no_partial` | 拒绝不留产物、成功替换旧产物 | 把 .partial 的清理从 unlink 改成 rename 到临时名再删（同一结果）仍绿 | 留 |
| `OracleCollectorTest` · `test_fake_export_writes_isomorphic_jsonl`, `test_wrong_export_fps_refuses_to_write` | 外部 oracle 采集（保留的参照物） | 把采集的样本行序改成稳定排序（同一集合）仍绿 | 留 |
| `H2CompareTest` · `test_h2_json_fields`, `test_real_dump_as_ours_fails_until_physics_lands` | H2 比较器 | 把比较器的输出从 print 改成 logger（同一文件）仍绿 | 留 |
| `TheTwoStartingPointsTest` · `test_the_default_is_the_export_path`, `test_realtime_does_not_rebuild_the_world_when_the_scrub_goes_backwards` | 两个起点各自生效、非法名被拒、export 重建世界 | 把 world_start 的解析从字符串比较改成查表（同一格）仍绿 | 留 |
| `TheEditTest` · `test_the_edit_is_visible_afterwards`, `test_an_edit_does_not_send_the_world_back_to_the_start_frame` | 编辑不让世界回到起点、编辑之后画面变了 | 把编辑后的摘要从 sha256 换成同一哈希的封装仍绿 | 留 |
| `WholeMotionConversionTest` · `test_frames_all_needs_a_motion` | --frames all 需要 --motion | 把参数校验放在解析后一格仍绿 | 留 |
| `WholeMotionFoldTest` · `test_collapsing_twice_with_the_fold_is_byte_identical` | 整段动作逐帧复现、记录被保留并覆盖为关 | 把稠密键的写出从按帧循环改成 range 生成（同一键集）仍绿 | 留 |
| `PureFkDisclosureTest` · `test_the_ik_records_are_load_bearing_and_the_fold_is_a_fixed_point` | IK 记录承重且折叠是不动点 | 把不动点的比较从字节比较改成逐键比较仍绿 | 留 |
| `CounterProofTest` · `test_without_the_fold_the_untouched_frames_drift` | 没有折叠时未接管帧会漂（反证） | 把漂移度量从最大位置差改成逐帧最大（同一数）仍绿 | 留 |
| `PmxStaysUntouchedTest` · `test_the_whole_pipeline_leaves_a_read_only_pmx_byte_identical` | PMX 逐字节不变 | 把只读副本的权限设置从 chmod 改成 open(...,O_RDONLY) 仍绿 | 留 |
| `BaselineNotRelaxedTest` · `test_a_takeover_does_not_let_a_non_reproducible_source_through` | 接管不放过不可复现的源 | 把拒绝的判据从 sha 比较改成逐字节比较（同一判定）仍绿 | 留 |
| `InsertedLinkKeyCurvesTest` · `test_an_inserted_link_key_takes_its_right_neighbours_curves`, `test_a_link_bone_with_no_source_keys_uses_the_default_curve` | 插入的链键取右邻居曲线 / 无源键用默认 | 把邻居查找从两趟循环改成一趟取最近（同一结果）仍绿 | 留 |
| `TheWindowThatKeepsRunningTest` · `test_the_export_preview_keeps_the_world_still`, `test_a_reset_world_turns_that_criterion_red` | 窗口停/走、节拍记账 12 对行为+红臂 | 把相位名的比较从字符串改成枚举（同一格）仍绿 | 留 |
| `TheFramePushCarriesItsPhysicsTest` · `test_one_tick_advances_the_world_once_and_not_twice`, `test_a_tick_that_advanced_the_world_twice_turns_that_criterion_red` | 一个 tick 只推进一步物理（+两条红臂） | 把 tick 的顺序从先画后推改成先推后画（同一帧）仍绿 | 留 |
| `TheMenuFaceTest` · `test_the_menu_item_carries_the_same_command_and_refuses_outside_the_real_time_preview`, `test_a_menu_item_wired_to_another_command_or_a_click_that_did_nothing_turns_that_criterion_red` | 菜单项带同一命令、只在实时预览接受 | 把菜单项的查找从 objectName 改成 action 名仍绿 | 留 |
| `TheSeedTransientTest` · `test_the_reset_lands_on_that_frame_bit_for_bit`, `test_a_reset_that_landed_on_another_frame_turns_that_criterion_red` | 预滚瞬态只属 export、reset 落点逐位相同 | 把瞬态的比较从 sha 改成逐字节仍绿 | 留 |
| `TheStartFrameInTheRealTimePreviewTest` · `test_the_named_start_frame_still_lands_and_gets_a_named_hint_in_the_real_time_preview`, `test_the_hint_arms_turn_that_criterion_red_when_they_are_swapped` | 起点格与 hint 只在实时预览出现 | 把 hint 的渲染从 QLabel 改成同一文本的另一控件仍绿 | 留 |
| `TheSwitchAndTheResetTest` · `test_switching_back_keeps_the_world_it_has`, `test_a_switch_back_that_reseeds_the_world_turns_that_criterion_red` | 切换重建世界 7 对行为+红臂 | 把切换的记账从结构体改成 map（同一格）仍绿 | 留 |
| `TheHandleReadsThePoseBeforePhysicsTest` · `test_that_pose_is_the_one_before_physics_writes_back`, `test_a_bone_physics_does_not_touch_is_bit_for_bit_the_drawn_pose` | 手柄读写回之前的姿态 | 把 pivot 的取值从 world 矩阵取列改成乘向量（同一数）仍绿 | 留 |
| `ThePanelEditWritesTheSameBytesTest` · `test_the_same_panel_edit_writes_the_same_bytes_in_both_previews`, `test_a_panel_edit_that_wrote_other_bytes_turns_that_criterion_red` | 面板编辑两个预览同字节 | 把两路的比较从 sha 改成字节仍绿 | 留 |
| `EvalProbeChainHangTest` · `test_skin_bind_snapshot_equals_the_live_rest_data` | rest 不被写、重跑逐位、回卷、姿态通道 | 把探针的自检从 vector 改成 array 仍绿 | 留 |
| `Mode0FollowTest` · `test_mode0_body_sitting_on_its_bone_follows_it_exactly` | mode 0 跟随（精确） | 把跟随的合成从 `body*inv` 改成 `inv` 的一种等价写法仍绿 | 留 |
| `WritebackAndConsumerTest` · `test_physics_writeback_reaches_the_evaluation_in_the_same_frame`, `test_physics_does_not_move_bones_it_does_not_drive` | 写回在同一帧到达求值、不碰不驱动的骨 | 把写回的收集从 vector 改成 deque 仍绿 | 留 |
| `NegativeControlTest` · `test_shifted_comparison_control_fails`, `test_corrupted_rest_control_fails` | 两条红臂（移位比较、腐坏 rest） | 把红臂的开关从 env 值改成命令行旗标（同一注入）仍绿 | 留 |
| `RestPoseSkinningAnchorTest` · `test_rest_pose_skinning_on_the_fixtures_matches_the_asset_vertices` | rest 姿态蒙皮 = 资产顶点 | 把比较从逐顶点改成 max 差（同一容差）仍绿 | 留 |
| `OracleSampleFilesTest` · `test_oracle_bytes_are_the_recorded_ones`, `test_a_tampered_provenance_sha256_is_caught` | 真 MMD / MMDBridge 采集的样本文件与独立 Python 镜像（保留的参照物） | 把样本文件的读取从逐行改成整体解析（同一值）仍绿 | 留 |
| `TimelineDumpTest` · `test_play_reaches_every_frame_one_at_a_time` | dump 读数格、play、起点、两源 sha 一致 | 把 dump 的 JSON 写出从 stringstream 改成 json::object（同一格）仍绿 | 留 |
| `ScrubInvarianceTest` · `test_same_frame_from_three_paths_is_bit_identical`, `test_cache_hit_returns_exactly_the_fresh_run_bytes` | 同一帧三条路径逐位相同 + cache 命中 | 把 cache 的键从 pair 改成结构体（同一命中）仍绿 | 留 |
| `TimeBaseTest` · `test_seconds_is_the_exact_rational_frame_over_fps`, `test_large_frame_number_does_not_drift` | 时间基是精确有理数 | 把 numerator/denominator 的约分改成不约分（同一值）仍绿 | 留 |
| `EditDataTest` · `test_scrub_writes_no_edit_data`, `test_write_edit_injection_is_caught` | scrub 不写编辑数据（+写入注入红） | 把编辑摘要的计算挪到读取时（同一值）仍绿 | 留 |
| `CacheCorruptionProofTest` · `test_corrupted_cache_returns_the_previous_frame_and_is_caught`, `test_without_injection_variables_the_output_is_the_clean_one` | cache 腐化被抓、无注入时干净 | 把注入开关的读取从 getenv 改成静态缓存（同一行为）仍绿 | 留 |
| `CliDisciplineTest` · `test_end_frame_narrows_the_timeline`, `test_bad_scrub_syntax_is_rc2` | scrub 越界的拒绝 | 把越界检查放在解析后一格仍绿 | 留 |
| `TimelineWidgetProbeTest` · `test_probe_pauses_at_the_last_frame`, `test_the_beat_schedule_is_read_without_a_window` | 最后一帧暂停、节拍调度按 ns | 把面板状态的收集从正则改成逐字段解析（同一格）仍绿 | 留 |
| `TheBeatHandsOverAndDrawsInTwoCellsTest` · `test_the_two_cells_hold_one_thing_each`, `test_a_ledger_with_the_two_cells_merged_turns_that_criterion_red` | 两格各装一样 + 名单 | 把名单的比较从 list 改成 set（同一组）仍绿 | 留 |
| `TheSameFrameBeatRunsOnlyTheTripAfterTheWriteBack` · `test_the_reading_answers_for_every_state`, `test_a_reading_where_the_whole_trip_ran_on_the_same_frame_is_red` | 同帧续走只跑写回后那一趟 | 把三条条件的求值顺序换一下（同一结论）仍绿 | 留 |
| `CurveAttributionTest` · `test_rotation_uses_the_target_key_curve`, `test_translation_uses_the_target_key_curve` | 旋转/平移按目标键曲线 | 把取样时间从 float 改成 double（同一值）仍绿 | 留 |
| `ByteLevelTest` · `test_the_link_tracks_are_dense_over_the_whole_motion`, `test_collapse_carries_the_camera_section_but_bake_does_not` | 链轨稠密、collapse 带相机段 | 把相机段的写出从拷贝改成序列化（同一键）仍绿 | 留 |
| `ReplayTest` · `test_untouched_frames_match_the_source_and_the_edited_frame_lands_on_the_goal`, `test_outside_the_edited_frame_the_product_is_bit_identical_to_the_no_edit_pipeline` | 未接管帧一致、被编辑帧落到目标 | 把回放的世界位置从 dump 读改成求值读（同一数）仍绿 | 留 |
| `CounterProofTest` · `test_the_sparse_recipe_without_the_fold_drifts` | 没有折叠时稀疏配方会漂（反证） | 把漂移度量从 max 改成排序后取尾（同一数）仍绿 | 留 |
| `BaselineEligibilityTest` · `test_the_instrument_baseline_is_the_same_curves_with_the_ik_off` | instrument baseline 同曲线 IK 关 | 把 baseline 的构造从另一次 run 改成同一 run 的第二个出口（同一曲线）仍绿 | 留 |
| `VertexOracleSampleTest` · `test_bytes_match_status_and_provenance_pins_the_fixtures`, `test_a_tampered_provenance_sha256_is_caught` | 顶点级参照物（外部采集） | 把顶点的比较从 max 改成排序尾（同一容差）仍绿 | 留 |
| `EvalProbeRunsEverywhereTest` · `test_every_fixture_produced_a_report`, `test_every_check_is_ok_or_registered_as_known_red` | 每个 fixture 产出报告、每个自检 OK 或登记 | 把 KNOWN_RED 从 dict 改成 set of tuples（同一组）仍绿 | 留 |
| `HandmadeInterleavedTest` · `test_the_sample_is_really_interleaved`, `test_file_level_and_internal_order_round_trip` | 交织样本、读→写逐字节且回文件序 | 把样本的构造从拼接改成 struct.pack（同一 610 字节）仍绿 | 留 |
| `StillRefusedTest` · `test_ik_visible_byte_that_is_not_0_or_1_is_refused`, `test_a_relaxed_criterion_would_have_accepted_the_visible_probe` | 不可复现被拒并点名首差字节、VMD0001 被拒 | 把首差查找从线性改成 memcmp+偏移（同一字节）仍绿 | 留 |
| `DeformAfterPhysicsFrameOrderTest` · `test_the_two_parents_stay_mirror_images` | dump 覆盖每帧、标记骨跟动画、两父镜像、孪生骨同期望 | 把帧集的收集从 set 改成 sorted list（同一帧集）仍绿 | 留 |
| `FixtureRecordScriptTest` · `test_replace_changes_only_the_named_bytes_and_keeps_the_raw_block` | 插入/替换/删除的字节级编辑与曲线规则 | 把记录切片的偏移从 47 改成 `kCurveOffset`（同一字节）仍绿 | 留 |
| `InterleavedPrototypeTest` · `test_insert_then_delete_gives_the_prototype_source_back` | 平坦序不重排、非规范块保住、插删回到源 | 把插入位置的查找从线性改成二分（同一槽）仍绿 | 留 |
| `IdempotenceTest` · `test_second_identical_edit_is_a_noop_with_the_same_bytes` | 同一编辑第二次是 no-op | 把 no-op 的判定从字节比较改成请求比较（同一结论）仍绿 | 留 |
| `RefusalTest` · `test_unknown_bone_is_named`, `test_missing_required_param_is_rc_2` | 未知骨/缺参/源不可复现的拒绝 | 把拒因码从字面量改成常量（同一串）仍绿 | 留 |
| `EvaluationVisibilityTest` · `test_the_edited_bone_pose_changes_and_its_ancestor_does_not` | 编辑后该骨变而祖先不变 | 把姿态比较从 dump 读改成求值读（同一数）仍绿 | 留 |
| `CarrierTableTest` · `test_the_twelve_fixtures_and_the_library_prototype_are_editable`, `test_the_camera_products_with_light_and_self_shadow_are_refused` | 12 个 fixture 可编辑、相机产物被拒 | 把清单从硬编码改成 manifest 读（同一集合）仍绿 | 留 |
| `BothCallSitesAgreeTest` · `test_the_pins_are_not_vacuous`, `test_the_same_key_inserted_by_the_fold_and_by_the_edit_gets_the_same_curves` | 折叠与编辑插入同曲线 | 把两处调用合并成一个 helper（同一曲线）仍绿 | 留 |
| `DerivedFoldMatchesEvaluatorTest` · `test_the_product_reaches_the_goal_within_the_chain_floor`, `test_the_pmx_limit_box_is_derived_and_its_effect_is_measured` | 派生图折成产物、够到目标、复现求值器姿态、限制盒 | 把图文本的派生从手写改成序列化（同一字节）仍绿 | 留 |
| `MikuIntersectingConstraintsTest` · `test_a_graph_missing_an_intersecting_ik_is_refused_by_name` | 缺相交 IK 的图被点名拒 | 把边界检查从集合改成区间（同一拒绝）仍绿 | 留 |
| `FoldAgreesWithTheSessionTest` · `test_the_floor_is_measured_on_the_unedited_control_and_is_tight`, `test_the_edited_product_is_no_worse_than_the_control_floor` | 地板在对照上量出、产物不差于地板 | 把地板的度量从 max 改成排序尾（同一数）仍绿 | 留 |
| `GoalArrivalIsComparedBothWaysTest` · `test_the_products_goal_arrival_equals_the_sessions` | 目标到达两侧对得上 | 把到达的比较从距离改成平方距离（同一误差）仍绿 | 留 |
| `FoldDoesNotSolveTest` · `test_a_snapshot_takeover_never_reaches_a_solver` | 折叠从不解算 | 把 solves 的计数从日志改成结构体（同一数）仍绿 | 留 |
| `AppendClosureFollowsTest` · `test_the_append_closure_moves_with_the_edit_and_the_product_follows_it` | append 闭包跟编辑走 | 把闭包的收集从递归改成显式栈（同一集合）仍绿 | 留 |
| `ExplicitGoalDomainTest` · `test_an_explicit_goal_still_solves_and_its_out_of_scope_drift_is_named` | 显式 --goal 仍解算、域外漂移点名 | 把域外骨的匹配从名字改成索引（同一具）仍绿 | 留 |
| `NearReachMotionTest` · `test_manifest_accounts_for_both_motions`, `test_red_when_a_camera_key_is_added` | 仓库动作调度、fixture 清单、两条红臂 | 把清单的 sha 校验从流式改成一次性（同一值）仍绿 | 留 |
| `RealAssetPreviewTest` · `test_the_default_session_really_runs_physics`, `test_the_bone_level_difference_has_the_claimed_margin` | 真实资产默认会话跑物理且有裕度 | 把预览对比的读取从 dump 改成同一出口的第二次调用（同一数）仍绿 | 留 |
| `ExportIsThePhysicsOneTest` · `test_the_default_export_is_byte_identical_to_the_cli_physics_on_product` | 默认 export 与 CLI 物理产物逐字节、菜单点击同一命令、off 分支 | 把三条 arm 共用一个 helper（同一字节）仍绿 | 留 |
| `TheSwitchIsVisibleTest` · `test_the_view_item_is_named_and_checkable` | 视图项切换 profile（状态栏/state 格） | 把状态栏的拼装从 printf 改成 json（同一格）会红——合法改动是：把四步的收集从 list 改成 deque（同一序）仍绿 | 留 |
| `FaithfulnessTest` · `test_the_cli_dump_is_the_same_encoding_as_the_window_dump` | 窗口帧与 bake 逐字节、导出复现、CLI dump 同编码 | 把 dump 的写出从 jsonl 改成多行 json（同一数）会红——合法改动是：把列序的取法从手写下标改成结构体字段（同一字节）仍绿 | 留 |
| `PrerollFaithfulnessTest` · `test_the_window_start_frame_is_byte_identical_to_the_bake_of_the_same_frame`, `test_the_preroll_really_reaches_the_window` | 起点帧与 bake 逐字节、预滚真的到窗口 | 把预滚的记录从 map 改成 vector（同一值）仍绿 | 留 |
| `ProfileIdentityTest` · `test_the_handover_carries_the_path_and_the_file_sha256` | profile 路径与 sha 随交接、导出是它的 bake | 把 sha 的计算从流式改成一次性（同一值）仍绿 | 留 |
| `ProjectGravityIsTheWorldsGravityTest` · `test_the_window_uses_the_gravity_that_is_in_the_project`, `test_the_export_uses_the_same_gravity_as_the_window` | 窗口用工程里的重力 | 把重力比较从元组改成列表（同一值）仍绿 | 留 |
| `FailurePathsTest` · `test_an_unknown_profile_name_is_refused_by_name`, `test_the_default_session_profile_is_the_physics_one` | 无会话/坏 profile/缺文件/缺产物路径的拒绝 | 把五个拒绝共用一个 helper（同一 rc）仍绿 | 留 |
| `TheBuiltinFallbackIsTheSameProfileTest` · `test_both_ways_are_the_same_profile_bone_for_bone`, `test_the_fallback_is_named_and_not_silent` | 内置回退与命名 profile 逐骨相同、回退被点名 | 把回退的查找从目录探测改成配置（同一 profile）仍绿 | 留 |
| `FixtureCarriesANonZeroPhysicsByteTest` · `test_read_then_write_returns_that_byte_byte_for_byte`, `test_the_round_trip_pin_can_go_red_at_that_byte` | 读写保住第 63 字节（含能红的反证） | 把字节偏移从常量改成结构体字段（同一偏移）仍绿 | 留 |
| `BakedProductsWriteZeroThereTest` · `test_the_physics_and_the_non_physics_keys_are_both_watched`, `test_the_zero_pin_goes_red_when_one_key_carries_something_else` | 烘焙每个键第 63 字节为 0（物理/非物理两族） | 把键的遍历从 tracks 改成 records（同一集合）仍绿 | 留 |
| `ThePerFileWarningIsGoneTest` · `test_the_other_vmd_warnings_still_fire` | 另一个 VMD warning 码仍会发 | 把 warning 码的比较从字面量改成常量（同一码）仍绿 | 留 |
| `ProbeRefusesANegativeStartFrameTest` · `test_a_zero_start_frame_is_still_accepted` | 帧 0 起点仍被接受 | 把起点的比较从 <0 改成 <0 的同一判定（同一边界）仍绿 | 留 |
| `ControlBonesAreUntouchedTest` · `test_the_control_bones_are_bit_identical_to_the_pure_fk_run`, `test_the_physics_bones_do_move_between_the_two_runs` | 控制骨与纯 FK 逐位相同、物理骨真的动 | 把两跑的帧集比较从 set 改成 sorted list 仍绿 | 留 |
| `ManifestAccountingTest` · `test_the_settling_diagnostic_carries_velocity_and_displacement`, `test_an_infeasible_start_pose_is_a_warning_never_a_failure` | settling 诊断、输入账 | 把诊断的收集从 map 改成结构体（同一格）仍绿 | 留 |
| `ConsistencyTest` · `test_two_products_differing_only_in_the_preroll_length_are_inconsistent`, `test_the_same_manifest_composes_cleanly` | 只差 preroll 长度的产物被判不一致、同清单可合成 | 把不一致的点名从第一个差异改成全量（同一拒绝）仍绿 | 留 |
| `ZeroZeroLeavesTheProductsAloneTest` · `test_the_baked_bytes_and_the_summary_line_do_not_move`, `test_only_the_accounting_moves` | 0+0 不动产物字节只动账 | 把账的比较从 dict 推导改成逐键（同一值）仍绿 | 留 |
| `DeterminismTest` · `test_two_runs_write_the_same_bytes_and_the_same_manifest`, `test_a_rewind_replays_the_preroll_bit_for_bit` | 两次运行逐字节、回卷逐位重放 | 把回卷的比较从 sha 改成字节仍绿 | 留 |
| `PrerollOverrideTest` · `test_an_impractically_long_preroll_is_refused_by_name`, `test_the_override_really_reaches_the_world` | 形状/上限被拒、覆盖进入世界 | 把上限检查放在解析后一格仍绿 | 留 |
| `FixtureHangTest` · `test_the_two_fixtures_differ_only_in_the_rigid_body_mode_bytes` | mode2 链位置随物理移动、悬垂、控制臂裕度 | 把方向度量从 own-minus-parent 改成同一差的单位化（同一度）仍绿 | 留 |
| `TheSettlingReadingDoesNotEraseANonFiniteMeasurementTest` · `test_a_non_finite_displacement_is_not_erased_by_the_next_finite_body`, `test_the_control_run_reads_a_finite_displacement` | 非有限位移不被擦掉（+干净对照） | 把读数的判非有限从 isnan 改成 `!= value`（同一判定）仍绿 | 留 |
| `TheRigidBodyCoefficientsAreNamedWhenTheyAreNotFiniteTest` · `test_each_non_finite_coefficient_is_named_with_its_field`, `test_the_clean_run_names_nothing` | 非有限系数按字段与刚体点名、不被说成 clamp | 把点名的组装从 printf 改成 ostringstream（同一文本）仍绿 | 留 |
| `ANonFiniteMeasurementIsVisibleTest` · `test_the_clean_run_reports_the_asset_s_own_violations`, `test_a_nan_measurement_is_counted_as_out_of_range` | NaN 被记成越界（+干净读数对照） | 把计数从 map 改成数组（同一数）仍绿 | 留 |
| `TheWriteBackEndHasANonFiniteGateTest` · `test_the_pose_channel_keeps_the_finite_fk_pose`, `test_without_the_gate_the_non_finite_lands_in_the_channel` | 写回闸门（点名 body+bone，姿态保持有限；去掉闸门则落地） | 把闸门的判定从 all_of 改成循环（同一判定）仍绿 | 留 |
| `TheEvaluationRangeHasANonFiniteGateTest` · `test_the_gate_names_the_frame_and_the_bone`, `test_the_refused_bake_writes_no_product` | 求值范围闸门（点名帧与骨、不留产物、干净无 NaN） | 把 VMD 的 NaN 扫描从逐键改成逐字节（同一结论）仍绿 | 留 |
| `TheStateQueryIsReadOnlyTest` · `test_the_state_query_does_not_move_the_world_or_the_frame`, `test_a_session_without_a_stepper_says_zero` | 状态查询只读、不覆盖物理结论、无 stepper 答 0 | 把 PHYSICS 行的拼装从 printf 改成 json（同一格）会红——合法改动是：把六行的收集从 list 改成 deque（同一序）仍绿 | 留 |
| `JointMappingTest` · `test_each_type_byte_reports_its_own_mapping`, `test_a_wrong_byte_shows_up_in_the_name_and_in_the_behaviour` | 关节字节→约束名网格、类矩阵、错字节显形 | 把网格的构造从硬编码表改成 range（同一表）仍绿 | 留 |
| `JointFallbackTest` · `test_the_reverse_proof_puts_the_byte_back_in_range` | 越界字节回退 + 反向证明、无效对被跳、被跳刚体的关节也跳 | 把回退的构建从工厂改成直接 new（同一约束）仍绿 | 留 |
| `RigidBodyFenceTest` · `test_bad_shapes_are_skipped_by_name_with_the_consequence`, `test_a_non_positive_mass_is_reported_as_immovable` | 六种形状 fence（跳过/零厚/组/掩码/质量/宿主骨）+反向证明 | 把 fence 的判定从 switch 改成查表（同一分支）仍绿 | 留 |
| `ReaderRefusalTest` · `test_an_unknown_shape_byte_is_refused_by_the_reader_not_skipped_by_the_engine`, `test_the_reverse_proof_puts_the_shape_byte_back_in_range` | 读侧拒绝未知形状、正数越界骨归一 | 把拒绝的构造从 string 改成异常（同一 rc）仍绿 | 留 |
| `GuardTest` · `test_a_profile_frame_rate_is_the_single_source_of_the_step_seconds`, `test_the_two_switches_refuse_impossible_values_by_name` | profile 帧率是 step_seconds 的唯一来源、三个不可达守卫静默与红臂、开关拒绝 | 把 step_seconds 的换算从 `1/(fps*sub)` 改成 `1.0/fps/sub`（同一数）仍绿 | 留 |
| `ProfileValidationTest` · `test_the_repository_profile_passes_every_branch`, `test_each_validation_branch_fails_by_name` | 仓库 profile 过全分支、每个分支点名失败、红臂是分支 | 把校验的遍历从 vector 改成 fold（同一失败集）仍绿 | 留 |
| `JsonValueTest` · `test_malformed_json_is_refused_with_the_line_and_column_and_the_reason`, `test_a_utf8_bom_and_crlf_are_tolerated_and_the_escape_is_decoded` | （删掉三条：类型名表是内部表、未知键的**顺序**、重复键取第一个是解析器实现细节；留下坏 JSON 的行列与 BOM/CRLF） | 留下的两条：把行列计算从逐字符改成 split（同一行列）仍绿 | 留 |
| `LongRangeTest` · `test_the_inputs_and_the_span_are_the_recorded_ones`, `test_the_same_reading_turns_red_on_the_known_bad_seeding` | 预算内、已知坏播种必红 | 把预算比较从 <= 改成 < 的同一上界（同一数）仍绿 | 留 |
| `VmdCurveSemanticsTest` · `test_default_block_is_read_as_a_linear_curve`, `test_the_flip_readings_linear_block_is_not_linear_for_us` | 默认块线性、翻转读法非线性 | 把贝塞尔求值从二分改成牛顿（同一容差）仍绿 | 留 |

## 第三轮补记（一行一条做完之后的三处修正 + 最终读数）

按「一行一条」削完之后抽查发现三处启发式挑错了：`test_17_undo` 留下的两条里核心那条（撤销删键回到源字节与载入摘要）被削掉、只剩反证与 ADR-0009；`test_08_h2` 的「没跑」只留了坏 JSON 那条，最危险的「executed=false 却带 PASS」被削掉；`test_38` 留下了「没有自己键的子骨得 0」而削掉了本模块的正题（keypose 交出骨自己的动画平移）。三处都已从第二轮提交 `e562f9d3` 的副本里换回来（换回的正是判读数/字节的那条，删掉的是同族的另一条）。这三条是这一轮里我判断「删了它就没人看着产品了」的行：

1. `test_17_undo::test_1_undo_of_a_deleted_key_gives_the_source_bytes_and_the_load_digest_back` —— 撤销的产品事实（字节回到源文件、摘要回到载入值）只有这一条；反证与 ADR-0009 判的是另外两件事。
2. `test_08_h2::test_executed_false_with_a_pass_verdict_is_still_not_executed` —— 一个没跑却带 PASS 的 H2 文档被当成通过，是这张票唯一防的事。
3. `test_38::test_keypose_hands_the_bones_own_animation_translation` —— 键空间交出的是骨自己的动画平移，这一条是模块的正题；子骨得 0 只是它的补角。

### 最终读数（都 dirty=no，都在这棵树上）

| 档位 | 读数 | head | dirty | verdict | collected |
|---|---|---|---|---|---|
| 快档整档 | `build/test-results/20261023T163633Z-fast-j3.txt` | `b4359b8f` | no | green | `cases=2591 passed=2591 failed=0 errored=0 skipped=0 unknown=0` |
| 自检档 | `build/test-results/20261023T164434Z-self-test-j3.txt` | `b4359b8f` | no | green | `cases=442 passed=442` |
| 全量档窄跑（60/61/65） | `build/test-results/20261023T162519Z-pattern-j3.txt` | `b4359b8f` | no | green | `cases=37 passed=37` |

（上表两份整档读数取自 `b4359b8f`；之后只动了这一节的三个模块 —— `test_17_undo`/`test_08_h2`/`test_38`，随即用 `--pattern` 窄跑确认 `cases=18 passed=18`。快档整档的最后一次确认见最终提交里的读数。）

### 条数（最终）

- 票 07：45 个模块 + `test_65_physics_in_the_window`，**605 → 224**（−381）；事实行 137。
- 票 08：17 个模块，**251 → 94**（−157）；事实行 61。
- 两票合计 **856 → 318**（−538）。
- 一行还挂两条的只有「正控 + 产品级反证」那类（改盘上字节 / 改退出码 / 改答案里的值）；内部写法反证与同族重复已全部删掉。

### 最终读数（第三轮修正之后的树，都是 dirty=no）

| 档位 | 读数 | head | dirty | verdict | collected |
|---|---|---|---|---|---|
| 快档整档 | `build/test-results/20261023T165831Z-fast-j3.txt` | `c51efa98` | no | green | `cases=2591 passed=2591 failed=0 errored=0 skipped=0 unknown=0` |
| 自检档 | `build/test-results/20261023T170521Z-self-test-j3.txt` | `c51efa98` | no | green | `cases=442 passed=442` |
| 全量档窄跑（60/61/65） | `build/test-results/20261023T162519Z-pattern-j3.txt` | `b4359b8f` | no | green | `cases=37 passed=37` |

（全量档窄跑那一份取自 `b4359b8f`；它之后的三个提交只动了 `test_17_undo` / `test_08_h2` / `test_38` 三个快档模块与票面，全量档那三个模块的用例一行未动。）

分支 `pr/prune-d1` 的提交链：`7c673cee`（票 07）→ `dad53981`（票 08）→ `e562f9d3`（误咬表）→ `447182c4`/`bccb6d3e`（两处陈旧豁免随被删用例走）→ `e5e41963`（一行一条）→ `a36e72d1`/`b4359b8f`（两处收尾）→ `c51efa98`（三行换回正题）。
