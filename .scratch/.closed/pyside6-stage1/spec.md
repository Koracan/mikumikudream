# Spec：菜单命令自己弹框，删掉 ask_* 服务算子（Stage 1）

Status: done

## Problem Statement

菜单上有七条命令要先问人一个值：导入模型、导入动作、打开工程、保存工程、导出烘焙 VMD、设置起始帧、退出前处理未保存。它们今天都是一段脚本，脚本再去调 `ask_path`、`ask_choice`、`time_start` 这些算子。这些算子只因为 Python 够不到 Qt 才存在，于是带来三类问题：

- UI 被预先声明在算子层。文件对话框的 kind/glob/caption 表把每一种对话框写死；而且它现在就有 bug：`export-baked-vmd` 与 `save-project` 的 `saving` 被编码成 `OpenFiles`（保存模式应为 `SaveFile`），弹出的是选文件，不是保存。
- 值被降级成文本。`time_start` 只回一段文本，脚本自己 `int()`、自己 print；`set_start_frame` 本来就有 Integer 与范围，解析与报错是重复的。
- 面向人的文案漏在脚本里。退出确认的英文问题与 `save/discard/cancel` 按钮由脚本直接给出，中文界面里显示英文。

而这三个 prompt 都在算子表里，也就是这个仓库唯一的对外承诺；它们不写会话，离屏直接拒绝，只对窗口有意义。

## Solution

七条菜单脚本自己用 PySide6 的原生对话框问人：

- 一个共享的 Python 对话框助手收拢原生对话框的构造、catalog 文案、离屏守卫与 transient 父窗；脚本只说“要一个打开路径 / 保存路径 / 整数 / 选择”。
- 一个中心的 Python i18n 读取脚本给它们同一份 catalog 文案；插件将来可以把自己的 TSV 追加进来。
- 宿主改成 `QApplication`，并在原生模态期间让控制端口与键位表让路。
- 删掉 `ask_path`、`ask_choice`、`time_start`，以及文件对话框 kind 表、QML 的三个对话框实例与它们背后的 C++ 类。
- PySide6 钉在与 Qt 相同的版本，并随便携包发出。

action table、`Landing`、`trigger_action`、`close_window`、`screenshot`、`time_*` 这一批不动；菜单重写是下一份 spec。

## User Stories

1. 作为导入 PMX 的人，我想看到一个带 PMX 过滤器的普通打开对话框，这样我不用手打路径。
2. 作为导入 VMD 的人，我想看到一个带 VMD 过滤器的打开对话框，这样我只看到能选的文件。
3. 作为打开工程的人，我想让对话框从工程文件类型开始，这样默认就能看到 `.project.json`。
4. 作为保存工程的人，我想在还没有路径时看到保存对话框、有路径时直接保存，这样 Ctrl+S 不打断我。
5. 作为导出烘焙 VMD 的人，我想看到一个保存对话框，这样我不会误选一个已有文件、把导出写错地方。
6. 作为设置起始帧的人，我想看到一个带当前值、上下限的整数框，这样我不必输入文本再读一句解析错误。
7. 作为带着未保存改动退出的人，我想看到 Save / Discard / Cancel 三个按钮在我当前的语言里，这样我知道自己在选什么。
8. 作为取消任何对话框的人，我想让会话一个字节都不变，这样关掉对话框是安全的。
9. 作为在无显示环境里跑脚本的人，我想让命令立刻说一句“没人能回答”并返回，这样它不会挂住。
10. 作为中文用户，我想让对话框的标题、按钮、过滤器名都是中文，这样界面是一致的。
11. 作为在中文系统上用英文界面的人，我想让应用自己拥有的那些文案跟应用语言走，这样应用语言优先。
12. 作为译者，我想让新增的文案仍进同一份 catalog，这样一处就能改完。
13. 作为插件作者，我想把我的 i18n 文件追加到中心读取脚本，这样我的插件文案与主体走同一套回落。
14. 作为在运行中切换语言的人，我想让下一次命令的对话框用新语言，这样切换立刻生效。
15. 作为写判据的人，我想替换对话框函数、再跑真正的菜单命令，这样我不需要显示器也能断言会话结果。
16. 作为写判据的人，我想让离屏的那一跑立刻返回，这样判据不会因为一个模态框挂死。
17. 作为维护者，我想让三个服务算子与 kind 表消失，这样算子表不再把 UI prompt 当会话操作。
18. 作为维护者，我想让原生对话框只在一个地方构造，这样七条脚本不各抄一份离屏守卫与按钮文案。
19. 作为维护者，我想让 action table 与 `Landing` 在这一批原样不动，这样菜单重写是一次独立的改动。
20. 作为打包的人，我想让 PySide6 的版本钉死为 Qt 的版本，这样版本不匹配在构建期就红。
21. 作为打包的人，我想让便携包带上 PySide6 与它的运行时，这样目标机器不需要装 Python 或 Qt。
22. 作为打包的人，我想让 PySide6 的许可声明进第三方清单，这样分发包是合规的。
23. 作为维护者，我想让 `--api-json` 不再列出这三个算子，这样对外 API 与产品一致。
24. 作为开发者，我想让 Python 与 C++ 两份 catalog 读取器对同一个 key 给出同一句文本，这样两份实现不会漂移。
25. 作为用菜单的人，我想让这七条命令仍是菜单行，这样我的操作习惯与动作名不变。

## Implementation Decisions

**宿主。** 两个 GUI 入口都用 `QApplication` 代替 `QGuiApplication`，并链 `Qt6::Widgets`。`modal_is_up` 除了窗口自己的对话框标志，还要包含 `QApplication::activeModalWidget() != nullptr`：原生模态期间控制端口的 drain 与键位表都不能进来。这是这一批唯一的宿主类改动；QML 场景、投影与窗口布局不动。

**七条命令一起迁。** 它们仍是 data root 下的文件脚本，action table 仍指向它们。每条脚本只做：读会话当前值、问一个值、调一个算子；没有文本解析，没有 print 成功路径。取消或离屏时打印一句具名的话并从 `main()` 返回，退出码 0，不算失败。脚本在末尾直接调用 `main()`；嵌入解释器给的 globals 没有 `__name__`，所以不能用 `if __name__ == "__main__"`。不用 `sys.exit(0)`：`SystemExit` 会被判成失败。

**共享对话框助手。** 新增一个 Python 模块，提供打开路径、保存路径、整数、选择四种对话框；它负责：从 catalog 取标题/标签/按钮/过滤器名，构造原生 `QFileDialog`/`QInputDialog`/`QMessageBox`，设 transient 父窗，离屏时返回“没人能回答”。脚本以 `import mmdm_dialogs` 加限定名调用，这样判据替换模块里的函数就能接管对话框；不要用 `from ... import` 绑死名字。这是这一批唯一的新测试缝。

**i18n 读取脚本。** 新增一个中心 Python 模块：`tr(key)` 与 `add_catalog(path)`。当前语言读 `MMDM_UI_LANG`；`choose_language` 在首次选择与每次切换时把选中的 code 写回这个环境变量，所以 Python 侧与 C++ 侧永远是同一个语言。目录路径先看 `MMDM_I18N_CATALOG`，否则用 exe 旁的 `i18n/catalog.tsv`。TSV 规则与 C++ 读取器一致：三列、`#` 注释、空行忽略、值里不许 TAB/换行/双引号；回落链是当前语言 → en → key。插件将来 `add_catalog` 追加自己的 TSV，键用命名空间；主 catalog 先查。两份读取器读同一份文件是这一批接受的重复，靠一条抽样比对兜住。

**删除。** `ask_path`、`ask_choice`、`time_start` 三个算子；文件对话框 kind/glob/caption 表；QML 的文件、选择、数字三个对话框实例；它们背后的 C++ 类与登记。保留脚本仍要用的 `dialog.*` 文案键；新增起始帧标题、退出确认的标题/问题/三个按钮这几条键。`MMDM_API_VERSION` 加一。

**七条命令的具体形状。** 打开模型、打开动作、打开工程走打开对话框；保存工程在 `state.project_path` 非空时直接用，空时走保存对话框；导出烘焙 VMD 一律走保存对话框（bug 从这里结构性消失）；设置起始帧走整数框，初值取 `state.start_frame`，范围 0 到整数上限，写入仍由 `set_start_frame` 判定；退出确认走 `QMessageBox`，Save 走已有的保存行（这一批仍用 `trigger_action`），Discard 直接关，Cancel 留下。

**原生对话框的文案。** 应用自己拥有的标题、过滤器名、按钮文字从 catalog 取；文件对话框内部的 “Look in / File name” 这类 chrome 跟操作系统走。不引入 `qttranslations` 归档。`QInputDialog` 的静态函数改不了按钮文字，所以由助手手工构造。

**PySide6 的钉与发。** 钉 `PySide6-Essentials` 与 `shiboken6`，版本必须等于 Qt 的 pin（今天是 6.11.2），ABI 必须是 abi3。加一个与 Qt 校验同风格的校验器，在 configure/打包期红。开发机由 mise 的任务把钉死的 wheel 取到本地并装进嵌入运行时，不依赖某台机器上碰巧装过的包。便携包把绑定与 shiboken 放进 Python 运行时的 site-packages，并把 `._pth` 加上那一行；PySide6 自带的 Qt DLL/QML/插件在宿主 Qt 覆盖所用模块时剪掉（先验证一份，跑不通就退回整份 wheel）。第三方清单与许可正文补 PySide6 与 shiboken。

**边界。** 这一批不新增算子；不用 QML 写这些对话框；不改 action table 的形状；`close_window`、`screenshot`、`time_*`、`trigger_action` 都留着。

## Testing Decisions

**好的判据。** 只看外部行为：会话结果、写出的文件、`--api-json` 的形状、catalog 给出的文本。不看控件树、不看像素、不看对话框长什么样。原生对话框本身不自动化；我们自动化的是“命令在拿到某个答案之后做了什么”。

**缝。** 复用已有的最高缝，只加一个：

- 控制端口的 `run_script` 与 `trigger_action`：把真正的菜单命令跑在活会话上，读 `state` 与写出的文件。这是既有缝。
- 对话框助手：判据在 `sys.modules` 里替换它的四个函数，再触发菜单行；命令脚本用限定名调用，所以替换生效。这是唯一的新缝。
- `--api-json`：核对三个算子消失、版本号变了。
- 便携包：在剥掉 PATH 上 Qt 与 Python 的机器上导入 PySide6、跑一条替换了对话框的命令。
- `mmdm_i18n`：纯 Python 单元，查 `tr` 的回落、`add_catalog` 的合并、语言切换后的取值。

**既有先例。** 控制端口上驱动活会话并读 `state` 的脚本；`trigger_action` 触发的菜单行判据；`--api-json` 的形状判据；便携包的 clean-PATH 验收。这些缝已经在用，不新造产品钩子。

**不测什么。** 原生对话框的 OS chrome、按钮的像素位置、QFileDialog 的内部标签；这些跟 OS 走，不是我们的行为。

## Out of Scope

- Stage 2：QML 菜单、删 action table / `MenuModel` / 投影里的 `menus` / `Landing` / `ArgFrom` / `trigger_action`、`commands` context 对象、`@mmdm.command`、keymap 的 objectName 目标、每动作一个 `Q_INVOKABLE`、插件加菜单行。
- 插件面板、Python 定义的 QML 类型、QML→Python 的通用桥。
- 删除 `close_window`、`screenshot`、`time_*`。
- Linux 验证；这一批只在 Windows 上验收，Linux 的 PySide6/Qt 共存另开一次 spike。
- 把外壳改成 QWidget。

## Further Notes

- `spec-draft.md` 是可行性评估与整个 PySide6 路线的背景；它里面“路线里不引入 QtWidgets”那句只对**外壳与面板**成立。这一批把原生 QtWidgets 用于模态系统对话框（文件/整数/消息），不是外壳。
- Stage 2 已定的架构与仍空着的枝（`commands` 住哪、失败怎么报、三个菜单读数的去留、插件加菜单行）记在 draft 的末尾；等这一批落地后再开一份 spec。
- 两份 catalog 读取器（C++ 与 Python）是这一批刻意的重复；如果哪天插件系统让 Python 成为唯一读取器，C++ 那份可以退成“只读启动时需要的那几行”。
- 剪掉 PySide6 自带 Qt 副本是这一批唯一未实测的打包假设；第一个打包票要验证它，并保留整份 wheel 的退路。

## 落地（收口）

- 九张票全部落地。主干读数：全量档 345/345、自检档 387/387、`mise run pack` 绿（354 项、47 206 004 B）。
- 与基线 `040a86e4` 的对照：307 例 → 345 例；基线那 307 例一条不少、全绿，新增的全部落在本批新模块（104/105/106/107/108/109/17 与两条打包相关扩容）。
- 剪掉 PySide6 自带 Qt 副本这条假设**成立**（净化环境里包内解释器 import 到绑定、qVersion 6.11.2、QLibraryInfo 前缀在包内），不必退回整份 wheel。
- 它的代价是包内 stub 解释器要的第二份 `._pth` 与 `sitecustomize.py`：CPython 读它加载的那份 `python314.dll` 旁边的 `._pth`，而 DLL 在包根；`import site` 只进包根那份，由 `sitecustomize` 关上用户 site 并把 `sys.path` 只留包内。理由与三种读法写在 `docs/build/portable.md`。
- 两份 catalog 读取器的逐字比对覆盖 37 个 key × 两种语言；`dialog.*` 那一段没有脚本可达的 C++ 出口，票 08 之后这些 key 的读者只剩 Python 一侧。
- 七个脚本里 `if answer['error']` 那句是死代码（算子拒绝时 `invoke_operator` 抛异常），本批保持与既有脚本同一写法，收口在 Stage 2 的 `@mmdm.command`。
- 票面各自的读数与决定写在 `issues/*.md` 的「落地」一节。

