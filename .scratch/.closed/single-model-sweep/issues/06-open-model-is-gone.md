# 06: 把整个会话换掉的那个入口消失

**What to build:** 算子表、C++ 公共面、声明里都没有"打开模型"这个入口。"开一份会话"与"装一份模型"是两次调用；命令行上那两个开关是这两次调用的组合，不是第二条路。窗口里没有任何一行指向它。

**Blocked by:** 00, 01, 04

**Status:** resolved

- [x] 声明表里没有这个名字，发布出去的算子面里也没有
- [x] 两次调用之后读数逐格与今天一次之后相同（模型、身份、动作、preview、起止帧），差别只在动作不再被重读
- [x] 命令行那两个开关内部改成这两次调用；模型开关不再重建会话
- [x] 窗口的文件行与探针里没有指向它的一行
- [x] 反证：把它加回声明表，第一条必红

## 今天的样子

它的语义就是把会话整个换掉（装载里那句原文写的是"替换会话持有的那一份"）：换模型时把已经在动作路径上的那一份重新套回去，所以编辑过的动作会被丢掉。窗口的文件行、能力表那一行、探针的提示语都指向它。整理模型池那一批时已经把它记成欠账：约 134 个文件，其中 122 个是判据模块。

## 判不了什么

拖拽导入、多选导入、导入时先问一句。窗口文件对话框那一套（它跟着这一刀换成追加）。


## Comments

落地：main `e1eccc95`（分支提交 `005fb9cf`，11 个文件、+109/−146）。

### 改了什么

- 声明表删 `open_model` 那一行；`run_open_model` / `refusal_open_model` / `kOpenModelRow` 与
  `SessionLibraryDoor::open_model` 一起删；`AppSession::open_model` / `do_open_model` / `load` / `load_request` 消失。
- 开一份会话只剩一处 `open_an_empty_project`（能接描述会话的那组参数：start / end / aspect / frame cache；
  profile 与 preview 仍读会话自己那两格）；`open_request` 遇到请求里带模型/动作路径**按名拒绝**并指着
  `import_model` / `open_motion`。
- `import_model` 只在会话上追加（decl 的 context 由 None 改成 Session、`creates_the_session` 由 true 改成 false）；
  没有会话时按名拒绝。
- 窗口探针的 `--model` / `--motion` 内部就是那三次调用（开一份会话 → `import_model` → `open_motion`），各自一行事实；
  探针那句提示语改成指 `import_model` / `open_motion`。
- **`--end` 在这一刀里第一次做漏了**（装动作会把 live 末尾重算，请求里给的末尾被静默忽略），主控退回之后补上：
  请求里给的末尾是**会话自己的一格事实**（`TimelineRequest::end_pinned` → `TimelineSession::end_pinned_`），
  钉住时 `recompute_the_numbers` 只重算这一份模型的最大键帧、live 末尾留在钉住值上；没钉住时照旧推出去。
  工程文件本来就有 `timeline.start / end / end_live` 三格，钉住的会话存盘与起点 exe 同形，**没有新格、版本没动**。
- 票 06 第 6 条欠账（内置 profile 回退那条 WARN 在 `new_project` 开场时不被说出来）收口：会话自己的日志由
  "开它的那一次调用"说出来（`new_project` 与 `open_request` 各一次 carry），与它是哪一次调用开的无关。

### 原始读数（主控独立复核）

    --start 5 --end 40 + --model/--motion（两份真实样机，206 骨、7191 帧的动作）
      [OK] open_request: opened the session from the given parameters: an empty project, 0 model instance(s), frames 5..40
      CELL model  has_model=True instances=1 model_name=Tda式ミク・アペンド model_identity=#1
      CELL source model_path=…miku.pmx motion_path=…lamb-long.vmd has_motion=True
      CELL range  preview=export start_frame=5 end_frame=40 load_end=40 frame=5
      （与一次调用那一版逐格相同；差别只在 undo_depth 0→1 与 account_lines 0→2，动作只读一次）

    `build/mmdm.exe open_model --path x` -> [FAIL] unknown operator: open_model

实施方另记：`--end 40`（比动作短）、`--end 9000`（比动作长）、不带 `--end` 三臂都与起点 exe 逐格相同；
钉住的末尾存盘再读回——文件记 `end=40 end_live=40`，读回时 live 末尾按"从键重算"的规矩走（钉住只属于这一次装载）；
按名搜索 `grep -rn open_model src/` = 0、`--help` = 0、`--api-json` = 0；反证（把它加回声明表）→ grep 7、help 2、api-json 2、
`mmdm open_model` rc=3。

### 这一刀留下的红（真红，各有归属）

    counts: cases=418 passed=145 failed=107 errored=166 skipped=0 unknown=0 => not green
    （36 个仍在点名 open_model 的模块里 35 个红，470 处点名 `unknown operator: open_model`）

- 38 个文件（36 个模块 + `control_port_support.py` + `window_ledger.py`）仍点名那个入口 → 归票 09，一次接回来；
- `test_111` 一条：两次调用开场让 frame 0 多了一次合法的同帧重跑，那条判据的前提"削弱前后是同一份会话"被作废 → 票 09。

### 一条边界（主控裁决留下的）

`add_model` 在 0 份模型的工程上仍然按名拒绝（守卫读的是拾取会话）。这一批不修：0 份模型要装第一份模型的门是
`import_model`（它自己先把拾取会话接上再走同一处追加），产品上没有够不到的地方；修它要连带改 0 份模型那一整条拒绝面
（`test_258` / `test_281` 都在那片），不该混在这一刀里。这一刀只把两句指向已删入口的拒绝措辞改成说实话
（`add_model` 说的是"这份会话还没有模型，是一个空工程"；`move_model` 说的是"先开一份工程，或者新建一份"）。
