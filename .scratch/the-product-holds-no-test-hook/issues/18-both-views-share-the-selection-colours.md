# 18: 两扇视图共用一份选中的颜色

**Status:** claimed

结构视图现在按用户拍板的画法画完了：成员 `#4772B3`、主选中 `#5A90D6` + 加粗，一个地方画完，竖线没了（票 17）。
但**时间视图还是自己那套**：`src/gui/time_view.cpp:303` 对标记过的行一律 `fillRect(..., palette().color(QPalette::Highlight))`，只有主选中那行 `setBold`（`:305`）。
于是同一份选中在两扇视图里是两种样子：结构视图两种蓝，时间视图一种蓝 + 粗体。

## 要做

1. 把"这一行是主选中 / 是成员 / 都不是"与那两个颜色抽成**一份**（一个头文件，例如 `src/gui/selection_paint.h`：三个取值的枚举 + 两个颜色 + 一个 `paint_of(mark)`），结构视图与时间视图都从它取，**不许各写一份颜色值**。
2. 时间视图改成同一个画法：成员 = `#4772B3`，主选中 = `#5A90D6` + 加粗，蓝底白字；其余不画。它自己那份 `RowMark` 语义不变（谁是主选中、谁是成员仍由会话那一格决定）。
3. 若时间视图有可判的读数能说"这一行被画成什么"，加上（与结构视图 `row_paints` 同口径，且与画家用同一个判定函数）；没有就不要为它新造一个只为判据存在的格子——那正是这一批在删的东西。
4. 判据：现有 `test_254*`/`test_356*` 里读 `RowMark` 的照旧；**只有当你新加了读数**才补一条判据，且反证只能从外面把读数改坏。

## 边界

- 工作目录 `.dsh/wt/view-colors`（分支 `view-colors`，基于最新 main）。开工前不要 merge；主检出只读；不要 `worktree`/`push`/`rebase`/`amend`/`stash`。
- 可动：`src/gui/time_view.{h,cpp}`、`src/gui/structure_view.{h,cpp}`（只许把颜色搬到新头文件）、新头文件、`tests/window_ledger.py`（若窗口趟数变）、以及你新加的判据。
- 产品里不许出现任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量；判据不读 `src/` 文本、不取钟、不 sleep、不判像素颜色；`mise run lint` 绿；`-j 4`。
- 一次提交（实现 + 判据 + 票面 Report；Report 只追加，不改 Status）。

## 验收

`mise run build` 绿；`mise run portable-build` 绿；整档 `mise run test --tier fast --no-build -j 4` 绿且 `skipped=0 unknown=0`；`mise run lint` 绿。**再出两张图**（结构视图一张、时间视图一张，都带一个三成员选中）存 `.dsh/logs/`，把路径与你在图上量到的行颜色报上来。

## 判不了什么

写清："两扇视图共用一份颜色"靠什么保证（一个字面量只有一个定义处，还是靠报告）；颜色本身像不像 Blender 没有判据。


## Report

状态：完成。分支 `view-colors`，基点 `7b0883b9`（就是 `main` 这个提交），一个提交。产品动 `src/gui/selection_paint.h`（新文件）、`src/gui/structure_view.{h,cpp}`、`src/gui/time_view.{h,cpp}`；判据一条没动（没有新读数，见第四节），`tests/window_ledger.py` 也没动（窗口趟数没变）。

### 一、颜色搬到了哪

新头文件 `src/gui/selection_paint.h` 三样东西：

- `enum class SelectionPaint { None, Member, Main };` —— “这一行是主选中 / 是成员 / 都不是”只有这一份定义；
- `struct SelectionStyle { QColor fill; QColor text; bool bold; }` —— 一档的那一笔；
- `inline SelectionStyle selection_style(SelectionPaint)` —— 两档底色、白字、加粗规则全在这一个函数体里。

结构视图：`structure_view.h` 里原来的 `enum class RowPaint` 换成 `using RowPaint = SelectionPaint;`（对外的名字与 `paint_of` 的签名都不变，定义只有一处）；`structure_view.cpp` 删掉 `the_member_blue()` / `the_main_blue()` 两个色值函数，`drawRow`、`the_font_of`（量文字用的那一格字）与读数里 `bold` 那一格都改成问 `selection_style(...)`。

时间视图：`time_view.h` 里原来的 `enum class RowMark` 换成 `using RowMark = SelectionPaint;`（`TimeGrid::RowMark` 这个名字还在，语义也没变：谁是主选中、谁是成员仍由 `set_selection` 交进来的会话那一格算）；`paintEvent` 里原来的 `palette().color(QPalette::Highlight)` 与 `QPalette::HighlightedText` 换成 `style.fill` / `style.text`，`setBold(mark == RowMark::Main)` 换成 `style.bold`。

### 二、时间视图改成了什么

行名那一列：成员 `#1D314D`、主选中 `#334D80` + 加粗，两档都压白字；不在集合里的行照旧不画底（普通字色）。行过滤、格子里的菱形、行边线、游标那条竖线（那是游标，不是选中）都没动。`row_mark` 那一句判定也没动，只把 `RowMark::Selected` 的拼写换成同一个枚举里的 `Member`。

### 三、这两个色值是用户量出来的

`#1D314D`（成员）与 `#334D80`（主选中）是用户在自己那台 Blender 里量得、直接给的，**覆盖**票 17 里那两个近似值 `#4772B3` / `#5A90D6`（那一对是上一票按“Blender 深色主题那档经典选中蓝再提亮一档”自己推的）。这次照字面写进 `selection_paint.h`，没有改数值、没有为了“看得清”提亮或混色。两档都压白字 `#FFFFFF`（也在这一个函数里定）。

白字对比度（按 WCAG 相对亮度算的，不是像素判据）：

| 底色 | 相对亮度 | 白字对比度 |
| --- | --- | --- |
| `#1D314D`（成员） | 0.0299 | 13.14:1 |
| `#334D80`（主选中） | 0.0757 | 8.35:1 |

两档都远高于 4.5:1，深的这一档反而更清楚；没有哪一档低到要换色的地步，所以一个字也没换。

### 四、读数与判据

没有新读数，也没有补判据。时间视图本来就有 `selected_rows` / `selected_row_identities` / `main_mark_rows` / `main_mark_identity` 四格，来源是 `row_mark`（画家问的也是它），`tests/test_214*` 已经按“画成选中的是哪几行、主选中那一格落在哪一行”判着；结构视图的 `row_paints`（`main` / `member` / `none` + `bold`）也没动，370 / 371 照旧。按票面第 3、4 条：没有可判的读数就不为判据新造一格，于是整批测试一条没改。

反过来也要说清：`#1D314D` / `#334D80` 本身没有任何判据看得见（本批不许判像素颜色），370 的 `row_paints` 证明的是“判定只有一份”，不是“底色是这个值”。

### 五、两张图与图上量到的颜色

两张都是产品自己的 `screenshot(path)` 算子抓的整窗图（1280x800），同一个三成员选中：`bone:1`、`bone:2` 是成员，`bone:4` 是主选中（最后点上去的那一根）。跑法：一次性脚本 `.dsh/logs/two_views_shots.py`（`.dsh/` 不入库）用 `build/mmdm_gui.exe python --script` 开一扇真窗口，装载 `assets/fixtures/structure-groups.pmx` + `.vmd`，把折起来的组都点开，再依次点 `bone:1` / `bone:2`（加选）/ `bone:4`（加选），然后 `divider(panel='panels', pixels=420)` → `screenshot(...)` → `divider(panel='timeline', pixels=380)` → `screenshot(...)`。

- 结构视图 `.dsh/logs/two-views-structure.png`（右边面板拉到 420 px）：
  - `bone:2`（左腕）那一行 y 172..189 → `#1D314D`；
  - `bone:1`（上半身）那一行 y 190..207 → `#1D314D`；
  - `bone:4`（左足，主选中）那一行 y 244..261 → `#334D80` + 白字；
  - 其余 21 行没有这两种底色。
- 时间视图 `.dsh/logs/two-views-time.png`（时间视图拉到 380 px）：格子 `x=430, y=423`，行名那一列 168 px 宽；
  - `bone:2`（左腕）那一行 y 469..482 → `#1D314D`；
  - `bone:1`（上半身）那一行 y 485..498 → `#1D314D`；
  - `bone:4`（左足，主选中）那一行 y 517..530 → `#334D80` + 白字。

量法（一次性脚本 `.dsh/logs/measure_two_views.py`）：每一行取行内纯背景列——结构视图整行 x 2..417 都是底色，时间视图 x 430..595 是行名那一列——再统计这一行里出现最多的那个颜色。两张图里这两种底色**逐字节等于** `1D314D` / `334D80`。

一处要说明的：这两张 PNG 是缩放过的。`grab()` 交出来的是 2560x1600（这台机器屏幕缩放 200%），产品把它平滑重采样回窗口自己的 1280x800（算子答案里 `normalized=true`）。实测纯色区块里的像素仍是原值（2x2 的同一色块平均回同一个值），只有字的边沿与行边线是混出来的；我试过 `QT_SCALE_FACTOR=1`，这台机器上 `grab_width` 仍是 2560，所以没拿到 1:1 的 grab。PNG 没有进仓库。

### 六、“不许各写一份”靠什么保证

一个字面量只有一个定义处：`selection_paint.h` 的 `selection_style` 里那两行（第 25、26 行）`QColor(0x33, 0x4D, 0x80)` / `QColor(0x1D, 0x31, 0x4D)` / `QColor(0xFF, 0xFF, 0xFF)`。两扇视图的行标记是同一个 `enum class`（各自一个 `using` 别名），取色与取字重只有 `selection_style(...)` 这一个口子，所以既没有第二份色值，也没有第二份“哪一档加粗”。

这条是代码事实，不是判据：本批不许判据读 `src/` 文本，而“别处又抄了一份字面量”只有读文本才看得见。自查命令 `grep -rn '0x1D, 0x31, 0x4D|0x33, 0x4D, 0x80' src/` 只剩 `src/gui/selection_paint.h:25` 那一行；旧值 `0x47, 0x72, 0xB3` / `0x5A, 0x90, 0xD6` 在 `src/` 里一条也没有了。

### 七、验收读数

| 项 | 命令 | 读数 |
| --- | --- | --- |
| 开发版构建 | `mise run build` | rc 0，`build/mmdm.exe` 在位 |
| 便携构建 | `mise run portable-build` | rc 0，`build/portable-build/mmdm.exe` 在位 |
| 整档快档 | `mise run test --tier fast --no-build -j 4` | `counts: cases=2470 passed=2470 failed=0 errored=0 skipped=0 unknown=0 => green`（`build/test-results/20261031T051850Z-fast-j4.txt`，header `@7b0883b9 … branch=view-colors exe-sha256=ed3a70db… stale=no`） |
| lint | `mise run lint` | rc 0，无输出 |

### 八、判不了什么

- “两扇视图共用一份颜色”靠的是“一个字面量只有一个定义处”（代码事实，上面那条 grep 自查），不是判据：没有一条判据盯着“别处有没有抄一份”，因为那要读 `src/` 文本。
- 颜色本身像不像 Blender 没有判据：本批不判像素颜色，两张图是给人看的，量出来的数字只证明“产品真的把这两个值画上去了”，证明不了它们与你那台 Blender 里看到的是同一个观感。
- 字真的画成粗体：`bold` 与画家同源，370 只能证明“报的粗与画的粗对不上就红”，不证明字形真是粗的。
- Qt 有没有在旁边又画一遍时间视图的行底：产品这一半靠“格子是自绘控件、画家只有 `paintEvent` 那一处”，没有判据。
- 截图那条路：`screenshot(path)` 抓的是整窗像素，本机是 200% 缩放后的重采样图（见第五节），“1:1 抓图”这件事这次没拿到。
