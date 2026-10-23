# 08: 第四刀·场景、资产与编辑

**What to build:** 场景实例、选择、撤销、关键帧、动作编辑、IK 链与手柄、实例变换、工程文件这一域。重复的形状是"同一个编辑动作在三种入口上各演一次"。收拢到一条最锋利的（判编辑数据真的变了那种），"一处事实一处来源"在这里最省。

**Blocked by:** 03, 04, 05, 06.

**Status:** done

- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
- [x] 同一件坏事只留一条：留带反证、判读数而非措辞的那条；正控与它的反证一起留一起走
- [x] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
- [x] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档（或这一域的窄跑）绿，贴一次读数路径

## Comments

落账：分支 `pr/prune-d1`，提交 `<sha08>`（本票）与 `<sha07b>`（票 07 补判 `test_65_physics_in_the_window`，按复核意见它归 07）。这一刀在本域：**17 个模块 251 条 → 224 条（−27）**，没有整份删掉的模块。

### 一、每个模块拦哪 N 件真实会出错的事

- `test_16_selection` **5 / 28**：dump 契约（schema、写回算子名、候选数）/ 射线与独立反投影一致 / 每个候选与决策与独立重算一致 / 边界判据承重（关掉它赢家就变）/ 只有可拾取骨是候选；四条注入红臂（忽略边界、最近骨、翻转轴、忽略约束）与写回缝的旁路红臂都在。
- `test_17_undo` **8 / 19**：删键撤销回到源字节与载入摘要 / 末帧键撤销让范围长回来 / 插入撤销把建出来的轨也丢掉（+ 已有轨的控制臂 + 只删键留下空轨的反证）/ 替换撤销整条记录 / 恢复也走算子（旁路注入红）/ ADR-0009 撤销后世界重建 / 一次手势一次事务（含 no-op 不入栈、undo/redo 只动游标）/ 编码步不动栈 / 载入是新会话空栈 / 载体不可复现时点名适用范围 / 相机轨进摘要。
- `test_18_keyframing_loop` **6 / 15**：抓取命中报出它抓的那只手柄 / 上传字节变了且等于新求值 / 每个候选与独立重算一致 / near-parallel 轴不归一 / 旋转模式的环在轴外命中 / setkey 可见而 delkey 逐位还原 / keypose 不改变画面 / 窗口模式的旗标形态三条拒绝。
- `test_19_ik_grab_key_space` **3 / 4**：keypose 把骨自己的键交给缝（≤2 ulp）/ 控制骨不动 / 拖拽种子是骨自己的键。
- `test_23_vmd_key_order` **4 / 4**：样本清单是票面的十二个 / 真 MMD 产物（v9.32 的相机动作）逐字节往返 / 相机键序保住 / 手工最坏样本有判别力。
- `test_37_refuse_ik_solved_keys` **5 / 12**：独立解析器落在 EOF（+ 自检有牙）/ fixture 的 IK 轨 0/15/30 / on 帧的链上旋转被拒（off 帧放行、平移被放行并说明理由、删除被拒）/ 非链骨放行 / append 子被拒（+ 平移放行）/ 载体前提。
- `test_38_append_translation_key_space` **4 / 4**：keypose 交出去的是骨自己的动画平移（与解算空间差 ≥1e-3）/ 没有自己键的子骨得 0 / 控制骨不动 / 拖拽种子同一条。
- `test_c3_append_translate` **6 / 9**：fixture 字节是 pin 的那一份 / PMX 隔离出平移付与位（负控骨两种读法都不带）/ 动作只驱动付与父 / 子骨世界 x = 父平移 × 比例（+ 比例有判别力的负控）/ 与真实 MMD v9.32 真值四骨逐点一致 / 烘焙产物按逆变换写出且回放落到 MMD 真值。
- `test_05_instance_transform` **6 / 10**：非均匀缩放被拒并点名数值（无缩放的同一调用成功）/ 刚体初位经过每个实例的变换 / 旋转先于平移 / 改一个实例另一个逐字节不变 / 蒙皮顶点与矩阵都经过变换 / rest 数据经过变换之后仍是文件里的值。
- `test_20_project_file` **8 / 19**：save→load→save 逐字节（含相对引用）/ 载入后求值逐位相同 / 被编辑的动作真的在文件里 / 源字节能从工程里回来 / 原始记录（99 条非规范块 + 2 条坏名字）逐位保住 / 保存不是可撤销动作 / 缺动作源被点名 / 没有结论总是被点名 / 重力随工程往返 / 记录比真值大不赢、比真值小不夹 / 新版本被拒并点名两端版本 / 缺字段点名 / 冲突旗标 rc2 / 未知成员逐字保住 / 图块逐字节往返、给别的模型建的图被拒、自相矛盾的块被拒 / 交付不依赖工程文件。
- `test_60_file_actions` **8 / 22**：PMX 入口开新会话 / 每个入口只要一个文件且过滤器分明 / 喂错种类被点名拒 / 没有模型时的 VMD 入口被拒 / 非 PMX 被拒且不动会话 / 菜单项与探针走同一个 wrapper / 打开工程与 CLI 逐字段一致 / 工程会话上传与模型+动作会话同一批字节 / 工程上还能再导入 VMD / 真实 miku 工程往返 / 空答案队列是点名拒绝 / 无窗口时三件事各自点名拒 / 队列同时驱动内建脚本与算子 / 拒绝写进状态栏与 stderr / 成功后状态栏是会话状态 / 文件不存在时 wrapper 拒 / 没有会话时保存拒 / 打开目录拒 / 不是 JSON 的工程拒 / 存进不存在的目录拒且不留半文件。
- `test_61_outliner_and_properties` **10 / 33**：拖拽真的编辑了会话 / gizmo 会话与窗口结论是同一个会话 / 大纲一行模型 + 每根骨 / 点行选骨（模型行清选择、视口拾取同步、不存在的行被拒、未命中清选择、206 骨真实角色）/ 面板显示当前帧的选中骨 / 面板跟帧跟骨 / 改一个数走缝且栈长一格 / 撤销与重做把数与字节带回 / 旋转分量只覆盖旋转 / 空栈撤销被拒 / 没有选中骨时被拒 / 未知分量被拒 / 只一侧知道的名字让判据红 / 帧越界被拒且什么都不动 / 旁路注入变成点名拒绝 / 声明-拒绝-面板三份名单是同一组 / keypose 菜单写可见姿态且不改画面 / keypose 的三种拒绝 / 面板控件 id。
- `test_123_session_state_shape` **4 / 8**：每个答案恰好是声明的那几格 / 没被点名的读数答不出那一格 / 普通答案是 25 格且三族按名单加进来 / 判据可红（删/加/换/加一族四条红臂）。
- `test_104_edit_digest_once` **2 / 6**：一次编辑只摘一次（0 次 delta 编码阶段，≥1 次重放阶段，栈长一格）/ 两条见证判据（写而值没变、值变而没记录、没有摘要）会红。
- `test_109_the_cost_stops_growing` **2 / 3**：读数来自真实 fixture 的真实跑（每轨键数×规模、跨度、尺度全覆盖）/ 旧形状（整份摘要）在阶段判据上必红。
- `test_135_the_windowless_host_edits` **3 / 7**：没有界面层的宿主说"没有这个算子" / 有界面层但没有窗口时说"缺窗口" / 两句话必须不是同一句 / 拒绝不动会话 / python 出口同一句话 / 只要会话的行在两个宿主上都跑 / 另一带的句子让两条判据红。
- `test_162_the_material_segments_of_an_instance` **3 / 4**：段一材料一段且覆盖每个下标 / 每段带资产写的那些事实 / 读数点名新 schema 与八列流 / 段计数少一就红并点名材料。

### 二、分模块（用例数：原来 → 现在）

test_16_selection 32→28、test_17_undo 20→19、test_18_keyframing_loop 20→15、test_19_ik_grab_key_space 6→4、test_23_vmd_key_order 7→4、test_37_refuse_ik_solved_keys 15→12、test_38_append_translation 4→4、test_c3_append_translate 12→9、test_05_instance_transform 18→10、test_20_project_file 21→19、test_60_file_actions 27→22、test_61_outliner_and_properties 39→33、test_123_session_state_shape 10→8、test_104 6→6、test_109 3→3、test_135 7→7、test_162 4→4。**合计 251 → 224（−27）**。

### 三、读数

- 快档窄跑（本域 15 模块）：`build/test-results/` 里 `cases=152 passed=152`（见提交时贴的那一份）。
- 全量档窄跑（三个全量档模块）：`20261023T143833Z-pattern-j3.txt` — `cases=82 passed=82`，`head=7c673cee dirty=yes stale=no`。
- 快档整档与自检档的 `dirty=no` 读数在第二轮末尾一起贴（见「最终读数」一节）。

### 四、注入表

| # | 事实 | 注入（副本 → 位置） | 红的原始输出要点 | 覆盖到 |
|---|---|---|---|---|
| 1 | keypose 交出的是键空间的数 | `src/session/gizmo_session_ops.cpp`：`key_space.translate = key_space_translation(pose)` → `Vec3{}` | 判"写回作者自己的数必须是 no-op"：`True is not false`；判"交出去的是骨自己的动画平移"：`handed out = [0,0,0] expected [0.5,0,0]`；姿态摘要变了 | test_18 ×3、test_38 ×2 |
| 2 | 撤销是真的撤销 | `src/session/timeline_edit.cpp`：`undo()` → `redo_or_undo(false)` | `[FAIL] undo stack: there is nothing to redo (depth=1, cursor=1)` | test_17 ×9、test_61 ×6 |
| 3 | 未知成员逐字保住 | `src/session/timeline_edit.cpp`：`count_unknown_members` → 0 | 判"保住的未知成员数"：`0 != 1`（`preserved_unknown_members: 0`） | test_20 ×1 |
| 4 | 实例变换（蒙皮顶点与矩阵经过变换） | `src/eval/skeleton_evaluator.cpp`：`mat4_from_instance_transform` 的旋转块换成单位阵 | `1.0 not less than or equal to 1e-05`（世界矩阵与变换后的顶点不等） | test_05_instance_transform ×1 |

两条"打算红却绿了"的注入也记下来（它们说明那两处不是事实的来源，但我没有据此删判据）：把 `src/session/viewport_scene.cpp` 里实例矩阵的旋转块换成单位阵**全绿**；把 `src/core/instance_transform.cpp` 的合成次序改成"先平移后旋转"**全绿** —— 这两处都不在 `test_05_instance_transform` 读的那条路径上（它读 CLI/探针那条，见注入 4）。

### 五、判不准

1. `test_65_physics_in_the_window` 归 07（复核意见），本票不动它，已在票 07 的补判里落账。
2. `test_122_operator_answer_carries_data` 交票 12，本票不动。
