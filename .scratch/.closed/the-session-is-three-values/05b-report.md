# 05b 报告：伸手到 State 的那一族（七条在新树上重写，导出表填成真的）

分支 `stageii/05b-the-state-readings`，基线 `c1d288ae`（`git log --oneline -3`：`c1d288ae` merge 05a2、`86d0e2ce` scratch、`4a8467d4` operators_next: the picture in hand…）。这一票只写新树：旧树一行未动（第六节），产品的 73 条与两个 exe 的字节不变（第七节）。代码在 `7c942f0b`，报告与票的进度在它之上。

## 一、七条的签名与答案

七条都不写三份值，所以答案都是 `AnswerNothing`；六条多一个 `State &`，一条是纯的（第五节）。

| 条 | 实现（`operators_next`） | 签名 | 答案的读数那一半 | 产物去哪 |
| --- | --- | --- | --- | --- |
| `save_project` | `the_writing_family.cpp` `save_project` | 不纯五形参 | `AnswerShape::Text`（那一句账目） | `outputs`：`project` / path / bytes / sha256 |
| `export_camera` | `the_writing_family.cpp` `export_camera` | 不纯五形参 | `AnswerShape::Text` | `outputs`：`camera-track` / path / bytes / sha256 |
| `generate_fixtures` | `the_writing_family.cpp` `generate_fixtures` | 不纯五形参 | `AnswerShape::None`（没有文本那一半，账目在 log 与 outputs 里） | `outputs`：每份样本一条 `sample-pmx` / `sample-vmd` |
| `export_progress` | `the_export_family.cpp` `export_progress` | 不纯五形参 | `AnswerShape::ExportProgress`（JSON） | 无（读） |
| `cancel_export` | `the_export_family.cpp` `cancel_export` | 不纯五形参 | `AnswerShape::ExportProgress` | 无（写的是取消那一个旗子） |
| `export_baked_vmd` | `the_export_family.cpp` `export_baked_vmd` | 不纯五形参 | `AnswerShape::ExportProgress`（起飞那一刻） | 不在 `outputs`（见第四节） |
| `set_render_device` | `the_state_family.cpp` `the_render_device_this_run_asks_for` | **纯四形参** | `AnswerShape::RenderDevice`（`{"device":"cpu"}`） | 无（设备名由前端收下） |

不纯那五格的签名逐字：

```cpp
AnswerNothing save_project(const Params &, const EditData &, const session::View &, const session::EditStack &, State &);
AnswerNothing export_camera(const Params &, const EditData &, const session::View &, const session::EditStack &, State &);
AnswerNothing generate_fixtures(const Params &, const EditData &, const session::View &, const session::EditStack &, State &);
AnswerNothing export_progress(const Params &, const EditData &, const session::View &, const session::EditStack &, State &);
AnswerNothing cancel_export(const Params &, const EditData &, const session::View &, const session::EditStack &, State &);
AnswerNothing export_baked_vmd(const Params &, const EditData &, const session::View &, const session::EditStack &, State &);
```

注册是三处钩子（一族一个）：`register_the_state_family`（`set_render_device` 在这一处，见第五节）、`register_the_writing_family`、`register_the_export_family`。注册那几行：

```
the_state_family.cpp:355   a_state_reading("set_render_device", OperatorVisibility::Visible, the_render_device_this_run_asks_for)
the_writing_family.cpp:405 a_writing_operator("save_project", OperatorVisibility::Visible, save_project)
the_writing_family.cpp:410 a_writing_operator("export_camera", OperatorVisibility::Visible, export_camera)
the_writing_family.cpp:419 a_writing_operator("generate_fixtures", OperatorVisibility::Internal, generate_fixtures)
the_export_family.cpp:516  an_export_operator("export_progress", OperatorVisibility::Internal, export_progress)
the_export_family.cpp:521  an_export_operator("cancel_export", OperatorVisibility::Internal, cancel_export)
the_export_family.cpp:530  an_export_operator("export_baked_vmd", OperatorVisibility::Visible, export_baked_vmd)
```

可见性照旧树：`cancel_export` 与 `generate_fixtures`、`export_progress` 是 Internal，其余四条 Visible。参数表也照旧树（`save_project(path)`、`export_baked_vmd(model, path)`、`export_camera(path)`、`set_render_device(device)`、`generate_fixtures(output-dir, spec-dir)`，后两条无参），`path` 仍是必填——旧声明也是必填，旧树那条"没给 path 就弹文件框"属于界面层，不在算子层。

## 二、纯度与写面：七条自证

写面由返回类型算出来，纯度由形参算出来，两样都钉在编译期：

```
the_writing_family.cpp:386  static_assert(writes_of_the_implementation<decltype(&save_project)>.empty());
the_writing_family.cpp:387  static_assert(writes_of_the_implementation<decltype(&export_camera)>.empty());
the_writing_family.cpp:388  static_assert(writes_of_the_implementation<decltype(&generate_fixtures)>.empty());
the_writing_family.cpp:391  static_assert(touches_the_state_of_the_implementation<decltype(&save_project)>);
the_writing_family.cpp:392  static_assert(touches_the_state_of_the_implementation<decltype(&export_camera)>);
the_writing_family.cpp:393  static_assert(touches_the_state_of_the_implementation<decltype(&generate_fixtures)>);
the_export_family.cpp:498   static_assert(writes_of_the_implementation<decltype(&export_progress)>.empty());
the_export_family.cpp:499   static_assert(writes_of_the_implementation<decltype(&cancel_export)>.empty());
the_export_family.cpp:500   static_assert(writes_of_the_implementation<decltype(&export_baked_vmd)>.empty());
the_export_family.cpp:502   static_assert(touches_the_state_of_the_implementation<decltype(&export_progress)>);
the_export_family.cpp:503   static_assert(touches_the_state_of_the_implementation<decltype(&cancel_export)>);
the_export_family.cpp:504   static_assert(touches_the_state_of_the_implementation<decltype(&export_baked_vmd)>);
the_state_family.cpp:310    static_assert(writes_of_the_implementation<decltype(&the_render_device_this_run_asks_for)>.empty());
the_state_family.cpp:316    static_assert(!touches_the_state_of_the_implementation<decltype(&the_render_device_this_run_asks_for)>);
```

## 三、导出表：成员表，谁写、谁读

`the_export_table.h`（`the_state.h` 把它递给 `State`）：

```cpp
struct TheExportFlight {
    std::mutex mutex;                    // 保护下面那一格
    TheExportProgress report;            // 这一次的进度（起飞前的三格由调用方写，之后由 worker 折）
    std::atomic<bool> cancel{false};     // 取消
    std::atomic<bool> done{false};       // worker 到了自身尽头：reap 据此 join
    bool target_existed = false;         // 起飞前目标是不是一个文件
    std::thread worker;
};

struct TheExportTable {
    std::mutex mutex;
    std::vector<std::shared_ptr<TheExportFlight>> flying;   // 在飞
    std::shared_ptr<TheExportFlight> last;                  // 上一次
};

struct State {
    TheSavePoint save_point;   // 存盘点
    std::string project_path;  // 工程路径
    TheExportTable exports;    // 导出表
};
```

| 格 | 谁写 | 谁读 |
| --- | --- | --- |
| `save_point` | `save_project`（`state.save_point.identity = edit.identity()`，写盘成功之后才写） | `state`（存盘点那一格 + 脏不脏） |
| `project_path` | `save_project`（同一个位置） | `state`（`AppState::project_path`） |
| `exports.flying`（在飞） | `export_baked_vmd`（线程起来之后 push）；`reap_the_finished_flights` 把到达尽头的 join 掉再擦 | `export_baked_vmd`（在飞就按名拒绝第二条）、`cancel_export`（逐个问"还在飞吗"） |
| `exports.last`（上一次） | `export_baked_vmd`（与 push 同一处） | `export_progress`、`cancel_export`、`export_baked_vmd`（答案里那一份"此刻站在哪"） |
| `flight.report` | `export_baked_vmd` 写起飞的三格（started / frame_total / product_path / scratch），worker 折进帧与阶段的每一格、结尾写 ok / cancelled / finished / bytes / sha256 / problem | 三条导出算子都取一份副本（同一把 flight 锁） |
| `flight.cancel`（取消） | `cancel_export`（还在飞且没结束的那几个），以及表的析构（进程要走时） | worker 的帧边界（`fold_the_export_event`：一旦看见就记下取消落下在哪一帧，之后的帧不再折）、收尾（`wrap_the_export_up`：看见就一行不装、删临时目录） |

口仍然是唯一把 `the_state()` 递进去的地方（`the_door.cpp:165`），口自己不读也不写其中任何一格。导出表里有线程，所以它是唯一带行为的格：表自己那一个析构在进程收尾时取消并 join 还在飞的线程（可 join 的线程走到析构就是 terminate）。同一棵树上"只有一把锁、只有一个次序"：表锁 → flight 锁，worker 从不取表锁。

`TheExportProgress` 是新树自己的答案形状（`the_reading_text.h`），不借旧树的 `AppExportProgressReport`；它不带 `surface` 那一格——那是"谁在问"的接缝名字，不在这一次调用的形参里。

## 四、写盘的产物怎么交出去

- 三条同步写盘的调用（`save_project`、`export_camera`、`generate_fixtures`）把写完的字节算一次 sha256，放进答案的 `outputs`：`{role, path, bytes, sha256}`。`role` 是那一个产物在这一次调用里的身份（`project` / `camera-track` / `sample-pmx` / `sample-vmd`）。`save_project` 另把 `save_point` 与 `project_path` 写进 `State`（写盘成功之后）。
- 一次落地只有一处：`the_bytes_on_disk.cpp` 的 `install_the_bytes`——字节先写进目标旁边那一份 part 文件，再一次 rename 装上目标的名字；`generate_fixtures` 的样本用 `write_the_bytes`（那是这一次调用自己造的文件，没有"读者可能看见半个"的问题），并且盘上已经有同一份字节就不写、有别的字节就按名拒绝（盘上的文件是这个算子不覆盖的事实）。
- `export_baked_vmd` 的产物**不在 `outputs` 里**：这一次调用答"已经开始"，产物是 worker 之后装上目标的，所以它的格在 `export_progress` 的答案里（`product` / `bytes` / `sha256`），临时目录 `scratch` 那一格明说它从哪来。装上那一刻照旧树调 `report_export_commit`（`[COMMIT] export event=rename …`），`MMDM_EXPORT_PROGRESS=stdout` 那一路仍在。

## 五、`set_render_device`：成了纯的那一副

渲染设备按裁决归前端，所以算子层不再有那一格；于是这条实现没有任何可写的格，它的签名就是四个形参，纯性由签名说，而不是由"它属于哪一族"说。它做的两件事：问渲染器表这一版能不能当场兑现这个名字（那是 `cpu_render` 的事实，不是会话的事实），然后把这一次调用要求的设备名放进答案（`{"device":"cpu"}`），前端收下。拒绝时答案里仍是那个名字（前端要报"你点的是它，这一版兑现不了"）。

它住在 `the_state_family.cpp`：它答的是一格读数（设备名），那一族正是"答一格读数"的地方；票里"伸手到 State 的那一族"这个名字指的是写 `State` 的那六条。

## 六、旧树零改动

```
$ git diff --stat c1d288ae -- src/session src/gui src/cli src/operators src/core src/control tests
（空）
```

这一票提交的 14 个文件全在 `src/operators_next/`：`+1286 −4`。

新树里那五组名字、`TODO`/`FIXME`、`next` 作为标识符：`git grep` 全部零匹配（rc=1）。最长文件 `the_export_family.cpp` 547 行。

## 七、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；两个产品 exe 都编出；`operators_next`/`host_next`/`session_next` 零警告 |
| 2 | `mise run lint` | exit 0（`source_hygiene.py --all` 零命中；提交前钩子里的 clang-format 也过） |
| 3 | 七条都注册了 | 见第一节那七行与第二节那十四行 `static_assert` |
| 4 | 旧树零改动 | 见第六节 |
| 5 | 产品侧不变 | `./build/mmdm.exe --api-json` 仍是 **73 条**；`build/mmdm.exe` sha256 `be81056c6a837980a39248557be85489098baa5350c50cacdd22cd05b9fbb7e1`、`build/mmdm_gui.exe` `d5751368f6165a211b33beec6592cf0467853681d9cbc7e78100ba7e465a82c6`，与基线同一条 |
| 6 | `mise run test --tier fast --no-build -j 5` | `passed 134, failed 0, errored 0, skipped 0, unknown 0`，exit 0，`dirty=no`，`stale=no`，`exe-sha256=be81056c…`；结果文件 `build/test-results/20261112T150901Z-fast-j5.txt`；**红模块名：无** |
| 7 | 新树运行 | 三层的钩子还没有调用者（与 05a1 同一处境：新层不在任何二进制的链接闭包里）。为了不把"编过"当成"跑过"，我另编了一个不入库的临时器械（`build/05b-check/`，跑完已删）把三层链起来、注册三族、从 `host_next::SessionHost` 的口叫它们：见下表 |

那个临时器械的读数（`build/` 下，不入库）：

| 叫的 | 拿到什么 |
| --- | --- |
| `export_progress` / `cancel_export`（没有任何一次导出） | 两条都按名拒绝 |
| `set_render_device(cpu)` | ok，答案 `{"device":"cpu"}` |
| `set_render_device(no-such-device)` | 按名拒绝，答案里仍带那个名字 |
| `save_project` | 412 字节的工程文件落在盘上，`outputs` 一条；随后 `state` 的 `project_path` 是那个路径、`dirty=false`、`save_point` 等于编辑数据的身份 |
| `generate_fixtures` | 4 份规格 → 8 份样本，`outputs` 八条（字节数与 sha256 都真）；再叫一次全部 "already on disk with the bytes this spec writes" |
| `export_camera`（一帧一份镜头键的场景） | 135 字节的产品，`outputs` 一条 `camera-track` |
| `export_baked_vmd`（3 帧） | 立即答 STARTED（`frame_total=3`）；轮询 `export_progress` 到 `finished:true, ok:true, frames=3, stage=finalize`，盘上 74 字节、sha256 与答案里的那一格逐字相同，临时目录已删 |
| 在飞时再叫一次 `export_baked_vmd` | 按名拒绝 "ALREADY RUNNING"，并把此刻的进度写进那一句 |
| 在飞时 `cancel_export`（121 帧） | ok；worker 在第 1 帧看见取消，`finished:true, cancelled:true, cancel_frame=1`，目标一个字节都没创建，没有 part 文件，临时目录已删 |

## 八、偏离与理由

1. `mmdm_operators_next` 多一条 `mmdm_fixtures` 边。`fixtures/dsl/spec_write.h` 那个入口收的是旧算子层的 `OperatorResult`（那个头把借条、`SessionLender` 一起拉进来），所以新树只借它的解析与写侧（`fixtures/dsl/spec_language.h`），编排自己写：读规格目录、逐份解析、写 pmx 与 vmd、交 outputs。旧树那一段的"写后读回、逐字段比对"没有搬——那是判据住在产物里；"盘上已有的文件不覆盖"那一条是产品行为，留着。这条边在旧层消失时读一遍。
2. 导出仍然是"一条在飞的作业"：这不是为了照旧，而是导出表的三格（在飞、上一次、取消）就是这么一件事的三半。答案照旧立刻答，产品由 worker 一次 rename 装上。
3. `generate_fixtures` 的答案没有文本那一半（`AnswerShape::None`，与旧声明一致），"写了什么"由 `outputs` 与 log 说。
4. 旧树那个 `MMDM_EXPORT_HOLD` 停等器械没有搬：它是判据用来把一次导出按在飞处的手段，这一轮判据面清空，跟着它一起走了。`MMDM_EXPORT_PROGRESS=stdout` 那一路由 `core/progress.h` 自己发，不必搬，仍在。
5. `export_baked_vmd` 找资产用的是新树既有的取用点（`bind_the_assets` + `the_asset_of`），而资产缓存的键是绝对规范化路径（05a2 时就如此）：所以它要求模型记录里的来源路径就是那一条，产品里由 `add_model` 写进去的就是它。这是既有性质，不是这一票新加的。
6. 注释只写在代码自己看不出"为什么必须这样"的地方：导出表为什么自带析构（可 join 的线程走到析构就是 terminate）、锁的次序、`target_existed` 为什么要在起飞前问、一次落地为什么先 part 再 rename、盘上的文件为什么不覆盖、纯度那一行自证为什么放在实现旁边。

## 九、下一票从这里接

- 票 06（视图写）与 07（编辑写）落在 `the_answer.h` 已有的六种写面里，不需要动这一票的任何东西；它们的实现是四形参（写视图/写编辑数据的那几条都不碰 `State`），写面用 `writes_of_the_implementation` 钉。
- 票 05 那一族剩下的读数（05a3 骨架、05a4 摘要、05a5 行模型、05a6 账）照 05a2 的四形参写；只有要碰到"跨调用、且不属于任何一台机器"的格时才多一个 `State &`。
- 导出表是"必须从另一条线程够到的状态"的样板：`std::atomic` 的旗子 + 一把 flight 锁 + 表锁在外的次序；后面谁再需要这种格，先看它。
- 票 10 要多叫两处钩子（`register_the_writing_family`、`register_the_export_family`），与 `register_the_state_family` 一起；那一步之后 73 条里的这七条才从新树来。
