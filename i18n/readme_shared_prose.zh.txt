{{block:agent}}
让 agent 用上这个包（客户端目录与 skill）
  把 mcp/ 这个目录放进 PATH，agent 靠它驱动眼前这个会话。
  把包里的文档复制到你 harness 读 skill 的位置：docs/*。
  那个位置常见是用户目录下的 .agents/skills/mikumikudream/，或者工作目录下的 .agents/skills/mikumikudream/，以你 harness 的实际约定为准。
{{block:data}}
数据放在哪（配置 / 工程 / 缓存 / 包）
  解到可写的地方  ⇒ 数据就在 exe 旁边：config/ projects/ cache/ packages/
  解到不可写的地方（例如 Program Files）⇒ 自动落到每个用户各自的目录（Windows 是 %LOCALAPPDATA%\MikuMikuDream，Linux 是 $XDG_DATA_HOME 或 ~/.local/share/MikuMikuDream）
  两种情况下 %cli --data-dir 都会告诉你现在生效的是哪一个。
{{block:packages}}
自己装的包（数据根下的 packages/ 那一格）
{{variant:portable}}
  解释器 import 得到的是标准库、随包的那份 Qt 绑定，以及 packages/ 那一格里的东西 —— numpy、Pillow 这类一样都不在包里。
{{variant:minimal}}
  解释器 import 得到的是 CPython 安装的标准库，以及 packages/ 那一格里的东西 —— numpy、Pillow 这类一样都不在包里。
{{end}}
  %cli packages install numpy      用你自己的 pip 取回来，装进那一格（%cli packages list 报那一格现在有什么）
  %cli packages remove numpy       再拿掉
  取回这件事交给你自己的 pip（'<python> -m pip'；$MMDM_PIP_PYTHON 点名要问哪个解释器，pip 要 23 或更新），轮子按这个解释器自己的版本与平台挑，不按那个 pip 的。-- 之后的词原样交给 pip：换索引写 --index-url，没有网络写 --no-index --find-links <目录>。
  那一格每次装与卸都整棵重算：需求记在它里面的 requirements.txt，并且只有里面每个模块都真的 import 成功才换上去 —— import 不了的那棵树会被拒，原来那棵原样还在。
{{block:control_port}}
控制端口（宿主一启动就开一个）
  线协议本身写在包内那份文档里：docs/CONTROL-PORT.md（端口号在哪报出、一次对话的形状、每条请求与响应的每一个字段）。
{{variant:portable}}
  - {{notice:loopback-only}} —— 它只绑 127.0.0.1：别的机器连不上（没有窗口的宿主把端口号报在启动那一行 stdout 与数据目录 config\control-port.json 里；有窗口的宿主在窗口底部那一格也只印端口号）
{{variant:minimal}}
  - {{notice:loopback-only}} —— 它只绑 127.0.0.1：别的机器连不上（没有窗口的宿主把端口号报在启动那一行 stdout 与数据目录 config\control-port.json 里）
{{end}}
  - {{notice:no-authentication}} —— 这个端口没有鉴权：没有口令、没有令牌、没有任何登录 —— 本机任何一个进程都能连上来驱动这个会话
  - {{notice:not-a-security-boundary}} —— 它不是安全边界：它不挡任何东西，只是让同一个会话在本机可以被脚本驱动 —— 别拿它当隔离层

