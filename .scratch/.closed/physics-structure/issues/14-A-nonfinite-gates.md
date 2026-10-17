# T14 [A，实测若动产物则转 B] 非有限数的两道闸门 —— 写回那一端 + bake 的求值范围

**类：** A（预期不改产物字节：墙 `--check` 全绿）。**但**：若任何一道门让墙里某条产物动了，**转 B 类**，按三件套交（重记基线 + 逐条重锚 + 说法），并在回报里点名。
**档位：** 建议做　**合并理由：** 两件事是同一条不变量（"产物与报告里不出现非有限数"）的两个缺口，共用一条注入缝与一套判据家族。

## 症状与证据

**A. `end_frame` 写回姿态通道之前没有非有限闸门**（原 T03 的第二半，没交付）
- 原票把"注入 NaN 的输入必须可见"判成了两半：feasibility 那一半已交付（`aed3b82`：零容差的盒子里非有限值算越界，红臂走 `--corrupt_nan`）；**写回那一半没有**。
- 当时不交付的理由（成立，所以现在要补缝）：这一版 `--corrupt_nan` 注入的 NaN **到不了回写那一端**（实测报告字段与 warn 都是 0）⇒ 没有可达的反证就不交付（`docs/agents/test-disciplines.md` 1.1）。
- 要做的是**先造一条可达的缝**：例如把 NaN 喂进某个 **mode-1 刚体宿主的骨姿态**（那会经过 `end_frame` 的体→骨），或者喂进 `end_frame` 的输入本身。**没有可达的反证就不要交付这条判据** —— 但要如实回报"缝造不出来"的原因。

**B. bake 的求值范围没有门**
- `src/bake/bake_operator.cpp:238-272` 的求值范围没有任何有限性检查；今天唯一一处检查是 `src/physics/physics_probe_operator.cpp:728-739`（只查刚体位置、只在那一个算子）。
- 相邻的洞（原票已登记）：`max_of`（`src/physics/bullet_physics_stepper.cpp:19-22`）遇 NaN 返回**另一个**操作数；附加阻尼/摩擦的 NaN 逃过 `:717-719` 的 `!=` 与 `:755-760` 的 `==0.0f`；`physics_feasibility.cpp` 那一半已经修好（别再动它）。

## 不变量与主人

- **不变量**：产物与报告里**不出现非有限数**；非有限的输入**必须可见**（点名），不许静默通过。
  **产生者**：`end_frame` 的写回路径 + bake 的求值范围（各一道门）。
  **判据**：① 注入到达写回那一端时，报告/审计正文**点名**它，并且**不把非有限值写进姿态通道**（红臂 = 去掉闸门）；② bake 在求值范围遇到非有限值时点名，且产物里**扫描不到** `nan`/`inf`（红臂 = 去掉门）；③ 既有那条 `--corrupt_nan` 的臂继续绿（别把已修好的 feasibility 那一半弄回去）。
  **说法**：`CONTEXT.md` 的「崩坏」边界 + ADR-0021 的 T03 段（由 T08 写）。

## 验收

1. 墙 `--check`：**18 条产物 0 条不同**（今天那份基线的条数是 18，含 2026-10-03 加的 `dump/fixture-pendulum/profile=stable-defaultN`）。若动了一条 ⇒ 按 B 类走。
2. 两条判据的红臂（先红 → 还原 → 转绿，原始输出）+ 反证三问。
3. 定向模块（`test_77`、`test_05_physics`、`test_06_bake`、`test_72`/`test_73`）+ 快档 0 fail。
4. 回报里点名：缝落在哪一处、为什么**只有**它能到写回那一端；有没有**别的**路径能让非有限值进通道（如果有，如实列出来）。

## 边界

归本票：`src/physics/bullet_physics_stepper.cpp`、`src/physics/physics_probe_operator.cpp`（只加缝）、`src/bake/bake_operator.cpp`、`src/core/physics_report.h`（若要点名）、`tests/test_77_physics_invariants.py`、`.scratch/physics-structure/evidence/*`。
**不碰**：`docs/**`、`CONTEXT.md`、`bytewall/*`、`src/physics/physics_feasibility.cpp`（已修好的那一半）。

## Comments

**判官裁决（2026-10-03，T14 并进 master 时写）**

本票交的是 A 类：**每一步墙 21 条产物 0 条不同**（我自己在干净树上重跑过，用的判官参考基线
`.dsh/tmp/wall-post-t13.txt`），产物语义没有变化；变的都是「输入里已经有非有限值」时才生效的行为。

**判官活体反证（生产路径，不是他们的开关）**：我把两道门从源码里摘掉（`bulletin_physics_stepper.cpp` 的
写回闸门条件、`bake_operator.cpp` 的 `gate_on` 与 settling 那一支）重编 ⇒ `test_77` 由 **70/0 变 66/4**，
红的正是两个家族各自的两条：

- `TheEvaluationRangeHasANonFiniteGateTest.test_the_gate_names_the_frame_and_the_bone`
- `TheEvaluationRangeHasANonFiniteGateTest.test_the_refused_bake_writes_no_product`
- `TheWriteBackEndHasANonFiniteGateTest.test_the_gate_names_the_body_and_the_bone_it_refused`
- `TheWriteBackEndHasANonFiniteGateTest.test_the_pose_channel_keeps_the_finite_fk_pose`

还原后干净。⇒ 两条判据都不是「形状判据」：去掉门就红，而且红在被判的那两格读数上。

**我确认过的缝的形态**（票面要的「可达」）：写回那一端是**资产级**缝 —— 夹具 PMX 的副本里把 mode 1 刚体的
**静置朝向**写成 NaN（位置保持有限），走真正的 CLI 读进来；求值范围那一端是**输入资产自带非有限浮点**
（VMD 的骨键 position.x = NaN，读侧到今天没有一层校验有限性）。两条都是「一份损坏 / 手改的资产」这条路，
不是测试专用开关；而两条都配了不注入的正控（平时写回真的发生 / 平时产物真的齐）。

**裁决一（票面那句「产物里扫描不到 nan/inf」）：接受执行者的反驳，这是本票最有价值的一条发现。**
`src/io/json_writer.cpp` 的 `json::number` 把非有限值印成 `0` ⇒ 对 JSON 产物来说「扫不到 nan/inf」是**恒真**的、
没有分辨力（实测痕迹：同一份 NaN 动作的 `--ground-truth` 是 723 字节，干净那跑 1084 字节 —— 数被压短了，
而字面 nan 一个都没有）。所以判据落在**结构化判**（解析 VMD 骨键的浮点逐一 `isfinite`）+**拒绝产出**+
**同一个二进制加一个开关的差分**上，这是对的形态。**动 `src/io` 不在本票边界内 ⇒ 另立 T17。**

**裁决二（`damping_clamped` 对非有限值 true→false）：接受。** 「夹取没发生」才是诚实的答案，而且非有限阻尼
现在有一条点名 WARN，比原来那句错的「Bullet 2.76 clamps it to nan」（夹取也是比较，NaN 不是被夹出来的）好。

**裁决三（没给探针加新 flag）：接受。** 资产级缝已经生产可达；探针 flag 那条路要么到不了写回（位置 NaN 先被
探针自己的发散检查拦住），要么只是多一个只能用于反证的开关 —— 而且它会把 T16 的 flag 面做大。

**裁决四（探针在发散那一支丢掉 `report.warnings`）：接受「登记不修 + 判据钉住现状」。** 它用
`test_the_probe_drops_the_report_warnings_when_it_refuses_a_diverged_run` 把现状钉住了（谁修了它会红），
这比悄悄修好更诚实。这条与 JSON 那条一起进 T17（同一条不变量：拒绝的**原因**必须可见）。

**判官登记的覆盖缺口/遗留（都不属本票）：**

1. **T17**：JSON 打印器把非有限值洗成 0 + 探针发散支丢 warnings（见上两条裁决）。
2. 本票证据第四节列的「没盖住的路径」：`publish_pose`（通道输入端）、`refresh_bone_poses`（读通道端）、
   `place_kinematic_bodies`/模式 0、刚体报告本身，以及 `dump_bones`/`eval_probe`/`export_abc`/GUI 各自的路
   （票面边界只给了 bake）。这些**没有门**，但本票已经把它们列清了 —— 不另立票，留在证据里当索引；
   谁要动那条路先看第四节。
