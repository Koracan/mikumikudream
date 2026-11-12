# 08 报告：史有三个写者

分支 `stageii/08-the-history-has-three-writers`，基线 `55738326`。

提交：`dfac99c0` 三个写者、注册的那两扇门与作用域收尾的检查点；这一份报告与 `progress.md` 的读数。

## 一、三条算子

| 名字 | 实现（`src/operators_next/history_family.cpp`） | 返回类型 | 写面 |
| --- | --- | --- | --- |
| `push_checkpoint` | `the_checkpoint_of_this_scope`（31） | `AnswerWith<session::EditStack>` | `{false, false, true}` |
| `undo` | `the_step_back`（111） | `AnswerWith<EditData, session::EditStack>` | `{true, false, true}` |
| `redo` | `the_step_forward`（116） | `AnswerWith<EditData, session::EditStack>` | `{true, false, true}` |

写面由实现的答案类型算出来，这三行就是那件事的读数（`history_family.cpp:128-130`）：

```cpp
static_assert(writes_of_the_implementation<CheckpointWriter> == Writes{false, false, true});
static_assert(writes_of_the_implementation<StepBackWriter> == Writes{true, false, true});
static_assert(writes_of_the_implementation<StepForwardWriter> == Writes{true, false, true});
```

算术一行都没有抄：检查点调 `EditStack::push_the_checkpoint`，撤销/重做读 `entry_above` / `entry_below` /
`value_above` / `value_below`，再在副本上调 `set_cursor`。值本身是持久化结构，副本是句柄与索引，不是每格
32 KB 的树。

三条都按新形状收尾：

- 检查点只交编辑史。身份没动时 `push_the_checkpoint` 返回假、那一层记下的增量一并作废，答案里 `checkpoint:false`
  并说清原因。
- 撤销与重做交编辑数据与编辑史。游标站在哪一格，就交那一格的编辑数据（撤销交上面一格的值，重做交下面一格的值）。
  撤销/重做**不写视图**：视图是看的方式，撤销是内容与史的事。
- 手上那份编辑数据还不是一格（这一层写过、没收尾）时，撤销与重做按名拒绝，理由与 ADR-0061 那句一致；要中途要
  一步，脚本按名喊 `push_checkpoint`。
- 拒绝时答案交回它读到的那两份值：答案类型说的是"这一类调用可以写这两格"，类型里没有运行时的开关。代价写明白：
  一次被拒的撤销会复制一份编辑数据与一份史，拒绝因此不便宜。

## 二、"只有这三条能写史"钉在哪

编译期**没法**写一个覆盖全程序的 `static_assert`：实现散在十几个族的匿名命名空间里、名字拿不到，C++ 也没有
对全体实现的反射。所以钉在注册处，用的是类型本身：

1. 普通的注册门 `Operator::set_the_implementation`（`operator.h:123-127`）里一条 `static_assert`：写面含史的
   实现编不过，报文是"a face that writes the edit history enters through set_the_history_implementation"。
2. 写史的那一扇门 `set_the_history_implementation`（`operator.h:130-136`）只收一个 `HistoryWriterKey`
   （`history_family.h:19-29`）：它的构造函数私有，友元只有 `register_the_history_family`。别的族拿不到这个键，
   也就进不了这扇门。
3. 于是"本族之外没有 `AnswerWith<EditStack>`"是编译期事实：随便哪个实现返回带史的答案，走第一扇门是断言失败，
   走第二扇门是没有键。全仓三处 `set_the_history_implementation` 都在 `history_family.cpp:146,155,163`。

两处专门造的红色（临时探针，跑完已删）：

```
..\src\operators_next/operator.h(124,23): error: static assertion failed due to requirement
  '!writes_of_the_implementation<... AnswerWith<mmdm::session::EditStack> (*)(...) >::history':
  a face that writes the edit history enters through set_the_history_implementation
1 error generated.
```

```
..\tests/the_shadow_tree_runs.cpp(186,78): error: calling a private constructor of class 'mmdm::operators::HistoryWriterKey'
..\src/operators_next/history_family.h(27,5): note: declared private here
..\tests/the_shadow_tree_runs.cpp(255,47): error: calling a private constructor of class 'mmdm::operators::HistoryWriterKey'
2 errors generated.
```

两处都值得记下来的坑：

- 第一版把门钉在实现的类型上（`the_history_is_written_by<decltype(&实现)>` + 只在族里给定义，靠链接失败挡人）。
  撤销与重做是两个自由函数、签名相同，`decltype(&f)` 是**同一个**函数指针类型，两条特化因此是同一个符号
  （`redefinition of 'the_history_is_written_by<...>' ...`），门还会放过任何同签名的第四个实现。类型不是实现的身份。
- 键的构造函数要是 `= default`，它在 C++17 里仍是聚合，聚合的花括号初始化不走构造函数、也不看访问控制，外面
  `HistoryWriterKey{}` 照样编得过。换成用户提供的私有构造函数才真的关上门（`history_family.h:25-27`）。

仓库里能读到的另一面：`git grep --untracked -n 'AnswerWith<session::EditStack>\|AnswerWith<EditData, session::EditStack>' -- src tests`
只有 `answer.h` 那条形状断言与 `history_family.cpp` 里的签名与局部，没有第四处。

## 三、检查点：谁推、何时推、身份没动怎么判

**谁注册。** 宿主。`SessionHost` 持有一个 `CheckpointOnClose` 成员（`session_host.h:27-41`），构造时向口登记、
析构时注销（`session_host.cpp:12-16`）。理由不是"宿主管会话"这句口号，而是三条具体的：

- 检查点要落在一份会话上，而口之外的会话只有宿主手里那一份；监听者不拿会话，就只能从环境里取，而"从环境里取
  会话"是这一轮要消灭的形状。
- 这是"这一次运行"的事：宿主是一次运行造一次，口是进程里的一份；结点跟着会话走，不跟着口走。
- 登记顺序有意义：宿主比界面层早造，所以一次点击的调用播报里，检查点先落地、后面的监听者再看会话
  （`session_host.h:15-26` 写的也是这三条）。

**何时推。** 口的两个播报落进同一个 `push`：

- 一次调用自己就是最外层作用域：`note_the_call`，条件是 `depth == 1 && status == Ran && writes.document`
  （`session_host.cpp:29-38`）。写面里没有编辑数据的答案不可能让值动过，所以读、写视图、推检查点自己都不叫门。
- 一段脚本收尾：`note_the_scope_closed`，条件是 `!it_was_one_call && !last_write.empty()`
  （`session_host.cpp:37-46`）。一次调用的那一层已经在它自己的播报里推过了，这里只管脚本。
- `last_write` 由口记，且只记**没有拒绝**的那一条（`door.cpp:174-179`）：拒绝的答案什么都没做，不该给下一格
  起名字。这一行是这一票顺带改的口，理由就在这句里。

**身份没动怎么判。** 判在值自己的算术里，不在监听者里：`src/session/undo.cpp:195-201`

```cpp
bool EditStack::push_the_checkpoint(std::string label, const EditData &value) {
    if (value.identity() == history_cell_identity()) {
        unclaimed_.clear();
        return false;
    }
    ...
```

监听者只问"这一层有没有可能是一步"（有调用声明写编辑数据），不替值判断。原因有一条是硬的：净变化为零的那一层
记下的增量必须在**同一个地方**作废；监听者若按身份自己短路，那些增量就留到下一格上去了（ADR-0061 第 9 行禁的
正是这个）。所以"身份没动就不推"落在 `push_the_checkpoint` 的第一次比较上：格子不压、增量丢掉，答案说
`checkpoint:false`。读数里 `step=37` 那一行就是它（同一份值、深度不动）。

**递归纪律。** 口在通知监听者时把深度还停在 1（`door.cpp:107-123`，`DepthGoesDownLast` 在监听者之后才减），
检查点那条调用因此在深度 2 上开、在深度 2 上收；它自己的收尾过不了"深度 1 才播报"这一关，递归停在结构上。
读数：`step=35` 一次调用只长出 1 格，`step=42` 一段两笔的脚本也只长出 1 格。

## 四、真跑一次

器械 `tests/the_shadow_tree_runs.cpp` 里接了三样：注册这个族、把三条写者的写面从注册表读出来、造一个**器械
自己的**编辑数据写者（`instrument_rewrite_the_camera_source`，把时间线的起始帧挪一格；带一个 `leave_it_alone`
开关把原值交回，用来跑"身份没动"那一支）。它是工具不是判据：注册为 `Internal`，不在产品的表里。

```
step=33 history when=start edit=dd3072a728a3c819 depth=0 cursor=0
step=35 history when=after-one-call edit=d527d3e2b1fc7ba6 depth=1 cursor=1
step=37 history when=after-a-value-that-did-not-move edit=d527d3e2b1fc7ba6 depth=1 cursor=1
step=41 history when=in-the-script edit=63823f77150c7919 depth=1 cursor=1
step=42 history when=after-the-script edit=63823f77150c7919 depth=2 cursor=2
step=44 history when=undone edit=d527d3e2b1fc7ba6 depth=2 cursor=1
step=46 history when=redone edit=63823f77150c7919 depth=2 cursor=2
step=48 history when=after-nothing-to-redo edit=63823f77150c7919 depth=2 cursor=2
```

读法：一次调用（35）长一格；同一份值交回去（37）不长格；脚本里两笔（38、39）在脚本开着时都不是步（41），收尾
只长一格（42）；`undo`（44）把游标从 2 移到 1、交上游标现在指的那份值（`d527...`），深度不变；`redo`（46）回到
`6382...`；到顶再 `redo`（48）按名拒绝，什么也没动。

脚本里写完马上撤销那一支（`step=40`）也跑了：

```
step=40 reading name=undo shape=Text door=operator-failed ok=no refused=yes refusal="undo stack: there is no step to undo yet - this scope wrote the edit data and has not closed, and one step is one scope (a script pushes a checkpoint of its own by name to make one sooner) (depth=1, cursor=1)" text={"action":"undo","landed":false}
```

三条算子的写面在器械里也是读出来的：

```
face name=push_checkpoint document=no view=no history=yes
face name=undo document=yes view=no history=yes
face name=redo document=yes view=no history=yes
```

整份器械：`steps=48 failures=0`（79 条 `[ ok ]`、0 条 `[FAIL]`），exit 0。接之前是 `steps=32`。

## 五、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；改了的那几份 TU 重编后日志里 `warning` 零条（`grep -ci warning build/build-final.log` → `0`），全档 396 个目标在盘上 |
| 1 | `mise run lint` | exit 0 |
| 2 | 三条注册 + 三条写面断言 | 见第一、二节；器械的 `face name=...` 三行 |
| 2 | "只有这三条能写史" | 两扇门 + 私有键，见第二节；两处探针红分别是 `static assertion failed` 与 `calling a private constructor` |
| 3 | 谁推、何时推、身份没动 | 见第三节；代码位置 `session_host.cpp:12-46`、`door.cpp:107-123,174-179`、`src/session/undo.cpp:195-201` |
| 4 | `./build/shadow_tree_runs.exe` | exit 0，`steps=48 failures=0`，读数见第四节 |
| 5 | `git diff --stat 55738326 -- src/session src/gui src/cli src/operators src/core src/control` | 零行 |
| 6 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586b…` / `d73c62a1…`，与基线逐字相同 |
| 6 | `./build/mmdm.exe --api-json` | 73 条，`mmdm.api/26`，与基线那份逐字节相同（`cmp` 无输出） |
| 7 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0；红模块清单：无 |
| 8 | 本文件 | — |

## 六、注释

只写在"代码本身看不出为什么必须这样"的地方：

- `history_family.h` 三处：名字常量为什么只写一次（宿主与注册都读它）；这条钩子注册什么、一条都不写视图；
  键为什么私有、构造函数为什么是用户提供的（聚合那一坑）。
- `history_family.cpp` 三处：检查点由值自己判是不是一步、增量的去留；撤销与重做为什么共用一个实现、拒绝的
  那一条规则；写面读数那三行为什么算证明。
- `operator.h` 两处：普通门拒绝写史的答案、写史的门只收那把钥匙；`install_the_implementation` 没有新注释。
- `door.cpp` 一处：拒绝的答案什么都没做，不该给下一格起名字。
- `session_host.h` 一处（类的三段）：谁注册与为什么是宿主、"两个播报落进一次推"、递归停在深度上。
- `session_host.cpp` 三处：推一次由值来判、一次调用自己就是一层、脚本那一层与 `last_write` 的含义。
- 器械两处：器械自己的编辑数据写者是什么、第四节那段读数在量什么。

## 七、代价与差别

- 拒绝不便宜：答案类型没有运行时的"这次不写"开关，被拒的撤销/重做要把读到的那两份值交回去（复制）。换来的是
  写面只有类型一处。
- 口是按名字找实现的，所以"全仓只有三个写者"钉在注册处而不是链接处；写史的门收的那把钥匙由族里的钩子独家
  制造。代码里若有人真的在自己的 TU 里把 `set_the_history_implementation` 用别的钥匙再打开一次，那不是这套
  机制能挡的——但那要动 `history_family.h` 里的友元或复制一把现成的钥匙，是一件看得见的事。
- `--api-json` 不变：新产品还没切到新层，产品侧 73 条与两个 exe 的字节与基线相同。
- `progress.md` 的读数从 23/50 改成 26/47，08 那一行删掉；测量那一行补一句：检查点用常量注册，grep 要认常量。
- 器械里 `identity_cells` 被 clang-format 顺手折成三行，是格式化，不是语义。
