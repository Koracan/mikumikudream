# 物理 ADR 重写 · 事实勘查（四组）

勘查者：delegated agent（分支 \`impl/physics-adr-facts\`，工作树 \`.dsh/wt/physics-adr-facts\`）
基线：\`HEAD = 26626c3\`（master），所有命令在**仓库根**执行；未改任何被跟踪文件（本报告除外）。
复跑前提：主检出的 \`build/mmdm.exe\`（未改主检出 \`build/\`，只读运行）、\`python\` 3.14.7。

**标注约定**（每条结论三档之一）：

- **【直读】**＝源码或实测直接读到的；
- **【推断】**＝由直读事实推出（写明依据）；
- **【无法裁决】**＝要仓库外的证据（真 MMD / 缺失资产）才能定。

---

## 1. VMD 到底记不记物理骨

### 1.1 本仓 VMD 格式层（\`src/io/\`）**没有**「这根骨是物理骨 ⇒ 不读键 / 不写键」这类概念

**【直读】**

- 格式层的数据结构里没有任何物理位：\`src/io/vmd_file.h:36-46\` 的 \`VmdBoneKey\`（只有 name/frame/pos/rot/curve/raw 字段），\`src/io/vmd_file.h:88-98\` 的 \`VmdFile::bone_keys\` 是一张**扁平列表**，没有「骨 → 是不是物理骨」这一维。全文件 \`grep -n physics src/io/vmd_file.h src/io/vmd_file.cpp\` **零命中**。
- 写侧逐条写出全部键，不做任何筛选：\`src/io/vmd_file.cpp:120-121\`
  \`\`\`
  120:    sink.i32(static_cast<std::int32_t>(motion.bone_keys.size()));
  121:    for (const VmdBoneKey& key : motion.bone_keys) {
  \`\`\`
- 读侧把 nanoem 解析出的**每一个**骨键原样收进轨道，读的时候**不查模型**、更不查刚体：\`src/io/vmd_reader.cpp:442-497\`（\`result.bone_tracks[bone_at].keyframes.push_back(keyframe);\` 在 \`:497\`）。读侧唯一的「没匹配上」处理是**发警告后仍保留**：\`src/io/vmd_reader.cpp:702-713\`（\`vmd.bone_tracks_not_in_model\`，"those tracks are kept"）。
- 内部表示也没有：\`src/core/scene.h:321-338\` 的 \`BoneKeyframe\` 只有 \`physics_simulation_enabled\`（\`:326\`）这一个与物理沾边的位。
- 格式层唯一与物理有关的东西是 **VMD 每键的「物理演算後」字节**，而它**没有暴露**：\`src/io/vmd_reader.cpp:496\` 读 \`nanoemMotionBoneKeyframeIsPhysicsSimulationEnabled\`，随后 \`:695-700\` 发 \`vmd.physics_flag_not_exposed\`——"nanoem skips bytes 16..63 … so every bone keyframe is reported with physics_simulation_enabled=true"。

**【直读】另一层（不是格式层，但同一问题）**：**烘焙层**对物理骨的概念是**反的**——它给物理骨写**逐帧稠密键**，不是不写：

- \`src/bake/bake_operator.cpp:567-585\`：mode 1/2 的宿主骨置 \`dense[at].physics_driver = true\`，mode-1 宿主骨的子骨置 \`physics_child\`。
- \`src/bake/bake_operator.cpp:650-663\`：\`dense[i].any()\` 的骨 → \`keys.resize(frame_count)\`，\`for (long long f = start; f <= end; f++)\` **每帧一条**；没键的骨（\`:665-668\`）直接 \`empty_bones++\` 跳过（保持静置）。
- 自报口径：\`src/bake/bake_operator.cpp:686-692\`（"…physics driver …physics child …；…%zu bones have no keys at all (rest pose)"）。

### 1.2 盘上真实动作 ∩ 真资产物理骨：**0 个**

**【直读】** 小工具：\`.dsh/wt/vmd_physics_scan.py\`（源码见附录 A，纯 Python 直读 PMX/VMD 字节，不依赖构建产物）。复跑命令：

\`\`\`bash
python .dsh/wt/vmd_physics_scan.py .dsh/tda/miku.pmx .dsh/lamb/*.vmd assets/fixtures/*.vmd
\`\`\`

模型侧（\`.dsh/tda/miku.pmx\`，即 \`Tda式ミク・アペンド\`）：

\`\`\`
# model .dsh/tda/miku.pmx  name='Tda式ミク・アペンド'  bones=206 rigid_bodies=90
# rigid body modes: mode 0: 24, mode 1: 32, mode 2: 34
# physics bones (mode 1/2 host bones): 66 distinct
\`\`\`

**交叉验证（【直读】）**：同一份模型喂产品自己的探针，引擎报的物理骨数**也是 66**，且**帧 0 一根都没有**：

\`\`\`bash
build/mmdm.exe physics_probe --model .dsh/tda/miku.pmx --frames 3 --start 0 --bones 1 --output .dsh/wt/pp_miku.json
# [OK] physics_probe: profile=stable frames=3 substeps=2 steps=4 start_frame_skipped=2 bodies=90 joints=69 ...
# （报告的 frames[i].bones[j][7] = physics_driven）
# frame 0: physics_driven=0
# frame 1: physics_driven=66
# frame 2: physics_driven=66
\`\`\`

动作侧结果（**物理骨上的键数一律为 0**）：

| 动作文件 | 骨键总数 | 轨道数 | 落在 miku 物理骨上的轨道 | 落在 miku 物理骨上的键 | 占动作轨道比例 | 落在 miku 非物理骨（控制骨）上的轨道 | 不在 miku 骨表里的轨道 |
|---|---|---|---|---|---|---|---|
| \`.dsh/lamb/lamb-long.vmd\` | 15037 | 219 | **0** | **0** | 0.0000 | 83 | 136 |
| \`.dsh/lamb/lamb足ボーン短い人用.vmd\` | 15038 | 219 | **0** | **0** | 0.0000 | 83 | 136 |
| \`.dsh/lamb/lamb足ボーン長い人用.vmd\` | 15037 | 219 | **0** | **0** | 0.0000 | 83 | 136 |
| \`assets/fixtures/*.vmd\`（28 份，逐份与 miku 比） | — | — | **0**（28/28 份都是 0） | **0** | 0.0000 | 见下注 | 见下注 |

「举 3 个例子」在本条上**无例可举**：交集是空集。物理骨侧最常被点名的三根（\`ﾈｸﾀｲ１\`、\`左髪２\`、\`しっぽ１\`）在 lamb-long.vmd 里**都没有轨道**；反过来，lamb 里有键、且名字落在 miku 骨表上的 83 条轨道全是控制骨（如 \`センター\`、\`上半身\`、\`頭\`、\`右足ＩＫ\`）。

**【直读】换一个口径：拿 fixtures 的 VMD 去比**它自己的**配对模型**（\`assets/fixtures/<同名>.pmx\`）——这时**有**键落在物理骨上：

| 动作 | 配对模型 | 该模型的物理骨数 | 落在物理骨上的轨道 | 键数 |
|---|---|---|---|---|
| \`deform-after-physics.vmd\` | \`deform-after-physics.pmx\` | 2 | **2**（\`物理親あり\`、\`物理親なし\`，各 31 键） | **62** |
| \`pendulum-free.vmd\` | \`pendulum-free.pmx\` | 1 | **1**（\`棒\`） | **1** |
| \`pendulum-tilt.vmd\` | \`pendulum-tilt.pmx\` | 1 | **1**（\`棒\`） | **1** |
| 其余 13 份有同名配对模型的动作 | — | — | 0 | 0 |

（28 份 fixture VMD 里 **16 份**有同名 `.pmx`、**12 份**没有；逐份复跑：`python .dsh/wt/vmd_physics_scan.py assets/fixtures/<同名>.pmx assets/fixtures/<同名>.vmd`；整批一行：`for b in $(ls assets/fixtures/*.vmd | sed 's#.*/##;s#\.vmd##'); do [ -f assets/fixtures/$b.pmx ] && python .dsh/wt/vmd_physics_scan.py assets/fixtures/$b.pmx assets/fixtures/$b.vmd | grep tracks_on_physics_bones | sed "s#^#$b #"; done`）

**【直读】lamb-long.vmd 的结构性事实**（这条对「物理骨有没有作者信号」很关键）：

- 219 条轨道里 **170 条只有帧 0 一个键**，**49 条**有多键（多键的最大 \`センター\` 835 键、\`右ひじ\` 772、\`右腕\` 734）。
- **170 条单键轨道的值全是零平移 + 单位旋转**（逐条核过：非零/非单位的 **0** 条）。
- 这 170 条里包含**明显像物理骨的名字**：\`腰布_0_0\`…\`腰布_5_9\`（54 条）、\`後ろ髪１\`…\`後ろ髪６\`、\`右髪の毛１\`/\`左髪の毛１\`、\`右鉢巻１\`…\`右鉢巻１０\`/\`左…\`、\`六文銭\`、\`右槍\`/\`左槍\`、\`前草摺１\`…\`３\`、\`揺れ\`/\`揺れ幅1\`/\`揺れ幅2\`/\`揺れ速度\`/\`揺れ速度x-200\`/\`揺れ速度x100\`。
- 复跑：附录 A 的 \`--keystats\` 模式（或直接照附录 A 的 \`read_vmd\` 改两行）。

**【无法裁决】** lamb-long.vmd 的目标模型是「たぬき様 真田幸村ver.1.22 没衣装」（\`.dsh/lamb/Read me.txt\`）。该 PMX **不在盘上**（\`find .dsh -iname "*.pmx"\` 只有 miku、nanoem 的测试件、fixtures 与 \`t17/ev\` 快照），所以**无法判定** \`腰布_*\` / \`後ろ髪*\` / \`鉢巻*\` 这些名字是不是那台模型的物理骨。136 条不在 miku 骨表里的轨道里，相当一部分看着像物理骨——但这是**推断**，不是实测。

### 1.3 求值器：对一根没有键的骨，输出什么

**【直读】** 链路（三段）：

1. \`src/eval/motion_sampler.h:18-22\`：\`SampledBoneMotion{ bool has_keys = false; Vec3 translate; Quat rotate; }\`——默认 \`has_keys=false\`、平移 \`(0,0,0)\`、旋转**单位四元数**。
2. \`src/eval/motion_sampler.cpp:141-148\`：只有 \`bone_track_bone_[t] >= 0\` 且 \`!keys.empty()\` 的轨道才会写 \`dst\` 并置 \`dst.has_keys = true\`；没轨道的骨**保持默认值**。
3. \`src/eval/skeleton_evaluator.cpp:196-197\`（\`prepare_frame\`）：
   \`\`\`
   196:            st.anim_translate = sampled.bones[i].has_keys ? sampled.bones[i].translate : Vec3{};
   197:            st.anim_rotate = sampled.bones[i].has_keys ? sampled.bones[i].rotate : Quat{};
   \`\`\`
   以及 \`src/eval/skeleton_evaluator.cpp:233-234\`（\`recompute_local\`）：
   \`\`\`
   233:        st.translate = st.base_translate + st.anim_translate + st.append_translate;
   234:        Quat r = quat_mul(st.anim_rotate, st.base_rotate);
   \`\`\`
   其中 \`base_translate = bone.origin - parent_origin\`（\`src/eval/skeleton_evaluator.cpp:153-155\`）。

⇒ **没有键的骨输出的是「静置姿态」**（相对父骨的静置偏移 + 单位旋转），**不是父骨的姿态**。

**【直读】实测**（\`ik-toggle-on.vmd\` 只对 \`左脚ＩＫ\` 打键，其余 205 根骨无键）：

\`\`\`bash
build/mmdm.exe dump_bones --model .dsh/tda/miku.pmx --motion assets/fixtures/ik-toggle-on.vmd \
  --start 0 --end 2 --output .dsh/wt/dump_nokey.jsonl
# 骨世界矩阵平移在 m[3],m[7],m[11]（src/eval/skeleton_evaluator.h:28「平移在 3/7/11」）
\`\`\`
实测：\`頭\` world=(0.000000, 17.196859, -0.118400) == 它的静置 origin（\`inspect\` 报 (0, 17.1969, -0.1184)）；\`左髪２\`（物理骨）同样 == 静置 (1.66163, 19.075561, 0.725850)。

**【直读】一个容易读错的旁注**：\`src/eval/skeleton_evaluator.h:3-4\` 写着「通道里那根骨的世界变换退化成**父骨**的世界变换（state.local 还是默认单位阵）」。那说的**不是**「没键的骨」，而是「某一遍里被跳过、从没 \`recompute_local\` 过的骨」——具体是 \`deform_after_physics\` 标记骨在**第一遍**被整体跳过的那条老缺陷（\`src/eval/skeleton_evaluator.cpp:525-526\` 的截断注释指同一件事）。这条缺陷已由 ADR-0009 的票 30 修订段（\`docs/adr/0009-…:51-63\`）与 \`tests/test_30_deform_after_physics_frame_order.py\` 钉住。

**【直读】另一条「没有通道」的等价规则**（物理侧）：\`src/core/scene.h:413\`「通道为空 = 本帧没有发布姿态，消费方按静置处理（origin + 单位旋转）」；实现见 \`src/physics/bullet_physics_stepper.cpp:317-325\`。

### 1.4 结论一句话

**【直读 + 推断 + 无法裁决混合，按档拆开】**

- **格式层：没有物理骨这个概念**（1.1，【直读】）。
- **真资产 + 真实第三方动作（lamb × miku）：物理骨上没有任何键**（0/219 轨道、0 键；1.2，【直读】）。
- **本仓自己的样机动作：有键落在物理骨上**（\`deform-after-physics.vmd\` 62 键、\`pendulum-*.vmd\` 各 1 键；1.2，【直读】）。
- **lamb-long.vmd 里那批像物理骨的名字：有轨道、但只有帧 0 一个键、且值全是零/单位**（1.2，【直读】）；它们**是不是**物理骨，本仓**无法裁决**。
- 综合成一句话：**VMD 里物理骨有没有作者写下的信号 —— 「部分」**：格式与读/写侧**原样承载**这类键（本仓样机就写了，且烘焙层还专门给物理骨写逐帧稠密键）；但盘上唯一的真实第三方动作对真资产的物理骨**一个键都没写**，它那些疑似物理骨的轨道**只有一条零值帧 0 键**。

---

## 2. 物理相关 ADR 的清单与各自的主张

目录 \`docs/adr/\`（21 条）。与物理**直接**相关的 8 条、**间接**提到物理的 4 条、纯顺带 2 条。

### 2.1 直接相关

| 编号 | 标题（文件名） | 它主张什么 | 有没有被后来的修订段覆盖 |
|---|---|---|---|
| **0001** | 放弃对 MMD 物理的逐位忠实（\`0001-abandon-bit-exact-mmd-physics.md\`） | 不复刻 MMD 物理到数值等价，只要「大体效果一致」；把**确定性**（同二进制 + 同输入 ⇒ 逐位相同）立为失去外部锚点后唯一的信任来源；验收改 H1/H2/H3 三档；物理内核钉 Bullet 2.76、默认 profile \`stable\`。 | **有**：\`## 修订（2026-09-28）\`（\`:17-37\`）只覆盖 \`Consequences\` 第 3 条里「Bullet 2.76 的来源」那一句（\`nanoem 子模块 + cmake/bullet-2.76.diff\` ⇒ 官方未打补丁 tarball）。正文其余主张（\`:3\`、\`:7\`、\`:12\`、\`:13\`、\`:15\`、\`:16\`）**没有**被覆盖。 |
| **0002** | IO 用 nanoem，求值用 saba，烘焙与控制骨架自研（\`0002-absorb-saba-source.md\`） | 读侧交 vendored nanoem，写侧自研；**求值器（骨骼求值、IK、付与/付与親、DeformAfterPhysics、物理步进顺序）以 saba 为起点改写**；烘焙/控制骨架/塌陷自研。 | **有**：\`## 修订（2026-09-28）\`（\`:17-46\`）把「文件进出交给 nanoem」收窄为**只读侧**；\`:48-51\` 补记 saba 的许可义务。正文里「Bullet 2.76 连同 \`cmake/bullet-2.76.diff\` 一并钉死」（\`:3\`）被 **ADR-0001 的修订**取代（跨条目覆盖，不是本条自己的修订段）。 |
| **0004** | 烘焙 = 塌陷为纯 FK，且必须抵消消费者的二次求值（\`0004-bake-collapses-to-pure-fk.md\`） | 烘焙把求值结果固化为纯 FK、发 IK 关闭键、对受付与影响的骨写**逆变换后的局部值**，让产物在 MMD 与 mmd_tools 里重放等于本项目预览。 | **有**：\`## 2026-09-28 补记\`（\`:11-20\`）补两条真 MMD 判定的细节（逆变换要减付与親的动画平移；帧 0 打 IK-off 键只对**模型动作文件**成立）。主句（\`:3\`、\`:7\`）未被推翻。 |
| **0008** | 内部坐标系与单位沿用 MMD（\`0008-mmd-coordinate-system-internally.md\`） | 内部一律用 MMD 的坐标系与单位（左手系、Y-up、1 单位 ≈ 8cm），只在导入/导出边界转换；理由是刚体尺寸、关节限位、付与率这些语义层的量不能简单翻转。 | **无**修订段。 |
| **0009** | 起始帧的物理初态：动画姿态 + 零速度，且起始帧内不推进物理（\`0009-start-frame-physics-initial-state.md\`） | 起始帧上每个刚体的初值取自该帧动画姿态驱动的骨骼位置、线/角速度为零；起始帧内不推进物理，它的输出就是作者写下的姿态；物理从下一帧开始；「任意帧 = 从起始帧连续跑到该帧」。 | **有两段**：\`## 修订 2026-09-28（阶段二 · 票 03 落地）\`（\`:19-48\`，起始帧住在运行期上下文而不进 profile；manifest 记 \`start_frame\`；\`physics_driver.h\` 的 \`skip_start_frame\` 也应用到自检路径；\`dump_bones --start\` 帮助文本**未同步**登记为待办）；\`## 修订（2026-09-28，票 30）\`（\`:51-74\`，姿态通道契约：第一遍算**每一根**骨、0x1000 只决定第二遍）。票 30 段同时**如实登记了一条未裁决的 MMD 语义差**（\`:65-70\`）。 |
| **0010** | 导出面零开销（\`0010-zero-overhead-export-surface.md\`） | 交付面只有未修改的 PMX + 烘焙 VMD（+ 可选 ABC）；任何塌陷不成纯 FK 的功能不许进交付路径；**我们的 IK 求解器不需要与 MMD 一致**（消费者只播 FK）。 | **无**修订段。 |
| **0011** | 未编辑的 FK↔IK 往返逐位恒等：惰性接管（\`0011-fk-ik-round-trip-is-bit-exact.md\`） | FK→IK 只建约束、惰性接管，只有真动过的帧才解算覆盖 ⇒ 未编辑的往返逐位等于原始 FK。 | **有 6 段补记**（\`:17-257\`）；其中 **补记 3（\`:59\`）明确「取代补记 2 的真值层参数化」**（控制变量从 d/L 改成 theta），**补记 5（\`:130\`）明确「取代补记 4」**的两条记载，补记 6（\`:220\`）再加一处机制。正文（\`:3-15\`）未变。 |
| **0017** | 默认窗口就是编辑器：窗口持有会话，菜单是薄接线（\`0017-the-default-window-holds-the-session.md\`） | 默认窗口持有唯一会话；菜单是薄接线；唯一写回点；探针也走菜单。 | **有**：\`### 补记（票 09，2026-10-02）：会话默认跑物理\`（\`:39-53\`）——会话 profile 默认就是物理那一份（\`kAppSessionProfileDefault\`），\`View → 物理预览\` 是显式选择，导出按会话 profile 传参。 |

### 2.2 间接（只把物理当既有事实引用，不主张物理行为）

| 编号 | 与物理的关系 | 有无修订段 |
|---|---|---|
| **0003** | \`standalone-app-qt-rhi.md:8\`「物理内核就落在我们控制之外」；\`:13\` 求值结果（物理状态、蒙皮结果）不进撤销栈；\`:15\` 范围含物理烘焙。 | 无 |
| **0012** | \`undo-restores-the-edit-data-as-recorded.md:5\` 载荷含 \`physics_simulation_enabled\`；\`:17\`「物理状态与求值结果永不进栈」；\`:24\` 撤销后必须从起始帧重建物理档。 | 无（正文标着「草稿」） |
| **0016** | \`line-endings-are-part-of-the-interface.md:8\`、\`:51\`：\`profiles/stable.json\` 的 sha256 进 \`manifest.json\` 的 \`physics.profile_sha256\`。 | 无 |
| **0005** | \`mit-license-and-binary-distribution.md:3\`「物理烘焙器能被其他工具复用」；\`:72\` saba 在 \`src/eval/**\` 与 \`src/physics/**\` 共 48 行。 | 有两段修订（都与许可有关，与物理行为无关） |

顺带命中（与物理无关，只是词面）：\`0014\`（"模拟不可写"）、\`0015\`/\`0018\`/\`0019\`/\`0020\`（grep 命中来自别的词）。

### 2.3 条目里「关于 MMD 行为的断言」原文摘录（逐条）

**【直读】**（全是原文引用，行号在条目内）

- **ADR-0001:3** —「理由：MMD 是闭源软件，其物理参数没有规范可依；唯一可用的参考（MMDBridge 的产物）本身是关闭 IK、丢弃插值曲线、帧内顺序由非稳定排序决定的有损投影，逐位对拍既不可达也无意义」
- **ADR-0001:7** —「**逐位复现 MMD 的物理**：需要逆向一个闭源引擎的全部求解器参数与更新顺序，且因 2.88 重写过 GJK 精度，即使参数全部对齐也无法数值等价。放弃。」
- **ADR-0001:14** —「物理内核钉死 **Bullet 2.76**（nanoem 的子模块 \`3629df72\`，MMD 所用 2.75 的邻代，附其 \`cmake/bullet-2.76.diff\`）。2.81 之后引入的六项默认值改动（…）因此**根本不存在**」（来源句已被 \`:17-37\` 的修订取代；"MMD 所用 2.75 的邻代"这句未被修订段点名覆盖）
- **ADR-0002:3** —「它读写 PMX / PMD / VMD / PMM / VPD / NMD，并把 Bullet 2.76 连同 \`cmake/bullet-2.76.diff\` 一并钉死。求值器（骨骼求值、IK、付与/付与親、DeformAfterPhysics、**物理步进顺序**）以 saba（MIT）为起点改写。」（Bullet 那句被 ADR-0001 修订取代；"物理步进顺序以 saba 为起点"未被覆盖）
- **ADR-0004:3** —「消费者（MMD、Blender 的 mmd_tools）总会重新施加付与；把解算后的终值直接写进去会造成二次施加——MMDBridge 的 issue #3 正是 \`足/足D\` 的双重变换。IK 有开关（VMD 的 IK 段，mmd_tools 在 \`core/vmd/importer.py:557-584\` 明确按首帧状态应用），付与**没有开关**」
- **ADR-0004:7** —「烘焙产物在 MMD 与 mmd_tools 中重放时，必须逐帧等于 MikuMikuDream 中所示」
- **ADR-0004:19** —「单变量对照（\`ikoff-bakeshape\`：\`cams=0\` + 帧 0 一组 IK 项，\`enabled=0\`，形状与本 ADR 要求的一致）⇒ **MMD 遵守它**（腿部骨骼保持 FK，不再被 IK 解算器覆盖）。」
- **ADR-0004:20** —「而同一批样机里凡是**带相机段**的模型动作，MMD 都读不到其后的 IK 段（\`ik-toggle-on\`/\`-off\` 两份真值**逐字节相同**）。」
- **ADR-0008:3** —「内部一律使用 MikuMikuDance 的坐标系与单位（左手系、Y-up、1 单位 ≈ 8cm）」
- **ADR-0009:5** —「理由：MikuMikuDance 自己**没有**这条约定。它有两条物理路径，行为不同——**预览态**依赖用户从哪里开始拖动、往哪个方向拖，实测能采出「帧 0 已经自由落体约 640 帧」这种历史残留（\`.dsh/ground/oracle/\` 里的 pendulum-free 采集）；**渲染态**可复现，总是从起始帧的动画姿态与零速度开始。」
- **ADR-0009:9** —「**起始帧输出 = 动画姿态再前进该帧的子步**（与 MMD 渲染的观感更一致）」
- **ADR-0009:14** —「代价：我们交付的第 0 帧比 MMD 渲染的第 0 帧**少一步物理**。」
- **ADR-0009:65-68** —「**与 saba / 真实 MMD 的语义差别（如实登记，不当作已解决）**：saba 的节点跨帧**有状态**（\`UpdateNodeAnimation(false)\` 同样跳过标记骨，\`m_global\` 停在**上一帧**第二遍的结果上），所以真实 MMD 在物理那一步看到的标记骨姿态**很可能是「上一帧的最终姿态」**。我们选了**无状态**的本帧动画姿态…**这是 C5 要拿真值判的问题** —— 票 30 没有跑真实 MMD、没有 oracle 数字，所以这一条**没有被裁决**」
- **ADR-0010:10** —「**我们的 IK 求解器不需要与 MMD 一致**：消费者只播 FK，从不解算 IK。」（IK，不是物理；但它是同族"不必还原 MMD"的断言）
- **ADR-0011:39** —「**真值层（只在域内承诺）**：\`会话姿态 == 真 MMD\` **只**在「FK / 付与 / **物理** / **目标远离可达边界（d/L < 0.90）** 的 IK 链」上背书。」（该参数化已被**同文件补记 3（\`:76-79\`）取代**）
- **ADR-0017:43** —「用户报「预览与导出几乎无物理，只有发梢轻微晃动」；引擎没坏，18586 个位置键的差别在票 09 的实测里」（这是**本产品**的用户报告，不是 MMD 行为断言）

**【无法裁决】** 上表里凡是断言"MMD 是这样做的"的句子（尤其 ADR-0009:5 的"渲染态从起始帧的动画姿态与零速度开始"、ADR-0009:14 的"少一步物理"、ADR-0009:65-68 的"很可能是上一帧的最终姿态"、ADR-0001:7 的"2.88 重写过 GJK"、ADR-0004:19-20 的 MMD IK 行为），**本仓都不能复核**：仓库里没有真 MMD 的渲染路径采集，也没有真 MMD 的源码。

---

## 3. CONTEXT.md 里与物理 / 求值顺序 / 初态有关的词条现状

**【直读】** 全文 195 行；逐条列（词、行号、定义原文）。

| # | 词 | 行号 | 定义原文（逐字） |
|---|---|---|---|
| 1 | **场景 (Scene)** | 7-9 | 「一次编辑、播放与烘焙的完整单位，包含若干模型实例、一个共享的物理世界、相机与音频。物理世界属于场景，不属于模型——不同模型实例的刚体在同一个世界中互相碰撞。」 |
| 2 | **物理骨骼 (Physics Bone)** | 24-25 | 「与刚体关联的骨骼：作为刚体宿主的静态刚体骨骼，以及被动态刚体驱动的骨骼。」 |
| 3 | **静置 (Rest)** | 27-30 | 「资产自带的建模状态：每根骨在文件里写下的局部原点、层级与蒙皮目标。它不随帧变化，求值与物理都只读它。」 |
| 4 | **姿态 (Pose)** | 32-35 | 「骨骼在**某一帧**的当前状态：位置与旋转。它由求值从动作与模型自带的求值规则（IK、付与）算出来；模拟的结果也是姿态。」 |
| 5 | **姿态通道 (Pose Channel)** | 37-41 | 「场景里承载**当前帧姿态**的那份数据，与静置数据分开存放。求值写它，物理读它（跟随骨骼的刚体按它摆位）、也写它（被物理驱动的骨骼的结果落在姿态里）；逐帧整体覆盖，不携带历史，因此「从哪一帧开始跑」不改变结果。」 |
| 6 | **模拟 (Simulation)** | 88-89 | 「求值过程中推进物理世界的那一段。」 |
| 7 | **物理 Profile** | 99-100 | 「一组仿真与求解器参数（步长、子步、迭代、休眠、阻尼处理等）。每一份烘焙产物都必须记录生成它的 Profile 版本。」 |
| 8 | **会话 Profile (Session Profile)** | 102-106 | 「窗口那个会话**此刻真的**在用的那一份物理 Profile（\`none\` = 不跑物理，求的就是纯 FK/IK）。它只有一个选择开关（View → 物理预览），改它就是**重建会话**——于是「窗口里看见的」与「导出的」永远是同一份，不可能漂；默认是具名的那一份（与 CLI 的默认同一份），不是 \`none\`（见 ADR-0017 的那条口径）。」 |
| 9 | **预览态物理 / 渲染态物理** | 108-110 | 「MikuMikuDance 的两条物理路径：预览态依赖用户从哪里开始拖动、往哪个方向拖，不可复现；渲染态从起始帧的动画姿态与零速度开始，可复现。我们只对后者负责，并刻意偏离前者——我们的预览同样可复现。」 |
| 10 | **仿真步长 (Simulation Step)** | 117-119 | 「求值时物理世界推进的固定间隔，为时间轴帧长的 1/N。它与显示帧率完全解耦，且永不依赖求解器内部的时间累加。」 |
| 11 | **起始帧 (Start Frame)** | 121-123 | 「一次模拟或烘焙的起点帧。物理世界的初态取自这一帧的动画姿态，且这一帧内不推进物理——它的输出就是作者写下的姿态。它与「帧 0」不是一回事。」 |
| 12 | **塌陷 / 烘焙**（相邻） | 91-97 | 「塌陷：把控制骨架与模型自带的求值规则（IK、付与、付与親）转换为形变骨架 FK 关键帧的等价变换。」「烘焙：把求值结果固化为纯 FK 关键帧动作的过程，以塌陷为前提。烘焙产物的语义是：任何消费者按纯 FK 播放，都得到与 MikuMikuDream 中所见相同的结果。」 |
| 13 | **Oracle（基准）** | 127-130 | 「用真实 MikuMikuDance 与 MMDBridge 采集的参考数据…它不是 CI 的验收门槛，也不是我们要复刻的目标。」 |
| 14 | **测试样机 (Test Fixture)** | 132-134 | 「由我们自己制作、可进仓库的最小模型与动作（单刚体、单关节、链式下垂、多模型碰撞对等），用于自动化回归。」 |

### 3.1 按已测事实标「不准确 / 无处安放」

只报事实与行号，不改。

**(a) 「物理骨骼」\`CONTEXT.md:24-25\`——词条的定义比代码宽一格。**

- 词条说物理骨包含「作为刚体宿主的**静态**刚体骨骼」（= mode 0，follow-bone）。
- 代码里"物理骨"这个集合**不含 mode 0**：\`src/eval/eval_probe_operator.cpp:439-444\`（\`physics_bones\`「模式 1/2 的宿主骨」，显式 \`continue\` 掉 mode 0）；写回同样跳过：\`src/physics/bullet_physics_stepper.cpp:918-920\`（\`binding->mode != Physics && != PhysicsAndBone → continue\`）；烘焙的稠密键也分两类（\`src/bake/bake_operator.cpp:572-585\`：mode 1/2 → \`physics_driver\`，mode 1 的子骨 → \`physics_child\`；mode 0 的宿主骨**不**因此变稠密）。
- 实测口径差：miku 有 24 个 mode-0 刚体、66 个 mode-1/2 宿主骨；引擎报的 \`physics_driven\` 是 **66**（1.2 的交叉验证），不是 90 或 66+24。

**(b) 「起始帧」\`CONTEXT.md:121-123\`——没提「初态可行性」。**

- 词条只说「物理世界的初态取自这一帧的动画姿态」。
- 实测（\`.scratch/physics-collapse/issues/06-mode2-angular-residual-scope.md:13-17\`、\`:46-52\`）：真资产 + lamb-long 0..120 帧、35 个含 mode-2 的关节，**28/4235 个样本**越出关节角限位盒（余量 15 度），最坏 **39.471 度 @ \`ﾈｸﾀｲ５\` 第 4 帧**；**第 0 帧本身就越界 19.153 度（\`ﾈｸﾀｲ１\`）**，而那一帧物理一次都没推进——越界来自「起始姿态 = 动画姿态」这条语义；17 个落在 f0..8 的样本是「把起始越界拉回来」的收敛暂态，11 个是稳态残留（全在左髪链，已开票 07）。
- 另一份现场记录：\`.scratch/physics-collapse/spec.md\`「现象/已测事实」段（同一份会话在第 120 帧 \`しっぽ１２\` y=-219.95；换成静置起点则 y=-0.96；10 次迭代扛不住）。
- 也就是说：**「初态取自动画姿态」这条语义成立且被测试钉住（见 §4），但这条初态在资产自己的约束下可以是不可行的**——词条里没有这句话的位置。

**(c) 「姿态通道」\`CONTEXT.md:37-41\`——末句「因此『从哪一帧开始跑』不改变结果」与实测不一致。**

- 前半句（逐帧整体覆盖、不携带历史）与代码一致（\`src/eval/skeleton_evaluator.cpp:416\` 每帧把 \`physics_driven\` 清成 false；\`src/physics/bullet_physics_stepper.cpp:314-315\` 通道是本帧权威）。
- 但**改起始帧会改结果**：\`tests/test_03_start_frame_semantics.py:116-122\` 断言 \`--start 0\` 与 \`--start 10\` 在**帧 10** 上的 FK 值差 > 0.2、与物理值差 > 1e-3，并写「--start 0 跑到帧 10 时帧 10 必须已经含物理（它的起始帧是 0）」；\`tests/test_15_timeline.py:204-213\` 断言两个 \`--start\` 在**同一帧**给出**不同** \`fingerprint\`。
- 代码侧依据：\`src/eval/skeleton_evaluator.cpp:530-531\`（\`advance_physics = (frame != start_frame)\`）与 \`src/physics/bullet_physics_stepper.cpp:409-434\`（刚体初值 = 起始帧骨姿 × offset）。

**(d) 「预览态物理 / 渲染态物理」\`CONTEXT.md:108-110\`——断言的是 MMD 行为，本仓无判据。**

- 词条写「渲染态从起始帧的动画姿态与零速度开始，可复现」。
- 本仓**没有**任何机器可读的渲染路径采集记录：已入库的真值 provenance（schema \`mmdm.oracle.provenance/1\`）**没有** \`physics_reset\`、也**没有** \`switches\` 字段——实测 6 份：\`assets/oracle/{append-translate,chain-hang,chain-hang-vertex-0,chain-hang-vertex-0-another,chain-hang-vertex-1,ikoff-nocam}/provenance.json\` 里 \`d.get('physics_reset')\` 与 \`d.get('switches')\` 都是 \`None\`（键不存在）。
- 采集器**支持**这两个字段（\`scripts/mmd_oracle_collect.py:106\` 定义 \`physics_reset\` 的语义「★ 是否做过物理重置 ★ 布尔。语义照 ADR-0009 的渲染路径」；\`:117\`、\`:193\` 的 \`/2\` schema 才带 \`switches\` 与 \`vertex_stream\`），但**盘上这批是 \`/1\`**。
- ADR-0009 的 Consequences 第 4 条（\`:17\`）要求「oracle 的采集必须走渲染路径、禁止预滚与拖动，并把「是否做过物理重置」记进 provenance」——就盘上数据而言，这条要求**没有落到已入库的 provenance 里**。
- 结论档：**【无法裁决】**（MMD 的渲染态行为要真 MMD 或它的采集记录）。

**(e) 与代码一致、暂未发现问题的**（也报，便于对照）：\`静置\`（\`27-30\`，物理只读 \`Bone::origin\`：\`src/physics/bullet_physics_stepper.cpp:409-413\`）、\`姿态\`（\`32-35\`）、\`模拟\`（\`88-89\`）、\`物理 Profile\`（\`99-100\`）、\`会话 Profile\`（\`102-106\`，与 ADR-0017 补记一致）、\`仿真步长\`（\`117-119\`，\`src/eval/skeleton_evaluator.cpp:483-485\` 与 \`src/physics/bullet_physics_stepper.cpp:901-904\`）、\`场景\`（\`7-9\`，共享物理世界）。

---

## 4. 现在有哪些判据钉住了「起始帧的输出 = FK 姿态」

**【直读】** 先给代码侧的承重实现（这是判据盯着的东西）：

- \`src/eval/skeleton_evaluator.cpp:530-531\`：\`const FrameIndex start_frame = …; const bool advance_physics = (frame != start_frame);\`，\`:535\` 的 substep 循环以 \`advance_physics\` 为条件。
- \`src/physics/bullet_physics_stepper.cpp:905\`：只有真的走过 substep 才置 \`advanced_this_frame = true\`；\`:915-917\`：\`const bool advanced = impl_->advanced_this_frame; for (const auto& binding : impl_->bindings) { if (!advanced) break; … }\` ⇒ 起始帧**一次写回都不做**，通道里留的就是 \`publish_pose\` 发布的 FK 姿态。
- \`src/physics/physics_driver.h:14-18\`、\`:38-49\`：自检路径同一条语义（\`skip_start_frame = true\` 默认；起始帧的 substep 计进 \`start_frame_substeps_skipped\`，不计进 \`steps\`）。
- 实测复核（【直读】，\`dump_bones\` 逐字节比）：\`--profile stable\` 与不带 profile 的两跑，**帧 0 的 206×1 个矩阵逐元素相同**（0 处差异），差异从帧 1 起出现（120 处/帧）。

### 4.1 会因「帧 0（起始帧）的物理骨输出不再是 FK 姿态」而变红

| 文件:行 | 模块.用例 | 钉住什么 |
|---|---|---|
| \`tests/test_03_start_frame_semantics.py:91\` | \`StartFrameIsTheAuthorPoseTest.test_start_frame_output_is_the_fk_pose_bit_for_bit\` | 起始帧**逐位**等于 FK（\`assertEqual(worst, 0.0)\`） |
| \`tests/test_03_start_frame_semantics.py:104\` | \`StartFrameIsTheAuthorPoseTest.test_the_start_frame_is_the_only_frame_that_equals_fk\` | 起始帧之后必须**不**等于 FK（同族的另一半） |
| \`tests/test_03_start_frame_semantics.py:116\` | \`StartFrameIsTheAuthorPoseTest.test_frame_zero_is_not_the_start_frame\` | \`:122\` \`assertEqual(max_abs_diff(fk[START], phys[START]), 0.0)\` |
| \`tests/test_03_start_frame_semantics.py:124\` | \`StartFrameIsTheAuthorPoseTest.test_bake_delivers_the_fk_pose_at_the_start_frame\` | \`:138\` ground-truth 与 FK 逐位相同；\`:142\` 烘出的产物在起始帧逐位相同 |
| \`tests/test_03_start_frame_semantics.py:170\` | \`PhysicsProbeStartFrameTest.test_no_substep_is_taken_in_the_start_frame\` | \`steps == 0\`、\`start_frame_substeps_skipped == SUBSTEPS\` |
| \`tests/test_03_start_frame_semantics.py:179\` | \`PhysicsProbeStartFrameTest.test_every_body_is_at_rest_at_the_start_frame\` | 起始帧每个刚体的线/角速度逐位为 0 |
| \`tests/test_03_start_frame_semantics.py:193\` | \`PhysicsProbeStartFrameTest.test_the_probe_reports_the_zeroed_initial_state\` | \`initial_linear/angular_velocity == 0\`；\`落下物.initial_position == [0,1,0]\` |
| \`tests/test_06_bake.py:344\` | \`TestBakeOutputs.test_physics_profile_changes_the_artifact\` | \`:367\` \`frame0 == 0.0\`（物理开 vs 关）；\`:372-374\` \`earliest_differing == 1\`（"帧 0 不许有差异"） |
| \`tests/test_07_export_abc.py:146\` | \`ExportAbcFixtureTest.test_physics_changes_the_exported_vertices\` | \`:164-165\` 起始帧导出顶点与 \`--physics off\` 逐位相同；\`:168-169\` worst 必须在起始帧之后 |
| \`tests/test_15_timeline.py:191\` | \`TimelineDumpTest.test_start_frame_does_not_advance_physics\` | \`:196-198\` 起始帧的帧摘要与 \`--profile none\` 相同、\`physics_advanced == false\` |
| \`tests/test_15_timeline.py:204\` | \`TimelineDumpTest.test_start_frame_is_respected_not_implicitly_zero\` | \`:209-213\` \`--start 3\` 的第 3 帧 \`physics_advanced == false\`，且两个 \`--start\` 的同帧 fingerprint 必须不同 |
（**不**算红）\`tests/test_72_joint_limit_guard.py:349\` \`ChainPinnedFixtureTest.test_the_joint_frames_are_the_assets_rest_data\`：它断言不喂动作那一跑的第 0 帧正好是骨架静置（\`REST_SELF_CHECK = 0.01\`，\`:76\`），docstring 明说挡住「把起始姿态当作静置」这类仪器错误（\`:352-353\`）——但**不喂动作 ⇒ 动画姿态 == 静置**，所以这条对起始语义变化**不敏感**，不会红。真正建在起始姿态上的是 \`tests/test_72_joint_limit_guard.py:396\`（\`test_the_real_asset_tail_leaves_its_boxes\`，真资产 + lamb 0..120；它**今天就故意是红的**，docstring \`:397\`；它量出来的 61.556 / 62.6065 单位（\`:373\`）是随起始姿态走的数）。

（同族的"不会红但会变"的：\`tests/test_03_start_frame_semantics.py:83/87/147\`。）

### 4.2 会因「物理世界从起始帧之前 K 帧起跑」而变红

这一档**包含** 4.1 的整张表（预滚会让起始帧输出不再等于 FK），另外单独钉住"初态就是这一帧的姿态、零速度、只走一步"的判据：

| 文件:行 | 模块.用例 | 钉住什么 |
|---|---|---|
| \`tests/test_03_start_frame_semantics.py:108\` | \`StartFrameIsTheAuthorPoseTest.test_the_first_moving_frame_starts_from_the_animated_pose\` | \`FK(START) − phys(START+1) ≈ ONE_FRAME_FALL = 0.08163011\`（\`delta=1e-3\`，\`:18-19\`）——**只**积累一帧自由落体；多跑 K 帧必然超差 |
| \`tests/test_05_profile.py:203\` | \`SubstepsTest.test_allowed_counts_change_the_step_count_and_dt\` | \`:209-210\` \`steps == (frames-1)*n\`、\`start_frame_substeps_skipped == n\`（\`steps_after_the_start_frame\` 定义在 \`:18-19\`） |
| \`tests/test_05_profile.py:125\` | \`ProfileResolutionTest.test_env_profiles_dir_is_checked_before_the_executable_directory\` | \`:140-141\` 同上口径 |
| \`tests/test_05_profile.py:151\` | \`ProfileResolutionTest.test_unknown_name_warns_and_uses_the_builtin_default\` | \`:161\` 同上口径 |
| \`tests/test_05_profile.py:179\` | \`ProfileStrictnessTest.test_unknown_field_warns_but_still_runs\` | \`:187\` 同上口径 |
| \`tests/test_08_h1.py:209\` | \`H1ThresholdControlsTest.test_persistent_penetration\` | \`:216\` \`persistent == 3\`，注释逐字写着「expected 3 frames **after the ticket-03 start-frame change**; if the physics or the fixture changed, recalibrate」——即这条数值是**因起始帧语义而重锚过的** |
| \`tests/test_03_start_frame_semantics.py:91/104/116/124\` | 见 4.1 | 起始帧输出 = FK |

（**由之推断**：\`tests/test_05_physics.py\` 里以 \`initial_position\`/\`initial_rotation\` 为**相对**基准的用例（\`:122-133\`、\`:135-144\`、\`:146-153\`、\`:161-175\`、\`:225-228\`、\`:257\`、\`:372-373\`）本身不会因为初态变了而红，但其中带**绝对阈值**的那几条（\`:140\` \`|y-0.2|<0.02\`、\`:171\` \`droop<0.40\`、\`:175\` \`droops[-1]>0.2\`、\`:226-228\` \`initial-0.3 … initial-0.45\`）会随初态一起漂，需要重新标定。这一条是推断，不是实测。）

### 4.3 \`assets/\` 与 \`build/test-results/\` 里的 sha256 / 字节基线

**【直读】**

- \`build/test-results/\`：**27 个 \`.txt\`**，只有测试转录，**没有任何字节基线文件**（\`find build/test-results -type f ! -name "*.txt"\` 为空）。转录里出现的 sha256 全是**运行时算出来的**（例：\`test_collapse_twice_is_byte_identical … sha256=3af5b276…\`、\`ROUNDTRIP single-leg-ik … sha256=b8232d8c…\`），是"两跑逐字节相同"的自证，不是存档基线。
- \`assets/\`：被**字面 sha256 钉死**的产品字节基线只有 **1 份**，而且它**不含物理**：
  - \`assets/oracle/synthetic/chain-hang.dump_bones.jsonl\`，sha256 \`c927da2fc9cde42dccf7666cbeb97a0790feb08a477767e0c3487922d9bbd695\`，钉在 \`tests/test_09_oracle.py:22\`（\`BASELINE_SHA256\`）+ \`:377-380\`。
  - 它**是 FK 轨迹、物理关**：\`assets/oracle/README.md:87\`「拿**真实 dump** 当 \`ours\` 的那一组**必须 FAIL**：\`dump_bones\` 不给 \`--profile\` ⇒ 那是 **FK 轨迹**」；\`assets/oracle/synthetic/control-results.json:9\`（\`baseline_note\`）「基线**没变**（FK 轨迹与物理无关）」。
- \`assets/\` 里其余带 sha256 的东西都**不是产品基线**：
  - \`assets/oracle/synthetic/control-*.jsonl\` + \`control-results.json\`：合成对照信号（\`provenance.json\` 自报 \`"synthetic": true, "real_mmd_data": false\`）；\`control-results.json\` 记的 \`baseline_sha256\` 指的就是上面那份 FK 基线，**没有测试钉它自己的 sha256**（\`grep -rn "control-results" tests/*.py\` 零命中）。
  - \`assets/fixtures/manifest.json\`、\`assets/oracle/*/provenance.json\`、\`assets/oracle/status.json\`、\`assets/mmd-authored/README.md\`：钉的是**输入资产**（PMX/VMD）与**采集数据**（\`oracle.jsonl\`、\`oracle.vertices.jsonl\`）的 sha256，不是我们的烘焙/求值产物。
  - \`assets/oracle/synthetic/control-results.json\` 自己那份 \`a4cbe138…\` 只出现在 ADR-0009 的修订段文字里（\`docs/adr/0009-…:48\`），不在任何测试里。
- \`assets/oracle/*/provenance.json\` 的 \`physics_reset\` 与 \`switches\` **键不存在**（见 §3.1(d)）。

**⇒ 结论（【直读】）**：\`assets/\` 与 \`build/test-results/\` 里**没有**任何钉死的 sha256/字节基线覆盖「含姿态通道 + 物理开」的产物；唯一被字面钉住的产品基线是**物理关的 FK 轨迹**。

### 4.4 价签（总数与清单）

- **会因「起始帧输出不再是 FK 姿态」而变红的用例：11 条**（4.1 表；跨 4 个模块：\`test_03_start_frame_semantics\`(7)、\`test_06_bake\`(1)、\`test_07_export_abc\`(1)、\`test_15_timeline\`(2)）。
- **会因「物理世界从起始帧之前 K 帧起跑」而变红的用例：17 条**＝ 4.1 的 11 条 + 4.2 表里另外 **6** 条（\`test_03_start_frame_semantics:108\`、\`test_05_profile\` 的 \`:125/:151/:179/:203\` 四条、\`test_08_h1:209\`；4.2 表里 \`test_03:91/104/116/124\` 与 4.1 重合，不重复计）。
- **需要重新标定、但不是硬红**：\`tests/test_05_physics.py\` 里 4 处带绝对阈值的用例（**推断**）。
- **不在 master 上的相关判据**：\`tests/test_73_mode2_angular_guard.py\` 只存在于分支 \`impl/physics-collapse-guard\`（\`git ls-tree -r HEAD --name-only | grep test_7\` 无它；\`git ls-tree -r impl/physics-collapse-guard --name-only\` 有它）。\`tests/test_72_joint_limit_guard.py:407-408\` 的注释点名了这个文件。今天 master 上的 \`test_72\` 有两处**故意保持红**（\`:370-375\`、\`:396-398\`）。
- **字节基线**：0 份覆盖"含姿态通道 + 物理开"的产物；唯一被字面钉住的产品基线是物理关的 FK 轨迹（§4.3）。
- **文档侧同步面**（供计价）：\`CONTEXT.md\` 的 \`起始帧\`(121-123) 与 \`姿态通道\`(37-41) 与 \`预览态物理/渲染态物理\`(108-110)；\`docs/adr/0009\`（正文 \`:3-17\` + 两段修订 \`:19-74\`）；CLI 帮助文本两处（\`src/eval/dump_bones_operator.cpp:97\`、\`src/bake/bake_operator.cpp:397\`，逐字写着 "the physics world is rebuilt here from this frame's pose with zero velocities, and this frame itself is not advanced"）；\`tests/test_03_start_frame_semantics.py:18-21\` 的四个魔法数。

---

## 附录 A · 扫描器源码（复跑用）

把下面整块存成 \`.dsh/wt/vmd_physics_scan.py\`（\`.dsh\` 被 \`.gitignore\` 忽略，不入库），然后：

\`\`\`bash
python .dsh/wt/vmd_physics_scan.py .dsh/tda/miku.pmx .dsh/lamb/*.vmd assets/fixtures/*.vmd
# 单份对照：
python .dsh/wt/vmd_physics_scan.py assets/fixtures/deform-after-physics.pmx assets/fixtures/deform-after-physics.vmd
\`\`\`

\`\`\`python
#!/usr/bin/env python3
"""One-shot fact-finding scanner (not part of the product).

Reads a PMX model and one or more VMD motions and reports:
  * which bones the model's rigid bodies of mode 1/2 (physics / physics+bone-position) are bound to
  * for each motion, how many bone tracks fall on those physics bones, and on non-physics bones
Usage:  python vmd_physics_scan.py <model.pmx> <motion.vmd> [motion.vmd ...]
"""
import struct, sys, glob

class R:
    def __init__(self, b): self.b = b; self.o = 0
    def u8(self):
        v = self.b[self.o]; self.o += 1; return v
    def u16(self):
        v = struct.unpack_from('<H', self.b, self.o)[0]; self.o += 2; return v
    def i32(self):
        v = struct.unpack_from('<i', self.b, self.o)[0]; self.o += 4; return v
    def u32(self):
        v = struct.unpack_from('<I', self.b, self.o)[0]; self.o += 4; return v
    def f(self):
        v = struct.unpack_from('<f', self.b, self.o)[0]; self.o += 4; return v
    def fs(self, n):
        v = struct.unpack_from('<%df' % n, self.b, self.o); self.o += 4 * n; return v
    def raw(self, n):
        v = self.b[self.o:self.o + n]; self.o += n; return v

def text(r, enc):
    n = r.i32()
    return r.raw(n).decode('utf-16-le' if enc == 0 else 'utf-8', errors='replace')

def _s8(r):
    v = struct.unpack_from('<b', r.b, r.o)[0]; r.o += 1; return v
def _s16(r):
    v = struct.unpack_from('<h', r.b, r.o)[0]; r.o += 2; return v

def idx(r, size):
    if size == 1: return _s8(r)
    if size == 2: return _s16(r)
    return r.i32()

def read_pmx(path):
    data = open(path, 'rb').read()
    r = R(data)
    assert r.raw(4) == b'PMX ', 'not a PMX file'
    version = r.f()
    info_length = r.u8()          # PMX 2.0: p[8] is the "info length" byte and must be 8
    assert info_length == 8, info_length
    enc, auv, vsz, tsz, msz, bsz, mosz, rsz = (r.u8() for _ in range(8))
    model = dict(version=version, encoding='utf16le' if enc == 0 else 'utf8',
                 index_sizes=dict(vertex=vsz, texture=tsz, material=msz, bone=bsz, morph=mosz, rigid=rsz))
    model['name'] = text(r, enc); text(r, enc); text(r, enc); text(r, enc)  # name, name_en, comment, comment_en
    n = r.i32()
    for _ in range(n):
        r.fs(3); r.fs(3); r.fs(2); r.fs(4 * auv)
        t = r.u8()
        if t == 0: idx(r, bsz)
        elif t == 1: idx(r, bsz); idx(r, bsz); r.f()
        elif t == 2: [idx(r, bsz) for _ in range(4)]; r.fs(4)
        elif t == 3: idx(r, bsz); idx(r, bsz); r.f(); r.fs(9)
        elif t == 4: [idx(r, bsz) for _ in range(4)]; r.fs(4)
        else: raise SystemExit('unknown skinning type %d' % t)
        r.f()
    n = r.i32(); r.raw(n * vsz)
    n = r.i32()
    for _ in range(n): text(r, enc)
    n = r.i32()
    for _ in range(n):
        text(r, enc); text(r, enc); r.fs(4); r.fs(3); r.f(); r.fs(3); r.u8(); r.fs(4); r.f()
        idx(r, tsz); idx(r, tsz); r.u8(); common = r.u8()
        if common != 0: r.u8()
        else: idx(r, tsz)
        text(r, enc); r.i32()
    n = r.i32()
    bones = []
    for i in range(n):
        b = dict(index=i, name=text(r, enc), name_en=text(r, enc))
        b['position'] = r.fs(3); b['parent'] = idx(r, bsz); b['layer'] = r.i32(); b['flags'] = r.u16()
        if b['flags'] & 0x0001: b['tail_bone'] = idx(r, bsz)
        else: b['tail_offset'] = r.fs(3)
        if b['flags'] & 0x0300:      # rotation-append / move-append: parent + weight present only then
            b['append_parent'] = idx(r, bsz); b['append_weight'] = r.f()
        if b['flags'] & 0x0400: r.fs(3)
        if b['flags'] & 0x0800: r.fs(6)
        if b['flags'] & 0x2000: r.i32()
        if b['flags'] & 0x0020:
            b['ik_target'] = idx(r, bsz); r.i32(); r.f()
            for _ in range(r.i32()):
                idx(r, bsz)
                if r.u8() == 1: r.fs(6)
        bones.append(b)
    model['bones'] = bones
    n = r.i32()
    for _ in range(n):
        text(r, enc); text(r, enc); r.u8(); t = r.u8(); cnt = r.i32()
        for _ in range(cnt):
            if t == 0: idx(r, mosz); r.f()
            elif t == 1: idx(r, vsz); r.fs(3)
            elif t == 2: idx(r, bsz); r.fs(7)
            elif t in (3, 4, 5, 6, 7): idx(r, vsz); r.fs(4)
            elif t == 8: idx(r, msz); r.u8(); r.fs(4); r.fs(3); r.f(); r.fs(3); r.fs(4); r.f(); r.fs(12)
            elif t == 9: idx(r, mosz); r.f()
            elif t == 10: idx(r, rsz); r.u8(); r.fs(6)
            else: raise SystemExit('unknown morph type %d' % t)
    n = r.i32()
    for _ in range(n):
        text(r, enc); text(r, enc); r.u8()
        for _ in range(r.i32()):
            t = r.u8()
            if t == 0: idx(r, bsz)     # target 0 = bone, 1 = morph
            else: idx(r, mosz)
    n = r.i32()
    bodies = []
    for i in range(n):
        rb = dict(index=i, name=text(r, enc), name_en=text(r, enc))
        rb['bone'] = idx(r, bsz); rb['group'] = r.u8(); rb['mask'] = r.u16(); rb['shape'] = r.u8()
        rb['size'] = r.fs(3); rb['position'] = r.fs(3); rb['rotation'] = r.fs(3)
        rb['mass'] = r.f(); rb['move_damping'] = r.f(); rb['rotation_damping'] = r.f()
        rb['restitution'] = r.f(); rb['friction'] = r.f(); rb['mode'] = r.u8()
        bodies.append(rb)
    model['rigid_bodies'] = bodies
    return model

def read_vmd(path):
    data = open(path, 'rb').read()
    r = R(data)
    header = r.raw(30)
    model_name = r.raw(20)
    n = r.u32()
    tracks = {}
    for _ in range(n):
        name = r.raw(15); frame = r.u32(); r.fs(7); r.raw(64)
        nm = name.split(b'\x00')[0].decode('cp932', errors='replace')
        tracks.setdefault(nm, []).append(frame)
    return dict(path=path, header=header,
                model_name=model_name.split(b'\x00')[0].decode('cp932', errors='replace'),
                bone_key_count=n, tracks=tracks)

def main():
    model_path = sys.argv[1]
    motions = []
    for a in sys.argv[2:]:
        motions.extend(sorted(glob.glob(a)) if any(c in a for c in '*?[') else [a])
    m = read_pmx(model_path)
    bones = m['bones']
    phys = set(); phys_names = {}
    for rb in m['rigid_bodies']:
        if rb['mode'] in (1, 2) and 0 <= rb['bone'] < len(bones):
            phys.add(rb['bone'])
            phys_names.setdefault(bones[rb['bone']]['name'], []).append((rb['index'], rb['name'], rb['mode']))
    print('# model %s  name=%r  bones=%d rigid_bodies=%d' % (model_path, m['name'], len(bones), len(m['rigid_bodies'])))
    from collections import Counter
    mc = Counter(rb['mode'] for rb in m['rigid_bodies'])
    print('# rigid body modes: ' + ', '.join('mode %d: %d' % (k, v) for k, v in sorted(mc.items())))
    print('# physics bones (mode 1/2 host bones): %d distinct' % len(phys))
    print('# physics bone names: ' + ' | '.join(sorted(phys_names)))
    for mo in motions:
        v = read_vmd(mo)
        names = set(v['tracks'])
        model_names = {b['name'] for b in bones}
        inter = sorted(names & set(phys_names))
        control = sorted((names & model_names) - set(phys_names))
        unknown = sorted(names - model_names)
        print('\n## %s' % mo)
        print('   header=%r target_model=%r bone_keys=%d distinct_tracks=%d' % (
            v['header'], v['model_name'], v['bone_key_count'], len(names)))
        print('   tracks_on_physics_bones=%d  ratio_of_tracks=%.4f  (keys on physics bones=%d)' % (
            len(inter), (len(inter) / len(names)) if names else 0.0,
            sum(len(v['tracks'][n]) for n in inter)))
        print('   physics-bone examples: ' + ', '.join(
            '%s(rb=%s,keys=%d)' % (n, phys_names[n][0][1], len(v['tracks'][n])) for n in inter[:3]))
        print('   tracks_on_control_bones(non-physics model bones)=%d' % len(control))
        print('   tracks_not_in_model_bones=%d  examples=%s' % (len(unknown), unknown[:5]))

main()
\`\`\`

## 附录 B · 本次跑过的命令清单

\`\`\`bash
git worktree add -b impl/physics-adr-facts .dsh/wt/physics-adr-facts HEAD

# §1.2 模型/动作交集（自写工具）
python .dsh/wt/vmd_physics_scan.py .dsh/tda/miku.pmx .dsh/lamb/*.vmd assets/fixtures/*.vmd
python .dsh/wt/vmd_physics_scan.py assets/fixtures/deform-after-physics.pmx assets/fixtures/deform-after-physics.vmd

# §1.2 引擎侧交叉验证（66 根物理骨；帧 0 一根都不写回）
build/mmdm.exe physics_probe --model .dsh/tda/miku.pmx --frames 3 --start 0 --bones 1 --output .dsh/wt/pp_miku.json

# §1.3 没键的骨 = 静置姿态
build/mmdm.exe inspect --model .dsh/tda/miku.pmx --format json > .dsh/wt/inspect_miku.json
build/mmdm.exe dump_bones --model .dsh/tda/miku.pmx --motion assets/fixtures/ik-toggle-on.vmd \
  --start 0 --end 2 --output .dsh/wt/dump_nokey.jsonl

# §4 起始帧输出逐字节等于 FK（不带 profile vs --profile stable，帧 0 零差异）
build/mmdm.exe dump_bones --model .dsh/tda/miku.pmx --motion assets/fixtures/ik-toggle-on.vmd \
  --start 0 --end 3 --profile stable --output .dsh/wt/dump_phys.jsonl

# §4.3 基线普查
ls build/test-results/ | sed 's/.*\.//' | sort | uniq -c        # 27 txt，无字节基线
grep -rnoE '\b[0-9a-f]{64}\b' tests/*.py assets/ --include=*.py --include=*.json --include=*.md
\`\`\`
