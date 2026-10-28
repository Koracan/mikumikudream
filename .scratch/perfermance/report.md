# 预览管线增量/缓存优化候选（Draft）

性质：草稿。不是 spec，不是 ticket，不承载排期、状态机或验收承诺。

范围：完整预览管线——加载后的逐帧求值（动作采样、FK/付与/IK、物理、写回、IK 半边）、蒙皮、装配、GPU 上传/绘制、UI 读数、摘要/编码，以及离屏渲染与长跑账本。

方法：只读代码与已有 bench 读数；没有运行测试、没有改代码。行号是写这份草稿时的工作树行号。

怎么用：每个 `### Xn.` 是一个可独立完成的小项；`checklist.md` 按同样的类型分组，并指向这里的行范围。类型顺序不是动手顺序。

## 类型索引

- A. 身份、失效与缓存键（10 项）
- B. 求值、IK 与采样（14 项）
- C. 物理世界、预滚与物理报告（11 项）
- D. CPU 蒙皮到顶点流（6 项）
- E. GPU 上传与绘制（10 项）
- F. UI、会话读数与长跑账本（9 项）
- G. 摘要、编码与证据（11 项）
- H. 加载、资产共享与内存（7 项）
- I. 离屏渲染设备与 CPU 光栅（4 项）
- J. 架构级：GPU 蒙皮、并行与后台化（3 项）
- K. 契约、读数与测试配套（5 项）

## 0. 读数与依据

以下读数来自 `build/bench-results/20261027T163546Z-closeout2.txt`，只用来定位成本，不作为本文件的验收。

- 单模型 25,164 顶点：每拍 `uploaded_vertex_bytes=805248`；`viewport_assembly` 2.14–2.40 ms/拍；`real_time_world_advance` 0.90–1.12 ms/拍；`viewport_beat_upload_and_draw` 0.59–0.65 ms/拍（`:255`、`:276`、`:283-284`、`:292`）。
- 导出预览：第一次到 900 帧 986 ms；从 800 帧 139 ms；从 900 帧退到 200 帧 294 ms（`:532-539`、`:593`）。
- 编辑数据摘要：1×/2×/4× 工程 160.8 / 184.2 / 330.3 ms（`:102-104`）。
- 相位账里 `evaluation_replay` 一次实际重放会记两次 calls（`seek_world` 与 `go_to` 的水印各一次），不要把 calls 直接当重放次数。

## A. 身份、失效与缓存键

这一类的共同点：缓存与失效的键太少，一个模型或一个实例变了，整批都作废。下面每一项都可以单独落地；A1/A2 的收益会被 A3/A4 放大，但 A3/A4 不依赖它们才能开始。

### A1. 逐模型姿态号与 moved，替代单一 pose_serial
Impact: 高 · Effort: M · 放大: 多模型
现在：collect_poses 只产出一个 moved 布尔值，SkeletonEvaluator::pose_serial_ 在任一模型姿态变化时加一。
位置：`src/eval/skeleton_evaluator.cpp:530-565`、`src/eval/skeleton_evaluator.h:174`、`src/eval/skeleton_evaluator.cpp:552-565`。
建议：每个 Runtime 单独返回 moved；维护 std::vector<long long> pose_serial，只推进变化模型的号；对读者暴露逐模型号。
判据：两个模型只动一个时，另一个模型的姿态号、skin 计数、moved 计数都不变。
风险：姿态号会进身份文本与读数；test_265 的计数要同步看。

### A2. 逐模型编辑版本与逐模型 runtime/sampler 槽
Impact: 高 · Effort: L · 放大: 多模型编辑
现在：会话只有一个 edit_version_；sampler_for 任一个模型采样器失效就 resident_->clear()，keep_the_state 随即重建所有模型的运行态。
位置：`src/session/timeline.h:439`、`:711-714`；`src/eval/skeleton_evaluator.cpp:679-711`。
建议：引入逐模型 edit version；Runtime/SamplerCache 按模型槽保存；只重建采样器或运行态变化的那一个模型。
判据：编辑模型 1 后，模型 0 的 runtime_builds、sampler_builds 不涨。
风险：resident 的 matches/adopt 要逐模型化；日志顺序。

### A3. 逐实例装配身份：只重蒙变化的模型
Impact: 高 · Effort: L · 放大: 多模型 / 顶点
现在：ViewportAssembly 只有一份 pose_identity 和一个 the_pose_holds；任一模型姿态变了，resident_instances 里所有实例都重新 skin、重写顶点流。
位置：`src/session/viewport_scene.cpp:329-338`、`:834-867`；`src/session/viewport_scene.h:207-224`。
建议：姿态身份改为逐实例（或逐模型）有效位；只对变化实例调用 skin_for_render 和 write_vertex_stream；静态实例直接复用 resident。
判据：两个模型只动一个时 skin_count=1；静态模型的 vertex_pool.writes 不涨。
风险：test_265/test_266 的计数；同资产多实例的复用边界。

### A4. 逐实例 GPU 顶点流身份：只重传变化的实例
Impact: 高 · Effort: M · 放大: 多模型 / 顶点
现在：RenderCore 用单个 last_batch_identity_ 判断整批；任一实例变就重传所有 vertex_buffers_。
位置：`src/gpu_render/render_core.cpp:828`、`:846-891`。
建议：逐实例 identity（资产几何 id + 该模型姿态号 + 实例变换版本）；只更新 identity 变化的实例；上传账逐实例记。
判据：两个模型只动一个时 uploaded_vertex_bytes 只增一个模型的量；另一个实例命中。
风险：test_177 现在明确期望整条流重传；该判据要同步改。

### A5. 逐实例材质资源：不要一个资产变化就全删全建
Impact: 中 · Effort: M · 放大: 多模型 / 材质段
现在：material buffer 与逐段 SRB 在任一实例 asset_geometry_id 变化时全删全建。
位置：`src/gpu_render/render_core.cpp:945-956`、`:1112-1114`。
建议：逐实例材质 generation；只重建变化实例的 buffer/SRB，其余保留。
判据：追加第二个模型或换一个实例资产时，未变化实例的 material resources 不被删除/重建。
风险：SRB 生命周期；上传账 created_material_buffers 的口径。

### A6. 帧缓存按模型/帧范围失效，不再全清
Impact: 高 · Effort: M · 放大: 多模型编辑 / 帧深
现在：recompute_the_range 每次编辑都清空整个 cache_ 与 frames_，编辑任一模型都会让所有模型的帧缓存失效。
位置：`src/session/timeline_edit.cpp:336-357`。
建议：缓存条目带模型号与 edit revision；编辑模型 m 的第 f 帧时，只失效该模型 f 及之后的条目（或只失效受影响范围）；其他模型保持。
判据：编辑模型 1 的某帧后，模型 0 的帧缓存仍然命中。
风险：付与/IK 的跨骨依赖；相机/时间轴/场景对象变化仍要全失效。

### A7. ensure_evaluation_at 把 world_results_stale_ 纳入判据
Impact: 中 · Effort: S · 放大: 实时预览
现在：ensure_evaluation_at 只看 world_frame_ == frame，不看 world_results_stale_；实时预览编辑后同一帧可能被当作已算好。
位置：`src/session/timeline.cpp:699-718`；`src/session/timeline_world.cpp:316-319`。
建议：stale 时先重新求值/回写，或把 world_frame_ 置 -1；不要让陈旧姿态通过。
判据：实时预览编辑后同一帧的装配一定拿到新姿态；stale 计数可读。
风险：这是正确性前置，可能让某些路径变慢；但能防止缓存撒谎。

### A8. SameFrameRerun 收窄到导出预览
Impact: 高 · Effort: S · 放大: 实时预览 / 帧深
现在：rebuild_reason 的 SameFrameRerun 没有用 starts_over() 限定；实时预览在节拍推进过世界之后，同一帧再求值可能触发整世界重建。
位置：`src/session/timeline_world.cpp:85-101`、`:355-400`；`src/physics/bullet_physics_stepper.cpp:163-178`、`:188-213`。
建议：只在导出预览启用 SameFrameRerun；实时预览走续走/republish，不重建世界。
判据：实时 beat + 同帧编辑/读取不增加 rewinds/rebuild_requests；导出预览读数不变。
风险：ADR 0019 的实时语义；先用读数确认这条路径真的发生。

### A9. 帧缓存保存实际姿态/蒙皮，命中不再重放
Impact: 高 · Effort: L · 放大: 帧深 / 后退
现在：go_to 命中缓存只填 pose_sha256/physics_advanced；缓存条目只有 TimelineFrameState；ensure_evaluation_at 命中后仍检查 world_frame_，不相等就 seek_world 重放。
位置：`src/session/timeline.cpp:824-862`、`:896-924`、`:699-718`；`src/session/timeline.h:529-533`。
建议：缓存条目存 ModelEvaluation（至少 bones/morph weights）与逐模型 skin；装配/摘要命中直接读；只有世界状态需要时才 replay。
判据：后退到已缓存帧的 appearance 不触发 evaluation_replay；姿态/摘要逐位一致。
风险：内存；帧缓存值契约；世界物理仍可能需要重放，显示姿态与世界状态要分开。

### A10. 编辑不触物理时保留世界并 republish
Impact: 高 · Effort: M · 放大: 多模型编辑 / 帧深
现在：recompute_the_range 在实时预览把 world_results_stale_=true，导出预览直接把 world_frame_=-1；即使编辑骨不在任何刚体宿主/祖先链上，也会重建世界+预滚。
位置：`src/session/timeline_edit.cpp:336-357`；`src/session/timeline_gesture.cpp:67-78`；`src/session/timeline.cpp:699-718`。
建议：从 edit delta 计算“物理相关”标志（宿主骨/祖先、形态是否驱动骨、key 与当前世界关系）；不相关时保留 world，只 republish/局部重算。
判据：编辑非宿主骨/未来帧不增加 world rebuilds 或 preroll steps；物理相关编辑仍重建。
风险：依赖闭包要证明；导出逐位一致。

## B. 求值、IK 与采样

这一类的共同点：每帧、每模型、每骨固定要付的钱，和这一帧实际变了什么无关。按类型放在一起，不代表动手顺序。

### B1. 物理写回后只更新受影响子树
Impact: 高 · Effort: M · 放大: 骨数 / 模型数
现在：evaluate_pass(true) 跳过非 after-physics 骨的 local 计算，却无条件 update_all_globals；没有物理写回的模型也会重算所有世界矩阵。
位置：`src/eval/skeleton_evaluator.cpp:329-347`、`:285-305`。
建议：从 apply_physics_pose 收集 dirty roots，只更新这些根的子树；没有物理写回的 Runtime 直接跳过整个 after-physics pass。
判据：无物理模型在 after-physics pass 里的 world 矩阵更新次数为 0。
风险：append/IK 的更新顺序；dirty 根要覆盖全部写回骨。

### B2. apply_physics_pose 只遍历 driven 骨
Impact: 中 · Effort: S · 放大: 骨数
现在：apply_physics_pose 扫所有骨两遍，只为找出 physics_driven 的那几根。
位置：`src/eval/skeleton_evaluator.cpp:468-503`。
建议：物理写回时维护 driven 骨列表；apply_physics_pose 只遍历列表并返回 any；没有 driven 骨就不进入第二遍。
判据：没有物理驱动的模型不进入第二遍；driven 骨列表可读。
风险：上一拍的 has_physics_world 清位要覆盖旧列表。

### B3. prepare_frame 只重置脏骨
Impact: 中 · Effort: M · 放大: 骨数 / 模型数
现在：prepare_frame 每帧把每个 BoneState 整体置空再填 base/anim。
位置：`src/eval/skeleton_evaluator.cpp:206-244`。
建议：只重置上一拍改过、本拍有键/候选/形态影响的骨；静态骨保留状态；物理标志只清上一拍 driven 骨。
判据：无键静态模型的 per-frame BoneState 重置次数为 0。
风险：物理标志必须清；形态组要传播到骨。

### B4. 保留蒙皮结果，按 skin_serial 共享
Impact: 高 · Effort: M · 放大: 顶点 / 模型数
现在：collect_poses 每次求值都清空 skinned_positions/normals，导致装配、digest_frame、render_frame 各自重新蒙皮。
位置：`src/eval/skeleton_evaluator.cpp:545-546`；`src/eval/skeleton_evaluator.cpp:805-838`；`src/session/timeline_digest.cpp:610-613`。
建议：逐模型 skin_serial（姿态+形态权重）；只有 serial 变化才清/重蒙；装配、摘要、截图共用同一份 skinned 结果。
判据：同一帧的装配+摘要只蒙一次/模型；skin 计数可读。
风险：形态权重、实例变换必须进 key；内存占用。

### B5. 蒙皮固定成本：inverse bind、清零与前缀和
Impact: 中 · Effort: S · 放大: 骨数 / 顶点
现在：skin 每骨都算 mat4_inverse_rigid(bind_world)；skin_vertices 先 assign 清零 position/normal，再对全顶点做 morph 前缀和。
位置：`src/eval/skeleton_evaluator.cpp:832-834`；`src/eval/skinning.cpp:66-93`。
建议：inverse bind 在 bind 捕获时预计算；用 resize 代替 assign；没有活动顶点形态时跳过 fill/前缀和，走无 morph 分支。
判据：无顶点形态的蒙皮没有 fill/prefix；inverse bind 只在骨表变化时算。
风险：resize 不初始化，必须保证每个分支都覆盖；顶点形态语义不变。

### B6. before_write_back_ 改为按需收集
Impact: 中 · Effort: S · 放大: 骨数 / 模型数
现在：evaluate 与 republish_after_physics 每次都整份 collect before_write_back_；CLI/bake/export 不读它。
位置：`src/eval/skeleton_evaluator.cpp:750`、`:782`；`src/session/app_session_edit.cpp:577`；`src/session/gizmo_session.cpp:131`。
建议：只在窗口/gizmo/probe 需要编辑前姿态时收集；其他路径跳过。
判据：CLI eval 的 before_write_back 拷贝为 0。
风险：先搜全仓读者；隐藏读者需要显式请求。

### B7. 采样器构造与采样复用
Impact: 中 · Effort: M · 放大: 轨道 / 骨数 / 形态
现在：MotionSampler 构造对每条轨道做 skeleton.find 和 morph 线性扫；sample 每帧 resize 所有骨/形态/IK 数组。
位置：`src/eval/motion_sampler.cpp:142-186`、`:188-189`；`src/core/scene.h:87-93`。
建议：骨/形态名索引；sample 缓冲区复用，只清上一拍脏项；同一份采样结果给 IK 半边复用。
判据：构造不随轨道×骨数增长；同帧重复 sample 不重新 assign 全部数组。
风险：动作修改导致 vector 重分配；MotionIdentity 要能发现。

### B8. solve_ik_for 的链索引与 scratch
Impact: 中 · Effort: S · 放大: IK 骨数
现在：每根 IK 骨线性扫 ik_chains，每根分配 best_rotation 向量。
位置：`src/eval/skeleton_evaluator.cpp:409-433`。
建议：bone -> chain 索引；best_rotation 用 scratch 复用。
判据：IK 骨求解没有线性链扫描/每帧分配。
风险：链表随图/模型变化要失效。

### B9. apply_morphs 只扫非零形态
Impact: 低 · Effort: S · 放大: 形态数
现在：apply_morphs 每帧扫所有形态，只在权重为 0 时跳过。
位置：`src/eval/skeleton_evaluator.cpp:247-271`。
建议：维护非零权重形态列表；组形态展开后更新列表。
判据：没有非零形态时 O(1)。
风险：组形态会激活其他形态，需要传播到稳定。

### B10. republish_after_physics 逐模型脏检查
Impact: 高 · Effort: M · 放大: 多模型 / 节拍
现在：republish_after_physics 对所有模型重跑 FK。
位置：`src/eval/skeleton_evaluator.cpp:774-785`。
建议：只对物理写回、手势、IK 受影响的模型重跑；静态模型直接复用。
判据：静态模型在节拍后 FK 次数不涨。
风险：物理世界是全局的，但 FK 是逐模型的；分开处理。

### B11. IK 半边与控制器的早退/共享采样
Impact: 高 · Effort: M · 放大: 约束 / 控制器 / 帧
现在：apply_controller_ik 在检查 controller 约束之前就 world_pose_of 复制整份姿态；有 controller 约束末端是 IK 骨时每帧 new MotionSampler；read_controller_value 对骨型控制器也每次 new sampler；goal 被重复读。
位置：`src/eval/ik_apply.cpp:102-134`、`:147`、`:154`、`:157`；`src/eval/motion_edit.cpp:971-993`。
建议：先数 controller-sourced 约束，为零直接返回；复用 evaluator 的 MotionSampler；每个控制器每帧只采样一次，goal/pole 共用。
判据：只有 model 约束的图不复制姿态、不建 sampler；控制器 goal 只采样一次。
风险：候选姿态/IK 开关语义；sample 结果要覆盖 a_switch_can_be_off。

### B12. solve_internal_ik 缓存层级、原位求解
Impact: 高 · Effort: M · 放大: 约束 / 骨数 / 帧
现在：solve_internal_ik 每次 result.bones = initial 两次，build_hierarchy 建整棵骨表，然后 pose = solved.bones 再整份拷贝。
位置：`src/eval/internal_ik.cpp:313-317`、`:359-361`、`:377`；`src/eval/ik_apply.cpp:186`。
建议：骨架层级按模型缓存；求解在 scratch pose 上原位做；只回传变化的 links/骨。
判据：每帧每约束不再建层级/整份复制姿态。
风险：求解器逐位一致性；缓存层级要随骨表失效。

### B13. 曲线、相机与时间基采样
Impact: 中 · Effort: M · 放大: 键数 / 帧
现在：vmd_bezier_find_x 固定 64 次二分；sample_camera 线性扫相机键；camera_matrix_sha256 即使摘要命中仍重新采样相机；float 时间基每帧从 0 累加。
位置：`src/eval/motion_sampler.cpp:30-47`、`:273-311`；`src/session/timeline.cpp:673-685`、`:99-109`。
建议：曲线求解换 Newton/小 LUT（若要逐位一致则保留同结果）；相机键索引 + SessionCamera 缓存；float 时间基做累计表或闭式。
判据：重复相机读取 O(log n)/O(1)；float 时间 O(1)；曲线值与旧实现的关系有明确判据。
风险：曲线/时间基是值契约，不能悄悄改；相机键/编辑器相机变化要失效。

### B14. motion_edit 的键/控制器查找索引
Impact: 中 · Effort: S · 放大: 轨道 / 键数 / 控制器
现在：find_track 线性扫；a_bone_key_at_frame/controller_keys_at 线性扫键；locate_controller 线性扫控制器。
位置：`src/eval/motion_edit.cpp:32`、`:893-912`、`:953-969`。
建议：按骨/形态/控制器名建索引；键排序后二分/游标；缓存上一次 span。
判据：每帧控制器/键查询不随轨道×键数线性。
风险：动作编辑后索引失效；键插入/删除要更新。

## C. 物理世界、预滚与物理报告

这一类的成本在后退擦帧、导出预览重建与多模型静态道具上最明显。很多项可以单独落地，不必等世界 checkpoint。

### C1. 物理每帧遍历改成宿主骨/绑定列表
Impact: 高 · Effort: M · 放大: 骨数 / 模型数 / 刚体数
现在：begin_frame 对所有模型所有骨 refresh_bone_poses；place_kinematic_bodies 与 end_frame 遍历所有 bindings；只有 host 骨和 kinematic/write-back 绑定会被读。
位置：`src/physics/bullet_physics_stepper.cpp:163-178`、`:268-347`；`src/physics/bullet_physics_stepper_preroll.cpp:48-58`、`:169-195`。
建议：维护 host 骨列表、kinematic 绑定列表、write-back 绑定列表；无刚体模型整段跳过；只写 host 骨。
判据：无刚体模型的物理每帧遍历为 0；host 以外的骨不被写。
风险：报告需要全骨姿态；报告懒构建或从姿态通道读。

### C2. 预滚只处理 host 骨
Impact: 高 · Effort: M · 放大: 骨数 × 预滚步数
现在：capture_blend_target 复制所有骨；apply_blend_pose 对每个 blend/hold 步插值所有骨。
位置：`src/physics/bullet_physics_stepper_preroll.cpp:60-85`。
建议：只处理刚体宿主骨；没有刚体的模型跳过。
判据：预滚成本与 host 骨数成正比，不再与总骨数×步数。
风险：预滚报告/快照需要全骨时另算。

### C3. 无预滚时不保留 rest_pose
Impact: 低 · Effort: S · 放大: 骨数 / 重建
现在：build 无条件 rest_pose = bone_pose。
位置：`src/physics/bullet_physics_stepper_assembly.cpp:72`。
建议：只在预滚开启/需要 blend 时保留 rest_pose。
判据：profile 无预滚时没有整份 rest_pose 拷贝。
风险：报告/调试是否读 rest_pose；先确认。

### C4. 盒快照懒构建，关节静态几何缓存
Impact: 高 · Effort: M · 放大: 刚体 / 关节 / 重建
现在：预滚结束与起始快照无条件扫所有刚体+关节；joint_box_snapshot 每次重算关节轴/盒。
位置：`src/physics/bullet_physics_stepper_preroll.cpp:41-43`、`:143-145`；`src/physics/physics_feasibility.cpp:151-238`。
建议：快照只在命名物理读数/烘焙需要时构建；关节的静态轴/限位盒按模型缓存。
判据：预览世界重建不付 box snapshot；命名读数仍得到同样的值。
风险：bake/物理探针读快照；保留命名入口。

### C5. 物理报告 bodies/joints/bones 懒构建，body_count 廉价
Impact: 高 · Effort: M · 放大: 刚体 / 关节 / 骨
现在：build_body/build_joint eager 填名字、模式、形状、材料、damping、notes；timeline_run 为 bodies.size() 触发完整 bone report。
位置：`src/physics/bullet_physics_stepper_assembly.cpp:140-163`、`:414`、`:422-430`、`:600-603`；`src/session/timeline_run.cpp:173`；`src/physics/bullet_physics_stepper.cpp:359-380`。
建议：报告三族懒构建；提供 body_count 读数；预览重建不构造报告。
判据：预览重建不构造 PhysicsRunReport 的 bodies/joints；timeline_run 只读计数。
风险：报告是命名读数契约；首次读值必须一致。

### C6. find_body 建索引
Impact: 中 · Effort: S · 放大: 关节 × 刚体
现在：每个关节构建时 find_body 线性扫所有 bindings。
位置：`src/physics/bullet_physics_stepper_assembly.cpp:26-33`、`:442-443`。
建议：(model, rigid_body_index) -> btRigidBody* 索引；重建时同步清空/填充。
判据：关节构建不随刚体数线性。
风险：索引与 bindings 生命周期同步。

### C7. capture_bone_names 延迟/引用
Impact: 中 · Effort: S · 放大: 骨数 / 重建
现在：每次世界重建复制所有模型的所有骨名。
位置：`src/physics/bullet_physics_stepper.cpp:382-394`。
建议：延迟到第一次读报告；或持有稳定的骨架引用（保证场景生命周期）。
判据：预览重建不复制骨名。
风险：报告可能在场景变化后读；需要快照或稳定引用。

### C8. 报告/警告字符串按需生成
Impact: 中 · Effort: S · 放大: 刚体 / 关节 / 帧
现在：end_frame 每帧复制 warnings；warn_once 的 message 在调用前就构造；build_body 每体构造 label。
位置：`src/physics/bullet_physics_stepper.cpp:346`；`src/physics/bullet_physics_stepper_internal.h:280-284`；`src/physics/bullet_physics_stepper_assembly.cpp:162`、`:429-430`。
建议：warn_once 先查 key 或接受 lambda；label 只在异常时格式化；warnings 报告按需拷贝。
判据：正常重建不产生报告字符串/警告 message。
风险：警告顺序与内容要保持。

### C9. reset_world 复用 config/dispatcher/solver/shape
Impact: 中 · Effort: L · 放大: 刚体 / 重建
现在：reset_world 销毁 config、dispatcher、broadphase、solver、shapes、bindings，全部重建。
位置：`src/physics/bullet_physics_stepper_internal.h:251-276`；`src/physics/bullet_physics_stepper_assembly.cpp:35-102`。
建议：能复用的 config/dispatcher/solver/几何 shape 保留；只重置世界/刚体状态。
判据：同输入后退重建不重新分配 shape/config。
风险：Bullet 生命周期与确定性；需要证据。

### C10. 导出预览世界 checkpoint
Impact: 高 · Effort: L · 放大: 帧深 / 后退
现在：导出预览后退从起始帧重建世界并逐帧重放。
位置：`src/session/timeline_world.cpp:355-400`、`:85-101`；`src/physics/bullet_physics_stepper_assembly.cpp:35-102`。
建议：每隔 K 帧保存世界 checkpoint（Bullet 序列化或多世界），恢复最近 checkpoint 再重放尾段。
判据：后退到已访问帧的成本只与 checkpoint 间隔有关；逐位一致证明在。
风险：高风险；solver 内部状态可能不能完整序列化；需要 ADR 0019 级别证明。

### C11. 世界输入摘要每帧重算
Impact: 中 · Effort: S · 放大: 重放帧 / 物理输入
现在：advance_world_policy 每帧重算 wanted_world_inputs_digest 与 resolve_physics_inputs。
位置：`src/session/timeline_world.cpp:162-178`、`:203`。
建议：按 physics/world 相关 revision（模型、刚体、关节、world profile、帧范围）缓存摘要；每帧只读。
判据：同一输入的重放帧不再重新解析/哈希物理输入；摘要值不变。
风险：输入身份要覆盖所有物理相关字段；缓存失效要保守。

## D. CPU 蒙皮到顶点流

这一类的共同点：蒙皮算完之后，还要为每个实例重建静态元数据、重写整条流、复制 resident。

### D1. 顶点流写入使用静态 uv 模板
Impact: 中 · Effort: S · 放大: 顶点
现在：write_vertex_stream 每顶点从 instance.vertices[v] 读 uv 再写回。
位置：`src/session/viewport_scene.cpp:218-240`。
建议：预建静态 uv 模板/独立流，只写 position/normal；或改顶点布局。
判据：顶点流写入不再读 60B Vertex 的 uv。
风险：顶点格式/着色器布局变化。

### D2. fill_instance_data 的静态元数据缓存
Impact: 中 · Effort: S · 放大: 多模型 / 每拍
现在：每次蒙皮都重建 name、model_matrix、textures、model_path。
位置：`src/session/viewport_scene.cpp:259-270`。
建议：静态元数据只在资产/变换变化时更新；姿态变化只换顶点流。
判据：仅姿态变化时实例元数据零分配。
风险：实例名/纹理/变换变化要失效。

### D3. resident_instances 只复制变化的实例
Impact: 中 · Effort: S · 放大: 多模型 / 每拍
现在：assembly->resident_instances = scene.instances 每拍复制所有实例元数据。
位置：`src/session/viewport_scene.cpp:867`。
建议：共享指针/只复制变化实例/交换；静态实例复用。
判据：姿态不变的拍不复制实例 vector。
风险：输出 scene 与 resident 生命周期。

### D4. 装配日志按需生成
Impact: 低 · Effort: S · 放大: 每拍
现在：每拍装配 push 3 条 INFO 日志；骨骼开时再 push overlay 统计。
位置：`src/session/viewport_scene.cpp:897-907`；`src/session/viewport_scene.cpp:298-308`。
建议：GUI 默认不拼日志；命名 dump/调试才生成。
判据：普通拍不分配日志字符串。
风险：读数/控制端口日志契约；保留命名路径。

### D5. 命令路径的 ViewportScene 拷贝改成 move/共享
Impact: 中 · Effort: S · 放大: 多模型 / 命令
现在：assembly.scene 拷进 outcome.upload_scene，再拷进视口。
位置：`src/session/app_session_view.cpp:160`；`src/gui/shell.cpp:1158`。
建议：move/swap 或 shared_ptr；只传实例元数据与共享字节。
判据：单条命令不再复制整份 ViewportScene。
风险：outcome 后续是否读 upload_scene；生命周期。

### D6. overlay facts 深比较改成 revision
Impact: 中 · Effort: S · 放大: 骨数 / 每拍
现在：hand_over_session_scene 深比所有骨 overlay facts。
位置：`src/gui/shell.cpp:976-980`；`src/session/viewport_scene.cpp:750-775`。
建议：BoneOverlayFacts 带 revision（pose/selection/frame/controller）；交画面只比值。
判据：交画面不做 O(骨) 深比较。
风险：controller 位置随帧变，revision 要包含它。

## E. GPU 上传与绘制

这一类的共同点：每帧现生成世界线/手柄/骨骼叠加层，或者把本可以缓存的 RenderCoreFrame 重建两次。

### E1. RenderCoreFrame 每拍只构造一次并缓存静态部分
Impact: 中 · Effort: M · 放大: 每拍 / 实例
现在：upload_the_scene 和 draw 各构造一次 render_core_frame；每次重建 instances、texture_tables、world lines、handles，并拷贝 overlay。
位置：`src/gui/viewport.cpp:207-256`、`:296-299`、`:407`。
建议：每拍只建一次；按 scene identity 缓存静态部分，只更新 camera 相关字段。
判据：一次 paint 只有一次 frame 构造，静态部分不重建。
风险：指针生命周期绑定 scene_。

### E2. 网格/坐标轴线段缓存
Impact: 中 · Effort: S · 放大: 每拍
现在：每帧 overlay_segments(display_) 重新生成网格与坐标轴。
位置：`src/gui/viewport.cpp:241-249`；`src/cpu_render/raster.cpp:369`。
建议：按 the_world_line_identity(display) 缓存线段。
判据：display 未变时线段生成 0 次。
风险：display 选项变更要失效。

### E3. 世界线 float 流缓存
Impact: 低 · Effort: S · 放大: 每上传
现在：世界线即使上传身份命中，也先把 frame.in_the_world 转成 float 流。
位置：`src/gpu_render/render_core.cpp:1116`。
建议：缓存 wire float 流；identity 命中直接跳过。
判据：identity 未变时 wire_stream 不跑。
风险：显示选项/线几何变化。

### E4. 手柄几何与线缓存
Impact: 中 · Effort: S · 放大: 每 draw / 选择
现在：每 draw 重建手柄线；每 paint 调 handle_geometry 做投影。
位置：`src/gpu_render/render_core.cpp:1207-1226`；`src/gui/viewport.cpp:253`；`src/gui/shell.cpp:321-325`。
建议：按 pivot/basis/camera/pixels/grab mode revision 缓存。
判据：相机/选择/姿态不变时手柄不重建。
风险：revision 要包含 IK/选中/拖拽模式。

### E5. 骨骼叠加层缓存或 instancing
Impact: 高 · Effort: M · 放大: 骨数 / 每 draw
现在：每 draw 现生成整条骨骼叠加层三角形并整块重传；206 骨时约 1.5 MB/拍。
位置：`src/gpu_render/render_core.cpp:1211-1226`、`:425-501`。
建议：按 facts revision+viewproj+pixels+scale 缓存；或用 instancing 画静态圆环/方块模板。
判据：暂停/相机不变时 overlay 不重建；骨骼开时 CPU 顶点展开大幅下降。
风险：相机移动会失效；instancing 需要后端支持。

### E6. is_selected 从 O(选中×骨) 改直接查
Impact: 低 · Effort: S · 放大: 选中骨数 × 骨数
现在：每个选中骨都扫全部骨来置 is_selected。
位置：`src/gpu_render/render_core.cpp:430-436`。
建议：用 vector<char> 或哈希集合按 bone 号直接查。
判据：选中映射 O(骨+选中)。
风险：无。

### E7. overlay facts 的静态掩码缓存
Impact: 中 · Effort: S · 放大: 骨数 / 每拍 / 骨骼开
现在：bone_overlay_facts_of 每次装配重建 drawn/ik_link/chosen 和每骨 facts。
位置：`src/session/selection.cpp:258-304`。
建议：静态掩码按模型缓存；动态 head/child_head/axis 只在姿态/frame 变时重算。
判据：姿态不变/相机移动时 facts 不重建。
风险：controller 位置随 frame；revision 要包含 controller 采样。

### E8. bone_overlay 与 texture_tables 的拷贝
Impact: 低 · Effort: S · 放大: 骨数 / 贴图数 / 每 draw
现在：frame.bone_overlay = scene_.bone_overlay 拷贝所有 facts；texture_tables 拷贝所有路径。
位置：`src/gui/viewport.cpp:254`、`:214-229`。
建议：RenderCoreFrame 持有指针/span；或缓存 const char* 表。
判据：每 paint 不复制骨 facts/贴图路径字符串。
风险：生命周期。

### E9. 屏幕缓冲按 revision 跳过上传
Impact: 低 · Effort: S · 放大: 每 draw
现在：screen_triangle_buffer/screen_wire_buffer 每 draw 都 updateDynamicBuffer。
位置：`src/gpu_render/render_core.cpp:1222-1226`。
建议：revision 相同就跳过；只更新 camera uniform。
判据：不动时每拍只更新相机 uniform。
风险：相机/叠加层 revision。

### E10. 非 D3D11 后端的顶点缓冲策略
Impact: 中 · Effort: M · 放大: 每拍 / 姿态变化
现在：非 D3D11 每拍新建 Immutable 顶点缓冲。
位置：`src/gpu_render/render_core.cpp:831-833`、`:866-885`。
建议：评估动态/环形缓冲或按尺寸的缓冲池；需要后端证据。
判据：非 D3D11 姿态变化时不每拍 create/delete。
风险：后端兼容性；test_177 对另一个后端有“每拍重建”的期望。

## F. UI、会话读数与长跑账本

这一类的共同点：命令/指针移动触发多次 state()、整份行模型重建，或者日志/上传账目无限增长。

### F1. 共享 RowModel 缓存
Impact: 高 · Effort: S · 放大: 键数 / 命令 / 拖动
现在：StructureView 每次 refresh 都 build_row_model 全量；TimeView 有按 (session, model, edit_version) 的缓存，结构视图没有。
位置：`src/gui/structure_view.cpp:144-149`；`src/session/row_model.cpp:26-36`、`:282`；`src/gui/time_view.cpp:877-889`。
建议：会话/窗口层共享 (session, model, edit_version) 的 RowModel；结构视图、时间视图、app_session_keys、row_model 算子共用。
判据：拖动/选择/同版本刷新不重建行模型。
风险：edit_version 需逐模型（A2）；选择变化只需重算可见行。

### F2. AppState 一次命令一个快照
Impact: 高 · Effort: M · 放大: 选择 / 命令
现在：finish 两次 state；面板、标题、状态行再各算；selected_morph_indices 在 state 里算两次。
位置：`src/session/app_session.cpp:563-616`、`:708`、`:711`；`src/gui/structure_view.cpp:148`、`:205`；`src/gui/properties_panel.cpp:394-419`；`src/gui/shell.cpp:1093`、`:1125`；`src/session/app_session_edit.cpp:1058-1088`。
建议：一次命令一个 AppState 快照；面板接收它；缓存键含 edit/selection/gesture/save_point/frame/preview/dirty；形态下标只算一次。
判据：一条 doing 命令的 state() 调用次数降到 1。
风险：缓存键漏项会读旧值；save point/account 要纳入。

### F3. 去掉 doing 命令路径的重复 refresh_panels
Impact: 中 · Effort: S · 放大: 命令 / 拖动
现在：doing 算子后 sync_the_widgets_now 刷新面板；apply_outcome 的 show_the_session_now 又刷新。
位置：`src/gui/session_executor.cpp:698-699`；`src/gui/the_catch_up_seam.cpp:54-66`、`:79-100`；`src/gui/shell.cpp:1153-1158`。
建议：二选一；或让 refresh 幂等/按 generation 跳。
判据：一条命令只重建一次面板。
风险：两条路径覆盖的控件集合不同；确认。

### F4. StructureView 逐项 diff 再 setText
Impact: 中 · Effort: S · 放大: 行数 / 刷新
现在：每次 refresh 对每个 item 无条件 setText 三列。
位置：`src/gui/structure_view.cpp:159-166`、`:178-190`。
建议：先比文本/键数再 set。
判据：同版本刷新 setText 次数不随行数增长。
风险：无。

### F5. PropertiesPanel 逐字段 diff
Impact: 低 · Effort: S · 放大: 字段 / 刷新
现在：每 refresh 给所有 spinbox setValue/setText。
位置：`src/gui/properties_panel.cpp:453-474`。
建议：先比 shown_ 与文本再写。
判据：值未变时控件写入为 0。
风险：正在输入的字段仍不能被抢；保留 active_ 逻辑。

### F6. TimelineSession::log_ 有界/按需
Impact: 中 · Effort: S · 放大: 帧深 / 播放
现在：每帧 push 长字符串且不裁剪。
位置：`src/session/timeline.cpp:925-931`、`:786-791`、`:688`。
建议：只在错误/命名 dump 时记；或环形缓冲 + 级别。
判据：播放/擦帧时 log 不线性增长。
风险：依赖 log 的读数/诊断；保留最近 N 条或命名全量。

### F7. GizmoSession::log_ 有界/按需
Impact: 低 · Effort: S · 放大: 拖动帧
现在：每次拖动帧 note，不裁剪。
位置：`src/session/gizmo_session_ops.cpp:628` 等；`src/session/gizmo_session.cpp:496`。
建议：拖动帧不记 INFO，或环形。
判据：拖动长跑 log 不涨。
风险：probe dump 需要关键行；按需保留。

### F8. Viewport::uploads_ 有界，skipped 字符串懒生成
Impact: 中 · Effort: S · 放大: 每拍 / 长跑
现在：每个 upload 记录 identity + UploadFacts.skipped 字符串，永不裁剪。
位置：`src/gui/viewport.h:57-67`；`src/gui/viewport.cpp:306-315`；`src/gpu_render/render_core.cpp:849-936`。
建议：环形/只留最后 N 条或只留计数；skipped 只在命名读数时生成。
判据：30fps 长跑 uploads 记录数有界。
风险：ledger 读数只读最后一条；测试用 uploads().size() 可能要调整。

### F9. true_max 与 stale warning 只扫一次
Impact: 低 · Effort: S · 放大: 键数 / 命令
现在：recompute_the_numbers 调 true_max_key_frame；stale_max_frame_warning 可能再次扫描同一批键。
位置：`src/session/timeline_edit.cpp:359-380`、`:312-318`；`src/session/motion_edit.cpp:276-310`。
建议：按 edit version 缓存 true_max；stale warning 用同一结果；编辑时只更新一次。
判据：每次编辑只扫描一次最大键帧。
风险：相机键/其他模型键的语义；保持当前 true_max 的范围。

## G. 摘要、编码与证据

这一类的共同点：值是契约，算法不能悄悄改；但可以按 edit version 记忆化、把纯读路径的全量摘要延后。

### G1. edit_digest_now 按 edit version 记忆化
Impact: 高 · Effort: S · 放大: 键数 / 工程规模
现在：每次 edit_digest_now 都全量重算 scene_edit_digest（source bytes、骨、顶点、材质、形态、刚体、关节、动作）。
位置：`src/session/timeline_digest.cpp:548-552`、`:227-238`、`:387-404`。
建议：按 edit_version（以及 timeline/object/camera 相关版本）缓存值；值不变。
判据：同一 edit version 重复命名 digest 第二次 O(1)。
风险：值契约；缓存键必须覆盖 scene timeline/object/camera。

### G2. timeline_run 无编辑时复用 before digest
Impact: 中 · Effort: S · 放大: 键数 / dump
现在：不编辑也计算 before/after 两份摘要。
位置：`src/session/timeline_run.cpp:49`、`:192`。
建议：没有 edit record/摘要值未变时复用 before。
判据：无编辑 dump 的摘要计算次数 1 次。
风险：wrote_edit 反证路径仍要能红；用 edit records 判。

### G3. product_evidence 记忆化并按需
Impact: 高 · Effort: S · 放大: 键数 / 编辑
现在：每次完整 VMD 编码+sha；gizmo probe 每次编辑后都调。
位置：`src/session/edit_seam.cpp:258-270`；`src/session/gizmo_run.cpp:24-33`；`src/session/app_session_readings.cpp:71`。
建议：按 edit version/模型记忆；只在真写/撤销/命名 evidence 时算。
判据：重复 evidence 读第二次 O(1)；纯读 op 不算。
风险：产物字节契约；编码仍要一次。

### G4. gizmo_run 只在真写时算 edit digest
Impact: 中 · Effort: S · 放大: op 数 / 键数
现在：每个 op 后都算一次完整 edit digest。
位置：`src/session/gizmo_run.cpp:91-112`。
建议：只在 edit.attempted/wrote、undo 写了、或需要比较时算；纯读复用 before。
判据：纯 pick/select/drag op 的 digest 调用 0。
风险：读数 edit_unchanged 语义；可复用 before。

### G5. gizmo_run 上传证据按需
Impact: 中 · Effort: S · 放大: op 数 / 顶点
现在：每个 run 都 upload_before/after 装配+摘要整批。
位置：`src/session/gizmo_run.cpp:76`、`:147-153`。
建议：只在 request.upload_evidence 或姿态/编辑变化时算；同帧复用 last assembly/digest。
判据：没有编辑/上传变化的 run 不摘要整批。
风险：probe 判据需要 before/after；保留命名路径。

### G6. viewport_scene_digest 按 identity 记忆化
Impact: 中 · Effort: S · 放大: 顶点 / 命名读数
现在：每次遍历所有实例顶点和索引。
位置：`src/session/viewport_scene.cpp:421-430`；`src/session/app_session_view.cpp:183`、`src/session/digest_sources.cpp:61`、`src/gui/interface_reading_operators.cpp:226`、`src/gui/live_widgets_json.cpp:29`。
建议：按 scene.identity 缓存 digest。
判据：同一 identity 第二次 O(1)。
风险：identity 必须真的代表字节；不能拿身份替代内容判据（ADR 0021）。

### G7. ik_graph_text/sha256 按图 revision 缓存
Impact: 中 · Effort: S · 放大: 约束 / 编辑
现在：每次序列化整张图；sha256 又序列化一遍；编辑前后都算。
位置：`src/session/timeline_digest.cpp:431-443`；`src/session/timeline_edit.cpp:138`、`:282`。
建议：图 revision 缓存文本/哈希；sha 读缓存文本。
判据：同一图两次读不重复序列化。
风险：set_ik_graph_text 后 revision++；图是文本契约。

### G8. pose_watermark 只在需要时算
Impact: 低 · Effort: S · 放大: 骨数 / 每帧
现在：go_to 每次重算都 SHA 所有骨水印，即使实时预览不存帧缓存、不点名检查。
位置：`src/session/timeline.cpp:875-880`；`src/session/timeline_digest.cpp:587-600`。
建议：只在 cache_in_play/named_frame_checks_/需要 frame state 时算；或按 pose serial 记忆。
判据：实时预览普通拍不付 pose_watermark。
风险：水印是自证读数；命名路径保留。

### G9. 命名帧摘要按帧/身份缓存
Impact: 中 · Effort: S · 放大: 顶点 / 命名读数
现在：digest_frame 每次命名都重新蒙皮所有模型 + 6 份 SHA。
位置：`src/session/timeline_digest.cpp:610-657`。
建议：按 (frame, identity, pose_sha256) 记忆；蒙皮用 B4 的 skin cache。
判据：同一帧重复命名 digest 第二次 O(1)。
风险：值契约；内存。

### G10. 进阶：edit digest 的 SHA 状态快照
Impact: 中 · Effort: L · 放大: 工程规模
现在：要 edit digest 不随工程规模线性，当前 Sha256 没有可复制状态，无法从模型边界续算。
位置：`src/session/timeline_digest.cpp:227-238`、`:387-404`；`src/core/sha256.h`。
建议：给 Sha256 增加拷贝/快照；在模型边界保存状态，只重算变化的模型/动作后缀；值逐位不变。
判据：编辑模型 1 的摘要只重算其模型段；与旧实现逐位相同。
风险：高难度；改哈希内部状态属于值的定义边界，必须带反证。

### G11. timeline_run 的 IK 图派生量一次算
Impact: 低 · Effort: S · 放大: 图规模 / dump
现在：run.ik_graph_driven_frames 扫所有键；run.ik_graph_text_sha256 与 text_bytes 各序列化一次。
位置：`src/session/timeline_run.cpp:184-190`。
建议：graph 上缓存 driven_frames/text/hash；run 直接读；text 只序列化一次。
判据：同一图一次 run 不重复序列化/扫键。
风险：图 revision 失效要同步。

## H. 加载、资产共享与内存

这一类的共同点：多模型时同一份 PMX/贴图/源字节被重复解析、重复保留，或者长跑账本无界。

### H1. PMX 解析资产缓存
Impact: 高 · Effort: L · 放大: 多模型 / 加载
现在：每次 load_model_file 完整读取、nanoem 解析、全量 convert；add_model/project load 无缓存。
位置：`src/io/pmx_reader.cpp:887-978`；`src/session/app_session_load.cpp:304`；`src/session/timeline.cpp:254`。
建议：按 (路径, 大小, mtime) 缓存不可变资产；实例只保留 motion/pose/transform。
判据：同文件第二次添加不重解析。
风险：资产可变字段不能共享；缓存身份要含 mtime/内容。

### H2. source_bytes 按资产共享
Impact: 中 · Effort: M · 放大: 多模型 / 重复资产
现在：每个 ModelInstance 保留整份 source_bytes。
位置：`src/core/scene.h:448`；`src/io/pmx_reader.cpp:971`。
建议：shared_ptr<const vector<uint8_t>> 按资产共享。
判据：重复资产内存不再×实例数；digest 值不变。
风险：生命周期/const；digest 仍按原顺序喂字节。

### H3. AssetGeometry 身份与共享数组
Impact: 中 · Effort: M · 放大: 多模型 / 资产
现在：AssetGeometryCache 身份只有路径+大小+计数；每个资产复制索引/材质段。
位置：`src/session/viewport_scene.cpp:173-181`、`:369-372`。
建议：身份加 mtime/内容摘要；索引/材质可引用模型数组或共享。
判据：同路径换文件不会命中旧几何；同资产多实例只一份。
风险：缓存正确性；模型数组生命周期。

### H4. 数据路径 viewport 不复制整份模型
Impact: 低 · Effort: S · 放大: 资产大小
现在：数据路径固定两份实例并 push_back(model) 复制整份模型。
位置：`src/session/viewport_scene.cpp:493-508`。
建议：move/共享资产；只复制实例级变换。
判据：数据路径不再复制 source_bytes/motion。
风险：一次性路径，优先级低于会话装配。

### H5. TextureCache 的锁/异步/淘汰
Impact: 中 · Effort: M · 放大: 多模型 / 贴图
现在：load 持 mutex 解码，每次未命中 stat；无淘汰。
位置：`src/cpu_render/texture_cache.cpp:49-86`；类 `:26-43`。
建议：锁外解码/异步预解码；按引用/上限淘汰。
判据：多模型首帧不串行解码；长跑内存有界。
风险：解码线程安全；缓存一致性（mtime）。

### H6. TimelineRun 样本有界
Impact: 中 · Effort: S · 放大: 帧深 / dump
现在：每个 go_to/advance 都复制 TimelineFrameSample 进 samples，长跑字符串/内存大。
位置：`src/session/timeline_run.cpp:74-79`。
建议：仅在命名/摘要/失败时保留完整样本；普通 scrub 只留计数/最后状态；或 move。
判据：7000 帧 scrub 的 samples 内存有界。
风险：dump 读数契约；命名路径保留全量。

### H7. AssetGeometryCache 槽查找索引
Impact: 低 · Effort: S · 放大: 资产数
现在：geometry_for 线性扫 geometry_slots_ 找 asset identity。
位置：`src/session/viewport_scene.cpp:360-377`。
建议：按 asset identity 建 map/排序索引；槽淘汰时同步；identity 与 H3 一起补 mtime/内容。
判据：资产数增长时查找不是 O(资产)。
风险：生命周期；identity 正确性。

## I. 离屏渲染设备与 CPU 光栅

这一类的共同点：一次 render_frame 可能建两次设备，或者每次调用都重建目标/贴图表/画布。

### I1. GPU 可用性检查不要真建设备
Impact: 中 · Effort: S · 放大: 每次 render_frame
现在：render_a_frame 先调 why_not_available；GPU 的 why_it_cannot_draw_now 会真的建设备、目标、RenderCore。
位置：`src/render/frame_image.cpp:24`；`src/gpu_render/gpu_frame.cpp:132-158`。
建议：进程级缓存可用性，或真实绘制失败时回填；避免探测建设备。
判据：一次 GPU render 只建一次设备/管线。
风险：设备/后端可能变化；缓存加过期/显式失效。

### I2. 离屏 RenderCore 持久化
Impact: 高 · Effort: L · 放大: 连续 render_frame
现在：每次 draw_the_frame_with_the_gpu 新建 QRhi、OffscreenTarget、RenderCore。
位置：`src/gpu_render/gpu_frame.cpp:161-198`。
建议：持久 RenderCore/目标/设备，按尺寸/设备/资产变化重建。
判据：连续 render_frame 不重复建管线和上传静态几何。
风险：生命周期/线程；窗口与离屏设备共享边界。

### I3. GPU 贴图表按设备缓存
Impact: 中 · Effort: M · 放大: 连续 render_frame / 贴图
现在：每个 RenderCore 的 TextureTable 重新上传所有贴图。
位置：`src/gpu_render/texture_table.cpp:160-170`。
建议：按设备/尺寸缓存 GPU 贴图；同一设备跨 RenderCore 共享。
判据：第二个离屏帧不重传未变贴图。
风险：设备丢失/贴图 mtime。

### I4. CPU 光栅复用 Canvas 与网格线
Impact: 低 · Effort: S · 放大: 连续 CPU 渲染
现在：raster_the_frame 每次新建 Canvas，并重新生成 overlay_segments。
位置：`src/cpu_render/raster.cpp:342`、`:369`。
建议：复用 canvas；缓存网格线。
判据：CPU 连续帧不重新分配画布。
风险：尺寸变化；内存。

## J. 架构级：GPU 蒙皮、并行与后台化

这些不是单帧小修，但决定多模型的上限。列在这里是为了完整，不代表现在就该做。

### J1. GPU 蒙皮
Impact: 高 · Effort: L · 放大: 顶点数 / 模型数
现在：CPU 蒙皮所有顶点 + 整条顶点流上传。
位置：`src/eval/skinning.cpp:63-185`；`src/session/viewport_scene.cpp:218-240`；`src/gpu_render/render_core.cpp:846-891`。
建议：静态 bind pose 顶点/索引上传一次，每拍只传骨骼矩阵/形态权重；CPU 渲染器保留 CPU 路径。
判据：每拍上传字节从 O(顶点) 降为 O(骨)；CPU/GPU 差异有明确判据。
风险：浮点差异；着色器/顶点格式改造；大工程。

### J2. 逐模型并行 FK/蒙皮/顶点流写入
Impact: 高 · Effort: L · 放大: 多模型 / 核数
现在：FK、蒙皮、装配、顶点流按模型串行。
位置：`src/eval/skeleton_evaluator.cpp:741-770`、`:805-838`；`src/session/viewport_scene.cpp:839-864`。
建议：逐模型并行（物理步进仍串行）；注意 warning/日志顺序和确定性。
判据：两模型 FK 墙钟近似 1 模型（核数足够时）；读数逐位一致。
风险：线程安全、内存带宽、日志顺序。

### J3. 后台/异步加载与预解码
Impact: 中 · Effort: M · 放大: 多模型 / 加载
现在：PMX 解析、VMD 解析、纹理解码都在窗口线程同步做。
位置：`src/io/pmx_reader.cpp:887-978`；`src/cpu_render/texture_cache.cpp:49-86`。
建议：后台/异步加载与预解码；窗口先出占位/进度。
判据：多模型打开/追加时窗口线程不被解析/解码长阻塞。
风险：加载顺序、错误传播、取消。

## K. 契约、读数与测试配套

这些不是额外功能，而是上面各项落地时必须一起看的边界。它们同样按类型列，不按动手顺序。

### K1. test_177 的整条流期望改成逐实例
Impact: 中 · Effort: S · 放大: 验证
现在：test_177 明确期望批次身份变化就整条顶点流重传。
位置：`tests/test_177_the_viewport_rebuilds_only_what_changed.py:97-105`。
建议：逐实例上传落地后，把期望改成“只传变化实例”；保留“没变不传”的断言。
判据：新判据绿，旧整条流期望被替换。
风险：读数/身份格式变化。

### K2. 摘要值契约：只记忆化，不改算法
Impact: 中 · Effort: S · 放大: 验证
现在：摘要值是判据通货。
位置：`docs/adr/0021-digests-on-demand.md`；`src/session/timeline_digest.cpp:387-404`。
建议：只做记忆化/按需，不改喂字节顺序；算法变化另立 ADR/反证。
判据：同一输入摘要逐位不变。
风险：高。

### K3. 导出预览逐位可复现的证明
Impact: 中 · Effort: M · 放大: 验证
现在：导出预览要求逐位可复现。
位置：`docs/adr/0019-previews-and-the-beat.md`；`src/session/timeline_world.cpp:355-400`。
建议：世界 checkpoint/恢复必须先证明逐位一致；否则只做姿态/蒙皮缓存，不动世界。
判据：同一帧多次到达水印一致；导出读数不变。
风险：高；solver 内部状态。

### K4. 批次身份文本与解析点同步
Impact: 中 · Effort: S · 放大: 验证
现在：批次身份文本被测试/读数解析；逐实例身份会改文本。
位置：`tests/test_62_viewport_timeline_binding.py` 的 BATCH_NUMBERS；`tests/test_177_the_viewport_rebuilds_only_what_changed.py`。
建议：设计新身份文本并同步所有解析点；或保持外层文本、内部加逐实例表。
判据：所有读数/测试解析新文本通过。
风险：外部脚本可能解析同一文本。

### K5. 缓存键与命中/失效计数
Impact: 中 · Effort: S · 放大: 验证
现在：缓存失效键（edit_version、pose serial、selection、gesture、save point、frame、preview）分散。
位置：`src/session/timeline.h:439`、`:711-714`；`src/session/viewport_scene.cpp:329-338`；`src/session/app_session.cpp:563-616`。
建议：建立明确的 generation/revision 表；每个缓存写清 key；加命中/失效计数便于判据。
判据：新增缓存都有 key 说明与计数；test_265/test_266 仍绿。
风险：漏键导致旧读数；计数只增不判墙钟。

