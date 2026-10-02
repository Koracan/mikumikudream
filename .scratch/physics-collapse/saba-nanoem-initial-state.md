# 起始帧的物理初态：saba 与 nanoem 的源码勘查

勘查范围与元信息（**只读**，未改任何源码 / 测试 / assets / docs / 其它 .scratch 文件）：

| 对象 | 位置 | revision |
|---|---|---|
| saba（另一份独立 MMD 求值 + 物理实现，MIT） | <repo>/.dsh/vendor/saba（<repo> = D:/Koracan/source/cpp/mikumikudream，主检出下的共享暂存区；**不是** worktree 内） | 29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332（.dsh/vendor/saba/REVISION.txt:4） |
| nanoem 完整 clone（MIT 的 nanoem/ + MPL 的 emapp/ 等） | <repo>/.dsh/vendor/nanoem | 30acffaa29f5d2eb9e997d69418f2e4b97b5894f（third_party/nanoem/README.md:11） |
| 本仓 vendored 的 nanoem（只取上游 nanoem/ 子目录） | .dsh/wt/adr-initial-state/third_party/nanoem | 同上 |
| 本仓对 saba 的采集脚手架 | <repo>/.dsh/vendor/saba-harness | 见其 README.md |

**许可**：nanoem/（含 ext/physics.h、ext/physics_bullet.cc）是 MIT；emapp/、sapp/、win32/、macos/、glfw/ 是 MPL-2.0（.dsh/vendor/nanoem/LICENSE.md:3-4，文件头见 emapp/src/PhysicsEngine.cc:4 与 nanoem/ext/physics_bullet.cc:4）。本报告对 emapp（MPL）只**摘引少量行**作证据并注明出处，未把任何代码复制进 third_party/ 或 src/，也未把它接进构建。

**三档标注**：下文的 **[直读]** = 源码原文直接读到；**[推断]** = 由源码结构推出（给出推导链）；**[无法裁决]** = 本仓材料不足。

---

## 0. 核心问题的一句话回答

**两个可读实现给的答案不一致，而且两者都没有完整实现本仓 ADR-0009 那条「起始帧的动画姿态 + 零速度 + 起始帧内不推进物理」：**

* **saba**：世界**有史以来的第一次** stepSimulation 发生在 PMXModel::ResetPhysics() 里，而该函数在步进**之前**把**每一个**刚体的变换重新指派为「节点全局 × offsetMat」。这两个调用点（模型 Create 末尾、InitializeAnimation 末尾）在调用它时骨骼**刚被放回建模姿态**，而 offsetMat 本身也是在建模姿态下算出来的 ⇒ 第一次步进时**全部**刚体（mode 0/1/2）都在**资产建模姿态**（= 刚体自己在 PMX 里写下的世界变换）上、零速度。**[推断，链条见 §1.4]**
* **nanoem**：库层刚体初值 = 资产里刚体自己的 origin/orientation（[直读]），但**渲染 / AVI 导出路径**在起始帧上执行 CapturingPassState::save → Project::restart(起始帧)，其中 initializeAllRigidBodiesTransformFeedback() 把**所有**刚体设成「刚体初始变换 × 该帧骨骼形变」并清零速度（[直读]），**紧接着推进恰好一步** stepSimulation(1/fps)（[直读]）。⇒ 第一次步进时全部刚体在**起始帧的动画姿态**上、零速度；但**起始帧内推进了物理**。**[直读]**
* 因此 **ADR-0009 第 5 行「渲染态…总是从起始帧的动画姿态与零速度开始」**：nanoem 导出路径支持「起始帧姿态」与「零速度」这两个分句；**saba 在「姿态」这半边是反例**；而「起始帧内不推进物理」这半句**在 nanoem 的导出路径上是反例**（它明确推进一步）。**本仓无法裁决真 MikuMikuDance 自身**（见 §4）。

---

## 1. saba 逐条

### 1.1 物理世界与刚体在哪里创建、初值变换取自资产里的哪个字段

**[直读]** 世界由 MMDPhysics::Create() 建（MMDPhysics.cpp:67-102）：btDbvtBroadphase + btSequentialImpulseConstraintSolver + btDiscreteDynamicsWorld，重力 (0, -9.8*10, 0)（:82），加一块静态地面（:84-94）。**创建时不设初始状态、不步进。**

刚体在 MMDRigidBody::Create(PMXRigidbody...)（MMDPhysics.cpp:505-621）里建，由 PMXModel::Create 逐个调用（PMXModel.cpp:856-870），随后建关节（:872-892）。**初值变换取自资产的两处字段：**

* 刚体自己的世界变换（PMX 刚体的 translate/rotate，绝对坐标）：
  MMDPhysics.cpp:550  glm::mat4 translateMat = glm::translate(glm::mat4(1), pmxRigidBody.m_translate);
  MMDPhysics.cpp:552  glm::mat4 rbMat = InvZ(translateMat * rotMat);
* 骨 → 刚体的偏移，**在"当时的骨骼全局变换"下算出来**（PMXModel.cpp:899 之前，骨骼全局 = 建模姿态，见 §1.4）：
  MMDPhysics.cpp:557  m_offsetMat = glm::inverse(node->GetGlobalTransform()) * rbMat;
* 运动状态按 PMX operation 分派（saba 自己的枚举 RigidBodyType{Kinematic,Dynamic,Aligned}，MMDPhysics.h:65-70）：
  MMDPhysics.cpp:568  if (pmxRigidBody.m_op == PMXRigidbody::Operation::Static)         -> KinematicMotionState
  MMDPhysics.cpp:577  else if (... Operation::Dynamic)                                  -> DynamicMotionState
  MMDPhysics.cpp:583  else if (... Operation::DynamicAndBoneMerge)                       -> DynamicAndBoneMergeMotionState
  （= 任务里的 mode 0 / mode 2 对应 Kinematic / DynamicAndBoneMerge；mode 1 = Dynamic。）
* 静态（mode 0）刚体额外加 kinematic 标志与"永不睡眠"，且 mass 保持 0：
  MMDPhysics.cpp:608  m_rigidBody->setActivationState(DISABLE_DEACTIVATION);
  MMDPhysics.cpp:611  m_rigidBody->setCollisionFlags(... | btCollisionObject::CF_KINEMATIC_OBJECT);
* 刚体的 m_worldTransform 初值由 btRigidBody 构造函数从运动状态里读一次：
  third_party/bullet-2.76/src/BulletDynamics/Dynamics/btRigidBody.cpp:67-73
      if (m_optionalMotionState) { m_optionalMotionState->getWorldTransform(m_worldTransform); }
  ⇒ mode 1/2 初值 = Dynamic(MotionState)::Reset() 的结果；mode 0 初值 = KinematicMotionState::getWorldTransform() 的**当时**结果。

**[推断]** 因为 m_offsetMat = inverse(node全局) * rbMat，所以"节点全局 × offsetMat"恒等于 **rbMat**（刚体自己在资产里写下的世界变换），**只要节点全局没变**。这正是"资产的建模姿态"。

### 1.2 有没有「复位 / 初始化」入口，它对每个刚体做什么

**[直读]** 有，PMXModel::ResetPhysics()（PMXModel.cpp:202-243）：

  PMXModel.cpp:213-217   for (rb) { rb->SetActivation(false); rb->ResetTransform(); }
  PMXModel.cpp:219       physics->Update(1.0f / 60.0f);          // <- 世界第一次/每次复位的 stepSimulation
  PMXModel.cpp:221-224   for (rb) rb->ReflectGlobalTransform();
  PMXModel.cpp:226-229   for (rb) rb->CalcLocalTransform();
  PMXModel.cpp:231-237   根节点 UpdateGlobalTransform()
  PMXModel.cpp:239-242   for (rb) rb->Reset(physics);

各步的**逐刚体效果**：

* SetActivation(false)（MMDPhysics.cpp:643-662）：对 mode 1/2 → 加 CF_KINEMATIC_OBJECT 且把运动状态换成 m_kinematicMotionState；对 mode 0 → 只把运动状态再指回 kinematic 那个（本来也是它）。注意 btRigidBody::setMotionState **会顺手把运动状态的 getWorldTransform 读进 m_worldTransform**（btRigidBody.h:466-471）⇒ mode 0 的刚体在这一步就被摆到"当前骨骼姿态"，mode 1/2 的刚体被摆到自己的 kinematic 运动状态（也是"当前骨骼姿态 × offset"）。
* ResetTransform()（MMDPhysics.cpp:664-670）→ 只重置 **active** 运动状态（mode 0 没有 active 状态，等于空操作）：
  MMDPhysics.cpp:246-250  void DynamicMotionState::Reset() { glm::mat4 global = InvZ(m_node->GetGlobalTransform() * m_offset); m_transform.setFromOpenGLMatrix(&global[0][0]); }
  MMDPhysics.cpp:295-299  void DynamicAndBoneMergeMotionState::Reset()  // 同上，逐字相同
* physics->Update(1/60) → btDiscreteDynamicsWorld::stepSimulation(1/60, 10, 1/120)（MMDPhysics.cpp:142-148，saba 的 m_fps 默认 120 ⇒ 2 个子步）。
* rb->Reset(physics)（MMDPhysics.cpp:672-683）：清 broadphase pair、**线/角速度清零**、clearForces()。

**调用点只有两处**（grep ResetPhysics 全树）：PMXModel.cpp:899（**Create 的末尾**，紧跟刚体/关节创建之后）与 PMXModel.cpp:103（**InitializeAnimation 的末尾**，紧跟"把动画清零、把骨骼放回建模姿态"之后）。全树无其它调用者。

### 1.3 每帧更新的精确顺序（调用链）

**[直读]** 帧入口与顺序（MMDModel.cpp:156-170）：

  MMDModel::UpdateAllAnimation(vmdAnim, vmdFrame, physicsElapsed)
    vmdAnim->Evaluate(vmdFrame);            // 1. 求值骨骼（写 node 的 anim TRS）
    UpdateMorphAnimation();
    UpdateNodeAnimation(false);             // 2. 第一遍：非物理骨（含 IK）算 local/global
    UpdatePhysicsAnimation(physicsElapsed); // 3. 物理
    UpdateNodeAnimation(true);              // 5. 第二遍：deform-after-physics 骨

第 3 步内部（PMXModel.cpp:245-280）：

  PMXModel.cpp:256-259  for (rb) rb->SetActivation(true);   // mode 1/2: 去掉 kinematic 标志 + 换回 active 运动状态
  PMXModel.cpp:261      physics->Update(elapsed);            // -> btDiscreteDynamicsWorld::stepSimulation(...)
  PMXModel.cpp:263-266  for (rb) rb->ReflectGlobalTransform();  // 写回 node.global
  PMXModel.cpp:268-271  for (rb) rb->CalcLocalTransform();
  PMXModel.cpp:273-279  根节点 UpdateGlobalTransform();

**「把跟随骨（mode 0）的刚体按骨摆位」这一步不在 saba 自己的帧代码里** —— 它委托给 Bullet：

  third_party/bullet-2.76/.../btDiscreteDynamicsWorld.cpp:273   saveKinematicState(fixedTimeStep*clampedSimulationSteps);
  third_party/bullet-2.76/.../btDiscreteDynamicsWorld.cpp:94-111
      for (i in m_collisionObjects) { if (body && body->getActivationState() != ISLAND_SLEEPING)
          if (body->isKinematicObject()) body->saveKinematicState(timeStep); }
  third_party/bullet-2.76/.../btRigidBody.cpp:113-117
      if (getMotionState()) getMotionState()->getWorldTransform(m_worldTransform);

而 saba 的 KinematicMotionState::getWorldTransform 是**读骨**的（MMDPhysics.cpp:334-347）：

  MMDPhysics.cpp:339-345  m = m_node->GetGlobalTransform() * m_offset;   m = InvZ(m);   worldTransform.setFromOpenGLMatrix(&m[0][0]);

**[推断]** 这条链对 mode 0 生效的关键前提是"该刚体的 activation state ≠ ISLAND_SLEEPING"。saba 在 AddRigidBody **之前**就设了 DISABLE_DEACTIVATION（MMDPhysics.cpp:608，PMXModel.cpp:869 才 add），而 Bullet 的 addRigidBody 对 static 对象会 setActivationState(ISLAND_SLEEPING)（btDiscreteDynamicsWorld.cpp:418-425），但 setActivationState 在 DISABLE_DEACTIVATION 下是**空操作**（btCollisionObject.cpp:48-52）⇒ mode 0 的刚体每步都从运动状态刷新一次，**始终跟着骨骼**。（mode 0 同时带 CF_STATIC_OBJECT|CF_KINEMATIC_OBJECT，btCollisionObject.h:168-180。）

写回方向（第 3 步的 ReflectGlobalTransform，MMDPhysics.cpp:685-695 分派）：

* mode 1 → DynamicMotionState::ReflectGlobalTransform（:252-263）：m_node->SetGlobalTransform(InvZ(world)*m_invOffset)（整姿态来自物理）；
* mode 2 → DynamicAndBoneMergeMotionState::ReflectGlobalTransform（:301-314）：同上，但 btGlobal[3] = global[3]（平移取骨骼当前值）；
* mode 0 → KinematicMotionState::ReflectGlobalTransform 是空函数（:357-359）。

**「把 mode 1/2 的结果写回骨」也在同一步里**：Bullet 的 synchronizeMotionStates 把结果先写进**运动状态**（btDiscreteDynamicsWorld.cpp:182-199，只对非 static/kinematic 体），再由 saba 的 Reflect 把它换算成 node.global。

### 1.4 第一次 stepSimulation 之前，三类刚体各自的变换（核心）

**结论 [推断，链条完整]：第一次步进时全部三类刚体都在「资产建模姿态」上、零速度。**

推导链（每一环都是 [直读] 的源码行）：

1. 世界的第一条 stepSimulation 只能来自 ResetPhysics（MMDPhysics.cpp:146 的唯一调用者链是 PMXModel.cpp:219；全树 stepSimulation 只出现一次，见 grep）。
2. ResetPhysics 的两个调用点都在"骨骼 = 建模姿态"的时刻：
   * Create 末尾（PMXModel.cpp:899）：节点全局在建节点时被写成 glm::translate(1, bone.m_position * (1,1,-1))（PMXModel.cpp:633-637），即 PMX 骨定义的世界位置；SaveInitialTRS()（:660）。
   * InitializeAnimation 末尾（PMXModel.cpp:103）：函数开头 node->SetAnimationTranslate(0) / SetAnimationRotate(identity)（:47-51）→ BeginAnimation() → BeginUpdateTransform() 里的 LoadInitialTRS()（MMDNode.cpp:66-71、MMDNode.h:81-88），节点局部 = translate(anim+init) / rotate(anim*init)（MMDNode.h:54-55、PMXModel.cpp:1398-1421）⇒ 建模姿态。
3. 在该时刻，**三类刚体**的变换分别是：
   * mode 0：SetActivation(false)（PMXModel.cpp:215）已经把 KinematicMotionState::getWorldTransform 的结果读进 m_worldTransform（btRigidBody.h:466-471）＝ InvZ(node全局 × offsetMat)。
   * mode 1/2：ResetTransform()（:216）调用 Reset()，把 active 运动状态设成 InvZ(node全局 × offsetMat)（MMDPhysics.cpp:246-250 / 295-299）。它们的 m_worldTransform 由随后的步进刷新：SetActivation(false) 已把运动状态换成 kinematic 那个（:654-655），于是 saveKinematicState（btRigidBody.cpp:113-117）把 node全局 × offsetMat 读进 m_worldTransform。
   * 三者都等于 node全局 × inverse(node全局@创建时) × rbMat；在"骨骼仍处于建模姿态"这一前提下等于 **rbMat**（刚体自己在 PMX 里写下的世界变换）。
4. 零速度：新造刚体线/角速度本来就是 0（btRigidBody.cpp:46-47）；复位末尾 rb->Reset(physics) 再清零一次（MMDPhysics.cpp:680-682）；复位步内刚体都是 kinematic，被 solver/积分跳过（btDiscreteDynamicsWorld.cpp:882、:837、:186）。
5. 之后的**第一个动画帧**呢？—— UpdatePhysicsAnimation 只做 SetActivation(true)（去标志 + 换回 active 运动状态），**不会**把 mode 1/2 的变换重新钉到骨上（DynamicMotionState::getWorldTransform 返回它自己存的 m_transform，MMDPhysics.cpp:236-239；setMotionState 只是把这个值再抄回 m_worldTransform，btRigidBody.h:466-471）⇒ 帧 0 的那一步里，**mode 0 = 帧 0 动画姿态**（saveKinematicState 刷新），**mode 1/2 = 建模姿态**。

**[无法裁决]** saba 这条链**没有被运行过**（§1.7）：以上是源码直读 + 推断，没有 saba 真物理的实测数字。

### 1.5 mode 2 怎么实现的 / DynamicAndBoneMergeMotionState 干什么

**[直读]** DynamicAndBoneMergeMotionState（MMDPhysics.cpp:273-323）与 DynamicMotionState 的差别**只在 ReflectGlobalTransform 一处**：

  MMDPhysics.cpp:301-314
      glm::mat4 btGlobal = InvZ(world) * m_invOffset;   // 由物理位姿反推骨骼位姿
      glm::mat4 global = m_node->GetGlobalTransform();
      btGlobal[3] = global[3];                          // 平移列换成骨骼当前（动画）平移
      if (m_override) { m_node->SetGlobalTransform(btGlobal); m_node->UpdateChildTransform(); }

即：**物理只提供旋转，平移沿用骨骼自己的（动画）平移**，写回对象是**骨骼**。它**不会**用骨骼去更新刚体的位姿（刚体只在 ResetPhysics / saveKinematicState（mode 0）时被摆位）。本仓 src/physics/bullet_physics_stepper.cpp 注释里那句「DynamicAndBoneMergeMotionState 就是 btGlobal[3] = global[3]」**与上游原文逐字相符**（MMDPhysics.cpp:307）—— 这是本条的核对结果。

### 1.6 有没有「把不可行初态投影 / 沉降到可行域」的动作

**没有 [直读 + 推断]**：

* 复位步里**所有**刚体都被标成 kinematic（mode 1/2 由 SetActivation(false) 临时加标志），而 Bullet 会跳过它们：predictUnconstraintMotion 只处理非 static/kinematic（btDiscreteDynamicsWorld.cpp:879-890）、integrateTransforms 同（:832-869）、synchronizeSingleMotionState 也跳过（:182-199）⇒ 这一步**只会"传送"**（mode 0 由 saveKinematicState 读骨、mode 1/2 由 saveKinematicState 读自己的 kinematic 运动状态），**求解器动不了它们**。
* 复位末尾只有清零速度（MMDPhysics.cpp:680-682），没有迭代沉降、没有退火、没有 QP/projection、没有"最近可行点"之类的动作；grep ResetPhysics/Reset( 全树没有别的入口。
* **约束参考系本身就是在建模姿态下建的**（[直读] MMDPhysics.cpp:750-753：invA = A.getWorldTransform().inverse() * jointTransform，而建关节时 A/B 的 world transform 还是构造时那个 = rbMat）。
  **[推断]** 所以"建模姿态"是这条 6DOF 约束的**参考位形**：资产作者的限制盒是围着它写的。这就是任务假设 (a) 说的"构造上可行"的机制来源——**不是**因为有投影，而是因为初值**就是**参考位形。

### 1.7 本仓对 saba 的用法：物理是 stub —— **不能**拿 saba 当物理 oracle

**[直读]** saba_dump.exe 用 .dsh/vendor/saba-harness/saba_physics_stub.cpp **顶替** MMDPhysics.cpp：

  <saba-harness>/CMakeLists.txt:73-75   # 运行用可执行：MMDPhysics.cpp 从列表里去掉，由 saba_physics_stub.cpp 顶替
                                        list(REMOVE_ITEM SABA_RUNTIME_SOURCES Saba/Model/MMD/MMDPhysics.cpp)
  <saba-harness>/saba_physics_stub.cpp:11-13   Create() 返回 true、Update/Reset/Reflect/Add/Remove 全 no-op、GetDynamicsWorld() 返回 nullptr
  <saba-harness>/README.md:191-192      「未证：saba 侧**真物理**路径没跑过（本 harness 刻意不接 Bullet）；MMDPhysics.cpp 只做**编译**校验（0 error），没有链接进任何可执行文件。」

⇒ 本仓所有"saba 对照"只覆盖 FK/IK 求值；**saba 的物理行为在本仓没有任何实测**。§1 的全部结论都是**源码直读**（MMDPhysics.cpp 确实对着 vendored Bullet 2.76 编过，见 CMakeLists.txt:92-100 的 compile check）。

---

## 2. nanoem 逐条

### 2.0 它到底有没有物理（先确认）

**有 [直读]**，而且是一个完整的 Bullet 集成：

* 公共接口 nanoem/ext/physics.h（699 行）：nanoemPhysicsWorldCreate/StepSimulation/Reset（physics.h:49/129/138）、nanoemPhysicsRigidBodyCreate（:252）、nanoemPhysicsMotionStateGetInitialWorldTransform/GetCurrentWorldTransform（:405/416）、nanoemPhysicsJointCreate（:466）等。
* 实现 nanoem/ext/physics_bullet.cc（1882 行），含 btSoftRigidDynamicsWorld（:258）、stepSimulation 调用（:301）、cone-twist / 6DOF / 6DOF-spring / hinge 四种 joint（:590-640）。

**许可分界 [直读]**：nanoem/（含上述两个物理文件）是 **MIT**（nanoem/ext/physics_bullet.cc:4「part of nanoem component ... MIT」）；emapp/（含 PhysicsEngine.cc、model/RigidBody.cc、internal/CapturingPassState.cc）是 **MPL-2.0**（emapp/src/PhysicsEngine.cc:4；LICENSE.md:3-4）。**本仓只 vendored MIT 的 nanoem/ 子目录，emapp 不复制**（third_party/nanoem/README.md:16-28；ADR-0002 的修订）。

**本仓 vendored 的物理文件编译了吗？——没有 [直读]**：

* third_party/nanoem/CMakeLists.txt:31-32：set(NANOEM_MINIMAL ON CACHE BOOL "" FORCE) / set(NANOEM_ENABLE_BULLET OFF CACHE BOOL "" FORCE)；:48 add_subdirectory(.../vendor/nanoem ...)。
* 上游 vendor/nanoem/CMakeLists.txt:5 该 option 默认 ON，但 :58 if(NANOEM_ENABLE_BULLET) 守着 :75 list(APPEND NANOEM_EXTRA_SOURCES .../ext/physics_bullet.cc) ⇒ 我们这条路径上它**不进源文件列表**。
* 即使被列进去，vendor/nanoem/ext/physics_bullet.cc:7 与 :1881 是 #ifdef NANOEM_ENABLE_BULLET ... #endif，没有该宏就是空 TU。
* 它为何在仓库里：vendored 子集是**整份 nanoem/ 目录逐字节复制**（ext/** 全在内，63 个文件），不是为了用它的物理（third_party/nanoem/README.md:16-19；PROVENANCE.txt 里有 physics.h / physics_bullet.cc 的 sha256）。NANOEM_ENABLE_BULLET=OFF 的直接理由是：上游那个分支用 find_path(BULLET_INCLUDE_DIR ... NO_DEFAULT_PATH) 只在自己依赖里找 Bullet，在我们树上必然 NOTFOUND（README.md:42-44；vendor/nanoem/CMakeLists.txt:60）。

⇒ **本仓读侧只拿 nanoem 读字节，物理一个字都没接。** 下面关于 nanoem 物理与帧序的结论，全部来自 .dsh/vendor/nanoem（完整 clone，只读），属于"参考实现的行为证据"，**不是**本仓运行时行为。

### 2.1 世界与刚体创建、初值变换来源

**[直读]** 世界：nanoem_physics_world_t::create()（physics_bullet.cc:250-295）：btSoftRigidDynamicsWorld + 地面 box；m_fixedTimeStep = 1/60、m_maxSubSteps = INT_MAX、m_active = false（:291-293）；重力 (0,-9.8,0) * gravityFactor（:277-281）。

**刚体初值 = 资产里刚体自己的字段（骨无关）[直读]**：

  physics_bullet.cc:459-471
      getMotionStateTransform(const nanoem_model_rigid_body_t *value, btTransform &transform) {
          transform.setBasis(convertMatrixFromEulerAngles(nanoemModelRigidBodyGetOrientation(value)));
          transform.setOrigin(convertVector3FromOrigin(nanoemModelRigidBodyGetOrigin(value)));
          if (bone && nanoemModelRigidBodyIsBoneRelativePosition(value)) { transform = offset * transform; } }
  physics_bullet.cc:475-482
      getMotionStateTransform(value, initialWorldTransform);
      m_motionState = new btDefaultMotionState(initialWorldTransform);       // 普通默认运动状态，不读骨
      btRigidBody::btRigidBodyConstructionInfo info(mass, m_motionState, m_shape, localInertia);

mode 0 的处理与 saba 同构 [直读]：createShape 里对 FROM_BONE_TO_SIMULATION 强制 mass=0（:447-456），create 里给它 CF_KINEMATIC_OBJECT + DISABLE_DEACTIVATION（:493-496），其它模式 ACTIVE_TAG（:498）。

关节的参考系用**运动状态的 start 变换**（不是当前变换）[直读]：

  physics_bullet.cc:569   inverseTransformA = rigid_body_a->m_motionState->m_startWorldTrans.inverse();
  physics_bullet.cc:575   inverseTransformB = rigid_body_b->m_motionState->m_startWorldTrans.inverse();
  physics_bullet.cc:588-589  localFrameInA = inverseTransformA * skinningTransformA * transformA;   // skinning 变换由调用方给

### 2.2 复位 / 初始化入口，对每个刚体做什么（两层）

**(a) 库层 [直读]**：nanoemPhysicsWorldReset（physics_bullet.cc:1140-1145）→ world->reset()（:310-338）：

  :316-332  for each collision object: 软体→把节点重置回顶点原始位置; 刚体→resetRigidBody(body) + cleanProxyFromPairs
  :334-337  broadphase->resetPool; solver->reset(); clearForces(); sparsedsdf.Reset();
  :151-160  resetRigidBody(btRigidBody*): setAngularVelocity(0); setLinearVelocity(0); setInterpolation*Velocity(0); clearForces(); updateInertiaTensor();

⇒ **只清速度/力/接触缓存，不把刚体搬回任何位姿**。

**(b) 应用层 [直读]**（emapp，MPL，仅摘引）：Project::resetPhysicsSimulation()（Project.cc:2767-2779）

  2770  m_physicsEngine->reset();
  2773  model->initializeAllRigidBodiesTransformFeedback();
  2775  model->synchronizeAllRigidBodiesTransformFeedbackFromSimulation(kRigidBodyFollowBonePerform);
  2778  m_physicsEngine->stepSimulation(0);        // delta=0 ⇒ 不推进

initializeAllRigidBodiesTransformFeedback（Model.cc:2682-2693）→ RigidBody::initializeTransformFeedback（model/RigidBody.cc:216-229）：

  221-227  initialTransform        = 运动状态的 initial（= 资产里刚体自己的变换）
           skinningTransformMatrix = bone->skinningTransformMatrix()      // 骨在当前帧的形变
           worldTransform          = initialTransform * skinningTransformMatrix
           setWorldTransform(m_physicsRigidBody, worldTransform);  setWorldTransform(state, worldTransform);  resetStates(body);

⇒ **复位把每个刚体摆到「刚体自身初始变换 × 当前骨骼形变」并清零速度**；注意它对**所有**模式一视同仁（只要求该刚体挂了骨）。另外切换物理模式也会走复位：Project::setPhysicsSimulationMode（Project.cc:5484-5494）= resetPhysicsSimulation() + restart(当前帧)。

### 2.3 每帧更新的精确顺序（调用链）

**[直读]** 播放/擦洗：Project::update（Project.cc:2645-2675）/ internalSeek（:6707-6730）→ Model::synchronizeMotion(..., kSimulationTimingBefore)（Model.cc:1646-1711）：

  1700-1705  resetAllBoneLocalTransform(); synchronizeMorphMotion(); synchronizeBoneMotion(Before);
             solveAllConstraints();  synchronizeAllRigidBodyKinematics();  synchronizeAllRigidBodiesTransformFeedbackToSimulation();
→ internalPerformPhysicsSimulation(delta)（Project.cc:6810-6823）：stepSimulation(delta) 然后 synchronizeAllRigidBodiesTransformFeedbackFromSimulation(kRigidBodyFollowBonePerform)
→ synchronizeMotion(..., After)（第二次遍历 deform-after-physics 的骨）。

**"摆 kinematic" 一侧 [直读]**：RigidBody::synchronizeTransformFeedbackToSimulation（model/RigidBody.cc:165-181）只对 FROM_BONE_TO_SIMULATION 或已被标 kinematic 的刚体生效：

  172-178  state = motionState(body);  initialTransform = getInitialTransform(state);
           skinningTransformMatrix = bone->skinningTransformMatrix();
           worldTransform = initialTransform * skinningTransformMatrix;
           setWorldTransform(state, worldTransform);   resetStates(body);   // 每个刚体复位速度

**"写回骨" 一侧 [直读]**：RigidBody::synchronizeTransformFeedbackFromSimulation（:99-163）只对 mode 1/2 且非 kinematic 的刚体生效：

  114-123  initialTransform = getInitialTransform(state);  worldTransform = getWorldTransform(state);
           if (followType == kRigidBodyFollowBonePerform && type == ..._FROM_BONE_ORIENTATION_AND_SIMULATION_TO_BONE)
               worldTransform = translate(-bone.localTransform[3]) * worldTransform;  setWorldTransform(state, worldTransform);
           skinningTransform = worldTransform * affineInverse(initialTransform);
           bone->updateSkinningTransform(...);  bone->setLocalUserTranslation/Orientation(...);

⇒ **顺序与 saba 同形：求值骨骼 → （mode 0 / kinematic）按骨摆位 → stepSimulation → 写回 mode 1/2 → 第二遍骨**。差别只在于 saba 靠 Bullet 的 saveKinematicState 读 KinematicMotionState，nanoem 由应用显式 setWorldTransform(state,...)（physics_bullet.cc:1245-1256 会同时写 body 与 motion state）。

### 2.4 第一次 stepSimulation 时三类刚体在哪（核心）—— **渲染 / AVI 导出路径**

**[直读]** 导出/渲染入口：BaseApplicationService 造 CapturingPassAsVideoState（BaseApplicationService.cc:3305-3306，图像路径 :3287-3288），而它的基类 CapturingPassState::save 是导出开始时执行的（internal/CapturingPassState.cc:915-939）：

  932-935  project->setPhysicsSimulationMode(... != Disable ? kSimulationModeEnableTracing : kSimulationModeDisable);
  937      project->seek(m_startFrameIndex, true);
  938      project->restart(m_startFrameIndex);       // <- 关键

（m_startFrameIndex 默认 0，:895；导出对话框把"from"写进来，:806。）

Project::restart(frameIndex)（Project.cc:2596-2607）：

  2598  synchronizeAllMotions(frameIndex, 0, kSimulationTimingBefore);   // 1. 起始帧的姿态上到骨
  2601  model->initializeAllRigidBodiesTransformFeedback();              // 2. 所有刚体 := 初始变换 × 骨形变(起始帧)，并清零速度
  2604  internalPerformPhysicsSimulation(physicsSimulationTimeStep());   // 3. 推进"恰好一步"（≈1/60），并把结果写回骨
  2605  synchronizeAllMotions(frameIndex, 0, kSimulationTimingAfter);

（physicsSimulationTimeStep() = 1/preferredMotionFPS × scaleFactor × timeStepFactor，Project.cc:5637-5641；导出时 preferredMotionFPS 被设成 60，CapturingPassState.cc:936。之后每个被捕获的帧走 project->seek(frameIndex, amount, true)，:1493 / :1621，delta 由帧差算出，Project.cc:2630-2631。）

**⇒ 答案：nanoem 的渲染路径里，第一次步进那一刻，所有刚体（mode 0/1/2）都在「起始帧的动画姿态」上（用"刚体自身初始变换 × 该帧骨形变"表达）、线/角速度为零 —— 紧接着就推进了 1/fps 一步。**

对照：库层刚体的"自然"初值（没经过任何 reset，例如物理开着直接播放的场景）是资产里刚体自己的变换（§2.1）；而 Project::resetPhysicsSimulation（不带 restart）用的是同一条"初始变换 × 当前骨形变"公式，但只 stepSimulation(0)，**不推进**。

### 2.5 mode 2 的实现

**[直读]** 枚举即语义（nanoem.h:2281-2283）：

  FROM_BONE_TO_SIMULATION                        ///< Feedback bone to simulation                 (mode 0)
  FROM_SIMULATION_TO_BONE                        ///< Feedback simulation to bone                 (mode 1)
  FROM_BONE_ORIENTATION_AND_SIMULATION_TO_BONE   ///< Feedback simulation to bone (orientation only)  (mode 2)

实现上 mode 2 在**写回骨**时与 mode 1 走同一段代码（RigidBody.cc:105-107 把两者并列），区别是 kRigidBodyFollowBonePerform 时多一步"先按骨的局部平移把刚体世界变换做一次对齐"（RigidBody.cc:116-121：worldTransform = translate(-localTransform[3]) * worldTransform; setWorldTransform(state, ...)），随后 skinningTransform = worldTransform * affineInverse(initialTransform) 给骨——即**旋转取物理、平移取骨**，与 saba 的 btGlobal[3] = global[3] 是同一件事的两种写法。**没有** DynamicAndBoneMergeMotionState 这种"运动状态子类"；nanoem 的刚体一律用 btDefaultMotionState（physics_bullet.cc:480），骨 ↔ 刚体的同步全在应用层显式做。

### 2.6 有没有投影 / 沉降

**[直读]** 没有。库层复位只清速度/力/缓存（physics_bullet.cc:151-160、:310-338）；应用层复位是"摆位 + 清零"（RigidBody.cc:216-229）；没有任何迭代沉降/最近可行点/退火。**同样地**，约束的参考系也是在资产姿态下建的（physics_bullet.cc:569/575 用 m_startWorldTrans），所以"建模姿态"是约束自己的参考位形 [直读+推断]。

---

## 3. saba 与 nanoem 的 per-frame 顺序是否一致

**[直读] 结构一致**：都是「求值骨骼（含 IK）→ 把 mode 0 / kinematic 的刚体按骨摆位 → stepSimulation → 把 mode 1/2 的结果写回骨 → 第二遍（deform-after-physics）」。差别：

| | saba | nanoem |
|---|---|---|
| mode 0 摆位由谁做 | Bullet 的 saveKinematicState 读 KinematicMotionState（MMDPhysics.cpp:334-347 + btDiscreteDynamicsWorld.cpp:94-111） | 应用层显式 setWorldTransform(state, initial×boneSkinning) + resetStates（RigidBody.cc:165-181） |
| mode 0 摆位公式 | node全局 × offsetMat | 刚体初始变换 × 骨形变 |
| mode 1/2 写回 | 整姿态（mode 1）/ 旋转 + 骨平移（mode 2），写 node.global | 同一个 skinning 变换写骨（mode 2 多一步平移对齐） |
| 每帧是否重钉 mode 1/2 | **不重钉**（初值来自复位时刻） | **不重钉**（初值来自复位时刻；只有 mode 0 每帧重钉） |

---

## 4. MMD 本身：本仓能推出什么、不能推出什么

（本节只读**本仓自己的**采集材料；MMD 闭源，无源码可查。）

### 4.1 我们的采集脚本在「复位物理」那一步**实际做了什么**

**[直读] 什么也没做。** 采集器是 MMDBridge 的只读脚本，它 import 的 API 只有骨矩阵 / 顶点缓冲 / 帧号 / 路径（scripts/mmd_oracle_collect.py:25-45、:151-165），全文**没有**任何物理 API 调用（grep physics 命中的 12 处全是配置与注释：:85/:106/:118/:333/:448/:457/:701/:703）。**复位是人的 GUI 动作**，脚本只是把配置里的布尔抄进 provenance：

  scripts/mmd_oracle_collect.py:106-110  physics_reset  ★ 是否做过物理重置（票 01，机器可读）★ 布尔。语义照 ADR-0009 的渲染路径：
                                         菜单「物理演算」先取消勾选再重新勾上（丢掉旧状态）→ 时间轴设到 StartFrame → 点再生让它真的走一遍 → 再开 AVI 导出。
                                         **做过才写 true**；没写/不是布尔一律记 false 并 WARN
  scripts/mmd_oracle_collect.py:454-459  if "physics_reset" not in config: ... return False   （缺省 false + WARN）
  docs/mmd-oracle-refresh.md:194-196      2. ★ 先 reset 物理 → 播到第 0 帧 → 再导 ★：菜单 物理演算 先取消勾选、再重新勾上；把时间轴设成 0，点 ▶ 再生 … 再按 ■ 停止。不要直接拖到中间帧就导

### 4.2 provenance 里那个字段记的是什么

**[直读]** 记的是**人声明**「我按上面那套手工步骤做过复位」的一个布尔；它**不是**采集器观测到的 MMD 状态，也**不是**任何物理量。缺省/非法值一律记 false 并 WARN，永不为 null（collector:447-466、:701-706；assets/oracle/provenance.template.json:3）。switches 同理：配置的**逐字副本**（physics_enabled / morph_weights / ik_tracks），采集器"绝不自己猜"（collector:117-121、:136-137、:707-708）。

### 4.3 能推出什么 / 不能推出什么

**能推出 [直读，读的是我们自己的产物]**：

* 采集器**只**采骨骼世界矩阵（与顶点）；**没有任何刚体位姿/速度导出通道**（collector:25-45 的 API 清单 + 全文无物理调用）⇒ **"MMD 把刚体摆在建模姿态还是动画姿态"这件事，我们的采集根本不可观测。**
* 已入库 17 份 assets/oracle/**/provenance.json 中：16 份是 schema /1（**没有** physics_reset、**没有** switches）⇒ 按本仓读侧纪律（assets/oracle/README.md:44-50）这两件事一律 **UNKNOWN**；只有 t11-two-key-attribution 是 /2，且 physics_reset: false（该文件:2、:65-68）。
* 盘上 .dsh/ground 下另有 20 份采集 provenance：14 份 /1，6 份 /2 且**全部** physics_reset: false。
* ⇒ **本仓全部 37 份采集里，凡记了这个字段的（7 份）都是 false；一份"做过复位"的采集都没有。** 连 ADR-0009 第 5 行引用的 pendulum-free 采集也是 /1（**UNKNOWN**，不是"当时关着"）。docs/mmd-oracle-refresh.md:179 自己写着：「我们这一侧"帧 0 是否从动画姿态起步"是**未决的语义选择**：裁决之前，**两侧都不许写成普遍口径**。」

**不能推出**：

* 不能推出「MMD 渲染态的初态 = 起始帧动画姿态 + 零速度」。采集只能看到骨矩阵；帧 0 的骨矩阵与"起始帧不推进物理"并不等价（mode 1/2 的骨是物理写回的，帧 0 骨位姿会是"一步之后"的值）。
* 不能把 /1 的历史材料读成"当时物理是关的/没复位"（README.md:46-47）。
* 不能用"帧 0 已自由落体 640 帧"（pendulum-free 的**预览态**现象）反推渲染态：那份的 physics_reset 是 UNKNOWN，且预览态本来就不可复现（ADR-0009:5 自述）。
* 不能用"MMD 是 2009 年的引擎 / MMD 应该是……"这类非证据（本报告未使用）。

**没查清**：真 MMD（v9.32）自身在「物理演算关→开 + 时间轴设 0 + 再生 + AVI 导出」之后，帧 0 的**刚体**位姿/速度，本仓无观测通道；.dsh/ground/oracle/ 这个路径**不存在**（实际是 .dsh/ground/collect/、collect2/），ADR-0009:5 的引用路径与盘上不符。

---

## 5. 对本仓 ADR-0009 的含义（只列事实含义）

1. **ADR-0009 第 5 行「渲染态…总是从起始帧的动画姿态与零速度开始」在本仓没有证据，而且两个可读实现的答案不唯一**：nanoem 的渲染/导出路径支持"起始帧姿态 + 零速度"（Project.cc:2596-2607），但它**在起始帧内推进了一步**；saba 的复位入口给的是**建模姿态 + 零速度**（§1.4）。"总是"这个词目前无主体支撑。
2. ADR-0009:10 把「维持『刚体摆在建模姿态』」列为被否决的方案，理由是"静置位不是任何一帧的姿态"。事实含义：**saba 走的就是被否决的那条**（复位后 mode 1/2 从建模姿态起跑）；反过来，nanoem 走的是本 ADR 采纳的那条（起始帧姿态）**并且额外多走一步**（对应 ADR-0009:9 被否决的那条 bullet）。
3. 任务里测到的 6~8 帧暂态：在本仓引擎里是"动态侧被摆到起始帧动画姿态"的直接后果（ticket 06 已确认）。对照事实：saba 那条链在第一次步进时**不存在**这个不可行性（初值 = 约束参考位形），但它在**第一个动画帧**会有另一个不可行性：mode 0 = 帧 0 动画姿态、mode 1/2 = 建模姿态（§1.4 第 5 点）；nanoem 则是"全部在起始帧姿态 + 推进一步"，与我们的差别只剩"起始帧是否推进一步"。
4. 本仓对 MMD 的实测材料**无法**裁决第 5 行那句话（§4.3）：37 份采集里没有一份记录过"做过复位"，而刚体位姿在我们的采集里不可观测。
5. 本仓拿 saba 当对照时的适用域**不含物理**（stub，§1.7）；把 saba 当物理 oracle 这条不成立。

---

## 6. 三档标注汇总 & 没查清的地方

**源码直读**（有 file:line 与原文）：§1.1、§1.2、§1.3、§1.5、§1.6（前半）、§1.7、§2.0、§2.1、§2.2、§2.3、§2.4、§2.5、§2.6、§4.1、§4.2、§4.3 的产物统计。

**由源码推断**（推导链完整，但无可执行验证）："第一次步进时 saba 的刚体全在建模姿态"（§1.4，含"mode 0 因 DISABLE_DEACTIVATION 而每步跟骨"这一环）；"约束参考系 = 建模姿态"（§1.6/§2.6）；"mode 0 每帧重钉、mode 1/2 不重钉"。

**本仓无法裁决**：

* 真 MikuMikuDance v9.32 在复位+导出后的刚体位姿/速度（无观测通道，§4.3）。
* saba 的真物理运行时行为（harness 是 stub，MMDPhysics.cpp 只编译不链接，§1.7）。
* saba 与 nanoem 谁更接近真 MMD：两者在所有可比的点上**给出不同答案**（§0/§3）。
* 我们库里 11 帧稳态超差（ticket 07）与初态无关这件事的物理侧成因（不在本任务范围）。
* ADR-0009:5 引用的 .dsh/ground/oracle/ 路径在盘上不存在（实际是 .dsh/ground/collect/）；该引用本身无法核对到具体文件。
