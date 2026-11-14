# 10h: `EditData` 上浮到 `session`

**What to build:** `EditData` 今天住在 `src/core/`——那是迁移期的妥协（当时旧层与新层都要够到它，只有 core 是共同下层）。**它是一份值，属于会话那一层。** 把 `core/edit_data.{h,cpp}` 与 `core/edit_data_write.{h,cpp}` 搬进 `src/session/`。

**Blocked by:** 10g（先改名，搬家的目的地才是 `src/session`）

**Status:** ready-for-agent

- [ ] 四个文件搬进 `src/session/`；28 处 include 点改指 `session/edit_data.h` 等
- [ ] `git grep -n 'core/edit_data' -- src tests` **为空**
- [ ] **core 自己不用它**：`git grep -ln 'EditData' -- src/core` 为空（这是能上浮的唯一条件；先量，若 core 里还有别的文件用它，**停下来告诉我**）
- [ ] 搬法照 11a：**接口逐字不改**（纯改名，不重写类体）
- [ ] `--api-json` 72 / 111 与改动前**逐字节相同**；器械 `failures=0`；fast 134；**self-test 383**；full 196；pack 绿
- [ ] 同一枚 exe 同输入两次输出逐字节相同

## Comments

为什么它不该在 core：`core` 是“谁都能用、谁都不许依赖别人”的最底层。`EditData` 是**会话的三份值之一**，它上面有 `EditDelta`、有落地点、有写门——它住 core，等于让最底层替会话层保管一份会话的值。
