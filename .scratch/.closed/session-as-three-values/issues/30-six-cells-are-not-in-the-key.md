# 30: 状态答案里有六格不在这把记忆化的键里

**What to build:** 状态答案的六格（`changes`、`surface`、`from_project`、`history_cell_identity`、`load_end`、`model_reference`）**不在** `AppStateStamp` 里。今天没出事，只因为"这几格每动一次，键里总有一格跟着动"——那是"两件事恰好一起动"，也就是一句「记得同步」。

**Blocked by:** None

**Status:** done

## 实测（票 29 逐格量出来的，票 12 那几句覆盖论全部被推翻）

| 格 | 票 12 的说法 | 实测 |
| --- | --- | --- |
| `history_cell_identity` | "撤销深度/游标盖住它" | **不成立**：两台宿主编辑身份相同、depth 与 cursor 都是 0，这一格答 `86bd…` 与 `7d12…` |
| `from_project` | "编辑身份盖住它" | **不成立**：同一份编辑身份，命令建出来 `false`，打开工程 `true` |
| `model_reference` | "编辑身份盖住它" | **不成立**：同一份编辑身份，绝对来源 vs 文件里的相对引用 |
| `load_end` | "会话序号盖住它" | **不成立**：同一份编辑身份，`40` vs `0` |
| `changes` | 不在键里（派生存储自己的计数） | 成立，**但它是答案里的一格** |
| `surface` | 不在键里（哪条门问的） | 成立，**但它是答案里的一格** |

## 任务（两条路，选一条，说清为什么）

1. 让这六格各自在键里有一格（例如装载记录的身份、工程文件引用那一份的身份、门那一侧的名字）；或
2. 不让状态答案答它们（它们不是"这份值此刻的样子"，而是"它是怎么来的"）。

判据：同一份编辑数据 + 同一份视图，**改变这六格中任何一格的一个来源**，状态答案必须跟着变，且**不靠别处的键一起动**。反证从外面驱动（换工程、装载、两宿主），产品里不许留开关。

- [x] 六格逐格的处置与理由
- [x] 每格一条反证（从外面驱动）
- [x] `--api-json` / 机读状态的键变了要解释并带版本
- [x] 三样绿；件数净增减 ≤ 0

## 处置：四格各进键一格，两格不在答案里

规则一句话：**这一格说的是这份会话此刻的样子，就进键；说的是这份答案自己、或者这一次调用，就不进答案。** 票面自己那张表已经这样分了：`changes` 与 `surface` 两行的"不在键里"本来就成立（票面写的是"成立，但它是答案里的一格"），另外四行的"盖住"不成立。

| 格 | 走哪条 | 理由 |
| --- | --- | --- |
| `history_cell_identity` | 进键（`AppStateStamp::history_cell`） | 撤销游标站着那一格**值的身份**，是这份会话此刻的一格；键里原有的是"几格"与"第几格"，没有史里那些值。它的主人本来就算着它（`EditStack::history_cell_identity()`），补的是既有的号，没有新计数器。 |
| `load_end` | 进键（`AppStateStamp::load_end`） | 装载记录的末帧，与存盘点、工程路径同一族：会话自己的事实，答案里有一格。 |
| `from_project` | 进键（`AppStateStamp::project_format`） | 这一格读的是"文档上有没有写入者留的格式戳"；键里放那枚戳本身（事实），不放它的投影（true/false）。 |
| `model_reference` | 进键（`AppStateStamp::model_reference`） | 文档给当前模型写下的那串引用（没有时是它的来源）。它是文档自己的事实，答案里另有一格 `model_path`：同一份内容两种拼法，两把键。 |
| `changes` | 离开答案 | 它说的是这份派生存储算了几次，不是会话此刻是哪一格。让它进它自己那把键是循环：把这计数加一的那一笔，正是收下这一份答案的那一笔。计数搬进派生账（`derived_store` 的 `states_computed`，账版本 2 → 3），判据的读数点跟着搬家、期望值一格没动。 |
| `surface` | 不动（它本来就不在答案的记忆化那一份里） | `AppState` 里没有这一格：门是这一次调用的，由调用自己回答、问一次答一次，不会过期。键不该有一格它不读。 |

改了哪几处（`d5779424`）：`AppStateStamp` 多四格、`the_same_version` 逐格比它们、`the_state_stamp` 逐格从它们的主人那里取；`AppState`/`SessionStateCells` 各少 `changes` 一格；派生账多 `states_computed` 一格并把版本升到 3；GUI 那两处"行模型换没换"改读编辑数据的身份（行模型就是它的函数），不再读存储的计数；两条探针行不再印 `changes=`。机读状态的键因此变了，`mmdm.api/25` → `/26`（这一份出口里没有那一格，所以升的是号，不是那份表）。

## 反证（从外面驱动：两个进程 = 两台宿主）

同一份编辑数据 + 同一份视图，改一个来源，答案里那一格就跟着换；键那四格（`edit_identity`、`frame`、`start_frame`、`preview`）不动。

命令建出来的一台（A）与打开同一份工程的一台（B），编辑身份逐字相同：

    A {"edit_identity": "c84528e2…a4e", "from_project": false, "history_cell_identity": "c84528e2…a4e",
       "load_end": 40, "model_reference": "assets/fixtures/single-joint-pendulum.pmx"}
    B {"edit_identity": "c84528e2…a4e", "from_project": true, "history_cell_identity": "c84528e2…a4e",
       "load_end": 0, "model_reference": "../../assets/fixtures/single-joint-pendulum.pmx"}

两台宿主把同一份值走到同一个身份（`5c454795…9188`）、同一个视图（frame 12、start 0、export）、同样的撤销深度与游标（1 / 1），只差史里压过哪一格：

    C {… "undo_depth": 1, "undo_cursor": 1, "history_cell_identity": "26b526da…1d6"}
    D {… "undo_depth": 1, "undo_cursor": 1, "history_cell_identity": "5c454795…9188"}

`changes` 那一格换成账里的读数（同一条判法、换一个读数点）：读一次不动、一条命令长一格。

    {"before": 4, "after_a_read": 4, "after_a_command": 5, "after_another_read": 5}
    state has changes: False

## 判不了什么

四格进键这件事外面伪造不出来：产品没有一条读数说"键动了"，而这四格的每一个来源一动，键里别的格必然也跟着动（开工程动会话代号与工程路径、装载动编辑数据、写历史动游标），所以没有一条判据能踩到"少了一格"——今天够不到同一把键两种答案，正是票 29 量到的那件事。它们只有一处填（`the_state_stamp`）、一处比（`the_same_version`），而 C++17 没有默认比较，这张表仍是手写的：这是这一票留下的、只能靠结构之外的方式看着的一处。

## 判据改动（只搬读数点，一格期望值没改；一条用例没增没删）

- `test_426`：排除表少了 `changes`（它已经不是答案里的一格），另外四格的理由改写（它们在戳里各有自己一格，而这七份读数是不同的装载记录 / 不同的拼法）。比对的格因此只多不少。
- `test_330`、`test_331`、`test_124`、`test_91`、`test_190`、`test_138`、`test_407`、`test_127`："改动计数"那一格改从 `derived_store` 的 `states_computed` 读；`test_127`/`test_138`/`test_190` 里那一条"这一读没有动会话"改成比整份状态答案（比一格的更强）。
- `test_123`（器械）少一格 `cells.changes`；`test_84` / `test_180` / `api_json_support` 的 schema 号跟着换到 `mmdm.api/26`。

## 三样绿（原文，3 核，`d5779424`，两趟读数里 `dirty=no`）

    $ mise run build
    [OK] D:Koracansourcecppmikumikudream.dshwt	-v30uildmmdm.exe

    $ mise run test --tier fast --no-build -j 3
    [INFO] tier=fast jobs=3 pattern=test_*.py elapsed=430.0s perf=0
    counts: cases=1490 passed=1490 failed=0 errored=0 skipped=0 unknown=0 => green

    $ mise run test --tier self-test --no-build -j 3
    [INFO] tier=self-test jobs=3 pattern=test_*.py elapsed=276.1s perf=0
    counts: cases=398 passed=398 failed=0 errored=0 skipped=0 unknown=0 => green

（读数文件：`build/test-results/20261111T053846Z-fast-j3.txt`、`20261111T054339Z-self-test-j3.txt`。）

## 件数

快档 **1490**（主干 1490，净 0）、自检 **398**（主干 398，净 0），一条用例都没有增删。整档这一趟没有跑：主管给的是三样绿（build / fast / self-test），3 核上整档要另加一次 `portable-build` 与约一刻钟，留给收尾那一趟。

## Comments

票 29 原文：「今天够不到「同一把键两种答案」：这几格每动一次，键里总有一格跟着动……派生存储不会交出过期答案。要收紧得让这几格各自在键里有一格，或不让状态答它们——那是产品改动，不是这一票的。」

这与票 25（`pose_serial`/`world_steps` 缺格）是同一类缺陷：**记忆化的键少了一格事实，答案就从别处来**。票 25 那次已经出过事；这六格是同一个形状，只是还没有判据踩到。

