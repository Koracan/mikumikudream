# 收尾：GUI 编辑手感对齐这一批（2026-10-25）

十一张票全部 resolved 且合并进 `main`；这是一次性的收尾记录，读数文件是证据，票面 Comments 是逐票的细节。

## 读数

| 跑法 | 树 | 结果 |
|---|---|---|
| `--tier full -j 14` | `b47be939`（dirty=no，exe-sha256 `6611ba01…`） | **1834 例 / 0 红 / 0 错 / 0 跳 / 0 未知**，234.5 s，252 个模块 |
| `--tier self-test -j 14` | `ae356c64`（dirty=yes：票 08 的注释还没提交） | **319 例 / 0 红** |
| 基线（对照臂） | `b4807442` | 1720 例 / 0 红（`build/test-results/20261024T205608Z-full-j14.txt`） |

- 全量档读数：`build/test-results/20261025T101853Z-full-j14.txt`
- 自检档读数：`build/test-results/20261025T101308Z-self-test-j14.txt`
- 对账：`mise run readings -- compare build/test-results/20261024T205608Z-full-j14.txt build/test-results/20261025T101853Z-full-j14.txt`
  - `counts: a[passed=1720 …] -> b[passed=1834 …]`，两侧都零红零跳。
  - `1709 case(s) identical and folded; 11 case(s) only in a; 125 only in b`。

### 只在基线里出现的 11 条（都是被改形/换名的同一件事实，各有 b 侧对家）

| 基线（a） | 现在（b） |
|---|---|
| `test_160…test_A_a_drag_on_a_handle_writes_one_translation_key` | `…test_A_a_drag_on_a_handle_holds_a_candidate_and_the_return_writes_it` |
| `test_160…test_C_g_and_r_start_a_modal_drag_that_writes_on_confirm` | `…test_C_g_and_r_start_a_modal_drag_that_writes_on_the_return` |
| `test_160…test_D_escape_cancels_the_modal_drag` | `…test_D_escape_drops_the_candidate_and_writes_nothing` |
| `test_189…test_each_family_is_drawn_on_its_own_bones_pixel` | `…test_each_marker_that_stands_alone_is_drawn_on_its_own_bones_pixel` |
| `test_189…test_the_joints_the_links_the_ik_target_and_the_selected_bone_are_drawn` | `…test_the_joints_the_ik_target_and_the_selected_bone_are_drawn` |
| `test_192…test_the_replay_happens_once_at_the_release_and_never_on_a_frame` | `…test_the_replay_happens_once_at_the_return_and_never_on_a_frame` |
| `test_192…test_the_picture_follows_every_dragged_frame` | `…test_the_picture_follows_every_dragged_frame_and_the_return_writes_what_you_saw` |
| `test_192…test_the_undo_stack_grows_once_at_the_release_and_never_on_a_frame` | `…test_the_undo_stack_grows_once_at_the_return_and_never_on_a_frame` |
| `test_194…test_the_default_filter_keeps_the_rows_with_keys_and_the_selected_one` | `…test_the_default_filter_keeps_the_rows_the_structure_view_has_selected` |
| `test_196…test_the_second_click_puts_it_back_to_zero` | `…test_the_second_press_of_c_puts_it_back_to_zero` |
| `test_33…test_a_drag_still_lands_through_the_same_seam` | `…test_a_drag_and_the_return_still_land_through_the_same_seam` |

## 对外报出来的那一份

- `mmdm.api` `/12` → `/13`：一格键名（`gesture_bone` → `gesture_bones`）、一格取值与它缺省（`time_display` 的 `filter` 从两档变三档，缺省 `with_keys` → `selected`）是换号的理由；另加了几格读数与两条 `Internal` 名字（`structure_display`、`divider`）。补记写在 `docs/adr/0041`，索引那一行也改了。
- `mmdm.control` 停在 `/7`：端口收的请求、信封字段、`params` 的种类、限额与协议号一格没动。

## 射程外逐条核（在仓库里的现状）

| spec 的 Out of Scope | 现状 |
|---|---|
| 框选 / 跨模型多选 | 无：`src/` 里没有 rubber-band / marquee 那一族 |
| 旋转绕公共枢轴 | 无：每组各绕自己的关节，没有"组的枢轴"这个概念 |
| 双击列宽自适应 | 无：`structure_view` 里没有 `resizeColumnToContents` / `ResizeToContents` |
| 停靠面板布局持久化 | 无：`src/gui` 里没有 `saveState` / `restoreState` / `saveGeometry` |
| 两份会话状态渲染合并 | 仍是两份（`describe_state` 与那条状态行各一处），本批只加了两格 |
| MMD 那种"登録把所有带标记的骨写掉" | 无：只写选中的那一组，没有登録标记这个概念 |
| 属性面板数值输入的落笔规则 | `src/gui/properties_panel.{h,cpp}` 相对批前一个字节没动 |
| 刻度条上按住左键拖来平移 | `time_view` 的鼠标处理相对批前一个字节没动（跟随是自动的，不是拖的） |
| 状态行的中文标签 | 仍然 `name=value`；`i18n/catalog.tsv` 里没有那四格的标签行 |
| 记时与每拍占用 | `benchmarks/` 相对批前一个字节没动 |

## 收尾时由集成方补的三处

1. `--bones` 的参数说明（`src/render/render_frame_declaration.cpp`、`src/session/session_decls.cpp`）：还写着"每个关节一个十字加父子连线"，改成画圆圈/画方框、父子不连线的实际形状。
2. 时间视图控件表那一行（`src/gui/timeline_cli.cpp`）：还写着"行过滤开关（全部行 / 选中行与有键的行）"，改成点名三个按钮各自叫什么。
3. `tests/test_212` 自己算 sha256 的那一行登记成 `tools/check_sha256_implementations.py` 的豁免（一处、带理由）：那一行守在窗口程序嵌入解释器里跑的脚本中，`tools/hashing.py` 在那里 import 不到。自检档先前因此一红（`20261025T100752Z-self-test-j14.txt`），登记之后 `20261025T101308Z-self-test-j14.txt` 全绿。

## 工作树与分支

收尾后 `git worktree list` 只剩主检出，`gui-parity/*` 分支全部删除（合并完一棵删一棵）。

## 逐票记账

每张票的"先红后绿"命令与读数、按设计就地改新期望的判据、以及它自己声明的"判不了什么"，都写在 `.scratch/gui-editing-parity/issues/<票号>-*.md` 的 `## Comments` 里；这份收尾只记跨票的那几件。
