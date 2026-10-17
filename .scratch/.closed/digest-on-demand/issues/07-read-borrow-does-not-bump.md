# 07: 求摘要那次借用不许算“数据可能变了”（读借用不涨版本号）

**What to build:** 点名要摘要是一条**只读**请求，但它今天借场景走的是 `scene_for_write_back()`（`src/gui/digest_sources.cpp` 的 `named_edit_data_digest`、`src/gui/app_session.cpp` 的 `digest_command`、`src/gui/control_port.cpp` 的 `run_operator` invoke 支）—— 那一扇门自己会 `note_edit_data_may_have_changed()`（"拿到可变引用 = 这份数据可能变"）。于是**读一次摘要，编辑版本号就涨**，而身份跟着变：`TimelineFrameSample::edit_identity` 的 `edit_version` 那一格（dump 每一条请求的读数、面板那一行、缓存条目）**只因为"中途有没有人求过摘要"而不同** —— 同一份输入、同一次真跑，读数不一样。票 03 在 `tests/test_107` 撞到的就是它（那条判据的内容那一半已改读点名要出来的 64 位，产品侧一个字没动）。

**修法（推荐）**：把"这个前端有没有会话"与"给不给可变引用"分开：**读借用不涨版本号**，写的人照旧走 `scene_for_write_back()`。形状建议（实现者可以选别的，但要在票面写清为什么）：
* 交互上下文里多一格**只读**的会话视图（例如 `const Scene*`），"要一个会话"那条 poll 认它；读类算子只拿得到它（结构上写不了）；
* 宿主按**算子声明**决定借哪一份（算子已经声明了 `writes_edit_data`：写的人借可变那份、不写的人借只读那份）；
* `kNeedsSession` 那条具名拒绝的文本与 `--api-json` 的 `context_requirements` 口径照旧。

**Blocked by:** 02, 03

**Status:** landed

- [ ] 求摘要（**算子入口**与 **`digest` 会话命令**两条路各一次）前后：`edit_version` 一格**不动**（贴原始读数：timeline dump 每一条请求的 `edit_identity`、面板那一行、以及 `test_15` 那条"一次 scrub 里 `edit_version` 不变"的判据仍绿）。
- [ ] 反证：真的改了值的那一次编辑之后 `edit_version` 必须涨（把编辑那一下的记账摘掉 ⇒ 判据红并点名），即"读不动、写照旧动"两个方向都被守住。
- [ ] 算子面照旧：`test_27` 的算子名录、`test_32` 的 `want_poll`/`want_editors`、具名拒绝与 `--api-json` 的声明仍绿（**期望值不许放松**）。
- [ ] 票 01/02/03 的契约一个字不动：默认路径 `edit_digest calls == 0`、`session evidence` 无摘要格、帧缓存与面板那一格是身份、常驻那一拍 0 字节喂哈希。
- [ ] `mise run build` + `mise run test --no-build` 快档全绿（贴结果文件路径），改写过的判据要带正控 + 反证。

## 备注

- 这一票**不是**"让求摘要变快"，也不是改摘要的值：它只把"读"与"可能写"这两件事在类型上分开。
- 别把 `note_edit_data_may_have_changed()` 从写的那条路上摘掉：漏记一次 = 拿旧数据的答案冒充这一份的答案。

## Comments

- 落地：分支 `feat/dod-07-read-borrow-does-not-bump`（`f33dc61`，rebase 后 `9c42986`），已 fast-forward 进 main。
- 形状：`InteractionContext` 分成 `scene`（可变借用）/ `scene_read`（const 视图），图那一半同一种分法；借哪一份由**算子自己的声明** `Operator::writes_edit_data` 决定（新文件 `src/gui/session_borrow.{h,cpp}`），写的人那两笔记账一个字没摘；`registry.cpp` 的 poll 改成"两格任一非空即算有"，具名拒绝文本一字未动。
- 复核（tech lead，自己跑的 `timeline_dump`，不是复述它的自测）：
  - 干净那一跑（这一跑自己点名了两次编辑数据摘要）：三条请求 `edit_version=1` **逐字相同**，`edit_before == edit_after = 922f2b9c…`、`edit_unchanged=True` ⇒ **读不动**。
  - 对照（`MMDM_TIMELINE_WRITE_EDIT=1` 真写了一次）：`edit_version` 1 → 2、点名摘要 `922f2b9c…` → `55a58d0b…` ⇒ **写照旧动**。
  - main 上点名判据 82/82 绿（`test_107` / `test_15` / `test_104` / `test_121` / `test_27`，`build/test-results/20261011T140346Z-pattern-j8.txt`）。
- `test_107` 把票 03 拿掉的那一半**加回**：身份那一格与点名要出来的内容摘要在同一批读数上一起判，并新增"真编辑必须让身份涨"与两个方向的反证臂。
