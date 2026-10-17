# 03: IO 边界与场景模型

**What to build:** 把模型与动作读进内部场景模型，并能把读到的结构完整呈现出来，证明「读」这一层是可信的。

**Blocked by:** 02

**Status:** done

- [x] 读 PMX 与 VMD 进内部场景模型
- [x] inspect 算子把场景结构 dump 成可读格式：模型实例、骨骼、刚体、关节、形态、动作轨道的数量与名称
- [x] 用 02 的样机读入并 dump，结果与生成器写入的一致
- [x] 语义无损：未识别字段原样保留、不重排序
- [x] PMX 2.1 特性（软体、Flip/Impulse 变形等）触发明确警告，而不是被静默忽略
- [x] 截断或损坏的文件报错并以非零码退出，不崩溃
- [x] VMD 读取覆盖骨骼、形态、相机与 IK 段
## Comments

**分支** `t03-io-scene`（worktree `.dsh/wt/t03`），基线 `24950c2`（票 01 全部四段）。

**提交**
- `cec0da4` t03a: nanoem 接入、场景模型与 PMX 读（inspect 算子）
- `079c0fc` t03b: VMD 读、动作轨道与畸变输入健壮性

**验收命令与实测结果**

```
cmd //c tools\test.bat                      -> [OK] 56 个用例全部通过（1 skipped: fixtures not present）
                                               （票 01 的 19 个用例继续全绿；票 03 新增 37 个）
"<python314>" tools/verify_nanoem_vendor.py  -> VERDICT: 逐字节一致（与 git archive 30acffaa29f5d2eb 相同）
                                                archive 校验 65 个文件（其中 .c 11）| disk 65
```

**干净检出复验**（plan §7：逐字节/无损类断言必须在 checkout 出来的树上做）

```
git worktree add --detach .dsh/verify-t03b 079c0fc8d61613daca3d0389f30644a45d9038f6
  -> HEAD 079c0fc..., git status 干净
"<python314>" tools/verify_nanoem_vendor.py  -> VERDICT: 逐字节一致
cmd //c tools\test.bat                       -> TEST_EXIT=0, Ran 56 tests, OK (skipped=1)
```

**真值样本对账**（只读；oracle 是上一会话用另一个独立解析器解出的 `_recon/那份第三方模型见证的独立解析结果`）

那份第三方模型见证：（数量按政策移除） / （数字按政策移除） 索引 / **（材质数与纹理数按政策移除）** / **（数量按政策移除）** / **（数量按政策移除）** / **（显示枠数按政策移除）** / **（数量按政策移除）** / **（数量按政策移除）**，
全部与 oracle 相同；**（骨数按政策移除）** 根骨的 name/parent/deform_layer/origin/付与親/付与率/IK 目标/循环/角度限制/链接限位/接続先/
固定轴/局部轴逐字段相同；**（刚体数按政策移除）** 根刚体的 name/bone/形状/模式/组/掩码/质量/阻尼/摩擦/弹性/尺寸/位置/朝向逐字段相同；
**（关节数按政策移除）** 个关节的两端刚体与名字相同。载入耗时：read 1 ms / nanoem parse 8 ms / convert 3 ms（体积按政策移除，Release）。

那份第三方烘焙见证：**（数量按政策移除）轨 / （数量按政策移除）帧键**（数字按政策移除）/轨，实测 （数量按政策移除）正好 （数量按政策移除），最短一条 （数字按政策移除）），
帧范围 （帧域按政策移除）、fps 30、（数量按政策移除） IK 轨道、（数量按政策移除）形态轨；那份第三方动作见证：（数字按政策移除），其中 **（数量按政策移除）命中 那份第三方模型见证 的骨**
（与上一会话 recon 的 108 一致），目标模型名是 `Yelan`（与实例名不符 → 警告）。那份烘焙产的 VMD（体积按政策移除）解析 < 1 s。

**回答侦察报告的两个未决风险（都已实测）**

1. **刚体 transform type 取值域**：不是 1/2/3，而是 **0/1/2**（PMX 规范：0=ボーン追従 1=物理演算 2=物理演算+位置合わせ）。
   那份第三方模型见证 的 （数量按政策移除）分布 0:（数字按政策移除）:15，nanoem **一根都没拒**，与 oracle 的 `op` 字段 （数字按政策移除）% 一致。
   注意 nanoem 的枚举**名字**与 PMX 语义顺序不一致（它把 value 1 叫 `FROM_SIMULATION_TO_BONE`、value 2 叫
   `FROM_BONE_ORIENTATION_AND_SIMULATION_TO_BONE`），所以必须**按下标**映射（`src/io/pmx_reader.cpp` 里有注释）。
   我第一版照它的名字映射，被 oracle 抓出**大多数刚体**不一致（两个计数按政策移除） —— 这条对账值得留着。
2. **VMD 的「物理演算後」标志确实丢了**：MMD 把它放在骨键 64 字节插值块的最后一位，而 nanoem 的
   `nanoemMotionBoneKeyframeParseVMD` 读完前 16 字节后 `nanoemBufferSkip(buffer, 48)` —— 第 16..63 字节整块跳过，
   `is_physics_simulation_enabled` 永远停在 Create 时的 `true`。我们的应对：**每次读动作发一条**
   `vmd.physics_flag_not_exposed` 警告（写明「逐键关物理的动作会被当成物理开着来求值与烘焙」），
   字段值照 nanoem 给（true）。这影响票 06 的烘焙语义，见下。
3. **大文件耗时**：见上（1.27 MB PMX 12 ms；13.7 MB VMD < 1 s）。

**与 plan/ADR 的偏离（3 条，都请 tech lead 过目）**

1. **转换函数落在 `src/io/` 而不是 `src/core/`**。plan §2 写「`src/core` 放内部场景模型与两边的转换函数」，
   而票面写「`src/io/`：读侧。nanoem 的 C 对象 → 场景模型」。我按票面做，副作用是 **`src/io` 依赖 `src/core`**
   （plan §2 说 io「不依赖内部场景模型」）。好处：`src/core` 完全不引用 nanoem，票 04/05/06/07 不必认识它；
   `mmdm_io` 这个 target 同时带着 read 侧的 nanoem 依赖与（将到来的）票 02 写侧文件。若 tech lead 要求严格照
   plan，我把 reader 搬进 `src/core` 即可（`src/core/CMakeLists.txt` 用 GLOB，不需要改文件本身）。
2. **nanoem 的构建接入在 `third_party/nanoem/CMakeLists.txt` 里，由 `src/io/CMakeLists.txt` `add_subdirectory`**
   （顶层 `CMakeLists.txt` 是票 01 的，我不动）。vendored 源放在 `third_party/nanoem/vendor/nanoem/`（上游 `nanoem/`
   子目录的逐字节副本），我们自己的包装、glue、README、PROVENANCE 与上游文件分层放，免得混淆。
   上游自己的 `nanoem/CMakeLists.txt` 被复制但**不被使用**（它假定自己在仓库根，且它的 `nanoem_cmake_bootstrap`
   会往 `CMAKE_*_FLAGS` 里塞 `/MT /MP /EHsc`）；我们用自己的包装 + `cmake/nanoem_glue.cmake` 提供最小替身，
   配置开关等价于 `-DNANOEM_MINIMAL=ON -DNANOEM_ENABLE_BULLET=OFF -DNANOEM_ENABLE_NMD=OFF`，
   并且在 add_subdirectory 之后对每个 nanoem target 强制 `MSVC_RUNTIME_LIBRARY "MultiThreadedDLL"`。
   **证据：全量构建与链接零 `LNK2038`**（`grep -c LNK2038 build.log` = 0；`dumpbin` 未做，链接成功即证）。
3. **`inspect` 的 `--format json` 把 JSON 作为 stdout 的**唯一**一行输出**（不带 `[INFO]` 前缀），
   失败行同时写 **stderr**（CLI 只会把 log 打到 stdout，而票面要求「stderr 有 [FAIL]」）。

**场景模型的类型清单（后续票照这个用；`src/core/scene.h`）**

`Scene{ models, objects, physics, timeline, camera_keyframes, warnings }`、
`ModelInstance{ name/name_en/comment, source_path, **source_bytes**（无损载体）, format, text_encoding,
additional_uv_count, skeleton, vertices, indices, additional_uvs, textures, materials, morphs, display_frames,
rigid_bodies, joints, soft_bodies, motion, warnings }`、
`DeformSkeleton{bones}` + `Bone{name, name_en, index, parent, deform_layer, origin, movable/rotateable/visible/
user_handleable, deform_after_physics, append{BoneAppend}, ik{BoneIk}, connection, fixed_axis, local_axes}`、
`Vertex{origin,normal,texcoord,edge_scale,bone_type(BDEF1/2/4/SDEF/QDEF),bone_weights[4],sdef_c/r0/r1}`、
`Material`、`Texture`、`Morph{category,type,…,vertices/uvs/bones/groups/flips/impulses/materials}`、
`DisplayFrame{name,special,items}`、
`RigidBody{name,bone,collision_group,collision_mask,shape,size,origin,orientation,mass,linear/angular_damping,
restitution,friction,`mode`(FollowBone/Physics/PhysicsAndBone),bone_relative_position}`、
`Joint{name,rigid_body_a/b,origin,orientation,限位与刚度,`type`+`type_byte`}`、`SoftBody{…anchors,pinned_vertices}`、
`Motion{target_model_name,preferred_fps,max_frame,bone_tracks,morph_tracks,ik_tracks,camera_keyframes}`、
`BoneKeyframe{frame,translation,rotation,ix/iy/iz/irotation(InterpolationCurve 4 参数),physics_simulation_enabled}`、
`CameraKeyframe{…}、IkKeyframe{frame,enabled}`、`SceneWarning{code,message}`。
单位与坐标**原样沿用 MMD**（ADR-0008），本层零转换。

**为后续票留下的关键约定**

- `Bone::deform_layer` = PMX 的「変形階層」（nanoem 的 `ModelBoneGetStageIndex`），**不是**物理前后标记；
  物理后变形看 `Bone::deform_after_physics`（nanoem 的 `IsAffectedByPhysicsSimulation`）。
- `Bone::ik.target` 是 PMX 的「IK 目标骨」（nanoem 那边叫 effector）；`connection_*` 是 PMX 的「接続先」。
  「标志位说接続先是骨、索引却是 -1」的 24 根骨（如 toothD）按「没有接続先骨」处理，这条被 oracle 抓出来过。
- `RigidBodyMode` 的数值与文件字节一致（0/1/2），`Joint.type_byte` 保留原始字节。
- `Scene::physics.gravity` 默认 **(0, -98, 0)**（MMD 单位下的 9.8×10；证据：票 01 的 `physics_selftest` 打印
  `gravity=(0, -98.0, 0)`、saba `MMDPhysics.cpp` 的 `-9.8f*10`）。票 05 的 profile 可覆盖。
- 关节类型**不静默降级**：PMX 的 6 种类型全部解析并保留原始字节，本版只求值 6DOF 弹簧；
  遇到其他类型发 `joint.type_not_evaluated`（或 `joint.type_unknown`）并说明后果。
- `inspect --format json` 的 schema 是 `"mmdm.inspect/1"`（票 08 消费）：`{schema, models[], timeline, motion_source,
  camera{keyframe_count,keyframes}, warnings[]}`；每个模型有 `counts` 与逐对象数组（骨/材质/纹理/形态/显示枠/
  刚体/关节/软体/动作轨道），动作轨道的每个键都带 4 组插值参数。

**PMX 2.1 与畸变输入的行为（实测）**

- `[WARN]` 一行一条：软体（含 anchor/pinned 数量）、Flip 形态、Impulse 形态、外部親骨，每条都写「我们这一版不求值它」
  的后果。实测证据：把票 02 的 `pmx21-soft-body.pmx` 头部 `material_index_size` 从 1 改成 4（票 02 写侧的已知缺陷）
  之后，inspect 读出 `PMX 2.1 / soft_bodies 1（2 anchors, 2 pinned vertices）` 并打出三条 2.1 警告。
  同时确认：**nanoem 读软体的 anchor/pinned 是对的**（侦察报告那条「读会错」其实是写侧的 `mutable.c:7692`）。
- 我们自己加的一层校验（nanoem 对畸形数据没有失败保护）：PMX 头 `info_length==8`、编码/索引宽度合理、
  魔数与版本；**解析后「nanoem 消费的字节数必须 == 文件长度」**，不符即拒绝；对象计数与全部交叉引用在界内
  （顶点索引 < 顶点数、父骨/付与親/IK 目标/链接骨/刚体骨/关节两端/形态目标/显示枠项/软体锚点都查）。
  VMD 侧：签名、段计数为负或放不下、nanoem status、消费字节数 == 长度。
  这条策略在票 02 的 `pmx21-soft-body.pmx` 上抓出了真实的静默损坏（nanoem 只吃到 2927/2944 字节）。
  畸变测试覆盖：截断（前半/仅头/空/去尾 4 KB）、`info_length=7`（nanoem 会「成功+空模型」的那种）、
  签名错、VMD 键数改大/改小、VMD 骨名非法 CP932、VMD 签名错 —— 全部非零退出 + `[FAIL]` + 无崩溃。
- **一处有意的政策选择**：VMD 名字字段非法 CP932 时，**个别**坏记录只警告（`vmd.bone_name_not_cp932`）并保留轨道，
  **整段全坏**才判文件失败。理由：真实资产 `那份第三方动作见证` 的 （数字按政策移除） 个骨键里就有 （数量按政策移除）名字字段不是合法 CP932
  （`d3 d2 c1 ec 31` 之类），而 MMD 自己照样读它；若按「有任何坏字节就拒绝」实现，票面要求的
  「用 那份第三方动作见证 验证帧范围与骨骼键数」就做不到了。这条偏离票面「骨名非法字节 → 非零退出码」的字面要求，
  请 tech lead 确认。`[WARN]` 里写明了后果：「这些键组成的轨道永远匹配不到骨名，对求值与烘焙无效」。

**留给后续票的两条已知缺口**

1. **相机轨道没有真实样本**：手上四份 VMD（那份第三方动作见证、那份第三方烘焙见证、mmd_tools 的 test.vmd 与票 02 的样机）
   相机键数都是 0，所以相机键只被结构覆盖（JSON 里 `camera.keyframe_count=0`），逐字段没被真值验证过。
   需要一份带相机键的 VMD（票 02 的写侧或 MMD 导出一份）才能补上。
2. **VMD 的「表示枠可见性」字节**（model keyframe 顶层的 `visible`）没有被场景模型表达：nanoem 的
   model keyframe 不带名字，只有帧号 + visible + 逐骨 IK 状态；我们只取了「逐骨 IK 开/关」（票面要的第四类轨道），
   顶层的 visible 位丢了。它不参与形变求值，但记在这里以免将来以为是漏读。
