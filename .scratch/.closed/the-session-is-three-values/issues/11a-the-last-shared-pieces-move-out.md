# 11a: 新层最后一次从旧层拿东西（把最后 20 个头搬出去）

**What to build:** 切换之后（10c2），新层仍然 include 旧层的 20 个头、共 33 个文件。票 11b 要**纯删除**旧目录，所以先把这些拿干净：该搬的搬进新层，该杀的杀。

**Blocked by:** 10c2、10c3

**Status:** ready-for-agent

## 实测清单（main 67ab4c3c 之后量得，开工前重跑一遍确认）

| 旧头 | 引用数 | 处置 |
| --- | --- | --- |
| `session/scene_camera.h` | 8 | 搬进 `operators_next`（它是求值/相机的值类型） |
| `session/model_assets.h` | 8 | 搬进 `operators_next`（模型格与资产引用） |
| `session/gizmo.h` | 7 | 搬进 `operators_next`（手柄几何与拾取用的类型） |
| `session/row_model.h` | 5 | 搬进 `operators_next`（行模型已在 09a 落过一格） |
| `session/phase_ledger.h` | 4 | **杀**：新视口不记相位账（10e 已裁） |
| `session/bone_overlay.h` | 4 | 搬进 `operators_next`（叠加层事实随 10e 已进 `picture`） |
| `session/app_state.h` | 3 | **杀**：三份值取代了它 |
| `session/app_session.h` | 3 | **杀**：只有 `AppSessionHost` 还在用，11b 删它 |
| `operators/registry.h` | 3 | **杀**：新层有自己的 `registry.h` |
| `session/world_key.h` | 2 | 搬进 `operators_next`（世界那把键） |
| `session/project_file.h` | 2 | 搬进 `operators_next`（存/读工程） |
| `session/offscreen_session.h` | 2 | **杀**：10e2 已让设备由前端持有 |
| `session/frame_cells.h` | 2 | 搬进 `operators_next` |
| `session/world_start.h`、`screenshot_limits.h`、`session_borrow.h`、`model_usage_cells.h`、`edit_seam.h`、`asset_cache.h` | 各 1 | 前两个搬、后四个**杀**（借条/缝/缓存都没了） |
| `operators/session_decls.h` | 1 | **杀** |

## 判据

- [ ] `git grep -l '#include "session/\|#include "operators/\|#include "render/' -- src/session_next src/operators_next src/host_next src/gui src/cli` **为空**
- [ ] 搬过去的类型**接口逐字不改**（只是换文件夹与命名空间）；行为不变由读数证：器械 `failures=0`、fast 134、full 196、`--api-json` 72/111 与切换后逐字节相同
- [ ] 杀掉的那些：报告里逐条写“它原来给谁用、现在谁接替了它”
- [ ] 旧 `src/session`/`src/operators`/`src/render` **一个字都不改**（11b 才删）

## Comments

为什么分 11a/11b：11b 要能被一眼审阅成“只删不改”。混进搬迁，审阅者就得同时判两件事。
