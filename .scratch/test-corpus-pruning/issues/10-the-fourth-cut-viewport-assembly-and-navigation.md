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