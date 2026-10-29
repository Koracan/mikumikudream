# 13: 导入模型只有一道门（`import_model` 退场）

**What to build:** `import_model` 消失。往场景里装一份模型只有 `add_model` 一道门 —— 空工程里的第一份也走它，而且它**不必知道自己加的是不是第一份**（0 份模型的会话也有拾取会话，只是拾取不到东西）。"工程是不是空的，要不要先开一份会话"这种选路不出现在任何算子里：会话由 `new_project` / `open_project` 开，装模型由 `add_model` 装，需要把两件事串起来的场合（窗口的文件行、命令行的 `--model`）由**内置脚本**串。

**Blocked by:** 06, 07, 08

**Status:** resolved

- [x] 声明表与发布面里没有 `import_model`，`add_model` 在 0 份模型的工程上照样装得进第一份
- [x] 0 份模型的会话也有拾取会话（只是拾取不到东西）；`add_model` 不知道自己加的是不是第一份，两条路同一条代码
- [x] `add_model` 装进来的那一份成为当前模型，并且它是一笔可撤销的追加
- [x] 窗口的文件行与命令行 `--model` 都靠内置脚本把"开一份会话 + 装一份模型"串起来，脚本读的是读数，不是"猜哪条路"
- [x] 判据、benchmarks 与 tools 的门口令只有 `add_model`（`door()` 一处改完）
- [x] 反证：把 `import_model` 加回声明表，重钉的那条判据必红

## 为什么

`import_model` 存在的唯一理由是选路：会话空着就先开一份、已经有会话就追加。票 06 把"开会话"这一半剥走之后，它只剩"追加一份"，而 `add_model` 就是这件事 —— 两个算子说同一件事，就是两条来源。选路属于调用方（内置脚本 / 命令行组合），不属于算子面。

第二条（用户同日下的）：**"0 份模型的会话没有拾取会话"这个前提本身就是错的**。它完全可以有拾取会话，只是拾取不到任何东西。于是"装第一份模型"与"追加一份模型"没有任何区别 —— `add_model` 不必知道自己加的是不是第一份，`current_model()` 那几格存不存在只由"那个下标上有没有模型"决定。今天代码里三处把两件事绑在一起（`open_an_empty_project` 与 0 份模型的工程装载都 `release_session()`；`do_import_model` 先接上拾取会话再追加、失败还回滚），都随这张票一起收掉。

顺带收掉票 06 记下的那条边界：`add_model` 在 0 份模型的工程上拒绝，是因为它的守卫读拾取会话；这条边界现在不成立了 —— 第一份模型也走它。

## 判不了什么

"打开模型就把会话整个换掉"那件事（`open_project` 是工程，不是模型）。会话的来源仍然只有一处。


## Comments

落地：main `2a425f83`（分支提交 `641bc542`，43 个文件）。

### 改了什么

- 声明表删 `import_model`；`add_model` 的摘要改成"空工程（0 份模型）的第一份也走这道门，那一份就是当前模型"。
  行实现 `kImportModelRow` / `run_import_model` / `refusal_import_model`、门面 `SessionLibraryDoor::import_model`、
  `AppSession::import_model` / `do_import_model`、`GizmoSession::release_session`（没有读者了）一起退场。
  对外 schema 跟着进到 **`mmdm.api/19`**（理由与票 10 同：读 /18 的人会去叫一个不存在的算子）。
- **0 份模型的会话现在有拾取会话**：`open_an_empty_project` 与 `load_project` 的 0 份模型那一支改成 `gizmo_.adopt`
  （宿主还没交像素时宽度取 1280、高度按会话自己的相机宽高比算，`set_viewport_size` 之后照旧更新）；
  `current_model()` 的"当前模型存不存在"只由"那个下标上有没有模型"决定。于是 `do_add_model` 只剩一句"没有会话"的守卫 ——
  **加第一份与加第二份是同一条代码路径**。
- 选路落在脚本里：窗口 File 行从 `AppActionLanding::Operator` 改成 Script，`command=add_model`；新增内置脚本
  `kAddModelScriptName="add_model"`（读 `state` 的 `has_session`，没有就 `new_project`；`ask_path`；`add_model(path)`；
  把算子那一行原样递出来）。命令行那条组合仍是 `open_request` + `add_model` + `open_motion`。
- 门口令：`tools/door.py` 第二步 `import_model` → `add_model`（`tests/door_support.py` 从它取，未改），24 个判据模块机械改名。

### 原始读数

    grep -rn import_model src/ = 0；mmdm --help = 0；mmdm --api-json = 0；mmdm_gui --api-json = 0；渲染出的 PYTHON-API.md = 0
    operators 103 -> 102；mmdm import_model --path x -> rc=2 "[FAIL] unknown operator: import_model"
    能力表：cells=42 landed=42 not_landed=[]；file.import_pmx 那一行 operator=add_model missing=[]

    同一份脚本（state / add_model(collision-pair.b.pmx) / state），两种起跑线：
      0 份模型的工程：BEFORE has_session=1 instances=0 has_model=0 undo_depth=0（没有 model_index/model_identity 那几格）
                       ADD ok=1 instances=1 model_index=0 model_identity=#1 undo_depth 0->1
                       撤销一次 -> "undo 'add-model':1 deltas; depth 1 -> 1, cursor 1 -> 0"，事后 instances=0 has_model=0
      已有一份模型：   BEFORE instances=1 model_identity=#1 undo_depth=1
                       ADD instances=2 model_index=1 model_identity=#2 undo_depth 1->2（其余形状逐格相同）
    0 份模型的会话拾取一次：ok=0 status=refused，消息点名"下标 0 越界 + 场景 0 份模型"，前后 state 逐格相同

反证：把 `import_model` 那一行加回声明表 → src=1、`--help`=1、`--api-json`=1、渲染文档=1、`mmdm import_model` rc=3；
还原后 0/0/0/0、rc=2。

### 判据侧

两处改了形（`test_64` 的 0x0 视口、`test_66` 的空工程相机手势）：原来判"装模型那一步按名拒绝"，前提是"装模型要像素"；
现在判同一条坏事的另外两半（装的那一步照装、要像素的那一步按名拒绝并点名 0x0；空工程的相机手势读 `cameras_matched=1`
且装配=拾取=控件那一份）。docstring 写清原判什么/为什么改/何时重立。

窄跑（最终 commit、`dirty=no`）：`test_281` 8/8、`test_60` 19/19、`test_59` 15/15、`test_6[3-8]` 80/80、`test_137` 5/5、
`test_141` 67/67、`test_175` 8/8、`test_186` 4/4、`test_199` 4/4、`test_210` 7/7、`test_112` 12/12、`test_114` 4/4、
`test_201/202/203`、`test_84` 39 例 22 通过 17 跳过、`test_180` 3/3、`test_182` 6/6、`test_148` 3/3、`test_257` 10/10、
`test_264` 7/7、`test_283` 17/17、`test_284` 11/11、`test_159` 5/5、`test_157` 11/11。

### 一条要说的

反证那一趟 `test_84`（api 面那条判据）在"加回一个自洽的算子"时仍是绿的 —— 它判的是"文档与 payload 逐格一致"，
抓不到"多了一个不该存在的算子"。抓得住这次退场的是名字那一组读数（`--help` / `--api-json` / 渲染文档里的 0）。
缺的覆盖是事实，写在这里，不假装还在：**今天没有判据钉"算子名字集合"**（钉了就是第二处来源）；要钉的话形状是
`--help` 与 `--api-json` 里 `import_model` 为 0，这一条留给票 12 决定要不要立。
