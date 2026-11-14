# 11b: 产品的链接行里不再出现旧库

**What to build:** 10c2 之后产品已经跑在新层上，但**两枚产品的链接行里仍有 `mmdm_operators.lib` 与 `mmdm_session.lib`**（实测：`mmdm.exe`、`mmdm_gui.exe`、`shadow_tree_runs.exe` 三条都带着它们）。这一票把这几个入口清掉，于是 11c 可以纯删除三个目录。

**Blocked by:** 11a

**Status:** ready-for-agent

## 实测：旧库是怎么进链接行的

| 入口 | 现状 | 处置 |
| --- | --- | --- |
| `src/fixtures/fixtures_operator.cpp/.h`、`operator_list.h`（68 行） | **旧注册表里的第二份 `generate_fixtures`**——新层 `operators_next/writing_family.cpp:296` 已经有同一台 | 删掉这三份；`mmdm_fixtures` 不再链 `mmdm_operators` |
| `src/registration/`（136 行，`mmdm_registration`） | 旧模块扫描（`MMDM_MODULE_LIBS`） | 新层用 `register_every_family()` 显式注册，这台不再需要：删目录与目标 |
| `src/runtime/version_text.cpp` | 一处 `#include "operators/registry.h"` | 改指新层，或把需要的那点东西搬过去 |
| `host_next::AppSessionHost`、`HostSessionLender` | 仍编译进 `mmdm_host_next`，无产品入口（10c2 报告第十节） | 删；于是 `host_next → mmdm_operators/mmdm_session` 两条边消失 |
| `operators_next → mmdm_session` | 临时边 | 上面删完之后这条也断 |
| `session::app_picture`、`FileDialogAnswers` | 只被上面那些死代码用 | 随它们消失 |

## 判据（全机读）

- [ ] **两枚产品的 `LINK_LIBRARIES` 里没有** `mmdm_operators.lib`、`mmdm_session.lib`、`mmdm_render.lib`、`mmdm_registration.lib`（贴两条原文）
- [ ] （**判据 2 已移给 11c**：实测 `session/file_dialogs.h` 定义 `FileDialogAnswers`、`app_session.h` 反向 include 新层的 `app_picture`，且 `AppViewport` 等三个类型在旧层有活读者——删它们必须动旧三目录）
- [ ] `git grep -n 'mmdm_operators\b\|mmdm_session\b' -- "*/CMakeLists.txt" CMakeLists.txt` 只剩 `src/session/`、`src/operators/`、`src/render/` 自己那几行（**它们 11c 才删**）
- [ ] `--api-json` 72 / 111 **与改动前逐字节相同**（同一枚 exe、同一输入；这是字节一致承诺本身）
- [ ] 器械 `steps=483 failures=0`；fast 134；**self-test 383**；full 196；`mise run pack` 绿
- [ ] 旧三个目录**一个字都没改**（11c 才删）

## Comments

为什么这一票不能顺手删目录：删目录是“一眼能审成只删不改”的动作，而这一票是**搬家 + 断边**。两者混在一条提交里，审阅者要同时判两件事。
