# 32: ADR-0007 的后半 —— 交互上下文（invoke）与内存内编辑算子面

**What to build:** 把 ADR-0007 预留的那个槽位填上：让 **GUI 能在内存里驱动算子**编辑动作，
而算子的 `execute`（无头/CLI）与 `invoke`（交互会话）**共用同一份核心实现**。

**Status:** ready-for-agent（★ **先报设计，后动手** ★）

**发现于**：票 16。它的票面第 4 条「拖拽结果通过算子写回」在当前代码上**无路可走**，证据：
* `src/operators/registry.h:38` `struct InteractionContext;` —— **只有前向声明**；
* `:56` `std::function<OperatorResult(const Params&, InteractionContext&)> invoke;` —— 注释写明「**本票只预留槽位**」（票 07）；
* 全仓**没有一个算子实现 `invoke`**；
* 16 个注册算子里**没有一个**接受骨骼姿态/变换参数，也**没有一个**会往 Motion 里写编辑数据
  （`fk_to_ik` 故意没有 `--output`；`ik_takeover` 不碰动作；`collapse`/`bake`/`export_abc` 是**从求值结果重新生成**，
  给不出「未触碰的帧逐位不变」；`camera_dump --rewrite` 只重写相机段）；
* `Operator::execute` 的签名只有 `(const Params&)` —— **字符串参数，没有场景**。
⇒ 「GUI 内存里的场景 → 算子 → 改回来」这条路**在今天的算子 API 上不存在**；GUI 唯一能走的形状是 CLI 那种"文件进/文件出"。
而 ADR-0007 的代价那行写得很清楚：**「算子层必须提前设计，不能『先写 GUI 再抽 API』」**。

**Blocked by:** None（但它是票 17/18/19 的前置）

## ★ 第一步（硬要求）：先把设计报 tech lead，再动手 ★
用 `send_message` 给父 agent 一份**短信**（不写代码）：
1. `InteractionContext` 的字段与所有权（谁拥有 Scene/Motion？会话期谁持有它？选择状态放哪？）；
2. 编辑算子的 **API 面**：名字、参数、语义（含"插入或替换 (帧,骨) 的键，其余键/轨道/记录序原样"）；
3. **`file_record`（票 25 的源文件记录序）在"新插入的键"上取什么值、写出时怎么摆** —— 这是本票最容易出错的地方，
   必须给出确切规则（并与票 23/25 的"整文件读→写逐字节相同"共存：**插入过的动作**与**没插入过的动作**各自的可证性质是什么）；
4. `execute` 与 `invoke` **怎么共用同一份核心函数**（一条实现，两条入口）；
5. 编辑记录（journal）的**缝**：本票只提供"记录一次编辑"的**钩子/接口**，**撤销栈的策略属于票 17**，别在这里实现它。
**等 tech lead 回话再写代码。**

## 要做的事（设计被批准之后）
- [ ] 定义 `InteractionContext`（内存内会话）并让它能被算子拿到；**不破坏** `execute` 现有语义与 CLI 行为。
- [ ] 写键/删键算子（名字按设计）：**插入或替换**某骨在某帧的一个键；其余键、其余轨道、扁平记录顺序**原样保留**；
      两次同样输入**逐位相同**（幂等）；不碰任何别的段。
- [ ] `invoke` 与 `execute` 走**同一份核心函数**（判据：同一组编辑，两条入口产出的动作**逐位相同**）。
- [ ] 求值可见：编辑后重新求值，那一帧那根骨的姿态**真的变了**（给帧号 + 骨名 + 前后指纹）。
- [ ] 拒绝要**点名**（未知骨、越界帧、既没 translate 也没 rotate、参数组合无效果…），**rc 纪律**：拒绝 ⇒ rc=2。
- [ ] **不许**弄红：全量（带 Qt）`Ran ≥887 + 你新增` / `OK` / `[SKIP-CENSUS] 0 条`；
      `test_23`/`test_25`（VMD 键序与逐字节往返）、`test_08*`、`test_10`、`test_24`（相机）、`test_12_key_order` 全绿。

## 反证（都要：先红 → 还原 → 绿，源码级记得 `touch` 再重建）
1. 让写键**重排**扁平记录顺序（或丢掉相邻键的原字节）⇒ 「其余键逐位不变」那条**必须红**；
2. 让 `invoke` **另写一份实现**（或读另一个来源）⇒ 「execute == invoke 逐位相同」那条**必须红**；
3. 让"插入"变成"整段重写"⇒ 「未触碰的帧逐位不变」**必须红**；
4. 让未知骨**静默跳过**⇒ 点名拒绝那条**必须红**。

## 边界
**拥有**：`src/operators/**`（新算子 + 注册）、`src/eval/`（**新文件**；不修改既有文件）、
`src/core/scene.h`（**只在必要且只许追加**；**不改变**任何现有字段的含义 —— 要改就**先报我**）、
`tests/test_32_*.py`（新；必要时别的**新**模块）、`docs/build/`（只许追加）、`.scratch/gui-motion-editing/issues/32-*.md`。
**不许碰**：`src/gui/**`（票 16 正在改）、`src/io/**`、`src/cli/**`、`src/bake/**`、`src/physics/**`、`src/report/**`、
`src/eval/` 里**已存在**的文件、`cmake/**`、顶层 `CMakeLists.txt`、`tools/**`、`tests/run_all.py`、
`tests/test_run_all_stale_guard.py`、`tests/ground_truth.py`、`tests/oracle_common.py`、
**`assets/**`（一个字节都不许改）**、`profiles/**`、`docs/adr/**`、`docs/agents/**`、`AGENTS.md`、
`THIRD_PARTY_NOTICES`、`licenses/**`、别人的票面与别人的用例。

## 为什么它自己是一张票
票 16/17/18/19 **都要内存内编辑**：16 要写回、17 要撤销、18 要打键删键、19 要在 GUI 里抓 IK。
把它埋进其中任何一张票，都会让那一票同时承担"改架构"和"做功能"两件事，而且**违反 ADR-0007 的"提前设计"**。
---

# 实施记录（票 32，分支 impl/t32-invoke-half，一个提交）

（本记录与代码在**同一个提交**里：提交的 sha 写在给 tech lead 的报告里，票面不写死——写死会让票面与提交互相指认。）

## 1. 做了什么（文件清单）

**D1 的搬迁**（tech lead 批准 (B)：「编码 + 与源字节逐字节比」这一步抽成两条写路径共用的一份判定）
* 新 `src/eval/vmd_draft.h`(110) + `src/eval/vmd_draft.cpp`(236)：`DraftBoneKey` / `BoneKeyGroup` /
  `kAppendedOrder` / `kGroupedOrderBase` / `draft_order_for_insert` / `DraftMorphKey` /
  `VmdDraft::to_vmd_file` / `to_vmd_curve` / `draft_from_motion` / `first_difference` —— **逐字搬**；
  新增 `reproduce_motion(draft, source_bytes)`（= 编码 + 与源字节比 + 首差 + 把重编码时的 warn 收集起来交回调用方，
  collapse 那两段文本仍由 collapse 自己说）。
* `src/eval/collapse_operator.cpp`：git numstat **−220 / +9**（`#include "eval/vmd_draft.h"` + 2 行注释 + 6 行基线调用）。
  **没有留下任何定义副本**（`VmdDraft draft_from_motion` / `draft_order_for_insert` / `VmdDraft::to_vmd_file` /
  `to_vmd_curve` 的定义都只在 vmd_draft.cpp 里）；`read_binary_file` 仍留在 collapse 本地（它不属于这次搬迁）。

**算子面**（ADR-0007 的 invoke 槽位 + 内存内编辑）
* `src/operators/interaction_context.h`(84, 新)：`BoneSelection` / `BoneKeyEditKind{Set,Delete}` / `BoneKeyEdit` /
  `BoneKeyEditRecord`（`had_key / inserted / replaced / removed / changed / before / after`，before/after 是完整的
  `BoneKeyframe` 副本，撤销栈要的东西**一次性给足**）/ `EditJournal`（**只有一个** `record()` 虚函数 = 钩子）/
  `InteractionContext{ Scene* scene; std::size_t active_model; FrameIndex frame; EditJournal* journal; const BoneSelection* selection; }`
  （Scene 由**宿主**持有；算子不拥有任何东西）。
* `src/eval/motion_edit.h`(54) + `src/eval/motion_edit.cpp`(288, 新)：核心 `apply_bone_key_edit(ctx, kind, edit)`。
* `src/eval/motion_edit_operator.cpp`(486, 新)：`motion_set_key` / `motion_delete_key` 两个算子；`execute`（文件进/文件出）
  与 `invoke`（宿主会话）都调**唯一**那一次 `apply_bone_key_edit(ctx, kind, edit)`。
* `src/operators/registry.h`(+25) / `registry.cpp`(+58/−22)：**追加** `InvokeStatus{Ok,UnknownOperator,InvalidParams,
  FlagScopeRefused,NoInvoke}` 与 `run_operator_invoke(name, params, InteractionContext&, OperatorResult&, std::string*)`；
  把 `run_operator` 的三段判定（UnknownOperator → validate_params → flag_scope_error）抽成共享的匿名函数
  `fill_unknown_operator` / `check_params_and_flags`，**文本一字未动** ⇒ `execute`/CLI 的 rc 行为逐字节不变
  （`registry.h:95-101`、`main.cpp:139-155` 的 switch 仍然没有 default）。
* `src/operators/CMakeLists.txt`(+16)：D3 的 C++ 单测目标 `motion_edit_invoke_identity_test`（`/WHOLEARCHIVE` 那套，
  与票 12 的 `motion_sampler_key_order_test` 同一个形状）。
* 用例：`tests/test_32_motion_edit.py`(547) / `tests/test_32_invoke_identity.py`(71) / `tests/test_32_invoke_identity.cpp`(303)。

**一处经 tech lead 批准的越界**：`tests/run_all.py` (+17/−5) —— 把新 exe 登记进 `SOURCE_DIR_OWNERS`，
并在同一块注释里写明**为什么一个测试二进制也进这张表**。依据三处：表自己的注释（`run_all.py:84-88`
「谁让某个二进制的构建图多出一个 src/<dir>，谁就在这张表里做一次有意识的决定」）、守卫本身
（`test_run_all_stale_guard.py:481-508` 按构建图**不多不少**逐 exe 对账）、**票 12 的先例**
（`motion_sampler_key_order_test.exe` 已经在 core/eval/io/operators/physics 五个 owner 里躺着，形状一模一样）。
tech lead 2026-09-29 明确裁决**接受**，并否决了两条备选：(a) 把 exe 输出改到 `build/t32/` 让守卫看不见 ——
那是**躲守卫**（守卫只扫 build/ 顶层）；(b) 把判据改成一个 `*_selftest` 算子 —— 那会把「两条入口」放进
**同一个进程**里对账，而 D3 的全部价值恰恰是**两个进程各产一份字节**。

## 2. 裁决逐条落实

### D1（批准 (B)）
搬迁的**证据**见第 3 节（before/after 逐条）。额外一条：`collapse_operator.cpp` 里那两段**文本**一字未动
（`cannot re-encode the source motion: ` / `re_encoded=… source=… identical=true …` / 首差那段），
所以 `collapse.baseline` 那条日志行的**形状**与搬迁前一模一样。

### D2 = R1（**取代票面 line 37 的「拒绝 ⇒ rc=2」**）
票面 line 37 那句「拒绝 ⇒ 点名…**rc 纪律**：拒绝 ⇒ rc=2」是**写错了**，本票按 R1 执行，**不静默改那一行**：
* **rc=2** 只由运行器的三段判定产生（UnknownOperator / InvalidParams / FlagScopeRefused，`registry.h:95-101`，
  `src/cli/main.cpp:139-155` 的 switch 没有 default）。本票落在这一类的只有两处，都是**与场景无关**的：
  `--bone`/`--frame` 缺失（参数表 required=true）与「`--translation` 和 `--rotation` 都没给」（flag 适用域，
  `motion_set_key_flag_scope_error` 是纯函数、入口无关，`registry.h:45-53`）。
* **其余全部是算子级 `fail()` = rc=1**，并且文本里必须出现「什么都没做 / nothing was written / refusing instead」，
  用例同时断言**产物不存在**。这一类共 **8 条**（都是场景相关的）：未知骨（点名骨名 + 模型名 + 骨数 + 前 16 个骨名）、
  帧越界（点名帧与 `[0, max_frame]`）、删键时该帧没有键（点名该轨键数 + 上下最近的帧）、
  同一 (骨,帧) 有 ≥2 条记录（点名两条记录的 file_record，因为 `locate_span` 会静默取后一条）、
  四元数退化（点名 ‖q‖ 与阈值 1e-6）、载体不可复现（点名首差字节）、invoke 收到 `--output`（点名它会被静默忽略）、
  模型索引越界。
* 为什么 R1 不是「放宽」：`test_11_cli_closure.py:287-330` 已经把「算子级 fail() ⇒ rc=1」钉死；rc=2 是**运行器**的话，
  不是算子的。把场景相关的拒绝算成 rc=2 会让「参数压根不合法」与「场景里做不到」混成一个数。

### D3（批准：C++ 单测 + 目标声明在 `src/operators/CMakeLists.txt`）
* `tests/test_32_invoke_identity.cpp`（303 行，**26 条检查**，argv 12 个参数）：① execute 跑过 ② 产物存在且**正好 +111 字节**
  ③ 两个实例、`active_model = 1`（**故意不是 0**）④ invoke 跑过 ⑤ **execute 的字节 == invoke 会话的字节（逐位）**
  ⑥ 另一个实例一个字节没动 ⑦ journal **恰好一条**且 `model=1 inserted changed file_record=-1`
  ⑧ 同一条编辑再来一次 = no-op（journal 仍是 1、字节不变）⑨ **同一条轨上两次插入**：两条新键在文件里必须
  **按帧号先后**（锚规则的组内顺序，见反证 #6）⑩ 那次撤销跑过且状态回到「只插过一条」
  ⑪ invoke 拒绝 `--output` 且**不留文件** ⑫ 未知骨点名拒绝 ⑬ insert 后 delete 回到**源文件逐字节**
  ⑭ 删键上两条入口也逐位相同。
* 驱动：`tests/test_32_invoke_identity.py` —— 二进制**缺了就算失败**（照 `test_12_key_order.py`），失败信息带构建命令；
  断言 `（比率数字按政策移除） 检查通过`（**删掉一条检查也要红**）。跑两份：单腿 IK 样机 + 真资产 那份第三方动作见证。
* 这里是**唯一**能证「两条入口逐位相同」的地方：CLI 只走 execute，Python 的 `invoke_operator` 是
  `NotImplementedError`（`src/cli/embedded_python.cpp:313-324`），GUI 的会话是别人的。见上文越界那一节。

### D4（`--frame ∈ [0, motion.max_frame]`）
* 核心**不重算** `max_frame`（VMD 没有这个字段，它是键帧的最大值；重算它会连带改会话的时间轴，那是第二件事）。
* 过期的 `max_frame` **大声报**：`motion_edit.stale_max_frame: the motion's keys now end at frame %d but
  Motion::max_frame is still %d … The session (tickets 16/17/20) must recompute max_frame / the timeline end after a
  deletion; reading the written file back gives the true value`（只在「真最大键帧 ≥ max_frame」时打，且只在**删除**之后可能触发）。
* **交接项（hand-off）**：票 16/17/20 的会话在删键之后必须重算 `max_frame`/时间轴末端。这一条按 tech lead 要求
  **记在这里**，不偷偷修 `src/core/scene.h`。

### D5 四元数政策（tech lead 批准为**有意**决定）
* ‖q‖ < 1e-6 ⇒ **点名拒绝**（rc=1，不猜用户想要哪个旋转）；
* |‖q‖ − 1| > 1e-3 ⇒ **点名 WARN**，但**不归一化**（写进去的就是用户给的那个四元数）；
* 真值状态：**没有 MMD 真值**可对（MMD 自己不做这件事）。这是**有意识的决定**：宁可把「用户给的不是单位四元数」
  这件事说出来，也不要静默改他的数。

### D6 已知边界：新插入键的「物理演算後」位
* `vmd_reader.cpp:779`（nanoem 也这样）里那个「每键的物理关」位**没有被内部表示承载**
  （`vmd.physics_flag_not_exposed` WARN 在每次载入真资产时都会打）。所以**新插入的键**写出时该位取**规范编码的 0**
  ⇒ 一个「关物理」的旧键旁边插入的新键会**开着物理**。注册为**已知边界**（本票修不了：要么给 `BoneKeyframe` 加字段
  = 动 `src/core/scene.h`，要么改读侧）。交接：真在意这条就单独开一张票（读侧 + 内部字段 + 写侧一起动）。

### D7 journal 钩子的「恰好一次」必须有牙
* `apply_bone_key_edit` 只在 **`out.changed == true`** 时调一次 `ctx.journal->record(out.record)` ⇒
  「一次真的改动 = 恰好一条记录」「no-op / 被拒绝 = 一条都没有」。
* 牙口：反证 #7（把条件去掉 ⇒ `the repeat did NOT call the journal (records=2)` 红）。
* 本票**只提供钩子**；撤销栈、合并、批处理都是票 17 的事（`EditJournal` 就一个虚函数，`before/after` 给足）。

## 3. D1 的 before/after 逐条（原始输出）

命令（两条链；`build/t32verify/before/` 是搬迁**前**的产物，`after/` 是**搬完再用同一份构建重建**的）：

    collapse --model 那份第三方模型见证 --motion 那份第三方动作见证 --output …            # 不带 --bindings
    fk_to_ik --model 那份第三方模型见证 --chain 左腕,左ひじ --end 左手首 --bindings arm.ikgraph
    ik_takeover --model 那份第三方模型见证 --bindings arm.ikgraph --motion 那份第三方动作见证 --frames all
    collapse --model 那份第三方模型见证 --motion 那份第三方动作见证 --bindings arm.ikgraph --output …

**A. 那份第三方动作见证（（数量按政策移除） / （数量按政策移除）骨键 / （体积数字按政策移除））**

    rc=0
    [cmp] 那份第三方动作见证 产物 == 源文件（逐字节）
    bytes=（体积数字按政策移除）
    （摘要值按政策移除） *build/t32verify/after/那份第三方动作见证.collapse.vmd
    （摘要值按政策移除） *build/t32verify/before/那份第三方动作见证.collapse.vmd

**B. 臂链（左腕,左ひじ / 左手首，整段（帧数按政策移除）全部接管）**

    [cmp] 臂链 ikgraph == 搬迁前（逐字节）
    [cmp] 臂链产物 == 搬迁前（逐字节）
    bytes=（体积数字按政策移除）
    [INFO] collapse.baseline: re_encoded=（体积数字按政策移除） bytes source=（体积数字按政策移除） bytes identical=true (the untouched frames are the source file's own bytes -- verified, not assumed)
    [INFO] collapse.selfcheck: frames=（数量按政策移除） samples=（数量按政策移除） max_position_error=（数字按政策移除） max_rotation_error=（数字按政策移除） (… 容差不变)
    [INFO] collapse.output: path=build/t32verify/after/arm.collapse.vmd bytes=（体积数字按政策移除） (source=（体积数字按政策移除） bytes, difference=+（体积数字按政策移除）) bone_keys=（数量按政策移除） morph_keys=（数量按政策移除） camera_keys=0 ik_frames=0 pmx_ik_fold=on
    (无差)                       # 搬迁前/后的整份 collapse 日志，只归一化 before/after 路径之后，逐行相同
    ef16001155ae2dcf48ef0cc7ba237b5b21fadc40fe951df4b7b18f4c7c83b011 *build/t32verify/after/arm.collapse.vmd
    ef16001155ae2dcf48ef0cc7ba237b5b21fadc40fe951df4b7b18f4c7c83b011 *build/t32verify/before/arm.collapse.vmd

⇒ 产物体积（按政策移除）、sha256 不变、自检两条**逐位相同**（两个误差数按政策移除）、基线行逐字相同。

**C. 腿链（左足,左ひざ / 左足首）—— 拒绝（票 31 的 `collapse.fold_boundary`）**

    [cmp] 腿链 ikgraph == 搬迁前（逐字节）
    leg collapse rc=1（期望 1）
    [ok] 被拒绝的运行没有留下产物
    （搬迁前/后的 leg.collapse.log：4869 字节，sha256 6d6fa9f1bf16b80c… 两边**逐字节相同**，只归一化 before/after 路径）
    [FAIL] collapse.fold_boundary: the model's own IK drives bones OUTSIDE the chain this graph folds, so a PURE FK product cannot reproduce the source pose. 1 IK bone(s) intersect the chain but rotate bones the fold never writes: '左つま先ＩＫ' (index 8) rotates outside the chain ['左足首' (index 98)] and drags ['左足首' (index 98),'左つま先' (index 99),'左足首D' (index 248),'左足先EX' (index 249)] which no key can carry. WHY: …（全文与搬迁前相同）

**一个测量工具上的坑**（写下来给下一个人）：在这台机器的 git-bash 里
`diff <(sed 's#before#after#' a.log) b.log` 会把**每一行**都报成不同（msys 的管道文本模式），
而同一对文件用 Python 按字节比是**完全相同**。所以这条证据是**用 Python 按字节 + sha256** 比的，不是用 `diff` 比的。

## 4. 载体自检实测表（16 行）——「谁被拒、为什么」

跑法：`mmdm motion_set_key --model <配对 pmx> --motion <这份 vmd> --bone <该文件第一条骨记录的名字> --frame 0 --rotation 0,0,0,1 --output …`
（`cam-authored*.vmd` 骨段为空 ⇒ 借一个模型里有的名字，反正载体自检在骨名判定**之前**）。

| # | 文件 | 规模 | rc | 判定 | 证据行 |
|---|---|---|---|---|---|
| 1 | fixtures/append-chain.vmd | 小 | 0 | 可编辑 | `motion_edit.carrier: … identical=true` |
| 2 | fixtures/append-translate.vmd | 小 | 0 | 可编辑 | 同上 |
| 3 | fixtures/chain-hang.vmd | 小 | 0 | 可编辑 | 同上 |
| 4 | fixtures/collision-pair.vmd | 小 | 0 | 可编辑 | 同上 |
| 5 | fixtures/deform-after-physics.vmd | 小 | 0 | 可编辑 | 同上 |
| 6 | fixtures/pendulum-free.vmd | 小 | 0 | 可编辑 | 同上 |
| 7 | fixtures/pendulum-tilt.vmd | 小 | 0 | 可编辑 | 同上 |
| 8 | fixtures/pmx21-soft-body.vmd | 小 | 0 | 可编辑 | 同上 |
| 9 | fixtures/sdef-skin.vmd | 小 | 0 | 可编辑 | 同上 |
| 10 | fixtures/single-body-drop.vmd | 小 | 0 | 可编辑 | 同上 |
| 11 | fixtures/single-joint-pendulum.vmd | 小 | 0 | 可编辑 | 同上 |
| 12 | fixtures/single-leg-ik.vmd | 小 | 0 | 可编辑 | 同上 |
| （数字按政策移除） | （仓库外的第三方见证现场） | （体积数字按政策移除） / （数量按政策移除） / （数量按政策移除） | （数字按政策移除） | 可编辑（0.（数量按政策移除）） | `re_encoded=（体积数字按政策移除） source=（体积数字按政策移除） identical=true` |
| （数字按政策移除） | （仓库外的第三方见证现场） | （体积数字按政策移除） / （数量按政策移除） / （数量按政策移除） | （数字按政策移除） | 可编辑（1.（数量按政策移除）） | `identical=true` |
| 15 | ground/collect2/cam-authored.vmd | 416 字节 / **0 条骨记录** | **1** | **拒绝**：带**灯光段 + 自阴影段**（内部 Motion 没有这两个通道） | `motion_edit.source_not_reproducible: … 416 bytes … first difference is at byte 367` |
| 16 | ground/collect2/cam-authored-2.vmd | 444 字节 / 0 条骨记录 | **1** | **拒绝**：同上 | `… first difference is at byte 184` |

**为什么是被拒的那两份**：`src/core/scene.h` 的 `Motion` 只承载 骨/形态/相机/IK（+ 版本与模型名字段），
灯光段与自阴影段**没有通道**；重编码必然丢掉它们 ⇒ 与源字节不同 ⇒ 首差正好落在相机段之后的灯光段计数处
（416 字节那份的首差 = byte 367；444 那份 = byte 184）。这两份正是**相机产物**（模型名残串 "on Data"、
`light=1` `self-shadow=1`，与票 24 的读数一致），而且它们**骨段为空** —— 拿它们当"可编辑动作"本来也没有意义，
但「拒绝而不是静默丢段」这件事必须有牙（反证 #8）。

⇒ **「可编辑域 == collapse 可复现域」这句口号现在有表支撑**（16/16 行都是实测；被拒的两份与 collapse 拒的是同一批文件、
同一句判定 `…source_not_reproducible`）。这张表同时是**可执行的**：`tests/test_32_motion_edit.py::CarrierTableTest`
把这 16 行钉住了（12 份样机 + 2 份真资产 = ACCEPT；两份 cam-authored* = REFUSE + 首差偏移），谁改了可编辑域，那一批就红。

## 5. 规模账（那份第三方烘焙见证，（数量按政策移除））

一次「编辑 + 写出」（帧 0 上替换骨 `L_belt_0_1` 的一条键；该轨本来就有帧 0 的键 ⇒ 是替换，产物字节数与源相同）：

| 项 | 值 |
|---|---|
| 墙钟（进程级，5 次） | 1.340 / 1.370 / 1.125 / 1.223 / 1.415 s ⇒ **中位 1.340 s** |
| 峰值 RSS（50 ms 采样，5 次） | 112.4 / 114.1 / 117.9 / 122.1 / 120.1 MiB ⇒ **中位 117.9 MiB** |
| 产物 | 13691929 字节（= 源，替换不改变长度） |

## 6. 记录摆放规则（**实现的确切规则**）

`draft_from_motion(model, camera, unkeyed)` 两个分支：
* `UnkeyedPlacement::Grouped`（**默认**，collapse 的基线用）：票 25 的老规则 —— 每条记录按 `file_record` 落槽，
  没有槽的（`file_record < 0`）按轨道分组追加。**逐字未改**。
* `UnkeyedPlacement::Anchored`（编辑算子写出时用）：**两趟** ——
  1. 源文件来的键（`file_record >= 0`）**按它自己的槽位**摆回源文件的扁平记录序；
  2. `file_record < 0` 的键（= 这次会话里新插入的、还没写进任何文件的）**按帧号升序**逐条喂给**同一个**
     `draft_order_for_insert(prev_order, next_order, …)`：同一条轨上取「前一条的 order」，没有前一条就取
     「后一条的 order − 1」，该轨一条源键都没有就取 `kAppendedOrder`（`1<<40`）；
  3. 最后对整个骨段做一次 `stable_sort(order)` ⇒ 同一个锚组里的新键保持**帧号升序**（反证 #6 的牙口），
     不同组的先后由它们各自的锚点决定（等价于「插在文件里那条相邻记录之后」）。

**实测的槽位**：那份第三方动作见证 里左腕的键在帧 0 与 20，往帧 10 插一条 ⇒ 新记录落在**扁平下标 61**（左腕@0 是下标 60），
文件（体积数字按政策移除）→（体积数字按政策移除）字节（+111），**其余（数量按政策移除）条记录逐字节不变且顺序不变**，骨段之外的段逐字节不变。

**可证性质**（用例就是这几条，见第 8 节）：
* 没插入过的动作：`draft_from_motion(..., Grouped)` 的字节 == 源文件（票 25 的整文件逐字节往返）；
* 插入过的动作：**除被点名的那条记录之外，其余每一条记录仍是源文件自己的字节、且扁平记录顺序不变**；
  文件长度正好 ±111 字节/条（插入/删除），骨段之外的段**逐字节不变**；
* 插入再删除 ⇒ **逐字节回到源文件**（那份第三方动作见证 （体积数字按政策移除）那条就是这条判据）。

## 7. rc 表与点名文本（两个算子）

| 输入 | rc | 出处 | 文本要点 |
|---|---|---|---|
| 未知算子 | 2 | 运行器 UnknownOperator | `unknown operator: …` |
| `--bone` 缺失 / `--frame` 缺失 | 2 | 参数表 required | `missing required parameter --bone` |
| `--translation` 与 `--rotation` 都没给 | 2 | flag 适用域（纯函数） | `--translation and --rotation were both omitted … The CLI exits 2: rc is the judgement, not 'the run finished'.` |
| `--frame` 不是整数 / 越界 [0, 2^31-1] | 2 | 参数解析 | `--frame must be an integer …` |
| `--translation`/`--rotation` 解析失败 | 2 | 参数解析 | `--translation: …` / `--rotation expects four comma separated numbers …` |
| 未知骨 | 1 | 算子核心 | 点名骨名 + 模型名 + 骨数 + 前 16 个骨名 + `refusing instead of writing a key nothing can reach` |
| 帧越界（> max_frame） | 1 | 算子核心 | `frame N is outside [0, M] … nothing was written` |
| 删键而那帧没键 | 1 | 算子核心 | 点名该轨键数 + 上下最近的帧 + `there is nothing to delete` |
| 同一 (骨,帧) ≥ 2 条记录 | 1 | 算子核心 | 点名两条记录的 file_record + `AMBIGUOUS` + `locate_span` + `nothing was written` |
| 四元数退化（‖q‖<1e-6） | 1 | 算子核心 | 点名 ‖q‖ 与阈值 |
| 载体不可复现（首差） | 1 | 算子 execute | `motion_edit.source_not_reproducible: … first difference is at byte N …` |
| execute 缺 `--model/--motion/--output` | 1 | 算子 execute | 点名缺哪个 |
| invoke 收到 `--model/--motion/--output` | 1 | 算子 invoke | `--output is not accepted by the interactive entry …` |
| 模型索引越界 | 1 | 算子核心 | `model index N is out of range …` |
| 幂等（值已经一样） | 0 | 算子核心 | `WARN …unchanged: … nothing was written and no edit was recorded` |

## 8. 反证（10 条，源码级；先红 → restore + touch → 重建 → 绿）

驱动：`build/t32verify/reverse.py`（每条 = 一处独立破坏 + pristine 还原 + `os.utime` 打时间戳；
**Windows 的 CopyFile 保留 mtime** ⇒ 不 touch 就会「假绿」）+ `build/t32verify/reverse_driver.sh`。
原始输出：`build/logs/t32-rev-<id>-{red,green}-{build,test}.log`。

| # | 破坏 | 目标判据 | 红（原始行） | 绿 |
|---|---|---|---|---|
| 01 | 写侧 Anchored 支退回按轨道分组 | 记录脚本（整文件逐字节） | `FAILED (failures=4)`：`test_insert_keeps_the_flat_record_order…` / `test_insert_slot_is_after…(61)` / `test_insert_then_delete_gives_the_real_source_back` / `test_replace_keeps_a_non_canonical_block…` | `Ran 10 tests … OK` |
| 02 | 替换时清掉 `raw_interpolation` | 「原字节原样带走」 | `FAILED (failures=1)`：`test_replace_keeps_a_non_canonical_block_of_the_edited_record` | `OK` |
| 03 | invoke 改 `models[0]`（换一个来源） | execute == invoke 逐位相同 | `[FAIL] ★ execute's bytes == invoke's session bytes (byte for byte) (left=569 bytes, right=680 bytes, first difference at byte 50)`、`[FAIL] the record says model=1 inserted changed file_record=-1` | `OK` |
| 04 | 插入 = 整段重写（按帧号重排整段） | 未触碰的帧逐位不变 | `FAILED (failures=3)`：`扁平记录顺序被重排…`（整文件字节不等） | `OK` |
| 05 | 未知骨静默跳过 | 点名拒绝 | `AssertionError: 0 != 1 : set-unknown-bone：rc 不对（0）` | `OK` |
| （数字按政策移除） | 同一锚组内按帧号**降序**喂入 | 锚规则的组内顺序 | `[FAIL] the two inserted records sit in FRAME order (15 at position 2, 20 at position 1; whole track: 0 20 15 30)`；那份第三方动作见证：`(10 at position 2, 15 at position 1; whole track: 0 15 10 20 …)` | `OK` |
| 07 | no-op 也调 `journal->record` | 「恰好一次 / 真的改了才有」 | `[FAIL] the repeat did NOT call the journal and did not change a byte (records=2)` | `OK` |
| 08 | 拆掉载体自检 | 「不可复现的源不许写产物」 | `AssertionError: 0 != 1 : cam-authored：rc 不对` + `cam-authored-2`（两份都变成 rc=0 并写了产物） | `OK` |
| 09 | 核心改的是**副本**（第二份场景） | 宿主的会话真的被改了 | `FAILED (failures=2)`（会话字节 != execute 字节） | `OK` |
| 10 | 先写产物再判定 | 「被拒绝的运行不留产物」 | `FAILED (failures=8)`：8 条拒绝用例全部报「留下了产物」 | `OK` |

★ #6 是锚规则**唯一**的牙口（#1/#4 只判「顺序对不对」，不判「同一组内的先后」）；
#2（动字节）与 #1（动顺序）是两个不同的失败模式 ✓；#5（静默跳过）与 #8（拆自检）各是一条独立的路。

**教训一条（反证纪律）**：#6 的第一次实现判的是「整条轨按帧号升序」——**判错了东西**：
那份第三方动作见证 里左腕这条轨**自己**就不是升序的（票 25 记的 （数量按政策移除）这样的轨），于是那条检查在**没被破坏**的树上也会红。
现在只判「新插入的那两条的先后」，而且复现了正确的红（`0 20 15 30`）。**自证不算证据，判错的检查也不算。**

## 9. 全量

命令（带 Qt，与基线同一条）：

    MMDM_QT_ROOT=D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64 cmd //c "tools\test.bat"

    Ran 911 tests in 273.838s
    OK
    [SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
    [SKIP-CENSUS]   0 条：本机所有用例都真的跑了
    [OK] 911 个用例全部通过

* 基线 **887** ⇒ 现在 **911**（票 32 新增 **24**：`test_32_motion_edit` 22 条 + `test_32_invoke_identity` 2 条），
  只能涨、不能降 ✓；skip **0 条**（不许涨）✓。
* D1 点名的几批都在里面跑过且绿：`test_10_whole_motion_fold`、`test_23_vmd_key_order`、`test_25_interleaved_tracks`、
  `test_31_fold_boundary`、`test_12_key_order`、`test_08*`、`test_11_cli_closure`。
* 完整日志：`build/logs/40-full-tests-final.log`（这一批之前的红：`build/logs/10-full-tests.log`，只有 census 一条红，
  就是第 1 节那次越界登记的那条）。

## 10. 没做 / 没证 / 交出去的

* **没做**（按边界）：`src/gui/**`（票 16）、`src/io/**`、`src/cli/**`、`src/core/scene.h`（**没动一个字节**）等一律没碰；
  撤销栈/合并/批处理是票 17；GUI 的写回与时间轴是票 16；抓 IK 是票 19。
* **没证**：① 真实 MMD 的四元数政策（D5：没有真值）；② 「插入过的动作」的整文件逐字节可证性质只有
  「除被点名的记录外其余不变 + 骨段外不变 + 长度 ±111×k」，**不是**「与某个外部工具产出的文件逐字节相同」
  （没有这样的外部真值）；③ 物理位（D6）只测出它取规范 0，没有 MMD 真值；④ 规模只测了 `那份第三方烘焙见证` 一份；
  ⑤ `invoke` 只被 C++ 单测驱动过（GUI 里的真实会话是票 16 的事）。
* **交出去**：D4（`max_frame` 重算 → 票 16/17/20）、D6（物理位 → 单独一张票）、以及下面这条**登记残余**。
* **登记残余（没有偷偷修）**：`collapse_operator.cpp` 的 `write_link_key` 里那份「插键时曲线取右邻 → 左邻 → 默认」
  规则，与 `src/eval/motion_edit.cpp` 的 `fill_inserted_curves` 是**同一条规则的两次实现**。
  搬迁时按 D1 的边界只许「搬 + include」，`write_link_key` 不属于搬迁范围（它是 collapse 的折叠逻辑），
  所以没有合并它们；两处都各自有测试盯着。

## Comments
* 我按 tech lead 的裁决做了**一处越界**（`tests/run_all.py` 的 `SOURCE_DIR_OWNERS` 登记一行 + 理由，见第 1 节末），
  依据是表自己的注释 + 守卫的不多不少对账 + 票 12 的同类先例；被否决的两条备选也记在上面。
* rc 纪律（D2 = R1）**取代**票面 line 37 的「拒绝 ⇒ rc=2」，但那一行**没有**被静默改写（它在上面还原文躺着）。

---

# 补记（tech lead 2026-09-29 复核后要求）：反证 #6 的教训 —— **判据可能判错对象**

反证 #6（同一个锚组里的新键顺序反过来 ⇒ 锚规则的组内顺序必须红）我第一次写成了
「**整条轨**按帧号升序」。**那是判错了东西**：那份第三方动作见证 的 左腕 这条轨**自己**就不是升序的
（票 25 记的 14 条这样的轨之一：…275 285 280 294…），所以那条检查在**没被破坏的树**上也会红 ——
它测的不是「锚规则」，而是「源数据的形状」。改成「**只判新插入的那两条的先后**」之后，
红出来的才是正确的 `0 20 15 30`（15 排在 20 前面 = 组内顺序反了）。

## 与票 16 那个坑是同一个毛病的两张脸

* 票 16（轴取反）：**改动可能无效** —— 在被测的那个数上，那个改动是**恒等变换**，用例照样绿，
  于是"反证"什么都没测。改成"把 x 手柄接到 y 轴"才真的改了行为。
* 票 32 #6（整条轨升序）：**判据可能判错对象** —— 改动是真的（组内顺序确实反了），
  但那条检查判的是**另一件事**（源数据是不是升序），所以它在没被破坏的树上也红、在被破坏的树上照样红，
  **红得没有信息量**。

两句合起来：**反证不只是要"红"，还要红在对的那件事上。** 写判据之前先问一句
「它到底在判什么？我这次改的是不是它判的那个数？」——问不出来就换判据或换改动。
（这句已被 tech lead 写进 `docs/agents/test-disciplines.md` 的「反证必须证明它真的改了被测行为」那一条旁边。）

## 这条补记与票 35 的关系

#6 的修正（只判新插入的那两条）现在活在 `tests/test_32_invoke_identity.cpp` 的
`the two inserted records sit in FRAME order` 那条检查里（26 条检查之一），
票 35 的两侧曲线判据也是按同一把尺子写的：每一条都先断言**判据不是空的**
（右邻 ≠ 左邻 ≠ 默认、源里那条轨真的没有键、目标记录真的不在源文件里），再去判被测的东西。




## tech lead 记账：本票一条用例的**载体**被换过（2026-09-29，由票 37 引起）

tests/test_32_motion_edit.py 的 test_a_key_inserted_into_a_track_with_no_keys_uses_the_default_curve
**原载体 左足 换成了 左つま先**（同一帧）。原因：左足 是 single-leg-ik.pmx 里 左足ＩＫ 的**链节骨**，
而票 37 要让「往该帧 IK 使能的链节骨写旋转键」**点名拒绝** ⇒ 原载体与一条**新的正确拒绝**撞车。
该用例的**前提**（轨里没有键 ⇒ 默认曲线）与**判据**（记录脚本决定的槽位、字节判据）**一字未变**，只换了载体。
⇒ **这不是放宽判据，是换脚手架**；票 37 的票面与用例注释里都有指针。**授权范围仅此一处**（由 tech lead 授权，非执行者自行改）。


## tech lead 记账（2026-09-29）：一个**字段名骗人**的疮（由票 19 的实测发现）

motion_set_key / motion_delete_key 报告里的 `kind`（changed/added/deleted）是**记录级**的：
`changed` = **这条记录替换了一条已有的记录**，**不是**「值变了」。实测证据（票 19 的四行表）：
在同一根骨同一帧上写**同一个值**（A）与写**另一个值**（A2）**都**打 `kind=changed`
（判定源是 `record.inserted == false`，`src/eval/motion_edit_operator.cpp:234/361/384/409`）。
⇒ **断言不许读 `kind`，必须比字节/sha256**。
★ 这与 dump 里那个**恒为 null 的顶层 `start`** 是同一类疮：**名字承诺了一件它并不判的事**。
**谁下次动这个报告格式，谁就把它变明确**（改名，或另加一个 value_changed）—— **本轮谁都不许顺手改**（接口稳定性优先）。

## 同一次记账：`abcd日本語ですテスト` 是长骨名测试骨（CP932 18 字节 > VMD 名字段 15 字节）
⇒ 文件里被截断成 `abcd日本語です`、**永远匹配不到 PMX 骨名（inert）**。
拿它当「空轨插键」的例子会**看起来 +111 字节但语义上什么都没发生**；要那个形状请用短名字的骨（如 `全ての親`）。
（它仍会**按索引**参与求值 —— 两种匹配口径的差别值得在文档里点名。）


## 票 56c：值的类别化 + 判据重跑（本轮，追加）

★ 本票面里那份**被移除的第三方见证**的读数（体量 / 样本数 / 结构统计 / 它的摘要）已按同一口径换成
**类别占位符**（`（体积数字按政策移除）` / `（数量按政策移除）` / `（摘要值按政策移除）` / `（数字按政策移除）`），
**结论与关系一个字没改**。被移除的见证不在树里，所以本节原引的原始输出里那些数字**不可再生**。

★ 证据没有消失：同一条判据改在**库内**样机上复跑，下面贴的是**本轮的新原始输出**（类别版）★

`test_32_motion_edit` 本机复跑：`Ran 24 tests` / `OK` / `[SKIP-CENSUS] 0 条`
（形状不变的证据现在是"库内样机的产物/日志逐字节相同"，不再引被移除见证的体量与键数）。
