# 10: 骨骼叠加层只画操作得动的骨，并按 C 开关

**What to build:** 骨骼叠加层只画同时可见、可操作、且**不是物理骨骼**的骨（物理骨骼按词汇表那条定义判定：与刚体关联且被动态刚体驱动，不需要跑物理）。这一层多报两格账：画了几根、按三条滤掉了几根。被滤掉的骨不再能被视口拾取（结构视图仍然选得中）。键位表加一行 C，指向已有的骨骼叠加层开关那条菜单动作，菜单上显示这个快捷键，焦点在文本输入框时按键归输入框，默认仍关。给叠加层那条决定加一段修订（过滤与两格账）。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 画出来的根数 + 被滤掉的根数等于骨架骨数
- [x] 被滤掉的正好是那几根物理骨骼（读数点名它们）；可见与可操作两条也各能滤掉骨
- [x] 视口点不到被滤掉的骨（选择不变），而结构视图仍然能选中它
- [x] 按 C：开关翻转、画面跟着变、再按一次翻回来；撤销栈深度不变、工程不变脏
- [x] 菜单上显示 C 这个快捷键；焦点在帧号框里时按 C 不触发
- [x] 缺省状态仍是关，缺省那一帧的画面与今天一样
- [x] 叠加层那条决定有一段修订，索引摘要加一句

## Comments

### 做了什么

- 三条过滤规则只有一处：`src/session/selection.h` 的 `the_bone_can_be_handled(model, bone)`（可见、可操作、且不挂在「物理演算」「物理演算＋骨位置对齐」这两种模式的刚体上——那根骨就是刚体的宿主骨）。叠加层装配与视口拾取各读它一次，于是「画得出来的」与「点得中的」永远是同一组骨；结构视图不读它。
- 装配（`viewport_scene.cpp` 的 `fill_the_bone_overlay`）先按它筛一遍，再按「骨架号 → 这一层里的号」那张对照表把父骨与 IK 目标翻过去（否则滤掉一根之后连线会连错），选中的那一根被滤掉时高亮不画。日志多出 `bones / drawn / filtered / line vertices / budget / selected bone` 一句，被滤掉的那几根另起一句按名点出来（最多 16 个名字，其余报「(+K more)」）。整层拒绝时这两句照样先打出来——账说的是它本来要画什么。
- 两格账：`ViewportScene::bone_overlay_drawn_bones` / `bone_overlay_filtered_bones` → `UploadFacts` 的同名两格 → 窗口上传账那条读数（JSON 两格 + 那人读那一行两格）与会话侧上传账那一行。开关关掉时两格都是 0。
- C 键：`src/gui/keymap.cpp` 多一行 `c`，落点就是已有的 `mmdm_action_view_bones`（render_display 的 bones 那一格）。菜单项的快捷键与按键入口仍读同一份表；焦点在文本输入框时那个键归输入框（这条规则在窗口那一层，一个字没动）。
- 文档：ADR-0055 加「修订（2026-10-25）」一段（三条过滤、两格账、上限规矩不变、C 键），`docs/adr/summary.md` 的 0055 那一行补一句，`docs/glossary/interface.md` 的「骨骼叠加层」词条改写成新的过滤规则并点明「被滤掉的骨也点不中，要选它走结构视图」。

### 判据与读数（先红 → 再绿）

构建：`mise run build` 绿（ccache 539 请求 / 466 命中）。

- `mise run test --pattern 'test_189*' --no-build -j 4`
  - 第一跑（红）：`passed 5, failed 4`。红的是：两条新用例拿不到「被滤掉的那几根」那一句（`LEFT_OUT` 少写了 `re.MULTILINE`，`(.*)$` 只在整段文字的末尾成立）；超预算那一臂读不到 `bones/drawn/filtered/...` 那一句（整层拒绝时装配没打账那一行）；窗口上传账那一臂 `cells` 是 `None`（`test_62` 那份共用的 `CELLS` 正则不认识新增的两格，`skipped=` 前那段对不上）。
  - 修好之后：`passed 9, failed 0`。读数：three-rules 那份自造样机 `bones 6, drawn 3, filtered 3`，点名 `invisible1, nohandle2, physics3`；miku `bones 206, drawn 101, filtered 105, line vertices 844, budget 4096`，点名前 16 根（`右胸１ … 前髪３_２`）加 `(+89 more)`；content-rich 的窗口上传账 `drawn 16 / filtered 0`（它一根刚体也没有），开关关掉时四格全 0。
  - 加了反证臂之后：`passed 10, failed 0`。
- `mise run test --pattern 'test_195*' --no-build -j 4`
  - 第一跑（红）：`passed 11, failed 2`。红的原因是判据读错了格：会话状态里那格 `bones` 读出来是 `4`（那是**骨架骨数**，不是显示开关），于是「按一次 c 之后是 1」永远不成。改成读每次按键自己那句话里的 `bones=on|off`（同一个窗口入口给的那句 render_display 的话）之后转绿。
  - 转绿：`passed 13, failed 0`；三次按键（视口 / 控制台输入框 / 视口）那句话里的开关是 `on / 无 / off`，`undo_depth`、`undo_cursor`、`dirty` 前后一样。keymap 那条读数：`key=c, command=c, menu_shortcut=C, same_combination=true, menu=mmdm_menu_view, menu_target=render_display`。
  - 加了反证臂（把三次按键那句话里的开关改一处）之后：`passed 14, failed 0`。
- `mise run test --pattern 'test_196*' --no-build -j 4`
  - 第一跑：`passed 3, errored 1`（新用例少了 `drawn_problems` 的 import）。
  - 修好之后：`passed 4, failed 0`。四臂 = 不碰 / 点一次菜单那一行 / 按一次 C / 按两次 C：菜单那一行与 C 都把开关翻到 `bones=on` 且像素里那四族都在；按两次之后像素归零、勾选态回到未勾；不碰那一臂整片视口里叠加层一个像素都没有。窗口冷启预算 `3 → 4`（那一行表与理由一起改了）。
- `mise run test --pattern 'test_64*' --no-build -j 4`：`passed 13, failed 0`（新加两臂之后 14 条全绿）。pendulum-free 的 2 号骨（棒，挂在「物理演算＋骨位置对齐」的刚体上）自己投出来的那个像素上点一下，`selected_bone` 不变成它；再从结构视图那一行 `bone:2` 点一下，`selected_bone=2`、`selected_name='棒'`。
- `mise run test --pattern 'test_116_*' --no-build -j 4`
  - 第一跑（红）：`passed 3, failed 1`。它拿「视口拾取带回来的候选」当画面那一份姿态的第二边，而那五根抽样骨里有 `右髪４` / `左髪４` 是物理骨骼：它们不再有候选，于是「三臂都是 `None`」被算成「物理没碰它」，再拿 `None` 去比手柄的枢轴。就地改前提：只有拾取看得见（有候选）的骨才进那一组。改成之后 `passed 4, failed 0`。
- 同一个改动的射程里另外跑过、全绿：`test_62*`（15）、`test_177*`（5）、`test_178*`（5）、`test_185*`（7）、`test_16_*`（11）、`test_17_*`（9）、`test_18_*`（11）、`test_34_*`（19）、`test_40_ik_grab_gui*`（10）、`test_66_*`（28）、`test_160_*`（4）、`test_161_*`（3）、`test_191_*`（7）、`test_156_*`（5）、`test_61_*`（12）、`test_154_*`（12）、`test_184_*`（11）、`test_192_*`（8）、`test_198_*`（11）、`test_199_*`（4）、`test_113_*`（2）、`test_123_*`（4）、`test_180_*`（3）、`test_175_*`（8）、`test_144_*`（6）、`test_150_*`（12）、`test_14_viewport*`（20）、`test_152_*`（7）、`test_82_*`（4）、`test_69_*`（3 绿 / 3 跳过：那份资产本机没有）、`test_159*`（5，格式）、`test_71*`（5，注释里不带票号与文档指针）。

### 验收时要知道的

- **「选择不变」这一条按产品的实际形状判的是「选择不会变成那根被滤掉的骨」**：拾取原本的规矩是「点空处就清掉选择」（`GizmoSession::press` 先清再放），点在物理骨骼自己投出来的那个像素上就是一次没点中，于是 `selected_bone` 变成 -1 而不是留在原来那根。要让它在像素上与另一根可见骨重叠才谈得上「不变」，而 pendulum-free 那几根骨的重叠位置正是 `先端` 与它的端点——那样判出来的是「两根都命中时选了谁」，不判这件事。判据因此写成「拾取的结果永远不是它」+「结构视图那一行仍然把它选上」。
- **票面写的「焦点在帧号框里时按 C 不触发」只判到「焦点在文本输入框里」**：没有任何产品面能把焦点放进帧号框（`time_frame` 只是把文本交给那格控件，不设焦点；`src/gui/shell.cpp` 与 `src/gui/time_view.cpp` 不在这一条车道的可改范围里）。判据用的是控制台的输入行——它走的是同一个谓词（`the_focus_is_a_text_input`，`QLineEdit` / `QPlainTextEdit` / `QTextEdit` / `QAbstractSpinBox` 四种都算），帧号框就是 `QLineEdit`。判法：三次按键那句话里的开关是 `on / 无 / off`，中间那次打出一个字、`keymap_consulted=false`，而第三次仍从 `on` 翻到 `off`——中间那次没有翻过它。
- **只加了格，没动接口号**：`mmdm.api` 与 `mmdm.control` 都没动（批末统一升号）。
- **`test_62` 那份共用的上传账读数（`CELLS`）多了两格**：新格是产品面多出来的，读的人也得多认识两格；这一处是判据的读者，不是兼容分支。
- **`tests/fixture_bytes.py` 多了两个常量**：`PMX_BONE_FLAG_VISIBLE = 0x0008`、`PMX_BONE_FLAG_OPERABLE = 0x0010`（判据按资产自己的 flags 算那三条规则，不靠产品自报）。
- **改到的既有判据两处**：`test_116` 那一条的前提（只有拾取看得见的骨才进比较），`test_62` 的 `CELLS` 正则（多认识两格）。两处都不是兼容分支：前者是那一句「画面从哪一份姿态画的」本来就没有第二边可读，后者是读数长了两格。
- 源文件行数：`viewport_scene.cpp` 908 行、`selection.cpp` 约 450 行，都在 1500 以内。
- **合并后按设计变红的一条既有判据：`tests/test_200` 的 D 臂**（票 01 的模块，不是这一票的文件）。它先用 `select:2` 再走指针拖拽，而「棒」这号骨按本规则是物理骨骼、现在拾取不到——同一串像素落到了 3 号骨（先端）上，于是那条臂在两根不同的骨上比数（`-3.0184114` 对 `-3.01442862`，红）。就地改形：指针那一臂按在先端自己投出来的那个像素上，并从它自己的读数里读回实际拾到的那根骨，模态那一臂从同一根骨、同一串像素起手。判的仍然是「两条路交给写回的是同一份数」，读数 `D: bone #3 先端 -> grab -3.01442742 / drag -3.01442742`。不算弱化：改之前它比的是两根不同骨上的数（那条绿本来就没有意义），改之后两份数必须逐位相等——任何一条路少换算或多换算一次都红。

