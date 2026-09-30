# 05: 导出烘焙 VMD 走算子（与 CLI 逐字节对账）

**What to build:** `File → 导出烘焙 VMD` 真的做事：把**这个会话**的动作经**烘焙算子**塌陷成纯 FK 并写成 VMD；写出来的字节与 CLI 跑**同一条算子**得到的产物**逐字节相同**。

**Blocked by:** 03

**Status:** ready-for-agent

## 为什么

用户拿到包后点「导出烘焙 VMD」什么都不会发生（上一轮的病根）；票 01/02 让它暂时点名拒绝。而"导出"是本项目对外的**唯一**交付面（ADR-0010：**未经修改的 PMX + 一份烘焙 VMD**），它必须与 CLI 的那条路是**同一条**路 —— 不是"界面上再实现一遍"。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/app_session.{h,cpp}`（改） | 新命令 `export_baked_vmd(path)`：经**算子入口**跑烘焙（与 CLI 同一入口、同一参数语义），写盘用**既有**的写手 |
| `src/gui/shell.{h,cpp}`（改） | `mmdm_action_export_baked_vmd` 的 `ticket` 5 → 0（**只有这一格变**）；状态栏报产物路径与字节数 |
| `src/gui/main.cpp`（改） | 新 op `export-baked-vmd:<path>`（路径留空 = 走文件对话框，与票 02 同一个包装器） |
| `tests/test_63_export_baked_vmd.py`（新） | 正控 + 失败路径 + 两条反证 + 与 CLI 的逐字节对账 |
| `docs/build/qt-gui.md`（追加一节） | 导出的判据、与 CLI 的对账命令、不给什么（不写源 VMD、不写 .pmm） |

## 验收清单

- [ ] 导出前后：**源 VMD / 源 PMX 一个字节都不动**（判据：导出前后对它们的 sha256 相同）；产物只有一个 VMD。
- [ ] **与 CLI 逐字节相同**：同一模型 + 同一动作 + 同一 profile / substeps / 起始帧下，GUI 导出的 VMD 的 sha256 == CLI 那条命令产物的 sha256（票面贴两条命令与同一个 sha256）。
- [ ] 从**工程文件**打开的会话（动作内嵌）也能导出，且与"模型 + 动作"那条路在同一次输入下相同。
- [ ] 失败路径（用例）：没有会话 / 没有动作 / 目标目录不存在 / 路径是目录 / 路径被占用 ⇒ 全部**点名 + rc 非零 + 不留半个产物**（写盘失败**不许**留下半个文件）；被拒绝时源文件与源动作**逐位不变**。
- [ ] 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿），至少两条、共用同一个判据函数：
      A 让 GUI 走"未烘焙的 FK 直出"（跳过烘焙算子）⇒ 与 CLI 的字节对账红；
      B 让写盘失败被吞掉（返回 ok=1 但不写文件）⇒ 「产物必须存在且字节数非零」红。
- [ ] 契约：动作清单只有那一格从 5 变 0；`--smoke-test` 仍 `key widgets=13/13`；`--window-probe` 的"每条 trigger 恰好一行"继续；不许新增 skip。
- [ ] 真资产：miku（`.dsh/tda/miku.pmx`）+ lamb-long（`.dsh/lamb/lamb-long.vmd`）真的导出一次并与 CLI 产物对账（缺了**红**并给 bowlroll 取回命令，不 skip、不提交）。
- [ ] 全量 ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面贴原始行 + 计数账。

## 纪律

1. **ADR-0007**：GUI 的导出动作就是一个算子调用 —— 不许在 GUI 里另写一套烘焙。
2. **ADR-0010 / ADR-0004**：交付面只有"未经修改的 PMX + 一份烘焙 VMD"；烘焙 = 把模拟结果塌陷成**纯 FK**。GUI **从不**写源 VMD、**从不**写 .pmm。
3. **ADR-0006**：外部资产用相对路径引用。
4. 有源码改动就重新构建；日志仓库相对；时间轴/视口的账不许被本票改动（那是票 04 的）。

## 提示

- 算子的既有入口与烘焙语义：`src/bake/bake_operator.cpp`（票 06 的算子名冻结为 `bake`）、CLI 的 `mmdm bake …`；**唯一**的 VMD 编码器是 `eval/vmd_draft.h` 的 `reproduce_motion`（`TimelineSession::write_motion_bytes`）—— 先读清楚"烘焙算子写出来的那份"与它是什么关系，再决定写盘用哪一个，并在票面写清你用的是哪一个、为什么。
- 工程文件那条路：`src/gui/project_file.h` + `TimelineSession` 的 `save_project()` / `project_frame()`；用例参考 `tests/test_20_project_file.py`、`tests/test_60_file_actions.py`。
- 逐字节对账的既有做法：`tests/test_33_write_back.py`、`tests/test_10_whole_motion_fold.py`。
