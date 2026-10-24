# 02: 结构视图与行模型

**What to build:** 左侧出现一块结构视图（此时与旧大纲并存）：行按 PMX 的表示枠顺序与其内部的骨顺序排列，特殊枠照原样保留；不在任何表示枠里的骨收进"未分组"；另有表情（按四个类别分组，今天内容为空）、相机一行、每根带 IK 的骨一行。点一行就选中对应的骨或模型。行模型是会话侧的一条只读派生读数：每一行有稳定身份（模型 / 骨 / 形态 / 相机 / IK 骨 / 组）、显示名、层级，以及这一行在哪些帧有键。探针按身份点行，不按位置。结构视图只选不删。

**Blocked by:** 01 词汇表与决定

**Status:** done（实现 commit `c5d07ef2`）

- [x] 结构视图的行序与 PMX 表示枠及其中骨序逐项一致，未分组的骨不丢
- [x] 行模型是一条无窗口可读的读数：每行身份 + 有键的帧；同一份动作读两次逐字节相同
- [x] 点行选中骨或模型，会话状态里看得到；点组行只展开/折叠，不改选中
- [x] 探针按身份点行；折叠或展开后，同一身份仍指同一行
- [x] 在结构视图里按删除键不删任何键
- [x] 形态行今天存在但为空，读数里说得出"这一层没有求值支持"

## Comments

行序定死（票 04 读同一份）：

1. 模型一行 `model:0`；
2. PMX 表示枠按文件顺序，每个枠一行 `group:<枠序号>`（枠的 special 位照原样带在行上），枠里的骨按文件里的骨序排在组行之后 —— 是文件顺序，不是骨序号顺序；同一根骨在后面再出现只保留第一处，重复项在读数里单独计数；
3. `group:ungrouped`：不在任何表示枠里的骨，按骨序号；
4. 形态四类 `group:morph.system` / `group:morph.eyebrow` / `group:morph.eye` / `group:morph.mouth`，每类内按形态序号（模型里有 other 类时才多一行 `group:morph.other`）；
5. 相机一行 `camera:0`；
6. 每根带 IK 的骨一行 `ik:<骨序号>`，按骨序号。

每一行有键的帧：骨行取该骨名的骨键、形态行取该形态名的形态键、IK 行取该骨名的 IK 键、相机行取场景相机轨的帧；组行是它子行帧的并集，模型行是全部行的并集。身份是一串文本（`model:0` / `bone:<骨序号>` / `morph:<形态序号>` / `ik:<骨序号>` / `camera:0` / `group:<枠序号>` / `group:ungrouped` / `group:morph.<类别>`），拼法只有一处，窗口、探针与票 04 都读它。

- 第 1、2、6 条：`tests/test_190_the_row_model_reads_the_disk.py`，跑在没有窗口的宿主上（`mmdm --session start` 的控制端口）。行序、父行、层级与有键帧的期望值由 `tests/fixture_bytes.py` 独立解析 `assets/fixtures/structure-groups.pmx` / `.vmd` 的字节得出；同一份动作读两次，答案的数据那一半逐字节相同；三次读之前与之后 `account_lines` 不变；形态那一层 `morph_evaluation_supported=false`，`morph_note` 与每个形态行的 `empty_reason` 都说得出这一层没有求值支持。同一支还判了无窗口路径上的按身份选中（`select_row(row="bone:2")` 之后会话 `selected_bone=2`）。
- 第 3、4、5 条：`tests/test_191_the_structure_view_selects_only.py`，一次真窗口。结构视图的行身份与行模型逐项相同；点 `bone:2` 之后会话 `selected_bone=2`；点 `group:1` 只让折叠集合变成 `["group:1"]`、可见行变少、会话选中不变；在折起来的组里点 `bone:1` 仍落到骨 1，行身份列表与折叠前逐项相同；`structure_key(key=delete)` 之后行模型的键帧与 `undo_depth` 都没变（一个键都没删）。
- 夹具是新造的一份最小样机（4 个表示枠、其中两个 special；1 根骨不在任何枠里；四类形态各一；一根 IK 骨；骨键 / 形态键 / IK 键都在），字节由 `mmdm generate_fixtures` 产出，`manifest.json` 与 `README.md` 同步提交。相机行有键那一半用既有的 `camera-only.vmd` 判（模型动作里不能带相机轨，MMD 的规矩）。

偏离与说明：

- 组行的折叠是窗口私有的状态，没有会话算子；窗口输入算子 `structure_row` 在折叠那一步落的是前台记录一行，会话账里不落行。会话侧 `select_row(group:…)` 是点名拒绝。
- 相机行与形态行点下去是点名拒绝（选中格里只有骨与模型），不是静默无效。
- 在折起来的组里按身份点一行会把它所在的组展开（点一行 = 让我看见这一行）；判据判的是"行身份列表不变、选中落到同一身份"，不是折叠保持。
- 动了别人的两条判据：`tests/test_59_window_wiring.py` 的 `key widgets=15/15` 改成 N/N（合法的增删控件不该把这一条判红，读数仍自报"找到几个 / 一共几个"）；`tests/test_32_invoke_identity.cpp` 的"哪些算子回答上下文够不够"那张手抄表加了 `row_model`（它与 `content_digest` / `render_frame` 一样是表外的会话算子）。
- 动了 `src/session/app_session.h`：只在该类末尾追加了一条私有声明 `select_row`（另一路 agent 正在改同一份类声明，追加在末尾是为了让它只形成一个连续的 hunk）；`app_session.cpp` 的 `app_actions()` 表没动，`select_row` 的实现放在新文件 `src/session/app_session_rows.cpp` 里 —— 会话动作必须是库私有的成员，这是 `test_148` 的判据逼出来的形状。
- 测试模块号因与票 08 撞车挪到 190/191（`test_189` 是 08 那条骨骼叠加层）；`tests/window_ledger.py` 里那三笔登记跟着改名，模块内的临时目录标签也一起换。
- 已经 rebase 到 `73977f53`：两边都是追加行/追加格，冲突全在追加的位置上，口径是"都留、不重排别人的行"；08 的 `bones` 第四条显示开关与 `bone_overlay_rebuilds` / `vertices` / `budget` 三格完整保留。
- 注释只写了六处，每一处都是"代码看不出为什么必须这样"：①行身份那串文本的拼法只有一处（`row_model.h`）—— 它是对外的寻址格式，拼错一次就是两处各自漂移；②一条读数有哪几格（`structure_view.h`）—— 那几个数各自的含义不是从名字看得出的；③删除键被接住而不删（`StructureTree::keyPressEvent`）—— 读代码只看到"吞掉一个键"，看不出这是判据；④刷新不替人展开折起来的组（`sync_selection`）—— 否则状态会在一次读数里丢掉；⑤身份与顺序都没变时只改文字、不重搭树（`refresh`）—— 重搭会把信号里还在用的那一项删掉（这里真的崩过一次）；⑥这一格收的是身份而不是可见位置（`session_rows.cpp`）—— "第几行"与"哪一行"的差别正是这张票的正题。
