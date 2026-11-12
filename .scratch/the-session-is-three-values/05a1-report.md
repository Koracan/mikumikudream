# 05a1 报告：状态那一族在新树上重写

分支 `stageii/05a1-the-state-family`，基线 `65ec9452`，并入 `main`（`97cf255c`，票 03 的判据面清空）之后做验收。按新规格执行：**这一票只写新树，旧树一个字节都不动**；旧段的删除由票 11 做。

## 一、五条的签名与答案形状

五条都是同一个形状，返回 `AnswerNothing`：

```cpp
AnswerNothing state_of_the_session(const Params &, const EditData &edit, const session::View &view,
                                   const session::EditStack &history, DerivedStore &derived);
AnswerNothing status_of_the_verdict(...);
AnswerNothing the_phase_ledger(...);
AnswerNothing the_picture(...);            // appearance
AnswerNothing the_product_of_one_model(...); // evidence
```

- 五个形参：本次调用的参数、三份 const 值、宿主持有的派生存储。签名里没有会话类型，也没有宿主面形参（见第四节）。
- 答案里带读数那一半：`reading.shape` 与 `reading.text`，没有类型化的载荷。五条的形状：`State`、`Status`、`Text`（phases）、`Appearance`、`Evidence`。
- 写面由返回类型算出来，第一次被用上：`the_state_family.cpp` 里五条 `static_assert(writes_of_the_implementation<decltype(&... )>.empty())` —— 一条都不写三份值。
- 每一条的日志行只说这一次读了什么、以及"这是读数：一个字节都没写"。
- 拒绝：`evidence` 点名认不出、`appearance` 手里没有画面，都走答案自己的 `refuse`（`TheAnswer::refuse`，三格一处写）。

各条的文本（`the_reading_text.cpp`）：

| 条 | 文本 | 文本的家 |
| --- | --- | --- |
| `state` | 状态那 44 格 | 借 `session_state_text`（格子名与顺序的唯一来源），新树只写 `AppState` → `SessionStateCells` 的投影 |
| `status` | `{"status":..,"message":..}` | 新树自己拼 |
| `phases` | 相位表（每相位 calls + ms） | 借 `phase_ledger` 的 `phase_totals_json` |
| `appearance` | 画面那 13 格 | 新树自己拼 |
| `evidence` | 产物那 10 格 | 新树自己拼 |

## 二、宿主面对：没有形参，有一个取用点

按裁决，五形参里没有宿主面。宿主那几格从**环境**里取，取用点声明在算子层、宿主开机时装上：

```cpp
// src/operators_next/the_host_cells.h
struct TheHostCells {
    session::GizmoGesture gesture;
    TheExportTable exports;
    std::string render_device;
    TheSavePoint save_point;
    long long session_generation = 0;
    ThePicture picture;
    TheRunMode run_mode;
    TheVerdict the_verdict;
    std::string project_path;
};
const TheHostCells &the_host_cells();
const TheHostCells *install_the_host_cells(const TheHostCells *cells);   // 交回它换下来的那一份
```

- `SessionHost` 按值持有 `TheHostCells`，构造时 `install_the_host_cells(&the_cells_)`，析构时把换下来的那一份放过回去（所以嵌套的第二台宿主不会留下悬着的指针）。
- 没有宿主装过时 `the_host_cells()` 答一份空表（静态的空实例），读数不会读到空指针。
- 它是环境不是形参：写面仍由返回类型说，三份值仍只有落地一条写路。
- 宿主面的类型住在算子层：`TheVerdict`、`TheRunMode`、`TheSavePoint`、`TheExportTable`、`ThePicture`、`ThePictureVersion`，宿主层只用它们。

## 三、派生存储的第一格

`src/operators_next/derived_store.h` 的第一格是状态快照：

```cpp
struct StateSnapshot {
    session::AppState value;   // 值
    TheStateStamp stamp;       // 戳
    bool holds = false;
    long long changes = 0;     // 算过几次：只有真的重算一格才长，读一次不动
};
```

戳逐格说全它读的每一格，一个主人一格：

| 格 | 主人 |
| --- | --- |
| `session_generation`、`save_point`、`render_device`、`project_path` | 宿主面（环境的取用点） |
| `edit_version`、`view` | 编辑数据与视图的身份（各一个号盖住整份值） |
| `undo_depth`、`undo_cursor`、`history_cell` | 编辑史（深与游标是两格：游标挪到一份相等的值上时身份不变） |
| `frame_recorded`、`frame_identity`、`frame_pose_sha256`、`frame_physics_advanced` | 帧记事本里站着那一帧的那条记录 |

存储里其余四格都是这五条读数的输入，每格自带键：`assets`（键是盘上那个文件，见 01 裁决六）、`frames`（一帧一条记录，键是那一帧的身份）、`product_evidence`（按模型一格，键是编辑数据的身份）、`profile`（键是文档叶那串名字）。

## 四、编排：先取哪一格、拿谁当主语

`state`（`the_state`）：先算戳 → 命中就交回手里那一份，不命中才：绑资产（把每份模型记录里的路径绑进存储的那一份缓存）→ 主语是选择站着的那一份模型（`the_current_model(edit, view)`，没有当前模型时那一族格子全空）→ 逐格从三份值、宿主面、帧记事本取。窗口要的几格：

- 选择与候选：视图里的 `selection`/`gesture`，名字由当前模型那份资产回答（不在这一份模型里的骨下标不算名字）。
- 帧：`display_frame` 与 `timeline_end` 是新树里的值算术（`the_values.cpp`：末尾 = 钉住的末尾，或者 max(起始帧, 每条动作的最大键帧, 镜头轨最大键帧)）。
- 档位：文档叶那串名字解析一次进存储（`profile`），`step_seconds` 与 `profile_origin` 从它取；`none` 仍是 `null-stepper`。
- 这一帧的物理与姿态水印：帧记事本里那条记录（没记过就是"没有"，不拿上一帧的顶）。
- `dirty`：编辑数据的身份与宿主存盘点那格不等。

`status`：主语是宿主那格"上一句判词"，两格直取。
`phases`：读那本全局相位账（两台宿主共用一本，它不在任何一份会话里）。
`appearance`：主语是宿主手里那张画面；`is_the_session_version` 把画面记下的版本与"此刻的版本"比——此刻的版本由视图的画面键、编辑数据的身份、帧记事本那一帧的姿态水印与物理标志组成，四格都是读数自己算得出来的。
`evidence`：主语是这次调用点名的那一份模型（`#3` 那种身份；没点名就是选择站着的那一份，认不出按名拒绝），产物按"编辑数据的身份 + 模型下标"在存储里各留一格，一份版本只编一次（VMD 字节、字节数、sha256、三类键的条数）。

## 五、借来的型（不搬）

新树里没有第二个同名类型；这些型的家今天是旧的会话库，`mmdm_operators_next` 因此多一条链接边（照票 04 的样子）：

```
src/operators_next/CMakeLists.txt:13:  mmdm_session
```

| 借的 | 家 |
| --- | --- |
| `View`、`EditStack` | `session/view.h`、`session/undo.h`（票 04 起就借） |
| `session::AppState` | `session/app_state.h` |
| `SessionStateCells`、`SessionState`、`session_state_text`、`CurrentModel` | `session/session_state.h`、`session/session_state.cpp` |
| `session::ParsedAssetCache`、`asset_of_the_model` | `session/asset_cache.h`、`session/model_assets.h` |
| `session::TimelineFrameState`、`TimelineFrameIdentity` | `session/frame_cells.h` |
| `session::EditProductEvidence` | `session/edit_seam.h` |
| `PhysicsProfile`、`resolve_physics_profile` | `core/physics_profile.h`、`physics/physics_profile_load.h` |
| `session::AppViewport`、`viewport_scene_digest` | `session/app_picture.h`、`session/viewport_scene.h` |
| `session::GizmoGesture` | `session/gizmo_gesture.h` |
| `session::Phase`、`PhaseTimer`、`phase_totals`、`phase_totals_json` | `session/phase_ledger.h` |
| `io::write_vmd_bytes`、`draft_from_motion`、`sha256_of_bytes`、`asset_key_of` | `io/vmd_file.h`、`eval/vmd_draft.h`、`report/digest.h`、`io/pmx_reader.h` |

搬到新层是票 11 的最后一步：三份值进新会话层之后，这条 `mmdm_session` 边自然只剩 `mmdm_core`。

## 六、旧树零改动

这一票没有删旧树的任何东西：`git status` 里 `src/` 下只有 `src/operators_next/` 与 `src/host_next/` 两处。旧段（`AppSession` 那五条、旧算子声明与实现、GUI 的消费者）按新规格在票 11 与旧层一起删。

只删了影子层自己的脚手架：`src/operators_next/the_six_shapes.cpp`（六个 stand-in 与它们的 `register_the_stand_ins`，102 行）——真算子来了。

## 七、偏离与理由

1. **宿主面不是形参**（裁决）：见第二节。设计稿里那一节现在由 `the_host_cells()` 承担。
2. **戳是新树自己的型（`TheStateStamp`），不是借的 `AppStateStamp`**。借不来：借的那一份有两格是求值器的姿态序号与世界的步数（新树里那两台机器还没有家），而答案真正读的是帧记事本里那条记录；借它会让戳漏掉一整个输入，快照就会拿旧答案答新问题。戳因此自己造，逐格说全（第三节的表）。`AppState` 仍借。
3. **状态的文本借 `session_state_text`，但 `surface` 那一格是空的**。`surface` 是调用者那道接缝的标签（今天住在借条上），不在五个形参里；它的家是票 10 的读函数（宿主 + 名字 + 表面），读数这一层不知道它。这一格空着比编一个值诚实。
4. **`evidence` 与 `appearance` 的答案只带自己的格子**。旧树上这两条的数据那一半是"状态的全部格子 + 自己的格子"（`session_state_json` 的那个重载）；新树里一条读数一个答案，状态是它自己那一条。
5. **`AnswerShape` 多一格 `Evidence`**。旧枚举没有它（旧 `evidence` 那一条根本不声明白形状，数据那一半是状态 JSON），而新树里这条读数的答案有一个自己的形状。这一格只影响新树的答案形状表。
6. **`load_end` 读文档自己的 `end_record`**。旧的那个数来自"这一跑"的装载记录（`TimelineRun::end_frame`），而装载观察按 01 的裁决回那一步的答案、格删；新树里它的主人只剩文档自己那一格。
7. **画面的版本用内容不用序号**：`ThePictureVersion` 是（视图的画面键、编辑数据的身份、那一帧的姿态水印、物理标志），不是（视图、编辑数据、求值器的姿态序号、世界的步数、相机摘要）。后两格是机器的事实，新树里没有它们的写者；前一对内容格对"这一张还是不是这一版"是同一件事，而且相机摘要被视图的画面键与编辑数据的身份盖住（相机是视图的一格、镜头轨是编辑数据的一格）。装配那一侧（写 `ThePicture`）不是这一票的算子。
8. **`appearance` 问的是"手里这张按它自己那对像素还是不是这一版"**：像素那一对（旧的 `ViewportSite`）不在五个形参里，所以读数用画面自己记着的宽高比，不去猜这次调用要哪一对。
9. **`TheExportTable` 与 `TheRenderDevice` 是票 04 的空占位**，前者按设计稿搬进算子层并改名（原 `TheExportThreads`），后者留在宿主层；导出那几条读数（05b）才会往里填。
10. **资产缓存按需绑**：存储里那一份 `ParsedAssetCache` 由读数在取名字/骨数/产物之前，按每份模型记录的来源路径 `asset_key_of` 一次绑进去（键是盘上那个文件，不是值的身份，见 01 裁决六）。
11. **注释**（AGENTS 要求逐处上报理由）：新树的注释只有五类，都是"代码自己看不出为什么必须这样"——宿主面为什么是环境不是形参；取用点换下来的那一份为什么要还回去；戳为什么一主人一格；写面为什么由返回类型算（`static_assert` 那四行前的那一句）；状态文本的 `surface` 为什么空着。
12. **注册钩子没有调用者**：`register_the_state_family()` 是一族一个钩子的那一处，今天没有注册模块来调它（新层还没被任何二进制的链接闭包收进去），与票 04 的 stand-in 同一个处境；票 10 的注册模块接它。

## 八、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；`build/mmdm.exe` 与 `build/mmdm_gui.exe` 都重建，零编译警告（只有 Qt 的 CMake 警告） |
| 2 | `mise run lint` | exit 0（`source_hygiene.py --all` 零命中） |
| 3 | 五条都注册了 | `the_state_family.cpp` 里五条 `a_state_reading(...)` + 五条 `add_operator(...)`；`git grep stand_in -- src` 零匹配（rc=1），`the_six_shapes.cpp` 已删（-102 行） |
| 4 | 产品零改动 | `./build/mmdm.exe --api-json` 仍是 **73 条**；`build/mmdm.exe` 的 sha256 `be81056c6a837980a39248557be85489098baa5350c50cacdd22cd05b9fbb7e1`、`build/mmdm_gui.exe` 的 `d5751368f6165a211b33beec6592cf0467853681d9cbc7e78100ba7e465a82c6`，在加这一族之前与之后是同一条；`build/build.ninja` 里 `mmdm.exe` 与 `mmdm_gui.exe` 的链接块都没有三个 `*_next.lib` |
| 5 | 新树搜索借条/落地点/待删头 | `git grep 'WritingContext\|ReadingContext\|LandTheEdit\|__TO_REMOVE\|SessionLender' -- src/session_next src/operators_next src/host_next` 零匹配（rc=1） |
| 6 | `mise run test --tier fast --no-build -j 7` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`stale=no`，`exe-sha256=be81056c…`；结果文件 `build/test-results/20261112T132524Z-fast-j7.txt`（这一票交付前又跑了一趟，与 `…T131928Z-fast-j7.txt` 同一条 exe、同一组读数）；**红模块名：无**（两趟都零红） |
| 7 | 行数 | 新树 `wc -l`：会话层 125、算子层 2001（其中这一票新增/改的 1030 行：`derived_store` 192、`the_values` 281、`the_reading_text` 165、`the_state_family` 383、`the_host_cells` 105，减去删掉的 stand-in 102）、宿主层 89 |

## 九、下一票（05a2 骨架读数）从这里接

- 签名照抄这五条：`AnswerNothing f(const Params &, const EditData &, const session::View &, const session::EditStack &, DerivedStore &)`；写面用 `static_assert(... .empty())` 钉住。
- 宿主那几格一律从 `the_host_cells()` 取，别加形参。
- 需要机器的地方（`properties`/`handles` 要手势现场与求值、`ik_graph`/`controller_value` 要约束图与资产、`model_usage` 要求值器的账）：先把那台机器要的格子按"一个主人一格"写进 `DerivedStore` 的键里，别在读数里现算；求值器与姿态表按 01 裁决六进存储。
- 骨架那几个型今天都在 `session/app_session.h`（`AppPose`/`AppProperties`/`AppGizmoReading`/`AppControllerValue`/`AppIkGraph`）——它们与借来的那份 `AppState` 不同，那个头把借条（`WritingContext`/`ReadingContext`）一起拉进来，所以要么把型搬到 `session/` 下一个干净的头，要么新树自己立形状；这一票的 `the_reading_text.h` 是后一种写法的样例。
