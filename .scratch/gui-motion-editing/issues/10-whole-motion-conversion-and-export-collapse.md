# 10: 整段动作批量转换与导出塌陷

**What to build:** 一整段 FK 动作批量转成可编辑的约束驱动，导出时统一塌陷回纯 FK——交付面零开销。

**Blocked by:** 08, 09

**Status:** resolved

- [x] 一条命令/算子把整段动作转成约束驱动，可反复微调
- [x] 导出时统一塌陷为纯 FK；**不写回 PMX**，PMX 保持未修改
- [x] 零开销验收：Blender + mmd_tools 加载未修改的 PMX 与输出 VMD，逐帧等于本工具的 dump
- [x] 反证：如果输出里出现了任何需要消费者解算 IK 的东西（例如 IK 键驱动的链），验收必须红

## Answer

**分支 `impl/t10-whole-motion`（基线 master @ da20c22）；实现 sha 见本期提交。**

### 一句话交付

`ik_takeover --frames all` 一条命令把**整段**动作标成约束驱动（每一帧都能反复微调目标）；`collapse`
在**有接管**时把链节骨的动画旋转**整段稠密重写**、并把模型自带 IK **整段关掉**（它的贡献折进 FK 键）
⇒ 交付物对消费者是**纯 FK**：未接管的帧在**姿势层面**逐帧等于源动作；没接管时依旧与源文件逐字节相同。

### 洞是什么（实测，不是推测）

票 08 的塌陷只在**接管帧**写 `IK off@f` + `f+1` 还原，而且只写那一帧的键。稀疏动作里链节骨本来**一个
键都没有** ⇒ 新键成了那条轨的**第一个键** ⇒ 常数外推 + 消费者侧模型自带 IK 重解 ⇒ **整个动作**的姿势
都变了。实测（`single-leg-ik.pmx` + `single-leg-ik.vmd`，只接管帧 12 并给它一个目标）：

* 帧 0..14 与 30 的 `左つま先` 位置差 **0.564432408 MMD 单位**、`左ひざ` 旋转差 **94.6731228 度**
  （矩阵迹公式；用 atan2 四元数度量得 94.6731237，两个独立算法差 9e-7 度）；
* 而票 08 的自检（只对账接管帧）在这一份产物上**是绿的** —— 这就是票 10 要闭合的洞。

### 机制（两处，都在 `collapse_operator.cpp`；`--pmx_ik_fold off` = 反证开关，退回票 08 行为）
> ★ `--pmx_ik_fold off` **只在约束图没有把整段标成接管时**才是反证（tech lead 复核裁决 3）：
> 只接管几帧时它产出「消费者侧会漂」的产物（实测 0.564432408 MMD 单位 / 94.6731237 度）；
> 但配上 `--frames all` 它**是惰性的** —— 每一帧都是接管帧，逐帧 off@f + f+1 还原在整段上都成立，
> 整段让位由那条路径完成，消费者看到的与 fold on 一样（Blender + mmd_tools 上 worst deformation
> 4.467e-07、0 超差、rc=0）。⇒ **回归这条反证要拿「只接管一帧」的图**，两侧都钉在
> `tests/test_10_whole_motion_fold.py::CounterProofIsSparseOnlyTest` 里。

1. **整段让位**：影响集与模型自带 IK 的链相交时，那根 IK 骨在 `[0..max_frame]` 上**处处 off**：
   帧 0 一条 off 记录，外加把源动作自己每个记录帧里的 on 改写成 off（帧号、记录数、别的骨的记录一律不动）。
   采样口径（`motion_sampler.h`）是「帧号 <= f 的最后一个键」，所以帧 0 那条 off 保证整段（含源动作一个
   记录都没有的动作）都不解算它。
2. **整段折叠**：链节骨的**动画旋转**在 `[0..max_frame]` 上稠密写出，值 = `ik_old * anim_old`
   （用票 08 的 `write_back_rotation(...)` 把源姿态的局部旋转折回去，重放时 `ik_new` = 单位）；
   `ik_rotate` 逐位是单位四元数**且该轨本来就有键**时**一个字节都不碰**（稠密动作「其余帧逐字节相同」
   靠的就是这一条）。写回只动链节骨：CCD 绕链节原点刚性旋转整棵子树，子树里其他骨的局部不变。
3. **自检扩到整段**：把盘上的那份文件读回来重放**每个要对账的帧** —— 接管帧与解算结果对账、其余帧与
   **该帧的源姿态**对账；超差 ⇒ rc=1 且不留产物（票 08 的落盘纪律原样保留）。

### 逐条验收（原始输出在提交信息与报告里）

1. 全量：`Ran 713 tests / OK (skipped=5)`（基线 694 + 19 条新用例；skip 未增）。
2. **MUST 1**（同一份比对 helper 的两面，逐帧逐骨比世界矩阵）：
   * 正控（折叠 on，只接管帧 12）：未接管帧 `max position=2.3289912e-07`、`max rotation=4.76586208e-05 度`；
     世界矩阵**超出容差的帧恰好只有 [12]**。
   * 反证（`--pmx_ik_fold off`，同一条用例）：`frame=0 bone=左つま先 position_delta=0.564432408`、
     `左ひざ rotation_delta=94.6731237 度`，而且**旧自检在这一份产物上仍然是绿的**（frames=1）。
   * 源码级反证：把 `fold_pmx_ik` 强制为 `false` 重建 ⇒ 同一条用例红（上面那两个数字）；还原 ⇒ 绿。
3. **整段闭环**（rc 0/0/0/0）：`fk_to_ik` → `ik_takeover --frames all` → `ik_takeover --frame 12 --goal …`
   → `collapse`；产物 `A.vmd` sha256 `3ac492bde5be8b04af6c845d1b9dd4c3816a02d1f977b6e24128914cc8c206b7`。
4. **PMX 只读**：流水线前后 `single-leg-ik.pmx` sha256 `8d9bb787ab67fc7c0654169ae0d8c34ec1492c58689e47172613b7d60785cc9d`
   不变；把 PMX 复制成**只读**再跑整条流水线照样 rc=0；反证：源码级让 `collapse` 去写 PMX ⇒ 用例红
   （只读副本上 `SABOTAGE: cannot open the model for writing`），而那份副本**真的**写不进去（PermissionError）。
5. **Blender + mmd_tools（真跑，Blender 5.2.1 LTS + mmd_tools 4.5.14）**：`tools/blender_motion_check.bat`
   用**未修改**的 `tools/blender_dump_bones.py` + `tools/compare_bake_blender.py`：155 个样本里
   `worst position deviation = 1.461e-08`、`worst deformation deviation = 4.467e-07`、`samples over tol = 0`（tol 1e-4）。
   同一台 Blender 上再跑两格，把「反证只在稀疏图上成立」钉成外部证据：
   * `--frames all` + `--pmx_ik_fold off`（**惰性那一格**）：155 样本、worst deformation **4.467e-07**、
     **0 超差**、rc=0 —— 与 fold on **同一批数字**（所以这一格不能当反证）；
   * **只接管帧 12** + `--pmx_ik_fold off`（**真反证那一格**）：worst deformation **1.336e+00**（`左つま先` @ frame 15）、
     **60/155 超差**、rc=3；加上被排除的控制骨那 27 个样本正好是第一次报的 87/186。
6. 12/12 样机逐字节复现（票 23 的普查）仍然成立（12 份 `cmp=identical`，含 `single-leg-ik … b8232d8c…`）。
7. `git status --short` 只列本期文件；`git diff --numstat` 见报告。

### 零开销披露（ADR-0010；MUST 4 的「逐类说清 + 机器判据」）

产物里除骨键之外只多了**一类**东西：**IK 记录**（帧 0 一条 off + 源动作自己那几帧的 on → off；帧号与
记录数不变）。消费者**不解算它**会发生什么：

* 消费者**按 VMD 规范解释**它（MMD / mmd_tools 都解释；ADR-0004 的 2026-09-28 补记在真 MMD 上验过
  「帧 0 打 IK-off 键」可用）⇒ 模型自带 IK 一次都不解算，折进键里的姿态被原样播出来。**这是预期的路**。
* 消费者**完全不解算 IK 段**（= 模型自带 IK 全程活着；`internal_ik --pmx_ik on` 那条路）：把产物的 IK 段
  整段删掉再重放，**源动作里 IK 本来就开着**的 15 帧上踝位置差 **1.41512958e-04**（折叠是不动点），
  **源里关着**的 16 帧上差 **0.662622496**（那几帧上没有可折的 IK 解，on/off 记录在那些帧上是**承重的**）。
* 形态键 / 相机键：原样不动（折叠不碰它们）；`.ikgraph` 不进导出面（票 08 已钉）。
* 机器判据：`tests/test_10_whole_motion_fold.py::PureFkDisclosureTest`（一绿一红两条断言，上面两个数字）。

### 票 08 的四处判据被本票改写（理由逐条写进用例 docstring；需要 tech lead 追认）

* `TakeoverBoundaryTest` 稀疏那条：判据从「**键记录**只有帧 12 变」升级成「**姿势**只有帧 12 变」
  —— 键层面现在整段稠密重写，而票 08 那版判据恰好**掩盖**了整段的姿势漂移（0.564 单位 / 94.67 度）；
* `DirtyMarkIsLoadBearingTest` 的单帧绿控：同上（姿势层面）；
* `ModelOwnIkTest.test_a_taken_over_frame_that_the_models_own_ik_drives_gets_an_ik_off_key`：让位从
  「只让接管帧」扩到**整段**（票 08 的 Q2/Q5 明确把这条移交给票 10）；
* `ModelOwnIkTest.test_a_taken_over_frame_that_is_already_ik_off_leaves_the_ik_section_alone`：改用
  `ik-toggle-off-nocam.vmd`（源动作**整段**关着）—— 那样 IK 段才真的一个字节都不动；票 08 的逐帧让位
  那条路仍然可达（`--pmx_ik_fold off`）并被用例覆盖。

### 规模账（裁决 2：稠密范围先保持，但要把增长写清并交给票 11 量）

稠密折叠的代价是**线性**的：每条链上每根**链节骨**都要在 `[0..max_frame]` 上落键，一个骨键 111 字节
（4 字节名长 + 15 名字节 + 4 帧号 + 4 + 4x4 平移 + 4x4 旋转 + 64 插值块），所以
**约等于（链节骨数）x（帧数）x 111 字节**。本票的样机（2 根链节骨 x 31 帧）是 569 -> 7451 字节；
换成真实采集（一条腿一条链 ~6 根骨 x 519 帧）就是 **~0.6 MB 量级**。这是**体积**代价、不是正确性代价：
收窄到「被改动键所在区间」保证不变（区间外采样不变），但会引入「区间边界的插值形状」这个新失效面。
⇒ **登记给票 11（它本来就要在真资产上跑真动作）：在真采集上量一次产物体积与写入耗时，再决定收不收窄。**

### 没做成 / 没证到（如实登记）

1. **消费者完全忽略 IK 段时，源里 IK 关着的那 16 帧上姿势会变**（上面已量出 0.662622496）。要让那份产物
   对这类消费者也站得住，还得把 **IK 骨自己的键**改写成「目标 = 末端当前位置」（让重解成为不动点）——
   那是改用户的 IK 骨动画，本票没做。**tech lead 裁决 1：不做**（完全忽略 IK 段的不是消费者：
MMD 与 mmd_tools 都解释 IK 段，「按规范解释 ⇒ 一次都不解算」已经满足 ADR-0010；为迁就一个不解释
IK 段的读取器去改用户 IK 骨自己的动画，会同时动作者写下的动画、破坏「未触碰的数据逐字节交还」）
⇒ 这 0.662622496 作为**诚实的边界披露**钉在 PureFkDisclosureTest 里。
2. 只保证**整数帧**：折叠是逐帧稠密写，子帧插值形状由右邻键的曲线决定（VMD 是整数帧时间轴，CONTEXT.md）。
   我没有做子帧判据。
3. 折叠只动**链节骨**的键；子树里其他骨的键不动（由「未接管帧姿势逐帧相等」+「链外的骨逐字节相同」覆盖）。
4. `--frames all` 需要 `--motion`：约束图**不记**动作长度（没有往 `mmdm.ik.constraint-graph/1` 里加字段，
   避免动票 08 的图格式）。凭猜标到末帧之后会让塌陷在常数外推的姿态上解算，所以宁可拒绝。
5. Blender 侧的 `左足ＩＫ`（模型自带 IK 的**控制骨**）形变矩阵在 mmd_tools 与 MMD 之间差 **5.778e-04**
   （**源动作上同值**，属既存差异，不是本票引入的）⇒ 验收里用 `--exclude-bone 左足ＩＫ` 排除它；
   不排除时 27 个样本超差、全部是这一根骨，报告里两组数字都给了。
6. `bake`（票 06）仍然按它自己的路径写「帧 0 IK-off + 稠密 IK/付与骨」；本票**没有**把 collapse 与 bake
   的折叠实现并成一份（bake 的输入是求值+物理的整段结果，collapse 的输入是源动作 + 解算结果）。

### 复核与裁决（tech lead，并入 master `a89a967` 时）

票 10 已并入 master `a89a967`（集成后 `Ran 713 tests` / `OK (skipped=5)`，skip 未增）。tech lead 独立复核：
整段闭环 + PMX 只读自跑通过；Blender + mmd_tools **跑了三次**（下面那张表）。四条裁决：

1. **「消费者完全不解算 IK 段」不做成绿**（不改写 IK 骨键）—— 保持现状，把 `0.662622496` 作为诚实的边界披露。
2. **折叠的稠密范围先保持**，但把规模随真实动作的增长写清（见上面「规模账」）并登记成
   **票 11 要在真资产上量一次**的项。
3. **`--pmx_ik_fold off` 留在 CLI，但 help 必须点名它在哪种配置下才是反证** ★ 已改 ★（help + 本文件 +
   新用例 `CounterProofIsSparseOnlyTest` 两侧都钉住）。
4. **票 08 那四处判据改写追认**（两处收紧 + 一处票 08 自己移交 + 一处换样机）。

tech lead 撞到过一个**值得记下来的坑**（他自己判定为用法问题、不是实现问题）：

| 他跑的产物 | Blender + mmd_tools 结果 |
|---|---|
| 图里**有** `--frames all`、`--pmx_ik_fold off` | 与 fold on **逐字节同结果**（只差文件名与耗时）⇒ **分辨不出来** |
| 图里**只有帧 12** 被接管、fold **on**（默认） | 155 样本、worst deformation 4.168e-07、0 超差 ⇒ rc=0 |
| 图里**只有帧 12** 被接管、`--pmx_ik_fold off` | 155 样本、worst 1.336e+00（`左つま先` @ frame 15）、60/155 超差 ⇒ rc=3 |

（60 + 27（`左足ＩＫ` 的既存差）= 87 —— 与第一次报的 87/186 对得上，所以那份反证是真的。）
⇒ 这条区别写进了 help：**回归这条反证必须拿「只接管几帧」的图**。

#### 同一次复核里抓到的第二个真缺陷（已修 + 已加会失败的路径）

`tools/blender_motion_check.bat` 里的
`echo [INFO] compare (world matrices -> deformation matrices, tolerance %TOL%)` 的 `>` 被 cmd.exe 当成
**重定向**：调用者的目录里冒出未跟踪文件 `deformation`（60 字节 = 那行被吞掉的文字），而那行 compare
消息**一个字都没进日志**。修法：改成 `... world matrices to deformation matrices ...`，并在上面留一行
rem 说明**故意不写箭头**（免得下一个人改回去）。

判据 `tests/test_10_whole_motion_fold.py::HarnessBatchHygieneTest`（**不需要 Blender**：用真实 cmd.exe
逐条执行 bat 里的 echo 行 + 整只 bat 在临时 cwd 里跑一遍）：

* 每条 echo 行的**文本真的出现在输出里**（`1>&2` 白名单剥离后比对）；
* 跑完**调用者目录的文件集合不许变**（重定向的硬症状）；
* compare 那行**必须带容差数字**（`TOL=1e-4` 渲染后断言含 `tolerance 1e-4`）；
* 文本层面把每个 `--out/--output` 的落点钉在 `%WORK%` 下。

反证三次原始输出：把 `->` 放回去 ⇒ 三条用例同时红（`TEXT LOST` / compare 横幅 0 条 / 调用者目录里出现
`deformation`）⇒ 改回 `to` ⇒ 4 条全绿。顺带记下两个调用坑：从 Python 调 cmd，**字符串形式**是逐字传递
（argv 列表会把行里的双引号转义成反斜杠 + 引号，cmd 原样打出来）；而调这只 bat 要用 **argv 列表**形式
（字符串 + 引号会被 cmd 的引号规则弄坏：`The filename, directory name, or volume label syntax is incorrect.`）。

#### 仍未做（登记，不在本票范围）

* 「没做成 / 没证到」里的 1（已裁决不做）、2（子帧）、3、4、5、6。
* 真资产上的产物体积 / 写入耗时（**票 11**）。
