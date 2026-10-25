# 04: 点哪个标记就选哪根骨

**What to build:** 视口里点骨选错了。今天 `pick_bone` 给每根骨算两份命中：射线与"骨关节到子骨的胶囊"（半径是参数）、射线与"这根骨影响的那些蒙皮顶点的包围盒"（`t_bounds`），谁在射线上更近就取谁。一个纵向的骨（大腿那种）影响的顶点包围盒有整条腿那么大，于是点在腿边空白处也会命中它——实测：点在离任何标记都三十多像素的地方，选中了大腿那根骨。

要改成"**画出来的就是点得到的**"：拾取只判**已经画出来的那些标记**——票 11 那套朝相机的圆（不可平移的骨）与方框（能平移的骨）、IK 目标那个叉，判的是"光标落在哪个标记的图形内"，重叠时取离相机近的那个。影响范围的包围盒不再参与拾取（它今天只让"点空白也有东西被选中"）。点不到任何标记就是没选中（`hit=false`）。

**Status:** resolved

- [x] 点在某个标记的图形内 ⇒ 选中那个标记对应的骨；读数点名是哪一根、命中在哪个像素半径内
- [x] 点在离最近标记超过它的半径的空白处 ⇒ 这次按下没选中任何骨（`hit=false`，拾到的骨是 none），并且按票 03 已经定下的那条规则把整组清空、主选中变空（`test_201` / `test_202` 钉着的那一条）；从空集合出发的空白按之后仍然是空的；要守住的坏法是旧那条包围盒路径**错选**的那一根（红的时候点名它）
- [x] 一个标记遮住另一个（同一像素上两个标记）⇒ 取离相机近的那个
- [x] 不可见 / 不可操作 / 物理骨骼的标记不画也不可拾（票 10 那条规则照旧：被滤掉的骨在视口里点不中）
- [x] `MMDM_PICK_IGNORE_BOUNDS` / `MMDM_PICK_NEAREST_BONE` 两条注入仍然各自"能被抓到并点名"（形状可以随新的判法改，但不能退化成没有反证）
- [x] 面板读数仍报得出候选骨数、命中来源与 t（判据要用它判"点空"与"点中"）
- [x] 用户报的那个现象有判据守着：一条"光标离开所有标记 ⇒ 选中不动 / 不选中"的用例，红的时候能点名是哪一根被错选了

## Comments

- 标记位置与大小的唯一来源：`src/cpu_render/bone_marker.h` 的 `bone_marker_point` / `bone_marker_outline` / `bone_marker_radius` / `bone_marker_vertex_count`。画那一份（`src/cpu_render/bone_overlay.cpp` 的圆圈、方框与 IK 叉）与拾取那一份（`src/session/selection.cpp` 把同一条轮廓投影到屏幕后做点在多边形内）读的都是这一处；`kBoneJointRadius` / `kBoneSelectedRadius` 仍然只在显示声明里，`bone_marker_radius()` 是它们唯一的读者。顺序：先看光标有没有落在别的骨"自己那一圈"里（选中那一根画得更大的圈不抢别人圈里的像素），再按相机空间深度取近的；深度相同（两根骨叠在同一条视线上，例如振子的支点与先端）时取光标离圆心更近的那一根。后面这半条是必要的补充：没有它，选中一根之后它变大的圈会把旁边那根完全盖住，`test_202` 的 Ctrl+加选就点不中。
- 唯一的投影：`project_world_to_pixel` 从 `session/gizmo` 搬到 `eval/camera`（`session/gizmo.h` 里那一份删掉），拾取与手柄读同一个映射；拾取的"像素射线"仍是它自己那一份逆映射（`viewport_pixel_ray`）。
- 退场：`ray_capsule_hit` / `ray_aabb_hit` / `closest_ray_segment` / `t_bounds` / `t_bone` / `influence` 与 `kBonePickRadius` 全部删除；`--radius`（骨胶囊半径）随它退场（`gizmo_dump` / `gizmo_probe` / `gizmo_window` 的参数表、根 JSON 的 `radius` 格、日志那句），标记大小不再由命令行另立一套。gizmo dump 的 schema 从 `mmdm_gui.gizmo.dump/1` 升到 `/2`（`source` 词表与 candidates 的格子变了），pick dump 同步 `/2`。
- 注入：`MMDM_PICK_IGNORE_BOUNDS` 退场；新的 `MMDM_PICK_IGNORE_MARKER` 把标记的形状丢掉、只留圆心那一个像素（`640,300` 在圆里、不在圆心：正确判命中，注入判没命中），`MMDM_PICK_NEAREST_BONE` 原义保留（恒返回离光标最近的标记；`100,100` 上一个标记都没有：正确判没命中，注入判命中）。两条都仍由同一句 `[FAIL] pick: the injection made the verdict deviate ...` 点名；`tests/test_16_selection.py` 里两条各一条用例。
- 先红（旧产品：把 `src` 的改动 stash 掉后重建）：`mise run test --no-build -j 14 --pattern test_221_the_pick_hits_the_marker_that_is_drawn` -> `failed 2, errored 1`（`build/test-results/20261025T120218Z-pattern-j14.txt`），要点：
  `AssertionError: True is not false : a pixel 31.6 px outside every drawn marker selected bone #19 '頭' (nearest marker is '右髪１' 44.6 px away with a reach of 13.0 px) - the pick still reads something that is not a marker`
- 再绿（恢复 `src`、重建后同一命令）：`passed 3, failed 0`（`20261025T120508Z-pattern-j14.txt`），读数：
  - `[t221-inside] pixel (640, 269) -> bone #12 '上半身2' via marker, distance 0.35 of reach 13.41 px`
  - `[t221-off] pixel (600, 150): nearest marker '右髪１' is 44.6 px away (reach 13.0); verdict picked=False bone=-1`
  - `[t221-overlap] pixel (640, 400): 'near' is nearer (depth 44.70 vs 45.30) -> bone #0 'near'`
- 新模块 `tests/test_221_the_pick_hits_the_marker_that_is_drawn.py` 不起窗口（只用 `mmdm.exe` 的 `render_frame` / `dump_bones` / `gizmo_dump`），因此没有 `WINDOW-MODULE`，也不占 `tests/window_ledger.py` 的预算。期望值来自：`render_frame --bones on` 那张 PNG 里关节那一族的像素（画出标记的那一份）、`dump_bones` 的关节世界位置、以及产品自报的相机矩阵；测试自己算投影。两臂都带产品级反证（把答案里的骨名换成另一根画出来的骨，判据必须红）。
- 按设计改红的既有判据（就地改新期望，理由相同：它们手写了一个"按下像素"，旧产品靠包围盒/胶囊在那个像素上碰巧拾到东西）：
  - `tests/test_16_selection.py`：`DRAGS` / `DRAGS_AFTER_A_TRANSLATE` 的按下像素改到上半身标记的圆心 `(640,300)`；第二串拖拽的按下像素从产品 `select + hit:translate:0,0` 报出来的 `pivot_screen` 读回（写死 `(740,161)` 在标记拾取之后不再落在任何标记上）。`test_ignore_bounds_...` 换成 `test_ignore_marker_...`，并新增 `test_nearest_bone_...`；schema 常量升 `/2`。
  - `tests/test_18_keyframing_loop.py`：原来 `pick:600,150` 断言拾到 `頭`，而那个像素离 `頭` 的标记 41 px（正是这张票的坏法）；现在从 `dump_bones` 取 `頭` 的骨号，用 `select:<号>` + `hit:translate:0,0` 走结构视图那条路（视口里 `頭` 与舌头几根同像素，按重叠规则会拾到更近的 `舌３`；这一条判的是键空间数，不是拾取）。
  - `tests/test_113...`：视口脚本的像素改为 `select:2` + `hit:translate:0,0` 报出来的 `センター` 枢轴，脚本长度固定为 4。
  - `tests/test_33_write_back.py`：拖拽的按下像素改为产品报出来的 `センター` 枢轴。
  - `tests/test_17_undo.py`：探针的 `pick:600,150` + `hit:translate:640,150` 改为 `pick:640,300` + `hit:translate:640,300`（上半身标记的圆心）。
  - `tests/test_200...`：`棒`（2 号）是物理骨骼，视口不画也不可拾；拖拽那一组改到它可拾的子骨 `先端`（3 号）自己的枢轴像素上（`CHILD_BONE = 3`，与 `POINTER_BONE` 同一根）——原来这些臂按在 `棒` 的像素上，旧产品靠胶囊/包围盒拾到了它，新规则下那个像素不属于任何画出来的标记。
  - `tests/test_34_session_camera.py` / `test_17` / `test_33` 的 schema 常量升 `/2`；所有含旧注入名的 `INJECTIONS` 元组换成 `MMDM_PICK_IGNORE_MARKER`。
  - 没改但复核过的：`test_64`（物理骨的像素点不中）、`test_201` / `test_202`（空白按一下清空整组）、`test_189` / `test_220`（画出来的圆圈/方框与选中那一根的更大）、`test_196` / `test_40` / `test_66` / `test_28` / `test_203` 等。
- 窄跑（`mise run build` 之后 `mise run test --no-build -j 14 --pattern ...`，每条都绿）：test_16 12/12、test_221 3/3、test_202 8/8、test_200 8/8、test_201 8/8、test_203 9/9、test_18 9/9、test_17 9/9、test_113 2/2、test_33 15/15、test_19 2/2、test_61 9/9、test_184 11/11、test_160 5/5、test_156 5/5、test_192 8/8、test_38 2/2、test_62 15/15、test_64 14/14、test_220 8/8、test_189 11/11、test_196 4/4、test_40 10/10、test_66 28/28、test_28 14/14、test_210 8/8、test_84 13/13、test_89 13/13、test_91 21/21、test_01 15/15、test_27 11/11、test_116 4/4、test_36 5/5、test_71 2/2、test_87 11/11、test_94 5/5、test_140 16/16、test_158 6/6、test_159 5/5、test_157 4/4。
- 判不了：
  - "选中那一根画得更大"的那一圈在视口里是否也点得到：离屏 `render_frame` 没有选中态，整窗那条路要另起窗口预算；这一条的两半分别由 `test_220`（选中画得更大）与本票的普通标记对照守着，但"选中圈的外沿可拾"没有一条直接读 PNG 的判据。代码按"选中那一根的半径 = `bone_marker_radius(true)`"实现，与画读同一个函数。
  - 两个标记完全重合且相机深度相同（例如同一关节上的两根骨）：重叠规则退到"光标离圆心更近"，深度与圆心都相同则按骨号；这一格没有产品面的判据。
  - 合并注意：main 上票 03 已经把叠加层改成"整组都画 + 主选中再大一圈"（0.4 / 0.6 / 1.0，`SessionSceneRequest::selected_bones`）。本树基于 c5cc5105，只有"普通 / 主选中"两档（0.4 / 0.8）。合并时唯一要动的是 `src/cpu_render/bone_marker.h` 的 `bone_marker_radius` 与 `pick_bone` 的入参：把 `bool selected` 换成"在选中集合里 / 是不是主选中"两格，画与拾仍读同一处；不要再抄第二份半径。
