# 32: 会话只剩两份输入，算子拿值与声明表说的那几种权限

**What to build:** `AppSession` 的数据成员只有编辑数据与视图两份；算子不再收 Context 也不收会话接口，它收两份（或三份）值与本次调用的参数；写哪一份由声明表那四种之一说，而声明与真实的移动由口在调用两头用身份比出来。

**Blocked by:** 22

**Status:** open

## 权限是四种，不是两种

编辑权限分四种（`Writes {document, view}` 已经就是这四种，且已印进 `--api-json` schema 24）：

1. 两份都不写；2. 只写编辑数据；3. 只写视图；4. 两份都写。

四种都允许读写派生存储，也都允许读编辑数据与视图。所以不存在 readonly 与可写两种算子这种分法；那两个类型（`ReadingContext`、`WritingContext`）与那个接口（`struct Session`）一起删。

- [ ] 算子参数统一成：编辑数据、视图、派生存储（都非 const）加本次调用自己的参数（surface、viewport、gesture、restore）。删掉 `ReadingContext`、`WritingContext`、`SessionBorrow`、`struct Session` 以及 readonly 那一层的全部残迹（`the_session_of` 22 行、`the_session_read`、`the_session_this_call_reads`）
- [ ] 权限住在类型里，不在运行期的比较里。算子的返回类型就是它的写面：
      `Answer`（两份都不写）、`AnswerWith<EditData>`（只写编辑数据）、`AnswerWith<View>`（只写视图）、`AnswerWith<EditData, View>`（两份都写）；声明表那一格由类型算出来（`writes_of<F>()`），没有第二个地方可以写错，也不存在运行期的 unauthored write 事故
      —— 只读算子交不出 `EditData`，因为它的返回类型里没有那一格；声明要写却没交的人拿不到注册表的那一格
- [ ] `AppSession` 的成员只剩 `edit_` 与 `view_`；今天另外 12 格按下表搬走或删掉
- [ ] 依赖箭头翻正：`operators` 依赖 `session`（算子要两份值的真身），`session` 只依赖 `core`；环从 `bake` 那两处 include 断掉（它用的是 `OperatorProgress` 这个值类型，搬去 core）
- [ ] 会话说不动算子就别说：12 处 `OperatorDoor::call`（`edit_seam.cpp` 5 处、`digest_sources.cpp` 2 处、`app_session_readings.cpp` 1 处、view 记账 2 处、`door_scope` 读 2 处）搬去宿主
- [ ] 判据：一次调用动了没声明的面就红；四种各一例绿；派生存储在四种里都能写（同一把键给同一份字节由票 26 的 `test_427` 守着）

## 那 12 格的去处（今天 `app_session.h:812-838`）

| 格 | 去处 |
| --- | --- |
| `host_`（宿主事实） | 宿主 |
| `derived_`（派生存储引用） | 删；存储作为算子的第三份参数 |
| `borrow_` | 删 |
| `the_project_`（工程文件层） | 宿主 |
| `write_back_`、`carried_` | 删（算子握着会话，落完就完） |
| `edit_gestures_`、`the_gesture_is_ours_` | 本次调用的参数 |
| `profile_choice_`、`physics_profile_` | 宿主（这一跑的形状） |
| `render_device_`、`the_device_was_asked_` | 宿主 |
| `export_mutex_`、`export_last_`、`export_jobs_`、`export_hold_taken_` | 宿主 |
| `last_error_` | 宿主 |
| `picture_version_`、`the_picture_version_is_held_` | 票 22 已收成 `AppPictureInHand` 一格；该格整体搬宿主（`handed_to_the_widget` 是宿主事实） |

## `SessionCache` 也不是会话的

今天 `SessionCache` 九格（`state`、`row_model`、`assembly`、`picture`、`product_evidence`、`camera_digest_matrices` 与 `camera_digest_value`、`parsed_graphs`、`camera_track_end` 与 `live_end`）里，除 `picture.handed_to_the_widget` 外全是按身份作答的派生量——它们该进派生存储（那五类账本正是为它们分的），会话不该另有一份。

- [ ] 把 `SessionCache` 的派生格并进派生存储，会话上不留缓存；`picture` 那一格搬宿主
- [ ] 读数：会话说 `session_cache` 的行数归零；存储的 `held=` 预算读数更新并解释

## Comments

来源：用户的口径——两个 Context 是旧的 `readonly` 声明格的化石，会话数据拆成两份值之后它们就该跟着改；`AppSession` 的数据应当严格等于两份输入的正交并，任何例外都说明没拆干净；派生存储本来就住宿主（`src/control/host.h:92`，`src/cli/temporary_session.cpp:41`），所以它也应当是算子的参数，而不是会话上的一格引用。本票吸收票 23、24b、25。

作废记录：本票有两版作废——第一版要求读上下文里没有会话、两步 cast 编不过（把纪律问题当类型问题，且那是为保住一条不存在的墙）；第二版要求算子继续看不见会话、把 View 下沉 core（同样的墙，还要搬 40 个文件）。两版都不做。

## 两条自洽的路，得选一条（这是本票开工前唯一的岔）

把 Context 与 `struct Session` 都删掉之后，`take_the_edit` 由谁喊，决定两张不同的图：

**(A) 只给值**：算子收 `const EditData &`、`const View &`、`DerivedStore &` 与本次调用的参数，把新值交回来（`Answer` 里带 `std::optional<EditData>` 与 `std::optional<View>`），由 driver（会话或口）落到 `take_the_edit` 与 `take_the_view`。

- 依赖图不变：`operators → core`、`session → core + operators`（会话是 driver，它驱动的正是方法族）。不用翻箭头、不用断 `bake` 的环、不用搬 12 处 door 调用。
- 代价：`View` 要从 `src/session` 搬进 `core`（它是纯值，本来就该在那儿）；111 个算子的签名改成收值、交值。
- 好处：落地点仍只有一处（driver 喊）；算子由值即可驱动，单测不必链 `mmdm_session`。

**(B) 手里握着会话**：算子收 `AppSession &`，自己落到 `take_the_edit`。

- 依赖图要翻：`operators → session`；于是 `session → operators` 的 12 处（`edit_seam` 等）必须搬去宿主，`bake → operators` 与 `session → bake` 成环、必须断。
- 代价大得多，且落地点从一处变成 111 处（每个可写算子自己喊）。

我的建议是 (A)：它同时满足三条口径（没有 Context、会话只有两份输入、派生存储是参数），又不必翻依赖、断环、搬 driver；`take_the_edit` 仍在 driver 那一处，撤销与结算仍只有一条路。

## 拆成两票做（无论选哪条，顺序一样）

- **32a 值下沉与参数形状**：把 `View` 与本次调用的参数类型搬进 `core`；算子签名从 Context 改成值；删 `ReadingContext`、`WritingContext`、`SessionBorrow`、`struct Session`；声明表四种由调用两头比身份来守。做完这一票，(A) 的依赖图已经成立。
- **32b 会话只剩两份输入**：`AppSession` 那 12 格按上表搬走或删掉；`SessionCache` 的派生格并进派生存储、画面那一格搬宿主；读数：会话说 `session_cache` 的行数归零、成员就是 `edit_` 与 `view_`。

## 为什么不是运行期比身份（被否掉的那条）

运行期比身份有两个毛病，都不是能用判据补的：①把编译期能定的事推到运行期；②它证明的是这一次调用在这个场景下没动那一面，永远证不出这个算子不改那一面——绿色只说明今天这条判据没走到会写的那条路。

所以权限必须在签名里：

- 写面等于返回类型。`Answer`、`AnswerWith<EditData>`、`AnswerWith<View>`、`AnswerWith<EditData, View>` 四种；注册时由类型映射出声明表那一格（一个 trait，两处不会打架）。
- 编辑数据与视图在四个签名里都是 const 引用（读得到，改不了）；派生存储在四个里都是非 const（缓存不是输入）。
- 于是这个算子不写文档是编译期结论：它写不出来。判据侧只需一条表等于 trait 的普查，加一个把只读算子改成返回值就编不过的反证。

这一条同时决定了上一节那个岔口：(A) 只给值是唯一能这么表达的；(B) 手里握会话要靠四种会话引用类型来表达权限，那又变成了 Context。

## 定义（用户改定）：会话持有的数据就是三份值的正交并

`AppSession` = `EditData` 与 `View` 与 `EditStack` 的正交并。撤销史是值（entries 与 cursor），不是缓存、不是宿主事实；它是第三份主题，不再是例外。

由此一个直接后果：写面从两个 bool 变成三个 bool（document、view、history），于是声明表是 8 种，不是 4 种。今天的四种只是没有算子写撤销史的巧合。

- [ ] 写面三个 bool，类型上是 `AnswerWith<...>` 的三种可选载荷（document / view / history），注册时由类型算出来；`--api-json` 印三格
- [ ] 判据：八种组合各有一个例子（不必八条判据，但注册表要能说出八种都存在）；撤销与重做落在 `history` 那一格，是否算算子由下一节定

## 那 135 个方法去哪（量过的分类）

今天 `app_session.h` 838 行、12 个 cpp 共 5650 行；成员声明 135 条：76 条 `AppOutcome`（动作）、64 条读数、18 条 void、7 条 override。按它到底在做什么分七类：

| 类 | 判据 | 去处 | 量 |
| --- | --- | --- | --- |
| 落地点 | 把一份新值交给会话 | 自由函数 `take_the_edit` 与 `take_the_view` | 2 |
| 算子本体 | 一次调用对应表里的一行 | 搬进该算子自己的实现文件 | ~30 |
| 读数 | 从三份值与存储算出答案 | 同上（读数是算子，不是会话的方法） | ~30 |
| 界面级串 | 一次用户动作为了好几步 | driver（GUI 的 action、控制口 dispatch、CLI） | ~35 |
| 宿主副作用 | 对话、导出线程、设备、上一句错 | 宿主 | ~10 |
| 撤销史操作 | 读写 `EditStack` | 三份值上的自由函数，或算子（见上一节） | ~4 |
| 借条机器 | 造票、开合手势、报账 | 删 | ~7 |

于是 `mmdm_session` 从 5650 行缩到几百行（三份值、两个落地点、撤销史的自由函数），其余分散到算子文件与宿主里——是搬家，不是重写。

## 定案：箭头转向（operators 依赖 session），值不上沉

领队早先提的把 View 与 ticket 下沉 core 作废——那条的理由（保住算子看不见会话的那堵墙）被用户否了：没有人要求过那堵墙。定案是把箭头转向：

`mmdm_operators` 依赖 `mmdm_session`（算子要两份输入的真身与撤销史），`mmdm_session` 不再依赖 `mmdm_operators`。`View` 留在原处。

转箭头要求三个模块先摘掉对 operators 的依赖，摘不掉就成环：

| 模块 | 今天为什么链 operators | 摘法 |
| --- | --- | --- |
| `eval` | 4 个算子实现文件（745 行） | 搬进 operators；eval 只留纯求值 |
| `bake` | 只用了 `operators/progress.h`（值类型） | 把 progress.h 下沉到 core |
| `session` | 10 个算子实现文件（865 行）加 12 处驱动（edit_seam 等） | 实现文件搬进 operators；12 处驱动搬去宿主 |

上层的 `gui`（10 个文件 3445 行）、`control`、`cli`、`render` 自己的实现留在原处——它们本来就在 operators 上面，箭头转向不影响它们。

## 五步，每步自己绿

1. 值下沉（不动箭头）：`cpu_render/display_options.h`、`eval/math.h`、`eval/camera.h`、`eval/gesture_override.h`、`session/editor_camera.h` 与 `operators/progress.h` 搬进 core（都是纯值，各自只依赖 core 或彼此）。
2. 实现搬家：eval 那 4 个文件、session 那 10 个文件搬进 `src/operators/`，CMake 跟着改；编译错误会精确指出剩下的驱动处。
3. 驱动搬家：session 里 12 处 `OperatorDoor::call`（edit_seam 443 行、digest_sources 257 行、readings 与 view 那几处）搬到宿主（gui action、control dispatch、cli）。
4. 翻箭头：CMake 里 `mmdm_operators` 依赖 `mmdm_session`，删掉 session/eval/bake 对 operators 的依赖，全树构建。
5. 收形状：删 `ReadingContext`、`WritingContext`、`SessionBorrow`、`struct Session`；算子参数变成三份值与本次调用的参数；`AppSession` 只剩三份值；135 个方法按票面那张表分流。
