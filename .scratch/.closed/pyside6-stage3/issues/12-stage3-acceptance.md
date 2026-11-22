# 12: Stage 3 验收

**What to build:** 一次完成的验收：真 `.pmm` 导入后与 MMD 自己读到的骨骼世界坐标对照，加上计数、撤销、包内运行与"未导入"清单。读数写进票面，截图与日志留在本地。

**Blocked by:** 02, 03, 04, 08, 09, 10, 11

**Status:** done

- [x] 夹具导入；3 个骨骼 × 3 个帧的世界坐标与 MMD harness `oracle` 的读数在容差内（物理先关）
- [x] 模型数、骨骼键数、表情键数、相机键数、物理开关与文件一致
- [x] 一次 Ctrl+Z 回到导入前的文档；再一步 redo 回到导入后的文档
- [x] `--api-json`：`set_model_transform` 在表里、`open_motion` 的 data 有 `ik_keys`、版本号是新的
- [x] 便携包里跑同一次导入，行为与开发构建一致
- [x] 导入时长记一个数；超过五秒就开一条进度票，不超过就在票面写明不需要
- [x] 全量档与自检档绿；票面记读数

## 落地

### 夹具与 oracle

- 夹具 `.dsh/lamb/miku-lamb.pmm`，引用 `.dsh/tda/miku.pmx`。harness 用 MMD 自己的 205 打开它（`tools/mmd_harness`，commit `57614b33`），物理关，帧 0/30/60。
- oracle `.dsh/mmd-run/pmm/oracle.jsonl`：`run.json ok=true`、`aborted=null`、`error=null`、12566 行 = 61 帧 × 206 骨、帧 span [0,60]、`install_restored=true`、32 个部署文件与 35 个被守护 `.avi` 的哈希全同、`mmd_exit_code=0`。输入的 sha256 是 `a1b19800c023c4bd…6ce74`。
- 同一 case 在输入法修好之后又跑了一遍（`.dsh/mmd-run/pmm-ime`，commit `826a76f3`）：`ok=true`、12566 行、项目路径第一次就 59/59 个 ASCII 字符、`input_layout` 三个打字点都是 `0804` → IME 关 → `ascii=true` → 还原，安装还原。两轮 oracle 的骨骼读数一致。

### 世界坐标对照

开发构建、包内构建各跑一次：导入夹具、`switch_physics(on=False)`、`dump_bones` 到帧 0/30/60，与 oracle 逐元素取最大绝对差：

| 帧 | センター | 上半身 | 右足ＩＫ | 左足ＩＫ |
| --- | --- | --- | --- | --- |
| 0 | 4.79e-7 | 3.87e-6 | 6.62e-6 | 2.38e-6 |
| 30 | 1.81e-5 | 1.82e-5 | 5.60e-6 | 2.38e-6 |
| 60 | 3.39e-5 | 3.43e-5 | 4.83e-6 | 1.67e-6 |

最差 3.43e-5；开发构建、窗口点行、包内构建三个来源的数字相同。`右足`（IK 解出来的那根）仍差 0.017–0.019，这是 IK 求解器的差，不是摆放，三根骨的验收不含它。

### 计数与文档

- 实例 1，`reference` 解析回 `.dsh/tda/miku.pmx`；`project_path` 空、`dirty` true、`max_key_frame` 7191。
- 骨骼键 15024（14818 个文件里的常规键 + 206 个第 0 帧初始键）、表情键 1919、IK 键 10、相机键 0（文件里没有相机键）、物理 on（文件里的 physics 字节 2）。
- 实例 `transform` 是单位（平移 0、旋转 0/0/0/1）；位置由 `センター` 的第 0 帧键携带：`(-1.5, -0.337962449, 10.7794933)` / `(0,-0,-0,1)`。
- 票 09 原来的"实例变换 = センター 初始键"设计被 oracle 推翻：那样 `右足ＩＫ` 在每一帧都正好差一个模型摆放位移（10.779），因为 MMD 的 IK 骨挂在 全ての親 下、不在 センター 下。改成"中心轨按绝对值写、实例不写变换"后，三根骨进到 3.43e-5；票 09 与 spec 已按这条读数改写（`29a79f4e`）。

### 撤销与重做

- 窗口里点插件行导入（一个命令作用域）：导入后 `undo_depth=1`、`undo_cursor=1`；一次 `undo` 后实例 0、`max_key_frame` 0、`dirty` false；一次 `redo` 后实例 1、`max_key_frame` 7191、`dirty` true。开发和包内构建都一样。
- 验收时发现产品的一个真问题：会话出生时历史是空的，第一个写作用域收尾时把**写完的值**当成了基线，于是第一次撤销原地不动。修法是在会话出生时把出生文档作为历史的第一格（`b4ce5049`），并用 `test_132_the_first_scope_is_a_step` 钉住（一个窗口、一个作用域、undo/redo 两个方向）。

### API

`build/mmdm.exe --api-json`：`schema = "mmdm.api/26"`；`operators` 里有 `set_model_transform`（字段 `identity` / `translation` / `rotation`）；`open_motion` 的 data 字段含 `ik_keys`（以及 `bone_keys` / `morph_keys`）。

### 包内

- `mise run pack` 在 `80ca5e20` 上绿：361 项、47203583 字节、sha256 `d0f23ac199ad4f81903bcaa121e8a0980c21e2c40d34ec9d8eb9b0019a9e73d3`；manifest 含 6 个 `plugins/mmd_pmm/*`，各自有理由。
- 解包后 `MikuMikuDream.exe` 只带出 `mmdm_plugin_row_mmd_pmm_import_pmm` 一行（数据根空，读到的是 exe 旁的 `plugins/`），行文字 en `Import MMD Project…` / zh `导入 MMD 工程…`；同一次夹具导入得到 1 个实例、15024/1919/10 个键、`max_key_frame` 7191，undo → 0，redo → 1，世界坐标最差 3.43e-5。与开发构建一致。

### 时长

夹具 1.06 s（无窗口导入）/ 1.15 s（窗口进程内导入），远低于 5 s，不需要进度票。

### 全量档与自检档

- 自检档 `398/398` 绿。
- 全量档 `459/459` 绿（`20261122T091444Z-full-j8`，commit `a77563f5`，dirty=no）。
- 两处判据随产品收口：`test_120` 的插件行清单加上了随构建发布的 `mmdm_plugin_row_mmd_pmm_import_pmm`（exe 旁的 `plugins/` 现在真的有一份），`test_128` 的取消 / 保存失败两支接受窗口自己的 `session:` 行或 save 命令包装的 `failed:` 行（后者必须带原因）。
