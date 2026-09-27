# 测试样机（自动生成，勿手改）

由 mmdm generate_fixtures --output-dir assets/fixtures 生成：幂等、确定性
（同一输入 → 逐位相同的字节）。每个 PMX 的用途也写在它的 comment 字段里；
VMD 没有注释字段，所以用途只在这里和 manifest.json 里。

样机都是自造的极小模型（顶点几十、骨骼 ≤ 12、刚体 ≤ 6），不含任何第三方 EULA 资产，
因此可以进仓库（ADR-0005 的「模型资产不进仓库」说的是作者 EULA 的第三方资产）。

| 文件 | 类型 | 用途 | 服务票 | 计数 | 关键帧（bone/morph/camera/ik） | 备注 |
|---|---|---|---|---|---|---|
| assets/fixtures/single-body-drop.pmx | pmx | 单刚体下落：静态地面 + 1 动态刚体 + 物理骨骼，检验重力/落地/阻尼与固定步长推进 | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 0, "frames": 1, "rigid_bodies": 2, "joints": 0, "soft_bodies": 0} | {} |  |
| assets/fixtures/single-body-drop.vmd | vmd | 单刚体下落：静态地面 + 1 动态刚体 + 物理骨骼，检验重力/落地/阻尼与固定步长推进 | 05,06 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 30], "morph": [], "camera": [0, 15, 30], "ik": [0, 30]} |  |
| assets/fixtures/single-joint-pendulum.pmx | pmx | 单关节摆动：2 动态刚体 + 1 个 P2P 关节，检验关节约束与摆动周期 | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 4, "morphs": 0, "frames": 1, "rigid_bodies": 2, "joints": 1, "soft_bodies": 0} | {} |  |
| assets/fixtures/single-joint-pendulum.vmd | vmd | 单关节摆动：2 动态刚体 + 1 个 P2P 关节，检验关节约束与摆动周期 | 05,06 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 40], "morph": [], "camera": [0, 20, 40], "ik": [0, 40]} |  |
| assets/fixtures/chain-hang.pmx | pmx | 链式下垂：1 静态锚 + 5 刚体用关节串起来（Hinge + 4 个 6DOF 弹簧），检验多关节链的稳定性 | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 7, "morphs": 0, "frames": 1, "rigid_bodies": 6, "joints": 5, "soft_bodies": 0} | {} |  |
| assets/fixtures/chain-hang.vmd | vmd | 链式下垂：1 静态锚 + 5 刚体用关节串起来（Hinge + 4 个 6DOF 弹簧），检验多关节链的稳定性 | 05,06 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 60], "morph": [], "camera": [0, 30, 60], "ik": [0, 60]} |  |
| assets/fixtures/single-leg-ik.pmx | pmx | 单条腿 IK：髋/膝/足链 + IK 目标骨（左足ＩＫ）+ 膝的角度限制，IK 必须真的能收敛 | 04,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 6, "morphs": 0, "frames": 1, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} |  |
| assets/fixtures/single-leg-ik.vmd | vmd | 单条腿 IK：髋/膝/足链 + IK 目标骨（左足ＩＫ）+ 膝的角度限制，IK 必须真的能收敛 | 04,06 | {"bone_keys": 2, "morph_keys": 0, "camera_keys": 3, "ik_keys": 3} | {"bone": [0, 30], "morph": [], "camera": [0, 15, 30], "ik": [0, 15, 30]} |  |
| assets/fixtures/append-chain.pmx | pmx | 付与/付与親链：4 根骨骼、旋转付与 + 位置付与、付与率不为 1（0.6 / 0.35），检验传播语义 | 04,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 5, "morphs": 0, "frames": 1, "rigid_bodies": 0, "joints": 0, "soft_bodies": 0} | {} | 骨骼原名 "abcd日本語ですテスト" 是 20 字节 CP932，超过 VMD 骨名字段的 15 字节上限：VMD 里只可能出现它的前 14 字节（字符边界截断，放不下的双字节字符整个丢掉），因此这根骨**无法被任何 VMD 引用**（VMD 表达能力的真实限制，不是缺陷）。付与链的动作由原名 "親" 承载。 |
| assets/fixtures/append-chain.vmd | vmd | 付与/付与親链：4 根骨骼、旋转付与 + 位置付与、付与率不为 1（0.6 / 0.35），检验传播语义 | 04,06 | {"bone_keys": 3, "morph_keys": 0, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 20, 10], "morph": [], "camera": [0, 10, 20], "ik": [0, 20]} | 骨骼原名 "abcd日本語ですテスト" 是 20 字节 CP932，超过 VMD 骨名字段的 15 字节上限：VMD 里只可能出现它的前 14 字节（字符边界截断，放不下的双字节字符整个丢掉），因此这根骨**无法被任何 VMD 引用**（VMD 表达能力的真实限制，不是缺陷）。付与链的动作由原名 "親" 承载。 |
| assets/fixtures/collision-pair.pmx | pmx | 多模型碰撞对：两份 PMX + 一份动作；两个实例的刚体要在同一个物理世界里撞上 | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 1, "frames": 2, "rigid_bodies": 2, "joints": 2, "soft_bodies": 0} | {} |  |
| assets/fixtures/collision-pair.b.pmx | pmx | 多模型碰撞对：两份 PMX + 一份动作；两个实例的刚体要在同一个物理世界里撞上 | 05,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 1, "frames": 2, "rigid_bodies": 2, "joints": 1, "soft_bodies": 0} | {} |  |
| assets/fixtures/collision-pair.vmd | vmd | 多模型碰撞对：两份 PMX + 一份动作；两个实例的刚体要在同一个物理世界里撞上 | 05,06 | {"bone_keys": 2, "morph_keys": 1, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 30], "morph": [15], "camera": [0, 15, 30], "ik": [0, 30]} |  |
| assets/fixtures/pmx21-soft-body.pmx | pmx | 合法的 PMX 2.1：软体段 + Flip/Impulse 形态 + 2 个追加 UV；票 03 读到软体必须发明确警告 | 03,06 | {"vertices": 24, "indices": 72, "materials": 1, "bones": 3, "morphs": 2, "frames": 2, "rigid_bodies": 1, "joints": 0, "soft_bodies": 1} | {} |  |
| assets/fixtures/pmx21-soft-body.vmd | vmd | 合法的 PMX 2.1：软体段 + Flip/Impulse 形态 + 2 个追加 UV；票 03 读到软体必须发明确警告 | 03,06 | {"bone_keys": 2, "morph_keys": 1, "camera_keys": 3, "ik_keys": 2} | {"bone": [0, 30], "morph": [10], "camera": [0, 15, 30], "ik": [0, 30]} |  |

## 畸变样本（触发解析失败与警告路径）

| 文件 | 用途 | 校验器期望 | 实测 |
|---|---|---|---|
| assets/fixtures/malformed/truncated-bone.pmx | 截断的 PMX：在骨骼段中间断掉，解析器必须报出「需要 N 字节但只剩 M」 | parse-error | at byte 1577 (bones[0].name_en): needs 8 bytes but only 0 of 1577 remain (truncated?) |
| assets/fixtures/malformed/bad-bone-ref.pmx | 骨骼索引越界的 PMX：刚体指向不存在的骨骼，结构合法但语义非法 | semantic-problem | rigid_bodies[0].bone_index 200 is out of range (bone count 2) |
| assets/fixtures/malformed/width-mismatch.pmx | 头部声明与字段宽度不一致的 PMX：material_index_size 改成 4，而软体段的材质索引只有 1 字节 | parse-error | at byte 2940 (soft_bodies[0].pin_vertex): needs 2 bytes but only 1 of 2941 remain (truncated?) |
| assets/fixtures/malformed/old-soft-body-width-bug.pmx | 票 02 修复前的缺陷形状：头部声明 material_index 1 字节、实际写了 4 字节（回归锁） | parse-error | at byte 2923 (soft_bodies[0].anchor_count): unreasonable |
| assets/fixtures/malformed/bad-vmd-counts.vmd | 帧数与实际字节不符的 VMD：骨骼键数写成 10，实际只有 4 键的数据 | parse-error | at byte 517 (bone_keys[4].position): needs 4 bytes but only 1 of 518 remain (truncated?) |
