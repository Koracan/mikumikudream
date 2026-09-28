# 08: FK→IK 快照与惰性接管

**What to build:** 把一段 FK 动作整段转成可抓取编辑的 IK 驱动，**未触碰的帧逐位不变**。

**Blocked by:** 07

**Status:** resolved

- [x] 转换只建立约束，不改写链的 FK 值；未触碰的帧**逐位不变**
- [x] 只动一帧的 IK 目标时，恰好该帧（或该帧段）变化，其余帧逐位不变
- [x] 解算以该帧的**源 FK 姿态**为初值（模型自带 IK 的无状态语义不受影响，差异写在代码里）
- [x] 扭转歧义反证：末端位置相同（差 <1e-7）但髋部绕「髋→末端」轴后旋 35° 的姿势，转换后必须**逐位保留**
- [x] **转换 → 立刻塌陷 → 与输入逐字节相同**（ADR-0011 的验收）
- [x] 一旦初值机制被换成「清空状态」，扭转反证必须红

## Answer

**分支 `impl/t08-fk-to-ik`（基线 master @ 99bcb2b）；实现 sha 见本期提交。**
交付：三个新算子（CLI 缝）+ 惰性接管的显式载体（约束图 + 逐帧脏标记）+ 30 条新用例
（全量 `Ran 587 tests / OK (skipped=5)`，基线 557 + 30，skip 未增）。

### 载体（设计约束 1）：约束图 + 逐帧脏标记

`src/eval/ik_constraint_graph.{h,cpp}`：`IkConstraintGraph` = 票 07 的 `IkConstraint` 条目（约束图）
+ `takeover`（**逐帧**脏标记 + 每帧可选的显式目标）。**「未触碰」的定义写死在头文件里**：脏标记是逐帧的，
转换之后必须为空。它只有一种持久化形态：`mmdm.ik.constraint-graph/1` 的纯文本（没有路径、没有时间戳 ⇒
两次写出逐字节相同），**删除它不影响交付物**（`collapse` 没有 `--bindings` 时把源动作原样塌陷出来；
用例 `test_deleting_the_constraint_graph_does_not_change_the_deliverable` 钉这一条）。
它不进 PMX / VMD / 导出面（ADR-0010）：塌陷产物里搜不到它的 magic。

### 命令行串（票 11 的示例脚本骨架）

    # ① 转换：只建立约束（没有 --output —— 这个算子不存在写动作的路径）
    mmdm fk_to_ik --model assets/fixtures/single-leg-ik.pmx --motion assets/fixtures/single-leg-ik.vmd \
                  --chain hip,knee --end ankle --limits knee=-180,0,0,-0.5,0,0 --bindings work.ikgraph
    # ② 改一帧的 IK 目标（该帧被接管 = 标脏；不碰动作）
    mmdm ik_takeover --model assets/fixtures/single-leg-ik.pmx --bindings work.ikgraph --frame 12 --goal 0.8,0.45,0
    # ③ 塌陷成纯 FK VMD（未接管的帧逐字节沿用源动作）
    mmdm collapse --model assets/fixtures/single-leg-ik.pmx --motion assets/fixtures/single-leg-ik.vmd \
                  --bindings work.ikgraph --output out.vmd
    cmp assets/fixtures/single-leg-ik.vmd out.vmd      # 没有接管时必须 identical

### 逐条验收（原始输出在提交信息与报告里）

1. 全量测试：`Ran 587 tests / OK (skipped=5)`（基线 557 + 30）。
2. **逐字节恒等**：转换 → 立刻塌陷 → cmp identical。两份输入：`single-leg-ik.vmd`（569 字节，
   sha256 `b8232d8c…`）与 `append-chain.vmd`（650 字节，sha256 `d7db0087…`），两侧 sha256 相同。
   这条不是「抄得像」：塌陷先把**没有任何接管**的那份产物重编码，与源文件的**原始字节**逐字节比
   （`collapse.baseline: … identical=true`），不相等就 **rc=1 拒绝**（`collapse.source_not_reproducible`）。
3. **接管边界**：逐帧有键的动作只改帧 12 的两个键（其余 60 个 111 字节记录逐字节相同、文件大小不变、
   骨段之后的字节相同），**姿势**层面也只有帧 12 变（31 帧逐个世界矩阵比对：帧 0/11/13/30 逐位相同）。
   稀疏样机上「键」层面只有帧 12 变（新增 2 个键），姿势会在整段上被新键牵着走 —— 票面写的「或该帧段」，
   数字在报告里（变化的骨恰好是链节子树的 4 根：根与 左足ＩＫ 逐位不动）。
4. **扭转歧义**：造一份 FK 动作（髋绕「髋→末端」轴后旋 35 度）：末端位置与基准逐帧**差 0（< 1e-7）**、
   髋/膝朝向差 34.999999 度、脚尖位置差 0.090212（spec 的 0.083 同源）。转换 → 塌陷**逐字节相同**且
   35 度还在。接管帧 12（目标 0.8,0.45,0）之后：以源姿态为初值时髋部与「清空初值」的解差
   **34.999994 度**、末端位置差 1.43e-7；清空初值的解与基准解只差 0.003419 度（两者残差都是 4.42561986e-06）。
5. **转换不改写 FK**：转换算子的参数表里没有 `--output`（只有 `--bindings`）；用例断言源 VMD 的 sha256
   前后不变，带图/不带图/删掉图之后三份塌陷产物都与输入逐字节相同。
6. **脏标记承重**：把所有帧标成已接管 ⇒ 62 个键被写出（569 → 7871 字节）、31 帧不同 ⇒ 验收 2 的那条断言
   在同一个 helper 上 **AssertionError**（用例里用 `assertRaises` 把「必须红」钉住）。
7. `git status --short` 干净（只有本期提交的内容）；`git diff --numstat` 见报告。
8. 见上面 ① ② ③ 的命令串。

### 超出票面的一处（写在这里，免得被当成隐形行为）

* **模型自带 IK 的让位**：消费者重放我们塌陷出来的 VMD 时**不区分**「我们的约束」与「模型自带 IK」——
  按纯 FK 播的 MMD/Blender 会照 PMX 把模型自带 IK 再解一遍、把我们写下的键覆盖掉。所以被接管的帧
  如果同时被模型自带 IK 驱动、且源动作在那一帧是开的，塌陷会在那一帧写 IK 关、并在 f+1 把源动作自己
  的状态还回去（只动这一帧的语义）。实测：帧 12（源里是关）**一个 IK 字节都不动**；帧 20（源里是开）
  多写 2 条 IK 记录，重放时末端到目标的误差 7.6e-06，而**不写**那两条时是 0.303652068（用例里的反证）。
* **模型自带 IK 的折叠**：写回动画旋转时把源姿态里模型自带 IK 的贡献折进键里（重放时 IK 关），
  这是「把求值结果固化为纯 FK 关键帧」的字面意思；`collapse.selfcheck` 逐骨对账（盘上的文件重放 vs 解算结果）
  实测 3.4e-07 MMD 单位 / 2.4e-07 弧度（门槛 1e-4）。

### 已知限制（票据边界，要裁决）

* **轨道重排**：源 VMD 里两条不同轨道在同一帧都有键时，读侧（nanoem 用 CRT 的 qsort 按帧号**全局**排序，
  nanoem.c:5322）给出的轨道顺序**不保证**与文件顺序一致，而写侧是按轨道分组写的 ⇒ 基线检查（正确地）拒绝。
  要根治得让读侧保留文件里的轨道顺序，那是 src/io/（票 03）的事，不在本票的文件所有权里。
* 不写 PMX、不解算模型自带 IK、不产出工程文件；塌陷产物只有一份纯 FK VMD。
