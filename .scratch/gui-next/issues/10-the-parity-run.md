# 10: 对等验收：两套 GUI 同批判据 + 七步交互各一遍

**What to build:** 同一批判据模块在两套 GUI 上各跑一遍、各给一张结果行，差异逐条点名；窗口冷启动预算按模块记，不因两套 exe 翻倍。七步交互脚本在两套 exe 上各走一遍（开窗 → 导入 pmx → 选骨 → 拖帧 → 播放 → 格子里打字 → 关窗看退出码），每次附一张截图。一次性对照（视口像素逐字节、`--api-json` 逐条）再过一遍，读数进票面，不进 `test/`。

**Blocked by:** 03, 07, 09

**Status:** resolved

- [x] 两套 GUI 在同一批判据上各给出一张结果行，失败数为零
- [x] 七步交互在两套 exe 上各走一遍，导入 pmx 不卡死，关窗退出码两侧都是 0，截图成对进票面
- [x] 窗口冷启动预算读数没有因为两套 exe 翻倍
- [x] 一次性对照的读数（像素、接口表）与「一次刷新耗时」的读数都在票面里
- [x] 没有为对等而新增判据模块（只改了票面与 `.dsh` 下的 scratch 脚本；`src/**`、`tests/**`、`mise.toml`、`mise-tasks/**` 一行未动，`git status` 只有本文件）

## 从票 08 交过来的两笔（tech lead 记的账，2026-11-17）

- [x] **发布的成本**。拆分读数与结论见第七节第一笔：两段读数文本合计约 80 µs（约 15%），`state` 文本相对空会话的边际成本 11.7 µs（约 2%），成本不在门的两段文本上；状态行五格根本不读 `state` 文本。
- [x] **旧树报「记账」、新树按真实情况拒绝**的三类差额。逐条复核见第七节第二笔：三类判词都成立，不是随口的拒绝。

## 验收记录（2026-11-17，分支 `gui-next/10-the-parity-run`，base `main` = d0e65a43）

只跑、只记、只改票面。工作树 `.dsh/wt/r2/g10`，两套 exe 都由这一份 commit 建出来（`mise run build`，386/386，ccache 331 hit / 28 miss = 92.2%）。
证据都落在 `.dsh/scratch/gui-next/round2/g10/`（本票的读数与截图）、`…/round2/g10/palette/`（界线 c 的裁剪图）。
真窗口一次一扇，全部经 `with_window_lock.py`（`seven_steps.py` 自己上锁，未再套一层）。

本票写过的 scratch 脚本（都在 `.dsh` 下，不是产品）：`seven_steps.py`（两处：把 `play` 加进 `WALKED`；把窗口截图移到 `close` 之前——原来那段在步走完之后才拍，而收尾步已经把窗口关了，所以那张图从来没拍成），以及 `g10_window.py`、`g10-cold-start.py`、`g10-publish-split.py`、`g10-d-cells.py`、`g10-cell-keys.py`、`g10-e-structure.py`、`g10-three-refusals.py`、`g10-identity.py`、`g10-palette.py`、`g10-step-shots.py`、`g10-play-paint.py`。

## 一、总表：每条界线、每条读数、两套 exe 的值、结论

| 界线 | 读数 | 旧 exe `mmdm_gui.exe` | 新 exe `mmdm_gui_next.exe` | 结论 |
|---|---|---|---|---|
| a 预览语义 | `--picture` empty（`--canvas 756x543`） | 7e45e55a…b3b18af7，1,232,225 B | 同左，1,232,225 B | 同（逐字节；内容摘要没动） |
| a | `--picture` posed（model+motion+frame 12） | 8ad0c1cb…6977a1a8，1,232,225 B | 同左，1,232,225 B | 同（逐字节，两个基线都命中） |
| a | `--canvas` 这个参数本身 | 没有：传 `--canvas` 报 rc=2（「`--picture` 的调用要写在 `--` 之后……这一个写在任何调用之前：`--canvas`」） | 有 | 有意不同（旧 exe 在 offscreen 下自己就是 756x543；新画布由 QML 版式决定，要它点名同一对） |
| b 键位手势 | `g07-keys.py` 六格 | entry 26/26、gesture 30/30、states 5/5、keymap same（18 行）、unknown_key_refusal same、picture same 43401b55…，1,232,225 B、756x543、六扇窗 exit 0 | 同左 | 同 |
| b | 自由拖动的 8 个姿态读数 | `poses_same 1/8` | — | 有意不同（两台 exe 的活画布不同：旧 702x529、新 716x537，同一像素两条射线本来就不同；判据是定尺寸对照，07 已裁） |
| c 调色板角色 · 选中的筛选按钮 | 填充 / 墨色 | (76,194,255) / 最深 0 | (76,194,255) / 最深 0 | 同（Accent 角色对上） |
| c · 未选中按钮 | 填充 / 边 | (43,43,43) / (58,58,58)（边比底亮 15） | (45,45,45) / (38…44)（边与底同亮，−1…−7） | 有意不同未达：细边在新树里看不见（见第八节第 2 条） |
| c · 当前帧线（Highlight） | 颜色 / 宽度 | (0,120,212) / 4 设备像素 | (0,120,212) / 6 设备像素 | 同色；粗细不同（第八节第 8 条） |
| c · 按钮尺寸 | 设备像素 | 124x32（62x16 逻辑） | 159x47（80x24 逻辑） | 不同（量，见第八节第 1 条） |
| d 属性格子 · 打字即预览 | `properties_field rx typing text=0.5` → `properties.pose.rotation` / 模长 / undo | [0.5,0,0,1] / 1.118034 / [2,2]（没归一化、没记一步） | 同左 | 同 |
| d · 确认归一化并写回四格、只一次撤销 | `commit` → rotation / 四格 / undo | [0.44721359,0,0,0.89442718] / 0.447214,0.000000,0.000000,0.894427 / [2,2]→[3,3] | 同左 | 同 |
| d · 角度折叠 | 键打入 200 / −200 / 540，读 `properties.camera.angle` | 打字 200.000001 / −200.000001 / 540.000001 → 确认 −160.000009 / 160.000009 / −180.000005 | 同左 | 同 |
| d · 权重夹取 | 键打入 5，读 `properties.morph.weight` | 打字 1、确认 1（problem 空） | 同左 | 同 |
| d · 固定轴投影 | `properties_field rx typing text=0.3` 在 fixed-axis.pmx 上 | text 0.3、rotation [0,0,0,1]、projection true、fixed_axis [0,0.6,0.8]、kept 0、dropped 33.3984989；确认后 dropped 0 | 同左 | 同 |
| d · 距离带负号 | 相机 distance 存 −45 → 打入 7 | 打字 −7、确认 −7（格子显示 7） | 同左 | 同 |
| d · 声明面 18 个名字但只认七个姿态格 | `properties_field camera_angle_x / morph` | 拒绝：「`properties_field: refusing: no bone is selected, so there is no pose field t…`」 | 同左（逐字） | 同（旧树本来的形状，不是新缺陷） |
| e 结构视图 · 折叠/展开 | left / right on model:0 | folded=model:0、visible 28→2；right 展开回 28 | 同左 | 同 |
| e · 左右键不再改帧 | 同七颗键（`left_right.py`） | 第二颗 `left` 漏到 `step_frame`：帧 12→11 | 七颗键全部 `landed=""`，帧一直 12 | 有意不同（04b 的裁决：不复刻旧树静默改帧的漏） |
| e · 当前行 | 同七颗键 | 一直 model:0 | right 走 group:0 → right 走 bone:0 → left 回到 group:0 | 不同，未裁决（第八节第 12 条 / 第十一节第 3 条，报 lead） |
| e · 表头拖动 | `structure_display object=420 kind=140 keys=80` 读回 | {240,120,80} → {420,140,80}，hscroll max 394（panel 246） | {240,120,80} → {420,140,80}，hscroll max 400（panel 240） | 同（拖动真的改了宽；两格差是面板宽差） |
| e · 选中行颜色 | 截图取样 | (51,77,128)，band y 380..415（36 设备像素） | 同左 | 同 |
| e · 树上的 delete | `structure_key delete` | landed=""，状态行照旧 | 同左 | 同 |
| 接口表 | `api-compare.py` | `operators: old=114 new=114`、missing 0、only in the new front end 0、declared differently 0、rc=0 | 同左 | 同 |
| 门 | `--self-test` | rc=0 | rc=0，另打 `[PUBLISH] … median_us=59 p95_us=234`（空会话 70 次发布） | 同（rc） |
| 门 | `hang_rate.py <exe> 5 3` | 0/5 挂，五次各 26 条调用全应答 | 0/5 挂，五次各 26 条调用全应答 | 同 |
| 冷启动 | 进程起到第一条算子答复 | 中位数 4770.1 ms（4740.1–4822.5，3 次） | 中位数 1581.1 ms（1500.0–1601.3，3 次） | 不同（新的更快；没有翻倍，见第五节） |
| 窗口那一格 | `window` | 1280x800、画布 702x529、时间视图 205、焦点 mmdm_viewport、menus 8/5/22/2、rows 32 | 1280x800、画布 716x537、时间视图 204、焦点 ApplicationWindow、menus 同、rows 32 | 几何与起手焦点不同（08 已裁：几何允许不同、焦点是场景的视图状态） |
| 身份 | `digest`/`content_digest` scope=edit_data | 空 7deae5f6…、载入 9b6574cc… | 同左（逐字） | 同（见第七节第三笔） |

## 二、七步交互（各一遍，各一张窗口自己的 `screenshot`）

命令：`python .dsh/scratch/gui-next/round2/seven_steps.py <exe> windows --shots <目录> --shot <目录>/window.png`。
截图是窗口自己的 `screenshot` 算子（2560x1600），没有整屏抓图。

| 步 | 旧 exe | 新 exe |
|---|---|---|
| 1 open | ok，4.77 s 起控制端口 | ok，1.52 s |
| 2 import_pmx | ok（content-rich.pmx） | ok |
| 3 select_bone | ok（骨 #1 '左足'） | ok |
| 4 scrub_frame | open_motion append-keys.vmd + set_frame 12，ok | ok |
| 5 play | 新增进 `WALKED`：play_pause → 放 0.6 s → play_pause，判词「the playback is stopped (it was running; the cursor stands on frame 9)」 | 同一条判词，停在 frame 10 |
| 6 type_in_cell | `window_focus mmdm_prop_px` → 键 `5` → `return`，ok | ok |
| 7 close | rc=0 | rc=0 |
| 截图 | `seven-old/window.png`，174,131 B | `seven-new/window.png`，375,404 B |
| EXITCODE | `0 (0x0)` | `0 (0x0)` |

第 5 步停在的帧差一（旧 9 / 新 10）是 0.6 s 里的节拍时机，不是语义差：两边的判词逐字相同，`play_pause` 写的还是视图那一格。

两张图并排能看到的差异（都进第八节）：菜单项距、筛选按钮尺寸与细边、时间视图底部横向滚动条、折叠箭头字形、属性面板行距、当前帧线粗细；以及打字后候选姿态持手时旧树视口不再画骨骼手柄/gizmo（新树照画）。

## 三、五条界线

### a 预览语义

`pictures.py` 两例，两套 exe 各一份（`g10/pics-old`、`g10/pics-new`）：

| 例 | 旧 | 新 | 基线 |
|---|---|---|---|
| empty | 7e45e55a100c46d6dc4408f715aa05228283a73896e3ff5fec783780b3b18af7，1,232,225 B | 同 | 7e45e55a… |
| posed | 8ad0c1cb2379595a40c4d65d02e2713982223a48651cccf62d8a896b6977a1a8，1,232,225 B | 同 | 8ad0c1cb… |

一处必须记下的形状：`pictures.py` 的第三个参数是 `--canvas`，**旧 exe 没有这个参数**（rc=2，判词见总表），所以旧那一份不带它跑（它在 offscreen 下自己就是 756x543），新那一份带 `756x543`。四份文件逐个 sha256 相同、字节数相同，即「同画布、同批、同核心」这条判据这一轮仍然成立，ADR 0066 换了身份没动一个字节。

### b 键位手势

`g07-keys.py build/mmdm_gui.exe build/mmdm_gui_next.exe g10/keys`：`entry_landings_same 26/26`、`gesture_cells_same 30/30`、`states_same 5/5`、`keymap_same true`（18 行）、`unknown_key_refusal_same true`、`picture_same true`（43401b55…，1,232,225 B，756x543），六个窗口（两棵各 entry/gesture/fixed 三扇）exit 0。
`poses_same 1/8`：自由拖动那八条读数不同，原因是两台 exe 的活画布不同（旧 702x529、新 716x537），07 已裁「判据是定尺寸对照」，这里照记。

### c 调色板角色

并排裁剪图（旧左新右、2 倍）：`g10/palette/c-filters-old-left-new-right.png`（三个筛选按钮）、`c-frame-line-old-left-new-right.png`（当前帧线）、`c-bottom-strip-old-left-new-right.png`（时间视图底部，横向滚动条那一格）。
取样（设备像素坐标，两图同为 2560x1600）：

| 角色 | 旧 | 新 |
|---|---|---|
| 选中的筛选按钮 填充 | (76,194,255)，盒 (1508,1150)–(1631,1181) | (76,194,255)，盒 (1225,1147)–(1383,1193) |
| 选中按钮的墨 | 最深 0（纯黑，无次像素边） | 最深 0（ClearType 次像素边） |
| 未选中按钮 填充 | (43,43,43) | (45,45,45) |
| 未选中按钮 边 | (58,58,58)，比底亮 15 | (38…44)，与底同亮（−1…−7） |
| 当前帧线 | (0,120,212)，4 设备像素宽，x=998 | (0,120,212)，6 设备像素宽，x=986 |
| 底部横向滚动条 | 有手柄：x 545..1552（1008 宽）、y≈1490..1498、(153,153,153) | 没有（行区一路铺到 y≈1499，(45,45,45)） |

结论：Accent 与 Highlight 两个角色逐值相同；未选中那格的「深底细边」只对上了深底，细边在新树里与底同亮（第八节第 2 条）。

### d 属性格子语义

六条都用同一条门（`properties_field` 的 typing/commit 两个相位），所以两棵树走的是同一条路，不是两套键盘。角度、权重、距离三格的两个算子只认七个姿态格（总表那一行），所以那三条用真键盘打字；两台 exe 的格子对焦后光标位置不同（旧的不全选），因此先用 `ctrl+a` 把词选中再打——这一步的读数一起记着（`window_key key=a ctrl=on`：`bound=false`、`landed=""`、`accepted=true`，即格子自己吃掉了这颗键），这样光标差不会被读成规则差。

读数（`g10/d2-old`、`g10/d2-new`、`g10/k-old`、`g10/k-new`）：

- 打字即预览、不归一化：rotation [0.5,0,0,1]、模长 1.118034、undo [2,2]（没记一步）——两边逐字相同。
- 确认归一化并写回四格：rotation [0.44721359,0,0,0.89442718]，四格 0.447214 / 0.000000 / 0.000000 / 0.894427，undo [2,2]→[3,3]（只一步）——相同。之后一条 `keypose` 再记一步 [4,4]（两边相同）。
- 角度折叠：200 → 确认 −160.000009；−200 → 160.000009；540 → −180.000005；打字时读到的就是打进去的数（200.000001 / −200.000001 / 540.000001）——相同。
- 权重夹取：打 5，打字时 weight 就是 1，确认后仍是 1，problem 空——相同。
- 固定轴投影：typing 时 projection=true、fixed_axis [0,0.6,0.8]、kept 0、dropped 33.3984989；确认后 dropped 0、pose [0,0,0,1]——相同。
- 距离带负号：数据层存 −45，格子里打 7，读回存储值 −7（格子显示 7，负号是数据层那一侧）——相同。

### e 结构视图微观行为

- 折叠/展开：在当前行 model:0 上 `left` → `folded=model:0`、visible 28→2；`right` → 展开回 28。两棵树逐步相同（`g10/e-old`、`g10/e-new`）。
- 左右键不再改帧（`left_right.py`，七颗键）：新树七颗全部 `landed=""`、帧一直 12；旧树第 4 颗 `left` 漏到 `step_frame`、帧 12→11（04b 已裁：不复刻这个漏）。
- 当前行：同一串七颗键，旧树的 `current` 一直是 model:0（right 什么也没做），新树走 model:0 → group:0 → bone:0，再 left 回 group:0。这条是读数，没有裁决（第八节第 12 条 / 第十一节第 3 条）。
- 表头拖动：`structure_display` 读回 {240,120,80} → 请求 {420,140,80} → 读回 {420,140,80}，两棵树相同；hscroll 最大值 394（panel 246）对 400（panel 240），差的正是面板宽。
- 选中行颜色：截图取样 (51,77,128)，band y 380..415（36 设备像素）——两棵树相同。
- 树上的 delete：`structure_key delete` → `landed=""`、状态行照旧（`session: undo_depth=2 undo_cursor=2 physics=on preview=real-time candidate_poses=0`），两棵树逐字相同；`structure_key space` 的拒绝句也相同。

## 四、接口表与门

- `api-compare.py`：`operators: old=114 new=114`、`missing in the new front end: 0`、`only in the new front end: 0`、`declared differently: 0`，rc=0。
- `--self-test`：两套 rc=0。新树那一行：`[PUBLISH] publishes=70 scopes=74 notifies=42 samples=70 last_us=50 median_us=59 p95_us=234`、`quiet_us=51 one_call_us=97 ten_calls_us=57`，以及「no unpublished difference after 8 calls…」。
- `hang_rate.py <exe> 5 3`：旧 0/5、新 0/5（每次 26 条调用，12 s 超时一条都没撞上）。06 之后这条死锁没有再出现，`hang_probe.py` 没有用上。

## 五、冷启动预算

每套 exe 三次全新进程，读数从进程起到「控制端口在、`window` 那条算子已经答完整」：

| exe | 起控制端口（中位） | 可用（中位） | 范围 | 端口出现后第一条答复 |
|---|---|---|---|---|
| `mmdm_gui.exe` | 4664.8 ms | 4770.1 ms | 4740.1–4822.5 | 92–158 ms |
| `mmdm_gui_next.exe` | 1441.4 ms | 1581.1 ms | 1500.0–1601.3 | 73–140 ms |

没有翻倍：一扇窗口只起它自己那一份 exe，两套 exe 同时躺在盘上不等于两份预算相加；按窗口算，新树这份比旧树那份还少 3.2 s。三次之间相差不到 100 ms，说明第一次之后文件缓存已热——这张表是「同一台机器、同一份 commit、三次」，不是冷盘。

打包那一侧也读了一遍（`mise run pack` 的产物）：261 个条目里只有**一份 GUI**（`MikuMikuDream.exe`）、一份命令行（`mmdm.exe`）与它带的 python；没有「两套 GUI 一起装进包」这回事，所以冷启动预算在交付物里也没有第二份。

## 六、测试与打包

| 条目 | 读数 |
|---|---|
| `mise run test --tier fast` | rc=0，`cases=93 passed=93 failed=0 errored=0 skipped=0`，7.5 s |
| `mise run test --tier full` | rc=0，`cases=155 passed=155 failed=0 errored=0 skipped=0`（快档 93 + 全量档 62），目录 `build/test-results/20261116T175026Z-full-j8.txt` |
| `mise run lint` | rc=0，`source_hygiene.py --all` 一条命中都没有 |
| `mise run pack` | rc=0，`build/dist/MikuMikuDream-0.1.0-win64-portable.zip`：**261 条目、37,872,894 字节**，sha256=1d8c7dcd1305a4cdbc8ac2e4226357949cc391877123fc0543ee25dac911f120 |

## 七、三笔要复核的账

### 第一笔：发布的成本（拆开之后再谈 p95）

拆法：一扇窗口（`MMDM_PUBLISH_READING=1`），在窗口里用窗口自己的钟量三件事——门答一次 `state` 的全文、门答一次 `properties` 的全文、以及一次发布（`refresh_widgets` = 强制一次发布）；再拿窗口自己那条 `[PUBLISH]` 当独立证人。会话是 content-rich.pmx + append-keys.vmd + 选中骨 #1，32 行、37 条菜单。

新树（`g10/pub-new`）：

| 量 | 空会话 | 载入后 | 备注 |
|---|---|---|---|
| `state` 一次（墙钟，中位 / p95） | 30.0 / 41.1 µs | 41.7 / 61.3 µs | 读数那格从 963 长到 1,349 字符（Python 侧到手的是解析后的 dict，所以这一行还含一次 JSON→PyObject，比门内部那条路贵） |
| `properties` 一次 | 38.0 / 51.4 µs | 37.9 / 50.6 µs | 读数那格 1,113 → 702 字符 |
| 一次发布（没东西变） | 60.6 / 92.6 µs | 80.2 / 169.4 µs | 最坏一次 10,570 µs（120 次里 1 次） |
| 一次发布（动一帧之后） | — | **551.1 / 766.5 µs**（30 次，425–838 µs） | 这一格才是「播放里每移一格」的那一笔 |

旧树同一份脚本（`g10/pub-old`，它没有 `[PUBLISH]` 那条读数，只有同一套调用）：`state` 中位/p95 = 29.4/42.5 µs（空）、41.9/64.7 µs（载入）；`properties` = 39.4/56.9 µs（空）、38.3/49.6 µs（载入）；一次 `refresh_widgets` = 227.7/474.4 µs（空）、325.4/581.8 µs（载入）；动一帧之后 355.6/474.2 µs。旧树那条是「刷新控件」，新树那条是「发布投影」，两者不是同一种机制，只并排放着。

`[PUBLISH]` 那条自己的读数（只在新树有）：
- 本票照着 08 的形状再跑一遍（model+motion+选骨，30 次 `set_frame` 各占一条请求）：`publishes=35 median_us=1253 p95_us=8267`；再加二十对 `set_frame`/`refresh_widgets` 之后：`publishes=95 median_us=904 p95_us=1480`。08 记的是 `publishes=36 median_us=862 p95_us=17022`、`publishes=12 median_us=699 p95_us=30614`。同一份 exe、同一台机器，中位数 862–1253 µs、p95 1,480–30,614 µs 的摆幅——这就是这台机器（桌面有人在用）给得出来的稳定度。
- split 那扇窗（脚本里连打）：`publishes=273 median_us=64 p95_us=539`——大多数发布没东西可变，所以中位数低；它不是「播放里那一笔」。

**结论（这一笔要的答案）**

1. 状态行那五格**不读** `state` 文本：`the_status_text()` 直接从会话取 `undo_depth / undo_cursor / physics / preview / candidate_poses`（`window.cpp:516`）。`state` 文本只有两个读者：标题上的星号（`dirty`）与属性面板表头那九格（`has_model/model_name/bones/frame/end_frame/undo_cursor/undo_depth/selected_bone/selected_bone_name`）。所以「窗口要不要整份 `state`」的答案是：要的不是整份，是十格；但**这十格不是成本所在**。
2. 两段读数文本合计约 80 µs，占「动一帧之后那一次发布」551 µs 的约 15%；其中 `state` 文本相对空会话的边际成本只有 11.7 µs（约 2%），`properties` 的文本成本约 0。把门换成「只答这十格」能省下的上限就是这 11.7 µs（再加上解析与字符串本身），即发布中位数从约 551 µs 挪到约 540 µs，p95 不会动。
3. 时间在**通知**那一段，不在门那两段文本：同一次发布里，没东西变时 80 µs，动一帧之后 551 µs，差的约 470 µs 是「重算投影 + 比较 + 告诉」——列出变了的格之后，`tell_the_readings` 会调 `properties_->refresh()` 重建属性面板的行模型（QString/信号/绑定），`tell_the_status`/`tell_the_title`/`tell_the_timeline` 各自发一次通知。08 那笔账「时间在门那两段读数」方向不对；真正的成本在「读数的后果」——面板重建，不在读数本身。
4. p95 与那一次 10.5 ms 的离群值：这台机器上 Python 的线程/进程 CPU 计数一步是 15.6 ms（实测 120 次 `thread_time()` 全是 0，只有一次是 15,625 µs），拿它分不开「真算」与「被调度器挪开」；能说的是 120 次里只有 1 次，且分散在不同轮次、没有跟着某条调用路径出现——按机器噪声记，不按代码路径记。
5. 顺手记一条读数文本的错：`--self-test` 打的 `[PUBLISH] … (measured as this thread's own CPU time, between the first and the last line of one publish)` 与实现不符——`the_microseconds_now()` 用的是 `steady_clock`（墙钟）。这是 08 的读数句子，不是本票该改的（见第十一节）。

### 第二笔：旧树报「记账」、新树按真实情况拒绝的三类

逐条在真窗口上重读（`g10/three/three-refusals.json`），判词后面一律再打一颗 `down` 看键盘到底进没进去：

| 类别 | 旧 exe 的答复 | 旧树上这颗 `down` | 新 exe 的答复 | 新树上这颗 `down` | 判词复核 |
|---|---|---|---|---|---|
| 四个菜单弹层 | `{"focus": "mmdm_viewport"}`（`window_focus mmdm_menu_file` 成功，但焦点读回的还是视口：**名字都没换**） | `bound=false`、`landed=""` | 拒绝：「`window_focus: refusing: 'mmdm_menu_file' is not an item of this window the keyboard can go to (the ones it can right now: mmdm_viewport, mmdm_time_view_grid, mmdm_time_view_frame, mmdm_structure_tree, mmdm_properties_body, mmdm_console_input); nothing was done`」 | `bound=false`、`landed=""` | 成立：旧的那一句是一条「记账」——它答成功，而键盘没到、连它自己读回的焦点都没变；新树说的正是这个事实 |
| 三个 SplitView 容器 | `{"focus": "mmdm_dock_structure"}` / `mmdm_dock_properties` / `mmdm_dock_properties`（第三个点 `mmdm_dock_console` 时读回的**还是上一个**：焦点没动） | `bound=false`、`landed=""` | 同一句拒绝（把名字换成 `mmdm_dock_*`），焦点留在 `SplitView` 上 | `bound=false`、`landed=""` | 成立：旧的那一格报的是登记名而不是键盘；新树拒绝，且拒绝之后焦点如实报 `SplitView` |
| 启动时焦点在 shell | `window.focus = mmdm_viewport`；第一颗 `space` → `focus_before=mmdm_viewport`、`bound=true`、`lands_on=viewport_key`、`landed=viewport_key` | — | `window.focus = ApplicationWindow`；第一颗 `space` → `focus_before=ApplicationWindow`、`bound=true`、`lands_on=viewport_key`、`landed=viewport_key` | — | 成立：两边同一颗键落到同一条表行（`viewport_key`），差别只在「键盘先在谁身上」——是场景的视图状态，不是会话事实 |

结论：三类都不是「新树随口的拒绝」。前两类旧树那条答复是一条不会动的成功（键盘没进去、读回的名字甚至不是它自己），新树把它换成一句点名原因与「现在能去的六件」的拒绝；第三类是视图状态不同、键的路一样。

### 第三笔：身份变了，不是缺陷

- 两套 exe 都由 d0e65a43 建出来，所以**这一轮里没有任何身份 hex 的差异**：`digest scope=edit_data` 与 `content_digest scope=edit_data` 在两边逐字相同：空会话 7deae5f6ff015458176e0a2458620cec423b45d60b5a4eeaf35437410836492c、载入后 9b6574ccf275fe6fcca12e9861e6fae086bfb0f42aaf288ec2d4d59df6642437。
- 那条算子自己的日志就写着这个 scope 答的是身份：「… except the edit-data scope: it answers this version's identity, 64 hex digits that are not sha256…」。08 记的 `dd3072a7…` 是**换身份之前**那一版的值，不是两台 exe 之间的差；ADR 0066 之后本版是 `7deae5f6…`。这一条照实记：不是缺陷，也不是差异。
- 内容摘要那一半：内容摘要没变的证据就是界线 a——`--picture` 两例 1,232,225 B 逐字节等于基线（7e45e55a… / 8ad0c1cb…），界线 b 的手势图也逐字节相同（43401b55…）。`scope=viewport_batch` 那条在两边都被同一句拒绝（「the viewport_batch digest cannot be computed…」），逐字相同。

## 八、剩下的可见差额（逐条列名 + 量）

1. 筛选按钮尺寸：旧 124x32、新 159x47 设备像素（62x16 对 80x24 逻辑）。同一行三个按钮的间距也跟着变大。
2. 未选中筛选按钮的细边：旧边 (58,58,58) 比底 (43,43,43) 亮 15，看得见；新边 (38…44) 与底 (45,45,45) 基本同亮（−1…−7），细边看不见。Accent 与墨色两格是对的。
3. 时间视图底部横向滚动条：旧有手柄 1008x8 设备像素、(153,153,153)、在 (545,1490)；新树没有这条（行区一路铺到 y≈1499）。
4. 折叠箭头字形：旧是细 `∨`，新是一颗小实心点；`structure_view.indicator_rect` 两棵树同 (0,18,6,18)，字形不同。
5. 菜单栏项距：旧四项起于 x=33/149/265/381（项距 116 设备像素），新起于 12/84/156/229（项距 72–73）；文字宽约 50 对 46–48。
6. 菜单行旁的快捷键：09b 已收（`ShellMenuBar.qml` 的 delegate 画 `shortcut_text`）；本票没有打开菜单复测，只按 09b 的读数记。
7. 菜单勾选列偏左约 20 逻辑像素：09b/PLAN 记的账，要 `menu_model` 再给一格；本票没有打开菜单，未复测。
8. 当前帧线粗细：同色 (0,120,212)，旧 4、新 6 设备像素宽。
9. 属性面板行距：旧 98、新 92 设备像素（我的量法：同一列上字段框顶到顶；lead 记的是 98/90，方向和量级一致）。
10. 属性面板没有步进箭头：旧四元数格子右侧有一对上下箭头，新是一整行数字（06 票面已写「不复刻」及理由：QWidget 的机械件，行为已在格子里）。不阻塞。
11. 候选姿态持手时视口的骨骼 gizmo/手柄：旧树在格子里打字之后（`candidate_poses=1`）视口不再画 gizmo 圈与手柄——同一片视口与「未打字」那张差 1,422 设备像素，网格与轴还在；新树照画（`g10/palette/v-old-played-above-typed-below.png` 是旧树两张上下对照）。这条不判，见第十一节第 2 条。
12. 结构视图 `right`/`left` 也走当前行：新树 right 走 group:0 → bone:0、left 回 group:0；旧树 `current` 一直是 model:0。见第十一节第 3 条。
13. 几何类（允许不同，记着备查）：窗口两棵都是 1280x800；活画布旧 702x529、新 716x537；`--picture` 的定尺寸画布 756x543 两边相同；`window.focus` 起手旧 `mmdm_viewport`、新 `ApplicationWindow`。

## 九、必须由人眼补的一处：两个对话框

`ask_choice` / `ask_path` 长什么样，**没有机器证据**，这一处留给最后交付时的人眼：

- 门一次只答一条请求：这两个对话框是在一次调用里开的模态，端口整段时间是 `busy`；`screenshot` 是另一条请求，只能排队，等不到。
- 旧 exe 同一扇门、同一个 `busy`，也拍不到——不是新树的问题。
- 让人为了一张图去把 `modal_is_up()` 改成恒假是让产品事实说谎，09 已否掉，本票不重开。
所以本票对这两个对话框的覆盖是零张图、零条像素读数；只有 API 表里那两条声明（与旧 exe 逐字相同）与 09 记的行为读数。这一处不算「覆盖过」。

## 十、有意为之 / 框架机械工作

有意为之（不是缺陷，别再改回去）：

1. 旧 exe 的 `--picture` 没有 `--canvas`：它的 offscreen 画布本来就叫 756x543；新画布由 QML 版式决定，所以判据是「同一对像素点名同一个画布」，不是「两边画布一样大」。
2. 几何类读数不同（活画布 702x529 对 716x537、`window.focus` 起手 `mmdm_viewport` 对 `ApplicationWindow`、面板宽 246 对 240）——08/07 已裁。
3. 旧树左右键漏到 `step_frame`、新树七颗键不改帧（04b 已裁：不复刻静默改帧的漏）。
4. 旧格子对焦后不全选、新格子全选（06 已裁：不进 1:1，读数在）。
5. 按下 `ctrl+a` 在格子里 `bound=false`、`landed=""`、`accepted=true`：文字编辑器把键吃掉了，这是「键入」这条路本来的形状，两棵树相同。
6. `properties_field` 声明 18 个名字而实现只认七个姿态格（相机与形态那两条在两边都被同一句拒绝）——旧树本来就有的形状。
7. 一次发布的读数里 `publishes=273 median_us=64` 这种小中位数是「大多次发布没东西变」，不能拿去跟「播放里每一格」那一笔比。

框架机械工作（跟着两套树各自的机制走，没有语义）：`seven_steps.py` 的 `--shot` 挪到 `close` 之前（原位置在步走完之后，窗口已经关了）、`g10_*` 里那些控制端口的小工具、crop/compose 的 PIL 代码。

## 十一、报上去的四条（不是本票该修的）

1. `[PUBLISH]` 的句子说「measured as this thread's own CPU time」，实现是 `steady_clock`（墙钟）。读数不假，句子假；归 08 的读数文本。
2. 候选姿态持手时旧树视口不画骨骼 gizmo/手柄、新树画（差 1,422 设备像素；网格与轴还在）。哪一边对要裁决：这一条落在视口的「候选姿态」这条路上。
3. 新树结构视图的 `right`/`left` 会走当前行（group:0 → bone:0 → 回 group:0），旧树的 `current` 一直 model:0。04b 只裁了「不改帧」，没裁这一条；要一句裁决（复刻 QTreeView 的走进/走出，还是只留折叠展开）。
4. 未选中按钮的细边在新树里与底同亮（旧 +15、新 −1…−7）：界线 c 的第三格没对上，量在第八节第 2 条。

## 十二、这一轮没有为对等新增判据

本票没有往 `tests/` 或 `src/` 加任何判据模块，也没有新增算子；一次性对照全部落在 `.dsh` 的 scratch 脚本与这份票面里。`git status --short --untracked-files=all` 在本票收尾时只有本文件一条改动（`.dsh` 被 `.gitignore` 管着）。

> 号码注记（2026-11-18）：ADR 目录被重编成 0001–0034 一段连续号。本文里旧的 `0064`（两层各自怎么够到窗口）与 `0065`（窗口是投影不是副本）现在在 `docs/adr/0020-the-window-is-a-projection.md`；旧的 `0063`（批的名字）在 `0032`；旧的 `0066`（身份是 XXH3）在 `0014`。以 `docs/adr/summary.md` 为准。
