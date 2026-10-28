# 收尾：GUI 编辑手感对齐的第二轮（反馈这一批，2026-10-25）

九张票全部 resolved 并合进 `main`。这一批是"上一批落地之后真用起来"的五条反馈，加上它们引出的四条判据收敛。

## 读数

| 跑法 | 树 | 结果 |
|---|---|---|
| `--tier full -j 14` | `f55befb6`（dirty=no，exe-sha256 `be9cfbf5…`） | **1881 例 / 0 红 / 0 错 / 0 跳 / 0 未知**，323.0 s |
| `--tier self-test -j 14` | 同一棵树 | **318 例 / 0 红** |
| 上一批的收尾读数（对照） | `38d45305` | 1834 例 / 0 红（`build/test-results/20261025T101853Z-full-j14.txt`） |

- 全量读数：`build/test-results/20261025T154357Z-full-j14.txt`
- 自检读数：`build/test-results/20261025T154616Z-self-test-j14.txt`
- 对照：`mise run readings -- compare build/test-results/20261025T101853Z-full-j14.txt build/test-results/20261025T154357Z-full-j14.txt`
  - `1825 case(s) identical and folded; 9 case(s) only in a; 56 only in b`，两侧都零红零跳。

### 只在上一批读数里出现的 9 条（逐条交代）

| 上一批（a） | 现在 |
|---|---|
| `test_16…test_ignore_bounds_injection_is_caught_and_named` | 改名成 `…test_ignore_marker_injection_is_caught_and_named`：拾取不再有包围盒那一路，注入换成"丢掉标记形状、只留圆心像素" |
| `test_201…test_B_the_status_line_names_how_many_bones_wait_and_the_two_keys` | 改形：状态行不再拼散文，改读 `candidate_poses` 那一格并断言散文不在 |
| `test_203…test_H_the_status_line_says_how_many_bones_this_drag_moved` | 同上（按脚本位置读 `candidate_poses` 的 0/1/0/3/0） |
| `test_210…TheStatusLineSaysFourCellsTest` 的五条 | 合并成"点名的那几格跟着会话走"一族：不数格数、不逐字比整行（见下） |
| `test_68…test_the_event_loop_turned_during_the_fixture_export` | **删**（负载相关，见下） |
| `test_98…test_it_writes_a_png_the_size_of_that_window` | **删**（骑在端口的 1000 ms 客户端闸上，见下） |

## 五条反馈各自落成了什么

1. **结构视图整组可见 + 缩进**：控件改走自己的 selection（整组都画成选中，主选中是当前行且字重再重一格）；一级缩进 20 px → **6 px**（模型/组/骨 行实测 6/12/18）。读数多 `selected_rows` / `selected_row_identities` / `main_mark_rows` / `main_mark_identity` / `indentation` / `row_indents`。
2. **时间视图整组高亮**：行名一列按"选中 / 主选中"两档画，画与读数共用一处判定；读数与结构视图同形（另加 `selected_identities`）；行集合、行序、身份、菱形、点击、滚动一格没动。
3. **视口整组变色**：叠加层收"整组 + 主选中"，整组用"选中"那一档（半径 0.6 / 普通 0.4），主选中再大一圈（1.0）；上传账多 `bone_overlay_selected_bones` / `bone_overlay_selected_bone`。
4. **点哪个标记就选哪根骨**：拾取只判**画出来的那个标记**（`src/cpu_render/bone_marker.h` 是位置、半径与轮廓的唯一来源，画与拾读同一处），影响范围的包围盒那一路整条退场；重叠时"选中那根变大的圈不抢别人自己圈里的像素"，其余按相机深度取近。用户报的"点空白选中大腿骨"因此不再可能：点空就是没选中（并清空整组）。
5. **状态行说 `candidate_poses=n`**：会话状态多一格 `candidate_poses`（整数，从 `gesture_bones` 数出来），状态行从四格变五格，散文两句（含 `this drag moved N bones`）不再进状态行。

## 四条判据收敛（按新的 `docs/agents/test-disciplines.md`）

- **§0.2 负载相关的不留**：删了 `test_68` 的"导出时泵真的转过"（它落的判是两条墙钟比值，分母里装着泵看不见的那一段）与 `test_98` 的"真窗口写 PNG"（它骑在端口自己的 1000 ms 客户端投递闸上）。两条都写清了**少了哪一面覆盖**：
  - 泵：丢的是"界面线程真的回到过 Qt 事件循环"（拦"烘焙回到 UI 线程同步跑"）；"进度是流出来的"仍由取消那条判，"产品说要泵"仍由 `session_pumps>0` 判。
  - 截图：丢的是"包装程序驱动真窗口写 PNG 且 IHDR 尺寸等于端口 `window` 块"；同一算子仍由 `test_28` 的真窗口脚本入口与本模块 `TheWindowFollowsThePortTest` 看着。
- **§0.2 的第三种形态（空载也抖）**：`test_174` 的"上传与绘制那一格每拍恰好一次"（上界）删掉——它判的是一个**读的时刻落哪一拍**决定的总数（400 次连读里 85 次读到 beats-1），而合法的产品改动（一拍画两遍、resize 后重传）会让它红。
- **§0.3 不许数格数**：`test_126` / `test_210` / `test_62` 从"名字集合恰好等于 N 格"改成"点名的那几格各自的值 + 每一格的名字都在产品自报的声明表里"，并给出"产品多一格仍然绿"的注入证明；`test_62` 里"最后一拍就是带几何那一拍"的前提换成按 `batch_sha256` 变了的那一拍判。

## 顺带修掉的产品 bug（票 06）

`phase_totals_reset()` 把九格清零却**没清待记的那一笔**，于是重置（打开模型 / 动作 / 工程）之后第一次上色把上一本账的交接记进新账——这就是"上传 12 次对 9 拍"的来源。修法是在账上记 epoch、待记那一笔带自己的 epoch、只有同 epoch 才落账（4+3+1+1 行），不动任何 JSON 形状或格名。

## 一处我该记的账：09 那次回归

09 把 `test_62` 的共享 helper `ledger_cells_of` 的返回契约从"旧正则的短 group 名"改成"产品自己的长名"，而 `test_177` / `test_178` 也 import 它、用的是短名 ⇒ 全量档 10 条 `KeyError`。**我复核时只跑了点名的那三个模块，没把"改了共享 helper 的全部引用方"拉进网子**——这是我的漏。之后的规矩：改共享 helper 的票，复核网子里必须包含它的全部 import 方（这次是 177 / 178 / 189）。

## 对外报出来的那一份

- `mmdm.api` `/13` → `/14`：两块视图各多五格读数、上传账多两格、会话状态多 `candidate_poses`、状态行从四格变五格、拾取那条算子**不再收 `--radius`**（`mmdm_gui.gizmo.dump` 升到 `/2`），一条注入改名（`MMDM_PICK_IGNORE_BOUNDS` → `MMDM_PICK_IGNORE_MARKER`）。补记写在 `docs/adr/0041` 与索引那一行。
- `mmdm.control` 停在 `/7`：端口的格一格没动。

## 文档

`docs/agents/test-disciplines.md` 从 97 行压到 26 行：§0 的四条易错警告**逐字节保留**，之后四节（两问 / 只判三样 / 不读负载 / 跑法与现场）各 2–3 句。ADR-0016 里指向旧 §1 的那句改指新 §1。

## 工作树与分支

收尾后 `git worktree list` 只剩主检出，`gui-follow/*` 分支全部删除。

## 逐票记账

每张票的"先红后绿"命令与读数、按设计就地改新期望的判据、以及它自己声明的"判不了什么"，都写在 `.scratch/gui-editing-followup/issues/<票号>-*.md` 的 `## Comments` 里；这份收尾只记跨票的那几件。

## 追加：票 10（骨骼标记改成 MMD 画法，2026-11-01）

用户看了落地后的视口，说"不是选中加小圈、主选中加大圈，而是圈本身变红，主选中的不同点在于它有手柄"，随后给了 MMD 的截图与六张特写，要求按 MMD 的量：

- 一根骨一个标记；整组选中只换颜色（**(237,20,91)**），未选中是 **(100,100,230)**；主选中与其它选中的画得完全一样，区别只在手柄；
- 尺寸相对**窗口**：直径 15 逻辑像素、描边 2、空隙 2、内部实心 7、骨线 1（参考图 device px ÷ 2）；
- 真圆（32 边）、圈内实心、朝子骨的方向线；圆 = 不能平移、方 = 能平移、IK = 方 + **只把那圈空隙填黄**；
- 拾取改成"投影圆心 + 像素半径"。

读数：分支上 `72/72` 两趟、快档全量 `1713` 绿；合并后主干 `99/99` 两趟、`mise run lint` exit 0。

200% 缩放那一格由三条读数钉住：窗口 1280x800 逻辑、`grab()` 交上来的 2560x1600 设备像素被重采样（dpr=2）、落盘图里方框边长 16 逻辑像素；同一扇窗口在 `QT_SCALE_FACTOR=0.5`（dpr=1、落盘 1:1）下同一个标记仍是 16x16、173 个蓝像素一字不差 —— 两跑同形而物理尺寸差一倍，所以 200% 下屏幕上就是参考图那 30 设备像素。

`mmdm.api` `/14` → `/15`。两个已知缺口留在票里：方框四角那一小片点不中（圆盘判定 vs 方框角 1.41×半径）、骨线是固定长度的方向短线而不是连到子骨标记的链线。