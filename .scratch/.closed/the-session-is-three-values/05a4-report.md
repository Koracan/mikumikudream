# 05a4 报告：摘要那一族在新树上（digest / content_digest / timeline）

分支 `stageii/05a4-the-digests`，基线 `36d14122`。三条读数在新树上重写完毕：两条内容摘要的名字与时间轴那条读数。旧树一个字节没动（连那两段一起删的事留给删旧层那张票）。三条都是纯签名、写面为空，答案不带载荷。

## 一、三条的签名与答案

签名（`src/operators_next/the_digest_family.cpp`，四个形参、没有第五个）：

```cpp
AnswerNothing the_digest(const Params &, const EditData &, const session::View &, const session::EditStack &);
AnswerNothing the_content_digest(const Params &, const EditData &, const session::View &, const session::EditStack &);
AnswerNothing the_timeline(const Params &, const EditData &, const session::View &, const session::EditStack &);
```

答案形状按旧声明（`TheDigest` / `TheTimeline` 住在 `src/operators_next/the_reading_text.h`，文本在 `the_reading_text.cpp`）：

| 算子 | 可见性 | 形状 | 答案的格 | 参数 |
| --- | --- | --- | --- | --- |
| `digest` | Visible | `Digest` | `scope`、`value`（64 位十六进制）、`frame` | `scope`（必填，闭集）+ 三个销子 `frame`/`start_frame`/`preview` |
| `content_digest` | Visible | `Text` | 同一份文本（同一段实现、同一处文本出口） | 同上 |
| `timeline` | Internal | `Timeline` | `start_frame`、`end_frame`、`fps`、`end_pinned`、`pinned_end`、`camera_keys`、`camera_end` | 无 |

注册（`the_digest_family.cpp`：324、332、339 三行取实现，330、337、344 三行进表）：

```cpp
    Operator digest = a_digest_reading("digest", OperatorVisibility::Visible, the_digest);
    Operator content_digest = a_digest_reading("content_digest", OperatorVisibility::Visible, the_content_digest);
    Operator timeline = a_digest_reading("timeline", OperatorVisibility::Internal, the_timeline);
```

写面与纯度都是编译期自证（`the_digest_family.cpp:281-286`），没有一处手写：

```cpp
static_assert(writes_of_the_implementation<decltype(&the_digest)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_content_digest)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_timeline)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_digest)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_content_digest)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_timeline)>);
```

三条都真跑过（器械与输出见第四节第 8 条）。

**两个范围今天拒绝，这是这一票的射程事实，不是欠账**：三个范围的字节里只有编辑数据那一份就住在三份值里（`the_digest_family.cpp:122-138`）。`viewport_batch` 要的是装配出来的那一批字节，`frame` 要的是一帧蒙皮出来的那六份流——它们由机器算（求值器、视口装配），机器还在旧树里，所以这两条按名字拒绝并说清这一层没有画面、没有算过的帧。答案的文本仍然是完整的格子（`scope`/`value` 空、`frame` 为 −1），与 `evidence` 拒绝时同一形状。

## 二、每条读数的键由哪几格组成、为什么不是会话代号

| 读数（范围） | 缓存键 | 家 |
| --- | --- | --- |
| `digest` / `content_digest`（`edit_data`） | 不需要缓存键：摘要就是 `EditData::identity()` 自己（值造出来那一刻合成的身份），所以"再点一次名"一个字节都不算 | 值本身（`the_digest_family.cpp:126`） |
| `digest` / `content_digest`（`viewport_batch`） | 今天没有键（不算，也没有槽）：要落地时键是装配的版本 + 视图的画面键 + 编辑数据的身份 | 未落地 |
| `digest` / `content_digest`（`frame`） | 今天没有键（同上）：要落地时键是帧记事本那一条的身份（帧号、起始帧、预览、视图的帧键、编辑数据的身份——旧树 `TimelineFrameIdentity` 的那五格减去会话序号那一格） | 未落地 |
| `timeline`（末尾） | 一格：编辑数据的身份 `edit.identity()`。末尾要走的四样（每个动作的最后一个键、镜头轨、起始帧、末尾钉没钉）全在编辑数据里，所以值的身份就是它的整把钥匙 | `DerivedStore::TimelineEndSlot`（`derived_store.h:61,75`；`derived_store.cpp:61-69,146`） |
| `timeline`（其余格） | 不缓存：起始帧、fps、钉没钉、钉在哪、镜头轨的键数与末帧都是值的 O(1) 格子 | 值 |

为什么不是会话代号：会话代号数的是"这是哪一次运行/哪一次开档"（旧树两个发号器：工程层一个、时间线一个，A4 重复第 2 条），它对同一份内容重新打开一次就是另一个数，于是"同一内容同一答案"当场破——同一份文档第二趟会拿到另一个键，缓存落空是小事，键本身说错了才是大事。值的身份是内容自己的号：同一份字节重开、重算、换个会话，答案都一样。这一票里没有任何一格读会话代号，新树里也没有代号可读（已删）。

时间轴末尾那一格与 `state.end_frame` 走同一个取用点（`derived_store.h:118` 的 `the_end_of_the_timeline`）：一处算、一处缓存、两个读者（`the_digest_family.cpp` 与 `the_state_family.cpp:84`）。这是这一票顺手剪掉的一处重复走：状态快照里那一格原来每次重建都把每个动作的键重走一遍。

## 三、搬了哪几段算法

搬的是造答案那一段，编排按新会话重写：

| 旧处 | 搬过去的是什么 | 重写成什么 |
| --- | --- | --- |
| `src/operators/content_digest_operator.cpp`（181 行） | 范围的闭集（名字 + 说明）、"空值与 `None` 都算没点名"这条取参规则、三个销子（`frame`/`start_frame`/`preview`）的比较与那一段"摘要是这一次会话的字节的摘要"的措辞、sha256 形状检查（64 位小写十六进制）、未知名字按名字拒绝 | 闭集自己住在这一族里（不再借 `session::digest_scope_decls`）；取参用 `a_pinned_param` + `param_integer`（门已经拒过非整数）；三条范围各自从三份值里取字节，取不到的按名字拒绝 |
| `src/operators/session_rows.cpp:714-764`（`run_digest`） | "一条实现、两个名字"这条编排：`digest` 包 `content_digest`，答案格子填 scope/value/frame | 一个 `the_digest_of_a_call` 填一次，两条实现各取形状（`an_answer_of_the_digest`）；没有 `WritingContext`、没有 `borrow_session_for_operator`、没有 `OperatorAnswer::of_digest` 的 `shared_ptr` |
| `src/session/digest_sources.h/.cpp`（两个前台各自的六个方法） | 三个范围的语义（哪一个范围是哪一批字节） | 接口与两个实现整份不进新树：范围直接读三份值；`last_value_`/`last_frame_digests_` 这两格"结果挂在借条上"（A4 结果第 7 条）随之消失，答案的值是这一次调用的局部量 |
| `src/session/timeline_digest.cpp:410`（`edit_digest_now`） | "编辑数据的摘要就是值自己的身份"这一句事实 | 直接读 `edit.identity().hex()`，不借会话的访问器 |
| `src/operators/reading_operators.cpp:23-39`（`run_timeline`） | 时间轴那条读数的答案（末尾 = 时间视图画到的右边缘） | 代号 `generation` 删（会话代号已删）；起点、fps、钉没钉、镜头轨改从值的 `TimelineValue` 与 `EditData::camera_keys()` 现读；末尾走存储那一格（键是值的身份） |
| `src/session/reading_json.cpp:98-103`（`timeline_json`） | 这份答案的文本出口 | `the_timeline_text`，只剩九格中的七格（`surface` 与 `generation` 没有了） |

顺手把镜头轨那一半算术从 `the_values.cpp` 的匿名名字空间抬出来（`the_camera_keys` / `the_camera_track_end`，`the_values.h:18-21`）：末尾本来就是"动作的最后一个键与镜头轨"两者取大，这两句只许有一处。

删掉的格（如实记）：`content_digests`（旧 Digest 答案的第四格，"这一趟算了几份摘要"）。它今天是结构性的零——一个新树里唯一答得了的范围（编辑数据的身份）根本不算，而算它的那台机器还没搬；留一格永远为零的成本读数就是留一个死格。它原来的账（`session::content_digests_computed()`）在旧树里照旧，删旧层那张票一起收。

## 四、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；`mmdm_operators_next`/`mmdm_host_next`/`mmdm_session_next` 三个目标零警告（新文件 `the_digest_family.cpp` 348 行） |
| 2 | `mise run lint` | exit 0 |
| 3 | 注册与纯度 | 见第一节那两组行（`the_digest_family.cpp:324,332,339` 与 `:281-286`） |
| 4 | 键 | 见第二节：`edit_data` 的键是值自己的身份；`timeline` 的末尾一格键是编辑数据的身份；两个要机器的范围今天没有槽也没有键（没有写者的槽就是死格） |
| 5 | 旧树零改动 | `git diff --stat 36d14122 -- src/session src/gui src/cli src/operators src/core src/control tests` 零行；`git diff --numstat … \| wc -l` 为 0 |
| 6 | 产品侧不变 | `build/mmdm.exe` sha256 `be81056c6a837980a39248557be85489098baa5350c50cacdd22cd05b9fbb7e1`、`build/mmdm_gui.exe` `d5751368f6165a211b33beec6592cf0467853681d9cbc7e78100ba7e465a82c6`，与基线同一条；`./build/mmdm.exe --api-json` 仍 73 条（与基线那一份逐字节相同） |
| 7 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`dirty=no`、`stale=no`，exe 的 sha256 与基线同一条，结果文件 `build/test-results/20261112T152616Z-fast-j4.txt`；红模块名清单：无 |
| 8 | 三条真跑一次 | 临时目标（跑完已删除，树里不留）：空会话上 `digest scope=edit_data` → `{"scope":"edit_data","value":"dd3072a7…b6d511","frame":-1}`，那 64 位与 `state` 报的 `edit_identity` 同一条（值的身份就是摘要）；`scope=frame` 与 `scope=viewport_batch` 按名字拒绝；`scope=everything` 按名字拒绝；`--frame 0`、`--start_frame 12`、`--preview real-time` 三个销子各拒一次；`timeline` 答 `{"start_frame":0,"end_frame":0,"fps":30,"end_pinned":false,"pinned_end":0,"camera_keys":0,"camera_end":-1}`；把同一份值换成"末尾钉在 42"的另一份值再读，末尾答 42、存储那一格从"答第一份"变成"答第二份"、再回到第一份答 0——键就是值的身份。 |

第 8 条为什么不留成器械：这一轮不新增判据，树里也不该有一支没有 Python 读它的 exe。器械源码与输出留在 `build/tmp/`（未入库）。

## 五、下一票从这里接

1. `frame` 那个范围：等求值机器搬进新层（时间线机器那一票）之后接上——它交出来的六份流 + 合并那一位进帧记事本，键是那一刻的帧身份五格（帧号、起始帧、预览、视图帧键、编辑数据身份），今天旧树 `TimelineFrameIdentity` 里那一格会话序号（`timeline_digest.cpp:624`、`timeline_frame_cache.cpp:21`）在搬家时删掉。
2. `viewport_batch` 那个范围：等视口装配那一段进新层（前端那一票 / 装配解法），键是装配版本 + 视图画面键 + 编辑数据身份。
3. 注册点：这一族的钩子 `register_the_digest_family()` 今天没有调用者，与 `register_the_state_family()` 同命——装表那一段（进程启动时一处唯一的注册点）是前端搬过来的那一票的事。
4. 帧记事本那一格 `DerivedStore::frames` 今天还没有写者；摘要的 `frame` 范围接上时它就是写者，`the_frame_recorded_at`/`note_the_frame_recorded_at` 那一对不用改。
5. `settle()` 现在多丢一格（时间轴末尾，与档位同一层，都是一次读数的活）：`derived_store.cpp:105`。`derived_store_budget` 那条读数接上去时它已经在账里。
6. 旧树里这三条的声明与实现（`content_digest_operator.cpp`、`session_rows.cpp` 的 `run_digest`、`reading_operators.cpp` 的 `run_timeline`、`digest_sources.*`、`reading_json.cpp` 的 `timeline_json`）等删旧层那一票整段拿走；这一票一个字节没碰。
