# 15: 答案是一个类型，不是六个载荷（照 ADR-0060）

**What to build:** 现在写面由六个命名载荷表达（`Nothing`/`TheView`/`TheEdit`/`TheBoth`/`TheHistory`/`TheBothAndTheHistory`）加六个 `land` 重载（13 票已把重载收成一个模板，但六个载荷还在）。ADR-0060 写的是：

```
answer_of_the_call(params, const EditData &document, const View &view, const EditStack &history)
    -> Answer | AnswerWith<EditData> | AnswerWith<View> | AnswerWith<EditData, View> | ...
```

也就是：**写面就是返回类型的模板实参**。六个载荷与 `WrittenCells` 那个 variant 一起消失。

**Blocked by:** 05a6（账那一族）落地

**Status:** ready-for-agent

- [ ] `Answer`（不写）与 `AnswerWith<Written...>` 两个类型，替掉六个载荷与 `WrittenCells`
- [ ] `writes_of<AnswerType>` 由模板实参算，没有第二份表
- [ ] `land` 只有一个模板，处理 `Answer` 与任意 `AnswerWith<...>`
- [ ] 口的类型擦除换成"每个实现一个 thunk"，不再有 variant + `std::visit`
- [ ] 全部族文件、器械跟着改；产品侧一字不动
- [ ] 器械 32 步读数里"写面由返回类型算出"那一行照旧绿
- [ ] 旧树零改动

## 形状（要执行者按这个写，别自由发挥）

```cpp
//  answer.h
struct Answer {                        // a call that writes nothing
    ReadingShape reading;
    std::vector<LogLine> log;
    std::vector<OutputFile> outputs;
};

template <class... Written>            // a call that writes those cells, and only those
struct AnswerWith {
    ReadingShape reading;
    std::vector<LogLine> log;
    std::vector<OutputFile> outputs;
    std::tuple<Written...> cells;

    EditData &edit();                  // 只在 <EditData> 里成立
    View &view();
    EditStack &history();
};

template <class AnswerType> struct writes_of;                 // Answer → 空；AnswerWith<...> → 由实参算
template <class... Written> Session land(Session &&onto, AnswerWith<Written...> &&answer);
```

落地的三格各一句，借 13 票那个探测手艺：这一格在 `Written...` 里就移载荷那份，不在就把落地那份移过去。

口的类型擦除：每个实现注册时生成一个 thunk，跑实现、落地、把门要的东西交出来（落地后的会话、reading、log、outputs、写面）；`Operator` 只看见这一个类型。`std::visit` 与 `WrittenCells` 一起删。

## 为什么这么改（ADR-0060 的原话）

"写面等于返回类型（三种载荷……），注册时由类型算出来，所以声明与真实没有第二个地方可以写错。" 六个命名载荷让"写面"有了一张表要维护；模板实参让它没有表可维护。

## Comments

这一票会碰每一个族文件（它们都在返回 `AnswerNothing`）。先做形状（`answer.h` + `land` + 口 + 一个族当样板），跑绿，再机械改其余族；每改一族编译一次，别一次改完再编——错误会挤在一起。

08（史三写者）在这票之后重派：它要在 `AnswerWith<EditStack>` 与 `AnswerWith<EditData, EditStack>` 上写。
