# 10c2: 切换产品，删旧界面层与旧命令行层

**What to build:** 影子两枚（`src/cli_next` → `mmdm.exe`、`src/gui_next` → `mmdm_gui.exe`）接过产品的名字，旧 `src/gui` 与 `src/cli` 删掉；判据与桌基改指新那两枚；两枚前端共用一个 `schema` 与一个形状。

**Blocked by:** 10e2（`render_frame --device gpu` 回到影子前端）、10c1（已合并）

**Status:** ready-for-agent

## 切换

- [ ] 产品目标改指影子树：`mmdm.exe`、`mmdm_gui.exe` 由影子实现产出；影子临时名（`mmdm_next`、`mmdm_gui_next`）消失，**不留第二个名字**
- [ ] 旧 `src/gui`、`src/cli` 整个删除；`git grep 'gui/\|cli/' -- src` 只剩新层自己的文件夹
- [ ] 临时边清账：`mmdm_host_next → mmdm_operators/mmdm_session` 与本轮所有“借旧会话层”的边消失；产品链接行里 `mmdm_session`/`mmdm_operators` 不再出现（这是 11 的前半）
- [ ] **两枚前端一个 `schema`、一个形状**：`--api-json` 的 `schema` 字符串相同，`operators` 之外的节集合相同（`python_module`、`control_port` 两节在两枚里都存在）

## 界面层的两件事

- [ ] **Python 宿主接进 `gui_next`**：`mmdm_gui.exe python <script.py> [-- args...]` 与命令行**同一句法**——**删掉 `--script` 这个多余写法，不留双形式**。同时改调用点：`docs/build/portable.md`（2 处）、`tools/check_portable_window.py`、`tests/door_support.py`
- [ ] 5 份 `src/python_scripts/*.py` 在 `mmdm_gui.exe` 上全跑通（`gizmo_probe` 7 步、`gizmo_window` 10 步、`timeline_probe` 8 步；`close_window`/`save_project` 在离屏停于要人回答的对话框，**要报明这是产品的正确拒绝**，不是断）

## 重新定基线（这一节最要紧）

- [ ] `tools/door.py` 的开场顺序加“点名模型”那一步（10c1 报告 B1：`new_project → add_model → open_motion` 在“当前模型”那一格消失后走不通）
- [ ] 报告里**列出它改变了哪些测量的含义**（桌面基准、便携验收、判据），并给改动前后各一次读数——**这是一次重新定基线，不是一次修 bug**
- [ ] `test_232:305` 与 `test_233:124` 钉着旧措辞：**删掉**，或改成规格陈述（“拒绝时点名的目录必须出现在句子里”）；**不许**为让它们绿去改产品的句子
- [ ] 判据那一套改指新两枚后跑全绿：fast 134、full 196、判据 77 模块 579 例

## 判据

- [ ] 产品 `--api-json` = 72 条；`mmdm_gui --api-json` = 111 条；gui − cli = 39 条，名字与 10b4 报告的清单一致
- [ ] `--self-test` / `--smoke-test` 在**新**那两枚上绿（结构判据，不断像素、不断菜单文字）
- [ ] 同一枚 exe、同一输入、跑两次输出逐字节相同（字节一致承诺本身）
- [ ] 器械 `failures=0`；零兼容口、零转发头、旧目录零残留
- [ ] `mise run pack` 通过（便携包验收里那条“真的点一遍窗口”的路走新那枚）

## Comments

为什么 `--script` 要删而不是保留：**两枚前端，一句语法**——同一句话在两枚上都要成立。保留两种写法就是给用户两个都要记的名字，而按这一轮的规矩，“旧的脚本会断”不是留下兼容口的理由。

## F 便携验收那条“真的点一遍窗口”：重新定基线（技术负责 2026-11-13 裁决）

现状：`tools/check_portable_window.py` 的四条臂（`check_window_path`、`check_window_path_entry_name`、`check_catalog_rendering`、`packaged_actions`）读的是**旧 GUI 的窗口探针协议**（`[STEP] window op …`、`[VIEWPORT] …`、`[INFO] gui window probe`、`[I18N] … titles`、`[OK] window action …`），并靠 `$MMDM_FILE_DIALOG_ANSWERS` 给四个文件对话框注入答案。新窗口一样都没有。

裁决：**不重建那套协议，改判同一批事实**。理由：那条臂的**目的**是“包里的那枚 exe 点着菜单也能驱动会话”，而 `[STEP] window op` 与无头对话框答案是**旧实现的探针接口**（实现细节）；按“字节一致只在一份可执行文件之内”的同一条道理，迁移的不变量是目的，不是探针的拼法。

- [ ] **菜单接线**：从 `--api-json` 读菜单/动作表，逐条断言每个动作的目标算子都在 111 条里（**这条替代旧的 `[OK] window action` 行**）
- [ ] **行为**：用 `mmdm_gui.exe python <script.py>` 在**包里的那枚 exe** 上驱动菜单会落到的那些算子（导入 PMX、导入 VMD、擦洗、存工程 / 读工程、新建），断言每步 `ok`（**这条替代旧的 `[STEP] window op` 行**）
- [ ] **结构**：`--smoke-test`（18 个 objectName、4 个菜单条目数、`devices/targets/pipelines` 非零）
- [ ] **删掉** `$MMDM_FILE_DIALOG_ANSWERS` 那条无头对话框缝与它的四个臂：对话框是给人的，验收走“菜单会落到的那条算子”
- [ ] i18n：`[I18N] … titles` 行改成查 `i18n/catalog.tsv` 的键齐全（`menu.*` / `action.*`，两种语言），**不断渲染出来的文字**
- [ ] 报告里写清：这四条臂**改判了什么、判的是同一批事实的哪一部分**，并给改动前后各一次读数——**一次重新定基线，不是一次修 bug**

不许走的路：在 `gui_next` 里重写一套窗口探针协议（几百行，且是把旧实现的探针接口当规格带进新产品）。