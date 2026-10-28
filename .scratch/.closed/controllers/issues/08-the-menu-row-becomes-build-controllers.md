# 08: 菜单那一行接到「生成控制器」

**What to build:** 编辑菜单上那一行从「从模型生成 IK 约束」换成「生成控制器」（en: Build Controllers），
落到 05 那条算子，票里写明旧名与新名的对应。

「从模型派生」有两面，各走各的。装进会话的那一面（会话动作）退成内部：不再占菜单、不再进可见帮助与随包清单；
为此会话动作的声明要多出一格可见性，且只有那一处读它——不许写一份按名字排除的清单，那是第二处来源。
把整份图写到盘上的那一面（命令行）留可见、行为不变：快照那条路一次只写一条约束，
所以它是唯一能产出一份完整图文件的命名入口。

那条动作的强制开关保住名字、换掉理由：新的理由是「会丢掉用户改过的图」。

**Blocked by:** 05

**Status:** resolved

- [x] 菜单里有「生成控制器」这一行，触发之后落成 05 那条算子（读数报出 landed）
- [x] 「从模型生成 IK 约束」这个名字不再出现在菜单与可见帮助清单里
- [x] 装进会话的那一面变成内部：不在菜单、不在可见帮助、不在随包的可见清单里
- [x] 会话动作的声明多出一格可见性，且只有一处读它（没有按名字排除的清单）
- [x] 那条动作的强制开关按「会丢掉用户改过的图」重写说明；「会丢掉接管账」这个理由不再出现在任何说明里
- [x] 把整份图写到盘上的那一面仍然可见、行为不变（既有判据不红），并有一条判据守着它是唯一能产出完整图文件的命名入口
- [x] 中英两份文案都换了，没有残留的旧串

## Comments

旧名与新名的对应：菜单稳定名 `mmdm_action_build_ik_graph` -> `mmdm_action_build_controllers`，
落点 `build_ik_graph` -> `build_controllers`，中文「从模型生成 IK 约束」->「生成控制器」，
英文 `Build IK Graph from Model` -> `Build Controllers`；能力表那一格 `edit.build_ik_graph` -> `edit.build_controllers`。
i18n 三族 key 跟着稳定名走（`action.` / `action_tip.` / `readme.walkthrough.note.`，en 与 zh 各一条）。

做了什么：

- `SessionDecl` 多一格 `OperatorVisibility visibility`（缺省 Visible；37 行里逐行明写，只有 `build_ik_graph` 写
  Internal）。唯一读者是 `src/session/session_operator_list.cpp`（原来硬写的 `Visible` 换成读这一格）。没有
  按名字排除的名单。
- 装进会话的那一面：`build_ik_graph` 不在菜单、不在 `--help` 清单（`--api-json` 报 visible=false）、不在随包
  那两份文档的可见那一份里；它仍在注册表里、仍能被脚本按名调用。
- 把整份图写到盘上的那一面（`ik_graph_from_model`）行为未动、仍可见。
- `force` 的说明改成「手上这份图不是这次派生会得到的那一份（用户改过）」；`ik_graph` 那条读数的说明补上
  第五个来源值 `controller`，并删掉已经不存在的那一格（接管账）的描述。

在哪被判：`tests/test_246_the_menu_row_builds_controllers.py`（18 条，七族）。

- 菜单（一次 zh 的窗口读数）：`[OK] window action mmdm_action_build_controllers` 在 Edit 里、label「生成控制器」；
  `[STEP] … command=build_controllers` 与脚本答案里的 `landed=build_controllers`，且 `ik_graph_source=controller`、
  `generated>0`（这个模型的手臂本来没有 IK）。
- 旧名：菜单表与目录里都没有旧的稳定名、旧 key 与两句旧显示文本；可见 `--help` 清单里没有 `build_ik_graph`、
  有 `build_controllers`。
- 两面：`--api-json` 的 visible、`api_doc` 与 `api_doc_internal` 渲染出来的随包文档字节各判一次；没有窗口的宿主上
  按名调 `build_ik_graph` 仍跑、答案的 `ik_graph_source=model`。
- force 与「接管账」：`--force` 的说明与渲染出来的那一页说「用户改过」；整张算子表的说明与那一次窗口渲出的
  全部状态提示里都没有那两个词（`takeover account` / 「接管账」）；反证：把出口的 force 说明换回旧句子即红。
- 图文件：`fk_to_ik` 一次写 1 条（文件里只有 `constraint.0`、自报 `1 constraint(s)`），`ik_graph_from_model`
  一次写满模型声明的 2 条（`constraint.0/1`）；两者都可见。
- 可见性那一格：`session_state_shape_test.exe` 自报的声明表逐行与 `--api-json` 的 visible 对账（声明 internal 的行
  没有一个还露在可见面上），并钉住 `build_ik_graph` 是唯一一条 internal、票 04/05/07 那四条与
  `ik_graph_from_model` 仍 visible；反证：把 `build_controllers` 那一格改成 internal 即红并点名。
- 中英两份：三族 key 的 en/zh 两列都在、互不相同、都不是旧串。

先红后绿（三种坏法各红一次）：

- 菜单行换回 `mmdm_action_build_ik_graph`：4 条红（窗口 rc=2；旧 action 名被点名；那一步 `command=build_ik_graph`）。
- `action.build_controllers` 的 zh 换回「从模型生成 IK 约束」：4 条红（渲染出来的 label 与目录那一格都点名）。
- `session_operator_list.cpp` 换回硬写的 `Visible`：4 条红（`build_ik_graph: its declaration says internal and the
  registry reports visible=True`；可见清单与随包文档也各红一条）。

判不了什么：

- 第二份按名字的名单若与声明那一格逐行写得一模一样，产品面看不出它是第二份；这里判的是「注册表报的可见性 ==
  声明那一格」这条契约（两份一漂就红）。
- 「随包清单」读的是同一个注册表在**命令行程序**上的出口（两个前端装同一份会话模块）；窗口程序自己那张入口表的
  两向对账在 test_87。
- 「唯一能产出一份完整的图文件」判在票面点名的那两条路（`ik_graph_from_model` 一次写全 vs `fk_to_ik` 一次一条）。
  再出现第三条也写整份图的路时，没有一条读数会说「这一条写的是整份」——那时要产品自报一格。

改了哪些旧判据（都不算弱化，理由在每一条后面）：

- `test_193`（删两条）：它们判「点 Edit 那一行会得到一份从模型派生的图」。菜单那一行现在落 `build_controllers`，
  那件事不再成立；留着它就是把旧行为钉死。它还留下的两半（按名调用派生一次图就进会话、两条路逐字节相同）原样判。
- `test_59`（改一行表 + 一条注释）：动作表里那一项换成新稳定名与新落点，`REFUSED_ON_THIS_FIXTURE` 换成
  `mmdm_action_build_controllers`（这个夹具没有手臂那三根标准骨名，`build_controllers` 认不出链就点名拒绝）。
  判的东西没变：窗口里有什么、每一下恰好一行账、无会话时那句具名拒绝。
- `test_27`（改一条）：内部入口「不在清单里、仍可按名调」原来用「跑一遍、rc=0」判。票 08 让一条**只活在交互那一面**
  的内部入口进了这份名单，命令行上它没有 execute 路，所以这条路永远给不出 rc=0。换成这一面能读到的最强事实：
  rc=3 + 答案点名它（`known, with no headless entry`），而不是 rc=2 的 `unknown operator`。名字不在注册表里时
  照样红（rc 会掉到 2 且那句话出现）。
- `test_32`（改一行名单 + 那句判词）：内部入口集合的那条清单从「只有验收器械」变成「验收器械 + 会话里那一面」。
  这条清单本来就是逐条手写的（每加一条内部入口就要加一行），判的仍是「集合恰好是这些」，不是放宽成「至少这些」。
- `test_123_session_state_shape.cpp` 与 `instrument_self_report.py`（各加一格）：器械自报的声明表多一格
  `visibility`；没有它，新的那一格可见性在测试机器上根本没有读者（test_246 拿它跟注册表对账）。

留了什么旧账：

- `tests/test_246` 起一次窗口程序（`mmdm_gui python --script`，offscreen，zh）。`tests/window_ledger.py` 不在本票
  边界内，所以这个模块没有 `WINDOW-MODULE` 那一行、也没有预算那一笔（1 次冷启）。补法：在
  `WINDOW_COLD_START_BUDGETS` 加 `test_246_the_menu_row_builds_controllers: (1, "…")`、在 `WINDOW_HOST_REASONS`
  加一行，再在模块头加那个标记。
- `test_193` 削掉两条：原来判「点这一行会得到一份从模型派生的图」。菜单那一行现在落 `build_controllers`，这件事不再
  成立（不是放宽：判的是产品已经不再做的那件事）。按名调用那一半、以及两条路逐字节相同那一半原样留着。

给后面票的契约：

- 会话动作的可见性写在 `SessionDecl::visibility`，只由 `session_operator_list.cpp` 读。加一条内部会话动作只改那一格。
  同名两半的行（TwoWays）整条露不露面仍由注册表的合成规则决定（有一半 Internal 整条就 Internal）。
- 菜单那一行的稳定名是 `mmdm_action_build_controllers`，落点 `build_controllers`；i18n 的三族 key 跟着稳定名走。
- `build_ik_graph` 是内部名：脚本可按名调，别把它写回菜单或可见清单；`ik_graph_from_model` 是唯一写整份图文件的
  可见入口。
