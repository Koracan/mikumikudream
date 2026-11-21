# 12: 窗口没有测试用旗子，python 从 stdin 读脚本

**What to build:** 删掉 GUI 的四条测试用旗子（`--call`、`--picture`、`--self-test`、`--smoke-test`），把靠它们的东西改走算子或 `python`；**一条新算子都不加**。顺带让 `python` 子命令支持从 stdin 读脚本。

**Why:** 旗子是第二个入口；而「把一拍走一遍 + 画出来 + 写文件」那种混合逻辑也不该做成一条算子——算子的功能要单一，组合是脚本的事。

**Blocked by:** 11

**Status:** done（读数在下面）

- [x] `--call`、`--picture`、`--self-test`、`--smoke-test` 连同 `call_entry.*`、`picture_probe.*`、`probes.cpp` 里那两个入口、`--help` 文本一起删。留下 `--api-json`、`--version`、`--help`、`python`、`--port`、`--no-port`。
- [x] 四条都不再是旗子：`mmdm_gui --call x` 这类行按「没有这个选项」被拒绝。
- [x] **像素证据用 `render_frame`**：两条基线与 1,232,225 B 逐字节相同（第二节）。
- [x] `--self-test` 的判据随旗子退场；`MMDM_PUBLISH_READING=1` 保留（第三节）。
- [x] 只被 `--picture` 用的死代码清掉（第六节）。
- [x] `python - [-- args...]` 两个前端都从 stdin 读整段脚本执行；`sys.argv[0]=="-"`；失败行写 `<stdin>`（第四节）。
- [x] `tools/check_portable_window.py` 菜单表读改 `python -`、臂③改 `capability_table`、落临时脚本那套删掉；`tools/portable_common.py` 同理。
- [x] 迁移后的包内检查还能红（弄假一个 `present` 演示一次，第五节）。
- [x] `mmdm.api/4` **不换号**：Visible 表一行没变（不加算子）。`--api-json` 114 条、visible 62 条，与基线逐条相同。
- [x] `docs/build/portable.md`、`docs/build/qt-gui.md`、`src/gui/interface_help.cpp` 里对这四条旗子的说法删掉。
- [x] `docs/adr/0020-the-window-is-a-projection.md` 那句如实改（第三节末）；票面点名的 `0065` **不存在**。
- [x] 六节验收全绿（第二、四、五、七、八、九节）。

工作树 `.dsh/wt/r2/g12`，分支 `gui-next/12-the-flags-are-gone`，基线 `32b1aaea`（rebase 到 main 之后），器具是 `.scratch/gui-next/harness/window.py`（`walk` / `pictures` / `hang` 三个动词）。

## 一、四条旗子没了

| 命令行 | 读数 |
|---|---|
| `mmdm_gui --call x` | `[FAIL] mmdm_gui: there is no option '--call' in this front end; the command line is --help, --version, --api-json, python, --port and --no-port; nothing was done`，rc=2 |
| `mmdm_gui --picture x` | 同上，`'--picture'`，rc=2 |
| `mmdm_gui --self-test x` | 同上，`'--self-test'`，rc=2 |
| `mmdm_gui --smoke-test x` | 同上，`'--smoke-test'`，rc=2 |

`--help` 现在只有 `--api-json` / `python <script.py|->` / `--version` / `--help` / `--port` / `--no-port` 六件，末了一段说「其余一切是算子表里的一个名字」。窗口里的 `help_usage`（`src/gui/interface_help.cpp`）是同一句话。文档里已经没有 `--screenshot` 这个说法（它本来就不存在）。

删掉的文件：`call_entry.{h,cpp}`、`picture_probe.{h,cpp}`、`probes.{h,cpp}`、`smoke.{h,cpp}`，以及它们带走的 `catalog_check.{h,cpp}` 与 `key_widgets` 里只给冒烟用的那三件（`the_key_widgets()` 留着：`capability_table` 的 `widgets[]` 读它）。

`--api-json` 因此与基线逐条相同：114 条算子（visible 62），schema `mmdm.api/4`。

## 二、像素：`render_frame` 两例

`python .scratch/gui-next/harness/window.py pictures build/mmdm_gui.exe --canvas 756x543`（一个真窗口，每一步都是一次算子调用）：

    empty 6dbc050f3c6bb9ffd08ba29edd89a4996167375450fdbee91b9f49d22c592f4a 1232225 B same
    posed 8cad552d22db0dbcd62e17498a64e257069da7da667738b68a52bd4f2f9fb9a0 1232225 B same

两条 sha256 与票面上的基线逐字节相同，各 1,232,225 B。

## 三、自检那套判据随旗子退场

`--self-test` 的两半都删干净了（`probes.cpp` 整份，261 行）：

- 「整份投影重算一遍与已发布的那份比」那条判据：删掉。
- 「这一台机器画不画得出来」那次测量（一个最小 QML 窗口加一个 Label，offscreen 320x200）：删掉。
- 三条发布读数（`quiet_us` / `one_call_us` / `ten_calls_us`）与 `[OK] gui publish` / `[OK] gui self-test` 那两行：随它一起删掉。

**保留 `MMDM_PUBLISH_READING=1`**：它本来就不是旗子。读环那七个数字仍在**窗口关掉的时候**印一行 —— 打印点一直就在 `MainWindow::`MainWindow()`，也就是 `close_window` 那条路的尽头，所以没有要挪的东西，形式与内容一个字没动：

    $ MMDM_PUBLISH_READING=1 build/mmdm_gui.exe python - < pub.py
    done
    [PUBLISH] publishes=3 scopes=3 notifies=7 samples=3 last_us=211 median_us=211 p95_us=4186
    [OK] offscreen session: released devices=0 targets=0 pipelines=0 static_geometry_uploads=0

不设这个变量时一条都不印（同一条命令里 `grep -c '^\[PUBLISH\]'` 是 0）。

**ADR 0020 那一句**现在写的是：

> 全量重算不是产品里的一条路：投影是一个纯函数，派发表就是它全部的话，保证落在这对结构上，而不落在一条「重算一遍再比一次」的判据上。

它没有假装还有判据：那条判据只能在产品里留下第二条「整份重算」的路，而这正是这一票要拆掉的东西。票面点名的 `docs/adr/0065-the-window-is-a-projection-not-a-copy.md` 在仓库里**不存在**（`docs/adr/` 只到 `0034`），这句话只有 `0020` 一处。

## 四、`python -`

`src/host/python_host.cpp` 的 `run_python_script` 认 `-`：整段脚本从标准输入读进来（在 CPython 起来之前读，起来之后 stdin 归它），用 `Py_CompileString(source, "<stdin>", Py_file_input)` 编译执行，失败行写 `<stdin>`。解析一个字没改：`-` 在 `the_script_this_line_names` 眼里就是一条路径，所以两个前端不用说第二句话。

| 命令 | 读数 |
|---|---|
| `mmdm.exe python - -- one two` | `ARGV0=-`，`ARGS=['one', 'two']`，`STATE ok= True`，rc=0 |
| `mmdm_gui.exe python - -- one two` | 同上，rc=0 |
| `mmdm.exe python -`（脚本第 3 行 `raise ValueError("boom")`） | 先印 `before`，再 `Traceback ... File "<stdin>", line 3 ... ValueError: boom` 加 `[FAIL] python script failed: <stdin> (exit 1)`，rc=1 |

注：`src/cli/script_entry.cpp` 里那份解析是 `the_script_this_line_names` 的**第二份副本**（同形同句）。它是既有的第二来源，不在这一票的文件清单里，没有动 —— 留给下一张票或 `src/cli` 的持有人。

## 五、靠它们的东西改走算子或 `python -`

`tools/check_portable_window.py`：

- **不落临时脚本了**：`write_window_path_script()` 整段删除；`run_in_the_package(..., script=...)` 把整段代码走 stdin（`argv = [exe, python, -] + arguments`），全工具一份临时文件都不写。
- 臂①（菜单接得上）与 README 的「怎么用」那一节读菜单表的那一处，从 `--call capability_table` 改成 `python -` 读 `capability_table`。
- 臂③从 `--smoke-test` 改成 `check_the_capability_table()`：每种语言各读一遍，逐条看 `widgets[].present` 与每条菜单行的 `label` 非空。**每种语言一遍仍是一个进程**：语言由窗口自己的 `set_language` 算子换（`read_the_menu_tables()`），所以这条臂的窗口冷启动与旧的 `--smoke-test` 一样是 1 次 —— 那条预算（`tests/window_ledger.py` 给 `test_11_portable_package` 的 35）量到正好 35，多一次就越界。
- `SMOKE_RE`、`TEXT_LINE_PREFIX`、`a_reading_line()` 随之删除；`tools/check_portable.py` 里转发这个名字的三处跟着改名（import、`__all__`、调用点）。`tools/portable_common.py` 只改一句注释（菜单表从哪读）。

包内读数：

    [OK] every menu row that lands on a call names an operator this build registers (32 row(s), 30 of them calls, schema mmdm.api/4)
    [OK] the menu of MikuMikuDream.exe is wired: 32 row(s), every landing an operator of this build or a script the package carries
    [OK] the packaged window builds its widget tree and every menu row carries its text (18 of 18 key widgets present, 32 menu row(s), language en)
    [OK] the packaged window builds its widget tree and every menu row carries its text (18 of 18 key widgets present, 32 menu row(s), language zh)

包里那份 `python -` 读通了（就在暂存树上跑，cwd 在包外）：

    MikuMikuDream.exe python - -- alpha beta
    [INFO] embedded CPython 3.14.6 (...home=.../stage/MikuMikuDream-0.1.0-win64-portable/python)
    IN-PACKAGE ARGV0=- ARGS=['alpha', 'beta']
    [PACKAGED] ok=True widgets=18 present=18 menu=32 lang=['en', 'zh']
    rc=0

**反证（`present` 弄假）**：把 `the_capability_text()` 里 `mmdm_viewport` 那一格的 `present` 写死成 `false`，重跑便携构建、把新的 `mmdm_gui.exe` 换进暂存树，同一条臂：

    rc= 2
    [FAIL] these key widgets are not in the tree the packaged window builds (en, 1 of 18 missing): mmdm_viewport
    [FAIL] these key widgets are not in the tree the packaged window builds (zh, 1 of 18 missing): mmdm_viewport

改回来、重跑 `mise run pack`：那两条 `[OK]` 回来，zip 与改坏之前逐字节相同（`3edf1457...`）。

## 六、只被 `--picture` 用的死代码

`git grep` 逐个查过读者（`screenshot` / `render_frame` / `beat_viewport` 一个都不用它）：

| 删掉的 | 查过的读者 | 结论 |
|---|---|---|
| `Viewport::set_the_picture_canvas(const QSize &)` | 只有 `picture_probe.cpp`（已删） | 删 |
| `Viewport::the_picture_canvas() const` | 只有 `the_frame_of_the_picture()` | 删 |
| `Viewport::the_frame_of_the_picture()` | 只有 `picture_probe.cpp`（已删） | 删 |
| `Viewport::picture_canvas_`（成员） | 上面三处 | 删 |
| `Viewport::the_canvas()` 里「`picture_canvas_` 非空就用它」那一段 | `beat_viewport`（`interface_viewport.cpp`）读 `the_canvas()` | 留函数，去掉那一段 |

留着的：`the_offscreen_frame_in_hand()`（`gpu_frame.cpp` 自己在用）、`Viewport::the_pixels()`、`the_frame_of_the_batch()`（控件自己那一拍在用）、`beat_viewport`。

## 七、真窗口

`python .scratch/gui-next/harness/window.py walk build/mmdm_gui.exe --shots <目录>`：

    STEP window  ok   {"name": "mmdm_main_window", "title": "MikuMikuDream", "visible": true, "width": 1280, "height": 800, ...}
    STEP import  ok   add_model content-rich.pmx
    STEP motion  ok   open_motion append-keys.vmd
    STEP select  ok   select_bone #1 (left foot)
    STEP scrub   ok   set_frame: the session stands on frame 12 of [0, 20]
    STEP play    ok   play_pause: the playback runs
    STEP type    ok   properties_field component=px phase=typing text=0.5
    SHOT .../window.png bytes=372503
    EXITCODE: 0 (0x0)

`python .scratch/gui-next/harness/window.py hang build/mmdm_gui.exe 5 3 --label "hang_rate 5 3"`：

    run 0: 4.71s
    run 1: 5.07s
    run 2: 4.76s
    run 3: 4.97s
    run 4: 4.92s
    hang_rate 5 3: 0/5 runs hung

`window.py` 那个 `hang` 动词的判据原来写的是 `answer.get("status") != "ok"`，而 `call()` 交回来的是**算子答案**
（有 `ok`、没有 `status`），于是一次都没挂的五跑被它报成 `5/5 runs hung`。这不是产品的读数，是器具自己的判据错了一处：
改成「信封的 `status` 不是 ok，或者答案的 `ok` 不是真」之后同一份 exe 上是 `0/5`。
器具没有上锁，所以三个动词是一次一个跑完的 —— 同一时刻只有一个真窗口。

## 八、包：条目数与字节数

`mise run pack` 两次都是同一枚 zip（逐字节可复现）：

    299 entries, 35980842 bytes, sha256=3edf1457c313861757cba89b3770b7e7213ec0540e2604d7e1ebb8a7fe025c52

**条目数：299 -> 299，一份没多、一份没少**（两份 zip 的文件名集合完全相等）。字节按文件逐条对：

| 文件 | 那一份（11-17 的 zip） | 这一份 | 差 | 是谁 |
|---|---|---|---|---|
| `MikuMikuDream.exe` | 7,651,840 | 7,486,464 | -165,376 | 这一票 -102,368（同一台机器：main HEAD 的便携构建 7,588,352 -> 这一份 7,486,464），其余 -63,008 是 11-17 之后 main 上的改动 |
| `mmdm.exe` | 5,918,208 | 5,856,256 | -61,952 | 这一票 -6,144（5,862,400 -> 5,856,256），其余 -55,808 同上 |
| `docs/PYTHON-API.md` | 59,567 | 59,477 | -90 | 不是这一票：那几个 hunk 全是 `push_checkpoint` / `undo` / `redo` 的 data 少一格 `deltas`，以及 `mmdm.api/3 -> /4` 那一行 |
| `docs/SKILL.md` | 10,858 | 10,806 | -52 | 同上：它是那份文档的行号指针，指针跟着上一行的长度动 |
| `licenses/LICENSE` | 1,064 | 1,085 | +21 | 不是这一票 |
| `licenses/THIRD_PARTY_NOTICES` | 42,287 | 7,020 | -35,267 | 不是这一票（那份文本在 main 上换了写法） |
| `manifest.json` | 130,672 | 130,670 | -2 | 跟着上面几条的大小走 |

`docs/PYTHON-API-INTERNAL.md` 这一份**逐字节没动**：这一票没给算子表加任何一条。

**为什么会有「不是这一票」的那些**：11-17 那份 zip 比 main 的 HEAD 还老 —— 它自己包内 `PYTHON-API.md` 写着 `machine-readable exit schema: mmdm.api/3`，而这一份（以及 main HEAD 那枚便携 exe）是 `mmdm.api/4`。所以那 36,060,289 B 不是「改名前那一刻的 main」，中间还夹着别人的几次提交；能逐条归到这一票头上的是表里标了「这一票」的那两行。

## 九、测试与 lint

    mise run lint                -> rc=0（[lint] $ python scripts/lint/source_hygiene.py --all，无一条输出）
    mise run test --tier fast    -> cases=89 passed=89 failed=0 errored=0 skipped=0 unknown=0 => green（dirty=no, stale=no）
    mise run test --tier full    -> cases=151 passed=151 failed=0 errored=0 skipped=0 unknown=0 => green（dirty=yes, stale=no）

两条都是 `mise run test --tier ...` 自己建的那一份产物，跑完自报 `dirty=no, stale=no`，tip 是 `0f07ffcb`（之后只改过这一页）。`test_11_portable_package` 的窗口冷启动是
`35 / 预算 35`，与基线同一格。

> 号码注记（2026-11-18）：ADR 目录被重编成 0001–0034 一段连续号。本文里旧的 `0064`（两层各自怎么够到窗口）与 `0065`（窗口是投影不是副本）现在在 `docs/adr/0020-the-window-is-a-projection.md`；旧的 `0063`（批的名字）在 `0032`；旧的 `0066`（身份是 XXH3）在 `0014`。以 `docs/adr/summary.md` 为准。
