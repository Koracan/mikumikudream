# 01: viewport_render --shot 画出的是空场景（窗口拿空装配盖掉了数据路径那一批）

**What to build:** 让 `mmdm_gui.exe viewport_render --model ... --motion ... --shot <png>` 在真窗口上写出**它当帧画的那一帧**，而不是只有清屏色的空图。

**证据（渲染系统那一批的票 05 在实现时测的，未修）**

- 同一条命令、同一模型：`--shot` 写出的 PNG 只有一种颜色（报告行 `colors=1`，唯一颜色就是清屏色），同一模型走 `window_probe --shot` 拍的整窗图是画得出来的（`colors=245`，两块材质色各上万像素）。
- 不是 `QRhiWidget::grabFramebuffer` 抓错了帧：Qt 那个函数会先 `q->render(cb)` 再 `readBackTexture`，抓到的正是那次重画的帧。
- 真实成因链（临时埋点实测，已撤）：第一帧 `drawn=2`、`scene_instances=2`；之后每帧 `drawn=0`、`scene_instances=0`、`identity=''`。即 `MainWindow::the_viewport_pixels_moved()` -> `show_the_session_now()` -> `session_.assemble_viewport()` 在**没有会话**时交出一份空装配，`hand_over_session_scene(ViewportScene{})` 把数据路径那一批盖掉。`viewport_render` 只调 `set_scene`，没有把这一批送进会话。

**Blocked by:** None

**Status:** done

- [x] 真窗口上 `viewport_render --shot` 的 PNG 里模型像素数大于零，且与同一次跑里 `window_probe --shot` 那张整窗图里模型占视口高度的比例对得上（容差写清，同一次跑内两臂之差，不比存盘基线）
- [x] 离屏平台上仍是既有口径：具名拒绝且不留 PNG（那一条判据不许因为这次改动变松）
- [x] 反证：把空装配盖回去（或让入口不再把这一批送进会话），第一条判据必须红并点名图里没有模型像素
- [x] 判据仍走产品自己的前端（窗口那一跑的结构化读数与盘上产物），不新开内部接缝

**为什么单独记一票：** 它不属于渲染系统那八张票的任何一张（票 05 只抽核心、不改行为；票 06 只加 gpu 成员与背景色），而是那条既有入口自己的缺陷。

## Report

### 先核对票面（量到的与票面写的不完全一样）

票面的**成因链是对的**，两处数字与本机实测不符，记在这里：

- 票面说空场景那张 PNG "只有一种颜色（`colors=1`）"。本机实测是 **`colors=3`**：清屏色（63,63,63）之外还有两根退化了的坐标轴（(219,46,46) 一行、(51,209,51) 一列）。空场景的相机矩阵是退化的，网格整片塌掉，坐标轴塌成一行一列。结论不变（模型不在图里），但"只有一种颜色"这句不成立。
- 票面说 `window_probe --shot` 那张整窗图里"两块材质色各上万像素"。本机实测 `colors=245` 与票面一致，但**那两块不是模型的材质**：`chain-hang` 的模型只有 0.4 单位、放在原点，而这一份动作的相机是 look_at=(0,8,0)、距离 25 —— 模型的 NDC y 是 -1.11..-1.13，**在视锥之外**（算出来的，不是看出来的）。那张整窗图里根本没有模型；那两块上万像素的灰是窗口底色与停靠面板。

票面说"不是 `grabFramebuffer` 抓错了帧"：对，抓的就是那次重画的帧，而那一次重画画的是**已经被盖掉的那份空场景**。

成因链用产品已有的那条注入复核过（`$MMDM_VIEWPORT_IGNORE_GEOMETRY=1`：像素变了不再重交画面）：

```
注入前：[OK] gui viewport shot: ... colors=3  ... uploaded_identity=
注入后：[OK] gui viewport shot: ... colors=4  ... uploaded_identity=frame:0/start:0/preview:data-path/sequence:0/edit:0/instances:2/vertices:48/indices:144
```

（注入后那张图与本票修好之后写出的那张逐字节相同，sha256=bd2137f4f5e6ffde0a77d4e36a74dea83951d55b3e6b216af1573997a226d8e1。）

### 改了什么（逐个文件）

- `src/session/app_session.h`：会话多一条 `hand_the_batch_in(ViewportScene batch)` 与它那一份（`handed_batch_` / `has_handed_batch_`）。
- `src/session/app_session_view.cpp`：`assemble_viewport()` 在**没有会话**时交出的不再是"没有东西可画"，而是**交给会话的那一批**（会话是唯一交画面的来源这一条本来就成立，这一票只是让这一条入口也走它）。
- `src/gui/viewport_cli.cpp`：`viewport_render` 不再把那一批直接塞给控件（`viewport->set_scene(scene)`），而是交给会话，再由窗口按平常那条路交出去（`window.sync_viewport_to_session()`）。窗口下一次重交画面（像素变了就重交）交出来的还是这一批，不会被一份空装配盖掉。
- `tests/test_181_the_shot_entry_draws_the_frame.py`（新）：这一票的判据。
- `tests/window_ledger.py`：新模块起四次窗口（两条渲染那一跑 + 一条探针那一跑 + 一条无头那一跑），在窗口冷启动预算表与宿主分布表里各登记一行（理由写在表里）。

产品面没有新开关、没有新的一格、没有新的接缝：`--shot` 的参数表、`--output` 那份 JSON 与退出码一个字没改。

### 判据（tests/test_181_the_shot_entry_draws_the_frame.py）

射程：产品的两条入口（`viewport_render` 与 `window_probe`）、它们写下的 PNG，以及它们自己报的那几格（上传上去的那一批的身份、视口在整窗图里的位置与它自己的那一对像素）。**不读源码，不读墙钟**（这一条判据里没有一处取钟、没有一处等待、一个时长都没当判据）。

模型像素是**差分**出来的：同一条命令再画一张，那一次两个实例挪到相机背后（这一份动作没有相机键，相机在 z=-45 朝 +z 看），于是两张不一样的地方就是模型（网格与坐标轴在两张里一模一样，相机也没动过）。差分出来的那几个彩色的像素就是模型自己的颜色（网格是灰的；坐标轴虽然也是彩的，但它在两张里一模一样，不在差分里）。

- `test_the_shot_holds_the_model`：入口写下的那张图与"模型挪到相机背后"的那一张必须不一样（不一样的地方就是模型），并且图里模型像素大于零。
- `test_the_batch_that_was_uploaded_is_the_one_the_entry_assembled`：入口自报的那一格 `uploaded_identity` 不许是空的，且要与它自报的 `scene_identity` 一样（窗口交上去的不是它装配出来的那一批）。
- `test_the_model_takes_the_same_share_of_the_viewport_as_in_the_window`：模型占视口高度的那一份，两臂之差不超过 **0.02**（视口高度的两个百分点）。同一次跑内的两臂之差，不与存盘基线比。
- `test_a_picture_without_the_model_is_red_and_names_it`（**反例臂**）：那张"模型在相机背后"的图上，同一条判据必须红，并点名图里没有模型像素。
- `test_the_offscreen_platform_still_refuses_by_name_and_leaves_no_png`：无头那一份照旧具名拒绝（"has no RHI at all"），且不留 PNG。

两臂的模型占视口高度的那一份本机实测**逐位相同**：渲染那一跑 0.1664（视口高 1286 设备像素，行 536..749），整窗那一跑 0.1664（视口高 643 逻辑像素，行 268..374）—— 两臂画的是同一个模型、同一台相机，视锥的竖直张角不随宽高比变，所以竖直那一份该是同一份。

### 反证（票面点名的那一条）：让入口不再把这一批送进会话

做法：把 `src/gui/viewport_cli.cpp` 那两行换回老样子（`viewport->set_scene(scene)`，不交给会话），重编，跑同一条判据。

红（`mise run test --pattern 'test_181*'`，读数文件 `build/test-results/20261022T025244Z-pattern-j8.txt`）：

```
[FAIL] test_the_shot_holds_the_model: AssertionError: [] is not true : the shot and the same shot with the model moved behind the camera are the very same picture: there is no model in the one the entry wrote
[FAIL] test_the_batch_that_was_uploaded_is_the_one_the_entry_assembled: AssertionError: '' is not true : the entry reported no uploaded identity at all: the batch that reached the device is not the one it assembled (the window handed over something else)
[FAIL] test_the_model_takes_the_same_share_of_the_viewport_as_in_the_window: AssertionError: Lists differ: ['the shot holds no model pixels at all: the picture the entry wrote is the empty scene (the model is not in it), so it is not the frame that was drawn'] != []
counts: cases=5 passed=2 failed=3 errored=0 skipped=0 unknown=0 => not green
```

红里点了名：图里没有模型像素（第一条），以及上传上去的那一批身份是空的（第二条）。

修好（把那两行还原，重编）→ 绿（读数文件 `build/test-results/20261022T025402Z-pattern-j8.txt`：5 cases，0 failed）。

### 验收

- `mise run build` → OK。
- `mise run test --pattern 'test_14_viewport|test_88_viewport_entries|test_89_session_source_group|test_181_the_shot_entry_draws_the_frame|test_87_gui_entries'` → 133 cases，0 failed；读数文件 `build/test-results/20261022T024010Z-pattern-j8.txt`。
- `mise run test`（快档）→ 3144 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261022T031049Z-fast-j8.txt`。（另一次快档跑（`20261022T030314Z-fast-j8.txt`）有 1 条“没产出判定”：`--help export_baked_vmd` 那一次读回来是空的（0 个字符，stderr 也是空），那一读数自己说“这一跑读数短了一截，什么都没判”，与产品无关；那一跑我同时在运另一个窗口进程（手工跑的 gizmo_window），单独重跑那一模块是绿的（`20261022T030626Z-pattern-j8.txt`）。本票的验收引的是清静那一跑。
- `mise run test --tier self-test`（这一票动了测试机器那一半：判据与窗口冷启动预算表）→ 451 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261022T024955Z-self-test-j8.txt`。
- `mise run test --pattern 'test_181*'` → 5 cases，0 failed；读数文件 `build/test-results/20261022T025402Z-pattern-j8.txt`（这一跑里那个模块起 4 次窗口，预算 4）。

### 边界（做不了 / 想改但不在本票文件清单里的）

- **相机的那一对像素与视口自己那一对不是同一对**：数据路径那一批是按请求里那一对（默认 1280x800，宽高比 1.6）装配出来的，视口控件自己那一对是 702x643（宽高比 1.09），所以画出来的那张图在横向上被压窄了（竖直那一份不受影响，本票判的就是竖直那一份）。这是这一条入口一直就有的形状（老样子也是把那一批按请求那一对装配出来的），会话那条路装配时用的是控件真实的那一对。要让这一条入口也按真实像素装配，得让会话按控件那一对重新装配那一批（重新读模型、重新蒙皮），那是另一件事，不在本票清单里。
- **模型选的是 `material-facts`**：`chain-hang` 的模型在视锥之外（相机看的是原点上方 8 个单位，模型只有 0.4 个单位在原点上），拿它判"模型像素大于零"判的是一件永远不成立的事——那张图里模型永远不在。
- **两个实例**：数据路径默认两个实例（第二个平移 12,0,0），第二个在宽高比 1.6 下有一点露在右边；竖直那一份不受影响。
- **同形的另一条入口没有这个毛病**：`gizmo_window` 也把那一批直接塞给控件（`src/gui/gizmo_cli.cpp`），但它把视口那一对像素钉死（`setFixedSize`），窗口自己那一次 resize 先把同一对像素交给会话，于是视口那一次 resize 看见的是“没变”，空装配没有机会盖掉它（实测：上传 1 次，身份是它自己装配的那一批，78 色）。这一条入口的视口那一对（702x643）与窗口那一对（1280x800）不是同一对，所以它被盖掉了。
- 判据没有新开内部接缝：全部读数都是产品自己报的那几格与盘上那两张 PNG。
