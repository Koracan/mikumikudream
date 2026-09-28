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
