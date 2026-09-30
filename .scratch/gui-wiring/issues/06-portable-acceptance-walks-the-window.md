# 06: 便携包验收跑窗口路径 + 文档（把人能点的那条路变成判据）

**What to build:** 便携包的**净化环境**验收除了 `--smoke-test` 与"真的渲出一张图"，还要**真的走一遍窗口路径**（`--window-probe`：导入 → 擦洗 → 保存/打开工程 → 新建），并且包内 `README.txt` 告诉人"双击之后怎么把一个模型和一段动作装上"。

**Blocked by:** 01 ~ 05

**Status:** done（实现 commit `2e24507`；逐条验收的原始输出、三条反证的红/绿、计数账、交付 zip 的 sha256 与没做成的事都在下面 §Comments）

## 为什么

用户拿到包后的第一件事是**点菜单**。上一轮的包验收判的是"控件树建得起来 + 真的渲染出图 + CLI 能烘焙"—— 三条都真，
但它**没有一条判据看着"点得动"**，所以"菜单是死项"这件事从包验收底下走过去了。本票把那条路补成判据。

## 交付物

| 文件 | 作用 |
|---|---|
| `tools/check_portable.py`（改） | 判据加一条：净化环境里跑 `--window-probe` 的窗口路径（导入/擦洗/工程往返/新建），判会话状态与上传指纹 |
| `tests/test_06_portable_package.py`（改） | 新用例 + 反证（见下）；既有判据不动 |
| 包内 `README.txt`（改生成来源） | 新增"能照做"的一节：导入 PMX / VMD、擦洗、打键、导出烘焙 VMD、保存工程 —— 文本与菜单项**逐字一致** |
| `docs/build/portable.md`（改） | 验收那一节补上"窗口路径"这条判据与它的命令 |
| `docs/build/qt-gui.md`（改） | 把票 01–05 的窗口用法并到一处（菜单项 → 命令 → 判据在哪） |
| `build/dist/*.zip` | 重打一次的交付物（gitignore 覆盖）；票面记 sha256 / 字节数 / 条目数 |

## 验收清单

- [ ] 净化环境（**没有** Qt、**没有** Python on `PATH`、清空 `MMDM_*`、cwd 在**仓库外**）里：
      `--smoke-test` 绿 **且** `--window-probe` 的窗口路径绿 —— 输入（模型 / 动作 / 工程文件）从**包外**带进去，
      不许从仓库里读；两条原始输出都贴进票面。
- [ ] 判据覆盖**三件**：① 导入（PMX 然后 VMD）之后 `has_model=1 has_motion=1` 且活末帧 = 动作末帧；
      ② 擦洗之后**上传字节的 sha256 变**；③ 工程文件 存 → 读 之后**同一帧的上传字节逐字相同**。
- [ ] 包内 `README.txt` 的那一节与菜单文本逐字一致（判据：把菜单清单 `app_actions()` 的显示文本与 README 里
      对应的行做**同一份来源**的对账，别手抄两份）。
- [ ] 既有判据一条都不许松：manifest 逐文件 sha256、包里没有构建机绝对路径、zip 逐字节可复现、
      传递闭包干净、许可与声明齐全（ADR-0005 的 LGPLv3 义务）。
- [ ] 反证（真做：改 → 跑 → 红 → 还原 → 跑 → 绿）：
      A 把包里那个 exe 换成"**菜单是死项**"的构建（注掉一处 `connect`）⇒ 便携包验收**红**（不是只有单测红）；
      B 从包内 `README.txt` 里删掉那一节 ⇒ 硬性判据红（所以那一节要真被判，不许只是"写了"）。
- [ ] 计数账（本票 = 旧数 + 新用例；`key widgets` / 动作清单若有钉变化，全仓更新并解释）；
      **不许新增 skip**；`.dsh/tda/miku.pmx` 与 `.dsh/lamb/lamb-long.vmd` **不进包**。
- [ ] 交付：重打出来的 zip 与它的 sha256 / 字节数 / 条目数写在票面里（这是我交给用户的那一份）。

## 纪律

1. **验收不许依赖仓库**：cwd 在仓库外、输入从外面带进去（这一条是上一轮包装轮定的，继续）。
2. **零新依赖**：包里不许多出任何东西（manifest 是硬门槛）。
3. 便携包的验收**不得**靠像素比对；它判的是"窗口路径真的走通了"（`--window-probe` 的结论）。
4. 若"默认窗口就是编辑器"这条决定值得一条 ADR（`docs/adr/0015-*：窗口持有会话、菜单是薄接线`），
   按 `docs/agents/domain.md` 的形状补一条；不写就在票面里说清为什么不必。

## Comments（实现轮；分支 `impl/gui06-portable-window-acceptance`；worktree `.dsh/wt/t-gui06`）

**基线**：`master` @ `2bc9c1b`（worktree 从它开出来 —— 你给的那条基线）。台账：这一轮里**主检出**的
HEAD 自己从 `2bc9c1b` 走到了 `343e08b`（= 票 07 的验收提交），**不是我动的**；我这一轮只跑过
`git worktree add` 与只读的 `git status/log`，六个旧 worktree（t-gui01/02/03/04/05/07）一个字没动。
**实现 commit**：`2e24507`（全 sha `2e24507064541b8e7eeb754ad4cd7e8b5920cc5c`；本文件之外的全部改动）
**票面 commit**：本文件的那一个提交（票面装不下它自己的 sha —— 回报里给出）

**做法（一句话）**：把**窗口路径**变成便携包的**硬判据** —— 解压出来的 `MikuMikuDream.exe` 在
**净化环境**里真的 `QAction::trigger()` 那几个**菜单项**（导入 PMX → 导入 VMD → 擦洗 → 存工程 →
读工程 → 新建），判**会话状态**与**要上传的那批字节**的 sha256；判据住在 `tools/check_portable.py` 的
`check_window_path()` 里，**打包时也跑**（菜单没接上 ⇒ **打不出包**）。包内 README 的「照着做」那一节
**按包里那个二进制自己**报的 `app_actions()` **生成**、并按它逐字对账。**`src/` 一个字节都没动** ——
包里那个二进制就是已经验收过的那一份。

### 1. 票面那张表的逐条落点

| 票面写的 | 实际落在哪 |
|---|---|
| `tools/check_portable.py`（改） | `check_window_path()`（净化环境 + 包外输入 + 下面 ①②③④⑥ 那几条判断）、`check_readme_walkthrough()`、`packaged_actions()` / `window_path_ops()`（**唯一一份** op 脚本）、`fixture_facts()`（期望值来自 `assets/fixtures/manifest.json`）；`check_tree()` 末尾接上这两条 ⇒ **打包门槛**；`--self-test` 补两条反证（见 §5）并修好两处（见 §6） |
| `tests/test_06_portable_package.py`（改） | **+5 条**：窗口路径正控（净化环境、走菜单）/ 工作目录落在包里 ⇒ 必须红 / 没有那个 exe ⇒ 必须红（不是 skip）/ 反证⑦（README 那一节删一条 ⇒ 红且点名）/ 反证⑧（窗口路径判据真的跑那棵树里的 exe）；既有 **29 条一条没动** |
| 包内 `README.txt`（改生成来源） | 新增「怎么把一个模型和一段动作装上（照着做）」一节：**显示文本从包内那个 exe 的 `app_actions()` 报告里读**，每项的一句人话按**稳定名**写在 `tools/portable_common.py` 的 `WALKTHROUGH_NOTES`（14 项；清单里多一项而那句话没跟上 ⇒ 打包红） |
| `docs/build/portable.md`（改） | 净化环境验收那一节补上「窗口路径」这条判据与它的 8 条 op；新增两节：**窗口路径也是打包门槛** / **包内 README 的那一节是生成的**；反证那一节补 ⑧⑨ |
| `docs/build/qt-gui.md`（改） | 追加「**窗口的用法一页（票 01–05 + 07：菜单项 → 命令 → 判据在哪）**」；把陈旧的用例总数 `1018/1138` 改成实测 `1474`（见 §7） |
| `build/dist/*.zip` | 重打一次（见 §8 的 sha256 / 字节数 / 条目数） |
| ——（票面没列） | `CONTEXT.md` 加「窗口路径」一词；`docs/adr/0017-the-default-window-holds-the-session.md`（票面纪律 4：这条决定值得一条 ADR，见 §6）；`tests/portable_support.py` 的净化环境改成 **`portable_common` 的唯一实现**（判据也要它）；`tools/pack_portable.py` 的 README 生成 |

### 2. 净化环境里的原始输出（验收清单第 1 条）

解压出来的那棵树在**仓库外**（`%TEMP%`）、`PATH` 只剩 Windows 那两个目录、`MMDM_*` 一个不剩、
cwd 在包外；输入（模型 / 动作 / 工程文件）全部从**包外**带进去：

```text
== ① --smoke-test（净化环境，cwd=C:\Users\korac\AppData\Local\Temp\mmdm-portable-accept）
rc=0
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
[OK]   mmdm_menubar [菜单栏]: found=1 menus=4
[OK]   mmdm_menu_file [File 菜单]: found=1 actions=7
[OK]   mmdm_menu_edit [Edit 菜单]: found=1 actions=3
[OK]   mmdm_menu_view [View 菜单]: found=1 actions=3
[OK]   mmdm_menu_help [Help 菜单（票面要求：必须有帮助菜单）]: found=1 actions=2
[OK]   mmdm_central [中央区]: visible=1 size=718x761
[OK]   mmdm_viewport [视口占位]: visible=1 size=718x665
[OK]   mmdm_timeline [时间轴（票 15：帧号/时刻/擦洗/播放）]: visible=1 size=718x96
[OK]   mmdm_dock_outliner [面板：大纲（dock）]: visible=1 size=256x761
[OK]   mmdm_outliner_tree [面板内容：大纲树]: visible=1 size=256x745
[OK]   mmdm_dock_properties [面板：属性（dock）]: visible=1 size=294x761
[OK]   mmdm_properties_body [面板内容：属性体]: visible=1 size=294x745
[OK]   mmdm_statusbar [状态栏]: visible=1 size=1280x22
QRhiWidget: QRhi is not supported on this platform.
QFontDatabase: Cannot find font directory C:/Users/korac/AppData/Local/Temp/mmdm-portable-accept/MikuMikuDream-0.1.0-win64-portable/lib/fonts.
Note that Qt no longer ships fonts. Deploy some (from https://dejavu-fonts.github.io/ for example) or switch to fontconfig.
This plugin does not support propagateSizeHints()
QRhiWidget: No QRhi
QRhiWidget: No QRhi
This plugin does not support propagateSizeHints()
QRhiWidget: No QRhi
```

窗口路径那 8 条 op 的**原始 probe 输出**（节选 0/1/2/6 四条；3、4 两条的字据在下面判据的 `[OK]` 行里）：

```text
[INFO] gui window probe: platform=offscreen window=1280x800 viewport=718x665 key widgets=13/13 menus=File,Edit,View,Help

[STEP] window op 0 trigger:mmdm_action_import_pmx_vmd ok=1 status=ok action=mmdm_action_import_pmx_vmd command=open_model log_delta=1 log_lines=1 upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 viewport=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=0 frame=0 start=0 end=0 load_end=0 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=3 commands=1 model='単体落下' from_project=0 project='' upload_error=- message=打开模型 'C:\Users\korac\AppData\Local\Temp\mmdm-portable-accept\window-path\in\single-body-drop.pmx'：模型名 '単体落下'，3 根骨；还没有动作
[STEP] window op 1 trigger:mmdm_action_import_pmx_vmd ok=1 status=ok action=mmdm_action_import_pmx_vmd command=open_motion log_delta=1 log_lines=2 upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 viewport=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=30 load_end=30 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=3 commands=2 model='単体落下' from_project=0 project='' upload_error=- message=打开动作 'C:\Users\korac\AppData\Local\Temp\mmdm-portable-accept\window-path\in\single-body-drop.vmd'：第 0..30 帧（31 帧；末帧是**活**范围）
[STEP] window op 2 frame:15 ok=1 status=ok action=set_frame command=set_frame log_delta=1 log_lines=3 upload=258c3e981653a494253510027290ed3a10b9e96783193044e4cf97fcb7277d85 viewport=258c3e981653a494253510027290ed3a10b9e96783193044e4cf97fcb7277d85 upload_vertices=24 upload_indices=72 upload_frame=15 state=has_session=1 has_model=1 has_motion=1 frame=15 start=0 end=30 load_end=30 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=3 commands=3 model='単体落下' from_project=0 project='' upload_error=- message=set_frame(15)：会话停在第 15 帧（cache=miss）
[STEP] window op 6 frame:15 ok=1 status=ok action=set_frame command=set_frame log_delta=1 log_lines=7 upload=258c3e981653a494253510027290ed3a10b9e96783193044e4cf97fcb7277d85 viewport=258c3e981653a494253510027290ed3a10b9e96783193044e4cf97fcb7277d85 upload_vertices=24 upload_indices=72 upload_frame=15 state=has_session=1 has_model=1 has_motion=1 frame=15 start=0 end=30 load_end=30 undo_depth=0 undo_cursor=0 selected_bone=-1 selected_name='' bones=3 commands=7 model='単体落下' from_project=1 project='C:\Users\korac\AppData\Local\Temp\mmdm-portable-accept\window-path\out\window-path.project.json' upload_error=- message=set_frame(15)：会话停在第 15 帧（cache=hit）
```

8 条 op 之后探针自己的汇总（`log_lines` 与 op 条数相等）：

```text
[OK] gui window probe: actions=14 ops=8 log_lines=8 viewport=718x665 uploads=0 ledger=unavailable(offscreen)（每条 trigger 恰好一行；会话状态、要上传的那批字节的 sha256 与真上传账本见上）
```

### 3. 判据覆盖的三件事（验收清单第 2 条；就是这条判据的结论）

```text
== ③ 同一条判据的结论（check_portable.check_window_path）
[INFO] 窗口路径：工作目录 C:\Users\korac\AppData\Local\Temp\mmdm-portable-accept\window-path（包外、仓库外）；输入从 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-gui06\assets\fixtures 拷进来（模型 + 动作），产物落 C:\Users\korac\AppData\Local\Temp\mmdm-portable-accept\window-path\out
[INFO] 窗口路径的 op 脚本（唯一一份：check_portable.window_path_ops）：trigger:mmdm_action_import_pmx_vmd | trigger:mmdm_action_import_pmx_vmd | frame:15 | trigger:mmdm_action_save_project | frame:0 | trigger:mmdm_action_open_project | frame:15 | trigger:mmdm_action_new_project
[OK] ① 导入 PMX（trigger:trigger:mmdm_action_import_pmx_vmd）：ok=1 command=open_model log_delta=1
[OK] ① 会话里有了模型：has_session=1 has_model=1 has_motion=0 bones=3 model=単体落下
[OK] ① 导入 VMD（trigger:trigger:mmdm_action_import_pmx_vmd）：ok=1 command=open_motion log_delta=1
[OK] ① 会话里有了模型与动作：has_model=1 has_motion=1
[OK] ① 活末帧 == 动作末帧：end=30（清单说这份动作的末帧是 30）
[OK] ① 导入之后有东西可画：要上传的那批字节 upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4（24 顶点 / 72 索引）
[OK] ② 擦洗到第 15 帧：ok=1 frame=15
[OK] ② 擦洗之后要上传的那批字节变了：459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 -> 258c3e981653a494253510027290ed3a10b9e96783193044e4cf97fcb7277d85（画面跟着帧动）
[OK] ③ 保存工程（trigger:trigger:mmdm_action_save_project）：ok=1 command=save_project
[OK] ③ 回到第 0 帧：upload 与刚才第 0 帧那一份**逐字相同**（459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4）——指纹是帧的函数，不是随手变的
[OK] ③ 打开工程（trigger:trigger:mmdm_action_open_project）：ok=1 command=open_project from_project=1 project=C:\Users\korac\AppData\Local\Temp\mmdm-portable-accept\window-path\out\window-path.project.json
[OK] ③ 工程文件把会话装了回来：has_model=1 has_motion=1 end=30（与存盘前同一个活末帧）
[OK] ③ 存 → 读之后再擦到第 15 帧：ok=1 frame=15
[OK] ③ 存 → 读之后**同一帧的上传字节逐字相同**：258c3e981653a494253510027290ed3a10b9e96783193044e4cf97fcb7277d85 == 258c3e981653a494253510027290ed3a10b9e96783193044e4cf97fcb7277d85
[OK] ④ 新建工程（trigger:trigger:mmdm_action_new_project）：ok=1 会话回到空（has_session=0 has_model=0 has_motion=0）
[OK] ⑤ 每条 op 恰好一行命令日志：log_lines=8（8 条 op）
[OK] ⑥ 这次跑读的是**包外**工作目录里的那几份输入（仓库里的 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-gui06\assets\fixtures 一次都没出现在输出里）
[OK] 窗口路径：工程文件落到了包外（C:\Users\korac\AppData\Local\Temp\mmdm-portable-accept\window-path\out\window-path.project.json，3398 字节）
[OK] 窗口路径走通了（净化环境、cwd 在包外、输入从包外带进去）：导入 → 擦洗 → 存/读工程 → 新建，会话状态与上传指纹都对上了
criterion rc=0
```

### 4. README 那一节（验收清单第 3 条）

那一节是**生成**的：打包时跑一次**包里那个** `MikuMikuDream.exe --window-probe`，把 `app_actions()`
报出来的 14 项（稳定名 + 显示文本）读回来，再从 `tools/portable_common.py` 的 `WALKTHROUGH_NOTES`
（**键是稳定名**，不是中文）取每项一句人话拼出来。判据是**同一份来源的双向对账**（少一条、多一条、
顺序不对、哪一条没人话，都红并点名）：

```text
[OK] README 的那一节与菜单**逐字一致**：14 项（顺序也一致；两边都来自那个二进制自己报的 app_actions()）
```

### 5. 反证（真做：改 → 跑 → 红 → 还原 → 跑 → 绿）

**A：把包里那个 exe 换成「菜单是死项」的构建**（临时注掉 `src/gui/shell.cpp` 里
`mmdm_action_import_pmx_vmd` 那一处 `connect`，`pack.bat --build-only` 建一次；跑完已
`git checkout` 还原并重建）：

```text
$ python -c "…check_portable.check_window_path('…/pkg-a')…"     # pkg-a = 包树副本 + 那个 exe
[FAIL] ① 导入 PMX：trigger:trigger:mmdm_action_import_pmx_vmd 的结论是 ok=0 action=- command=- log_delta=0 —— 「点下去什么都不发生」正是这一条要判死的那件事（命令日志一行都不长 ⇒ 这一项没接到会话上）
[FAIL] ① 导入 PMX 之后会话状态不对：has_session=0 has_model=0 has_motion=0 bones=0
[FAIL] ① 导入 VMD：trigger:trigger:mmdm_action_import_pmx_vmd 的结论是 ok=0 command=- log_delta=0
[FAIL] ① 导入 VMD 之后会话状态不对：has_model=0 has_motion=0
[FAIL] ① 活末帧 != 动作末帧：end=0，期望 30（会话的活末帧是从键重算出来的那个数；装载记录 load_end=0 只作诊断）
[FAIL] ① 导入之后**没有**要上传的字节（upload=-）：视口是空的
[FAIL] ② 擦洗到第 15 帧没成：ok=0 frame=-1
[FAIL] ② 擦洗之后要上传的那批字节**没变**（还是 -）：帧变了、画面没跟着动
[FAIL] ③ 保存工程：ok=0 action=mmdm_action_save_project command=save_project message=保存工程：还没有会话（先新建工程 / 导入 PMX · VMD / 打开工程）—— 没有东西可存，也没有半个文件可留下。
[FAIL] ③ 回到第 0 帧之后 upload=-，与刚才第 0 帧那一份 - 不同（指纹不是帧的函数？）
[FAIL] ③ 打开工程：ok=0 action=mmdm_action_open_project command=open_project from_project=0 message=打开工程 'C:\Users\korac\AppData\Local\Temp\mmdm-portable-work-jqjvc2uz\in\single-body-drop.pmx' 失败：工程文件 'C:\Users\korac\AppData\Local\Temp\mmdm-portable-work-jqjvc2uz\in\single-body-drop.pmx' 用不了：[FAIL] project: 读工程文件失败：第 1 行第 1 列：这里不是合法的 JSON 值（遇到 'P'）
[FAIL] ③ 工程文件装回来的会话不对：has_model=0 has_motion=0 end=0（期望 30）
[FAIL] ③ 存 → 读之后擦到第 15 帧没成：ok=0 frame=-1
[FAIL] ③ 存 → 读之后同一帧的上传字节不同：存盘前 -，读回来 -（工程往返丢了编辑数据？）
[FAIL] ⑤ 命令日志的行数不对：汇总行 None（期望每条 op 恰好一行 ⇒ 8 行）
[FAIL] 窗口路径：探针 rc=1（它自己点名的那几条见下）
[FAIL]   探针：[FAIL] window op 0 trigger:mmdm_action_import_pmx_vmd：op 'trigger:mmdm_action_import_pmx_vmd' 让命令日志长了 0 行（期望**恰好 1 行**）：这一项**没有接到会话上**（connect 被摘掉了？接到一个空 lambda 了？命令里忘了记账？）。这一条就是票 01 的头号判据 —— 反证 A（注掉一处 connect）与反证 B（把它接到空 lambda）都靠它红。
[FAIL]   探针：[FAIL] window op 1 trigger:mmdm_action_import_pmx_vmd：op 'trigger:mmdm_action_import_pmx_vmd' 让命令日志长了 0 行（期望**恰好 1 行**）：这一项**没有接到会话上**（connect 被摘掉了？接到一个空 lambda 了？命令里忘了记账？）。这一条就是票 01 的头号判据 —— 反证 A（注掉一处 connect）与反证 B（把它接到空 lambda）都靠它红。
[FAIL]   探针：[FAIL] set_frame(15)：还没有会话（先新建工程 / 导入模型）—— 帧号无处可放
[FAIL]   探针：[FAIL] window op 2 frame:15：命令点名拒绝了（rc=1）：set_frame(15)：还没有会话（先新建工程 / 导入模型）—— 帧号无处可放
[FAIL]   探针：[FAIL] 保存工程：还没有会话（先新建工程 / 导入 PMX · VMD / 打开工程）—— 没有东西可存，也没有半个文件可留下。
[FAIL]   探针：[FAIL] window op 3 trigger:mmdm_action_save_project：命令点名拒绝了（rc=1）：保存工程：还没有会话（先新建工程 / 导入 PMX · VMD / 打开工程）—— 没有东西可存，也没有半个文件可留下。
[FAIL] 窗口路径：工程文件没落到盘上（C:\Users\korac\AppData\Local\Temp\mmdm-portable-work-jqjvc2uz\out\window-path.project.json）——「保存工程」这一项没真的做事
CRITERION_RC=2
```

判据**红**（rc=2）并且**点名那个动作**（探针自己那行点名 `trigger:mmdm_action_import_pmx_vmd`：
让它长了 0 行命令日志）。**不是只有单测红** —— 同一棵树上 `tools\pack.bat` 的结论是：

```text
[FAIL] 窗口路径：工程文件没落到盘上（C:\Users\korac\AppData\Local\Temp\mmdm-portable-work-67m4z_sx\out\window-path.project.json）——「保存工程」这一项没真的做事
[FAIL] 判据没过 ⇒ **不产出 zip**（残缺的包比没有包更坏）
[FAIL] packaging failed (rc=2); the [FAIL] lines above name what was wrong. A failing judge
[FAIL] means NO zip is produced (a broken package is worse than no package). 
PACK_RC=3
$ ls build/dist/*.zip
ls: cannot access 'build/dist/*.zip': No such file or directory
```

（`build/dist/*.zip` **不存在** —— 「残缺的包比没有包更坏」。）

**还原之后**（`git checkout -- src/gui/shell.cpp` → `tools\build.bat` →
`pack.bat --build-only`），同一条判据跑在同一棵树的副本上：

```text
[OK] 窗口路径：工程文件落到了包外（C:\Users\korac\AppData\Local\Temp\mmdm-portable-work-s9gn8afy\out\window-path.project.json，3398 字节）
[OK] 窗口路径走通了（净化环境、cwd 在包外、输入从包外带进去）：导入 → 擦洗 → 存/读工程 → 新建，会话状态与上传指纹都对上了
CRITERION_RC=0
```

**B：从包内 `README.txt` 的那一节里删掉一条** ⇒ 硬性判据红并点名那一项（同一个判据函数，先红后绿）：

```text
== 删掉的那一条（最后一项）：关于
[FAIL] README 的那一节里没有这一项：关于（菜单里有它 —— 用户点得到、文档没说）
RC=2

== 没动过的包树（同一个判据函数）
[OK] README 的那一节与菜单**逐字一致**：14 项（顺序也一致；两边都来自那个二进制自己报的 app_actions()）
RC=0
```

**C：`tools/check_portable.py --root <包树> --no-dumpbin --self-test`**（每条反证都在副本上真的跑一遍）：

```text
[OK ] 正控：真包必须绿（rc=0）
[OK ] 反证①：删掉 platforms/qwindows.dll ⇒ 红且点名 'platforms/qwindows.dll'（rc=2）：[FAIL] 清单里有 platforms/qwindows.dll，包里没有它
[OK ] 反证①b：删掉 Qt6Gui.dll ⇒ 红且点名 'Qt6Gui.dll'（rc=2）：[FAIL] 清单里有 Qt6Gui.dll，包里没有它
[OK ] 反证②：把一个构建机绝对路径写进 mmdm.exe ⇒ 红且点名 '构建机的绝对路径'（rc=2）：[FAIL] 包里出现了构建机的绝对路径（1 处）： | [FAIL]   mmdm.exe 含 C:/Users/korac（偏移 3355137）…  C:/Users/korac  | [FAIL]   搜过的针（这台机器上真实的那些前缀）：C:/Users/korac; C:/Users/korac/AppDat
[OK ] 反证③：把 python314.dll 改名 ⇒ 红且点名 'python314.dll'（rc=2）：[FAIL] 清单里有 python314.dll，包里没有它
[OK ] 反证④：改一个字节 ⇒ 红且点名 'sha256'（rc=2）：[FAIL] Qt6Core.dll 的 sha256 对不上（被改过？）
[OK ] 反证⑤：把 notices 里的 Qt 改掉 ⇒ 红且点名 'THIRD_PARTY_NOTICES'（rc=2）：[FAIL] licenses/THIRD_PARTY_NOTICES 的大小对不上：包里 48180，清单 48751
[OK ] 反证⑥：多放一个 sqldrivers/qsqlite.dll ⇒ 红且点名 'qsqlite.dll'（rc=2）：[FAIL] 包里有、清单里没有：sqldrivers/qsqlite.dll（多出来的东西也要说得出理由）
[OK ] 反证⑦：删掉运行时的标准库 python314.zip ⇒ 红且点名 'python314.zip'（rc=2）：[FAIL] 清单里有 python/python314.zip，包里没有它
[OK ] 反证⑨：踩掉 platforms/qoffscreen.dll ⇒ 窗口路径判据红且点名 offscreen（rc=2）：[FAIL] 窗口路径：探针只报了 0 条 op，脚本里有 8 条（跑挂了？被拒了？）—— 原始输出见上 | [FAIL] 窗口路径：探针 rc=3221226505（它自己点名的那几条见下） | [FAIL]   探针：qt.qpa.plugin: Could not find the Qt platform plugin "offscreen" in "" | This application failed to start because no Qt platform 
[OK ] 反证⑩：从 README 的那一节里删掉 '关于' 这一条 ⇒ 红且点名它（rc=2）：[FAIL] README 的那一节里没有这一项：关于（菜单里有它 —— 用户点得到、文档没说）
[OK ] 反证⑩的正控：没动过的那一节与菜单逐字一致（rc=0）：[OK] README 的那一节与菜单**逐字一致**：14 项（顺序也一致；两边都来自那个二进制自己报的 app_actions()）
[OK ] 反证⑧：改一个**内容**（README）而不动清单 ⇒ 清单的 sha256 必须抓住它（rc=2）：[FAIL] README.txt 的大小对不上：包里 3191，清单 3138
[OK] 自证：正控与 10 条反证全部成立（外加两条对照：README 被改必须被抓住 / 删掉的那一条复原之后转绿）
SELFTEST_RC=0
```

### 6. 我改了谁 / 为什么（票面纪律：要单列）

1. **`tools/check_portable.py` 的 `--self-test` 本来就是坏的**（不是本票弄坏的）：`probe()` 还在用
   `rc, lines = check_tree(...)` 解包，而 `check_tree()` 早就是三值返回 ⇒ 这条**文档里写着的**命令一跑就
   `ValueError`。本票修好（两处解包），并把 `--self-test` 里「把构建机绝对路径写进 exe」那条反证
   **同步清单里的大小与 sha256**（不同步的话它先卡在「大小对不上」那条**别的**判据上，红得不是地方；
   `test_06` 的 proof 2 是同一件事、那里的注释也写着）。改完：正控 + **10 条反证** + 2 条对照。
2. **`tests/portable_support.py` 的 `purified_env` / `KEEP_ENV` 搬去 `tools/portable_common.py`**
   （名字留在原处当再导出，老用例一个字不用改）：判据与验收要在**同一个**净化环境里跑产品，两处各写一份
   `KEEP_ENV` 迟早漂 —— 而「净化环境是什么」正是这条验收的前提。**没有别人的用例被改**。
3. `docs/build/qt-gui.md` 那一行陈旧的用例总数是**票 07 登记过的文档债**（票 07 §7 点名「不是本票的账」），
   本票顺手改对（§7）。
4. **ADR-0017**（`docs/adr/0017-the-default-window-holds-the-session.md`）：票面纪律 4 说「值得就写、
   不值得就说明为什么」—— 这条三件事都成立（难回退 / 没有上下文会觉得奇怪 / 真的在几个选项里挑了一个）：
   「默认窗口持有会话、菜单是薄接线、验收口径是窗口路径」就是这一轮的产品形状。

### 7. 计数账

* 本票**只加用例**：`tests/test_06_portable_package.py` **29 → 34（+5）**（窗口路径正控 + 两条失败路径 +
  两条反证）。
* 全量（`tools\test.bat`，带 Qt）：**1469（票 07 实测）+ 5 = 1474 实测**。
* **`key widgets` 一个数字都没动**（仍 `13/13`）；**动作清单一个数字都没动**（仍 14 项、`ticket` 全 0）。
* **不许新增 skip**：实测 `[SKIP-CENSUS] 跳过 0 条`。
* **`.dsh/tda/miku.pmx` 与 `.dsh/lamb/lamb-long.vmd` 没有进包**（也没被这条判据用：窗口路径用的是仓库里
  那两个小样机，**拷到包外**再喂给产品）；包里文件数仍是 **62 + manifest**（清单没多一个文件）。

```text
Ran 1474 tests in 986.633s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1474 个用例全部通过
TEST_RC=0
```

**文档那一行**（`docs/build/qt-gui.md`）：`1018`（票 15 前后）→ `1138`（工程文件那一轮，票 20）→
票 07 时实测 `1469` → 本票实测 `1474`。这是**文档的债**，不是产品缺陷（`tests/run_all.py`
的计数行一直是实测的）。

### 8. 重打的交付物（我交给用户的那一份）

```text
[OK] zip 打好：D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-gui06\build\dist\MikuMikuDream-0.1.0-win64-portable.zip
[INFO]   63 个条目，28562282 字节，sha256=8b59b958835dca0f88f817583ff391156d4992817872db96cfb0961f80c2e684
包内 manifest.json 的 "commit": "2e24507064541b8e7eeb754ad4cd7e8b5920cc5c"（= §1 那个实现 commit）
```

* zip 是在**实现 commit**（`2e24507`）上重打的：包内 `manifest.json` 的 `source.commit` 就是它。
* 它是**逐字节可复现**的（`TheZipIsByteReproducibleTest` 连打两次同哈希；全量里那条是绿的）。

### 9. 没做成的事 / 覆盖到什么程度（如实）

1. **「人点真对话框」这一层没有被自动化判据覆盖**：窗口路径里那几个文件动作走的是
   `$MMDM_FILE_DIALOG_ANSWERS` **注入队列**（无头下真 `QFileDialog` 没有人可点 ⇒ 会挂住）。
   被真判到的是「**菜单项 → 命令 → 会话**」这条线（trigger 是真的、命令是真的、会话状态与字节指纹是真的）；
   「弹出系统文件对话框、人在里面点选文件」这一层仍然只由**人**在真窗口里跑过（票 02 的口径，没变）。
2. **净化环境里的窗口路径是 offscreen（无头）**：便携包的验收本来就是无头的（spec 的 Testing Decisions）；
   真窗口（`QT_QPA_PLATFORM=windows` / D3D11）那条路是 GUI 那几票的验收，不是本票的。
3. **README 那一节的「一句人话」是人写的**（`WALKTHROUGH_NOTES`）：判据保证「名字与菜单逐字一致 +
   每一项都有一句话 + 顺序一致」，**不判那句话写得好不好**（没有客观来源可判）。
4. **「注掉一处 connect」那条反证不是自动用例**：它要一次改源码的构建；`--self-test` 里放的是形状相近的
   自动化反证（⑨「那棵树里的 exe 跑不起来 ⇒ 必须红」），死项那一形态按票面纪律**手工做**（§5 的 A，原始输出在上）。
5. **打包多花两次 GUI 启动**（README 的菜单清单 + 窗口路径），实测各 1~2 秒；代价换的是「菜单没接上就打不出包」，
   记在这里。
6. 主检出的 HEAD 我没动；`.dsh/wt/t-gui0{1,2,3,4,5,7}` 没动；`src/**` 没动（唯一一次改 `shell.cpp`
   是 §5 的反证，已还原且重建过）。

### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：55ec78e（no-ff；基线 2bc9c1b）。全量在**主检出**上自己跑了一遍（tools\build.bat → tools\pack.bat --build-only → tools\test.bat，日志 build/logs/gui06-accept.log）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1474 tests in 995.444s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1474 个用例全部通过
TEST_RC=0
```

**计数账**：1469（票 07 收口后的实测）+ 5（test_06 29 → 34）= **1474 实测** ⇒ 与票面一致；我核过 src/ 一个字节没动（git diff --name-only 2bc9c1b...<branch> -- src 是空的）；docs/adr/0017 不与既有编号冲突。

**我自己在净化环境验了交付物**（解压到仓库外、PATH 只剩 system32、清空 MMDM_*、cwd 在包外、输入从包外拷进去、**8 条 op 全走菜单动作**）：

```text
FINAL ZIP window probe rc= 0    8/8 op ok，log_lines=8
导入 PMX ⇒ 导入 VMD ⇒ 擦到第 15 帧：459c46be… → 258c3e98…（画面跟着动）
保存工程 ⇒ 回第 0 帧（459c46be…）⇒ 打开工程（from_project=1）⇒ 第 15 帧 = 258c3e98…（与存之前同一帧逐字相同）
⇒ 新建工程回空；smoke rc=0 且 key widgets=13/13
```

**交付物（我亲手复核过字节的那一个）**：build/dist/MikuMikuDream-0.1.0-win64-portable.zip，**28,562,139 字节 / sha256 404200daa8efae934430695dd5d419d9d1de59267f7361e4d1d019788f332c89 / 63 个条目**，包内 manifest.json 的 source.commit = 55ec78e（= 本轮合并后的 master）；包里没有 .dsh / miku.pmx / lamb-long。

**两个 zip 的差额我逐条对上账**（票 06 在它工作树里打的 vs 我在 master 重打的；两次都是 63 个条目、名字集合相同）：

| 条目 | 票 06 工作树 | master | 为什么 |
|---|---|---|---|
| MikuMikuDream.exe / mmdm.exe | 各自那次构建 | 各自那次构建 | 编译里带了**源码 commit 戳**（两份 manifest 的 source.commit 分别是 2e24507 / 55ec78e）；master 那份 exe 与 build/portable-build/ 的产物**逐字节相同**（我比过） |
| licenses/LICENSE | 1085 字节（**21 个 CRLF**） | 1064 字节（21 个 LF） | ★ 行尾 ★：core.autocrlf=true ⇒ **新检出**（工作树）里是 CRLF，**长寿的主检出**里是 LF（仓里 blob 是 LF，我核过盘上那份是 1064 / 纯 LF） |
| licenses/THIRD_PARTY_NOTICES | 48751 | 48180 | 同上（571 处行尾差） |
| manifest.json | source.commit=2e24507 | source.commit=55ec78e | 同第一行 |

⇒ 结论两条：① "同一份源码 ⇒ 同一个 zip" 在**同一个检出行尾状态**下成立（既有那条可复现用例就是这么量它的）；② 它**跨检出状态不成立**，而"行尾"是**没被声明的参数** —— 按本仓自己的纪律（判决不许随未声明参数翻转），我把这条登记成**票 08**（.scratch/gui-wiring/issues/08-portable-artifact-line-endings.md），不在本票追账：本票的判据（窗口路径）与它无关。

**我接受的披露**（§9）："人在系统文件对话框里点选"这一层**没有**自动化覆盖（无头下真 QFileDialog 没人可点），被判到的是"菜单项 → 命令 → 会话 → 字节指纹"；净化环境那条是 offscreen（真窗口 / D3D11 是 GUI 那几票的验收）；README 的"一句人话"是人写的（判据只保证名字逐字一致 + 每项都有话 + 顺序一致）；注掉一处 connect 的反证是手工做的。
