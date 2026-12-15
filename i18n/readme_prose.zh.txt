{{variant:portable}}
MikuMikuDream %version 便携版（%platform）

双击 %launcher 打开界面，或者在终端里起 %gui（它是一个编辑器：窗口自己持有一个会话）
命令行用 %cli，例如：
    %cli --help
    %cli --version
    %cli --python-info      （会拿哪一份 CPython 运行时、为什么）
    %cli --data-dir         （数据目录在哪、为什么；会把它建出来）

文件：先导入模型，再导入动作，然后定位帧、打键、存盘。
  - {{action:new_project}} —— 清空会话
  - {{action:import_pmx}} —— 选一个 .pmx 装上模型（视口里画出来、结构视图里列出骨头）
  - {{action:import_vmd}} —— 选一个 .vmd 把动作装进当前模型（底部时间轴上有帧可擦了）
  - {{action:open_project}} —— 打开之前保存的工程文件：模型引用与内嵌的动作一起回来，游标落在存盘时那一帧
  - {{action:save_project}} —— 把当前会话写成工程文件（模型按相对路径引用、动作内嵌在文件里）—— 下次接着做
  - {{action:export_baked_vmd}} —— 挑要烘焙的模型、要写出的帧和文件落到哪里：每份模型一份 VMD，旁边跟着说明它由什么烘出来的清单（与 export_baked_vmd 那次调用写的字节相同）
  - {{action:quit}} —— 关掉窗口

编辑
  - {{action:undo}} —— 退掉上一次编辑（一层最外层作用域 = 一步：一次调用，或一段脚本；擦洗不进撤销栈）
  - {{action:redo}} —— 把撤销掉的那一步再做回来
  - {{action:keypose}} —— 先在左边结构视图里点一根骨，再把这一帧看见的姿态写成键
  - {{action:copy_keys}} / {{action:cut_keys}} —— 保存选中的键和此时的光标帧；剪切也会从动作中删除这些键。
  - {{action:paste_keys}} —— Ctrl+V 将剪贴板中的键统一偏移「当前光标帧 − 复制或剪切时的光标帧」，键之间的间隔不变。
  - {{action:edit_start_frame}} —— 问一个帧号，把时间轴的起点改成它（一次撤销；站在它之前的游标会被一起带过来，它之前的键仍留在动作里，只是藏起来）

视图：显示和布局
  - {{action:view_viewport}} —— 显示 / 隐藏视口
  - {{action:view_timeline}} —— 显示 / 隐藏时间视图（列是整数帧，菱形是有键的格子）
  - {{action:view_structure}} —— 显示 / 隐藏左边结构 dock（这一场会话的行：场景相机、模型、它的骨与变形组；点一行就是选中它）
  - {{action:view_properties}} —— 显示 / 隐藏右边的属性 dock（选中骨的那些数字，或选中变形的权重；回车落值，打字时预览）
  - {{action:view_attach}} —— 把视口附着到场景相机上：画面改用镜头轨在这一帧自己的取景，三格鼠标手势写的就是那台相机（不是编辑器相机），回车把这一帧的取景落成一个镜头键
  - {{action:view_gizmo}} —— 在选中的骨骼上画那三个手柄，或者不画
  - {{action:view_grid}} —— 在地面上画那张世界网格，或者不画
  - {{action:view_axes}} —— 在视口里画那三根世界坐标轴（红 x、绿 y、蓝 z），或者不画
  - {{action:view_overlay}} —— 用 gpu 渲染器画那层叠加层（选中模型的骨标记：每根骨一个，不能平移的骨是圆、能平移的是方；朝子骨连线，IK 骨的空隙填上；加上场景相机的图形：视锥与注视点上的圆点），或者不画 —— 这一层默认关
  - {{action:view_console}} —— 显示 / 隐藏窗口底部的 Python 控制台（一开始是收起的）：一次一行，跑在这个窗口的会话上，命名空间在多行之间保持

播放：播放、步进和预览
  - {{action:play_pause}} —— 开始或停下常驻的那一拍播放（与时间轴上那个播放按钮做的是同一件事）
  - {{action:step_back_one}} —— 游标后退一帧（到头就停在首帧）；不推进物理世界
  - {{action:step_forward_one}} —— 游标前进一帧（只有首帧会钳住单步）；不推进物理世界
  - {{action:step_back_ten}} —— 游标后退十帧（到头就停在首帧）；不推进物理世界
  - {{action:step_forward_ten}} —— 游标前进十帧（只有首帧会钳住单步）；不推进物理世界
  - {{action:view_physics}} —— 开 / 关这个会话的物理预览：开 = 用 stable 那份 profile 真的推进物理（与导出、与命令行 bake 的默认同一份），关 = 纯 FK / IK（none）。当前状态看状态栏那一行（profile= / physics=）；切一次 = 就地换 profile（模型、它们的动作、撤销栈与选择都原样不动）
  - {{action:view_preview_export}} —— 把这个会话切到导出预览：世界从起始帧连续跑到你站的那一帧，逐位可复现 —— 交付与判据读的就是这一份。此刻这一格见状态栏那一行的 preview= 一格。
  - {{action:view_preview_real_time}} —— 把这个会话切到实时预览：世界带着此刻的状态继续走，不可复现 —— 编辑时看的就是这一份。此刻这一格见状态栏那一行的 preview= 一格。
  - {{action:view_reset_physics}} —— 丢弃物理世界的历史，在你此刻站的那一帧上重新播种，然后接着往下走（帧号不动、动作一个字节不动、不算一次编辑）。它只在实时预览下做事 —— 导出预览里每一次需要世界的读都从起始帧重放，那里没有历史可丢。此刻这一格见状态栏那一行的 preview= 一格。

帮助
  - {{action:help_usage}} —— 把与命令行 --help 同一份的用法显示在窗口底部的「帮助 / Help」面板里（可滚动、可选中），状态栏那一行也接上同一段文本；无头（offscreen）下不亮面板 —— 结论只进状态栏与命令日志
  - {{action:help_about}} —— 版本 / Qt/ 平台 / 许可与源码获取路径

包里有什么
  %launcher / %gui / %cli   用户双击的那个、窗口本体与 CLI。launcher 起好窗口就返回，stdout 与退出码属于另外两个程序（Linux 上前两个是同一个文件）；CLI 不链 Qt。
  Qt %qt                     运行库与插件都在 lib/ 里（它的插件目录：platforms styles imageformats generic tls networkinformation）
  CPython %cpython                官方 embeddable 运行时，整个都在 python/ 里：python3XX.dll、python.exe、标准库与 ._pth
  python_vendor/                  随包的 pip（wheel 与元数据），%cli pip 只跑这一份
  python_scripts/                 mmdm 库和接在 Qt 操作上的内置 Python 函数
  plugins/                        随包的插件：一个插件一个目录，目录名就是窗口启动时导入的那个包名（见下面那一节）
  C/C++ 运行库                   系统里没有的那一部分随包（app-local）；Linux 上它属于发行版（glibc / libstdc++）—— 两个平台都不需要另装
  licenses/                       许可与第三方声明；Qt 的源码获取途径见 licenses/Qt-SOURCE-OFFER.txt
  docs/                           随包的文档：SKILL.md 与 CONTROL-PORT.md
  mcp/                            随包的 agent 前端（包装程序 + 两个 shim）：把这个目录放进 PATH，见下面那一节
  manifest.json                   包内清单：每个文件的相对路径与 sha256

{{variant:minimal}}
MikuMikuDream %version 最小版（%platform）

这个包是 MikuMikuDream 的命令行与 MCP 客户端：它运行脚本和无窗口会话。它没有图形界面：Qt、PySide6、插件、Python 运行时、标准库与缓存都不在包里。

请先安装同架构的标准 CPython %series.x。Windows 上把含有 %python_dll 的目录放进 PATH；Linux 上动态加载器必须能找到 %python_so。%cli --python-info 会说明它用哪一份解释器、为什么。

这个包不带 pip 命令，也不带包目录：Python 包来自你所选 CPython 安装自带的 site-packages 与用户 site（含 PYTHONUSERBASE），用那份解释器自己的 pip 安装即可。

命令行用 %cli，例如：
    %cli --help
    %cli --version
    %cli --python-info      （会拿哪一份 CPython 运行时、为什么）
    %cli --data-dir         （数据目录在哪、为什么；会把它建出来）
    %cli python script.py   （在它自己的会话上跑一个脚本；- 表示从 stdin 读）
    %cli --session start    （在后台起一个没有窗口的宿主；打印端口和 pid）
    %cli --session stop     （结束后台宿主并删掉它的端口文件）
    %cli --api-json         （本包的 API，机器可读 JSON）
    %cli --python-stub      （mmdm.ops 的 stub）
    %cli --project-schema   （工程文档的 JSON Schema）

脚本用 mmdm.ops.<name>(**params) 调算子；help(mmdm.ops.<name>) 是一条算子的手册，docs/SKILL.md 是给 agent 的指南。把 mcp/ 放进 PATH 后，写一个脚本：
    import mmdm
    print(mmdm.ops.state()["frame"])
再用它在这个控制端口背后的会话里跑：
    mmdm-mcp run script.py

包里有什么
  %cli 命令行与无窗口宿主（不链 Qt）
  %mcp 会话控制端口的 MCP 客户端（把它的目录放进 PATH，见下文）
  python_scripts/mmdm/     __init__.py、_callback.py、ops.pyi、py.typed
  docs/                    SKILL.md 与 CONTROL-PORT.md
  licenses/                许可与第三方声明
  README.txt、README.zh.txt 英文与中文说明
  C/C++ 运行库             系统里没有的那部分 C/C++ 运行库

{{end}}
让 agent 用上这个包（客户端目录与 skill）
  把 mcp/ 这个目录放进 PATH，agent 靠它驱动眼前这个会话。
  把包里的文档复制到你 harness 读 skill 的位置：docs/*。
  那个位置常见是用户目录下的 .agents/skills/mikumikudream/，或者工作目录下的 .agents/skills/mikumikudream/，以你 harness 的实际约定为准。

{{variant:portable}}
数据放在哪（配置 / 工程 / 缓存 / 包）
  解到可写的地方  ⇒ 数据就在 exe 旁边：config/ projects/ cache/ packages/
  解到不可写的地方（例如 Program Files）⇒ 自动落到每个用户各自的目录（Windows 是 %LOCALAPPDATA%\MikuMikuDream，Linux 是 $XDG_DATA_HOME 或 ~/.local/share/MikuMikuDream）
  两种情况下 %cli --data-dir 都会告诉你现在生效的是哪一个。

自己装的包（数据根下的 packages/ 目录）
  解释器 import 得到的是标准库、python_vendor/ 里的 pip、随包的那份 Qt 绑定，以及装在 packages/ 目录里的东西 —— numpy、Pillow 这类一样都不在包里。
  %cli pip install numpy      用随包的 pip 装进 packages/ 目录（%cli pip list 报那里现在有什么）
  %cli pip uninstall numpy    再拿掉
  %cli pip 用包内自己的解释器跑 python_vendor/ 里钉住的那份 pip；pip 的参数、输出流与退出码原样透传，不找 PATH 上的 Python，默认只装 wheel（源码构建不在本包范围内）。命令包括 install、uninstall、list、show、check、freeze、--upgrade 与 -r/--requirement；换索引写 --index-url，没有网络写 --no-index --find-links <目录>。
  python_vendor/ 里的 pip 与包自带的 Python、Qt 都不会被改动：安装只落在 packages/ 目录下；换 MMDM_DATA_DIR 就得到一套独立的环境。
{{variant:minimal}}
数据放在哪（配置 / 工程 / 缓存）
  解到可写的地方  ⇒ 数据就在 exe 旁边：config/ projects/ cache/
  解到不可写的地方（例如 Program Files）⇒ 自动落到每个用户各自的目录（Windows 是 %LOCALAPPDATA%\MikuMikuDream，Linux 是 $XDG_DATA_HOME 或 ~/.local/share/MikuMikuDream）
  两种情况下 %cli --data-dir 都会告诉你现在生效的是哪一个。

Python 包（来自你自己的 CPython 安装）
  解释器 import 得到的是你那份 CPython 安装的标准库、site-packages 与用户 site（遵循 PYTHONUSERBASE），以及那份安装里本来就有的一切 —— numpy、Pillow 这类一样都不在包里。
  用那份解释器自己的 pip 安装（例如 python -m pip install --user numpy）；这个包不带 pip 命令、不带私有 Python，也不带包目录；换 MMDM_DATA_DIR 只挪动数据根。
{{end}}
{{variant:portable}}

插件（exe 旁的 plugins/）
  每个插件是 exe 旁 plugins/ 下的一个目录，用户模式也从这里加载。随包插件在编辑菜单中提供高级键编辑，在文件菜单中提供 MMD 工程导入和 PMX 骨骼改名。移除某个目录再重启，只会去掉该插件的操作。
  新增插件时，在由小写字母、数字和下划线组成的可导入目录中放入 plugin.py，定义 register(add_menu_actions)。例如 add_menu_actions('file', [('plugin.example.label', run)])，run 是普通 Python 函数。同目录下可选的 catalog.tsv 自动提供翻译，操作按登记顺序作为一组追加到目标菜单。插件与内置脚本具有同等权限；这里只隔离加载失败，不提供沙箱。
  改插件要重启：窗口在启动时把每个插件导入一次，不监视目录 —— 改动由下一次启动读到，这一次不会。

不需要安装任何东西：Qt 与 CPython 都在包里。
{{end}}

控制端口（宿主一启动就开一个）
  线协议本身写在包内那份文档里：docs/CONTROL-PORT.md（端口号在哪报出、一次对话的形状、每条请求与响应的每一个字段）。
{{variant:portable}}
  - {{notice:loopback-only}} —— 它只绑 127.0.0.1：别的机器连不上（没有窗口的宿主把端口号报在启动那一行 stdout 与数据目录 config\control-port.json 里；有窗口的宿主在窗口底部那一格也只印端口号）
{{variant:minimal}}
  - {{notice:loopback-only}} —— 它只绑 127.0.0.1：别的机器连不上（没有窗口的宿主把端口号报在启动那一行 stdout 与数据目录 config\control-port.json 里）
{{end}}
  - {{notice:no-authentication}} —— 这个端口没有鉴权：没有口令、没有令牌、没有任何登录 —— 本机任何一个进程都能连上来驱动这个会话
  - {{notice:not-a-security-boundary}} —— 它不是安全边界：它不挡任何东西，只是让同一个会话在本机可以被脚本驱动 —— 别拿它当隔离层
