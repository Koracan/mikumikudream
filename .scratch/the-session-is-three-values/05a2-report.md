# 05a2 报告：形状那一半（签名分两种，存储与状态归算子层）

分支 `stageii/05a2-the-rig-readings`，基线 `5b0c8291`。这一票只做形状：签名分纯与不纯、派生存储与状态归算子层、宿主层不再持有账、`settle` 由口在最外层收尾叫一次。骨架那六条读数（`properties`/`handles`/`controller_value`/`ik_graph`/`model_usage`/`dump_bones`）等手势现场并进 `View` 之后另立一张票；这一票没有它们。

## 一、签名：两种形式

```cpp
//   纯
Answer a_pure_reading(const Params &, const EditData &, const session::View &, const session::EditStack &);
//   不纯
Answer an_io_operator(const Params &, const EditData &, const session::View &, const session::EditStack &, State &);
```

- 旧的五形参（末尾是派生存储）没有了：派生存储不在任何形参表里（见第四节），宿主那几格也没有（`the_host_cells` 整份删掉，见第五节）。
- 现有四条读数里三条是纯的、`state` 一条是不纯的（它答 `State` 的三格，见第六节）：`state`/`phases`/`appearance`/`evidence` 的注册在 `the_state_family.cpp`，其中 `state` 走五形参那一种。

## 二、纯度怎么算：编译期、只看签名、不进任何面向使用者的面

`operator.h`：

```cpp
struct A_pure_form {};
struct An_impure_form {};

template <class Implementation> auto the_call_form(int) -> decltype(<四个形参调它>, A_pure_form{});
template <class Implementation> auto the_call_form(long) -> decltype(<五个形参调它>, An_impure_form{});

template <class Implementation, class Form = decltype(the_call_form<Implementation>(0))> struct the_answer_of;
//   两份特化：A_pure_form（touches_the_state = false）与 An_impure_form（true）
template <class Implementation> constexpr Writes writes_of_the_implementation = ...;
```

- 判断方式是"这个实现能不能只用四个形参调通"：能就是纯，否则试五个。两个重载（`int` 优先、`long` 兜底）只用来选标签，不产生任何运行时的值。
- `Operator::set_the_implementation` 里只有 `if constexpr (touches_the_state_of_the_implementation<Implementation>)` 一处分派：纯的擦除进同一份 `std::function` 但不收 `State &`，不纯的收。
- `touches_the_state` 不进 `Operator`、不进 `OperatorDeclaration`、不进 `OperatorCallEvent`，也不进 `--api-json`（用户的裁决：这个设计还在初期，暂不暴露）。它是编译期的一个 `static constexpr`，不是一格运行时的布尔。
- 写面仍然只由返回类型算（`writes_of`），四条读数的 `static_assert` 见下。

自证两条（`the_state_family.cpp:287,288`）：

```cpp
static_assert(!touches_the_state_of_the_implementation<decltype(&the_picture)>);
static_assert(touches_the_state_of_the_implementation<decltype(&state_of_the_session)>);
```

第一条是纯读数（`appearance`），第二条是本票唯一的不纯实现（`state`）。两条钉子都在编译期，改坏签名就编不过。

## 三、`State`：算子层持有的状态，三格

`src/operators_next/the_state.h`：

```cpp
struct TheSavePoint { Identity identity; };
struct TheExportTable {};
struct State {
    TheSavePoint save_point;
    std::string project_path;
    TheExportTable exports;
};
State &the_state();          // 一进程一份
```

- 谁写它：拿到 `State &` 的那条不纯实现（`save_project` 写存盘点与工程路径，导出那几条写导出表，05b）。谁读它：同一条实现自己，以及 `state` 这条读数（它答这三格）。
- 口是唯一把 `the_state()` 递给实现的地方（`the_door.cpp` 的 `run_the_call`）；口自己不读也不写其中任何一格。
- `TheExportTable` 今天仍是空占位：05b 那五条导出/生成算子落地时填格。

## 四、派生存储进算子层，画面不进

- `operators::DerivedStore` 与它的四个槽（`assets`/`frames`/`product_evidence`/`profile`）不动，家已经在算子层；新增层内取用点 `DerivedStore &the_derived_store();`（`derived_store.cpp` 里的函数内静态实例，一进程一份）。四条读数各自在本地取一次；`bind_the_assets`/`the_asset_of`/`the_resolved_profile` 也从形参表里去掉了存储。
- 手里那张画面**不进算子层**（用户裁决：它是界面层的，控件手里那一批）：没有 `ThePicture`，也没有一个"没装过就答一份空表"的画面取用点。`appearance` 因此不再读画面，它答的是"这一版画面该是什么样子"——由三份值现算：帧、编辑数据的身份、视图的画面键、帧记事本的姿态水印与世界是否推进。控件手里那一批的脏帧/批次数/上传量、以及"手里这批是不是这一版"的比对，都留在界面层（`viewport_ledger`）。
- 预算与 `settle`：存储自带两格——`budget_bytes`（默认 `kDefaultDerivedBudgetBytes` = 256 MiB）与 `settle()`。`settle()` 用一把尺子量（容器算元素、字符串算自己的字节），超预算就按"重建便宜的先丢"的顺序丢整格：档位解析结果（一次读数的工作）→ 帧记事本的条目（一次求值，从最早那一帧丢起）→ 产物证据（一次编码）。快照与已解析资产不丢：前者是下一次调用就问的那一份，后者没有自己的丢弃口（它的账是 `session::asset_bytes` 那一处）。叫它的是口：`shut_the_scope` 在最外层收尾时调一次 `the_derived_store().settle()`，不是每次调用都调——一次作用域里所有调用留下的东西一起称。05a5 的 `derived_store`/`derived_store_budget` 两条读数接上去读/改这两格。
- 代价（如实记）：进程里两台宿主共用一份存储与一份状态（"一进程一份"那条裁决的直接后果）。画面不在其中：它没有跨宿主的副本，因为它不在这一层。

## 五、宿主层：只剩三份值与一次调用

`host_next/session_host.h`：

```cpp
class SessionHost {
  public:
    explicit SessionHost(session::Session the_session);
    operators::CallStatus call(const std::string &name, const operators::Params &params,
                               operators::OperatorResult &answer);
    const session::Session &the_session() const;
  private:
    session::Session the_session_;
};
```

- `the_host_cells.h/.cpp` 整份删掉（`install_the_host_cells` 一起）：宿主不再持有判词、跑的方式、渲染设备、画面、存盘点、工程路径、导出表，也不持有派生存储。
- 判词那一格与写它的函数一起走了：`status` 这条读数按裁决删掉，"那一句 status/message"由那一步的答案自己带（`ok`/`refused`/`refusal`/`log`）。`TheVerdict`/`TheRunMode` 因此没有读者，随 `the_host_cells` 一起删除。

## 六、`state` 是不纯的，并且报 `State` 的内容

- 签名：`state_of_the_session(const Params &, const EditData &, const session::View &, const session::EditStack &, State &)`。
- 答案形状：新树自己的 `TheState`（`the_reading_text.h`）= `session::AppState value` + `Identity save_point`。文本是会话那一份 `session_state_text` 的格子（`AppState` 投影过去）再加一格 `"save_point"`。
- `State` 的三样怎么进答案：存盘点进 `TheState::save_point`；工程路径填 `AppState::project_path`；脏 = 编辑数据身份 ≠ 存盘点身份，填 `AppState::dirty`。这三格每次调用现读，不进快照——于是状态戳仍然只由三份值的身份组成（编辑数据身份、视图身份、撤销史的深/游标/那一格身份）。
- 渲染设备：裁决说这一格从 `state` 去掉，`State` 里也没有它，于是 `AppState::render_device` 填中性值（空串），文本里不带内容。旧树一行没动（`AppState` 那一格还在旧树上，票 11 一起搬）。
- 帧记事本那两格（`physics_advanced`、`pose_sha256`）是答案的格但不在戳里，所以也是每次现读。

## 七、`status` 删掉之后

`AnswerShape::Status` 与 `the_status_text` 一起删了。新树的读数集合现在是四条：`state`、`phases`、`appearance`、`evidence`。其中 `appearance` 的答案只剩版本那几格（帧、编辑数据身份、视图画面键、姿态水印、世界是否推进）；它的旧格子（`attempted`/`ok`/`width`/`height`/`vertices`/`indices`/`batch_sha256`/`camera_matrix_sha256`/`is_the_session_version`）随画面一起剥给界面层。

## 八、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；两个产品 exe 都编出；`operators_next`/`host_next`/`session_next` 三个目标零警告 |
| 2 | `mise run lint` | exit 0 |
| 3 | 纯/不纯自证 | `the_state_family.cpp:287`（纯：`appearance`）与 `:288`（不纯：`state`），见第二节 |
| 4 | `git grep -n 'the_host_cells\|install_the_host_cells' -- src` | 零匹配（rc=1） |
| 5 | `git grep -n 'DerivedStore &\|DerivedStore&' -- src/operators_next src/session_next src/host_next` | 只剩取用点与本地引用，没有一处是形参：`derived_store.h` 的 `DerivedStore &the_derived_store();`、`derived_store.cpp` 里的定义，以及四条读数里的 `DerivedStore &derived = the_derived_store();` |
| 6 | 旧树零改动 | `git diff --stat 5b0c8291 -- src/session src/gui src/cli src/operators src/core src/control tests` 为空 |
| 7 | 产品 | `build/mmdm.exe` sha256 `be81056c6a837980a39248557be85489098baa5350c50cacdd22cd05b9fbb7e1`、`build/mmdm_gui.exe` `d5751368f6165a211b33beec6592cf0467853681d9cbc7e78100ba7e465a82c6`，与基线同一条 |
| 8 | 条数 | 72 是票 10 接上注册、票 11 删旧段之后的数；**今天产品侧仍是 73**——产品这一轮不链接新层（旧树一行不动），`status` 的删除只落在新树里。新树注册的是四条（`state`/`phases`/`appearance`/`evidence`），72 要等那两张票落地之后才在 `mmdm.exe` 上看得见。 |
| 9 | 取用点自查 | 新树只有两个取用点，且都是真实例、没有"没装过就答一份静态空表"的兜底：`derived_store.cpp:109-110`（`DerivedStore &the_derived_store()` 里 `static DerivedStore store;`）与 `the_state.cpp:6-7`（`State &the_state()` 里 `static State state;`）。`git grep -n 'the_picture_in_hand\\|ThePicture\\|nothing_installed' -- src/session_next src/operators_next src/host_next` 零匹配（rc=1；同一条 grep 在旧树上命中三处，那是旧树自己的画面，未动） |
| 10 | 借条/落地点/待删头/next | 三个新层里零匹配（`WritingContext`、`ReadingContext`、`LandTheEdit`、`__TO_REMOVE`、`SessionLender`；`git grep -nw next`；`TODO`/`FIXME`） |
| 11 | `mise run test --tier fast --no-build -j 8` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`stale=no`；结果文件 `build/test-results/20261112T142627Z-fast-j8.txt`（HEAD 上跑的，`dirty=no`；前一趟 `20261112T142450Z-fast-j8.txt` 同一条 exe、同一组读数）；红模块名：无 |

## 九、下一票从这里接

- 05b（伸手到宿主的那一族）：`save_project`、`export_progress`、`cancel_export`、`export_baked_vmd`、`export_camera`、`generate_fixtures`、`set_render_device` 就是第一批不纯实现：签名多一个 `State &`，注册处自己就按签名分派，不用加任何字段；自证第二条改成它们的名字。`TheExportTable`/`TheSavePoint` 的格子在那一票填。
- 05a3/05a4/05a5 与骨架那六条（另立）：签名只有四个形参，存储经 `the_derived_store()` 自己取，预算经 `settle()` 由口在作用域收尾结算。
- 手势现场并进 `View` 的那张票：`properties`/`handles` 的形状等它；手柄的像素与手势不再是宿主的一格。
- 票 11：`state` 的 `render_device` 与旧树里那几格一起收；`status` 与判词那几格的旧读者按票 10 的接口表处置。
