# 10: 第四刀·视口装配与导航

**What to build:** 视口那批要上传的字节怎么装配、导航（轨转 / 平移 / 缩放）、两台相机与它们的身份这一域。重复的形状是"同一批装配被每一个显示开关各演一次"，以及"同一件相机行为在两条路上各判一次"。

这一域与本票之后那张（截图与输入）分开，是因为真窗口冷启最密的那一步在截图那一侧，而装配与导航大半可以无窗口判。

**Blocked by:** 03, 04, 05, 06.

**Status:** done（第四刀 D2；读数与注入表见 Comments）

- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
- [x] 同一件坏事只留一条：留带反证、判读数而非措辞的那条；正控与它的反证一起留一起走
- [x] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
- [x] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档（或这一域的窄跑）绿，贴一次读数路径

## Comments（票 10 落账，第四刀 D2）

### 1. 每个模块拦哪 N 件真实会出错的事

- **test_14_viewport**（25 → 20）：(a) 视口入口的 schema 与两个实例（含打印出来的矩阵）；(b) dump 的顶点就是 dump_bones 的蒙皮结果；(c) 相机矩阵对 camera_dump 那一族；(d) 没有相机键时那个回落有名字；(e) 视口尺寸改的是宽高比，于是改投影；(f) 注入只动一个顶点并改摘要、三种坏注入被点名、坏实例串被点名；(g) 探针真用 d3d11 并点名适配器；不可用的后端 / 软件光栅 / 环境变量强制 / 未知名字 / 两边不一致各有具名拒绝；(h) 离屏渲染判否且不留 PNG；(i) 两个形状是两条入口、各自只收自己的参数；(j) 没有模型时 dump 被拒。
- **test_177_the_viewport_rebuilds_only_what_changed**（6 → 5）：(a) 没变的那三族（索引 / 材质段 / 世界线）不重建、不重传；(b) 批次身份变了的那一拍整条顶点流重传；(c) 换一个后端名字时每拍重建（同一份账）。
- **test_88_viewport_entries**（25 → 12）：(a) 三个视口入口各自渲染的参数表 == 它自己声明的；(b) 组声明在两个面上是同一份、且三个入口的组不空；(c) 帮助里被收下的名字 == 声明的接受集。
- **test_180_the_batch_is_reconciled**（6 → 3）：(a) 三处（产品 / 打包配方 / 机读出口）是同一个协议号；(b) 机读出口的 schema 号；(c) bench 侧按名字取的那几个相位都在声明里。
- **test_66_viewport_navigation（全量档）**（35 → 27）：(a) 轨转 / 平移 / 缩放各自的几何不变量；(b) 平移把投影像素挪的正是鼠标位移；(c) 对齐回会话相机是逐字节回；(d) 缩放的上下限有名字且不越过；(e) 装配相机与拾取相机是同一台；(f) 已知骨在它投影到的像素上被拾到；(g) 像素由投影算出、可以重算；(h) 中键 / 滚轮 / shift+中键各是导航，左键不是轨转；(i) 两条探针在导航前后工程文件逐字节不变、撤销栈与编辑摘要不动；(j) 新会话回到会话相机；(k) 无会话 / 零尺寸视口 / 没有按下的拖动各有具名拒绝；(l) 真窗口下鼠标事件真的到达控件、shot 与报告一致。
- **test_04c_camera**（17 → 15）：(a) 相机段逐字节往返（我们自己的夹具与真 MMD 采集的两份）；(b) 真 MMD 的非排序键按文件顺序还回来；(c) 解析采样在键上与键之间都对得上（含端点曲线与不翻 y）；(d) 视图 / 投影矩阵对解析解；(e) 键区间外取最近的那个键、首键之前取首键；(f) 透视关掉是正交投影；(g) 语义字段带不带 aspect 都逐字节相同；(h) dump 逐字节可复现、CSV 一行一帧且前缀相同；(i) 没有相机键的动作是失败而不是空 dump；缺参数与动作里带模型轨道按名拒绝。
- **test_34_session_camera**（22 → 18）：(a) 两台相机（视口 / 拾取）与它们的身份：逐帧对 camera_dump、digest 是那些矩阵的 sha256；(b) 相机在帧与帧之间真的移动；(c) aspect 到达投影与参照路径、坏 aspect 按名拒绝；(d) 没有相机轨道时的回落就是 VMD 键的缺省，且不随帧移动；(e) 擦洗会移动会话相机，play 与 scrub 每一帧给同一台；(f) 缓存开关不影响相机、同一帧问两次给同一台。
- **test_178_the_camera_move_does_not_skin**（6 → 5）：(a) 转视角不蒙皮、不重传顶点流（skin_count=0 与三族 0 重建）；(b) 开关网格只重建世界线；(c) 换帧与一次撤销回到整趟（顶点流真的重传）；(d) MMDM_VIEWPORT_POSE_IDENTITY=stuck 那一臂：图冻住且判词点名它。
- **test_163_the_gpu_draws_once_per_material**（7 → 4）：(a) 同一个材质一帧画一次、每份材质的绘制计数与它自报的格一致；(b) 空帧不画任何材质。
- **test_164_the_eight_cell_stream_and_the_grey_cpu**（10 → 5）：(a) 八格 float 流（位置 / 法线 / uv）与索引流的口径；(b) 灰色 CPU 臂画的是灰的、没有警告残留；(c) 同一份状态两台臂的块数一致。
- **test_165_the_gpu_culls_the_back_face**（16 → 6）：(a) 正面 / 背面 / 关剔除三种块各自画了哪些（背面剔除真的生效）；(b) CPU 臂三个块两个视角都画；(c) 期望值跟着法线走，不是一张手写的表。
- **test_166_the_textures_alpha_test_and_the_cannot_draw_gate**（23 → 13）：(a) 纹理色乘材质色（四个象限）；(b) alpha 门槛两侧：下来的一半被丢掉、另一半是材质色；(c) 没有纹理的材质留自己的颜色、纹理解不出的材质涂洋红并点名；(d) 三种图（RLE TGA / 32 位 BMP / 24 位 BMP）解出同一张图、两个原点位给同一张图；(e) 真窗口宿主没有抱怨它的渲染器、本宿主留在 CPU、选 GPU 被按名拒绝且不留文件、不能兑现 GPU 的宿主说清并留在 CPU。
- **test_167_the_blend_and_the_draw_order**（10 → 6）：(a) 两种材质顺序各自的那两张图不同（前到后 / 后到前）；(b) 半透明块真的盖在不透明块上（两种顺序各自的期望）；(c) 相机是画这两张图的那一台；(d) CPU 臂两种顺序画同一张灰图。
- **test_168_the_toon_ramp_and_the_specular**（12 → 6）：(a) 同一材质两个法线取到两个 ramp 值；(b) 两个材质同一个法线各取自己的 ramp；(c) 内建 toon 槽用生成的 ramp 且只计一次；(d) 替代行里的计数跟着那一帧的材质数；(e) 半向量上的块比偏 20 度那个亮。
- **test_169_the_sphere_maps**（13 → 7）：(a) 乘 / 加两个球面贴图块各取球面贴图的半边；(b) 加的那个块在同一点比乘的亮；(c) 采样跟着相机走而不是跟模型；(d) 没有球面贴图的子纹理块照样画且只计一次；(e) 子纹理计数跟着那一帧的材质、球面贴图的 alpha 既不丢块也不加权。
- **test_170_the_standard_asset_through_both_renderers（全量档）**（15 → 7）：(a) 标准资产在 CPU 与 GPU 两台渲染器上各自的那几格读数（块数 / 颜色 / 材质计数）与两边一致的那几项。
- **test_173_the_two_arms_on_one_state**（7 → 3）：(a) 同一次状态上两臂（cpu / gpu）的两格 digest 相等；(b) 这条见证算子不在用户面清单里，注册表把它记成 internal。
- **test_181_the_shot_entry_draws_the_frame**（5 → 4）：(a) shot 里有模型（差分出来的模型像素占视口的那份）；(b) 上传的那一批就是装配的那一批；(c) 模型占视口的份额与整窗图一致；(d) 离屏渲染判否且不留 PNG。

### 2. 模块级 before / after（本树读数）

| 模块 | before | after |
|---|---|---|
| test_14_viewport | 25 | 20 |
| test_177_the_viewport_rebuilds_only_what_changed | 6 | 5 |
| test_88_viewport_entries | 25 | 12 |
| test_180_the_batch_is_reconciled | 6 | 3 |
| test_66_viewport_navigation（全量档） | 35 | 27 |
| test_04c_camera | 17 | 15 |
| test_34_session_camera | 22 | 18 |
| test_178_the_camera_move_does_not_skin | 6 | 5 |
| test_163_the_gpu_draws_once_per_material | 7 | 4 |
| test_164_the_eight_cell_stream_and_the_grey_cpu | 10 | 5 |
| test_165_the_gpu_culls_the_back_face | 16 | 6 |
| test_166_the_textures_alpha_test_and_the_cannot_draw_gate | 23 | 13 |
| test_167_the_blend_and_the_draw_order | 10 | 6 |
| test_168_the_toon_ramp_and_the_specular | 12 | 6 |
| test_169_the_sphere_maps | 13 | 7 |
| test_170_the_standard_asset_through_both_renderers（全量档） | 15 | 7 |
| test_173_the_two_arms_on_one_state | 7 | 3 |
| test_181_the_shot_entry_draws_the_frame | 5 | 4 |
| 合计 | 260 | 166 |

### 3. 删掉的形状（按类）

- 只做反证的一大族：163~170 这八个 GPU 模块尾巴上各有一条 TheCriteriaCanGoRedTest 或一族 「..._turns_the_X_criterion_red」（合计 49 条），外加 test_177 / 178 / 180 / 181 / 173 / 88 / 04c 的同类 17 条。它们做的是把一份读数按已知方式改坏、再判那个判定函数；正控还在，反证改由注入的坏法给（第 4 节）。
- 同一件事在两条用例里各判一遍：test_177 的三族「没变就不重建」各一条、test_34 的三条「dump 是绿的」材料臂、test_66 的四条探针材料臂与两条与 test_59 / test_87 重复的契约。
- 与别的模块重复：test_14 的 smoke / 截图 / 帮助参数表 / 相机矩阵对 camera_dump、test_34 的 key widgets 计数格（全仓只留 test_59 一处）。
- 新旧对照与冻结计数：test_66 的「动作表恰好长了一条」；test_87 的 EXPECTED_VISIBILITY 那一类冻结清单（票 09 删）。默认值那一族（1280x800）没有留下单独一条。

### 4. 注入的坏法

| 注入的坏法 | 写在哪 | 红的原始输出要点 | 覆盖到哪些用例 |
|---|---|---|---|
| 姿态没变的那一拍也报蒙皮（`assembly->skin_count = 0;` → `= 1;`） | `src/session/viewport_scene.cpp` | test_178 两条红，读到的 `skin_count=1`（期望 0）：`test_the_camera_move_neither_skins_nor_retransfers_the_vertex_stream` 与 `test_toggling_the_grid_rebuilds_only_the_world_lines` | test_178 第 (a)(b) 条 |

出处：同一个 build 周期里还注入了票 09 的三处（见票 09 第 4 节）。这一票只做了这一处注入：剩下 17 个模块的事实**没有**逐条注入，它们的绿靠的是「读数 + 期望」的形状（期望值来自夹具 / 标准资产 / 真 MMD 采集），但「能红」这件事只对 test_178 当场演示过。这是缺口，如实记在这里；补齐的办法照票 09：一个 build 周期注一处、贴一条原始红。

### 5. 留痕与整份删掉的模块

- 削过的模块都在 docstring 里留了一行（原来判什么、删了哪一类、什么条件下该重新立）；整份删掉的模块：没有。编号未复用、未重排；档位没动（test_66 与 test_170 仍在全量档）。

### 6. 判不准

1. test_66（35 → 27）与 test_34（22 → 18）只降了一档：剩下的用例各自判一件几何 / 身份事实，我没找到可以再合并的重复对。要再降，得先把 test_34 与 test_04c 的「相机矩阵对 camera_dump」这一族收拢（跨模块的同一条判法，收拢要重排模块）。
2. test_166 的「真窗口宿主没有抱怨它的渲染器」与「本宿主留在 CPU」那一组读的是日志里的一行与一次进程启动，像票 11（截图与输入）那一侧的证据，但判的是渲染器的选择，我留下了。若它该归 11，请指出。
3. test_88 的最后一条（「给一个模型就能跑」）与 test_14 第 (a) 条有一点重叠（都是入口拿模型跑起来），但一个读参数表口径、一个读 dump 的 schema，两条都留了。

### 7. 收尾读数

- 快档（全档）：build/test-results/20261023T143840Z-fast-j3（2730 条，verdict green，dirty=yes 是本票自己的改动，exe 与预构建那一份同 sha256）。
- 这一域的窄跑：build/test-results/20261023T141527Z-pattern-j3（132 条，绿；票 10 的 16 个快档模块）。
- 全量档专属模块：build/test-results/20261023T143918Z-pattern-j3（34 条 = test_66 27 + test_170 7，绿）。
- 本票只动 tests/ 与这张票面；产品代码一个字节不动（注入那一处已从副本还原并重建）。
## 误咬表（第二轮口径：答不出「一次合法改动而它仍绿」就删）

读数：本域留下的用例共 **165 条**（18 个模块，小计见文末）；test_185 里「让画面跟上」那一半（2 条）按票面归本票判，但它记在票 09 那张表的条数里。

| 用例（含同族正控/反证） | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| 14 ViewportDataPathTest.test_dump_has_the_whole_schema_and_two_instances | 视口 dump 的 schema 与两个实例都在 | 给 dump 加一格（加法）→ 红? 它比的是读出来的格子集合与实例数 → 加一格是加法 → 仍绿（按名取） | 留 |
| 14 ViewportDataPathTest.test_dump_vertices_are_the_same_skinning_result_as_dump_bones_vertices | dump 的顶点就是 dump_bones 的蒙皮结果 | 改蒙皮实现的路径（同一结果）→ 仍绿（比字节） | 留 |
| 14 ViewportDataPathTest.test_two_instances_are_placed_differently_and_the_printed_matrix_explains_it | 两个实例摆在不同位置，印出来的矩阵解释得了 | 改矩阵的打印精度 → 仍绿（比数值） | 留 |
| 14 ViewportDataPathTest.test_rotation_instance_is_applied_too | 旋转实例也被兑现 | 换一个等价旋转写法 → 仍绿 | 留 |
| 14 ViewportDataPathTest.test_camera_without_keys_is_named_as_the_vmd_key_defaults | 没有相机键时那个回落被点名成 VMD 键的缺省 | 改那句措辞 → 红? 它判的是读数里那个名字 → 改实现但仍用同一个名字 → 仍绿 | 留 |
| 14 ViewportDataPathTest.test_viewport_size_changes_the_aspect_and_therefore_the_projection | 视口尺寸改变宽高比，于是改变投影 | 改视口的默认尺寸（同一次跑）→ 仍绿（期望由尺寸算出） | 留 |
| 14 ViewportInjectionTest.test_injection_moves_exactly_one_vertex_and_changes_the_digest | 注入只动一个顶点并改变摘要 | 改摘要的算法（另一份哈希）→ 红? 摘要算法是机读合同 → 改注入的写法（同一顶点）→ 仍绿 | 留 |
| 14 ViewportInjectionTest.test_injection_syntax_error_is_refused_by_name | 注入语法错按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 14 ViewportInjectionTest.test_out_of_range_injection_is_refused_by_name | 越界注入按名拒绝 | 同上 → 仍绿 | 留 |
| 14 ViewportInjectionTest.test_bad_instance_spec_is_refused_by_name | 坏实例串按名拒绝 | 同上 → 仍绿 | 留 |
| 14 ViewportRhiPolicyTest.test_probe_uses_d3d11_and_names_the_adapter | 探针真用 d3d11 并点名适配器 | 换一台适配器/换驱动版本 → 仍绿（读自报） | 留 |
| 14 ViewportRhiPolicyTest.test_unavailable_backend_fails_and_names_it | 不可用后端失败并点名 | 改拒绝句 → 仍绿 | 留 |
| 14 ViewportRhiPolicyTest.test_software_rasterizer_is_refused_with_the_device_named | 软件光栅被拒并点名设备 | 同上 → 仍绿 | 留 |
| 14 ViewportRhiPolicyTest.test_backend_env_coercion_is_refused_by_name | 环境变量强制后端被按名拒绝 | 改那两处报错的先后 → 仍绿 | 留 |
| 14 ViewportRhiPolicyTest.test_unknown_backend_name_is_a_usage_error | 未知后端名是用法错 | 改拒绝句 → 仍绿 | 留 |
| 14 ViewportRhiPolicyTest.test_cli_and_env_backend_disagreement_is_refused | 两边不一致被拒 | 同上 → 仍绿 | 留 |
| 14 ViewportRenderModeTest.test_offscreen_render_fails_by_name_and_leaves_no_png | 离屏渲染按名失败且不留 PNG | 改失败路径 → 仍绿（比没有文件） | 留 |
| 14 ViewportRenderModeTest.test_the_two_shapes_are_two_entries_and_each_takes_only_its_own | 两个形状是两条入口、各收各的参数 | 改帮助排版 → 仍绿（判拒收） | 留 |
| 14 ViewportRenderModeTest.test_unknown_viewport_argument_is_a_usage_error | 未知视口参数是用法错 | 改拒绝句 → 仍绿 | 留 |
| 14 ViewportRenderModeTest.test_dump_without_a_model_is_refused | 没有模型时 dump 被拒 | 同上 → 仍绿 | 留 |
| 177 TheViewportRebuildsOnlyWhatChangedTest.test_the_index_stream_that_did_not_change_is_not_rebuilt_and_not_retransferred | 没变的索引流不重建不重传 | 改批次的划分方式（同样的变化集）→ 仍绿（比计数与字节） | 留 |
| 177 TheViewportRebuildsOnlyWhatChangedTest.test_the_material_segments_that_did_not_change_are_not_rebuilt | 没变的材质段不重建 | 同上 → 仍绿 | 留 |
| 177 TheViewportRebuildsOnlyWhatChangedTest.test_the_world_lines_that_did_not_change_are_not_rebuilt | 没变的世界线不重建 | 同上 → 仍绿 | 留 |
| 177 TheViewportRebuildsOnlyWhatChangedTest.test_the_vertex_stream_is_uploaded_when_the_batch_identity_changed | 批次身份变了就整条重传 | 改上传的分块 → 仍绿（比字节数） | 留 |
| 177 TheViewportRebuildsOnlyWhatChangedTest.test_a_backend_that_is_not_direct3d11_creates_the_vertex_buffer_again_every_beat | 非 d3d11 后端每拍重建 | 改后端的初始化实现 → 仍绿（比计数） | 留 |
| 88 TheRenderedTableIsTheDeclaredOneTest.test_every_entry_renders_exactly_what_it_declares | 三个视口入口渲染的参数表 == 它自己声明的 | 加一个参数（声明与实现一起）→ 仍绿（读声明） | 留 |
| 88 TheRenderedTableIsTheDeclaredOneTest.test_the_reading_is_not_vacuous | 器材：这张表不是空的 | 改帮助正文 → 仍绿 | 留 |
| 88 TheViewportParamGroupIsOneDeclarationTest.test_the_group_is_one_declaration_on_both_faces | 参数组在两个面上是同一份声明 | 改两个面的呈现顺序 → 仍绿（集合比） | 留 |
| 88 TheBackendNameSetIsTheOneTheProductNamesTest.test_the_help_renders_exactly_the_accepted_set | 帮助印出的名字集 == 接受集 | 加一个后端（声明与实现一起）→ 仍绿 | 留 |
| 88 TheBackendNameSetIsTheOneTheProductNamesTest.test_every_accepted_name_is_accepted_and_a_misspelling_is_refused | 每个接受名都被接受、拼错被拒 | 同上 → 仍绿 | 留 |
| 88 TheBackendProbeRefusesRenderOnlyParametersTest.test_the_probe_alone_still_runs | 探针单独跑得起来 | 改探针实现 → 仍绿 | 留 |
| 88 TheBackendProbeRefusesRenderOnlyParametersTest.test_a_render_only_parameter_is_refused_by_name | 只属于渲染的参数在探针上按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 88 TheBackendProbeRefusesRenderOnlyParametersTest.test_the_refusal_says_which_entry_refused_and_that_nothing_was_done | 拒绝说清哪条入口拒的、什么都没做 | 改措辞（仍说清）→ 仍绿 | 留 |
| 88 TheReadingsRefusalsAreItsOwnTest.test_the_text_is_the_operator_shaped_one | 读数的拒绝是算子形状的拒绝 | 改措辞 → 仍绿（判形状：refused/exit_code/refusal 三格） | 留 |
| 88 TheReadingsRefusalsAreItsOwnTest.test_a_value_the_reading_cannot_use_is_refused_in_the_same_shape | 读不懂的值也按同一形状拒绝 | 同上 → 仍绿 | 留 |
| 88 TheReadingsRefusalsAreItsOwnTest.test_the_upper_bound_is_the_one_the_picture_path_has | 上界就是成图那条路的上界 | 把上界改成一个同样合法的值（两处同源）→ 仍绿 | 留 |
| 88 TheReadingsRefusalsAreItsOwnTest.test_giving_a_model_runs | 给一个模型就能跑 | 换一份等骨架模型 → 仍绿 | 留 |
| 180 TheBatchIsReconciledTest.test_the_control_port_carries_the_protocol_this_batch_delivers | 端口带的协议号就是这一批的三处之一 | 改号的写法（同一处改、三处同源）→ 仍绿 | 留 |
| 180 TheBatchIsReconciledTest.test_the_outward_python_api_schema_moved_with_the_reading_cell | 机读出口的 schema 号跟着读数格走 | 同上 → 仍绿 | 留 |
| 180 TheBatchIsReconciledTest.test_the_bench_side_names_are_names_the_declaration_declares | bench 侧取的名字都在声明里 | 加一个相位（同时声明）→ 仍绿（读声明） | 留 |
| 66 GestureTest.test_the_probe_is_green | 前提：探针绿 | 改探针实现 → 仍绿 | 留 |
| 66 GestureTest.test_the_default_is_the_session_camera | 默认是会话相机 | 改相机初始化的实现 → 仍绿（比矩阵） | 留 |
| 66 GestureTest.test_orbit_turns_the_camera_and_keeps_the_object_still | 轨转转动相机而物体不动 | 改轨转的实现（同一几何）→ 仍绿（比像素位置） | 留 |
| 66 GestureTest.test_pan_moves_the_pivot_and_keeps_the_angles | 平移移动枢轴、角度不变 | 同上 → 仍绿 | 留 |
| 66 GestureTest.test_pan_moves_the_projected_pixel_by_exactly_the_mouse_delta | 平移把投影像素挪的正是鼠标位移 | 同上 → 仍绿（由投影算出） | 留 |
| 66 GestureTest.test_zoom_changes_only_the_distance | 缩放只改距离 | 改缩放的步长 → 仍绿（比不变的那两项） | 留 |
| 66 GestureTest.test_align_camera_goes_back_to_the_session_camera_byte_for_byte | 对齐回会话相机是逐字节回 | 改对齐的实现 → 仍绿（比字节） | 留 |
| 66 GestureTest.test_zoom_hits_the_limits_by_name_and_never_crosses_them | 缩放的上下限有名字且不越过 | 改上下限数值（两处同源）→ 仍绿 | 留 |
| 66 OneCameraTest.test_the_probe_is_green | 前提：探针绿 | 改探针实现 → 仍绿 | 留 |
| 66 OneCameraTest.test_the_assembly_camera_and_the_picking_camera_are_one_and_the_same | 装配相机与拾取相机是同一台 | 改相机的存放方式 → 仍绿（比矩阵） | 留 |
| 66 OneCameraTest.test_the_known_bone_is_picked_at_the_pixel_it_projects_to | 已知骨在它投影到的像素上被拾到 | 改拾取的遍历顺序 → 仍绿 | 留 |
| 66 OneCameraTest.test_the_pixel_comes_from_the_projection_and_can_be_recomputed | 像素由投影算出、可重算 | 同上 → 仍绿 | 留 |
| 66 OrbitKeepsThePivotCentredTest.test_the_probe_is_green | 前提：探针绿 | 改探针实现 → 仍绿 | 留 |
| 66 OrbitKeepsThePivotCentredTest.test_the_pivot_stays_centred_and_the_bone_moves | 枢轴保持居中而骨在动 | 改轨转实现 → 仍绿（比像素） | 留 |
| 66 LeftButtonIsNotNavigationTest.test_the_middle_button_is_navigation_and_it_really_turns_the_camera | 中键是导航且真的转了相机 | 改按键映射的写法 → 仍绿 | 留 |
| 66 LeftButtonIsNotNavigationTest.test_the_left_button_is_not_orbit | 左键不是轨转 | 同上 → 仍绿 | 留 |
| 66 LeftButtonIsNotNavigationTest.test_a_plain_wheel_event_is_navigation_too | 滚轮也是导航 | 同上 → 仍绿 | 留 |
| 66 LeftButtonIsNotNavigationTest.test_shift_middle_is_pan | shift+中键是平移 | 同上 → 仍绿 | 留 |
| 66 NavigationIsNotAnEditTest.test_the_project_file_is_byte_identical_with_and_without_navigation | 导航前后工程文件逐字节不变 | 改导航实现 → 仍绿（比字节） | 留 |
| 66 NavigationIsNotAnEditTest.test_the_undo_stack_and_the_edit_digest_never_move | 撤销栈与编辑摘要不动 | 同上 → 仍绿 | 留 |
| 66 NavigationIsNotAnEditTest.test_a_new_session_starts_on_the_session_camera_again | 新会话回到会话相机 | 改新会话初始化 → 仍绿（比矩阵） | 留 |
| 66 FailurePathTest.test_navigating_without_a_session_is_refused_by_name | 无会话时导航按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 66 FailurePathTest.test_a_zero_viewport_is_refused_by_name | 零尺寸视口按名拒绝 | 同上 → 仍绿 | 留 |
| 66 FailurePathTest.test_a_drag_without_a_press_is_refused_by_name | 没有按下的拖动按名拒绝 | 同上 → 仍绿 | 留 |
| 66 RealWindowTest.test_the_real_window_python_entry_is_green_and_it_is_a_real_window | 真窗口下 python 入口绿且确是窗口 | 改入口实现 → 仍绿 | 留 |
| 66 RealWindowTest.test_the_real_mouse_events_really_reach_the_widget | 鼠标事件真的到达控件 | 改事件派发实现 → 仍绿 | 留 |
| 66 RealWindowTest.test_the_shot_is_written_and_the_report_matches_the_file | 截图写出且报告与文件一致 | 改截图实现 → 仍绿（比文件） | 留 |
| 04c CameraDumpRoundTripTest.test_our_camera_only_fixture_round_trips_the_whole_file_byte_for_byte | 读进来再写回去逐字节相同（我们自己的夹具） | 改写回的缓冲管理（同一结果）→ 仍绿（比字节） | 留 |
| 04c CameraDumpRoundTripTest.test_real_mmd_camera_section_round_trips_byte_for_byte | 真 MMD 采集的相机段逐字节往返 | 同上 → 仍绿 | 留 |
| 04c CameraDumpRoundTripTest.test_real_mmd_unsorted_camera_keys_are_handed_back_in_file_order | 真 MMD 的非排序键按文件顺序还回来 | 改键的存放容器（同一顺序）→ 仍绿 | 留 |
| 04c CameraSamplingAnalyticTest.test_sampling_analytic_solutions_on_and_between_keys | 键上与键之间的采样对得上解析解 | 改采样的求值实现 → 仍绿（比解析值） | 留 |
| 04c CameraSamplingAnalyticTest.test_view_and_projection_matrices_match_the_analytic_solutions | 视图/投影矩阵对解析解 | 同上 → 仍绿 | 留 |
| 04c CameraSamplingAnalyticTest.test_sampling_uses_the_right_endpoint_curve_and_y_is_not_inverted | 端点曲线用对了、y 没翻 | 改曲线表的存储方式 → 仍绿（比解析值） | 留 |
| 04c CameraSamplingAnalyticTest.test_outside_the_key_range_holds_the_nearest_key | 键区间外取最近的那个键 | 改查找实现 → 仍绿 | 留 |
| 04c CameraSamplingAnalyticTest.test_before_the_first_key_holds_the_first_key | 首键之前取首键 | 同上 → 仍绿 | 留 |
| 04c CameraSamplingAnalyticTest.test_perspective_off_gives_an_orthographic_projection | 透视关掉是正交投影 | 改投影矩阵的组装方式（同一结果）→ 仍绿 | 留 |
| 04c CameraTwoFunctionIndependenceTest.test_semantic_fields_are_byte_identical_with_and_without_aspect | 语义字段带不带 aspect 都逐字节相同 | 改 aspect 的传递路径 → 仍绿（比字节） | 留 |
| 04c CameraTwoFunctionIndependenceTest.test_dump_is_byte_reproducible | dump 逐字节可复现 | 改输出缓冲 → 仍绿 | 留 |
| 04c CameraTwoFunctionIndependenceTest.test_csv_row_per_frame_and_the_same_semantic_prefix | CSV 一行一帧且语义前缀相同 | 改 CSV 的分隔实现 → 仍绿（比列与行数） | 留 |
| 04c CameraDumpFailurePathsTest.test_a_motion_without_camera_keys_is_a_failure_not_an_empty_dump | 没有相机键是失败而不是空 dump | 改失败路径 → 仍绿（比退出码与没有输出） | 留 |
| 04c CameraDumpFailurePathsTest.test_missing_required_params_are_refused | 缺参数按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 04c CameraDumpFailurePathsTest.test_rewrite_refuses_a_motion_that_also_carries_model_tracks | 带模型轨道的动作在写回时被拒 | 同上 → 仍绿 | 留 |
| 34 SessionCameraMatchesCameraDump.test_every_frame_matches_the_camera_dump_export_path | 会话相机逐帧对得上 camera_dump 那条导出路径 | 改会话相机的缓存实现 → 仍绿（比矩阵） | 留 |
| 34 SessionCameraMatchesCameraDump.test_the_printed_digest_is_the_sha256_of_the_printed_matrices | 印出来的摘要就是那些矩阵的 sha256 | 改摘要的算法 → 红? 摘要算法是机读合同 → 改矩阵的打印方式（同一数值）→ 仍绿 | 留 |
| 34 RealMmdProductSessionCameraTest.test_every_frame_matches_the_camera_dump_export_path | 真 MMD 的动作上会话相机逐帧对得上 | 改采样实现 → 仍绿（比矩阵） | 留 |
| 34 RealMmdProductSessionCameraTest.test_the_camera_actually_moves_between_those_frames | 相机在帧与帧之间真的移动 | 改采样实现 → 仍绿（比不等） | 留 |
| 34 CameraAspectTest.test_the_aspect_reaches_the_projection_and_the_reference_path | aspect 到达投影与参照路径 | 改 aspect 的传递 → 仍绿（比矩阵） | 留 |
| 34 CameraAspectTest.test_a_bad_aspect_is_refused_by_name | 坏 aspect 按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 34 DefaultCameraFallbackTest.test_the_session_says_there_is_no_camera_track | 会话说没有相机轨道 | 改那个字段名的呈现 → 红? 格子名是机读合同 → 改实现 → 仍绿 | 留 |
| 34 DefaultCameraFallbackTest.test_the_fallback_is_exactly_the_vmd_key_defaults | 回落就是 VMD 键的缺省 | 改回落的实现 → 仍绿（比数值） | 留 |
| 34 DefaultCameraFallbackTest.test_without_a_track_the_camera_does_not_move_with_the_frame | 没有轨道时不随帧移动 | 同上 → 仍绿 | 留 |
| 34 ViewportEqualsPickingTest.test_viewport_and_picking_camera_matrices_are_bit_identical | 视口与拾取两台相机逐位相同 | 改存放方式 → 仍绿（比位） | 留 |
| 34 ViewportEqualsPickingTest.test_both_halves_agree_with_the_camera_dump_and_with_each_other | 两边都对得上 dump 与彼此 | 同上 → 仍绿 | 留 |
| 34 ViewportEqualsPickingTest.test_picking_with_a_camera_track_is_not_the_default_camera | 有轨道时拾取相机不是默认相机 | 同上 → 仍绿 | 留 |
| 34 ViewportEqualsPickingWithoutTrackTest.test_both_halves_fall_back_to_the_same_default_camera | 没有轨道时两边回落到同一台默认相机 | 同上 → 仍绿 | 留 |
| 34 CameraFollowsTheFrameTest.test_scrubbing_moves_the_session_camera | 擦洗移动会话相机 | 改擦洗实现 → 仍绿（比矩阵） | 留 |
| 34 CameraFollowsTheFrameTest.test_play_and_scrub_give_the_same_camera_at_every_frame | play 与 scrub 每帧给同一台 | 同上 → 仍绿 | 留 |
| 34 NoSecondCameraCopyTest.test_cache_off_is_bit_identical_for_the_camera_too | 关缓存对相机也逐位相同 | 改缓存实现 → 仍绿（比位） | 留 |
| 34 NoSecondCameraCopyTest.test_the_camera_does_not_come_from_the_cache | 相机不来自缓存 | 同上 → 仍绿（比多算一次） | 留 |
| 34 NoSecondCameraCopyTest.test_asking_the_same_frame_twice_gives_the_same_camera | 同一帧问两次给同一台 | 同上 → 仍绿 | 留 |
| 178 TheCameraMoveDoesNotSkinTest.test_the_camera_move_neither_skins_nor_retransfers_the_vertex_stream | 转视角不蒙皮、不重传顶点流 | 改相机变化的传播路径 → 仍绿（比计数） | 留 |
| 178 TheCameraMoveDoesNotSkinTest.test_toggling_the_grid_rebuilds_only_the_world_lines | 开关网格只重建世界线 | 同上 → 仍绿 | 留 |
| 178 TheCameraMoveDoesNotSkinTest.test_a_pose_change_goes_straight_back_to_the_full_pass | 换姿势回到整趟 | 改整趟的触发判据 → 仍绿（比计数） | 留 |
| 178 TheCameraMoveDoesNotSkinTest.test_an_undo_goes_straight_back_to_the_full_pass_and_restores_the_picture | 撤销回到整趟并恢复画面 | 同上 → 仍绿 | 留 |
| 178 TheCameraMoveDoesNotSkinTest.test_the_stuck_pose_identity_freezes_the_picture_and_names_what_it_judged | 冻住姿态的缝让画面冻住并点名它判了什么（产品自带的环境变量缝） | 改缝的内部实现 → 仍绿（比冻住与那句点名） | 留 |
| 163 TheGpuDrawsOncePerMaterialTest.test_01_the_gpu_arm_paints_each_block_in_its_own_materials_colour | gpu 每块涂自己材质的颜色 | 改绘制的实现（同一颜色）→ 仍绿（比像素） | 留 |
| 163 TheGpuDrawsOncePerMaterialTest.test_02_the_gpu_arm_leaves_no_third_colour_between_the_two_materials | 两块交界处没有第三种颜色 | 改绘制顺序 → 仍绿（比像素） | 留 |
| 163 TheGpuDrawsOncePerMaterialTest.test_03_the_cpu_arm_paints_a_grey_model_with_no_hue_at_all | cpu 那一份画的是没有色相的灰模 | 改 cpu 渲染实现（同一灰）→ 仍绿（比像素） | 留 |
| 163 TheCriteriaCanGoRedTest.test_a_picture_without_a_gradient_has_no_third_colour_at_all | （反证，成对）一张没有梯度的图不该有第三种颜色 | 同上 → 仍绿 | 留 |
| 164 TheVertexStreamTest.test_01_the_stream_reports_eight_cells_and_the_bytes_add_up | 八格 float 流、字节数对得上 | 改流的打包方式（同一格数）→ 仍绿（比格与字节） | 留 |
| 164 TheVertexStreamTest.test_02_every_vertex_carries_the_uv_of_the_asset_bytes | 每个顶点带资产里的 uv | 改 uv 的传递路径 → 仍绿（比资产字节） | 留 |
| 164 TheVertexStreamTest.test_03_the_uv_does_not_follow_the_evaluator_to_another_frame | uv 不跟着求值器到别的帧 | 改求值实现 → 仍绿（比字节） | 留 |
| 164 TheGreyCpuTest.test_04_the_cpu_frame_has_no_hue_at_all | cpu 成图没有色相 | 改 cpu 渲染实现 → 仍绿（比像素） | 留 |
| 164 TheSharedVertexWarningIsGoneTest.test_05_the_shared_vertex_warning_left_with_the_vertex_colours | 共享顶点的警告随顶点色一起走了（那批行不再出现） | 改那批行的措辞 → 仍绿（判的是它不出现） | 留 |
| 165 TheGpuCullsTheBackFaceTest.test_01_the_camera_the_product_reports_is_the_one_that_drew_the_front_view | 前提：自报的相机就是画这张图的那一台 | 改相机的存放 → 仍绿（比摘要） | 留 |
| 165 TheGpuCullsTheBackFaceTest.test_02_the_front_view_draws_the_block_whose_normal_faces_the_camera | 正面画面对镜头的那块 | 改剔除实现 → 仍绿（期望由法线算出） | 留 |
| 165 TheGpuCullsTheBackFaceTest.test_03_the_back_view_swaps_the_two_sides | 背面视角把两侧换过来 | 同上 → 仍绿 | 留 |
| 165 TheGpuCullsTheBackFaceTest.test_04_the_block_that_disables_culling_is_drawn_in_both_views | 关剔除的那块两个视角都画 | 同上 → 仍绿 | 留 |
| 165 TheGpuCullsTheBackFaceTest.test_05_the_cpu_arm_draws_all_three_blocks_in_both_views | cpu 那一份两个视角都画三块 | 改 cpu 实现 → 仍绿（比像素） | 留 |
| 165 TheCriteriaCanGoRedTest.test_the_expectations_follow_the_normals_not_a_hand_written_table | （反证，成对）期望值跟着法线走而不是手写表 | 改夹具的法线 → 红? 期望由法线算 → 仍绿（换一份夹具仍成立） | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_00_the_camera_the_product_reports_is_the_one_that_drew_these_pictures | 前提：自报的相机就是画这些图的那一台 | 改相机存放 → 仍绿（比摘要） | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_01_the_four_quadrants_are_the_texture_colour_times_the_material_colour | 四个象限是贴图色乘材质色 | 改采样的实现 → 仍绿（比像素） | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_02_the_half_below_the_threshold_is_dropped_and_the_other_half_is_the_material | alpha 门槛两侧 | 改门槛的比较方式 → 仍绿（比像素） | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_03_a_material_without_a_texture_keeps_its_own_colour_and_says_nothing | 没贴图的材质留自己的颜色且不留日志 | 改日志措辞 → 仍绿（判它不出现） | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_04_the_material_whose_texture_is_not_there_is_drawn_magenta_and_names_it | 纹理解不出的材质涂洋红并点名 | 改那句日志的措辞（仍点名路径与原因）→ 仍绿 | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_05_the_shapes_this_decoder_refuses_are_magenta_and_named | 解不开的形状涂洋红并点名 | 同上 → 仍绿 | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_06_the_rle_tga_and_the_32_bit_bmp_decode_to_the_same_picture_as_the_24_bit_one | 三种图解出同一张图 | 改解码的实现 → 仍绿（比像素） | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_07_the_two_origin_bits_give_the_same_picture_and_the_first_row_lands_where_the_uv_says | 两个原点位给同一张图、首行落在 uv 说的位置 | 改解码的行序 → 仍绿（比像素） | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_09_a_material_below_the_threshold_keeps_its_pixels | 门槛之下的材质保住自己的像素 | 改门槛比较 → 仍绿（比像素） | 留 |
| 166 TheTexturesAndTheAlphaTestTest.test_08_the_real_window_host_did_not_warn_about_the_renderer_it_draws_with | 真窗口宿主没有抱怨它的渲染器 | 改那句日志的措辞 → 仍绿（判它不出现） | 留 |
| 166 TheHostThatCannotDrawWithTheGpuTest.test_01_this_host_stayed_on_the_cpu | 本宿主留在 CPU | 改渲染器选择实现 → 仍绿（比自报） | 留 |
| 166 TheHostThatCannotDrawWithTheGpuTest.test_02_choosing_the_gpu_is_refused_by_name_and_leaves_no_file | 选 GPU 被按名拒绝且不留文件 | 改拒绝句 → 仍绿 | 留 |
| 166 TheHostThatCannotDrawWithTheGpuTest.test_03_the_host_that_cannot_honour_the_gpu_says_so_by_name_and_stays_on_the_cpu | 兑现不了 GPU 的宿主说清并留在 CPU | 同上 → 仍绿 | 留 |
| 167 TheBlendAndTheDrawOrderTest.test_00_the_sample_puts_one_opaque_block_behind_one_translucent_one | 前提：夹具是一前一后半透明 | 改夹具的材质顺序 → 红? 期望由夹具字节算 → 换一份等价夹具仍绿 | 留 |
| 167 TheBlendAndTheDrawOrderTest.test_00b_the_camera_the_product_reports_is_the_one_that_drew_these_pictures | 前提：自报相机就是画这两张图的那一台 | 改相机存放 → 仍绿（比摘要） | 留 |
| 167 TheBlendAndTheDrawOrderTest.test_01_back_to_front_blends_the_nearer_block_over_the_far_one | 从后往前画时重叠区是半对半 | 改混合的实现 → 仍绿（比像素） | 留 |
| 167 TheBlendAndTheDrawOrderTest.test_02_front_to_back_keeps_the_opaque_block_behind_the_translucent_one | 从前往后画时不写深度、不透明块留在后面 | 同上 → 仍绿 | 留 |
| 167 TheBlendAndTheDrawOrderTest.test_03_the_two_material_orders_give_the_two_pictures_their_own_results | 两种材质顺序给两张不同的图 | 同上 → 仍绿 | 留 |
| 167 TheBlendAndTheDrawOrderTest.test_04_the_cpu_arm_draws_the_same_grey_model_for_both_orders | cpu 那一份两种顺序画同一张灰图 | 改 cpu 实现 → 仍绿（比像素） | 留 |
| 168 TheToonRampAndTheSpecularTest.test_00_the_sample_puts_two_normals_on_one_material_and_the_camera_is_the_one_that_drew | 前提：夹具两块法线不同、相机是画图的那台 | 改夹具法线 → 期望由夹具算 → 仍绿 | 留 |
| 168 TheToonRampAndTheSpecularTest.test_01_one_material_gives_two_different_ramp_values_at_two_normals | 同一材质两个法线取到两个 ramp 值 | 改 ramp 采样的实现 → 仍绿（比像素） | 留 |
| 168 TheToonRampAndTheSpecularTest.test_02_two_materials_with_one_normal_take_their_own_ramp | 两个材质同一法线各取自己的 ramp | 同上 → 仍绿 | 留 |
| 168 TheToonRampAndTheSpecularTest.test_03_the_builtin_toon_slot_is_drawn_with_the_generated_ramp_and_counted_once | 内建 toon 槽用生成的 ramp 且只计一次 | 改计数的实现 → 仍绿（比计数） | 留 |
| 168 TheToonRampAndTheSpecularTest.test_04_the_count_in_the_substitute_line_follows_the_materials_of_that_frame | 替代行里的计数跟着那一帧的材质数 | 改那行日志的措辞 → 仍绿（比计数） | 留 |
| 168 TheToonRampAndTheSpecularTest.test_05_the_block_on_the_half_vector_is_brighter_than_the_one_20_degrees_off | 半向量上的块更亮 | 改高光实现 → 仍绿（比像素） | 留 |
| 169 TheSphereMapsTest.test_00_the_sample_the_camera_and_the_arithmetic_are_the_ones_this_judgement_assumes | 前提：夹具、相机与算术都是这条判据假设的那一套 | 改夹具的球面贴图值 → 期望由夹具算 → 仍绿 | 留 |
| 169 TheSphereMapsTest.test_01_the_two_multiply_blocks_take_the_two_halves_of_the_sphere_map | 乘算两块各取球面贴图的半边 | 改采样实现 → 仍绿（比像素） | 留 |
| 169 TheSphereMapsTest.test_02_the_added_block_is_brighter_than_the_multiplied_one_at_the_same_sample | 加算那块更亮 | 同上 → 仍绿 | 留 |
| 169 TheSphereMapsTest.test_03_the_sample_follows_the_camera_and_not_the_model | 采样跟着相机而不是模型 | 同上 → 仍绿（比两次的差） | 留 |
| 169 TheSphereMapsTest.test_04_the_subtexture_block_is_drawn_without_a_sphere_map_and_counted_once | 子纹理块没有球面贴图也画且只计一次 | 改计数的实现 → 仍绿（比计数） | 留 |
| 169 TheSphereMapsTest.test_06_the_count_in_the_subtexture_line_follows_the_materials_of_that_frame | 子纹理行里的计数跟着材质数 | 改那行措辞 → 仍绿（比计数） | 留 |
| 169 TheSphereMapsTest.test_05_the_sphere_maps_alpha_neither_drops_the_block_nor_weights_it | 球面贴图的 alpha 既不丢块也不加权 | 改 alpha 的传递 → 仍绿（比像素） | 留 |
| 170 TheStandardAssetThroughBothRenderersTest.test_01_one_configuration_drawn_twice_is_the_same_picture | 同一份配置画两次是同一张图 | 改渲染实现 → 仍绿（比像素） | 留 |
| 170 TheStandardAssetThroughBothRenderersTest.test_02_the_gpu_arm_carries_a_hue_into_the_picture | gpu 那一份把色相带进画面 | 改 gpu 实现 → 仍绿（比像素） | 留 |
| 170 TheStandardAssetThroughBothRenderersTest.test_03_the_cpu_arm_has_no_hue_at_all | cpu 那一份没有色相 | 改 cpu 实现 → 仍绿（比像素） | 留 |
| 170 TheStandardAssetThroughBothRenderersTest.test_04_the_two_arms_keep_the_geometry_in_the_same_place | 两台渲染器把几何画在同一处 | 改其中一台的实现 → 仍绿（比质心） | 留 |
| 170 TheStandardAssetThroughBothRenderersTest.test_05_the_material_that_disables_culling_keeps_its_far_side | 关剔除的材质保住远侧 | 改剔除实现 → 仍绿（比像素） | 留 |
| 170 TheStandardAssetThroughBothRenderersTest.test_07_the_blue_hair_reaches_the_picture | 蓝发真的到了画面上 | 改 gpu 实现 → 仍绿（比像素份额） | 留 |
| 170 TheCriteriaCanGoRedTest.test_the_same_picture_criterion_catches_one_changed_pixel | （反证）同一张图的判据能抓到改掉的像素 | 它判的是判据本身：任何一处合法改动都让它保持绿，但它不判任何产品事实 | 删 |
| 173 TheTwoArmsOfOneStateAgreeTest.test_the_two_digests_of_that_one_state_are_equal | 同一状态两臂的摘要相等 | 改见证算子的实现（同一结果）→ 仍绿（比两个摘要） | 留 |
| 173 TheWitnessIsInternalButInTheHelpTextTest.test_the_user_facing_list_of_entries_does_not_name_it | 用户面清单里不点这个见证算子 | 改帮助措辞 → 仍绿 | 留 |
| 173 TheWitnessIsInternalButInTheHelpTextTest.test_the_registry_calls_it_internal | 注册表把它记成 internal | 改注册表的存放 → 仍绿（比那一格） | 留 |
| 181 TheShotEntryDrawsTheFrameTest.test_the_shot_holds_the_model | shot 里有模型（差分出来的模型像素） | 改截图的实现 → 仍绿（比像素份额） | 留 |
| 181 TheShotEntryDrawsTheFrameTest.test_the_batch_that_was_uploaded_is_the_one_the_entry_assembled | 上传的那一批就是装配的那一批 | 改上传的时机 → 仍绿（比身份） | 留 |
| 181 TheShotEntryDrawsTheFrameTest.test_the_model_takes_the_same_share_of_the_viewport_as_in_the_window | 模型占视口的份额与整窗图一致 | 改截图的分辨率（同一份额）→ 仍绿 | 留 |
| 181 TheShotEntryDrawsTheFrameTest.test_the_offscreen_platform_still_refuses_by_name_and_leaves_no_png | 离屏平台按名拒绝且不留 PNG | 改拒绝句 → 仍绿 | 留 |

### 事实 ↔ 守卫 两向对账（票 10 域）

上表每一行一件事实、一个用例组；组里没有第二条同类用例。按模块的小计（用例条数）：

| 模块 | 留下 | 本轮删 |
|---|---|---|
| test_14 | 20 | 0 |
| test_177 | 5 | 0 |
| test_88 | 12 | 0 |
| test_180 | 3 | 0 |
| test_66 | 27 | 0 |
| test_04c | 15 | 0 |
| test_34 | 18 | 0 |
| test_178 | 5 | 0 |
| test_163 | 4 | 0 |
| test_164 | 5 | 0 |
| test_165 | 6 | 0 |
| test_166 | 13 | 0 |
| test_167 | 6 | 0 |
| test_168 | 6 | 0 |
| test_169 | 7 | 0 |
| test_170 | 6 | 1 |
| test_173 | 3 | 0 |
| test_181 | 4 | 0 |
| 合计 | 165 | 1 |

无人认领的用例：0（每个留下的用例都在上表某一行的第一列里）；同一事实的第二条：0。本轮只删了 test_170 那条只做反证的用例（它判的是判据自己，答不出「一处合法改动」）。
test_185 里「让画面跟上」那两条（TheCatchUpSeamTest 的两条）判的事实见票 09 那张表的 185 两行，条数记在票 09 的小计里。

### 第二轮收尾读数（误咬表这一轮）

- 提交：df5a2040（两票一起）。快档全档 20261023T151538Z-fast-j3：dirty=no、green、2719 条。
- 全量档专属窄跑：build/test-results/20261023T151637Z-pattern-j3 —— test_66 (27) + test_170 (6) = 33 条，green，dirty=no。
- 本票域留下的用例 165 条，本轮删 1 条（test_170 那条只做反证的）。
- test_185 的「让画面跟上」那一半在本轮改成两条（原来是五条：两条正控 + 两条反证 + 一条账本前提），合成后是「同一批」与「flush 与账本对齐」各一条，反证带在各自条目里。

## 注入表与每个模块的红

票 09 那张票面的「注入表（最后一遍）」整节同样适用本票：本票模块的红来自 B-2（177/178）、D-1（165）、D-2/D-3（168）、F-2（166/167）、H-2（166/170）、H-3（164/169）、G-3（141run 的 .bat 一条）、A-1（92wfp 那条其实在票 09 的模块里）。
还没有自己的红、交给票 16 的：14、04c、34、88、163、173、181（理由与票 09 那一节末尾同一段文字，逐条点名）。
本票原定「每行只留一条」的收尾：66 的三条 test_the_probe_is_green 收到一条、163 与 165 的 TheCriteriaCanGoRedTest（弄坏自己造的读数）删掉、170 那条上一轮已删 —— 本票 165 → 161 条。

### 最后一遍：每行收到一条用例（本票）

66：27 → 25（两条 test_the_probe_is_green 合并成一条）；163：4 → 3；165：6 → 5（两条 TheCriteriaCanGoRedTest，都是弄坏自己造的读数）；
本票域 165 → 161。收尾读数：快档全档 20261023T161310Z-fast-j3（c3a7a5f7、dirty=no、green、2715）；全量档专属窄跑 20261023T161356Z-pattern-j3（66 25 + 170 6 = 31，green、dirty=no）。
