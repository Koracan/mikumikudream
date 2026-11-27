# 05: 收口：一次走世界，两个读者；模型不再有静态半边

**What to build:** 在收口提交上整档跑一遍并与基线读数对照，逐条核 spec 的 Out of Scope 在仓库里的现状，把这一批发现、决定不修的东西写下来。

**Blocked by:** 01, 02, 03, 04

**Status:** resolved

- [x] 收口提交上 full 与 self-test 各跑一次，全绿
- [x] 与基线读数逐条对照，变化只有这一批该动的
- [x] spec 的 Out of Scope 逐条核过现状
- [x] 本批发现而决定不修的缺陷与重复写在这里

## Comments

- 5a39d928 sealed: 两件事一起落地了——走世界收成一段代码，导出预览与烘焙共用；模型级的静态半边整个删掉，模型站在哪只是它根骨这一帧的姿态。四处接缝：docs/adr/0052 与 0053（外加 0029 的一条补记），src/eval/world_walk.h 的一个入口，mmdm.api/37 少一个算子，烘焙的请求从一份模型变成一份切片。

### 读数对照（基线 fbd19365 到收口 5a39d928；此后只有 .scratch 里的收口文件）

| 档 | 基线 | 收口 | 差 |
| --- | --- | --- | --- |
| fast -j14 | 578 passed, 0 failed | 593 passed, 0 failed | +15 |
| full -j14 | 647 passed, 0 failed | 662 passed, 0 failed | +15 |
| self-test -j14 | 413 passed, 0 failed | 413 passed, 0 failed | 判据集逐条相同（只有 -j 与 PERF 行不同） |

判据集的变化只有这些：

- 整条删掉：test_118_the_transform_is_a_model_write（主语是被删掉的那个算子）。
- 去掉一条臂：test_126_the_pmm_placement_is_the_centre_bone 4 到 3、test_49_a_saved_project_opens_on_its_own_identity、test_101_the_graph_leaves_the_edit_data（判据数不变，去掉的都是"那一格存在"的臂）。
- 新增：test_151_the_bake_links_the_shared_walk（3）、test_152_placing_a_model_is_its_root_bone（5）、test_153_a_project_remembers_where_the_model_stands（4）、test_154_one_rule_for_the_worlds_key_across_bones（5）、test_155_two_root_bones_take_one_gesture（4）、test_156_the_bake_collides_against_the_whole_scene（7）。每一条都带一个只有改坏读数才会红的臂。

### 算子表与工程文件

- mmdm.api/36 到 mmdm.api/37，74 个算子到 73 个，两边差集只有 set_model_transform（用两份可执行文件的 --api-json 比的）。
- 工程文件格式号 f00effb8 到 d1e56959：形状的摘要自己变的。带旧那一格的工程在加载时被这个号拒掉，拒绝的语义与文案一个字没改；没有为它加拒绝分支，也没有迁移路径（文件里多出来的成员一律静默忽略）。

### 字节一致（各自在同一份可执行文件之内）

| 臂 | 结果 |
| --- | --- |
| 导出预览：单模型夹具正反 scrub（含快照回退） | 改前改后逐位相同（骨矩阵与世界账） |
| 导出预览：两模型 collision-pair 同帧读取 | 改前改后逐位相同 |
| 烘焙：单模型 30 份夹具乘物理开与关 | 改前改后逐位相同（产物 sha256） |
| 烘焙：单模型产物的 manifest | 唯一差别是新增的 world 段 |
| 烘焙：两模型场景 | 产物变了（这正是修复），并与导出预览同帧一致 |
| 文档身份 | edit_version 变了：模型值少一片叶子，身份按内容必变 |

### Out of Scope 逐条现状

- 骨级外部亲：未实现，本批没碰。PMX 的外部亲位今天仍只读并报 pmx.external_parent，求值报 eval.append_external_parent_skipped。
- 配件与对象层：SceneObject 与工程里那份对象列表都在、仍为空；删掉模型级矩阵没有波及它，位置、旋转与放大率仍是配件的正当主语。
- 实时预览的推进规则：一格没动（place_anchors 加 continue_substeps、不设快照）；"世界吸收逐帧变换"没有做。
- 快照环的策略与间隔、重建规则、帧条目的键：代码未改（world.h、world_key.h、view.h、frame_cells.h 在 fbd19365 到 HEAD 的 diff 里为空）。
- 渲染层、GPU、蒙皮：src/gpu_render 与 src/cpu_render 一行未动；装配里每个实例仍带一个矩阵，对模型恒为单位，留给配件。
- 物理语义本身：profiles/ 未动；物理那几个文件只掉了那一格的搬运与取逆，休眠、求解器参数、Bullet 版本未变。

### 本批发现、决定不修的

1. 烘焙在真实模型上不可复现：miku.pmx 以起始帧 10 烘焙，同一份可执行文件、同一份输入，一个进程里跑四次给出四种产物（只差右ひじ補助与左ひじ補助两根骨，整根不同）。起始帧 0 与全部 30 份夹具稳定。改前就有。
2. 一个进程里打开的第一份文档与之后打开的同一份，同帧姿态不同（物理关掉也一样，差在リンク系约 0.7 单位）。判据因此不能跨文档比同一帧的字节；本批每一条判据都各起一个进程、各用一份文档。改前就有。
3. manifest 里 physics 与 physics_inputs 说同一件事（profile 名与摘要、子步、重力、起始帧），两处取值一致、没有读者。记进 .scratch/one-source-leftovers/。
4. src/session/edit_data_write.h 里仍有一条 CJK 注释；注释不在卫生检查的射程内。改前就有。
5. 烘焙的时间与内存从此随整份场景的骨与刚体走。collision-pair 这一对上 31 帧约 0.31 秒；这一批不优化它。

### 留下的接缝

- 共享入口 walk_the_world（src/eval/world_walk.h）：世界表、物理 profile、子步、起点帧、终点帧、每帧的读者；返回走过的帧数、子步数、模型数与刚体数。它不接编辑数据、不碰会话、不认识快照环与帧条目。
- 烘焙一次仍只写一份模型；写窗口、起始帧、预滚的定义、dense 与 sparse 的判定都不变。
- 产物自己说清它的世界：manifest 的 world 段与答案的两格。
