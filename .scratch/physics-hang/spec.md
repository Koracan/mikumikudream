# 物理悬挂（physics hang）：mode-2 链在静态弯腰下不下垂

Status: open
Started: 2026-10-02

## 现象与现场

用户报告：同一份资产、同一个弯腰姿态，**真实 MMD 里髪与ネクタイ自然下垂**（截图：帧 0 站立 / 帧 100 弯腰，
附件在对话里、不入库），**本软件的窗口里不下垂**（同帧截图，灰色素模）。

现场（两个外部资产，不入库，按 docs/agents/dsh-layout.md 只住 .dsh/）：

| 角色 | 路径 | sha256 |
|---|---|---|
| 模型 | .dsh/tda/miku.pmx | 01ba8a3ce968fa14e9f9fa7958ca59264edf62bfc8d273e44166e44cdb685a47 |
| 动作 | .dsh/tmp/bow.vmd | c592a203c2f485a01254feb81f3036dc3e68b5d117883d76360e6da7ca0498cb |

bow.vmd 的内容（mmdm inspect --format json 读出）：168 条骨轨里只有 上半身 有两根键
（f0 与 f100，值相同：rotation=(-0.394018322, 0, 0, 0.919101894)，约 -46 度绕 X），其余全是 f0 的单位键；
morph 轨 70 条全 0；无相机轨。**所以这是一个静态弯腰姿态：0..100 帧求值出来的是同一份姿态**，
不是「从站立弯下去」。物理看到的是「同一个不可行的起始姿态保持 100 帧」。

## 已测事实（tech lead 独立跑，base bf54fa5，全部在真资产上）

两条臂的唯一自变量是「有没有物理」：

    # 物理关（纯 FK/IK）
    build/mmdm.exe dump_bones --model .dsh/tda/miku.pmx --motion .dsh/tmp/bow.vmd \
      --start 0 --end 120 --output build/recon/hang/fk.jsonl
    # 物理开
    build/mmdm.exe dump_bones --model .dsh/tda/miku.pmx --motion .dsh/tmp/bow.vmd \
      --start 0 --end 120 --profile stable --substeps 2 --output build/recon/hang/phys.jsonl

1. **髪/ネクタイ 的世界位置与「物理关」逐位相同**：20 根髪骨 + 5 根 ﾈｸﾀｲ 骨（全部 mode 2 =
   physics-and-bone），0..120 帧每一帧的世界位置与 FK 那一跑的差**恰好 0.000 单位**（浮点数逐位相同）。
   同一次运行里 mode 1 的 しっぽ 最大 3.02 单位、腰ベルト 0.47 单位 —— 不是「物理没跑」或「通道没发布」。
2. **旋转确实被物理改了**（所以链不是没进物理，是被钉住了）：同一跑里，物理写回的骨世界旋转与 FK 的夹角，
   逐帧取最大：左髪４ **33.54 度**、左髪５ 24.94 度、左髪７ 26.06 度、ﾈｸﾀｲ３ **51.59 度**、しっぽ２ 51.95 度。
3. **垂不下去的直接表现**：f120 上把每根骨的「连接方向」（自己位置 − 父骨位置）与正下方（−Y）的夹角量出来，
   左髪链是 116.4 / 53.8 / 46.4 / 42.6 / 26.8 / 8.8 / 13.4 度 —— 第一节朝**上后方**（>90 度），
   整条链还长在「跟着头弯过去」的 FK 形状上。领带链是 107.9 / 0.5 / 10.3 / 47.0 / 47.7 度。

## 机制（代码 + saba 对照）

* src/physics/bullet_physics_stepper.cpp:1104-1142（end_frame）：mode 1 写位置 + 旋转；**mode 2 只写旋转**，
  位置留在通道里（= 求值在 publish_pose 发布的 FK 位置）。这一条本身**与 saba 一致**：
  saba 的 DynamicAndBoneMergeMotionState::ReflectGlobalTransform
  （.dsh/vendor/saba/src/Saba/Model/MMD/MMDPhysics.cpp:301-314）也是 btGlobal[3] = global[3]
  —— 位置用骨骼层级给的，旋转用刚体的。
* src/eval/skeleton_evaluator.cpp:421-445（apply_physics_pose）：对**每一根** physics_driven 的骨
  has_physics_world = true、physics_world = mat4_from_trs(通道位置, 通道旋转)；
  update_globals_from（:241-248）对 has_physics_world 的骨**直接用这个矩阵**。
  于是 mode-2 链上的**每一根**骨都被钉在**它自己的 FK 位置**上，父骨的物理旋转永远传不到子骨。
* saba 在写完旋转之后调的是 m_node->UpdateChildTransform()：**子骨从物理旋转后的父骨重新求导**。
  本实现缺的正是这一步；physics_world 这个「绝对世界姿态」的表示把 mode 2 的语义从
  「位置来自骨骼层级、旋转来自物理」偷换成了「位置来自本帧 FK、旋转来自物理」。

一句话：**mode-2 的骨不是「世界姿态由物理决定」（那是 mode 1），而是「旋转由物理决定、位置由物理旋转后的父链决定」；
实现把后者写成了前者。**

## 验收口径（票 02 的判据要能红、票 01 的修复要能绿）

真资产 + bow.vmd，帧 0..120，--profile stable --substeps 2（物理开）对「物理关」：

1. **物理确实移动了链**：稳态（f100..f120）上，每根 mode-2 链骨（髪 / ネクタイ）的世界位置与「物理关」
   那一跑的差必须大于一个由模型自身尺度导出的下界（今天**恰好 0**；模型静置包围盒对角线量级 27 单位，
   所以 0.5 单位这种量级是 50 倍余量，具体数由票 02 定并写理由）。
2. **链下垂**：稳态下每根自由链（髪 / ネクタイ）的连接方向必须与重力方向对齐（每节与正下方的夹角 <= 阈值），
   或者该关节处在自己的角限位边界上。阈值不许用「今天这个数 + 余量」定，要用**资产/物理**定
   （参照系：MMD 采集，票 03；以及 しっぽ 这类一直健康的 mode-1 链在同一跑上的读数）。
3. **不许把已经定下的口径弄坏**：tests/test_72_joint_limit_guard.py、tests/test_73_mode2_angular_guard.py、
   physics_selftest、6 个 --synthetic 的摘要有变化的逐条点名。
4. **窗口 == 导出** 不变（ADR-0017）：窗口探针与 CLI 在同一帧上给出同一类结果。

## 不在本 spec 里

- 不把结果对齐到真实 MikuMikuDance 的数值（ADR-0001）；MMD 采集只用来回答「这一条是不是方向对了」。
- 不改 profiles/stable.json 的数值来「调出下垂」；不许靠加迭代数、加子步当修复。
- 不重开关节 frame 口径与预滚（.scratch/physics-collapse/、.scratch/physics-preroll/ 里已定的那些）。
