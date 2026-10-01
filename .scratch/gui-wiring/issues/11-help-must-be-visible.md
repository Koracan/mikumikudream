# 11: Help 的「用法」「关于」真的有用（点下去看得见）

**What to build:** 让 Help 的两项在**真窗口里**真的显示东西：用法 = 与命令行同一份来源的用法文本；关于 = 版本 / Qt / 平台 / 许可与源码获取路径（ADR-0005 的义务要在这里够得着）。

**Blocked by:** 09

**Status:** done

## 为什么（根因已读代码确认）

用户报："Help 的用法和关于无作用"。我读了实现：AppSession::help_usage() / help_about() **确实**返回了 ok=1 与一段 message，也**确实**追加了一行命令日志 —— 但窗口里**没有任何东西显示它**：状态栏那一行只放会话状态（state_text()），那段话的唯一消费者是**探针**。

⇒ 这就是"只有探针看得见的功能"：命令是好的，**接线**缺了最后一步。

## 交付物

| 文件 | 作用 |
|---|---|
| src/gui/shell.{h,cpp} | 交互路径（真窗口）把结论显示出来（一个真的对话框 / 面板文本），**无头路径绝不弹模态框**（会挂住）；状态栏也放它（这样无头与真窗口都看得见一条） |
| src/gui/app_session.{h,cpp} | 用法文本的来源**一处**：与窗口自己那份 --help 的用法**同源**（不许手抄第二份）；关于文本补上许可与源码获取路径 |
| src/gui/usage_text.{h,cpp}（可选） | 若现在用法文本在两处（main.cpp 的 usage 与 app_session.cpp 的 message），把"只有一份"这件事做成代码事实 |
| tests/test_67_help_is_visible.py（新） | 正控 + 失败路径 + 反证 |
| docs/build/qt-gui.md | Help 两项显示什么、无头下怎么判、"人看得见的那一步"是怎么被判的 |

## 验收清单

- [ ] **一处来源**：Help → 用法 的文本与窗口 --help 的用法**同源**（判据比它们逐字 / 比它们出自同一函数；漂一个字就红）。
- [ ] **关于**必须含：版本、Qt build/runtime、平台、**许可与源码获取路径**（便携包内 licenses/ 那一套，ADR-0005）—— 每项都要判据（缺一项 ⇒ 红）。
- [ ] **无头不弹框**：把"显示还是不显示"做成**纯函数**（输入：平台 / 是否交互；输出：显示 / 只记日志），探针判这个函数的结论；真窗口那条路手工跑一次并把"看见什么"写进票面。
- [ ] **状态栏看得见**：无头下触发之后，状态栏那一行必须能读到达结论（不是只进日志），判据读活控件文本（照票 03 的 [PANEL] 形状）。
- [ ] 失败路径：无头（没有窗口）触发 ⇒ 走"只记日志"那一支并**说明为什么**；未知动作名 ⇒ 点名拒绝。
- [ ] 反证（真做，至少两条，共用同一个判据函数）：A 把用法文本改成**手抄的第二份**并让它漂一行 ⇒ 同源判据红；B 把关于文本里的许可路径删掉 ⇒ 红（点名缺哪一项）。
- [ ] 契约：动作清单只**增**不减；key widgets 若变就记账；不许新增 skip；票 12（导出进度）不许顺手做。
- [ ] 全量 ⇒ OK + [SKIP-CENSUS] 跳过 0 条；票面写计数账。

## 纪律

1. 无头下**绝不允许**模态框（票 01/02 已经立过，继续）。
2. "人看得见的那一步"必须有**无头能判的替身**（显示决策 + 载荷文本），不许只剩"手工点过"这一句。
3. 用法文本不许出现第二份（同源是判据，不是口号）。

## Comments

### 2026-10-02 实现（分支 `impl/gui11-help-must-be-visible`，基线 `master @ f92ad97`）

**实现提交：** `3147013a9e68667608e0fcbb450466cde7e83646`（本文件之外的全部改动）
**票面提交：** 本文件的那一个提交（装不下它自己的 sha；回报里给出）
**工作树：** `.dsh/wt/t-gui11`（主检出的 HEAD 全程是 `f92ad97`，没动过）

**★ 一条口径更正（上游在本票实施中途下的规矩，优先于票面交付物表里"docs/build/qt-gui.md"那一行）★**
`docs/build/qt-gui.md` 的本分只有两件：怎么配 Qt 编译环境、怎么编译/打包；GUI 的实现与使用细节**不进 docs**。
所以：**我没有改任何 docs**（一开始往 `docs/build/qt-gui.md` 加过一节，已经 `git checkout --` 还原到基线，
现在那份文件与 `f92ad97` 逐字节相同）；"Help 两项显示什么 / 无头怎么判 / 显示决策怎么被判"全部写在**本票面**里。
判据也不依赖任何文档文本：同源那一条的两边都是**代码**（`usage_text()` 的两条出口），见 §2。

#### 1. 交付物（逐件）

| 文件 | 做了什么 |
|---|---|
| `src/gui/usage_text.{h,cpp}`（新） | ① `usage_text()` = 用法文本的**唯一**来源（`--help` 打的就是它，Help → 用法 显示的也是它）；② `one_line()`（多行 → 一行；状态栏那一行用它）；③ **纯函数** `help_display_decision(headless, interactive)` → `show` / `log-only` + **点名理由** |
| `src/gui/app_session.{h,cpp}` | `AppOutcome::help_payload` / `help_kind`（把"要显示的那段话"从 message 里分出来）；`help_usage()` 的载荷 = `usage_text()`（**不手抄**）；`help_about()` 的载荷 = `about_text()`（新：版本 / Qt build+runtime / 平台 / **许可与源码获取路径**）+ `physics_state_text()`（与 message 同一份拼写 ⇒ 票 09 那条判据一个字没动） |
| `src/gui/shell.{h,cpp}` | 帮助面板 `mmdm_dock_help` / `mmdm_help_text`（底部一块自己的区域；默认隐藏）；`apply_outcome` 把载荷**逐字**写进面板、并把载荷折成一行接在状态栏会话状态后面；`show_help_payload()` 走纯函数（`show` ⇒ 亮面板；`log-only` ⇒ 一个控件都不碰）；`HelpDisplayReport`（探针读的账） |
| `src/gui/main.cpp` | `printUsage()` 只剩 `fputs(usage_text())`；版本改用 `MMDM_VERSION`（顶层 `project(VERSION)`）；新增 `[HELP]` / `[HELP-PAYLOAD]` 两行字据；`check_window_op()` 加第 ⑤⑥ 条（无头必须 log-only 且不亮面板 / 面板活文本 == 载荷 / 状态栏读得到载荷 / 用法载荷必须**就是** `usage_text()`） |
| `src/gui/CMakeLists.txt` | `target_compile_definitions(mmdm_gui PRIVATE MMDM_VERSION="${PROJECT_VERSION}")` —— 版本只有一处来源（与 `src/report` 的 manifest 同源） |
| `tests/test_67_help_is_visible.py`（新，27 条） | ① 同源（与 `--help` 逐字节）/ ② 关于四样（**缺哪项点名哪项**）/ ③ 无头不弹框（纯函数真值表）/ ④ 状态栏看得见（**活控件**文本）/ 失败路径 / 契约 |
| **★** `tools/portable_common.py` | **我改了别人的两行**：`WALKTHROUGH_NOTES` 里那两句人话（原来只有「用法说明」/「版本与平台」六个字，而当时点下去其实什么都不显示）改成"点下去看得见什么"。理由：说明书与产品漂了就是错的（那一段是按"清单里多一项没一句人话就打包红"那条规矩维护的）。 |
| 不是这个票动的 | 票 12（导出进度 / UI 线程）**一个字没碰**；动作清单**一项都没加**（Help 那两项本来就在）；`key_widgets()` 13/13 一个字没动（帮助面板**不进**那张表：它默认隐藏，而 `KeyKind::Widget` 要求"可见"）；**docs 一个字没动**（见上面的口径更正） |

#### 2. 一处来源（用法文本搬家 = 零漂移，判据逐字节）

用法文本原来住在 `main.cpp` 的 `printUsage()` 里（4795 字节的字面量）。搬家**用一个脚本原样搬**
（读出那个 `printf` 的格式串字面量，一个转义都不动地放进 `usage_text.cpp`），搬完先对账 ——
拿**搬家之前**那份构建（主检出 master 的 `build/mmdm_gui.exe`）的 `--help` 与新构建的 `--help` 比：

~~~text
$ build/mmdm_gui.exe --help > build/logs/help-before.txt        （搬家之前：主检出 master 的构建）
$ .dsh/wt/t-gui11/build/mmdm_gui.exe --help > build/logs/help-after.txt   （搬家之后：本票的构建）
$ diff build/logs/help-before.txt build/logs/help-after.txt
IDENTICAL: --help 与搬家之前逐字节相同
5cf12a2fc1c05989e5959c8e9e157bc2ac7d6669673fb03b2693b71649728b36 *build/logs/help-before.txt
5cf12a2fc1c05989e5959c8e9e157bc2ac7d6669673fb03b2693b71649728b36 *build/logs/help-after.txt
~~~

**判据**（`tests/test_67_help_is_visible.py` 的 `same_source_problem()`，正控与反证 A **共用这一个**函数）：

* 一边 = `mmdm_gui --help` 的 **stdout**（同一个 `usage_text()` 的另一条出口，另一个进程）；
* 一边 = 窗口探针 `[HELP-PAYLOAD]` begin/end 之间那段**原样**载荷（= 结论里的 `help_payload`，也就是
  面板 / 状态栏显示的那一份）；
* 逐字节比 + 两边各自算 sha256（Python `hashlib` vs C++ `mmdm::Sha256`）—— 两条独立通道。

无头跑一次（原始行，`--profile none`）：

~~~text
[HELP] window op 0 kind=usage platform=offscreen headless=1 interactive=1 display=log-only reason='无头（platform=offscreen）：没有窗口可以显示面板、也没有人点得动模态对话框（票 02 的规矩：无头下模态 exec() 会永远等下去）⇒ 只记日志：结论进状态栏那一行 + 命令日志，完整文本留在帮助面板里（不亮出来）。' display_calls=1 shown=0 panel_found=1 panel_visible=0 payload_bytes=17231 payload_lines=162 payload_sha256=d5cf8b6cd601b99da98602078d091be2dad082fe9e4fda329554b13314e31fc5 panel_text_bytes=17231 panel_text_sha256=d5cf8b6cd601b99da98602078d091be2dad082fe9e4fda329554b13314e31fc5 panel_text_matches_payload=1 statusbar_has_payload=1 truth_table=headless:log-only,hidden:log-only,window:show
[HELP-PAYLOAD] window op 0 kind=usage begin bytes=17231 lines=162 sha256=d5cf8b6cd601b99da98602078d091be2dad082fe9e4fda329554b13314e31fc5
用法：mmdm_gui [--version|-v] [--self-test] [--smoke-test] …
[HELP-PAYLOAD] window op 0 kind=usage end
~~~

（`payload_bytes=17231` 是 **LF** 字节；磁盘上那份 `--help` 重定向文件是 17393 字节 = 162 行 × CRLF。
测试比的是**同一套换行归一化之后**的文本与 sha256 —— 两边都是同一份字节。）

#### 3. 「关于」：四样 + 每样一条判据（缺哪项点名哪项）

`AppSession::about_text()`（`src/gui/app_session.cpp`）里逐项写着：版本（`MMDM_VERSION`）/
Qt build+runtime / 平台 / 许可与源码获取路径。**期望值不许是本文件猜的**：
版本与 Qt 来自 `mmdm_gui --version`（产品的另一条出口），平台来自探针自己打的那一格
（`[INFO] gui window probe: platform=…`）。判据函数 `missing_about_items()`（正控与反证 B 共用）：

~~~text
[HELP-PAYLOAD] window op 1 kind=about begin bytes=998 lines=9 sha256=92f8c0cff45cc5ac7a62280d4b00594dd79ec1a53ef05ca8bab483862925a243
关于 MikuMikuDream（默认窗口里的会话外壳）
  版本：0.1.0（与 mmdm_gui --version 同一份来源：顶层 CMakeLists 的 project(VERSION)）
  Qt：build 6.11.2 / runtime 6.11.2（**动态链接**：ADR-0005 要求终端用户能替换 Qt 库；静态链接是发布阻断项）
  平台：offscreen
  物理预览：还没有会话；默认的那一份是 'stable'（View → 物理预览 可以就地切换；预览与导出用的是同一个 profile）
  许可：本项目 MIT（licenses/LICENSE）；第三方声明与全部许可正文 licenses/THIRD_PARTY_NOTICES
        Qt 6 是 LGPLv3 的库（LGPLv3 叠在 GPLv3 上，两份正文都要能拿到）：licenses/Qt-LGPL-3.0.txt + licenses/Qt-GPL-3.0.txt
  源码获取路径：licenses/Qt-SOURCE-OFFER.txt（LGPLv3 要求的「可替换库 + 取回对应源码」的途径；Qt 6.11.2 源码 tarball 的 URL 与 md5 记在 docs/build/qt-gui.md）
  会话状态见状态栏那一行（state_text() 的唯一拼写）。
[HELP-PAYLOAD] window op 1 kind=about end
~~~

* 九条判据（版本 / Qt build / Qt runtime / 平台 / MIT 正文 / 第三方声明 / LGPLv3 正文 / GPLv3 正文 /
  源码获取路径）—— 每一条都是"这个字符串在载荷里"；
* **点名的东西要真的到得了包里**：包内路径与仓库路径**不是同一个**（`licenses/LICENSE` 在仓库里叫
  `LICENSE`），所以测试从**打包配方**（`tools/portable_common.py` 的清单）读那份「包内路径 <- 仓库路径」
  映射，再判映射指的那份文件在不在；`licenses/Qt-SOURCE-OFFER.txt` 是打包时**生成**的（不在仓库里）⇒
  判"配方里点了它的名"；
* 手工对过一次"包里真的长这样"：主检出那份 stage（master 的打包配方产出）的 `licenses/` 里是
  `LICENSE` / `THIRD_PARTY_NOTICES` / `Qt-LGPL-3.0.txt` / `Qt-GPL-3.0.txt` / `Qt-SOURCE-OFFER.txt`
  （+ `Python-PSF-LICENSE.txt`，那个不在「关于」点名的范围内）—— 与「关于」点的那几条一一对上。

#### 4. 无头不弹框（纯函数 + 真值表）

`help_display_decision(headless, interactive)`（`src/gui/usage_text.h`，**无 Qt、无副作用**）：
平台先判 —— 无头 ⇒ `log-only`（票 02 的规矩：无头下模态 `exec()` 会永远等下去）；真平台 + 窗口可见 ⇒ `show`。
探针把**三种输入组合**的结论一起印出来（`truth_table=`），测试自己写一份期望：

~~~text
truth_table=headless:log-only,hidden:log-only,window:show
display=log-only  reason='无头（platform=offscreen）：…（票 02 的规矩：无头下模态 exec() 会永远等下去）⇒ 只记日志：结论进状态栏那一行 + 命令日志，完整文本留在帮助面板里（不亮出来）。'
shown=0  panel_visible=0  panel_found=1
~~~

注意 `interactive=1` 那一格：无头下 `window.show()` 也真的调过（探针建的就是同一棵树）—— 平台那一格**先判**，
所以"无头 + 可见"这个组合仍然是 `log-only`（这正是"无头绝不弹框"那条要求的形状）。
`show` 那一支只有 `show()`（**非模态**：本票没有一行 `exec()`）。

#### 5. 状态栏看得见（活控件文本，不是日志）

无头下触发之后，状态栏那一行 = `会话：<state_text>；Help → 用法：<载荷折成一行>`（票 01 的前缀一个字没动）：

~~~text
[STATUS] window op 0 path=- from_queue=0 statusbar=会话：has_session=0 has_model=0 has_motion=0 frame=-1 start=0 end=0 load_end=0 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=0 commands=1 model='' from_project=0 project='' profile=- profile_origin=- physics=off substeps=0；Help → 用法：用法：mmdm_gui [--version|-v] [--self-test] …
[HELP] … panel_text_matches_payload=1 statusbar_has_payload=1
~~~

* 判据读的是**活控件**（`QStatusBar::currentMessage()`），而且**逐字**：载荷折成一行之后**接在末尾**，
  测试比的是 `status.endswith(flatten(payload))`（**不截断** —— 截断会让"漂一个字"在屏幕上藏起来）；
* 折叠规则只有一份（`gui/usage_text.h` 的 `one_line()`：换行 → `" / "`），测试按同一条规则读回来；
* 探针自己那一条（`check_window_op()` 第 ⑤ 条）也判同一件事：状态栏尾部必须就是折成一行的载荷。

#### 6. 真窗口手工跑（**看见什么**）

`QT_QPA_PLATFORM=windows`（真 D3D11），两次都 `rc=0`、`ledger=real`：

~~~text
$ set QT_QPA_PLATFORM=windows
$ build\mmdm_gui.exe --window-probe --profile none ^
      --window-op open-model:assets/fixtures/single-joint-pendulum.pmx ^
      --window-op trigger:mmdm_action_help_usage --window-shot build\test-tmp\t67-manual\help-usage.png
[HELP] window op 1 kind=usage platform=windows headless=0 interactive=1 display=show reason='真窗口 + 窗口可见 ⇒ 把帮助面板亮出来（非模态：绝不 exec()…）。' display_calls=1 shown=1 panel_found=1 panel_visible=1 payload_bytes=17231 …
[PIXELS] window op 1 widget=750x432 assembly=750x651 picking=750x651 matched=0 assembly_aspect=1.15207374 picking_aspect=1.15207373
[OK] gui screenshot: path=…\help-usage.png size=1280x800 bytes=170626 sha256=7cb5fcea40dd3592e2b91fb9b970f6d0f2c85738c6e124d1dcd79142a6025252 colors=275 nonblank=true scaled=1 platform=windows fontdir=none
[OK] gui window probe: actions=16 ops=2 log_lines=2 viewport=750x432 uploads=2 ledger=real
~~~

（`help_about` 那次同样：`display=show shown=1 panel_visible=1`、`[PIXELS] matched=0`，PNG `162624` 字节
`sha256=4847ec10030ba28d47e18af047b2…`。）

**看见什么**（两张 PNG 我都看了；它们**不是**判据，`--window-shot` 在票 07 就写明"给眼睛看的"）：

* 窗口**底部**出现「帮助 / Help」面板，正文就是那一份用法：第一行 `用法：mmdm_gui [--version|-v] [--self-test] …`，
  往下 `--version` / `--self-test` / `--smoke-test` / `--window-probe` / `--window-op …` 一行行排下来
  （可滚动、可选中，字号与窗口一致）；
* 「关于」那一张写着 `版本：0.1.0` / `Qt：build 6.11.2 / runtime 6.11.2` / `平台：windows` /
  `许可：本项目 MIT（licenses/LICENSE）…` / `源码获取路径：licenses/Qt-SOURCE-OFFER.txt …`；
* 状态栏最底下那一行开头仍是 `会话：has_session=1 has_model=1 …`（票 01 的契约）；
* **没看见什么**：没有用鼠标去点菜单（走的是 `QAction::trigger()`，票 07/10 同一条口径）；
* 那一行 `[PIXELS] matched=0` 是**这一票自己**的已知代价（见 §9 第 2 条）。

#### 7. 反证 A / B（**真做**：改源码 → 重建 → 红 → 还原 → 重建 → 绿；两条共用同一个判据函数）

**A 把用法文本换成"手抄的第二份"并让它漂一行**（只在**窗口这一侧**生成：`usage_text()` 之后把
`默认 1280x800` 改成 `默认 640x480`；`--help` 那一侧仍是 `usage_text()`）⇒ 重建 ⇒ 红：

~~~text
$ MSYS_NO_PATHCONV=1 cmd /c "…tools\build.bat"      BUILD_RC=0
$ python tests\run_all.py --pattern "test_67_*.py"  TEST_RC=1
FAIL: test_the_usage_payload_is_byte_identical_to_the_command_line_help
AssertionError: Help → 用法 的载荷与 mmdm_gui --help 的 stdout **不是同一份**：第 46 行起就漂了 —— --help 是 '  --screenshot-size WxH   PNG 的宽高（默认 1280x800；两边都必须 > 0，例：640x480）'，窗口里是 '  --screenshot-size WxH   PNG 的宽高（默认 640x480；两边都必须 > 0，例：640x480）'（载荷 11347 字节 / --help 11348 字节）
[FAIL] window op 0 trigger:mmdm_action_help_usage：Help → 用法 的载荷**不是** usage_text()（mmdm_gui --help 打的就是那一份）—— 窗口这一侧手抄了第二份用法文本？载荷 17230 字节 vs usage_text() 17231 字节
Ran 27 tests / FAILED (failures=5)
~~~

（5 条红：同源那一条 + 探针自己那一条（`payload_sha256` 与 `--help` 对不上）+ 两条"两条路都得绿"
（探针 rc=1）+ 一条"探针判据不是空转"。`--screenshot-size` 那一行只是**漂的那一行**的载体 ——
判据没有专门盯着它。）

**B 把关于文本里的许可路径删掉一个**（LGPLv3 正文那一份 `licenses/Qt-LGPL-3.0.txt`）⇒ 重建 ⇒ 红：

~~~text
FAIL: test_every_required_item_is_reachable
AssertionError: Lists differ: [('Qt 的 LGPLv3 正文', 'licenses/Qt-LGPL-3.0.txt')] != []
Ran 27 tests / FAILED (failures=1)
~~~

**还原 ⇒ 重建 ⇒ 绿**：`Ran 27 tests / OK / [SKIP-CENSUS] 跳过 0 条`（两次都验了；见 §8 的计数账）。
反证三问：① 改动让被测的那个数变了吗 —— 变（载荷与 `--help` 差一个字符 / 关于缺一项）；
② 只动了被测的那一样吗 —— A 只动窗口那一侧的载荷，B 只删一个许可路径（其余 26 条照旧绿）；
③ 不写这段代码这条判据会红吗 —— 会：没有"同源"这条判据，"手抄第二份"与"同一份"在无头下看起来一模一样
（这正是票面的病根：**只有探针看得见**）。

#### 8. 全量 + 计数账

**全量（第三次，绿）** —— 顺序按纪律：先 `tools\pack.bat --build-only`（**带 MMDM_QT_ROOT**，否则便携构建里没有 GUI ⇒ 假绿），再 `tools\test.bat`：

~~~text
$ MSYS_NO_PATHCONV=1 cmd /c "set MMDM_QT_ROOT=<repo>\.dsh\qt\6.11.2\msvc2022_64&& tools\pack.bat --build-only"
PACK_RC=0
[OK] portable build only
$ MSYS_NO_PATHCONV=1 cmd /c "set MMDM_QT_ROOT=<repo>\.dsh\qt\6.11.2\msvc2022_64&& tools\test.bat"
TEST_RC=0
Ran 1561 tests in 1219.478s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
~~~

**计数账**：

* 全量 **1561** 条 = 基线那 1534 条 + 本票新增的 **27** 条（`tests/test_67_help_is_visible.py`，它就是
  `Ran 27 tests` 那一个文件）；既有用例**一条没改、一条没删**（`git diff --stat` 里除本票那几个文件外没有别的）；
* 跳过 **0** 条（新增 0 条 skip；`[SKIP-CENSUS]` 两行原文见上）；
* 本票自己那 27 条：`Ran 27 tests / OK / [SKIP-CENSUS] 跳过 0 条`（单模块跑法
  `python tests\run_all.py --pattern "test_67_help_is_visible.py"`；反证那两次贴的也是它）；
* 动作清单 **16** 项（**没加**：Help 那两项本来就在；`[OK] gui window probe: actions=16`）；
  `key widgets=13/13` 一个字没动（帮助面板不进那张表，理由见 §1）；
* 改动碰得到的那几面**单独复核**过（都 OK、跳过 0 条）：`test_13` 17 条 / `test_59` 31 条 /
  `test_62` 24 条 / `test_65` 25 条 / `test_66` 35 条 / `test_67` 27 条。

**两次"不绿"都记在这里（都不是本票的实现缺陷，但账要清）**：

* **第一轮全量**（`build/logs/full-11.log`）：`Ran 1561 tests / FAILED (failures=3)` —— 三条全在
  `test_59` 的"16 项全触发"那一个用例上，点名的是 `trigger:mmdm_action_view_panels` 让命令日志长了
  **2** 行。当时我把帮助面板 tabify 到属性面板那一块区域里 ⇒ `toggle_panels` 藏面板时属性面板的数值框
  失去焦点 ⇒ `editingFinished` ⇒ 凭空多一条 `edit_pose`。**改回"帮助面板自己一块区域"之后这三条就绿了**
  （`test_59` 31 条 OK；代价见 §9 第 2 条）。
* **第二轮全量**（`build/logs/full-11b.log`）：`Ran 1561 tests / FAILED (failures=3)` —— 三条全在
  `test_63_export_baked_vmd.RealAssetsTest`（真资产那三条），报的是
  `[FAIL] window op 2 export-baked-vmd:…：烘焙算子 bake 没跑成（execute 判定失败）：算子没有给出点名信息（内部错误）`。
  单独重跑 `--pattern "test_63_*.py"` ⇒ `Ran 29 tests / OK`（372.791s），第三轮全量也绿 ⇒ 判成
  **环境性的一次抖动**（同一份二进制、同一批资产，前后都绿；本票一行都没碰 bake / physics / eval）。
  那一次的"内部错误"现场我没有取到（日志里只有那一句"算子没有给出点名信息"）—— **如实记在这里**。

#### 9. 没做成的事 / 没手工看到的（如实）

1. **没有用鼠标去点菜单**：真窗口那两次走的是 `QAction::trigger()`（与票 07/10 同一条口径 ——
   鼠标事件那一路是票 07/10 的活）。
2. **Help 一按下去，视口像素会变**（帮助面板占的是**底部一块新区域**）⇒ 那一条 op 的 `[PIXELS]`
   会报 `matched=0`（`assembly=750x651` 是**按下之前**的像素，`widget=750x432` 是按下之后的）。
   下一条命令会重新同步，画面因此只在那一条 op 之后短暂地按旧 aspect 画一次。
   **试过**把它 tabify 到属性面板那一块区域里（那样像素不变），实测**红**：`toggle_panels` 藏面板时
   属性面板的数值框失去焦点 ⇒ `editingFinished` ⇒ 凭空多一条 `edit_pose` 命令（票 01 的
   "每条 trigger 恰好一行"变成 2 行 —— 全量第一轮就是这么红的，见 §8 的"第一轮"）。
   没有任何判据跑"真窗口 + Help"这个组合，所以这条代价目前只写在票面上。
3. 状态栏里那一行是**整段**载荷（折成一行）：屏幕上会被挤成一条（人真正读的是帮助面板那一张），
   这是有意的取舍 —— 截断会让"漂一个字"藏起来。
4. `--window-shot` 那两张 PNG 是**给眼睛看的**（票 07 的规矩：不是判据、不比对像素）。
5. 本票没有新增 skip，也没有动任何既有测试（只改了 `tools/portable_common.py` 的两句人话，已在 §1 点名；
   docs 一个字没动）。

### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：c464ec5（no-ff；基线 f92ad97）。全量在**主检出**上自己跑了一遍（日志 build/logs/gui11-accept.log）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1559 tests in 1424.232s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1559 个用例全部通过
TEST_RC=0
```

**计数账（差 2 条，正好对上）**：票面报的是 **1561** = 1534（它的基线）+ 27（本票）；我在**合并后**的主检出量到 **1559** —— 因为合并进来的票 13 删掉了 2 条读 docs 文本的断言。1534 − 2 + 27 = **1559 实测** ⇒ 两边都自洽，差额逐条有因。

**我自己重做了头号判据（一处来源）**：

```text
build\mmdm_gui.exe --help                 ⇒ rc=0，17231 字节，sha256 = d5cf8b6cd601b99d…
--window-probe 触发 Help → 用法            ⇒ [HELP-PAYLOAD] kind=usage bytes=17231 sha256 = d5cf8b6cd601b99d…
                                    ⇒ ★ 逐字节同一份（不是"看着差不多"）
触发 Help → 关于                           ⇒ [HELP] display=log-only reason="无头（platform=offscreen）…模态 exec() 会永远等下去"
                                            关于文本里点名 licenses/Qt-LGPL-3.0.txt + Qt-GPL-3.0.txt + 源码获取路径
```

无头那一支**点名说明了为什么只记日志**（而不是静默什么都不做、也不是弹个模态框把无头挂死），这正是票 02 立下的规矩；关于里那两条许可正文与源码获取路径是 ADR-0005 的义务，现在从窗口里够得着。

**我接受的两处取舍**（都写在票面里、都有理由）**：**
* 帮助面板**没有**进 `key_widgets()`：那张表是"启动时的骨架契约"，而这一项是随按随现（`KeyKind::Widget` 要求可见）。它并非没被判 —— 探针直接读**活控件** `mmdm_help_text` 并断言载荷逐字等于 `usage_text()`。
* 状态栏放的是**整段**载荷折成一行（不截断）：截断会让"漂一个字"藏起来；人真正读的是帮助面板那一张。
* 它一开始往 `docs/build/qt-gui.md` 加过一节，收到更正后 **`git checkout --` 还原到基线**：最终改动里没有一个 docs 文件（我核过）。

**它自陈的那次偶发红我不接受，已立票 15**：3 红全在真资产烘焙那条用例上，报"算子没有给出点名信息（内部错误）"，它判成环境性抖动且**没留住现场**。★ 关键不是"是不是环境"，而是**那句失败本身没有点名** —— 本仓的纪律是失败必须说清哪一步、哪个输入、为什么；"内部错误"四个字把"我很清楚地失败了"退化成"我不知道发生了什么"。票 15 要求：≥20 次重复复现并留现场、结论要有依据，并立一条会红的判据拿"无名失败"当反例。