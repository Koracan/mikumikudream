# VMD「物理演算後」字节事实勘查

- 分支 impl/vmd-after-physics，worktree .dsh/wt/vmd-after-physics，基线 HEAD = 26626c3。
- 本次只做事实勘查：没有改任何被跟踪文件；本分支新增的只有本报告与同目录的扫描工具 vmd_physics_flag_scan.py。
- 三档标注：**源码/实测直读** / **由之推断** / **本仓无法裁决**。
- 可复跑命令（仓库根目录；在本 worktree 里把 .scratch/... 写成 worktree 内的同一相对路径即可）：

~~~text
python .scratch/physics-collapse/vmd_physics_flag_scan.py assets/fixtures/*.vmd .dsh/lamb/*.vmd
python .scratch/physics-collapse/vmd_physics_flag_scan.py --summary .
~~~

  工具只读文件。它按 VMD 骨键的固定布局扫：记录 111 字节 = 15 名字 + 4 帧 + 12 平移 + 16 旋转 + 64 插值块，
  插值块从记录偏移 47 开始，所以「块内 byte 63」= 记录偏移 110；同时把每个块与规范重建逐字节对比，
  报出「哪些块内偏移与规范块不同」。命令原样输出见 §1.4。

---

## 1. 本仓的读 / 写

### 1.1 读侧

- 主读侧从未解出 byte 63。骨键由 vendored nanoem 解析，nanoem 只读插值块的前 16 字节，然后
  nanoemBufferSkip(buffer, 48, status) 跳过第 16..63 字节（含 63）：

  > nanoem.c:5720-5725
  > for (i = 0; i < 4; i++) { for (j = ...; j < ...MAX_ENUM; j++) { keyframe->interplation[j].u.values[i] = nanoemBufferReadByte(buffer, status); } }
  > nanoemBufferSkip(buffer, 48, status);

  ——【源码/实测直读】。

- 内部字段是这样来的：nanoem 创建骨键时把 is_physics_simulation_enabled 置为 nanoem_true
  (nanoem.c:5660)，VMD 解析路径从不改写它，读侧只是把这个恒 true 的 getter 抄进内部模型：

  > src/io/vmd_reader.cpp:496
  > keyframe.physics_simulation_enabled = nanoemMotionBoneKeyframeIsPhysicsSimulationEnabled(source) != 0;

  ⇒ 从 VMD 读进来的每一根骨键，physics_simulation_enabled 都是 true。
  ——【源码/实测直读】。

- 告警的触发条件与字节的实际取值无关：只要有至少一条骨轨（!result.bone_tracks.empty()）就发：

  > src/io/vmd_reader.cpp:695-700
  > if (!result.bone_tracks.empty()) {
  >     model.warn("vmd.physics_flag_not_exposed",
  >                "VMD stores a per-keyframe 'physics off' bit in byte 63 of the 64 byte interpolation block, but "
  >                "nanoem skips bytes 16..63 while parsing (nanoem.c nanoemMotionBoneKeyframeParseVMD), so every bone "
  >                "keyframe is reported with physics_simulation_enabled=true; a motion that disables physics per "
  >                "keyframe will be evaluated and baked as if physics were on");
  > }

  即：这条警告不是「发现某个键的 byte 63 非 0」的证据，它对每一份带骨轨的动作都发。
  ——【源码/实测直读】。

- 原始 64 字节另有一条旁路：io::read_vmd_file 的快照把整块 64 字节与规范重建比对，不等才把
  原字节存进 raw_interpolation：

  > src/io/vmd_file.cpp:370-375
  > const std::uint8_t* block = c.data + c.offset;
  > read_bone_interpolation(block, key.curve);
  > const std::array<std::uint8_t, kBoneInterpolationSize> canonical = canonical_bone_interpolation_block(key.curve);
  > if (std::memcmp(canonical.data(), block, canonical.size()) != 0) {
  >     key.raw_interpolation.assign(block, block + canonical.size());
  > }

  上层 load_motion_file 再把这份快照的 raw_interpolation 抄进内部键（要求文件级记录下标能配对上）：

  > src/io/vmd_reader.cpp:311-321（carry_raw_bone_record，其中 keyframe.raw_interpolation = record.raw_interpolation;）

  ⇒ 一个 byte 63 非 0 的键必然使整个块 ≠ 规范块，因此在该文件能逐条配对时，那一个字节会以
  raw_interpolation 的形式被保留；配不上时走 vmd.raw_record_not_carried 警告并退回重建块。
  —— 机制是【源码/实测直读】；「byte 63 非 0 ⇒ 一定落进 raw_interpolation」是【由之推断】（该代码路径的直接推论）。

- 内部字段谁在用：grep -rn "physics_simulation_enabled" src/ 只命中
  src/core/scene.h:326（定义）、src/io/vmd_reader.cpp:496（写）、src/io/inspect_operator.cpp:57-58（打印）、
  src/gui/project_file.cpp:901/1057（工程文件存取）、src/gui/timeline.cpp:212（撤销摘要）、
  src/gui/undo.cpp:43（撤销文本）、src/eval/motion_edit.cpp:65（键相等比较，不是使用该值的语义）。除这一处
  相等比较外，src/eval/ 与 src/bake/ 里没有任何求值/烘焙路径消费它；求值判断「物理骨」用的是 PMX 骨的 deform_after_physics（src/eval/skeleton_evaluator.cpp:152、
  src/io/pmx_reader.cpp:220）与刚体模式。——【源码/实测直读】。

### 1.2 写侧

- io::VmdBoneKey 里没有这个字段：

  > src/io/vmd_file.h:36-46（struct VmdBoneKey { bone_name; frame; position[3]; rotation[4]; curve[4]; raw_name_field; raw_interpolation; }，无物理字段）

  ——【源码/实测直读】。

- 不给 raw_interpolation 时，写出去的块由规范重建生成，byte 63 恒为 0：

  > src/io/vmd_file.cpp:36-39（put_bone_interpolation → canonical_bone_interpolation_block）
  > src/io/vmd_file.cpp:75-91：rows[3] = {rx1, xy1, yy1, zy1, ry1, xx2, yx2, zx2, rx2, xy2, yy2, zy2, ry2, 0, 0, 0}，
  > out[r*16+c] = rows[r][c] ⇒ out[63] = rows[3][15] = 0。

  给了 raw_interpolation（长度正好 64）时原样写出：

  > src/io/vmd_file.cpp:132-135
  > if (key.raw_interpolation.size() == kVmdBoneInterpolationSize) {
  >     sink.bytes(key.raw_interpolation.data(), kVmdBoneInterpolationSize);
  > } else { put_bone_interpolation(sink, key.curve); }

  ⇒ 写侧不是「恒 0」也不是「恒 1」：由调用方是否提供 64 字节原块决定；内部模型 → VMD 的转换
  VmdDraft::to_vmd_file 会把键自己的 raw_interpolation 原样带出（src/eval/vmd_draft.cpp:140-141），
  但没有任何代码把 physics_simulation_enabled 翻成 byte 63。——【源码/实测直读】。

### 1.3 往返：写出去的 byte 63 与读进来的是否一致，谁钉住它

- 文件级「读进来再写出去逐字节相同」有判据：
  - src/io/selftest/io_selftest.cpp:185-213（读原始字节 → read_vmd_file → write_vmd_bytes，逐字节比对并报告首差偏移）；
    由 tests/test_23_vmd_key_order.py:196-216（FileLevelRoundTripTest，跑 mmdm_io_selftest）和
    tests/test_23_vmd_key_order.py:175-190（12 份样机各自 collapse 后与源文件逐字节比较）调用。
  - tests/test_25_interleaved_tracks.py:171/185/268-276（交错轨道文件的文件级往返）。
  - tests/test_20_project_file.py:341-379（工程文件里 raw_interpolation 的字节必须等于源文件那一块，逐条对账）。
  - tests/test_32_motion_edit.py:301-330（改一条键后，该记录的原字节插值块与后半段文件必须原样）。
  ——【源码/实测直读】。

- 但这些判据用的文件里，byte 63 全是 0（§1.4 实测），所以「byte 63 非 0 时是否也逐字节交还」没有被任何用例覆盖。
  更明确的是，造 fixtures 的代码刻意避开 byte 63：非规范块只允许打在 8 个「slack」偏移上，列表里没有 63：

  > src/fixtures/fixture_specs.cpp:1907-1914
  > std::vector<std::uint8_t> non_canonical_block(const io::VmdBezier curve[4], unsigned salt) {
  >     ...
  >     static const std::size_t kSlack[] = {2, 3, 15, 31, 46, 47, 61, 62};
  >     const std::size_t at = kSlack[salt % (sizeof(kSlack) / sizeof(kSlack[0]))];
  >     out[at] = static_cast<std::uint8_t>(1 + (salt * 37u) % 254u);

  它上面那条注释把「原字节」与「物理开关」当成两档，正是不打 63 的理由（原文，含文件里原有的省略记号）：

  > src/fixtures/fixture_specs.cpp:1903-1906
  > // 我们的读侧必须处理 X：MMD 写出的块里只有 16 个字节是曲线参数，其余是滑动副本与固定 0，
  > // 原样带着（io::VmdBoneKey::raw_interpolation）。
  > // ⇒ 读侧解出来的 4 条曲线仍然是我给定的那 4 条，只有「原字节」这一档与规范块不同。
  > // 见 src/io/vmd_reader.cpp 的告警），写脏它会把「原字节」这一档与「物理开关」这一档混在一起。

  佐证这类用例只钉「数量」而不是 63：tests/test_55_fixture_shape.py:103-109 钉 content-rich.vmd 非规范块条数，
  tests/test_32_motion_edit.py:301-304 钉 ≥100 条，tests/test_20_project_file.py:353 钉 99 条。
  ——【源码/实测直读】。

- 工程文件把 physics 布尔与 raw_interpolation 都存下来并读回（src/gui/project_file.cpp:901/907-909/1057/1063-1064），
  撤销摘要也把它算进去（src/gui/timeline.cpp:212），但没有「工程文件里的 false → VMD byte 63」的回写路径
  （全仓 grep 无此代码）。—— 存取是【源码/实测直读】；「因此该字段改不回 VMD 字节」是【由之推断】。

### 1.4 byte 63 的实际取值分布（实测）

工具：.scratch/physics-collapse/vmd_physics_flag_scan.py；跑的是基线 26626c3 的工作区文件。

命令 1（题目点名的 28 份 assets/fixtures/*.vmd + 3 份 .dsh/lamb/*.vmd）：

~~~text
$ python .scratch/physics-collapse/vmd_physics_flag_scan.py assets/fixtures/*.vmd .dsh/lamb/*.vmd
append-chain.vmd                               keys=3      byte63{0:3}
...
content-rich.vmd                               keys=119    byte63{0:119}
      block bytes that differ from the canonical rebuild: {2:13, 3:15, 15:14, 31:12, 46:12, 47:13, 61:14, 62:14}
...
lamb-long.vmd                                  keys=15037  byte63{0:15037}
      block bytes that differ from the canonical rebuild: {2:15037, 3:15021, 31:15037, 46:15037, 61:15037}
lamb足ボーン短い人用.vmd                               keys=15038  byte63{0:15038}
      block bytes that differ from the canonical rebuild: {2:15038, 3:15022, 31:15038, 46:15038, 61:15038}
lamb足ボーン長い人用.vmd                               keys=15037  byte63{0:15037}
      block bytes that differ from the canonical rebuild: {2:15037, 3:15021, 31:15037, 46:15037, 61:15037}
----
files read=31/31  bone_keys=46184  byte63 nonzero=0  values=none
~~~

- 结论：31 份文件、46184 个骨键，byte 63 全部为 0；没有 1，也没有其它值。——【源码/实测直读】。
- 顺带实测（不是题目要求，但同一命令输出）：这些文件的「非规范」字节落在 2/3/15/31/46/47/61/62
  （fixtures 是 kSlack 那 8 个偏移），三份真实第三方 lamb 动作落在 2/3/31/46/61；都不含 63。——【源码/实测直读】。

命令 2（把范围放大到整个检出，含 .dsh/ 下的产物与 worktree 副本，跳过 .git 与 build）：

~~~text
$ python .scratch/physics-collapse/vmd_physics_flag_scan.py --summary .
----
files read=475/491  bone_keys=1816231  byte63 nonzero=0  values=none
~~~

- 读到的 475 份 VMD、1816231 个骨键，byte 63 无一个非 0；16 份读不动的全是刻意损坏的
  assets/fixtures/malformed/bad-vmd-counts.vmd（骨键计数 10 装不下），不是有非 0 字节。——【源码/实测直读】。

---

## 2. 烘焙产物

### 2.1 给物理骨写稠密键时，byte 63 被设成了什么

- 稠密键的数据结构里没有原字节/物理字段，只有 frame / 位置 / 旋转 / 4 条曲线：

  > src/bake/bake_operator.cpp:244-249
  > struct BakedKey { FrameIndex frame = 0; Vec3 pos; Quat rot; io::VmdBezier curve[4]; };

- 「物理骨」由刚体模式和 PMX 标记判定（mode 1 / mode 2 / 物理骨的儿子 / deform_after_physics），命中就整段逐帧稠密：

  > src/bake/bake_operator.cpp:567-585（if (body.mode == RigidBodyMode::Physics) { host_physics_mode1[at] = 1; dense[at].physics_driver = true; }
  > else if (body.mode == RigidBodyMode::PhysicsAndBone) { dense[at].physics_driver = true; } …）
  > src/bake/bake_operator.cpp:589（if (bone.deform_after_physics) dense[i].after_physics = true;）
  > src/bake/bake_operator.cpp:650-663（if (dense[i].any()) { keys.resize(frame_count); ... keys[at].frame/pos/rot; for (channel) keys[at].curve[channel] = io::VmdBezier{}; }）

- 稠密键的曲线随后由轨迹拟合（derive_dense_curves，src/bake/bake_operator.cpp:305-355，调用点 src/bake/bake_operator.cpp:837），
  但全程只写 curve[]；写进 VMD 的转换 fill_bone_key 也只写名字/帧/位置/旋转/曲线，从不设置 raw_interpolation：

  > src/bake/bake_operator.cpp:366-377
  > void fill_bone_key(io::VmdBoneKey& key, const std::string& name, const BakedKey& source) { ... for (int channel = 0; channel < 4; channel++) key.curve[channel] = source.curve[channel]; }

  ⇒ 每个烘焙键都走 put_bone_interpolation（规范重建），byte 63 = 0。——【源码/实测直读】。

- 不只是物理骨的稠密键：稀疏 FK 骨也只从 BoneKeyframe 抄 frame/pos/rot/curve（src/bake/bake_operator.cpp:670-683），
  同样不抄 raw_interpolation。所以 bake 产物里每一条骨键的 byte 63 都是 0。——【源码/实测直读】。

### 2.2 有没有判据检查过「烘焙产物的键在物理骨上」

- 实现里的判据：src/bake/bake_operator.cpp:567-585（上面那段）决定哪些骨是 dense；运行时会打印一行
  「key layout: … physics driver N, physics child N …」（src/bake/bake_operator.cpp:686-691）。——【源码/实测直读】。
- 测试里的判据：tests/test_06_bake.py:232-247（TestBakeOutputs.test_dense_physics_and_sparse_fk_key_counts）——
  用 single-body-drop.pmx/.vmd，断言物理骨 落下物 恰好有 31 个键、帧号是 0..30，同时非物理骨 全ての親
  保留源动作的稀疏键、地面 不出现。这是「键落在物理骨上（且逐帧）」的那条用例。
  另有 tests/test_06_bake.py:249-274 断言稠密骨的插值块随轨迹变化、稀疏骨保住读到的曲线（用 64 字节整块比）。
  ——【源码/实测直读】。
- 没有任何判据检查这些键的 byte 63：grep -rn "physics_flag_not_exposed|physics_simulation_enabled" tests/ 无命中；
  全仓也只在 src 的那几处（§1.1 列表）。——【源码/实测直读】。
- 烘焙自己的自洽核对是把产物用我们自己的 reader + 求值器重放（src/bake/bake_operator.cpp:751-777 的 replay，
  src/bake/bake_operator.cpp:855-873 的世界矩阵残差），重放时会转发所有 vmd. 警告
  （src/bake/bake_operator.cpp:763-770），也就是会打印 vmd.physics_flag_not_exposed；求值器不消费该标志
  （§1.1）。——【源码/实测直读】。
- 把产物放回真实 MMD / mmd_tools 的验收在仓库里是手工工具，不在测试套件里：
  tools/blender_bake_check.bat（硬编码本机 Blender 路径，注释写着 "Ticket 06 end-to-end acceptance harness"）、
  tools/blender_dump_bones.py、tools/compare_bake_blender.py（只比骨骼世界矩阵）。grep tests/ 没有调用
  blender_bake_check.bat / compare_bake_blender.py 的地方。——【源码/实测直读】。
- 「MMD 重放一份在物理骨上写了逐帧稠密键的 VMD 会怎样」——【本仓无法裁决】（没有任何可复跑的 MMD 侧观测在本仓里）。

---

## 3. 两个可读实现

### 3.1 saba（.dsh/vendor/saba）

- VMD 读：骨键结构里整块 64 字节都读进来：

  > src/Saba/Model/MMD/VMDFile.h:31-38
  > struct VMDMotion { VMDString<15> m_boneName; uint32_t m_frame; glm::vec3 m_translate; glm::quat m_quaternion; std::array<uint8_t, 64> m_interpolation; };
  > src/Saba/Model/MMD/VMDFile.cpp:37-56（Read(&motion.m_interpolation, file); 逐键读满 64 字节）

- 只有前 16 字节被当曲线用，而且读法是按通道起点 0/1/2/3：

  > src/Saba/Model/MMD/VMDAnimation.cpp:436-451
  > SetVMDBezier(m_txBezier, &motion.m_interpolation[0]); ... SetVMDBezier(m_rotBezier, &motion.m_interpolation[3]);
  > src/Saba/Model/MMD/VMDAnimation.cpp:20-29（SetVMDBezier 取 cp[0], cp[4], cp[8], cp[12]）

  ⇒ byte 48..63 全部读进来但没有任何代码读取；全仓 grep -rn "m_interpolation" 在 saba 里
  只有 VMDAnimation.cpp:447-450 与 VMDCameraAnimation.cpp:125 两处用途。——【源码/实测直读】。
- VMD 写：saba 没有 VMD 写侧。grep -n "Write\|Save" .dsh/vendor/saba/src/Saba/Model/MMD/VMDFile.cpp .dsh/vendor/saba/src/Saba/Model/MMD/VMDFile.h 无输出。——【源码/实测直读】。

- 对「键落在物理骨上」的处理（不是按任何 VMD 字节标志，而是按刚体模式）：
  - 动画对所有节点控制器一律求值，不跳过物理骨：VMDAnimation.cpp:355-366（nodeCtrl->Evaluate(t, weight) 无过滤）。
  - 动态刚体（operation = Dynamic / DynamicAndBoneMerge）在物理推进后把刚体位姿写回节点，
    从而覆盖动画给该骨的值：MMDPhysics.cpp:252-263（DynamicMotionState::ReflectGlobalTransform → m_node->SetGlobalTransform(btGlobal)）、
    MMDPhysics.cpp:301-313（DynamicAndBoneMergeMotionState 只覆盖旋转、位置取 m_node 当前全局）。
  - 跟随骨（operation = Static）相反：由节点驱动刚体：MMDPhysics.cpp:334-347（KinematicMotionState::getWorldTransform 读 m_node->GetGlobalTransform() * m_offset），
    选择逻辑在 MMDPhysics.cpp:567-596（Static → Kinematic；Dynamic/DynamicAndBoneMerge → ActiveMotionState，且 m_override 默认 true）。
  - PMX 侧按 DeformAfterPhysics 分两遍更新节点：PMXModel.cpp:143-190（if (pmxNode->IsDeformAfterPhysics() != afterPhysicsAnim) continue;）；
    PMD 侧 UpdateNodeAnimation 在 afterPhysicsAnim==true 时直接 return（PMDModel.cpp:106-111），物理写回走 ReflectGlobalTransform/CalcLocalTransform。
  - 结论（逐条）：saba 里没有「按键上的某个标志决定是否采用这个键」的代码；物理骨与动画的关系是
    「先施加所有键，再由动态刚体覆盖 / 静态刚体跟随」。——【源码/实测直读】。

### 3.2 nanoem（.dsh/vendor/nanoem/nanoem/）

- VMD 读：nanoemMotionBoneKeyframeParseVMD 读 4×4=16 字节后跳过 48 字节（nanoem.c:5720-5725，原文见 §1.1），
  byte 63 不读。键创建时 is_physics_simulation_enabled = nanoem_true（nanoem.c:5650-5669，第 5660 行），
  VMD 路径不再改；公开 getter 是 nanoem.c:6373-6378。——【源码/实测直读】。
- VMD 写：ext/mutable.c:517-549（nanoemMotionBoneKeyframeSaveToBuffer）写 16 个插值字节后
  for (i = 0; i < 48; i++) nanoemMutableBufferWriteByte(buffer, 0, status);（ext/mutable.c:545-547）
  ⇒ nanoem 写 VMD 时 byte 63 恒 0。——【源码/实测直读】。
- nanoem 里确实存在「每键的物理标志」，但只在它自己的 .nmd document 格式（不是 VMD）里：
  ext/document.c:443-445（is_physics_simulation_disabled = nanoemBufferReadByte(...) != 0，版本 >1）与
  ext/document.c:6624-6627（写同名一个字节）。——【源码/实测直读】。
- 对「键落在物理骨上」：nanoem 的 VMD 路径没有任何按键标志的跳过/覆盖逻辑；
  与物理相关的是 PMX 骨标志 is_affected_by_physics_simulation（nanoem.c:3772-3775），
  与本仓 pmx_reader.cpp:220 用的是同一个 getter。——【源码/实测直读】。

### 3.3 两个实现对比本仓（只陈述差异）

- 本仓把 64 字节整块当「原字节」保留的机制（raw_interpolation）在 saba 与 nanoem 里都没有：
  nanoem 读时丢弃 16..63、写时填 0；saba 只读不写。——【源码/实测直读】。
- 两个实现都不消费 VMD 骨键插值块的 byte 63；saba 连写侧都没有。——【源码/实测直读】。

---

## 4. 本仓的记账（ADR 与 CONTEXT）

### 4.1 docs/adr/

- docs/adr/0004-bake-collapses-to-pure-fk.md 是唯一直接谈「烘焙产物放回 MMD / mmd_tools」的条目；原句：

  > docs/adr/0004-bake-collapses-to-pure-fk.md:7
  > - 烘焙产物在 MMD 与 mmd_tools 中重放时，必须逐帧等于 MikuMikuDream 中所示——这是烘焙语义唯一的端到端证明，用无头 Blender + mmd_tools 比对骨骼世界矩阵来自动验收。

  同一 ADR 的 :3 只谈 IK 段与付与的二次求值，:18-20 记录「帧 0 打 IK-off 键」在真实 MMD 上验证可用。
  没有一句提到骨键插值块的 byte 63 / 逐键物理开关。——【源码/实测直读】。
- 相关但不同：docs/adr/0010-zero-overhead-export-surface.md:3/5（交付面 = 未修改 PMX + 烘焙 VMD）、
  docs/adr/0006-own-project-format-never-write-pmm.md:8（烘焙产物是可丢弃的 sidecar 缓存）。——【源码/实测直读】。
- 全目录检索：grep -rn "物理演算後\|physics_flag\|byte 63" docs/ 没有命中；
  grep -rn "物理" docs/adr/ 的命中里没有一条谈逐键物理开关（最接近的是 ADR-0009 的「模式 2」与 ADR-0017 的会话开关）。
  ⇒ 没有任何 ADR 条目说清楚「烘焙产物放回 MMD 会怎样」在逐键物理开关这一层面上。——【源码/实测直读】。

### 4.2 CONTEXT.md

- 有相关词条，但都没有提逐键物理字节：
  - CONTEXT.md:24-25「物理骨骼 (Physics Bone): 与刚体关联的骨骼：作为刚体宿主的静态刚体骨骼，以及被动态刚体驱动的骨骼。」
  - CONTEXT.md:94-97「烘焙 (Bake): 把求值结果固化为纯 FK 关键帧动作的过程，以塌陷为前提。
    烘焙产物的语义是：任何消费者按纯 FK 播放，都得到与 MikuMikuDream 中所见相同的结果。」
  - CONTEXT.md:104「（View → 物理预览）… 改它就是重建会话——于是「窗口里看见的」与「导出的」永远是」……
  ——【源码/实测直读】。

---

## 5. 三档汇总（把「无法裁决」的部分挑明）

- **【源码/实测直读】**：本仓读侧不解 byte 63；内部字段恒 true 且无人消费；警告对任何带骨轨的动作都发；
  写侧规范块 byte 63 = 0，只有 raw_interpolation 旁路能把原字节带出去；bake 从不设置 raw_interpolation，
  因此烘焙产物的 byte 63 全是 0；本仓全部 475 份 VMD（1816231 键）byte 63 全为 0；saba / nanoem 的 VMD 路径
  都不读、不写、不用这个字节，nanoem 写 VMD 时填 0。
- **【由之推断】**：给出一个 byte 63 非 0 的键，io::read_vmd_file → io::write_vmd 会在能配对时把它逐字节交还；
  工程文件里的 physics: false 没有回写成 VMD byte 63 的路径；烘焙产物在物理骨上写的键因此都带「byte 63 = 0」。
- **【本仓无法裁决】**：
  1. byte 63（或它的某一位）是不是 MMD 真正使用的「逐键物理开关」——本仓只有 src/io/vmd_reader.cpp:697-698
     与 src/fixtures/fixture_specs.cpp:1906 两处自述，没有外部来源或可复跑的 MMD 观测；
  2. MMD 播放一份在物理骨上写了逐帧稠密键、且 byte 63 = 0 的 VMD 时，是「采用这些键」还是「照旧让物理覆盖」——
     决定「放回去能否得到同一画面」的那一步就在这个未被观测的语义里；
  3. mmd_tools / Blender 侧同上（本仓的 mmd_tools 比对工具只比世界矩阵，见 tools/compare_bake_blender.py，
     且未被测试套件调用）。
