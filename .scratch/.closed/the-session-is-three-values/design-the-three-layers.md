# 三层形状（票 04 的契约草案）

写于 HEAD 6144fd50。这是我在派票 04 之前定下的类型契约；凡与本文件冲突的实现，先来找我。

## 目录与目标

| 层 | 目录 | 目标 | 谁链它 |
| --- | --- | --- | --- |
| 新会话层 | `src/session_next/` | `mmdm_session_next` | 新算子层、新宿主层 |
| 新算子层 | `src/operators_next/` | `mmdm_operators_next` | 新宿主层 |
| 新宿主层 | `src/host_next/` | `mmdm_host_next` | 无人（切换前产品不引用这三层） |

四层之间只有一条线性依赖：`mmdm_host_next → mmdm_operators_next → mmdm_session_next → mmdm_core`。算法库（`io` `eval` `physics` `report` `bake` `cpu_render`）不在这条线里：谁需要谁链，它们本身这一轮不动。

按今天的实测，新会话层会链 `core` `eval` `physics` `cpu_render` `report`：三份值与派生存储的载荷本身就由这些库的类型构成（`DerivedStore` 的槽里有 `IkConstraintGraph`、`PhysicsStepper`、`PhysicsBoneSet`、`RowModel`、`AppState`、`ViewportScene`；`View` 有一格是 `cpu_render::DisplayOptions`；身份走 `core/merkle`，摘要走 `report` 的 `DigestBuilder`）。`io` 与 `bake` 不该由新会话层链：答案文本（`io/json_writer`）与导出（`bake/engine`）在新形状里属于算子层与宿主层。

"会话层两三千行"是它自己的源码行数，不是它的边数。

三个目标都进默认构建（否则编译器看不到它们），但产品目标一个都不链。

## 会话层

```cpp
namespace mmdm::session {

class Session {
  public:
    Session(EditData edit, View view, EditStack history);

    const EditData &edit() const;
    const View &view() const;
    const EditStack &history() const;

  private:
    EditData edit_;
    View view_;
    EditStack history_;
};

}
```

三格、三个只读访问器、零行为。没有构造以外的写路，没有"设一格"的 setter。

## 落地口

写面那一组载荷与落地口都住在会话层（最低那一层必须能落地，否则宿主与算子层各要一份）：

```cpp
namespace mmdm::session {

struct Nothing {};
struct TheView { View view; };
struct TheEdit { EditData edit; };
struct TheBoth { EditData edit; View view; };
struct TheHistory { EditStack history; };
struct TheBothAndTheHistory { EditData edit; EditStack history; };

//  未写的那几格按值移过去；写的那几格是这一次调用新造的值。
template <class Written>
Session land(Session onto, Written written);

}
```

落地只发生在口上（票 07 的验收句），所以"宿主签发落地"的意思是：宿主把会话交给口，口落地之后把新会话留在宿主手里。宿主自己不写三份值的任何一格。

## 写面等于返回类型

算子的答案类型由写面决定，六种形状各一个类型：

```cpp
namespace mmdm::operators {

template <class Written>
struct TheAnswer {
    Written written;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    bool ok = true;
    bool refused = false;
    std::string refusal;
    OperatorAnswerReading reading;   // 答案的读数那一半（形状 + 文本）
};

using AnswerNothing          = TheAnswer<session::Nothing>;
using AnswerTheView          = TheAnswer<session::TheView>;
using AnswerTheEdit          = TheAnswer<session::TheEdit>;
using AnswerTheBoth          = TheAnswer<session::TheBoth>;
using AnswerTheHistory       = TheAnswer<session::TheHistory>;
using AnswerTheBothAndTheHistory = TheAnswer<session::TheBothAndTheHistory>;

}
```

注册处按实现的返回类型算出 `Writes`（`writes_of<Answer>`），因此"这条算子写什么"只有一处来源：它的签名。声明里不再手写写面。

## 算子签名

每一族的形状相同，差别只在返回类型：

```cpp
AnswerTheView some_operator(const Params &params, const EditData &edit, const View &view,
                            const EditStack &history, DerivedStore &derived);
```

读数那一族的签名里没有 `Session`：它收三份 const 值与派生存储，返回 `AnswerNothing`。

## 口

口是唯一执行实现的地方，也是唯一落地的地方，也是写判词的地方：

```cpp
CallStatus call(const std::string &name, const Params &params, session::Session &the_session,
                session::DerivedStore &derived, AppVerdict &the_verdict, OperatorResult &out);
```

作用域深度、监听者、检查点那条递归（"深度就是 1"）照旧由口管：票 08 的三写者靠它。

## 宿主层

宿主面：渲染设备、导出线程表、手里那张画面、上一句判词、跑的方式、存盘点、会话代号、派生存储。宿主按值持有 `session::Session` 与 `DerivedStore`，签名与今天 `SessionHost` 的不可复制不可移动同比。

## 待用户拍板

1. spec 说"派生存储由口当第四形参递进每一次调用"，但按"参数 + 三份 const 值 + 派生存储"数是第五个。我按五个形参实现；若你要第四个，那就得把三份值折成一个形参，而那会让"读数签名里没有会话类型"这条验收句变模糊。
2. `playing` 是视图还是宿主面（见 census A1 §6.3）。
3. 档位是编辑数据还是宿主面（见 census A1 §6.1）。

## 派生存储类型住哪（票 04 定，与 spec:65 的字面有出入，记在这里）

spec:65 说会话层留"三份值、会话聚合、派生存储类型"。照字面做会把 `AppState`、`RowModel`、`ViewportScene`、`FrameCache` 这些派生量的载荷类型一起拖进会话层（今天这四份已经 3,000 行以上），会话层当场超出口径，"两三千行"这条读数就再也收敛不了。

所以票 04 定成：

- 会话层 = 三份值 + `Session` + 落地的载荷与 `land()`，链 `core` 一条边。
- 算子层 = 派生存储类型与它的槽 + 全部读数形状与算法 + 两台机器。
- 宿主层 = 存储实例、画面、判词、跑的方式、渲染设备、导出线程表、存盘点、会话代号 + 按值持有 `Session`。

理由：存储是可变的缓存，会话是不可变的值；把可变缓存放进会话层，"会话零行为"这句话先破，接着那些载荷类型会把会话层重新喂大。派生的东西跟着算它的那一层走，这是这一轮唯一说得通的分法。

代价：`spec.md` 那句话要改（票 10 的词汇表/决定记录一并改）。我会在收尾报告里把它标成与规格的一处分歧。

## 纯与不纯：两副签名，由编译器分（用户 2026-11-12 裁决）

算子需要的数据必须住在算子层或算子层以下。做不到的，要么搬下来，要么把需要它的算子搬上去。

```cpp
//  纯：三份 const 值 + 本次调用的参数
Answer a_pure_reading(const Params &, const EditData &, const View &, const EditStack &);

//  不纯：多一个 State &，它是算子层持有的状态对象
Answer an_io_operator(const Params &, const EditData &, const View &, const EditStack &, State &);
```

- 纯性由实现的签名说，与"写面等于返回类型"同一条思路；口按可调用性分派，不留运行时布尔，也不对外暴露（用户裁决：暂不暴露）。
- `State` 只装跨调用、且不属于任何一台机器的那几格：存盘点、工程路径、导出表。两台机器（时间线、手柄）各有自己的工作状态（求值器、姿态表、世界），住在各自身上，不进 `State`——否则 `State` 会变成一个巨型全局。
- `State` 与派生存储都是进程内一份，于是"一进程一台会话"从惯例变成硬约束（今天 `SessionHost::the_one` 已经如此）。
- 不纯算子在 `State` 上写的格不从答案读得出，这是不纯的代价，明说在这里。

## 派生存储：算子层自己持有，不进形参

类型与实例都在算子层，实现按层内取用点拿它。它是可变的缓存、每格按值的身份自证失效，天然是"三份值的函数"的缓存。

预算要有主人：`settle()` 由口在最外层作用域收尾时叫一次（与推检查点同一个观察点）。没有这个主人，缓存只涨不落。

## 宿主层剩下什么

这一场运行的现场：手里那张画面、跑的方式（有没有窗 / 真窗）、文件对话框答案、离屏设备、控制端口，以及"把会话交给口、接回落地"的那条路。它不再持有任何账、也不再持有派生存储。

## 数据去哪（逐格）

| 数据 | 去处 |
| --- | --- |
| 会话代号 | 删——前端比身份就算得出"我手里这份还新不新" |
| 上一句判词 | 删——那一步的答案自己带 status 与 message；`mmdm.exe` 的 73 条变 72 条 |
| 手势现场（`GizmoGesture`，30 格） | 进 `View`：`gizmo_mouse` 于是是纯函数（view 进、view 出）。**逐格决定进不进那三把键**：`identity` 是状态快照的键、`frame_key` 是帧求值的键、`picture_key` 是画面的键，一锅端进 `identity` 会让每次鼠标移动重算状态 |
| 渲染设备 | 前端——它答"这台机器怎么画"，不是"这份内容是什么" |
| 存盘点 + 工程路径 | `State` |
| 导出表 / 导出进度 | `State` |
| 派生存储 | 算子层自己持有，不传参 |
| 手里那张画面 | 界面层；`appearance` 里那几格画面剥给界面层已有的 `viewport_ledger` |

## 补充裁决（用户 2026-11-13）

- **纯不纯暂不暴露给用户**：不进 `--api-json`、不进任何面向使用者的面。它只活在签名里（口按可调用性分派）。等这个设计稳了再说。
- **`state` 是不纯的**，并且要报 `State` 的内容（存盘点、工程路径、脏不脏）。于是 `mmdm.exe` 的条数是 73 − 1（删 `status`）= **72**，不新开算子。
- 手势进 `View` 的键归属：装配计划**不进 `frame_key`**（它不改变这一帧求值出来的东西），**不进 `identity`**（否则每次鼠标移动重算状态快照），**进 `picture_key`**（视口拖动时确实画它）。
- 手势原来的 `the_value_sequence` 那格（"这条手势还属于这份值吗"）在手势住进 `View` 之后由结构回答，删掉。

## 命名（用户 2026-11-13 的判据）

`the` 标记"这个东西只有一份"。

- **文件与类型命名那个东西**，不带冠词：`state.h`、`door.h`、`ExportTable`、`StateReading`。
- **`the_xxx()` 这类函数保留冠词**：它读起来是散文（`the_state()`、`the_end_of_the_timeline(edit)`、`the_path_of(...)`），而且确实答"那一份"。
- 守卫与旗子按"它做什么"命名，不按句子命名；作用域能嵌套的地方，冠词就是假的。
- 读数的答案叫 `*Reading`；不是读数的类型不许借这个后缀。
- **冠词是稀缺标记，不是装饰**：`the_` 泛滥起来，承重的那些（`the_catch_up_seam` 那样）就被淹没。所以 lint 里立两条——类型不许披冠词；文件名披冠词要占名额（显式名单，上限两枚）。名单每加一个都要改脚本，那点摩擦就是全部意义。

## 行模型读什么（05a5 实测，改正先前的说法）

行模型是**编辑数据 + 它记录里点名的那些资产**的函数，不读视图：折叠在控件的 `isExpanded`，可见行与选中行在时间视图自己算。把它做成视图的函数会让每次移游标整份重拼，而那一份重拼换不来任何一行不同。

代价：一条键的写现在整份重拼（旧树那条"只挪几行"的增量路没搬——它是绕过键的第二条写路）。这条代价要量，别猜；若真的疼，修法是让键更便宜，不是加回补丁路。

## 两处热点，靠结构消掉（2026-11-13，三次手工解冲突之后）

### 派生存储的"尺子"

`derived_store.cpp` 被七票改过，每次都是尺子打架（谁算哪些字节、`settle` 谁先丢）。改成：**每一格自己报自己的字节数**——`struct RigSlot { long long bytes() const; }`，`bytes()` 与格子定义住在同一个头里；`DerivedStore::held_bytes()` 只剩一行加法。下一格（09a 的世界）进来时，这个文件一个字都不用动。

`settle()` 同理：能写成"按丢弃序的一份表"就写成表。

### 器械的步骤

`tests/the_shadow_tree_runs.cpp` 现在是每票往里加步（19 → 32 步），也成了热点。改成：每族自己提供 `probe_the_<family>(Probe &)`，器械按顺序调它们；加步就等于加在自己那一族里，不碰别人的行。
