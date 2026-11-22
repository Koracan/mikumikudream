# 07: MMD 工程的模型与相机进来

**What to build:** 第一个随包插件 `mmd_pmm`：File 菜单里一行（Import Motion 之后、隔一条分隔线），选 `.pmm`，读它的模型实例、相机轨与物理开关，用 `new_project` / `add_model` / `open_camera` / `switch_physics` 建成当前会话。导入后工程是未保存的、路径为空。缺的模型跳过并点名，`.pmd` 点名跳过。ADR 0005 里"只作未来的只读导入候选"改成现在时。

**Blocked by:** 01

**Status:** done

- [x] 真夹具 `.dsh/lamb/miku-lamb.pmm` 打开后实例数是 1，路径是它引用的那份 `miku.pmx`
- [x] 相机键数与首末帧跟文件里一致，物理开关一致
- [x] 导入后 `project_path` 为空、会话是脏的
- [x] 手拼的两模型 `.pmm` 得到两个实例，顺序与文件一致
- [x] 找不到的模型被跳过并点名；`.pmd` 被点名跳过而不是当成 PMX 读
- [x] 行文字由插件自己的 catalog 给出，objectName 按约定
- [x] ADR 0005 的那句更新

## 落地

读数（真夹具 `.dsh/lamb/miku-lamb.pmm`；`mise run build` 之后由 `mmdm.exe python` 直接跑 `plugins/mmd_pmm/importer.py`，测试在 `tests/test_123_the_pmm_project_becomes_the_scene.py`）：

- 头部 16×9、timeline 297、fov 30；`new_project(camera_aspect=16/9)` 之后存出来的 `viewport.camera_aspect` 是 1.7777778。
- 实例 1，`state.model_path` = `<repo>/.dsh/tda/miku.pmx`；`project_path` 空、`dirty` true、`max_key_frame` 7191、`physics` true（文件里 physics 字节是 2）。
- 夹具相机键 0：不调 `open_camera`，存出来的 `scene.camera_keys` 是 0。
- 手拼两模型：实例 2，存项目后两条 `reference` 解析回来正是文件里的两份 `.pmx`，顺序与文件一致。
- 手拼 0 / 2 个相机键：2 键那份存出 `frame` [3, 77]、`distance` -42、`fov` 41、`look_at` [1,2,3]、`ix` [10,20,30,40]；0 键那份 `camera_keys` 为空。
- 缺路径与 `.pmd`：实例 1，导入行点名 `models/not-here.pmx (no such file)` 与 `<dir>/stage.pmd (.pmd)`。
- 行（`tests/test_124_the_pmm_row_imports_from_the_file_menu.py`，真窗口 + 控制端口）：`mmdm_plugin_row_mmd_pmm_import_pmm` 在 File 菜单 `mmdm_action_import_vmd` 之后两格，中间一格是分隔线；en 文案 `Import MMD Project…`、zh `导入 MMD 工程…`，点击时 `open_path` 的 caption key 是插件自己的 `plugin.mmd_pmm.open.caption`，落地的会话是两个实例、路径空、脏。
- ADR 0005 那句改成现在时，并写明写 `.pmm` 永远不做。

决定：

- **锚点行是 `import_vmd`，不是 spec 示例里的 `import_motion`。** 实测 File 菜单的行名是 `import_pmx` / `import_vmd` / `open_project` / `save_project` / `export_baked_vmd` / `quit`（`src/gui/qml/ShellMenuBar.qml` 的 objectName 去掉 `mmdm_action_`），没有 `import_motion`；照 spec 写会让 `register` 抛 `the file menu has no row named 'import_motion'`，插件根本装不上。spec 作者 API 那段的示例名要跟着改。
- 解析器只认 v2 签名 `Polygon Movie maker 0002`（前 24 字节），随后整 30 字节一起跳过；模型段开头有一个字节的 model index（不属于 v2 body），漏了会从名字长度开始错位。
- 相机插值：`.pmm` 每通道 4 字节是 (x0,y0,x1,y1)（nanoem 的读法），VMD 每通道 4 字节是 (x1,x2,y1,y2)（`src/io/vmd_reader.cpp` 的 `camera_curve_of_block` 与 `src/io/vmd_file.cpp` 的写侧一致），所以写出时按 (x0,x1,y0,y1) 重排。实测存回工程后曲线与文件一致。
- 路径解析只两处：绝对路径当原样（要求确实在），否则按 `.pmm` 所在目录拼；两处都没有就点名跳过，不按文件名递归找。`.pmd` 先看后缀再点名，存在与否都算 `.pmd`，保证不会当 PMX 读。
- 相机 0 键不调 `open_camera`：场景里可能已经有相机轨，空 VMD 会把它们按住帧位移一遍。
- 音频（path / enabled）不在票 10 的清单里，不导入也不报数。
- 必要注释两条，都在 `importer.py`：一条说"MMD 没有中心骨骼这个标志，判断只能靠名字"，一条说"轨道是 previous 链走回某个 per-bone 初始键的那条规则"。代码本身看不出这两件事，所以留着。
