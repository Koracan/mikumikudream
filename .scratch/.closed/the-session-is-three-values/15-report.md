# 15 报告：答案是一个类型

分支 `stageii/15-the-answer-is-a-type`。基线 `4f93f3ba`（`scratch: the answer is a type with the written cells in it`，分支点 `git log --oneline -1` 确认）。

提交：`bb36f0ec` 形状（`answer.h`/`answer.cpp`、`landing.h`、`operator.h`、门、六族、器械）；`c1aeafb8` 与 `98acbe74` 两次并 main（账那一族、冠词棘轮、账那一族的改名）；`3c250692` 并进来之后的 `ledger_family.cpp` 按新形状改了三行；这份报告。

## 一、与梦的对照表

梦第 41–47 行（派单写的是 34–42 行，今天文件顶部多了那段「被取代」摘要，所以整体下移了几行；引文逐字相同）：

| 梦里的 | 今天写出来的 | 说明 |
| --- | --- | --- |
| `answer_of_the_call(params, …)` | 自由函数 + `const Params &` | 名字照旧；`Params` 就是那张 `map<string,string>` |
| `const EditData &document` | `const EditData &` | 逐份 const 引用，会话类型不进签名 |
| `const View &view` | `const session::View &` | 同上 |
| `const EditStack &history` | `const session::EditStack &` | 同上 |
| `DerivedStore &derived`（第五个形参） | 没有这一格 | 后来的裁决：派生存储归算子层、不进形参（`spec.md` 的第一行）。今天的第五个形参是 `State &`，那是本层自己的账（存盘点、工程路径、导出作业），另一条后来的裁决 |
| `-> Answer` | `struct Answer : AnswerCommon` | 不写三份值的调用；落地就是原样交回 |
| `-> AnswerWith<EditData>` | `AnswerWith<EditData>` | 写且只写编辑数据 |
| `-> AnswerWith<View>` | `AnswerWith<View>` | 器械里那个写光标的算子就是它 |
| `-> AnswerWith<EditData, View>` | `AnswerWith<EditData, View>` | 写得出来，今天没人用 |
| `-> AnswerWith<EditStack>`（只有 `push_a_checkpoint`） | `AnswerWith<EditStack>` | 写得出来，等 08 |
| `-> AnswerWith<EditData, EditStack>`（只有撤销与重做） | `AnswerWith<EditData, EditStack>` | 写得出来，等撤销/重做 |
| 「八种组合里今天用得上六种」 | 类型不枚举组合：任意子集都写得出来 | 0060 说今天用得上五种（少了 `AnswerWith<EditStack>`），梦说六种。两种说法都只是「今天谁在用」，与形状无关，所以这不是一处差异，是一处计数 |

差异只有两条，都在上面那张表里点名了，且都是后来裁决带来的：派生存储不进形参、多出来的第五个形参是本层的 `State`。

## 二、新形状

`src/operators_next/answer.h`（118 行，替掉 `session_next/written.h` 的载荷部分与 `operators_next/the_answer.h` 整个文件）：

```cpp
struct AnswerCommon {          // reading、log、outputs、ok/refused/refusal、refuse()
    OperatorAnswerReading reading;
    std::vector<std::string> log;
    std::vector<OperatorOutput> outputs;
    bool ok = true;
    bool refused = false;
    std::string refusal;
    void refuse(const std::string &why);
};

struct Answer : AnswerCommon {};                       // 不写三份值的调用

template <class... Written> struct AnswerWith : AnswerCommon {
    std::tuple<Written...> cells;                      // 写的那几格，只有那几格
    EditData &edit();                                  // 只在 <EditData> 里成立
    session::View &view();
    session::EditStack &history();
};

template <class AnswerType> struct writes_of;          // Answer → 空；AnswerWith<...> → 由实参算
```

三样共有的东西放一个基类 `AnswerCommon`，理由不是「继承比组合好看」，而是**擦除之后剩下的正好是它**：口把格子拿走、把答案交出来，交出来的那一半就是这个基类，于是 `Answer`、`AnswerWith<...>` 与「落过地的答案」是同一个类型的三个面孔，而不是三个类型各自把 `reading`/`log`/`outputs` 抄一遍。`using OperatorResult = AnswerCommon;` 因此不是新类型，是一条别名——擦掉格子之后没有剩下第二种东西可以叫「结果」。

写面由模板实参算，三行，没有第二张表：

```cpp
template <class... Written> struct writes_of<AnswerWith<Written...>> {
    static constexpr Writes value{the_carries<EditData, Written...>, the_carries<session::View, Written...>,
                                  the_carries<session::EditStack, Written...>};
};
```

`the_carries<Cell, Written...>` 说的是「这一格在这一包里」，实现在 `landing.h` 的 `the_written_cells` 里：一格在包里的位置（`the_rank_of`，不在就是包长），落地与 `writes_of` 读的是同一个位置，所以「哪几格」只有一处。

## 三、落地只剩一个模板

`src/session_next/landing.h`：`Session` 的那处友元照旧只有一行（形参从「按值收一个包」变成「收答案的右值引用」），落地仍然只有一个函数：

```cpp
template <class Given> Session land(Session &&onto, Given &&given) {
    if constexpr (the_written_cells::the_pack_of<Given>::there)
        return Session(the_written_cells::the_landed_cell<EditData>(onto.edit_, given.cells),
                       the_written_cells::the_landed_cell<View>(onto.view_, given.cells),
                       the_written_cells::the_landed_cell<EditStack>(onto.history_, given.cells));
    else
        return std::move(onto);                        // 不写三份值的答案：原样交回
}
```

`the_landed_cell<Cell>` 三行：这一格在答案的包里就把答案那份移出来，不在就把落地那份移过去。13 票那个「成员探测」的手艺换成了「包里的位置」，因为载荷的成员没了；规则没变。

一个模板同时接住 `Answer` 与任意 `AnswerWith<...>`：`the_pack_of` 问的是「这个类型带 `.cells` 吗」，答案不带，于是 `if constexpr` 走另一支。

## 四、口怎么擦除类型

每个实现在注册时生成一个 thunk，`Operator` 只看见这一个类型：

```cpp
struct LandedAnswer {                 // 一次调用交给门的东西
    session::Session the_session;     // 答案落过地之后的会话
    AnswerCommon answer;              // 答案里不是格子的那一半
};
std::function<LandedAnswer(const Params &, session::Session &&, State &)> implementation_;
```

`set_the_implementation` 里那个 lambda 就是 thunk：它调实现、把答案和会话一起交给落地、交出这一对。纯形式的实现收四个形参，不纯的收五个，分支由实现的签名决定（这条没变）。门那边从

```cpp
out = the_operator->implementation_(params, the_session.edit(), …, the_state());
the_session = the_landed(std::move(the_session), std::move(out.written));
out.written = session::Nothing{};
```

变成

```cpp
LandedAnswer landed = the_operator->implementation_(params, std::move(the_session), the_state());
the_session = std::move(landed.the_session);
out = std::move(landed.answer);
```

`std::visit`、`WrittenCells` 那个 variant、`the_erased_answer` 一起没了：擦除不再是「把六种形状塞进一个 variant，落地时再按 alternative 分派」，而是「注册时为这个实现写一个知道形状的 thunk，门只调它」。

## 五、每个族改了哪几行

机械部分一律是三样：`#include "operators_next/the_answer.h"` → `answer.h`、`AnswerNothing` → `Answer`（返回类型与局部各一处）。表里是相对基线 `4f93f3ba` 的 `git diff --numstat`；名字短了之后续行要重排的那几行也记在同一个数里（我没有逐行手对，交给 clang-format）。

| 文件 | 增/删 | 改了什么 |
| --- | --- | --- |
| `operators_next/answer.h` | 118/0（新） | `AnswerCommon`/`Answer`/`AnswerWith`/`writes_of`/`Writes`/读数与状态那几个枚举 |
| `operators_next/answer.cpp` | 2/2（由 `the_answer.cpp` 改名） | `AnswerCommon::refuse` 从模板成员变成普通成员，这里定义 |
| `operators_next/the_answer.h` | 0/130（删） | 六个别名、`writes_of` 的旧表、`WrittenCells`、`the_erased_answer` 都随它走 |
| `session_next/written.h` | 0/77（删） | 六个载荷、`the_face_of` 的六个特化随它走；`Writes` 搬到算子层（它的读者只有声明与读数） |
| `session_next/landing.h` | 38/26 | 成员探测换成包里的位置；一个模板接住两种答案 |
| `session_next/session.h` | 1/2 | 那一处友元只剩一行，形参改成 `Given &&`；不再引 `written.h` |
| `operators_next/operator.h` | 19/13 | `LandedAnswer`、`the_landed_answer`、thunk；`the_written_of` 删掉 |
| `operators_next/the_door.cpp` | 3/11 | `the_landed` 与 `<variant>` 删掉；落地那两行换成 `LandedAnswer` |
| `operators_next/the_door.h`、`host_next/session_host.h` | 各 1/1 | 换 include |
| `operators_next/the_state_family.cpp` | 14/14 | 五处返回类型 + 五处局部 + include；`static_assert` 一字未动 |
| `operators_next/the_rows.cpp` | 4/4 | 一处返回类型 + 一处局部 |
| `operators_next/the_digest_family.cpp` | 8/9 | 四处返回类型（`an_answer_of_the_digest` 也算一处）+ 两处局部 + include |
| `operators_next/the_export_family.cpp` | 10/10 | 三处返回类型 + 三处局部 |
| `operators_next/the_writing_family.cpp` | 10/10 | 三处返回类型 + 三处局部 |
| `operators_next/rig_family.cpp` | 28/27 | 六处返回类型 + 六处局部 + include；其余是续行对齐（名字短了必然要重排，这份文件另有一批这次之前就歪着的行，一并交给 clang-format） |
| `operators_next/ledger_family.cpp` | 3/3（并 main 之后） | 账那一族的两条算子按新形状改了三行 |
| `tests/the_shadow_tree_runs.cpp` | 7/8 | 器械：返回 `AnswerWith<View>`、写 `answer.view()`；删掉一条判「擦除后的 variant 是 Nothing」的 check（那个格子没了）；补上 `AnswerShape::RenderDevice` 那个 switch 分支（并 main 之后与 main 那份合流） |

## 六、为什么 06/07/08 从此简单了

06（写视图的改写）、07（写编辑数据的改写）、08（史的三个写者）要的东西，如今只要一句返回类型：

1. **加一种写面不用再改四处。** 旧形状下多一种「写视图与编辑史」要动：载荷 struct、`the_face_of` 特化、`WrittenCells` 的 alternative、`Answer...` 别名——四处，加落地与门（13 票已经收成一个模板，但 variant 还在）。今天一处也不动：`AnswerWith<View, EditStack>` 本来就是合法的返回类型，写面、落地、擦除三处都不认识具体的组合。
2. **写面没有表可维护。** `writes_of<AnswerType>` 从模板实参算，族的 `static_assert` 是它唯一的读者。08 要写的 `AnswerWith<EditStack>` 与 `AnswerWith<EditData, EditStack>` 是 0060 与梦都点名的那两种，今天它们已经是合法的返回类型，落地也已经会把两格一起移过去——08 只需要返回值。
3. **写不出来的句子还是写不出来，而且更早。** `AnswerWith<EditData>::history()` 编不过（`the_cell_of` 里那条 `static_assert`），所以「让写编辑数据的算子顺手写史」仍然没有形状；而 `AnswerWith` 的每一格都是模板实参，实现体里没有第二个人能改「写哪几格」。
4. **口的形状不再随写面增长。** 以前每多一种写面，那个 variant 就多一个 alternative，`std::visit` 便多实例化一份落地；今天门只认识 `LandedAnswer` 一个类型，写面的种类再多也不进门。

## 七、与票面的三处不同（每一处都有据）

1. **`land` 的形参是答案本身，不是 `AnswerWith<Written...> &&`。** 票面那行同时写着「`land` 只有一个模板」与「`Answer` 的落地就是原样交回」；照 `AnswerWith<Written...> &&` 写，`Answer` 就得有第二个重载，而且会话层要写下算子层的类型名（依赖箭头反向）。一个模板 + `if constexpr` 是唯一同时做到那两句的写法。
2. **thunk 交回的是「落地后的会话 + 答案不是格子的那一半」，没有单独的「写面」一格。** 写面在注册时已经由同一个 `writes_of<AnswerType>` 算进了 `declaration.writes`（`OperatorCallEvent` 与作用域收尾读的就是它）；再从 thunk 里交一份回来，就是同一件事实的第二个副本，而那一格没有读者——按本仓的口径，没有读者的格子是死代码。
3. **`OperatorResult` 不是新类型，就是 `AnswerCommon` 的别名。** 格子被擦掉之后剩下的正好是公共的那一半；单独立一个「结果」类型只会把同样六个成员再抄一遍。

另外两件顺带的事：器械少了一条 check（「门把写面擦成了 `Nothing`」），因为它判的那个格子不存在了；同一件事的两条判据（落地换掉它写的那一格、另两格原样移过来）照旧绿。`scripts/lint/source_hygiene.py` 的两张冻结表里还留着这六种载荷与 `the_answer.*` 的八行，我没有动：那两张表的收缩是 14b 的票面（「两张表只许变短，14b 清到那一步」）。

## 八、注释

只写在「代码本身看不出为什么必须这样」的地方，共九处新增：

- `landing.h` 四处：位置「不在包里就是包长」（这是 `the_rank_of` 那条递归的全部要点）；`the_cell_of`「没写这一格的答案没有这一格可交」；`the_landed_cell`「写了的取答案那份，否则取落地那份」；`land` 「不写三份值的答案原样交回，且会话是右值引用所以落不回左值」——最后这句保住 13 票那条不变式可见。
- `answer.h` 四处：`Writes`（空写面的含义）、读数的两半、`AnswerCommon`（为什么「落过地的答案」与答案是同一个类型）、`writes_of`（写面从实参来，所以声明没有第二处可写错）。
- `operator.h` 一处：`LandedAnswer` 为什么是这一对（形状到这里为止）。
- 族与器械：一句新的都没有。

## 九、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0，全档（含 `shadow_tree_runs`），零 error 零 warning（新树全部 TU 被 touch 后重编一遍确认） |
| 1 | `mise run lint` | exit 0 |
| 2 | `git grep -n "TheView\|TheBoth\|TheHistory\|WrittenCells\|Nothing\b" -- src/session_next src/operators_next src/host_next` | 七行，逐字见下：全是英文散文里的 `Nothing` 与一个不相干的 `TheScope::TheViewportBatch`，没有一个是载荷 |
| 2 | `git grep -n "\bAnswerNothing\b\|\bTheAnswer\b\|WrittenCells\|session::Nothing\|the_written_of\|the_face_of\|std::visit" -- src/session_next src/operators_next src/host_next tests` | 零匹配（exit 1） |
| 3 | 三条 `static_assert` | 见下 |
| 4 | `./build/shadow_tree_runs.exe` | exit 0，`steps=32 failures=0`，`face name=instrument_move_the_cursor document=no view=yes history=no` 绿 |
| 5 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586b…` 与 `d73c62a1…`，与基线逐字相同；`--api-json` 仍是 73 条 |
| 6 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0 |
| 7 | 本文件 | — |

第 2 条的原文：

```
src/operators_next/derived_store.h:26://   history it reads. Nothing a host or a machine holds is in here, so "does this snapshot still answer" is one
src/operators_next/ledger_family.cpp:54://   ... Nothing here is one of the three values: ...
src/operators_next/the_digest_family.cpp:24:enum class TheScope { TheEditData, TheViewportBatch, TheFrame };
src/operators_next/the_digest_family.cpp:41:         TheScope::TheViewportBatch},
src/operators_next/the_digest_family.cpp:128:    case TheScope::TheViewportBatch:
src/operators_next/the_digest_family.cpp:246://   ... Nothing here assembles a picture or moves the cursor.
src/operators_next/the_reading_text.h:200://   ... Nothing in it is a snapshot of the three values.
```

第 3 条（`answer.h`，一纯、一写视图、一写文档与史）：

```cpp
static_assert(writes_of<Answer>::value.empty());
static_assert(writes_of<AnswerWith<session::View>>::value == Writes{false, true, false});
static_assert(writes_of<AnswerWith<EditData, session::EditStack>>::value == Writes{true, false, true});
```

纯度那一侧照旧在各族里（`writes_of_the_implementation<decltype(&...)>.empty()` 与 `touches_the_state_of_the_implementation` 那几组），这一票没有增删它们，它们现在读的也是新的 `writes_of`。

第 4 条的落地三行（与改造前逐字相同）：

```
step=26 landing when=before view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511
step=28 landing when=after view_identity=b40ed4154a09133bb8b070bb7dabc45c4dd0c81cfcb82fd3c5efb37b7beb87d8 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511
[ ok ] the landing replaced the view cell it wrote
[ ok ] the landing moved the edit data over unwritten
[ ok ] the landing moved the history over unwritten
```

整份器械输出与基线逐行比过，三处不同，都不是这次改动带来的读数变化：`phases` 那一行里的墙钟 `ms`（负载）；被我删掉的那条 check；`store` 那两行的字节数（main 上账那一族把每格的字节重新算过）。第三处在临时工作树上并排跑过 main 与自己：`profile` 那一格 126 与 118，差 8 = `probe-main` 与 `15` 这两个目录名的长度差——profile 的 `source_path` 是 exe 相对的绝对路径（`…\wt\15\profiles\stable.json` 对 `…\wt\probe-main\profiles\stable.json`），不是代码差异。

旧树零改动：`git diff --stat 4f93f3ba -- src/session src/gui src/cli src/operators src/core src/control` 零行。
