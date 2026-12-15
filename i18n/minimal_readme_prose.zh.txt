MikuMikuDream %version 最小版（%platform）

这个包是 MikuMikuDream 的命令行与 MCP 客户端：它运行脚本和无窗口会话。它没有图形界面：Qt、PySide6、插件、Python 运行时、标准库与缓存都不在包里。

请先安装同架构的标准 CPython %series.x。Windows 上把含有 %python_library 的目录放进 PATH；Linux 上动态加载器必须能找到 libpython。%cli --python-info 会说明它用哪一份解释器、为什么。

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

脚本用 mmdm.ops.<name>(**params) 调算子；help(mmdm.ops.<name>) 是一条算子的手册，docs/SKILL.md 是给 agent 的指南。

无窗口运行
  %cli python script.py [-- 参数...] 在它自己的会话上跑一个脚本。
  %cli --session start 让宿主留在后台并打印端口与 pid；%cli --session stop 结束它。
  把 mcp/ 放进 PATH 后运行 mmdm-mcp，就能通过控制端口驱动正在运行的会话。
  docs/SKILL.md 讲 Python API 与 agent 前端；docs/CONTROL-PORT.md 是线协议。

包里有什么
  %cli 命令行与无窗口宿主（不链 Qt）
  %mcp 会话控制端口的 MCP 客户端（把它的目录放进 PATH，见下文）
  python_scripts/mmdm/     __init__.py、_callback.py、ops.pyi、py.typed
  docs/                    SKILL.md 与 CONTROL-PORT.md
  licenses/                许可与第三方声明
  README.txt、README.zh.txt 英文与中文说明
  C/C++ 运行库             系统里没有的那部分 Windows CRT

{{include:agent}}

{{include:data}}

{{include:packages}}

{{include:control_port}}
