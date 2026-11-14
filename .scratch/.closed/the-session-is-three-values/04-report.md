# 04 报告：影子三层开张

分支 `stageii/04-the-shadow-tree`，基线 `47470fbf`。这一票只立骨架：三个新层各一个静态库，都进默认构建，产品一个都不链；旧树只有顶层 `CMakeLists.txt` 多了三行。

## 三个目标

| 层 | 目录 | 目标 | 产物（ninja 目标） | 源码行数 |
| --- | --- | --- | --- | --- |
| 新会话层 | `src/session_next/` | `mmdm_session_next` | `build/src/session_next/mmdm_session_next.lib` | 135 |
| 新算子层 | `src/operators_next/` | `mmdm_operators_next` | `build/src/operators_next/mmdm_operators_next.lib` | 976 |
| 新宿主层 | `src/host_next/` | `mmdm_host_next` | `build/src/host_next/mmdm_host_next.lib` | 116 |

三个都 `add_library(... STATIC)`（默认 ALL），都调 `mmdm_apply_common_settings` 与 `target_include_directories(... PUBLIC "${CMAKE_SOURCE_DIR}/src")`；一个都没有 `mmdm_register_module`。

## 成员表

### 会话层 `src/session_next/`（`mmdm::session`）

| 类型 | 成员 |
| --- | --- |
| `Session` | `edit_` : `EditData`、`view_` : `View`、`history_` : `EditStack`（全部 private） |
| `Nothing` | 无 |
| `TheView` | `view` : `View` |
| `TheEdit` | `edit` : `EditData` |
| `TheBoth` | `edit` : `EditData`、`view` : `View` |
| `TheHistory` | `history` : `EditStack` |
| `TheBothAndTheHistory` | `edit` : `EditData`、`history` : `EditStack` |

三份值是借来的（`EditData` 在内核，`View` 与 `EditStack` 在今天那一个会话库里），新层里没有第二个 `View` 或 `EditStack`。

### 算子层 `src/operators_next/`（`mmdm::operators`）

| 类型 | 成员 |
| --- | --- |
| `Writes` | `document`、`view`、`history` 三个 bool |
| `OperatorOutput` | `role`、`path`、`bytes`、`sha256` |
| `OperatorAnswerReading` | `shape` : `AnswerShape`（十二格）、`text` |
| `TheAnswer<Written>` | `written`、`log`、`outputs`、`ok`、`refused`、`refusal`、`reading` |
| `WrittenCells` | `std::variant` 包住六个载荷（答案交到口上时擦掉写面） |
| `OperatorResult` | `ok`、`refused`、`refusal`、`log`、`outputs`、`reading`、`written` |
| `OperatorParam` | `name`、`required`、`help`、`values`、`type`、`repeatable` |
| `OperatorDeclaration` | `writes`、`visibility` |
| `Operator` | `name`、`summary`、`params`、`declaration`、`rules_of_the_call`、`refuses`、私有的 `implementation_` |
| `OperatorCallEvent` | `name`、`params`、`writes`、`depth`、`status`、`answer` |
| `OperatorScopeReport` | `calls`、`deepest`、`last_write`、`it_was_one_call` |
| `Registry` | `ops_` : `std::map<std::string, Operator>` |
| `DerivedStore` | 空（票 05 填槽） |
| `OperatorDoor` | `listeners_`、`depth_`、`a_listener_is_running_`、`the_scope_` |

### 宿主层 `src/host_next/`（`mmdm::host`）

| 类型 | 成员 |
| --- | --- |
| `SessionHost` | `derived_` : `DerivedStore`、`the_picture_` : `ThePicture`、`the_verdict_` : `TheVerdict`、`the_run_mode_` : `TheRunMode`、`the_device_` : `TheRenderDevice`、`the_export_threads_` : `TheExportThreads`、`the_save_point_` : `TheSavePoint`、`session_generation_` : `long long`、`the_session_` : `session::Session`（按值） |
| `TheVerdict` | `status`、`message` 两格 |
| `TheRunMode` | `has_a_window`、`real_window` |
| `TheSavePoint` | `identity` : `Identity`（存盘那一刻的编辑数据身份） |
| `ThePicture`、`TheRenderDevice`、`TheExportThreads` | 空占位 |

`SessionHost` 的四个复制 / 移动构造与赋值全部 `= delete`。

## 方法表

### 会话层

| 签名 | 做什么 |
| --- | --- |
| `Session(EditData, View, EditStack)` | 唯一构造，三格按值移进 |
| `const EditData &edit() const` | 只读访问器 |
| `const View &view() const` | 只读访问器 |
| `const EditStack &history() const` | 只读访问器 |
| `Session land(Session &&, Nothing)` | 一步不写：会话原样交回（`return std::move(onto)`） |
| `Session land(Session &&, TheView)` | 视图换成载荷里那一份，另两格移过去 |
| `Session land(Session &&, TheEdit)` | 编辑数据换成载荷里那一份 |
| `Session land(Session &&, TheBoth)` | 编辑数据与视图都换 |
| `Session land(Session &&, TheHistory)` | 编辑史换成载荷里那一份 |
| `Session land(Session &&, TheBothAndTheHistory)` | 编辑数据与编辑史都换 |

零行为：没有 setter、没有第二处写路；六个 `land` 是 `Session` 的 friend，只有它们能碰私有成员。

### 算子层

| 签名 | 做什么 |
| --- | --- |
| `template <class Impl> void Operator::set_the_implementation(Impl)` | 由 `Impl` 的返回类型算出 `declaration.writes`，并把实现包成 `std::function<OperatorResult(...)>` |
| `bool Operator::has_an_implementation() const` | 这一条有没有实现 |
| `std::string validate_params(const Operator &, const Params &)` | 参数规则（未声明 / 缺必填 / 类型不符） |
| `param_text` / `param_integer` / `param_number` / `param_named` | 实现读参数的那几个读者 |
| `Registry::instance()` / `add` / `find` / `names` / `add_operator` | 那张唯一的算子表 |
| `CallStatus OperatorDoor::call(name, params, session::Session &, DerivedStore &, OperatorResult &)` | 唯一执行实现的地方、唯一落地的地方 |
| `bool OperatorDoor::listen(...)` / `stop_listening(...)` | 监听者表（回调里来 / 重复来都拒绝） |
| `int OperatorDoor::depth() const` | 这一次调用有多深 |
| `OperatorDoor::Scope`（构造开、析构收） | 一段脚本也是一个最外层作用域 |
| `std::string call_status_text(CallStatus, bool ok)` / `first_fail_text(log)` | 判词那两格读的文本 |
| `template <class Answer> writes_of<Answer>` / `writes_of_the_implementation<Impl>` | 写面等于返回类型的两处名字（同一张表） |
| `the_erased_answer<Written>(TheAnswer<Written>)` | 把带类型的答案擦成口认得的那一份 |

口的一次调用按这个次序走：找名字 → 参数规则 → 前置拒绝（读三份 const 值与派生存储）→ 跑实现 → 落地（`std::visit` 进六个 `land` 之一）→ 说给监听者 → 作用域收尾。

### 宿主层

| 签名 | 做什么 |
| --- | --- |
| `SessionHost(session::Session, const TheRunMode &)` | 宿主按值收下会话 |
| `operators::CallStatus call(name, params, OperatorResult &)` | 签发落地：会话交给口，口落地后新会话仍在本宿主手里 |
| `void write_the_verdict(CallStatus, const OperatorResult &)`（私有） | 从返回的答案写判词两格 |
| `the_session()` / `derived()` / `the_last_verdict()` / `the_run_mode()` / `the_picture()` / `the_device()` / `the_export_threads()` / `the_save_point()` / `session_generation()` | 只读访问器 |

## 三个链接行原文

```
src/session_next/CMakeLists.txt:10:target_link_libraries(mmdm_session_next PUBLIC mmdm_core mmdm_session)

src/operators_next/CMakeLists.txt:10:target_link_libraries(mmdm_operators_next PUBLIC
  mmdm_session_next
  mmdm_core
)

src/host_next/CMakeLists.txt:9:target_link_libraries(mmdm_host_next PUBLIC
  mmdm_operators_next
  mmdm_session_next
)
```

顶层那三行：

```
CMakeLists.txt:67:add_subdirectory(src/session_next)
CMakeLists.txt:68:add_subdirectory(src/operators_next)
CMakeLists.txt:69:add_subdirectory(src/host_next)
```

## 偏离契约的地方与理由

1. 会话层多一条边（`mmdm_session`）。设计稿的目录表写「`mmdm_core`（一条边）」，可 `Session` 的三格里 `View` 与 `EditStack` 的家今天是那个会话库，而这一票不许迁实现。选择借（PUBLIC 链到那一处唯一的家），不抄一份同名类型：
   - 抄一份会在 `mmdm::session` 里出现两个同名类（同一个名字两处定义，任何同时看到两边的翻译单元都编译不过），三份值也就有了第二个来源；
   - 于是今天的边是 `mmdm_core + mmdm_session`，`mmdm_session` 已经把 `core` 带出来；等三份值搬进新会话层，这条边自然只剩 `core`，设计稿给新会话层列的 `core eval physics cpu_render report` 就是那之后的读数。
   - 这一条边的身份是明确的：它只为 `View` 与 `EditStack` 两个家借路，不是新层对旧层的依赖；切换时必须消失（票 10 的清单里有它），那不是欠账，是切换本身的最后一步。
2. 口没有判词形参。设计稿的「口」一节写着 `AppVerdict &`，而票面「写判词（从返回的答案写，口不认识宿主）」与 `01-the-cells-get-homes.md` 的裁决三同一条。签名因此是 `call(name, params, session::Session &, DerivedStore &, OperatorResult &)`；判词由宿主 `write_the_verdict` 写：`status` 取 `call_status_text`，`message` 取拒绝那一句或日志里第一行 `[FAIL]` 的正文。
3. `DerivedStore` 住在算子层（`mmdm::operators`），设计稿把它写进 `session::`。票面明确「住在算子层」，而且这样会话层不必为了存储的槽去链 `eval` / `physics` / `cpu_render`。
4. 落地的形状，两处。
   - 设计稿写 `template <class Written> Session land(Session, Written)`，我落成同名的六个重载：调用写法不变，但第七种载荷编译不过（不是链接期才发现）；`Session` 用六条 friend 声明开这一扇门，自己没有第二条写路。
   - 落地收的是右值引用：六个 `land` 都是 `land(Session &&onto, ...)`，`Nothing` 那条 `return std::move(onto)`；口里那一处 `the_landed(session::Session &&onto, WrittenCells written)` 同理。按值收形参时，一个左值调用会静默拷一份 `EditStack`（O(深度)，每一格带增量向量），而落地是这条路上每一次调用都要走的一步。改成右值引用之后，「落地是移动」由签名叫住，不靠调用点记得 `std::move`。先红后绿验过：把 `land(the_session, session::Nothing{})`（左值）写进 `the_six_shapes.cpp` 临时编译，`error: no matching function for call to 'land'`；删掉那段临时源码后重建 exit 0。
5. `CallStatus::ContextRefused` 的状态文本。旧树把它印成 `operator-failed`（与 `Ran` 且判否撞车）；新层印 `context-refused`。新旧不互相对照，这一格只影响新树的读数。
6. 「假算子自证」是编译期的，没有新增判据、没有新增器械目标：`the_six_shapes.cpp` 里六个 stand-in 各把 `set_the_implementation` 实例化一遍（写面推算、擦除、以及 `std::visit` 落地那条路因此对六种形状都编过），另加六条 `static_assert` 从实现签名推回写面；`register_the_stand_ins()` 把六条假算子按真算子的写法注册一遍（没有调用者，它存在的理由是让那条路编过）。六个 stand-in 与那一个注册函数都只住在这一个文件里；它们没有死期注释，死期在这里：票 05 注册第一条真读数时，删掉 `src/operators_next/the_six_shapes.cpp` 连同它那六条 `add_operator`，构建图里不许再出现它们。
7. 检查点那一条递归这一票只立了结构，没有立三个写者（那是票 08）：`shut_the_scope` 里 `TheDepthGoesDownLast` 在通知之后才把深度减一，于是监听者从回调里再进口的那一次落在深度 2，「最外层只推一次」由深度这一格保证，不靠旗子。
8. 注释（AGENTS 要求逐处上报理由）。新树里的注释只有五类，全是「代码自己看不出为什么必须这样」的：
   - `Session` 与载荷那几张表的契约句（零行为、写面是写了哪几格、未写的格移过去）：名字说不全这条约定；
   - 链接行那一行（为什么新会话层今天借旧会话层）：一条边看起来像写错；
   - `the_face_of` / `writes_of` 那一句（写面只有这一处来源）：这是整层的核心约束，读代码看不出来；
   - `shut_the_scope` 那三行（作用域在通知期间还开着、递归停在深度上）：一处次序即语义，删掉注释就会有人把减法挪到前面；
   - 门与监听者那几句（谁能调实现、回调里再进口会发生什么）：口的安全边界。
   注释一律英文、不引文档、不引票号。

## 验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；三个目标各自链出 `build/src/session_next/mmdm_session_next.lib`、`build/src/operators_next/mmdm_operators_next.lib`、`build/src/host_next/mmdm_host_next.lib`（ninja 目标名 `mmdm_session_next` / `mmdm_operators_next` / `mmdm_host_next`），没有一条警告 |
| 2 | `mise run lint` | exit 0（`scripts/lint/source_hygiene.py --all`，零命中） |
| 3 | 三个链接行 + 产品不引用 | 原文见上一节；`git grep -n 'mmdm_session_next\|mmdm_operators_next\|mmdm_host_next\|session_next/\|operators_next/\|host_next/' -- src/gui src/cli src/control src/session src/operators src/render src/registration` 零匹配，`build/build.ninja` 里 `mmdm.exe` 与 `mmdm_gui.exe` 的链接行也没有那三个 `.lib` |
| 4 | 借条 / 落地点 / 待删头 | `git grep -n 'WritingContext\|ReadingContext\|LandTheEdit\|__TO_REMOVE\|SessionLender' -- src/session_next src/operators_next src/host_next` 零匹配（rc=1） |
| 5 | 行数 | `wc -l`：会话层 135、算子层 976、宿主层 116 |
| 6 | `mise run test --tier fast --no-build -j 8` | `passed 1484, failed 0, errored 0, skipped 0`，exit 0，`stale=no`；结果文件 `build/test-results/20261112T124310Z-fast-j8.txt`；`mmdm.exe` 的 sha256 与加这三层之前那次是同一条 `b6eb72e2c5eafa6f95bc0372d4f29cd302fdfa34619ef24640359712b72f8e86`。右值引用那一次改动之后的另一趟里有一条红：`test_197_the_properties_follow_the_number.TheTypingCostsNoReplayTest`（`viewport_assembly=0`，拍没跟上），单跑该模块 7/7 绿三次、下一趟整档 1484/1484 绿，而两趟的 `mmdm.exe` 是同一条 sha256 —— 那次红不是这三层引起的（新层不进任何 exe 的链接闭包） |

## 下一票（05 读数）从这里接

- 读数那一族写进 `src/operators_next/`，签名固定成 `AnswerNothing some_reading(const Params &, const EditData &, const View &, const EditStack &, DerivedStore &)`：三份 const 值 + 派生存储，签名里没有 `session::Session`。
- `OperatorAnswerReading` 今天只有 `shape` 与 `text` 两格；读数把形状写进 `reading.shape`，文本仍由答案那一半交出去。
- `DerivedStore` 在那一票第一次填槽（资产与摘要、求值器、世界、行模型键、帧缓存计数……），它由宿主唯一持有，口当第五个形参递进每一次调用。
- 注册的路已经通：`Operator op(name, visibility); op.set_the_implementation(fn); add_operator(op);`，`the_six_shapes.cpp` 是唯一一份现成样例。
- 这一票的六个 stand-in 与 `register_the_stand_ins()` 在第一条真读数注册的那一刻删掉（删 `src/operators_next/the_six_shapes.cpp` 整份文件，连同它里面的六条 `add_operator`）；留着它们，算子表里就有六条没人认识的假算子。
- 删旧树那一段（`src/operators/reading_operators.*`、`the_readings.*`、`session/readings.*`）按票面做，不改造旧判据。
