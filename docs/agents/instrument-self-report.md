# 器械自报行

`src/` 里的内部事实（注册表装了哪几行、每行有几条声明、哪些算子带哪些参数、这台前台的入口表有哪几行）不靠判据打开源码读，靠一个测试档的器械 exe 在 stdout 上自报。器械不进包，所以这份出口不是产品面：它只对判据负责。

## 行形

一行一件事实，每行带名字与格数。下面这份是版本 1：

```text
INSTRUMENT version=1 lines=<这一次一共打了几行> cells=2
PROBLEM <一句话>
MODULE name=<模块> declarations=<这一份清单有几条声明> cells=2
DECLARATION name=<算子> module=<模块> cells=2
OPERATOR name=<算子> visibility=<visible|internal> readonly=<0|1> answer_carries_data=<0|1> params=<n> cells=5
PARAM name=<参数> operator=<算子> required=<0|1> type=<参数类型> cells=4
SESSIONCHECK name=<这一条自检> ok=<0|1> cells=2
SESSIONCELL name=<会话状态那一格的格名> when=<Always|WithTheSession|...> cells=2
SESSIONDECL name=<会话动作> kind=<Action|NamedReading|Count> live_session=<0|1> creates=<0|1>
            face=<算子名|-> visibility=<visible|internal> params=<n> impl=<n> cells=8
ENTRY name=<入口> visibility=<visible|internal> params=<n> cells=3
ENTRY_PARAM name=<参数> entry=<入口> required=<0|1> takes_value=<0|1> repeatable=<0|1> cells=5
BEAT name=<这一段的名字> advanced=<0|1> fk=<n> write_backs=<n> after_physics=<n> same_frame=<0|1>
     edit_unchanged=<0|1> on_cursor=<0|1> pose=<摘要> cells=9
PROJECT name=<这一段的名字> generation_before=<门在调用两头读到的代次> generation_after=<同一个号>
        session_before=<器械在调用前后直接问会话拿到的代次> session_after=<同一个号>
        project_after=<调用之后项目那一格|-> status=<判词> cells=7
KEEP name=<测点> frames=<n> beats=<n> runtime_builds=<n> sampler_builds=<n> fk=<n> fk_per_model=<逐模型逗号表>
     write_backs=<n> after_physics=<n> pose_serial=<n> skin_count=<n> skinned_vertices=<n> skin_containers=<n>
     bone_matrix_rows=<n> bone_matrix_bytes=<n> morph_weight_bytes=<n> streams=<n> batch=<摘要>
     drag_root_channel_x=<浮点> watch_channel_x=<浮点> watch_picture_x=<浮点> watch_is_the_picture=<0|1>
     watch_from_root=<浮点> cells=23
```

`SESSIONDECL` 那一行的 `impl` 是实现函数的编号：两行用上同一份实现就拿到同一个号，所以「一行一个实现」在读数里读得出来。`face` 是这一行装出来的算子名，`-` 表示这一行没有算子面（那样它必须写一句为什么）。

`KEEP` 那一行是「这一拍重建了什么、蒙了什么、交出去的是哪一批」：求值运行态与采样器各建了几次、FK 那一趟／物理写回／写回之后那一趟各跑了几次、FK 那一趟按模型各跑了几次（`fk_per_model`，逗号分隔，和就是 `fk`）、发布出去的那一份姿态是第几份不同的姿态、装配蒙了几次、蒙皮路径写了几个顶点并为它们新建了几个容器、这一批的身份换过几次、以及那一批顶点的摘要。`frames` 与 `beats` 是跑到这个测点时走过几帧／几拍。

末尾那五格是「世界读的那一份」（姿态通道）与「画面读的那一份」（求值结果）各自在被看的两根骨上在哪儿：被看的那根骨是这一份模型上最深的那一根挂着物理驱动刚体的骨，`drag_root_channel_x` 是它最上面的祖先（拖动落的那一根）在通道里的世界 x，`watch_channel_x` 与 `watch_picture_x` 是它自己在通道里与画面里的世界 x，`watch_is_the_picture` 是它自己的通道位置与画面位置逐位相同（物理那一路的旋转要过一次归一化，所以不比旋转），`watch_from_root` 是它在画面里到那根祖先的距离。浮点那几格写的是 `%.9g`，读回来就是同一个 float。

`PROJECT` 那一行是「一次调用前后代次差多少」：两个来源各一对（口在调用两头读到的那个号，与器械自己直接问会话拿到的那个号），外加调用之后项目那一格与这一次调用的判词。换人之后那个号从几开始不进判据，判据只问前后同不同。

`BEAT` 那一行是「产品自己的一拍到底跑了什么」：三个计数（整趟求值的 FK 那一趟、物理写回、物理写回之后那一趟）、三条快路条件与那一拍之后画面那一批姿态的摘要。计数那一族是产品自报的读数，不是时长。

- 头一行先报这一次一共打了几行：读者拿它对账，短了一截的读数不会冒充完整的一份。
- 每行以 `cells=<n>` 收尾，数的是它前面的格。`PROBLEM` 是唯一没有格的行，它那件事实就是那整句话。
- 行的先后不进判据：读者按键取，不按位置读。

## 谁来读

`tests/instrument_self_report.py` 是唯一读者。它把 stdout 解析成结构（行、模块表、声明、算子、参数、入口表），并在这几件事上当场抛错、点名那一行：版本不是它读的那一版、格数与它面前几格对不上、多一格少一格、格不是 `key=value`。要读这些事实的模块 import 它，不另写正则。

## 谁能长

加一件事实只有两条路：同一行上多一格，或者多一个 tag。两种情况都要在同一次改动里把读者跟上，并把上面那段行形改掉。动了名字、格数或顺序就是换了一版：`INSTRUMENT` 行的 `version` 加一，读者声明它读哪一版。

这条通道只讲形状：判据该判什么、怎么反证，住在测试准则里。
