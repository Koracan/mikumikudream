# 03: 选择是一组，主选中是最后点的那一根

**What to build:** 选择从"一格单值"变成"一组"，并且三个入口都能凑出一组：结构视图 Ctrl / Shift 多选、视口 Ctrl + 左键加选、行点击那条算子多一格模式（替换 / 加选 / 移除）。主选中（最后选中的那一根）仍然决定手柄画在哪、属性面板显示谁；会话状态保留原来那格单值读数（它现在是主选中），另加一格身份数组。多选本身还不是"写的目标"——那是下一张票的事——但选择从这一刻起可以被凑成一组，且凑的过程不再清空候选姿态。更新词汇表里结构视图那一条。

**Blocked by:** 02

**Status:** resolved

- [x] 结构视图 Ctrl 点加选、Shift 点连选；视口 Ctrl + 左键加选；三种入口凑出的集合在读数里一致
- [x] 行点击算子的三种模式各给正确的集合（替换清空再加、加选并进去、移除拿掉那一根）
- [x] 主选中始终是最后点的那一根：手柄画在它身上、属性面板显示它
- [x] 旧的单值读数仍是主选中；新增的身份数组是整组；两者在读数里同时可见
- [x] 点空白处取消选择（集合清空、主选中变空），候选姿态不受影响
- [x] 结构视图点组行仍然只折叠、不改变选择
- [x] 换模型 / 换会话之后选择回默认
- [x] 词汇表的结构视图那一条跟着改，索引摘要加一句

## Comments

选择那一格从单值变成一组：`GizmoSelection` 按点击顺序排，最后一个是主选中。行点击算子 `select_row` 多一格
`--mode replace|add|remove`（默认 replace），窗口那条 `structure_row` 同样多一格并把它交给结构视图的点击；
视口 `gizmo_mouse` 多一格 `--ctrl`（Ctrl + 左键加选）。会话状态：`selected_bone` / `selected_bone_name` 仍是
主选中，新增 `selected_bones`（身份数组，按点击顺序，最后一个就是主选中），两格都进机读答案。结构视图读数另加
`selected_identities`（整组的行身份，主线在最后）。点空白清空整组；Ctrl 那一次按空不动整组（凑到一半按丢了不该
把整组丢掉）；切换选择不清空候选姿态（候选那条路一个字节没动）。

结构视图的 Ctrl / Shift 由控件自己解：当前行变了就按 `QGuiApplication::keyboardModifiers()` 分成加选 / 连选；
Shift 那一段是"从上一个当前行到点中的那一行之间、每一根骨逐行 add"，被点的那一行最后交出去，于是主选中还是它。
无头那一路没有把鼠标交给结构视图的缝（与结构视图表头那一条同一个形状），判据判的是同一条路：`add` 逐行给下去
之后集合与读数。手柄画在哪个像素也不判（那是一张画的事）；判的是"G 那条手势落在哪根骨上"——它与手柄读的是同一格
主选中。

判据 `tests/test_202_the_selection_is_a_set.py`（新模块，起一个窗口，`window_ledger.py` 里 1 次预算）：
八条用例，一次窗口走完整串。成对：`test_H` 把同一套判据喂给坏读数（加选变成替换、同一根骨进两次、主选中是第一根、
旧单值格掉队、点空白后集合还站着、组行把主选中挪走），每一条都必须红。

先红后绿（产品级的坏法：改产品的一处行为、重建、跑，再还原、重建、跑）：

1. 注入"加选就是替换"（`GizmoSelection::apply` 的 Add 分支改成 `bones.assign(1, bone)`）：
   `[RESULT] passed 3, failed 5`；红里点名 `the identity array is ['先端'] and the click order was ['支点', '先端']`、
   `the row clicks path assembled ['先端'] instead of ['支点', '先端']`、`Ctrl + a press on empty pixels dropped the set`、
   `clicking the group row changed the session's set: ['先端']`。
2. 注入"主选中是第一根"（`GizmoSelection::main()` 读 `bones.front()`）：`[RESULT] passed 2, failed 6`；红里点名
   `selected_bone is 1 and the last one clicked is 3`、`the properties panel shows a bone that is not the main selection:
   {'bone': 1, 'name': '支点'}`、`the row clicks path left 1 as the main selection`、`the G gesture ... (candidate held on the
   wrong bone)`。
3. 还原之后：`mise run test --pattern "test_202*" --no-build -j 14` -> `passed 8, failed 0`；同一份读数在注入前也跑过
   一次（8/8），所以两次红都不是"判据恰好绿"。

窄跑：`mise run test --pattern "test_16*|test_59*|test_61*|test_64*|test_184*|test_185*|test_190*|test_191*|test_201*|test_202*|test_210*|test_211*|test_153*" --no-build -j 14`
-> `passed 192, failed 0, errored 0, skipped 0, unknown 0`（`mise run build` 绿，`mmdm.exe` 已重建）。

按设计变红、就地改新期望的既有判据：`tests/test_184_the_window_takes_input_and_acts.py` 的 `THE_EIGHT` 那张参数表
多了两格 —— `structure_row.mode`（text，replace/add/remove，非必需）与 `gizmo_mouse.ctrl`（switch，非必需）。改的是
那张表的期望，不是判据的形状：它仍逐格对"这一条算子声明的参数"。

词汇表 `docs/glossary/interface.md` 的结构视图那一条跟着改；决定记录给 ADR-0051 加了一段修订（选中的骨是一组，
主选中仍是那格单值），索引摘要那一行加了一句。ADR-0046 / 0052 / 0054 / 0055 / 0060 一个字节没动。
