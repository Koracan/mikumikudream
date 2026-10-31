# 02: 读数不再替一份模型说话

**What to build:** 会话读数里那五格——有模型没有、有动作没有、模型路径、动作路径、模型名——改成从当前模型那一份派生，而不是从会话上两格字符串派生。于是 2 份模型的场景里它们说的是当前那一份，0 份模型的工程里它们答得出"没有"。

**Blocked by:** 00

**Status:** resolved

- [x] 2 份模型的场景里这五格说的是当前模型那一份；换当前模型之后它们跟着换
- [x] 0 份模型的工程里这五格答得出，缺席的那一格缺席，不报"第 0 份"的数
- [x] 读数不再从会话那两格字符串派生（两格本身到票 07 才删，见下）
- [x] 依赖这五格的既有判据改形而不失效（判的是仍然成立的事实，只是来源换了）

## 今天的样子

那五格在会话读数与机器读状态两处各有一份，来源是会话上那两格字符串（模型路径与动作路径）。而"场景里有几份模型"、"每一份的身份"、"顺序"、"当前模型"这几格早就是逐模型的读数了——同一个读数结构里两套口径并排活着。

## 判不了什么

不判"当前模型是哪一份"（那一格已经有了，且按名缺席）。不判身份的写法。不动这一批里任何产品行为。


## Comments

落地：main `4a5aa118`（分支提交 `196e0c06`，5 个文件、+23/−14，全在 `src/`）。

五格现在从当前模型那一份实例派生（`AppSession::state()`）：`has_model = current_model().present`、
`has_motion = !motion_source.empty() || !motion.empty()`、`model_path = source_path`、
`motion_path = motion_source`、`model_name = model.name`。`ModelInstance` 因此多了 `motion_source`
（这一份动作的来源），在三处写它：`TimelineSession::open` 的请求动作、工程装载（按工程文件解析）、
`load_motion_into`。读数那三格（`model_path` / `motion_path` / `model_name`）的"何时出现"从
`WithTheSession` 改成 `WhenTheCurrentModelIsNamed`：0 份模型时缺席，与 `model_index` / `model_identity` 同形。

### 原始读数

主控独立复核（`build/mmdm_gui.exe python --profile none --script`，offscreen，同一份脚本里走完）：

    2 份模型，当前=#2      has_model=1 has_motion=0 model='衝突対A' #2 instances=2 model_path=collision-pair.pmx motion_path=''
    在 #2 上装一份动作       has_motion=1 motion_path=collision-pair.vmd
    删掉 #2（下标 1）       has_model=1 model='単関節振り子' #1 instances=1 model_path=single-joint-pendulum.pmx motion_path=''
    删掉最后一份            has_model=0 instances=0；model_path / motion_path / model_name 三格整体缺席（不是空串，不是第 0 份）
    new_project（0 份）     {"has_model":false,"has_motion":false,...,"instances":0,...}，三格没有键

实施方的两排读数（换当前模型前后）与上面同形：`select_model` 前后五格整体换到另一份，另一份的 VMD 不再报在它身上。

### 读者那一侧

`grep -rn "model_path_\|motion_path_" src/` 之后，读数模块（`session_state.cpp/.h`、`session_state_json.cpp`、
`gui/{shell,structure_view,time_view,properties_panel,window_probe}.cpp`）一处都不读它们；剩下的命中全是写
（装载那几处）与四处非读数用途（open_request 的散文、`open_model` 的重开调用、dump 参数、导出用的那份路径），
那些归票 06 / 07 / 08。会话上那两格字符串本身留着，票 07 与装载请求一起删。

### 两处刻意改变的读数（都建立在"会话替一份模型说话"这个旧前提上）

- 从工程文件打开的会话：旧读数是 `model_path=""` / `motion_path=""`（工程装载从不填请求的那对路径），
  现在答的是当前那一份解析之后的来源与动作来源。
- `has_motion` 旧的意思是"打开过一份工程"（0 份模型的工程、动作里一个键都没有的模型也答 1），
  现在答的是当前那一份有没有动作。

其余 1 份模型的场景逐格不变（同一串值，只是换成从实例上读）：`test_98` 的 `model_path == MODEL`、
`test_92` 的 normpath 相等、`test_60` 的 open_project 逐格对照都绿。

### 判据侧

一个模块都没改：没有哪条判据判的是"这一下变了的那个形状"。窄跑（`dirty=no`，提交上）：123 3/3、153 14/14、
59 15/15、60 19/19、92_window 13/13、98 21/21、129 18/18、136 12/12、141 67/67、248 10/10、273 7/7、281 8/8、282 5/5。
