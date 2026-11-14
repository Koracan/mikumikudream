# E1 墙的读数：删掉上下文，看编译错误是什么形状

实验分支 `exp/e1-wall`，工作树 `D:\Koracan\source\cpp\mikumikudream\.dsh\wt\e1-wall`。
下面每一句后面都是命令与原文；没有建议，只有读数。

## 1. 基线

```
$ mise run build
[INFO] build
[INFO] compiler cache: 391 requests: 363 hit / 28 miss (92.8%)
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\e1-wall\build\mmdm.exe
```

退出码 0。整份日志在 `.dsh/e1/baseline.build.log`。

## 2. 删除顺序与每一步“编不过”的原文

一次只删一个，删完就 `mise run build`，一个字都不修。顺序不是我随手挑的：被包在别的类型里的那个最后删，
每一步新增的错误因此只属于那一步。

| 步 | 删掉的东西 | mise 退出码 | 第一次编不过的原文 |
| --- | --- | --- | --- |
| 1 | `Session` 的三个虚函数（`note_what_this_call_did` / `session_generation` / `the_call_ended`） | 3 | `..\src\session/timeline.h(549,42): error: only virtual member functions can be marked 'override'` → `549    long long session_generation() const override { return session_sequence_; }` |
| 2 | `WritingContext` | 3 | `..\src\eval/motion_edit.h(55,33): error: unknown type name 'WritingContext'` |
| 3 | `ReadingContext` | 3 | `..\src\eval/motion_edit.h(55,33): error: unknown type name 'WritingContext'`（第 2 步的红还在） |

**删到第 1 个东西就编不过了。** 第 1 步删的是 `Session` 的三个虚函数（不是类型）；第一个被删的
*类型* 是第 2 步的 `WritingContext`，那时已经红了。

`mise run build` 走的是 `cmake --build`，ninja 默认在第一条失败的边就停，所以它每次只交出一个 TU 的错误。
取全量读数用 `cmake --build build -- -k 0`；clang 每 TU 默认 20 条上限（`fatal error: too many errors emitted`），
撞上限的 5 个 TU 用 ninja 自己记下的那条命令行加 `/clang:-ferror-limit=0` 重编一次。下表两个数都写。

| 步 | 失败边 | 错误行（mise 那次可见） | 错误行（补足 20 条上限） | 去重后的错误点（file:line + 消息） |
| --- | --- | --- | --- | --- |
| 1 | 95 | 298 | 298（没撞上限） | 10 |
| 2 | 108 | 692 | 722 | 145（补足后 170） |
| 3 | 108 | 718 | 879 | 317 |

第 1 步的 298 行只落在 10 个点上：`Session` 上那三格是被头文件包含多少次就报多少次，读者只有口那一处。

## 3. 错误总数与三类计数

分类的基数是第 3 步（三样全删）的 **317 个去重错误点**。分法：错误本身把改法说出来的算机械；
实现体要一个三份值里没有的*事实*的算结构；实现体要*改*一件三份值以外、两个落地点与史的三个写者都接不住的东西的算无法表达。

| 类 | 条数 | 是什么 |
| --- | --- | --- |
| 机械 | 86 | 65 个类型层（unknown type name / field has incomplete type / 函数指针 / 返回类型 / `no matching`）+ 12 个只碰 `edit`（11）/ `view`（1）+ 9 个声明与管道（5 个 `override`、4 个 `context.read` 的铺借条处） |
| 结构 | 219 | 见第 4 节 |
| 无法表达 | 12 | 见第 5 节 |

按文件的前几名：`src/operators/session_rows.cpp` 107、`src/gui/interface_reading_operators.cpp` 33、
`src/operators/motion_edit_operator.cpp` 24、`src/gui/interface_input_operators.cpp` 24、
`src/operators/ik_takeover_operator.cpp` 15、`src/operators/reading_operators.cpp` 11、
`src/session/session_borrow.cpp` 10。

## 4. 结构类：去重后的事实集合（219 个点，14 条事实）

| # | 要的事实 | 点 | 谁今天持有它 |
| --- | --- | --- | --- |
| 1 | 这一次调用的前台名（谁在问：gui / console / control） | 121 | `SessionBorrow::surface_`（src/session/session_borrow.h:34；由 `AppSession::borrow_writing_context(..., surface, ...)` 递进来，src/session/app_session.cpp:521；界面那一侧临时改它：`WindowSessionLender::set_the_borrowed_surface`，src/gui/session_executor.cpp:478） |
| 2 | 整个会话（把 `const Session &` 转回 `AppSession &`） | 15 | AppSession 自己；全仓 16 处 `static_cast<...AppSession &>(...)` |
| 3 | 这一次调用带着的手势现场 | 14 | 调用者，`SessionBorrow::borrow(operator_name, site, gesture)`（src/session/session_borrow.h:24） |
| 4 | 写回缝的骨键载荷 `BoneKeyRestore` | 12 | **今天没有人持有**：全仓没有一处给它赋值（`grep -rn 'restore = ' src/ tests/` 只有声明与 `morph_restore` 那一处），于是 `motion_restore_record` 永远回 “carries no restore payload” |
| 5 | 上一句判词 `AppVerdict` | 12 | 宿主；`AppSession` 出生时接下它（src/session/app_session.h:451 的 `AppVerdict &the_verdict`，成员在 :741），借条上那一格由 SessionBorrow 填（src/session/session_borrow.cpp:28） |
| 6 | 当前模型那一格 | 11 | `GizmoSession::model_index()`（src/session/session_borrow.cpp:42） |
| 7 | 写回缝的形态载荷 `MorphKeyRestore` | 10 | 写回缝自己铺借条时填（src/session/edit_seam.cpp:309） |
| 8 | 这一次调用的现场 `ViewportSite` | 8 | 调用者，`read.viewport = site;`（src/session/session_borrow.cpp:38） |
| 9 | 当前模型的约束图 | 6 | `TimelineSession::ik_graph_of`（src/session/session_borrow.cpp:20） |
| 10 | 每份模型的解析资产 | 4 | 会话的资产缓存与编辑数据拼出来的（`model_assets_of(session.edit(), session.assets())`，src/session/session_borrow.cpp:19） |
| 11 | 这一份会话是第几代 | 2 | `ProjectLayer::session_generation()`（src/session/app_session.h:563） |
| 12 | 这条调用走完了（结算派生量预算） | 2 | `AppSession::the_call_ended`（src/session/app_session.h:504） |
| 13 | 这条调用在会话上留下了什么 | 1 | `AppSession::note_what_this_call_did`（src/session/app_session.h:471） |
| 14 | 摘要来源 | 1 | `SessionBorrow::digests_`（src/session/session_borrow.h:37） |

事实本身分两种来源：1 / 3 / 8 是这一次调用的现场（调用者手里，会话里没有）；2 / 4–7 / 9–14 是会话或宿主里的一格。
三份值里那一份的错误点只有 12 个（`edit` 11、`view` 1），归在机械类：它们只要换个参数名。

## 5. 无法表达：12 个错误点，7 件东西（第 8 件在错误里根本不出现）

判据是：实现体要改它，而 `LandTheEdit::take_the_edit`（src/operators/interaction_context.h:50）、视图那一个落地点
（`TimelineSession::take_the_view`，src/session/timeline.h:627）与史的三个写者（推检查点 / undo / redo）都接不住。

| 要改的东西 | 点 | 原文 / 谁持有 |
| --- | --- | --- |
| 手里那张画面 | 1 | `session.assemble_the_view(ctx.viewport, ...)`（src/render/render_frame_session_operator.cpp:50，这一行声明的是 `kWritesNothing`）；它落进宿主的 `AppPictureInHand`：`AppPictureInHand &held = the_picture_;`（src/session/app_session_view.cpp:86） |
| 摘要来源的现场 | 1 | `sources.the_site_is(read.viewport);`（src/operators/session_rows.cpp:719） |
| 换一层工程 / 装一份文件 | 3 | `session.new_project()`（:786）、`session.open_motion(...)`（:804）、`session.open_camera(...)`（:811）；工程文件路径在 `project_path()`（src/session/app_session.h:560） |
| 物理那一跑的档位与步进器 | 2 | `session.reset_physics()`（:1015）、`session.switch_physics(...)`（:1024）；那一格是 `physics_profile_`（src/session/app_session.h:745） |
| 导出作业表 | 1 | `session.cancel_export()`（:1051）；表本身是四格 `export_mutex_ / export_last_ / export_jobs_ / export_hold_taken_`（src/session/app_session.h:749-753） |
| 派生存储的预算 | 1 | `session.set_the_derived_store_budget(...)`（src/operators/derived_store_operator.cpp:61，取到会话的那一句在 :52）；存储是宿主的：`const DerivedStore &derived_`（src/session/app_session.h:737） |
| 界面层的窗口那一侧 | 3 | `window->capture_a_shot(...)`（src/gui/interface_layer_operators.cpp:262）、`window->ask_the_person(...)`（:396、:421） |
| 渲染设备 | 0 个错误点 | `session.set_render_device(...)`（src/operators/session_rows.cpp:1009-1010）没红，因为这一句问的是 `AppSession &`，见第 6 节；设备那一格是 `render_device_`（src/session/app_session.h:747） |

## 6. 编译器看不见的那一半（读数，不是错误）

这一节是这次实验最该带走的一行：**墙有两半，删掉的那一半（借条）在错误里，另一半（签名里的 `AppSession &`）在错误里根本不出现。**

- 写的那一半进签名的是具体类型：
  ```
  src/operators/session_decls.h:45  SessionWritingImpl(OperatorResult (*the_run)(AppSession &, const ReadingContext &, const Params &))
  src/operators/session_decls.h:48      OperatorResult (*run)(AppSession &, const ReadingContext &, const Params &);
  ```
  三个类型删光之后，这些签名一字不改，`AppSession` 是完整的，于是 `session.*` 一句话都不红。
- 读的那一半也不是干净的：`ReadingContext::session` 是 `const Session &`，但算子层把它转回具体类型：
  ```
  $ grep -rn 'static_cast<const AppSession &>(\|static_cast<const session::AppSession &>(\|static_cast<AppSession &>(' src/ tests/
  src/gui/interface_reading_operators.cpp:44 / src/operators/derived_store_operator.cpp:28,52 / src/operators/reading_operators.cpp:21,63,84
  src/operators/row_model_operator.cpp:25 / src/operators/session_open_operator.cpp:70,76 / src/operators/session_operator_list.cpp:49
  src/operators/session_rows.cpp:457,565,601 / src/operators/world_diagnostics_operator.cpp:28 / src/render/render_frame_session_operator.cpp:39
  ```
  16 处。0060 说“包一层挡不住任何东西”，这一句在今天就是这 16 行。
- 算子层按名调用的 `AppSession` 方法去重后 76 个（`grep -rho '\bsession\.\([a-z_]*\)(' src/operators src/gui/interface_*.cpp | sort -u | wc -l` →
  `76`），调用最多的是 `timeline_session(` 92 次、`note_refusal(` 26 次、`gizmo(` 21 次。这 76 个就是“会搬上来的那一堆方法”的
  名字清单；它们每一句今天都编得过，因为整个会话就在手边。
- 两个落地点其实都已经在下面了，只是没递进签名：`take_the_edit`（口在 src/operators/registry.cpp:654 落下）、
  `TimelineSession::take_the_view`（src/session/timeline.h:627，纯函数在 src/session/view_write.h）。算子今天是经
  `session.timeline_session().take_the_view(...)` 够到视图那个落地点的（src/operators/edit_actions.cpp:120）。

## 7. 我改了什么（逐条）

1. `src/operators/interaction_context.h`：按第 2 节三步删（`Session` 的三个虚函数 → `WritingContext` → `ReadingContext`）。
   已用 `git checkout -- .` 还原，`git status --short --branch` 只输出 `## exp/e1-wall`，`git diff --stat` 空。
2. `.dsh/e1/` 下的日志与重编脚本（`baseline.build.log`、`step1..3.*`、`tu_*.log`、`s2_*.log`、`census.tsv`、`classes.json`）；`.dsh/` 不入库。
3. 本文件。

为了让它编过而改的地方：**没有**。三次构建全红，一次都没有修。

## 8. 复现命令

```
mise run build                                              # 基线，[OK] 原文见第 1 节
# 每删一样：
mise run build > stepN.mise.log 2>&1                        # 原文（只交出一个 TU）
cmake --build build -- -k 0 > stepN.full.log 2>&1           # 全量错误点
grep -c 'too many errors emitted' stepN.full.log            # >0 就用 ninja 记的那条命令行加 /clang:-ferror-limit=0 重编
git checkout -- . && git status --short --branch            # 还原
```

分类脚本把每个错误点对回它那一行源码，取 `ctx/ticket/read/context` 后面的成员名做事实名；`census.tsv`（317 行：
路径:行、事实、消息原文、源码那一行）在 `.dsh/e1/` 下，可以逐行复核。
