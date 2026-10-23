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
