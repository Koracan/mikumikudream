# 10a: 三份值搬进新会话层

**What to build:** 值搬进它们该住的那一层。今天 `View`/`EditData`/`EditStack` 与它们的写门住在 `src/session/`（旧会话层的目录），而新会话层 `src/session_next/` 只能**借**它们——票 04 记下的那条临时边 `mmdm_session_next → mmdm_session` 就是为这件事留的。这一票把值搬过去，那条边消失。

**Blocked by:** 无（09b 已落，`View` 的格子齐了）

**Status:** ready-for-agent

- [ ] `view.*`、`view_write.*`、`undo.*`、`session_state.*`、`selection.*`、`gesture_override.h`（约 2.4k 行）搬进 `src/session_next/`，命名空间仍是 `mmdm::session`
- [ ] `mmdm_session_next` 不再链 `mmdm_session`（贴 `ninja -t commands` 的结论）
- [ ] 旧的 `src/session/` 里那些文件删掉；旧会话层的其余部分（`app_session*`、`timeline*`、`gizmo_session*`）**这一票不动**
- [ ] 全档 build 绿、旧产品两个 exe 的 sha256 **逐字不变**（旧层还在用它自己的那份，见 Comments）
- [ ] 器械 `steps` 与 `failures` 逐字不变

## Comments

难点只有一个：**旧层也在这几个文件上**（`app_session*` 用 `EditData`、`timeline*` 用 `View`）。搬 = 把文件移过去 + 让旧层从新目录包含。**不许**造第二份值、不许留转发头。若旧层的 `#include "session/view.h"` 需要改，那就改——旧层这一轮允许被“搬走文件”这种手术碰到，但**行为一个字都不许变**（判据就是两个 exe 的 sha256 逐字不变）。

值里那条“身份不含手势”的裁决**不在这一票里改**（`View::compute()` 与 `compute_picture_key()` 保持原样），它属于票 11 之后的独立决定。
