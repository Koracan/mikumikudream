# 06: 视口那一批字节成为算子，那一族判据换启动器

**What to build:** 与 04 / 05 同一形状，换视口那一批字节：内部算子、名字与参数逐字沿用、无头那条路、产物一个字节不变、答案报身份。同时把这一族借了界面层车的判据换启动器（视口模块里那 18 次、视口入口族里那 9 次、关键帧循环剩下的、会话相机那一族的视口那半），期望值一个字节不动。那一族里真的要看后端与渲染的那几条**留窗口**，理由写非空。

**Blocked by:** 05

**Status:** landed（main `5b8f4ec3`，一笔；rebase 到 main 后线性合入）。

**技术 lead 的独立复核**：
- **账面对得上**：base `416becdd` 的预算/理由表各 **68** 键（73 是 04 之前、72 是 07 之后、68 是 04 删掉 4 行之后），本票 68 → 68（没有模块整条搬走），三行按实测重锚 **32→14 / 28→26 / 5→3**，理由按今日事实重写、类词未动。
- **期望值没漂**：三个模块的改动行里没有一处含断言/期望字样的行。
- **我独立重跑**：快档 `20261017T080011Z-fast-j8` = 2809/0 green、**690** 次窗口启动（`test_14` 14 / `test_88` 26 / `test_34` 3）、自检档 386/0 green —— 与它报的 690/14/26/3 逐数相同。
- **逐字节**：我另用同一 argv 跑了两组（默认 / `--print-vertices 0 --frame 5`），`mmdm` 与 `mmdm_gui` 的产物**逐字节相同**（3167 / 5880 字节，sha 逐组相同）。它的绝对值（3302/6015）与我这两组不同，但**不变量**成立。
- **`--backend` 名单搬法**：`rhi_names()` 一处定义、六个读者（两份入口声明/判定 + 映射 + 算子）；Qt TU 里剩下的 `d3d11/d3d/gl…` 那一串是 `QT_WIDGETS_RHI_BACKEND` 的**另一件事**（Qt 自己的环境变量 + 别名），不是同一份事实的第二处；`gui/rhi_names.h` 只做薄壳，`mmdm.exe` 图里仍无 `src/gui`。
- **那 16 次差额归属**：它拿的 728 是 04 那棵树（base `ac19e504`，还没 07）的读数，不可比；我在合并后 main 上同一内容量到 712 ⇒ 712 − 690 = **22**，正好是它那三行。已按此改账。

**两处留给票 08**（票面已写明）：`--viewport-size` 上界（16384 是截图的事实，本条读数没有它 ⇒ 16385…1000000 之间新旧行为不同，入口删掉后要裁定）；`test_88` 里 7 条判"入口那句拒绝的形状"的臂。

- [x] `mmdm <那条读数>` 的产物与今天逐字相同；参数声明逐字沿用。 → 见「那条算子」与「逐字节不变怎么核的」（6 组请求、两侧各跑两次，sha256 全同）。
- [x] 这一族登记在案的模块逐个点名换完，期望值逐字不动。 → 见「换启动器的清单」：`test_14_viewport`（18 次读数全搬）、`test_88_viewport_entries`（9 条臂里**读产物**的那 2 条搬，7 条留，理由见下）、`test_34_session_camera` 的视口那半（2 次）。
- [x] 要真后端 / 真渲染的那几条留下，理由点名它判的是什么。 → 理由表三行按实测重写（像素 / 这台机器的 RHI / 那几条入口自己的 --help / **入口那一句拒绝的形状**）。
- [x] 原来那条入口仍留着；两条路同时可用、两档绿。 → `src/gui/entries.cpp` 与 `src/gui/viewport_cli.cpp` 一个字没动。
- [x] 新算子被既有判据自动判到并绿。 → `--api-json` 报 47 个算子（43 可见 / 4 内部：beat_schedule / ik_takeover_probe / timeline_dump / viewport_dump），它不在可见集、不在全局 `--help`；`test_84` 那一族与 `test_27` / `test_32` 的两处账本跟着加了一行。
- [x] 冷启预算与理由表按实测改。 → 三个模块 65 → 43 次，键数 **68 → 68**（base `416becdd` 上就是 68：73 是 04 之前、72 是 07 之后、68 是 04 删掉 4 行之后；本票没有模块整条搬走）。
- [x] 快档 + 自检档绿（全量档整跑由 lead 在 feature 结尾跑；本票没动只收在全量档的模块）。

## 那条算子

**它是什么**：`viewport_dump`（名字逐字沿用那条入口），`OperatorVisibility::Internal`，住
`src/session/viewport_dump_operator.cpp`。住会话侧是**库图**的要求（`mmdm_session` 链 `mmdm_eval`，
反过来就是环），与 `timeline_dump_operator.cpp` / `beat_schedule_operator.cpp` 同一个理由。注册照既有形状
（工厂 `make_viewport_dump_operator()` + 文件末尾一个 `add_operator`；TU 由 `src/session` 那个 GLOB 收进库，
构建图一个字没改）。

**走无头那条路**：`build_viewport_scene(request)` + `viewport_scene_json(scene, request)` —— 装配与渲染
都住 `src/session/viewport_scene.cpp`，**不**读宿主那份会话。写文件走 `timeline_detail::write_binary_file`
（这个库把字节放到盘上的那一条路），写完自己核一遍盘上那份的字节数。

**参数**（名字 / 必填 / 收不收值 / 顺序逐字沿用 `gui/entries.cpp` 的 `viewport_dump` + `gui/param_groups.cpp`
那三层）：`output`（必填）、`camera`、`frame`、`instances`、`print-vertices`、`backend`、`model`、
`motion`、`start`、`viewport-size`。类型按取值那一格落：三格整数 `integer`、其余 `text`；取值闭集一个都
没立（入口那一侧也没有立）。帮助句里的默认值从 `ViewportSceneRequest` 的字段与 `kDefaultInstancesSpec` 取。

**答案**：`answer_carries_data = false`（整份 dump 走文件），报出 `OperatorOutput{role="viewport_dump",
path, bytes, sha256}`；人读那一半是装配层自己那几行 log 加一行 `[OK] viewport dump: wrote '<path>' (<n>
bytes, sha256 <hex>) | frame=… camera_source=… instances=… vertices=… triangles=… identity=…`。

**具名拒绝**逐条照 `viewport_args_from_entry`（连顺序）：缺 `--model`、`--start` / `--frame` 的整数与负帧、
`--frame` 早于 `--start`、`--print-vertices` 的整数与负数、`--viewport-size` 的 WxH 与"两侧都大于零"、
`--backend` 的三条（命令行名字不在接受集合 / 环境变量名字不在接受集合 / 两个来源打架）。装配不出来那一档是
**跑了但判定否**（rc=1，一个产物都不写），与入口那支同档。

**跨层的一处（超出本票文件清单，已由 lead 口头批准）**：`--backend` 的判决要读"这一版接受哪几个后端名"，
那份名单原来是 `src/gui/viewport_rhi.cpp` 里的一行字符字面量（Qt TU），而 `mmdm.exe` 不链界面层。于是那份
**字面量**搬到了 `src/session/viewport_backends.cpp`（同一个 `mmdm::gui::rhi_names()` 符号、同一份取值，
顺序 `d3d11 / d3d12 / metal / vulkan / opengl / null`），`src/gui/rhi_names.h` 变成薄壳（转发，无第二份取值），
`src/gui/viewport_rhi.cpp` 里那份删掉，"名字 -> QRhiWidget::Api"的**映射**仍留在界面层。`mmdm.exe` 的构建图
里因此仍然一格 `src/gui` 都没有（run_all_graph 那条判据自己判，绿）。读那份名单的判据（`test_88`）的
**指针**跟着改到新家，判的那条性质一个字没动。

## 换启动器的清单（期望值一个字节不动）

| 模块 | 搬的臂 | 前 → 后（被计数的窗口冷启） |
| --- | --- | --- |
| `test_14_viewport` | `viewport_dump` 的读数臂 18 次（`dump_json` 那 9 组 + 无相机 1 + 注入 5 + 坏 instances 1 + 越权 flag 1 + 缺 model 1） | 32 → **14** |
| `test_34_session_camera` | 视口那半 2 次（`ViewportEqualsPickingTest` / `…WithoutTrackTest`） | 5 → **3** |
| `test_88_viewport_entries` | 读产物的 2 条臂（缺 model 被拒 / 给了 model 就跑） | 28 → **26** |

`test_88` 留下的 7 条臂逐条点名：`test_the_text_is_the_entry_shaped_one`、
`test_a_value_the_entry_cannot_use_is_refused_in_the_same_shape`（5 个子例）、
`test_a_value_the_entry_can_use_is_not_refused_that_way` —— 它们判的是**入口那一句拒绝的形状**
（`REFUSAL`：`[FAIL] entry '<入口>' …; nothing was done`），一个没有入口的宿主说不出"哪条入口拒绝了你"；
把期望值改成算子的那一句就是**换判据**（本票不许），而它们判的那条入口正是票 08 要删的那条 ⇒ 留，
与 `test_33` 那条"探针入口自己的契约"同一类。

**没有一处期望值变了**：`git diff` 里这两个模块只有"哪一行 argv 起哪个程序"、`run_cli` 的环境清理与注释。

## 逐字节不变怎么核的

同一组请求、两个启动器**各跑两次**（`build/mmdm.exe viewport_dump …` 与 `build/mmdm_gui.exe viewport_dump …`，
离屏、清掉那一族的环境变量）：

| 请求 | 四个产物的 sha256 | 字节数 |
| --- | --- | --- |
| `--model chain-hang.pmx --motion chain-hang.vmd` | `868eb692e64b46369774059817cec56e3a4f73444bd1bf85f8d1d88d4b6fabd5`（cli#1 / cli#2 / gui#1 / gui#2 四份相同） | 3302 |
| 同上 + `--print-vertices 0 --frame 5` | `92a17d0fd5e1392aac6e504a828926b918800777fc7694b8a13c32bd9c4ae25c`（四份相同） | 6015 |

**一个字节都没抹**：这份 JSON 里没有实测耗时那一类格（`viewport_scene_json` 只有几何 / 矩阵 / 计数 /
摘要；`parsed in X ms` 那种行只在 `scene.log` 里、只走 stdout，不进文件）—— 所以两次跑之间逐字节相同，
不需要像 04 那样先抹掉时间行。

另外逐组对了 6 组请求与 9 条具名拒绝（rc 与产物一起对）：默认 / 全顶点 / 旋转实例 + 640x480 /
`--camera` 一条相机动作 / 注入一个顶点 / `--backend D3D11`（大写也收）—— 6/6 同 rc、同字节；
缺 model、坏 instances、坏注入、`--backend d3d99`、`--backend` 与 `$MMDM_RHI_BACKEND` 打架、
`--print-vertices -1`、`--frame` 早于 `--start`、`--viewport-size 0x800`、`--frame x` —— 9/9 两边都是 rc=2、
stdout 空、不留产物、点名那个参数。

**两向比参数表**（`--help viewport_dump` 两侧各一次）：**10 个参数 / 10 个参数，差集空，顺序相同，
必填标记逐条相同**（`output` 是唯一 required 的）。

## 预算与理由表怎么变（按实测，不手抄）

- `WINDOW_COLD_START_BUDGETS`：`test_14_viewport` 32 → **14**、`test_88_viewport_entries` 28 → **26**、
  `test_34_session_camera` 5 → **3**（三个数都是 worker 自己数出来的）。
- `WINDOW_HOST_REASONS`：同三行按今天的事实重写（`test_14` 那行原来那句"读数只有挂着控件的地方读得到"已经
  被证伪），**类词一个字没改**（瘦身是票 09）。键数 **68 → 68**（两向仍逐键对上，实测；没有模块整条搬走）。
- 全量档只收的那几个模块这一票一个都没动 ⇒ 没有窄跑全量档。

## 实测（本票这一跑）

| 场 | 数 |
| --- | --- |
| `mise run build` | 绿（`build/mmdm.exe`，exe-sha256=`47b999b9…299f5f`） |
| 快档 | **2809 / 2809 绿**、182 模块、309.7s —— `build/test-results/20261017T074627Z-fast-j8.txt`；被计数的窗口冷启合计 **690** |
| 自检档 | **386 / 386 绿**、211.1s —— `build/test-results/20261017T075138Z-self-test-j8.txt` |
| 三个模块的窄跑 | 70 / 70 绿 —— `build/test-results/20261017T073947Z-pattern-j8.txt`（逐模块冷启 14 / 26 / 3） |

## 撞上的 / 判不了的（点名）

1. **全仓窗口冷启的对账（基线只取同一个 commit 的读数）**：本票这一趟 **690**；合并后 main 在 04 内容上
   的实测是 **712**（lead 那趟 `20261017T072735Z-fast-j8`，2809 例 / 182 模块）⇒ `712 − 690 = 22`，正好是
   这三个模块的 65 → 43。**04 那一趟的 728 不是可比基线**（那是 04 自己那棵树，还没有 07 把 test_87 与
   test_90 并成一条）：拿它比会差出 38，其中 16 归票 07，不归本票。
2. 审计表里还写着"viewport_dump 半随 06"的三处**按 lead 的边界不搬**：`test_16_selection`（1 处）、
   `test_62_viewport_timeline_binding`（2 处）、`test_89_session_source_group`（三条 dump 入口的声明面
   那 3 行）。`test_18_keyframing_loop` 的 2 处按"不许碰"不动。⇒ 它们**没搬**，lead 记到票 08 的票面上。
3. `tests/test_113_the_viewport_entries_take_the_preview.py` **没有 viewport_dump 臂**（它的 7 次启动全是
   手柄那族：2 次 gizmo_dump + 1 次点名拒绝 + 4 次 `--help`）⇒ 该文件不动。
4. `--viewport-size` 的"上界"那一半没进口：入口借的是 `parse_screenshot_size`，它多一条
   `kMaxScreenshotSide`（16384）—— 那是**截图**自己的事实（一张图要分配多少像素），这条读数一张图都不
   分配，所以只搬了"WxH、两侧都大于零、只认一个 x"。一个夸张到 16385 的尺寸在算子这一侧会被收下。
5. `test_88` 的 7 条"入口形状"臂留着（理由见上）：它们的期望值一动就是换判据，票 08 删入口时要一起处理。
