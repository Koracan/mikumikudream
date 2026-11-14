# 12: 读数变成算子（第一批）

**What to build:** 状态、行模型、当前模型这三类读数从会话的方法变成算子，答案从三份值与派生存储算出。

**Blocked by:** 11（已完成）、14（已完成）；**不依赖 07**——见 Comments

**Status:** done

- [x] 判据：这三类读数在跨调用、跨进程、删掉派生存储之后给出同一份字节
- [x] 读数：会话上这三类方法归零
- [x] `--api-json` 与机读状态的键不变（或变化被解释）

## Comments

票面原来写 `Blocked by: 07, 11`。实测下来这条依赖是**环形的**，环要被这一票先破：

- 07 剩下的部分是"上下文与 `Session` 面死掉"，而它那 46 个实现体之所以还收 `AppSession&`，是因为它们要**读会话的读数方法**；
- 那些读数方法正是这一票要搬走的。

所以顺序是 **12 → 13 → 07 的 B3/B4**。票 11（派生格归位）与票 14（动作搬宿主）都已落地，两个前置都清了。

07 已落地的部分（B0/B1/B2）：算子交出一串 `TheEditThisCall`、落地点由调用者递进来、`Session::take_the_edit` 与 `AppSession` 的落地点都已消失。

## 三类读数各自的去向

三份读数只有一处实现，住在 `src/session/readings.{h,cpp}`。会话上不再有同名方法；会话自己的动作、界面层、控制口、命令行、声明表里的 `state` 行与 `row_model` 算子都调同一处。

| 读数 | 旧方法 | 新的一处 | 它读什么 |
| --- | --- | --- | --- |
| 状态 | `AppSession::state()`、`state_text()`，以及私有的 `make_the_state()` / `the_state_stamp()` | `session::the_state(const AppSession &)` / `the_state_stamp(const AppSession &)` | 三份值 + `DerivedStore` + 四格不在三份值里的事实（存盘点、会话代号、渲染设备、工程路径），四格逐格写进 `AppStateStamp` |
| 行模型 | `AppSession::the_row_model()`、私有的 `the_row_model_slot()` | `session::the_row_model(const AppSession &)` | 编辑数据的身份 + 解析这些资产的这一份会话（`session_sequence`）；行表读的就是这两样 |
| 当前模型 | `AppSession::current_model()`、`current_model_reference()`、私有的 `identity_of_the_current_model()` / `source_of_the_current_model()` | `session::the_current_model(const TimelineSession &)` | 编辑数据（有几份模型）与视图（选择站在哪一份）；没有第三个来源 |

当前模型没有单独的算子：它就是 `state` 那一条答案里的 `model_index` / `model_identity` 两格（声明表与 `--api-json` 一个名字都不多、不少）。`current_model_reference()` 与 `source_of_the_current_model()` 全树零读者，直接删；`identity_of_the_current_model()` 唯一读者在 `move_model` 里，就地展开后删。

三份读数仍然收 `const AppSession &` 作为入口：派生存储、存盘点、渲染设备与工程路径今天还挂在会话上，要它们变成显式参数得先让上下文与 `Session` 面死掉（07 的正身）。这一票**没有**走到那一步，所以不停下来上报；07 要做的是把这三个入口的形参从会话换成三份值，读数本身的算式不再动。

## 会话方法归零（grep 原文）

    $ grep -rn --include=*.cpp --include=*.h -E 'AppSession::(state|state_text|make_the_state|the_state_stamp|the_row_model|the_row_model_slot|current_model|current_model_reference)\b' src
    （零行）
    $ grep -n -E '^\s+(AppState|const RowModel &|CurrentModel|std::string) (state|state_text|the_row_model|current_model|current_model_reference)\(' src/session/app_session.h
    （零行）

`app_session.h` 里只剩三条 `friend` 声明（`the_state` / `the_state_stamp` / `the_row_model`）：它们是那三处实现的访问声明，不是会话的方法。读表的 grep 里 `the_row_model(` 会命中这一行，所以上面第二条 grep 限定"返回类型 + 名字"的方法声明形状。

## 记忆化的键：它读的每一格都在键里

`AppStateStamp`（状态那一份答案）逐格核对：

| 键里的格 | 它盖住答案里的什么 |
| --- | --- |
| 会话代号（工程层） | 这份答案属于哪一份工程层；换一份层就是换一份会话 |
| 存盘点 | `dirty` |
| 模型数 | `instances` 与逐模型那几格 |
| 编辑数据的身份 | 每份模型的值、顺序、身份、reference、`from_project`、起止帧、gravity，以及资产里的名字（资产按记录里的路径解析） |
| 会话序号 | `meta` 那一段（profile / origin / substeps / step_seconds / physics / load_end）与这一份会话解析过的资产 |
| 视图的身份 | 游标与 frame、选择（骨 / 控制器 / 形态 / 相机 / 选中的键）、手势覆盖（候选骨与候选形态）、preview、视角附着、编辑器相机、面板、显示开关、叠加层 |
| 撤销深度 / 游标 | 撤销那几格与游标站着那一格值的身份 |
| 姿态序号 | 站着那一帧的姿态水印 |
| 世界步数 | 那一帧世界推进了没有 |
| 渲染设备 / 工程路径 | 答案里同名的两格 |

答案里唯一不在键里的是 `changes`：它不是从外面读来的事实，而是派生存储自己"这一份重算了几次"的计数。判据（`test_426`）按它开篇写的射程不判它。

`RowModelSlot`（行模型那一份答案）的键是编辑数据的身份与解析资产的这一份会话；行表只读编辑数据与 `assets()`。一次键的写按 `a_key_write_moves_the_rows` 只挪一格并把身份换到新的那一格；别的写留在旧身份上，下一个读者整份重拼——那是少一次命中，不是答案从别处来。当前模型没有记忆化。

**一格已知的边界**：状态的 `pose_sha256` / `physics_advanced` 两格读的是站着那一帧的驻留记名（派生存储里的帧缓存与 `records`）。键里的姿态序号与世界步数在"又求值了一次"时动，但**不覆盖存储自己把那一格淘汰掉**：淘汰之后重算，这两格答"没有"，而键没有动。这两格不在机读状态里（`SessionCell` 没有它们），传下去的是类型化的 `AppState`，窗口的 `[PHYSICS] pose=` 读它；沿用下来的那条判据（`test_426`）不比这两格。这一票没有改这条边界，把它写在这里。

## 判据改动逐条

- `test_148`（会话动作在库外够不到）的 `ALLOWED_FACE` 删两行：`session_.state();` 与 `session_.state_text();`。那两个名字已经不在会话上，见证翻译单元不删这两行就编不过。删的是"允许的公开面"清单里的两条，不是一条断言；反证（每个 Action 名字在类外都够不到）与其余条目一个字节没动。
- `test_426`（同一把键给出相同的字节，票 11 留下来的那一条）扩到这三类读数：`VALUE_CELLS` 加 `state`，`STATE_CELLS` 点名比较的那些格（`has_model` / 当前模型的 `model_index` 与 `model_identity` / 顺序 / 游标 / 选择 / 档位 / 预览 / 候选）。不比较的格在常量旁边逐格写了理由：`changes`、`dirty`、`undo_depth`、`undo_cursor`、`history_cell_identity`、`from_project`、`project_path`、`model_reference`、`load_end`、`render_device`、`surface` 不是这把键的函数。行模型本来就整份逐字节比；当前模型就是 `state` 的 `model_index` / `model_identity` 两格。
- 同一个模块的反证加在既有的 `test_a_value_with_one_more_byte_is_red` 里（不新增用例）：把 `state.model_name` 多加一个字节，必须红并点名 `state` 与 `model_name`；原来那条改 `rows` 的反证照旧。值比较现在对表类读数点名到格（`the_cell(s): ...`），不再只给一个摘要。
- 删掉的判据：零条。`test_148` 删的两行是编译清单，不是用例。

## 件数

快档 **1490**（主干 1490，净 0）、自检 **398**（主干 398，净 0）。整档基线 1629 未跑（本票不是收尾票）；快档与自检的模块集合没有增减，`test_426` 的用例数前后都是 7。

## 三样绿（原文）

    $ mise run build
    [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-v12\build\mmdm.exe

    $ mise run test --tier fast --no-build -j 5
    [INFO] tier=fast jobs=5 pattern=test_*.py elapsed=277.6s perf=0
    counts: cases=1490 passed=1490 failed=0 errored=0 skipped=0 unknown=0 => green

    $ mise run test --tier self-test --no-build
    [INFO] tier=self-test jobs=8 pattern=test_*.py elapsed=116.7s perf=0
    counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green

这三趟都在收尾 rebase 之后、同一个提交（`c4eb87f1`，主干 `a6bffce0`）上跑；读数文件 `build/fast-run2.log` / `build/self-test-run2.log`。rebase 之前同一份源码也跑过一遍同读数（`build/fast-run.log` 1490 / `build/self-test-run.log` 398）。

## `--api-json` 两跑

    $ build/mmdm.exe --api-json > build/api1.json   # rc=0
    $ build/mmdm.exe --api-json > build/api2.json   # rc=0
    $ cmp build/api1.json build/api2.json && echo identical
    identical
    ce0f24b1eb5b60f4d352b6c6dbe6c6a25702cbdc73b9a9c15aa74f0685ffae39  build/api1.json
    69558 字节

与主检出（`66bd52c7` 的 `build/mmdm.exe`）同一次导出逐字节相同（同一枚 sha256），所以这一票没有增删算子名、参数、可见性或写面。机读状态的键（`session_state_text` 的 `SessionCell` 那张表）一行未动；状态那两个新入口不改变这一份文本。

## 最可能被推翻的一个决定

三个读数仍然收 `const AppSession &`（`the_state` / `the_row_model`），而不是直接把三份值当形参。好处是这一票不动上下文也不动 07 的 46 个实现体；代价是"读数是关于三份值的纯函数"在这三个入口上还只是算式里的事实，不是签名里的事实。07 那一步要把形参换成 `(const EditData &, const View &, const EditStack &, const DerivedStore &, 那四格宿主事实)`，改的是三个入口与它们的调用点，不动 `readings.cpp` 里的算式。另一种做法是这一票就加一个"三份值 + 派生存储 + 宿主四格"的输入结构，但那会同时长出一个新的会话访问面；按"一次搬一类"的规矩没有做。

## 做不到的明写

- 状态那两格姿态读数（`pose_sha256` / `physics_advanced`）在派生存储被淘汰之后答"没有"，键不发生移动。它们不在机读状态里，沿用下来的判据不比它们；要修得让"那一帧的驻留求值"成为三份值之外的第四个输入，或者让那一格不再住在可淘汰的派生存储里——两件都超出这一票。
- 这三类读数在会话上归零，但它们仍以会话为入口；"算子签名里不出现会话类型"是 07 的判据，不是这一票的。
- 本票没有跑 `--tier full`：它不是收尾票，整档由 closing 那一票跑。
