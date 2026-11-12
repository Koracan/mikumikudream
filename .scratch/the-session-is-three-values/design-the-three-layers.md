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

## 宿主面形参（票 05 开工前追加，与 spec:69 的形参表有出入）

spec:69 说算子收"本次调用的参数、三份 const 值、宿主递进来的派生存储"。实测 73 条算子里有 10 条今天够到宿主面（`save_project` 要写存盘点、`export_progress`/`cancel_export` 要读导出表、`set_render_device` 要写设备、`properties`/`handles` 要读手势现场、`generate_fixtures`/`export_*` 要写盘）。把它们排除在算子层之外不行——PHILOSOPHY 说界面上的每个动作要么是一次算子调用，要么是一段脚本。

所以签名多一个形参：

```cpp
struct TheHostFace {
    GizmoGesture &gesture;
    ExportTable &exports;
    std::string &render_device;
    TheSavePoint &save_point;
    long long &session_generation;
    const ThePicture &picture;
    const TheRunMode &run_mode;
};
```

- 它声明在算子层（宿主面那几格的类型也跟着住在算子层），宿主持有实例，每次调用现造一份引用表递给口，口只转手。
- 它是机器不是值：算子在它上面读写就是"这台机器此刻的样子"，不经过落地。
- 三份值仍然只有一条写路（落地），"写面等于返回类型"那条约束不动。
- 判词仍由宿主从返回的答案写；口不认识判词，也不写任何宿主格。

这条与 spec:69 的形参表不一致，收尾报告里要标成第二处分歧。
