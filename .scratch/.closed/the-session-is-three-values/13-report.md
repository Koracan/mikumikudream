# 13 报告：落地只有一个函数

分支 `stageii/13-one-landing`，基线 `a58b494c`。三个提交：写面表搬到载荷旁边（`7f873488`）、落地收成一个模板（`492c0559`）、这份报告。

## 一、新形状

写面表与六个载荷住在一起（`src/session_next/written.h`）：`Writes` 三个布尔、`the_face_of<Written>` 六个特化。算子层那份表没了，`operators_next/the_answer.h` 只留一句 `using session::Writes;` 与一个引用 `session::the_face_of<Written>`。

`Session` 只剩一处友元：

```cpp
template <class Written> friend Session land(Session &&onto, Written parcel);
```

落地只剩一个模板（`src/session_next/landing.h`），三行，每行一格：

```cpp
template <class Written> Session land(Session &&onto, Written parcel) {
    return Session(the_parcel::the_landed_cell<EditData>(onto.edit_, parcel),
                   the_parcel::the_landed_cell<View>(onto.view_, parcel),
                   the_parcel::the_landed_cell<EditStack>(onto.history_, parcel));
}
```

"带没带这一格"由成员说：`the_member<Written, Cell>` 是成员指针探测（`std::void_t`），载荷有 `edit`／`view`／`history` 这个成员就是那一格，没有就是空成员指针；`the_landed_cell` 用 `if constexpr` 分两支——带就把载荷那份移进来，不带就把落地那份移过去。于是"哪几格"这件事有两个读者、一份事实：落地读成员（结构），算子注册读 `the_face_of`（表），表与成员由同一批 `struct` 一起声明，不会各写各的。

口那一行没动：

```cpp
return std::visit([&onto](auto &cells) { return session::land(std::move(onto), std::move(cells)); }, written);
```

`WrittenCells` 的六个 alternative 各实例化一次模板；口仍然不认识三格。

## 二、为什么口不拿三格

把三格的所有权整个交给消费者，等于把"未写的格从落地那份移过去"这条规则从会话层搬进口。口是通用的：它跑任何算子、不认任何一格，一旦它开始按写面重组会话，"一个落地点"就从结构变成纪律——以后每个进口的答案类型都要被口拆一遍，六种形状（将来七种）的分支从一份可评审的文件散进口的每次调用里。

而私有从来不是这条不变式的保障：`Session` 的构造函数是公开的。真正保障它的是"全仓只有一处做这件事，且它在一份可评审的文件里"。所以这一票收的是仪式——六个友元、六个重载——不是那条规则。

## 三、第七种载荷在哪改、哪不改

假设加一种"写视图与编辑史"的载荷：

要改两处。

1. `src/session_next/written.h`：加 `struct TheViewAndTheHistory { View view; EditStack history; };`，再加一个 `the_face_of` 特化。写面是载荷自己的事实，所以与载荷同处。
2. `src/operators_next/the_answer.h`：加别名 `using AnswerTheViewAndTheHistory = TheAnswer<session::TheViewAndTheHistory>;`，并把它加进 `WrittenCells` 那个 variant——口靠它抹掉形状，它是"今天有哪几种形状"的唯一清单。

另外实现这个新形状的那个算子自己（返回那个别名，填它带的那几格），这是新形状本来就该有的东西。

不改：`src/session_next/session.h`（那一处友元是函数模板）、`src/session_next/landing.h`（落地只问载荷带没带这一格，不问它是第几种）、`src/operators_next/the_door.cpp`（`std::visit` 按 alternative 各自实例化）、旧树、器械。

## 四、验收

命令与输出：

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0（全档，含器械 `build/shadow_tree_runs.exe`） |
| 2 | `mise run lint` | exit 0 |
| 3 | `git grep -n "friend Session land" -- src` | 一行：`src/session_next/session.h:22` |
| 4 | `git grep -c "Session land(" -- src/session_next` | `landing.h:1`（定义）、`session.h:1`（那处友元），合计两处=一份声明一份定义 |
| 5 | 左值落不下去 | 见下 |
| 6 | `./build/shadow_tree_runs.exe` | 落地两步读数与改动前逐字相同，见下 |
| 7 | `mise run test --tier fast --no-build -j 2` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，HEAD `492c0559`，`stale=no` |
| 8 | 旧树 | `git diff --stat -- src/session src/gui src/cli src/operators src/core src/control tests` 零行；`tests/the_shadow_tree_runs.cpp` 一个字节没动 |

左值那一半先红：把 `session::land(the_session, std::move(parcel))`（`the_session` 是左值）放进一份临时 TU 编：

```
build/the_lvalue_probe.cpp(8,68): error: no matching function for call to 'land'
    8 | void probe(Session the_session, TheView parcel) { Session landed = mmdm::session::land(the_session, std::move(parcel)); }
      |                                                                    ^~~~~~~~~~~~~~~~~~~
src/session_next/landing.h(44,34): note: candidate function template not viable: expects an rvalue for 1st argument
```

同一时刻 `mise run build` exit 0（上表第 1 行），这份临时源码不在树里（落在 `build/`）。

落地那两步的读数（step=7 落地前、step=9 落地后，与改动前逐字相同）：

```
step=7 landing when=before view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511
step=9 landing when=after view_identity=b40ed4154a09133bb8b070bb7dabc45c4dd0c81cfcb82fd3c5efb37b7beb87d8 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511
```

整份器械输出两份逐行比过：只有 `phases` 那一行的墙钟 `ms` 变了（那是负载，不是判定），其余 41 行一模一样；13 步 0 失败，exit 0。

注释只写在必须写的地方：`written.h` 那一句说清"写面只在载荷旁边命名一次、落地读的是成员"；`landing.h` 那两句说清"载荷带哪一格由成员决定"与"落地收右值引用，左值编不过"；`Writes` 上那一句说明空写面的含义。别处没有新注释。
