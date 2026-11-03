# 08: 执行上下文无条件带会话

**What to build:** 执行上下文那三格整格删除（窗口、会话、约束图）；上下文无条件带着会话，「上下文为空就拒」「没有场景就拒」两道判词与两个不透明标记一起删除；够得到会话操作的那一扇门不变。机读出口里「要不要上下文」「上下文要求」两栏一起消失。

**Blocked by:** 04.

**Status:** resolved

- [x] 声明里没有执行上下文这一格；机读出口里没有对应两栏
- [ ] 上下文只能从会话借出来（没有「先默认构造再填」的路），并且它一定带着会话
- [ ] 两条标记类型与三道缺什么就拒的判词删除；没有任何算子再判「有没有会话」
- [ ] 界面层那三十条窗口算子仍然只在链了界面的构建里存在，仍然照常跑（它们不再声称自己需要窗口）
- [ ] 判据：拿机读出口全表为证，没有一行再报上下文

## Comments

做了什么

- 声明上那一格删干净了：`Operator::context_requirements`、`kNeedsWindow` / `kNeedsSession` /
  `kNeedsIkConstraintGraph` 三个位、`needs_context()` / `missing_context_reason()`、装配期那条
  「带交互那一半就必须声明上下文要求」的检查，以及会话声明表里的 `SessionDeclContext`。
- 机读出口：每一行的 `requires_context` 与 `context_requirements` 两栏消失，schema 号未动
  （`mmdm.api/20`，归票 13）。模块入口那一格 `needs_context` 不在删除之列：它说的是
  `execute_operator` / `invoke_operator` 这两条入口要不要借条，不是每条算子的上下文要求。
- 借条改成无条件带着会话：`InteractionContext`（以及票 07 之后它继承的 `ReadingContext`）
  只有一个构造函数 `explicit InteractionContext(Session &the_session)`（`ReadingContext` 同形，
  `InteractionContext` 转发给它），会话是**引用成员**。没有缺省构造、没有赋值（引用成员把赋值删了），
  于是「先默认构造再填」这条写在类型上就不成立；拿得到借条的唯一门是
  `SessionAccess::borrow_interaction_context(name)` 返回的那一份引用（`SessionBorrow` 里用
  `optional::emplace(session)` 每次重造），构造点逐个数得出 18 处，全部写着会话是谁。
- 两条标记：`HostMarker` 整条删掉；`SessionMarker` 换成 `mmdm::Session`——算子层对会话的那一面，
  `AppSession` 实现它，`TimelineSession` 也派生它（库内那 14 处内部借条从时间线借）。这是本次唯一
  一处「不是删名字而是换类型」，理由写在下面的偏差里。
- 三道判词：框架那三道（上下文为空 / 没有场景 / 没有约束图）全删；gate 不再问 `context == nullptr`，
  `rules_of_the_context` 的形参从指针变成 `const InteractionContext &`，各家族里那句
  「框架那一位已经点过名了」的 `ctx == nullptr` 一起删。窗口那一格从借条上整格删掉：
  界面层从自己那一格认这一次调用是哪张前台在问（`the_window_of_this_call()`，由
  `WindowSessionAccess::run_the_operator` 的 RAII 守卫放下与收回），没有窗口的前台留下的就是空。
- 调用面：`call_operator(name, params, out, InteractionContext &, problem)` 与
  `call_the_headless_operator(name, params, out, problem)` 分开，前者拿不到空借条；
  `poll_operator`（唯一还留着一个可空借条的入口，src 里没有调用者）删掉。

量到的数字（前后）

- `--api-json`：改前 57 条（可见 52 / 内部 5），57 条都带那两栏，其中 54 条 `requires_context=true`；
  改后仍是 57 条（52 / 5），一条都没有那两栏，schema 仍是 `mmdm.api/20`。
  每行的格现在是 name / summary / visible / ways / readonly / answer_carries_data / params。
- 界面层那一份构建（`mmdm_gui --api-json`）：87 条，比无窗口那一份多 30 条，正是界面层那三十条
  窗口算子；数目与改前相同，只是不再声称「需要窗口」。
- 快档：`11e1f2c1` 上 1099 例全绿；本分支 1098 例全绿（少的那一例是删掉的
  `test_142...test_an_interactive_way_comes_with_a_context_declaration`）。
- `grep -rn "SessionMarker|HostMarker|context_requirements|requires_context|kNeeds*|missing_context_reason" src/`
  → 0 处；`grep -rn "ctx.session ==|ctx->session ==|context == nullptr|ctx == nullptr|ctx.host" src/` → 0 处。

判据删掉 / 改写了哪些，为什么

- 删：`tests/test_142_operators_install.py` 的 `context_problems` 与
  `test_an_interactive_way_comes_with_a_context_declaration`——它判的正是被删掉的那一格
  （「带交互那一半必须声明上下文要求」）。同一份 .cpp 器械不再报 `context` 那一格。
- 删：`tests/api_json_support.py` 的 `UNIT_DECL_MARKERS`（它点名的是已经不存在的那句
  「exactly these entries answer whether the context is enough」）与 test_84 里对它的 import。
- 改写：`test_146` / `test_150` / `test_154` / `test_184` / `test_185` / `test_211` / `test_212`
  里「这一条声明了 window」的那条臂删掉——那件事实已经不在出口里，判不了就删；名字、参数表、
  闭集取值与「每行只有一种实现」那些臂留着。
- 改写：`tests/instrument_self_report.py` 的行形状（OPERATOR 的 `context` 格换成票 07 的 `readonly`，
  SESSIONDECL 的 `context` 格换成 `live_session`）；`test_182` 的假出口去掉那两栏；
  `test_122`（.cpp）改调 `call_the_headless_operator`；`test_351`（.cpp）从会话构造借条；
  `test_148` 的「宿主面」见证改叫新签名（`use_the_surface` / 返回引用的借条）。
- 没删但也没改动的：`test_137` 那一条（同一请求在每个前端给同一句话）本来会红，原因是模块在
  「这条名字存不存在」之前就拒了「这个前端没有会话」；改成先按名查表、再拒，它照旧绿。

验收跑的命令与读数

- `mise run build` → `[OK] build/mmdm.exe`。
- `./build/mmdm.exe --api-json` → schema `mmdm.api/20`，57 条（52 / 5），无那两栏。
- 窗口那条窄跑：`mise run test --tier fast --no-build -j 4 --pattern 'test_184*'` → 11 例全绿；
  `test_185*` → 6 例全绿；`test_59*` → 15 例全绿。
- 合了 main（票 07）之后：`mise run build` 绿，
  `mise run test --tier fast --no-build -j 7` →
  `counts: cases=1098 passed=1092 failed=0 errored=0 skipped=6 unknown=0 => green`
  （6 条 skip 是 `test_379` 在等便携构建，改前就在跳）。

与票文的偏差

- `SessionMarker` 不是删成不存在，而是换成了 `mmdm::Session`：借条要「一定带着会话」，而算子层
  不能包含会话库的头（`mmdm_operators` 只链 `mmdm_core`，`test_143` 钉着这条边）。于是会话在
  算子层只能以「一个有名字的接口 + 引用」出现；它不再是空标记（有虚析构、有那一条记账口径），
  借条拿的是引用，`== nullptr` 这类判词写不出来。票面若坚持连这个名字也不要，那就要么把
  `InteractionContext` 搬进会话库（eval 会反过来依赖会话库），要么留一个 `void *`——两条都比现在差。
- `HostMarker` 删得干净：窗口不再借条上那一格，改由界面层自己认「这一次调用是哪张前台在问」。
- 票面说「三道判词」，代码里其实是四处：框架那三道（空上下文 / 没场景 / 没约束图）之外，
  `gate` 里还有一处 `context == nullptr`；四处一起删了。
- 会话声明表里那一格 `SessionDeclContext`（None / Session）换成一个布尔 `needs_a_live_session`：
  它判的是「这一行动的是不是打开了工程才有的那个会话」，是这一行自己的前置判词（每个 `refusal_*`
  都调它），不是借条的要求。framework 那一份（`kNeedsSession`）判的是同一件事，删掉的是后者。
- `CallStatus::ContextRefused` 留着：它现在是「算子的 `rules_of_the_context` 拒了这一次调用」
  那个出口（Python 那一侧的 `ContextRefusedError` 表也指着它），删的是用它表达「没有上下文」的那条判词。
- `tools/api_doc.py` 还在渲染一栏 `context:`（读的就是被删的两栏，于是每条都会渲染成
  `not required`）。随包文本与它的渲染器归票 13，本票没动。
