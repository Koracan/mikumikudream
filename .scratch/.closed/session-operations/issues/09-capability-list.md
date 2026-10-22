# 09: 能力清单判据

**What to build:** 一张小的、「用户在窗口里能做的**改动**」的清单，每一条对到一条算子名；对不上就红并点名。第一版只覆盖「改动」这一档：装 / 存 / 导出、擦洗、选择、改姿态、打键、拖拽的产物、撤销与重做。

**Blocked by:** 05

**Status:** done

- [x] 清单与算子名逐条对上；任何一条缺算子名、或那条算子不在注册表里，判据红并点名
- [x] 反证：把清单里某条算子改名，判据必须红
- [x] 判据的文档里写清它不覆盖什么（视图状态、帮助、退出、记账）

## Comments

### 一、清单本身（第 1 条勾）

`tests/test_147_the_capability_list_names_operators.py`。`CAPABILITY_LIST` 二十行，一行三格
（用户看得见的那件事的稳定名, 算子名, 一句凭什么这两者是一件事的说明）。算子名**只有一个来源**：
`mmdm --api-json` 的 `operators`（取数口只有一处：`tests/api_json_support.operator_face()` —— 这一份不抄
注册表、不解析 C++）。

判据只有一件产品事实：**每一条点名的算子都在出口里**。缺一条 ⇒ 红并点名那一行（稳定名 + 算子名 + 那一句）。
另外四件都是清单自己的形状：清单非空、出口非空、每行三格都在、稳定名不重复。

当前读数（`[T147]` 那一行，真跑）：

    capability rows: 20, naming 19 distinct operator(s) of the 47 the exit reports

二十行按族：装 / 存 / 导出 6（new_project / open_model / open_motion / open_project / save_project /
export_baked_vmd）；擦洗 1（set_frame）；选择 3（select_bone / select_model / pick）；改姿态 1（edit_pose）；
打键 2（菜单那一行是 keypose，拖拽的产物是 motion_set_key）；拖拽的产物 1（ik_takeover）；撤销与重做 2；
View 菜单上真的改会话的 4（set_preview ×2 —— 两个菜单项同一条算子、toggle_physics、reset_physics）。
19 而不是 20：`set_preview` 那两个菜单项同一条算子。

### 二、反证读数（每条都真跑一遍）

1. **清单那一侧**（票面第 2 条勾）：把 `viewport.click` 那一行的算子名 `pick` 改成 `pick_a_bone` ⇒ 红，
   点名那一行：

       row 10 (viewport.click -> pick_a_bone) names the operator pick_a_bone, and the exit does not report
       that operator (the row: viewport.click -> pick_a_bone: clicking a pixel of the viewport selects the
       bone under it, ...)

   同一跑里控制组那一条自报 `the control group is red to begin with`（2 failed / 5 passed / 7 cases）。
2. **产品那一侧**（同一判定函数喂一份少了名字的出口）：`row 14 (viewport.grab_handle -> ik_takeover) names the
   operator ik_takeover, and the exit does not report that operator (…)`。
3. **空集**：空清单 ⇒ `the capability list is EMPTY: this criterion judges nothing then (an empty list is not
   'the window can change nothing' but 'nobody looked')`；空出口 ⇒ 同形那句（`the exit reported not one
   operator name …`）。
4. **坏行**：一行缺稳定名 / 缺算子名 / 缺那一句说明 / 与别人共用一个稳定名 / 格数都不对 ⇒ 逐条点名
   （四条都在模块里真跑，`test_an_incomplete_row_is_red_and_names_that_line`）。
5. **清单被掏空**：少于 16 行 ⇒ 红（`the capability list has only N row(s): a whole family of the change tier
   is gone`）。它守的是"一整族被删掉"，不是"少了某一行"（后者由上面那条逐条对账判）。

### 三、文档里写清不覆盖什么（第 3 条勾）

模块 docstring 有一节「不覆盖的东西，逐样点名」：**视图状态**（编辑器相机四样、面板 / dock 显隐、语言开关）、
**帮助**（用法 / 关于）、**退出**（关窗那条流程，含它问的那一次存不存）、**记账**（账行、上传账本与装配读数、
播放那一拍、拒绝文案）。同一段还写清这条绿**不说**三件事：窗口里那条路真的走了算子（test_146 的白名单与窗口路径
那一族）、出口里不该有清单外的改会话算子（test_124 / test_146）、清单覆盖了所有算子（它只覆盖"改动"这一档）。

### 四、判过的判断（要复核的三处）

1. **清单收进了 View 菜单那三族（预览模式两项 / 物理 profile / 重置物理）**。它们既不是视图状态，也不属于
   帮助 / 退出 / 记账：它们改会话、进会话账，所以按"改动"这一档该在。票面那句枚举（装 / 存 / 导出、擦洗、选择、
   改姿态、打键、拖拽的产物、撤销与重做）没点它们 —— 这一处是我按「语义完备」扩的。复核若认为第一版只留票面那六族，
   删掉这四行即可，判据形状一个字都不用改。
2. **二十行用的是清单自己的稳定名**（`file.import_pmx` 这种点分写法），不是 `app_actions()` 里那些
   `mmdm_action_*`：其中七行（时间轴滑块、大纲两行、视口那一下、属性面板那一格、手柄两次拖拽）根本没有菜单项，
   混两套词汇会让"哪一格是产品的事实"变模糊。这一票只把**算子名**挂到产品出口上，别的名字不进任何对账。
3. **擦洗那一行的"是一件事"是操作级的**：窗口的滑块走时间轴控件的 `go_to`（spec Out of Scope 第 2 条点名推迟的
   那条直连），`set_frame` 走 `move_cursor`；两者挪的是会话同一个游标，滑块另外把世界跑到那一帧（它要画）。
   这一票只判"清单点名的那条算子在出口里"，不改产品，所以那一行照写，并把这条事实写进它的说明格。

### 五、没有被写进清单的算子（这一条对它们一个字都不说）

`dump_bones`（探针 / 命令行才有）、`motion_delete_key`（今天没有窗口入口）、评测算子那一族（`collapse` /
`fk_to_ik` / `ik_graph_from_model` / `eval_probe` …）、读数那几条（`state` / `log` / `evidence` /
`appearance` / `digest`）都不是"用户在窗口里做出来的改动"。反向（"出口里不该出现清单外的改会话算子"）不在本票
射程 —— 那是 test_124 与 test_146 判的事。

### 六、相邻的欠账（不在这一票里）

时间轴面板与视口控件仍直连活对象（spec Out of Scope 第 2 条），所以"擦洗"这一档在窗口里今天不经过算子；收口它等于
重做播放那一半。`pixel_of` 挪游标那个缺陷仍由它自己那条判据钉着。`mmdm.api` 的号未动（涨号归票 11）。
