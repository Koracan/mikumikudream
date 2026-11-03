# 预览管线增量/缓存优化 Checklist（Draft）

性质：草稿。不是 spec，不是 ticket；不承诺排期。方框已勾 = 这一项已落地，括号里写着落在哪一张票（票在 `.scratch/.closed/preview-incremental/issues/` 与 `.scratch/the-beat-pays-only-for-what-changed/issues/`）。

用法：每个方框是一个可独立完成的小项；指针指向 `report.md` 中该项的完整描述行范围。类型分组与报告一致，不是动手顺序。

共 90 项。第二批（`.scratch/the-beat-pays-only-for-what-changed/`）勾掉高 Impact 剩下的 18 项之后还剩 57 项未动（高/L 1、中 40、低 15）。

## A. 身份、失效与缓存键

- [x] A1 逐模型姿态号与 moved，替代单一 pose_serial（Impact 高 / Effort M）— report.md:38-44（票 03：`ModelEvaluation::pose_serial` 逐模型，合并号是它们的和）
- [x] A2 逐模型编辑版本与逐模型 runtime/sampler 槽（Impact 高 / Effort L）— report.md:46-52（票 03：`Resident` 一模型一格、`edit_version_of(i)`、`runtime_builds_per_model` 两个模型能分开）
- [x] A3 逐实例装配身份：只重蒙变化的模型（Impact 高 / Effort L）— report.md:54-60（票 04：`InstancePoseIdentity` 按模型的号；只动一份时 `skins=1`；换在场实例资产那一条没有公开路可判）
- [x] A4 逐实例 GPU 顶点流身份：只重传变化的实例（Impact 高 / Effort M）— report.md:62-68（票 04：骨矩阵流的版本按实例算，`version_read_bone_matrix_rows` 在只动一份的两模型工程上读那一份的骨数 + 1（5，整批是 10），把无关那份的骨数从四翻到八它不涨；命中的那一行说 `version_held`、重传的那一行说 `version_moved`，单模型工程每拍与整批摘要那一臂逐字相同）
- [ ] A5 逐实例材质资源：不要一个资产变化就全删全建（Impact 中 / Effort M）— report.md:70-76
- [x] A6 帧缓存按模型/帧范围失效，不再全清（Impact 高 / Effort M）— report.md:78-84（票 09：条目仍是一帧一条，命中与失效逐模型判——编辑没碰到物理时只有被点名那一份模型的那一半拿走答案（失效 `1,0`、命中 `1,2`），碰到物理才整条作废、世界重建一次；命中之后的帧与摘要跟关掉缓存那一臂逐位相同）
- [x] A7 ensure_evaluation_at 把 world_results_stale_ 纳入判据（Impact 中 / Effort S）— report.md:86-92（票 06：进命中条件并有 `world_stands_on_the_frame` 一格；今天没有能红它的产品路，票面写着）
- [x] A8 SameFrameRerun 收窄到导出预览（Impact 高 / Effort S）— report.md:94-100（票 21：同帧重跑那条重建理由只由导出预览的起点策略判；库层器械 `same_frame_rerun_test` 上实时预览同帧编辑读 `reason=none`、`rewinds=0`，导出那一段仍是 `no-snapshot`、`rewinds=1`，一格不动）
- [x] A9 帧缓存保存实际姿态/蒙皮，命中不再重放（Impact 高 / Effort L）— report.md:102-108（票 06：条目持有逐模型 `ModelEvaluation` 与 `PoseChannel`，命中时产品自报“这一帧来自缓存”）
- [x] A10 编辑不触物理时保留世界并 republish（Impact 高 / Effort M）— report.md:110-116（票 08：一次闭包判定答“这次编辑碰没碰到物理”，答“碰不到”时世界留住、只重算并 republish 那一帧——`touched=0 untouched=1 rewinds=0 world_builds=1`，五个画面字节与第 5 帧摘要跟“从起始帧连续跑到该帧”逐位相同）

## B. 求值、IK 与采样

- [x] B1 物理写回后只更新受影响子树（Impact 高 / Effort M）— report.md:122-128（票 12：写回之后那一趟与写回那一趟都只从脏根走子树；没有刚体的模型在那趟写 0 次世界矩阵（`single-leg-ik` 6 → 0），四份 spec 样机每帧只写它自己脏子树那 1、1、2、2 次，六份样机上两臂的逐帧 sha256 与骨矩阵产物逐字节相同）
- [ ] B2 apply_physics_pose 只遍历 driven 骨（Impact 中 / Effort S）— report.md:130-136
- [ ] B3 prepare_frame 只重置脏骨（Impact 中 / Effort M）— report.md:138-144
- [x] B4 保留蒙皮结果，按 skin_serial 共享（Impact 高 / Effort M）— report.md:146-152（票 14：蒙皮只剩一个入口，结果按骨矩阵 + 形态权重 + 资产身份留下；同一帧第一个读者各涨 1、第二个读者涨 0，两次交出的摘要逐字相同，帧缓存条目形状与命中一个字节没动）
- [ ] B5 蒙皮固定成本：inverse bind、清零与前缀和（Impact 中 / Effort S）— report.md:154-160
- [ ] B6 before_write_back_ 改为按需收集（Impact 中 / Effort S）— report.md:162-168
- [ ] B7 采样器构造与采样复用（Impact 中 / Effort M）— report.md:170-176
- [ ] B8 solve_ik_for 的链索引与 scratch（Impact 中 / Effort S）— report.md:178-184
- [ ] B9 apply_morphs 只扫非零形态（Impact 低 / Effort S）— report.md:186-192
- [x] B10 republish_after_physics 逐模型脏检查（Impact 高 / Effort M）— report.md:194-200（票 13：写回之后那一趟 FK 逐模型问要不要重跑，静态那份的 `fk_per_model` 停在 1（两模型工程 `held/*` 从 `1,1 / 2,2 / 3,3 / 4,4` 变成 `1,1 / 2,1 / 3,1 / 4,1`），被碰到的照常涨，逐模型那一列之和仍逐位等于整批那一格）
- [x] B11 IK 半边与控制器的早退/共享采样（Impact 高 / Effort M）— report.md:202-208（票 15：先数 controller 来源的约束、为零直接返回（只带 model 约束的图上整份姿态复制 2 → 0），控制器值这一帧只采一次（新格 `ik_half_controller_samples`，goal 与 pole 共用一份），采样器借求值器那一份（48 → 0））
- [x] B12 solve_internal_ik 缓存层级、原位求解（Impact 高 / Effort M）— report.md:210-216（票 16：骨架层级按骨表内容缓存，5 骨与 6 骨两份样机四帧只建 2 次（改前 8 = 2 × 帧数），求解在一份草稿姿态上原位做、整份复制 2 → 0，四帧 `pose_sha256` 两臂逐位相同）
- [ ] B13 曲线、相机与时间基采样（Impact 中 / Effort M）— report.md:218-224
- [ ] B14 motion_edit 的键/控制器查找索引（Impact 中 / Effort S）— report.md:226-232

## C. 物理世界、预滚与物理报告

- [x] C1 物理每帧遍历改成宿主骨/绑定列表（Impact 高 / Effort M）— report.md:238-244（票 06：世界建起来时算一张宿主骨与绑定索引，每帧刷新只写宿主骨、放置与写回各走自己的列表；两模型工程 `bones_touched` 4 → 2 而同帧骨行仍是 9，零刚体的那份整段跳过（`models_skipped=1`））
- [x] C2 预滚只处理 host 骨（Impact 高 / Effort M）— report.md:246-252（票 07：预滚只插值宿主骨；同一份工程把骨数从 4 翻到 8、刚体不动时 `preroll_bone_reads` 12 对 12，全骨插值会是 24 与 48；`rest_pose` 与 `blend_target` 仍是全骨数组，只省遍历不省内存）
- [ ] C3 无预滚时不保留 rest_pose（Impact 低 / Effort S）— report.md:254-260
- [x] C4 盒快照懒构建，关节静态几何缓存（Impact 高 / Effort M）— report.md:262-268（票 10：两个点到达时只抄姿态，快照被点名才建——预览两趟 `box_snapshots`、`joint_geometry_builds`、`joint_geometry_reuses` 三格全 0，被点名那一趟收尾 `box_builds=[2,1,1]`；关节静态几何跨 `reset_world` 复用，一份几何 1 次构建 3 次命中）
- [x] C5 物理报告 bodies/joints/bones 懒构建，body_count 廉价（Impact 高 / Effort M）— report.md:270-276（票 11：刚体与关节两族改在 `report()` 第一次被问时组装，骨那族仍是懒的；预览两趟三格全 0 而同一份读数 `world_builds>=1`，被点名时探针的行等于资产声明的行，`physics_body_count` 一份报告也不建）
- [ ] C6 find_body 建索引（Impact 中 / Effort S）— report.md:278-284
- [ ] C7 capture_bone_names 延迟/引用（Impact 中 / Effort S）— report.md:286-292
- [ ] C8 报告/警告字符串按需生成（Impact 中 / Effort S）— report.md:294-300
- [ ] C9 reset_world 复用 config/dispatcher/solver/shape（Impact 中 / Effort L）— report.md:302-308
- [x] C10 导出预览世界 checkpoint（Impact 高 / Effort L）— report.md:310-316（票 09 + 12：就地恢复整个世界——刚体、约束、流形点与顺序、接触对内容与数组顺序、两棵 broadphase 树与两个游标、proxy；miku + lamb 四条走法恢复后逐位相同，兜底保留。那条“solver 状态可能不能完整序列化”的风险结了：能，唯一需要的是 `btHashedOverlappingPairCache::rebuildHashTable()` 一处补丁，见 ADR 0032）
- [ ] C11 世界输入摘要每帧重算（Impact 中 / Effort S）— report.md:318-324

## D. CPU 蒙皮到顶点流

- [ ] D1 顶点流写入使用静态 uv 模板（Impact 中 / Effort S）— report.md:330-336
- [ ] D2 fill_instance_data 的静态元数据缓存（Impact 中 / Effort S）— report.md:338-344
- [ ] D3 resident_instances 只复制变化的实例（Impact 中 / Effort S）— report.md:346-352
- [ ] D4 装配日志按需生成（Impact 低 / Effort S）— report.md:354-360
- [ ] D5 命令路径的 ViewportScene 拷贝改成 move/共享（Impact 中 / Effort S）— report.md:362-368
- [ ] D6 overlay facts 深比较改成 revision（Impact 中 / Effort S）— report.md:370-376

## E. GPU 上传与绘制

- [ ] E1 RenderCoreFrame 每拍只构造一次并缓存静态部分（Impact 中 / Effort M）— report.md:382-388
- [ ] E2 网格/坐标轴线段缓存（Impact 中 / Effort S）— report.md:390-396
- [ ] E3 世界线 float 流缓存（Impact 低 / Effort S）— report.md:398-404
- [ ] E4 手柄几何与线缓存（Impact 中 / Effort S）— report.md:406-412
- [x] E5 骨骼叠加层缓存或 instancing（Impact 高 / Effort M）— report.md:414-420（票 05：叠加层换成静态模板 + 每骨一份实例记录（全仓第一次实例绘制，QRhi/D3D11）；暂停且镜头不动 `bone_overlay_rebuilds` 不涨，镜头移动时 CPU 展开顶点数 ≤ 3 × 骨数（四骨 10、八骨 22 ≤ 24），三格读数与六个像素模块 21 条一字未改地绿）
- [ ] E6 is_selected 从 O(选中×骨) 改直接查（Impact 低 / Effort S）— report.md:422-428
- [ ] E7 overlay facts 的静态掩码缓存（Impact 中 / Effort S）— report.md:430-436
- [ ] E8 bone_overlay 与 texture_tables 的拷贝（Impact 低 / Effort S）— report.md:438-444
- [ ] E9 屏幕缓冲按 revision 跳过上传（Impact 低 / Effort S）— report.md:446-452
- [ ] E10 非 D3D11 后端的顶点缓冲策略（Impact 中 / Effort M）— report.md:454-460

## F. UI、会话读数与长跑账本

- [x] F1 共享 RowModel 缓存（Impact 高 / Effort S）— report.md:466-472（票 18：两块视图与算子问同一个 `the_row_model(model)`，键是（会话、模型、逐模型编辑版本、装载代数、模型数、型号、工程名）；一条会话里第一问拼 1 份、第二问 0 份，真窗口里一次拖动两格各 +0，行内容判据一字未改）
- [x] F2 AppState 一次命令一个快照（Impact 高 / Effort M）— report.md:474-480（票 17：会话状态按版本命中，每个写点推进它自己那个号，面板/标题/状态行读同一份；一条 `edit_pose` 的 `state_and_log.calls` 10 → 1、一次读 7 → 0，21 步命令逐条比 `ok` / `refused` / log / state 零处不同）
- [ ] F3 去掉 doing 命令路径的重复 refresh_panels（Impact 中 / Effort S）— report.md:482-488
- [ ] F4 StructureView 逐项 diff 再 setText（Impact 中 / Effort S）— report.md:490-496
- [ ] F5 PropertiesPanel 逐字段 diff（Impact 低 / Effort S）— report.md:498-504
- [ ] F6 TimelineSession::log_ 有界/按需（Impact 中 / Effort S）— report.md:506-512
- [ ] F7 GizmoSession::log_ 有界/按需（Impact 低 / Effort S）— report.md:514-520
- [ ] F8 Viewport::uploads_ 有界，skipped 字符串懒生成（Impact 中 / Effort S）— report.md:522-528
- [ ] F9 true_max 与 stale warning 只扫一次（Impact 低 / Effort S）— report.md:530-536

## G. 摘要、编码与证据

- [x] G1 edit_digest_now 按 edit version 记忆化（Impact 高 / Effort S）— report.md:542-548（票 19：编辑摘要按版本记忆化，键是编辑版本 + 模型数 + 逐模型编辑版本那一串；首次点名 1 次、同一版本再点名 0 次、编辑之后下一次 1 次，注入臂与干净臂的值逐位相同）
- [ ] G2 timeline_run 无编辑时复用 before digest（Impact 中 / Effort S）— report.md:550-556
- [x] G3 product_evidence 记忆化并按需（Impact 高 / Effort S）— report.md:558-564（票 20：产物证据按版本记忆化，键复用编辑摘要那一份 + 哪一份模型；同一版本第二次点名 `motion_encode` 涨 0，两臂的产物字节数与 sha256 逐位相同，盘上报告里那一份 1718259 字节也相同）
- [ ] G4 gizmo_run 只在真写时算 edit digest（Impact 中 / Effort S）— report.md:566-572
- [ ] G5 gizmo_run 上传证据按需（Impact 中 / Effort S）— report.md:574-580
- [ ] G6 viewport_scene_digest 按 identity 记忆化（Impact 中 / Effort S）— report.md:582-588
- [ ] G7 ik_graph_text/sha256 按图 revision 缓存（Impact 中 / Effort S）— report.md:590-596
- [ ] G8 pose_watermark 只在需要时算（Impact 低 / Effort S）— report.md:598-604
- [ ] G9 命名帧摘要按帧/身份缓存（Impact 中 / Effort S）— report.md:606-612
- [ ] G10 进阶：edit digest 的 SHA 状态快照（Impact 中 / Effort L）— report.md:614-620
- [ ] G11 timeline_run 的 IK 图派生量一次算（Impact 低 / Effort S）— report.md:622-628

## H. 加载、资产共享与内存

- [x] H1 PMX 解析资产缓存（Impact 高 / Effort L）— report.md:634-640（票 07：一次会话一份，同一文件第二次加不过解析门；`asset_parses` / `asset_parse_hits`）
- [x] H2 source_bytes 按资产共享（Impact 中 / Effort M）— report.md:642-648（票 07：源字节在 `ModelAsset` 里，多实例与撤销记录共一份）
- [x] H3 AssetGeometry 身份与共享数组（Impact 中 / Effort M）— report.md:650-656（票 07：几何号与解析键同源，`AssetGeometryCache::geometry_for` 报复用）
- [ ] H4 数据路径 viewport 不复制整份模型（Impact 低 / Effort S）— report.md:658-664
- [ ] H5 TextureCache 的锁/异步/淘汰（Impact 中 / Effort M）— report.md:666-672
- [ ] H6 TimelineRun 样本有界（Impact 中 / Effort S）— report.md:674-680
- [ ] H7 AssetGeometryCache 槽查找索引（Impact 低 / Effort S）— report.md:682-688

## I. 离屏渲染设备与 CPU 光栅

- [ ] I1 GPU 可用性检查不要真建设备（Impact 中 / Effort S）— report.md:694-700
- [x] I2 离屏 RenderCore 持久化（Impact 高 / Effort L）— report.md:702-708（票 08：设备/目标/管线常驻，同尺寸连要五张只建一次；另修了 render target 指针复用同一地址导致管线留在旧 render pass 上的缺陷）
- [ ] I3 GPU 贴图表按设备缓存（Impact 中 / Effort M）— report.md:710-716
- [ ] I4 CPU 光栅复用 Canvas 与网格线（Impact 低 / Effort S）— report.md:718-724

## J. 架构级：GPU 蒙皮、并行与后台化

- [x] J1 GPU 蒙皮（Impact 高 / Effort L）— report.md:730-736（票 10：顶点着色器里蒙皮，BDEF1/2/4 与 SDEF；装配交出静置网格 + 每拍骨矩阵流，miku 每拍 805248 → 13248 字节）
- [ ] J2 逐模型并行 FK/蒙皮/顶点流写入（Impact 高 / Effort L）— report.md:738-744（票 11 做了前两样：常驻工人、每拍一轮、逐字节相同；**顶点流写入仍串行**，且本机量不到比串行快，见 ADR 0037）
- [ ] J3 后台/异步加载与预解码（Impact 中 / Effort M）— report.md:746-752

## K. 契约、读数与测试配套

- [x] K1 test_177 的整条流期望改成逐实例（Impact 中 / Effort S）— report.md:758-764（票 05：改成“没变的不重传、变了必须传”，反例臂一字未动）
- [ ] K2 摘要值契约：只记忆化，不改算法（Impact 中 / Effort S）— report.md:766-772
- [x] K3 导出预览逐位可复现的证明（Impact 中 / Effort M）— report.md:774-780（票 09/12：世界 checkpoint 恢复先证明逐位一致才落地——miku + lamb 四条走法“恢复后只重放尾段”与“从起始帧连续跑到那一帧”逐位相同，同一帧多次到达水印一致、导出读数不变；ADR 0032 记的就是这个证明）
- [x] K4 批次身份文本与解析点同步（Impact 中 / Effort S）— report.md:782-788（票 05 加第九格 `/poses:` 并同步七处 `$` 锚定正则；`tools/window_batch.py` 那一份漏到收尾才补）
- [x] K5 缓存键与命中/失效计数（Impact 中 / Effort S）— report.md:790-796（票 01/06/07：`cache_hits`/`cache_misses`、`asset_parse_hits`、快照的 `world_snapshots`/`world_restores`、帧缓存的 `world_stands_on_the_frame`）

