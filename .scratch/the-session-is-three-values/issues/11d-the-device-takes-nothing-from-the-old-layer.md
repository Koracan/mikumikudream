# 11d: 设备那一侧不再从旧层拿两个类型

**What to build:** `src/gpu_render` 仍 include 旧层两个头，而它编进 `mmdm_gui`：

| 旧头 | 文件 | 用什么 |
| --- | --- | --- |
| `session/offscreen_session.h` | `src/gpu_render/offscreen_frame.h:7` | `OffscreenFrame` 继承 `session::OffscreenSession` |
| `session/app_session.h` | `src/gpu_render/render_core.h:9` | `session::UploadFacts`（定义在 `app_session.h:192`） |

11c 要能被审成“纯删除”，所以这两个类型必须先有家。

**Blocked by:** 11b

**Status:** ready-for-agent

- [ ] `UploadFacts` 搬进 `operators_next`（它是“这一拍上传了什么”的值，住渲染那一层说不通）
- [ ] `OffscreenSession` 找一个家：`gpu_render` 自己（它就是设备生命周期）或 `host_next`（它是这一跑的东西）——**选哪个要说明理由**
- [ ] 搬法照 11a：接口逐字不改，旧层只做改名
- [ ] `git grep -n '#include "session/\|#include "operators/\|#include "render/' -- src/gpu_render` **为空**
- [ ] `--api-json` 72 / 111 与改动前**逐字节相同**；`--smoke-test` 的 `devices/targets/pipelines` 那一行仍是真的（`--picture` 画得出 PNG）
- [ ] 器械 `failures=0`；fast 134；**self-test 383**；full 196；pack 绿
- [ ] 旧三个目录**一个字都没改**

## Comments

为什么单独立票：这不是“清链接”，是“搬家”，跟 11a 同一个形状；混进 11c 会把纯删除毁掉。
