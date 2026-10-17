# T11 [B] 隐式地面 body（把 spec「登记不做」第 6 条翻过来做）

**类：** B（会改字节）　**状态：** 开工
**B 类三件套：** ① 重新 `--record` 一次基线并**逐条列出哪些产物动了、为什么**；② 重锚受影响的仓库内 recorded bytes（逐条写理由）；③ 回答"是否改变已有产物语义"——**说法由本轮收尾的 T08 第 3 部分统一写**（不要自己改 `docs/`：三个人同时改同一份 ADR 会打架），你把答案写在回报与 `.scratch/physics-structure/evidence/ground-body.md` 里。

**依赖：** 无（但 `src/physics/bullet_physics_stepper.cpp` 的 `build_world` 也是 T07 的地盘 ⇒ 本票排在那之后）

## 症状与证据

- 参考实现（vendored，只读）：`.dsh/vendor/saba/src/Saba/Model/MMD/MMDPhysics.cpp:84-98` —— 每个世界建一个**静态平面**地面：
  `btStaticPlaneShape(btVector3(0, 1, 0), 0.0)`（法线 +Y、偏移 0 ⇒ y=0 平面），恒等变换、`mass = 0`、`localInertia = 0`，`addRigidBody` 加进世界；并把它推进 `MMDFilterCallback::m_nonFilterProxy`（`:96-99`）⇒ **它不被碰撞过滤器排除**，和所有刚体都碰。
- 我们没有：`grep -rn "StaticPlaneShape\|ground" src/physics` 无命中。刚体一旦离开关节盒就**一直往下掉**——"崩坏"看到的正是这种东西（`CONTEXT.md` 的崩坏词条）。
- `spec.md` 的"登记不做"第 6 条当初的理由是"不复制他人实现的选择"。**用户已裁决改为做**：真 MMD 里有它，落地体掉不下去，这是行为保真度的一部分。

## 要做的事

1. 在每个物理世界里建**一个**隐式地面：平面 y=0、法线 +Y、静态（mass 0）、恒等变换。摩擦/恢复系数按参考实现的构造默认值来（`btRigidBodyConstructionInfo` 默认 friction 0.5 / restitution 0），**在代码注释里写清你选了什么、出处是哪一行**。
2. **碰撞过滤**：我们的刚体走 PMX 的 group/mask（`build_world` 里的过滤器），地面必须**不被任何掩码排除**（参考实现把它放进 `m_nonFilterProxy`），否则"地面在半空中接不住"会变成一条看不见的洞。
3. **一个世界一个地面**：先查清我们的世界里是"每实例一批刚体共用一个 world"还是"每实例一个 world"（`build_world`），按实际结构放，别放成"每个实例一个地面"或"每次重建叠一层"。
4. **它在报告里要有点名**：地面是**隐式的**（不在任何 PMX 里），所以它必须能被看见——至少在审计正文/报告里点名"world 里有一个隐式地面 body（y=0）"。别做成一个看不见的演员（ADR-0019 的精神）。
5. 判据（放进 `tests/test_77_physics_invariants.py`，或本票自己的模块，二选一并在回报里说明）：
   - **会停**：一个会掉到 y<0 的刚体（用已有样机/合成场景，或 `--corrupt_rest` 那类已有缝把它推到盒外）在足够长的帧数后**停在 y≈0 附近**，不再往下；
   - **不许穿透**：长跑里任何模式 1/2 的刚体 `y >= -ε`（ε 写清量级与理由）；
   - **点名的正控**：报告/审计正文里真的出现那条"隐式地面"的说法；
   - **红臂**：把地面那段代码去掉（或把它加进过滤器）⇒ 前面的判据必须红（原始输出）。
6. **如实测量它动了什么**：加一个 body 会改 broadphase 顺序，**可能连没有接触的刚体也变**（Bullet 的求解顺序）。所以：
   - 先 `--check` 现有基线，**逐条**列出动了的产物（17 条里哪几条、变了多少）；
   - 再 `--record` 到 `.dsh/tmp/bytewall-t11.txt`（**别改 `bytewall/baseline-post-fix.txt`**，那是判官的收尾动作）；
   - 如果"不该动的也动了"，那正是要如实写出来的事（并给出你的判断：是 broadphase 顺序，还是地面真的碰到了）。

## 验收

1. 墙：改动前后各一次，贴 `[CHECK]`/`[RECORD]` 与**逐条**产物 diff。
2. 受影响的仓库内 recorded bytes：逐条重锚并写理由（例如某个 fixture 的 dump/bake 基线、`tests/test_05_*`、`test_09_oracle`、`test_11`、`test_13_oracle_samples` 里记的矩阵/样本哈希）；**每条都要说清"为什么它该变"**。
3. 定向模块 + 一次快档（pin 解释器或 mise 的都行——pin 放宽那票并了以后两者等价）0 fail。
4. `git status --porcelain` 干净；**不碰 `docs/`**；回报里写清"是否改变已有产物语义"以及你打算让 ADR 怎么写。

## 边界

归本票：`src/physics/bullet_physics_stepper.cpp`、`src/core/physics_report.h`（若要点名）、`src/physics/physics_probe_operator.cpp`（若审计正文要报它）、`tests/test_77_physics_invariants.py`（或本票新建的模块）、`.scratch/physics-structure/evidence/ground-body.md`。
**不碰**：`assets/**`、`src/fixtures/**`（要新样机也先回报，别自己加）、`docs/**`、`.scratch/physics-structure/bytewall/baseline-post-fix.txt`。

## Comments

- **已交付并并进 master**：`537375a`（生产：世界多一个隐式地面）、`1898ce5`（判据 4 条 + 11 条既存判据重锚）、`9f70e05`（证据 `.scratch/physics-structure/evidence/ground-body.md`）→ merge `bed45e2`。
- **地面**：每个世界一个 `btStaticPlaneShape(btVector3(0,1,0), 0.0)`（y=0 平面、mass 0、恒等变换，出处 saba `MMDPhysics.cpp:84-94`），friction/restitution 走构造默认（0.5 / 0）；借 GroundFilterCallback 豁免 ⇒ **没有任何掩码能排除它**（collision-demo 的 0x0002 球证明；去掉豁免实测 p1.y = -6181.411620）。
- **被点名**：`PhysicsRunReport::ImplicitGroundReport` + 审计正文一行 + `--output` 顶层 `implicit_ground`；它**不**进 `rigid_bodies`。判官亲手跑 on/off 两次看过：present:true（group/mask 2/-3、filter_exempt true）↔ present:false（全 0）。
- **B 类三件套**：控制组 17/0 → 改动后 **17 条里 14 条不同**；判官用旧基线与执行者记的 `.dsh/tmp/bytewall-t11.txt` 逐条 diff 过，差异集与声明一致（不变的 3 条 = 物理关的两条 dump + selftest）；`.scratch/physics-structure/evidence/bytewall-b-round.md` 记了全过程。**最终基线已在收尾重记为 18 条产物，`--check` 0 条不同。**
- **"加 body 会改 broadphase 顺序"的预测实测不成立**：chain-clean / pendulum-static 的刚体逐帧轨迹逐位不变（probe JSON 只因多了 `implicit_ground` 字段而变）。
- 判官对三处请示的裁决：**接受** env 反证开关（仓库里有 `MMDM_EDIT_BYPASS` 一族先例，它自己打 WARN 写明无生产入口）；**接受** test_72/test_73 的重锚（核过用例里的实测值与离崩坏那一跑的 10 倍/7.6 倍分开度）；**接受**证据文件。
- `.scratch/physics-structure/evidence/ground-body.md` 是执行者按票面边界写的（与"不要改 .scratch/**"的作业规则冲突，判官认可票面优先）。

