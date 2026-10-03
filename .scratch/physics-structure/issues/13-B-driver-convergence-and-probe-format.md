# T13 [B] 探针与烘焙的**同一个世界**（原 T10 驱动收敛）+ 探针 `--output` 的 schema/version（登记不做 #10）

**类：** B（会改字节）
**B 类三件套：** ① 重记字节墙（用 `bytewall/record.py --record`，**新标签**）并逐条列出哪些产物动了、为什么；② 重锚受影响的仓库内 recorded bytes，逐条写理由；③ "是否改变已有产物语义"——**说法**由收尾的 T08 统一写（本票不碰 `docs/`）。
**档位：** 建议做　**合并理由：** 两件事都改**探针的对外契约**，而且**都动 probe 产物** —— 分开做要重记两次基线；一次做完只动一次（也少一次 ADR 修订）。

## 症状与证据

**A. 探针走的是第二条世界循环（原 T10）**
- `physics_probe` 走 `src/physics/physics_driver.h:25-48` 那条循环：它**没有姿态通道** ⇒ `capture_blend_target` 让 `blend_target = rest_pose`（`src/physics/bullet_physics_stepper.cpp:370-381`），预滚退化成"只保持"；而 `bake`/`GUI` 是**rest → pose**（第一次 `begin_frame` 用零速度把目标摆过去）。
- 第三、第四个世界：`physics_selftest` 有自己的常量（`src/operators/physics_selftest_operator.cpp:22-29`、`:103`、`:116-120`），`--profile` 被接受并被**忽略**（`src/core/flag_scope.cpp:227-245`）；CLI `viewport` 拿着 `nullptr` 步进器（`src/gui/viewport_scene.cpp:317-320`）。
- 后果（已实测）：探针读数与烘焙读数**不是同一个世界** —— "用探针对账烘焙"这条工作方式是错的（模式 2 的位置偏差在两边差一个数量级这件事，见 ADR-0023 与 `tests/test_79_physics_long_range.py` 的口径）。

**B. 探针的 `--output` 没有格式身份（登记不做 #10）**
- `src/physics/physics_probe_operator.cpp:851-980` 的输出没有 schema/version 字段；今天读它的人只能靠字段猜版本。
- 当初登记不做是因为"加字段会动墙里 6 条 `probe/synthetic:*` 产物"（`spec.md` 的登记不做第 10 条）。**既然本票无论如何要重记基线，这条的边际成本就没了** —— 一起做。

## 不变量与主人

- **不变量**：只有一个世界驱动器；探针与烘焙是**同一个种子**。
  **产生者**：合并后的 driver（`physics_driver.h` 或它的替代）。
  **判据**：真资产 miku + `bow.vmd` 上，`physics_probe --model … --motion …` 的逐帧刚体位姿与 `bake --ground-truth` 的逐行**逐位相同**（这就是 probe 必须接受姿态通道的意思：给它 `--motion`）。
  **说法**：ADR-0022 的种子段（由 T08 写）。
- **不变量**：探针的产物自带**格式身份**。
  **判据**：每条 probe 输出都有 schema/version（或等价的 format 对象），且**新旧两种读法都能被分辨**；形状判据钉住"以后不许再出没有身份的输出"。

## 要做的事

1. 让 probe 用**同一个**驱动器与**同一个种子**：给它姿态通道（`--motion`），让它的预滚与 bake 走同一条路（rest → pose）。
2. `physics_selftest` 那条路二选一并在回报里说明：要么并进同一个驱动器，要么**把"它是另一个独立世界"这件事显式化**（`--profile` 要么生效、要么点名拒绝，不许"接受并忽略"）。
3. probe `--output` 加格式身份（字段名与取值自定，但要在 ADR/文档里写清，且**所有** probe 输出一致）。
4. 红臂：
   - 把 probe 换回"第二套循环"⇒ 判据 A（逐行相同）当场红；
   - 把格式身份去掉（或只给一半输出）⇒ 判据 B 红。
5. **B 类三件套**：重记基线（`.scratch/physics-structure/bytewall/baseline-post-fix.txt`，新标签；先 `--record` 到临时文件做 diff，再在收尾时由判官或你重记正式那份 —— **先说清你动了哪几条**）。

## 验收

1. 墙：改动前后各一次；**逐条**列出动了哪几条产物（预计 6 条 `probe/synthetic:*` 必动；若 `bake`/`dump` 也动，必须解释清楚是"种子变了"还是别的）。
2. 判据 A 的读数（真资产上 probe × bake 逐行相同）与它的红臂原始输出。
3. 重锚的既有判据逐条 + 理由（预计会有：`tests/test_05_physics.py`、`tests/test_09_oracle.py`、`tests/test_13_oracle_samples.py`、`tests/test_19_vertex_oracle_samples.py` 里那些拿探针产物当基线的样本哈希）。
4. `mise run test --tier full` 0 fail / 0 skip。
5. 回报里回答："是否改变已有产物语义"（本票几乎肯定是**是**）+ 你以为 ADR 该怎么写。

## 边界

归本票：`src/physics/physics_driver.h`、`src/physics/physics_probe_operator.cpp`、`src/physics/bullet_physics_stepper.cpp`、`src/physics/physics_inputs.h`、`src/operators/physics_selftest_operator.cpp`、`src/core/flag_scope.cpp`、`src/gui/viewport_scene.cpp`、`tests/test_77_physics_invariants.py`（或本票新建的模块）、`.scratch/physics-structure/evidence/*`。
**不碰**：`docs/**`、`CONTEXT.md`、`bytewall/record.py`、别的票面。
