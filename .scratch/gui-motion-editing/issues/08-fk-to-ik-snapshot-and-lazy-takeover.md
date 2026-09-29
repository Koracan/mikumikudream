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

### 已知限制（票据边界）

* **轨道交错**：写侧按轨道分组写，所以源文件里同一个骨的键被别的骨的键**隔开**时（如 親@0, abcd@10, 親@20），
  重编码拼不回原顺序 ⇒ 基线检查**拒绝**（Q1 的裁决：保持拒绝、修读侧）。
  **票 23 已落地**（master `b6a7f3a`）：读侧现在按文件里的**原始次序**定序 ⇒ 「轨道顺序不对」（每条轨道的键
  连续、只是轨与轨的先后不是按帧号）那一类**已经逐字节复现**（12 份样机全过，见 tests/test_23_vmd_key_order.py），
  复现不了的只剩上面这种真·交错；本算子报错文本里的「典型成因」已按这个事实改写。
* **链节上有付与亲（付与亲也在链上）**：付与是**求值器**的语义、解算器不知道它，所以链节骨的局部姿态在重放时
  会随付与亲的旋转**再变一次**，按源姿态算出的动画旋转复现不出来 ⇒ 自检拒绝（实测 append-chain 的
  親+回転付与子 一条链：rc=1，最差 0.918595 单位 / 1.101624 弧度）。**这是拒绝而不是静默交一份假货**，
  用例 RefusalLeavesNoProductTest 把它钉住；要让这类链也能塌陷，得让写回迭代到不动点（票 09/10 的题目）。
* 在**无物理**的世界里求值（`evaluate: eval.physics_not_advanced` 会打出来）：链上有物理驱动的骨时写回的是
  动画姿态，让物理结果参与塌陷是票 06/10 的事。
* 不写 PMX、不解算模型自带 IK、不产出工程文件；塌陷产物只有一份纯 FK VMD。

## Rulings (tech lead, 2026-09-28) —— 票 08 的五个待裁决问题

**Q1 源文件不可复现 ⇒ 保持「拒绝 + 明确报错」，并把读侧的排序缺陷立成票 23。**
我独立复现并量化了这条限制（原始输出 `build/t08verify/*.log`）：

* 12 份样机 VMD 里 **9 份逐字节可复现**，**3 份被拒**：`pendulum-free.vmd`（首差 byte 54）、
  `pendulum-tilt.vmd`（首差 byte 54）、`deform-after-physics.vmd`（首差 byte 3495）；
* byte 54 正是**第一条骨键记录**的起点 ⇒ 同帧（都是帧 0）两条轨道的**先后被换掉了**；
  算子日志自己也点名了三条成因（键没有按轨道分组排、非零 self shadow/light 段、IK 段的 `visible` 字节不是 1）。

**不放宽判据的理由**：CONTEXT.md 的「无损兼容」原文写着「未识别字段原样保留、**不重排序**」，所以
「读进来再写出去会换顺序」是**读侧的真实缺陷**，不是可以协商的口径。把它降级成「记录级逐字节」等于
把 ADR-0011 的硬验收换成一句更软的话 —— 那是**用改判据来掩盖缺陷**，本仓库最忌这一条。
正确做法是**修读侧**：让 `src/io` 保住文件里的键顺序（票 23），这样严格判据在**任何**输入上都能通过，
反而比「放宽」更强。

（附注：`append-chain.vmd` 用我第一版的「全局帧序是否单调」判据被误判成"会被重排"，实际它可复现 ——
说明这条缺陷不来自"按帧号排序"这么简单，而是**非稳定排序/重新分组**，票 23 必须按**原始字节顺序**修，
不许靠"再排一次"绕过。）

**Q2 接管帧写 IK 关闭键（off@f + 还原@f+1）—— 保留。**
理由是 ADR-0010 的支点：消费者播的是**未修改的 PMX**，那份 PMX 自带 IK 会**照旧解算**并覆盖我们写下的键。
不在接管帧上让它让位，交付的 VMD 就**复现不出我们所见的姿势** ⇒「所见即所烘」不成立。
代价（差异里多出 f 与 f+1 两条 IK 记录）必须**写进文档并断言**，你已经是这么做的；不许为了让
「差异只有骨键」好看而把这条拆掉。

**Q3 `--initial cleared` 自检开关 —— 保留。**
先例：票 07 的 `--pmx_ik off`、票 05 的 `--corrupt_rest`。它把「初值机制是承重的」变成 CI 里**可回归**的东西，
这正是本票最难的那条断言（35° 扭转）的**会失败的路径**。AGENTS.md 第 1 条要求每条守护检查成对给出正控与反证，
这个开关就是那条反证的可执行形式。

**Q4 算子名 `fk_to_ik` / `ik_takeover` / `collapse` + 后缀 `.ikgraph` —— 批准。**
`collapse` 对应 CONTEXT.md 的「塌陷」、`ik_takeover` 对应「惰性接管」、`fk_to_ik` 对应「FK↔IK 匹配」，
都用的词汇表里的词。**算子名是兼容性承诺**（plan §5）：票 10/11 若要改名，必须在票面里登记改名与理由。

**Q5 「模型自带 IK 让位 + 折进 FK 键」—— 不是越界，是本票的必要正确性，保留。**
和 Q2 同源：消费者侧的 PMX 自带 IK 是**活的**。不折叠，就等于把「我们解出来的结果」交给消费者的 IK 再解一遍，
产物与所见不符。你的自检（整份盘上文件逐骨对账，最差 6.0e-07 弧度）与第三条反证（拿掉它 ⇒
`collapse.selfcheck_failed` 0.3608 单位 / 0.9307 弧度，2 条红）已经把这条钉住了。

## 我独立复核过的部分

* `fk_to_ik → collapse → cmp`：`single-leg-ik.vmd` **rc=0**，两侧 sha256 都是
  `b8232d8c433840f145d43c23a76b4a98b285d212eb0ae7876d8eb110022a4ce7`。（`append-chain` 我第一遍
  给错了链名 —— 用 `hip,knee` 去要 `付与チェーン` 的骨，是我的命令错，不是实现错。）
* 12 份样机的可复现性普查（见 Q1）。
* 全量：合并进 master 后 `Ran 660 tests` / `OK (skipped=5)`（630 + 本票 30）。
## 复核修复（tech lead 撞到的现象；分支 `impl/t08-fk-to-ik` 的后续提交）

**现象**（tech lead 的原命令：`fk_to_ik --limits knee=-180,0,0,-0.5,0,0`、`ik_takeover --frames 10-12`、
`collapse --initial cleared`）：`--initial source` 那条 rc=0、自检 0/0；`--initial cleared`
那条 **rc=1**，自检点名的**只有链外那根模型自带 IK 骨**，误差随帧号增长：

    [WARN] collapse.selfcheck.bone: frame=10 bone='左足ＩＫ' (index 5) position_error=0.105282567 rotation_error=0.130874559
    [WARN] collapse.selfcheck.bone: frame=11 bone='左足ＩＫ' (index 5) position_error=0.118813314 rotation_error=0.148011893
    [WARN] collapse.selfcheck.bone: frame=12 bone='左足ＩＫ' (index 5) position_error=0.132659808 rotation_error=0.165675536

**根因（不是链，是「清空」清到了链外）**：`--initial cleared` 当时把**整副骨架**换成静置姿态；解算器对
它**没动**的骨原样拷贝初值 ⇒ 「解算的答案」里 左足ＩＫ = 静置姿态，而文件重放时它由**源动作**驱动 ⇒ 两侧
必然对不上。独立证据（期望值来自**源动作**，不是被测实现）：源动作里 左足ＩＫ 的世界位置离静置
**0.105282571 / 0.118813315 / 0.132659805**（dump_bones 量的），与上面三个 position_error 逐帧同值到 8 位。
另外，快照目标点当时也是从**被清空的姿态**取的。

**修法（两处，都是一句话能说清的语义）**：

1. `--initial cleared` **只清空这条链**（链节的子树回到静置）：链外的骨一律保持该帧的源姿态。
2. **快照目标点一律取该帧源姿态里那个骨的世界位置**（与初值无关）⇒ source / cleared 两条路径是**同一个编辑**
   （同一个目标点、同一份链外姿态）在**两种初值**下的解 —— 票 09 的「有初值 / 无初值」要的就是这个。

于是这个场景：两侧 **rc=0**、`selfcheck: max_position_error=0 max_rotation_error=0`、产物**逐字节相同**。

**落盘纪律（顺带修掉的一条）**：产物先写 `<output>.partial`，**自检通过之后才改名到 --output**；
自检失败就把 .partial 删掉。之前自检失败会把**没验证过**的文件留在盘上（复核看到的就是它）。

**新的会红路径（三组，原始输出在报告里）**：

* 把「只清空链」换回「清空整副骨架」⇒ ClearedInitialIsChainScopedTest 红（三个 position_error 又出现，rc=1）；
* 把快照目标点改成从**初值**取 ⇒ test_the_snapshot_goal_comes_from_the_source_pose 红
  （折膝样机上末端落到**静置**那个点上：到源姿态 0.232573681、到静置 **0.000000000**）；
* 直接把产物写进 --output（不走 .partial + 改名）⇒ RefusalLeavesNoProductTest 红
  （「自检拒绝了却把产物留在盘上」）。

**新增用例（4 条，票 08 的模块 30 → 34）**：ClearedInitialIsChainScopedTest 两条 +
RefusalLeavesNoProductTest 两条（拒绝不留产物、同名输出可替换且不留 .partial）。

**顺带**：同一条求解器警告在多个接管帧上重复时只打第一条 + 计数
（`collapse.solve_warning_repeat`；静置姿态的膝角 0 度天然在 PMX 的 [-180,-0.5] 盒外，逐帧刷 31 条会把
每帧的数字埋掉 —— 信息一条不少：首帧号、次数、细节都在）。`src/core/flag_scope.h` 里**没有** `--initial`
条目（票 06 的表覆盖的是 dump_bones / camera_dump / bake / report / physics 的参数），所以说明只有一处：
collapse 的参数表（已按上面的语义改写）。

---

## ★ tech lead 裁决 A（票 41，2026-09-29）引起的更新：`:824-826` 那三行钉换了形状 ★

**改的是哪一条**：`tests/test_08b_fk_to_ik_snapshot.py::DirtyMarkIsLoadBearingTest::test_taking_over_a_single_frame_is_the_green_control`
（本文件第 812 行那个用例）。旧形态钉的是**机制**：「快照接管必须产生一条 `collapse.solve:` 且 `residual < 1e-5`」。

**为什么必须换**：票 41 的裁决 A（`issues/41-fold-must-agree-with-the-evaluator-ik.md`）把**接管帧（快照）与未接管帧的折叠合成一段**：
意图姿态 = **该帧求值姿态**，**一次解算都不发生**（ADR-0011 的补记：「折叠不许跑第二套解算器」）。
⇒ 「快照接管会解算」这条**机制**被有意拿掉了，旧钉与新语义矛盾 —— 不是回归。

**新形态**（同一处，`:824-830`）：`solve_lines(proc.stdout) == []` + `collapse.takeover:` 那一行里 `solves=0`。
**这条用例真正判的东西一个字没变**：脏标记是承重的 —— 接管过一帧 ⇒ 链节两轨被**稠密**重写（`frames == 0..30`，
上面两条键层面断言继续钉住）⇒ 产物不是逐字节复制（对照：一帧都没接管时逐字节相同）。

**新形态有牙（反证①）**：把 `src/eval/collapse_operator.cpp` 那把分支改回 `if (entry == nullptr)`（= 快照帧另跑 CCD），
重建之后本用例**红**（原始输出 `build/tmp/t41/cp1_08b.{out,err}`，那一支 `impl/t41-fold-no-solve`）：

```
FAIL: test_taking_over_a_single_frame_is_the_green_control
  File ".../tests/test_08b_fk_to_ik_snapshot.py", line 829
    self.assertEqual(solve_lines(proc.stdout), [],
AssertionError: Lists differ: [{'frame': 12, 'constraint': 'cli', 'outcome': 'converged',
  'residual': 0.0, 'iterations': 1, 'moved': False, 'zero_displacement': True}] != []
```

（注：本票这条用例用的图 `--end ankle` **没有** `goal_bone`，所以旧形状下它恰好落在这份样机那条「快照 = 不动」的语义上：
`residual=0.0 moved=false`；miku 上同一件事是 `stalled 0.0634938255` 而会话另有答案 —— 那正是票 41 的缺陷来源。）
