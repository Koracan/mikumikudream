# 11c: 删掉旧三层（纯删除）

**What to build:** 纯删除：`src/session/`、`src/operators/`、`src/render/`，连同 `mmdm_session`、`mmdm_operators`、`mmdm_render` 三个目标与 `CMakeLists.txt` 里指向它们的行。

**Blocked by:** 11b、11d、**11e**（`src/eval/motion_edit.h` 仍 include `core/__TO_REMOVE_operator_call.h` 与 `operators/operator_call.h`——那是三个旧目录之外唯一还在 include 旧层的地方）

**Status:** ready-for-agent

- [ ] 三个目录不存在；三个目标不在构建图里
- [ ] `git grep -n 'mmdm_operators\b\|mmdm_session\b\|mmdm_render\b' -- "*/CMakeLists.txt" CMakeLists.txt` **为空**
- [ ] `git grep -n '#include "session/\|#include "operators/\|#include "render/' -- src` **为空**（11a 已经做到，这里只确认没回潮）
- [ ] `git grep -n 'vec3_text\|float_text' -- src/session` 无意义了（目录没了），但确认 `src/io/text_spelling.*` 仍是唯一一份
- [ ] 三档绿（fast 134 / self-test 383 / full 196）、器械 `failures=0`、`mise run pack` 绿、`--api-json` 72 / 111 与删除前**逐字节相同**（产品一个字节都不该因为删死代码而变）
- [ ] 删除**不改任何一行活代码的行为**：这一票的 diff 里除了删除与 CMake 行，没有第三样东西

## Comments

判据最后一条是这一票的灵魂：**纯删除的审阅成本最低，因为它只需要回答“这些还有没有人要”。** 一旦混进一行改动，那个问题就变成两个。

## 顶部 `CMakeLists.txt` 的实测（技术负责量的）

要删的四行 `add_subdirectory` 与它们上面那几条注释：

```
add_subdirectory(src/operators)      # 第 57 行
add_subdirectory(src/session)        # 第 62 行，连同上面那段“票 01（clihost）”注释
add_subdirectory(src/render)         # 第 72 行，连同“渲染那一侧”那段
```

（`src/registration` **不在这一票**：11b 已经删了它的目录、目标与那行 `add_subdirectory`——我上一版的清单把这一行记错了。）

另外：`src/session_next`/`src/operators_next`/`src/host_next` 上面那段注释写着「另两层没有产品读者」——
**那句话现在是假的**（它们就是产品）。删旧行的同时把那段改成事实。

这属于“删死代码的上下文”，不算改行为；但**要在报告里单独点出来**，否则审阅者会以为混进了改动。

- [ ] `git grep -n '#include "session/\|#include "operators/\|#include "render/' -- src` **为空**（含 `src/gpu_render`——由 11d 保证）