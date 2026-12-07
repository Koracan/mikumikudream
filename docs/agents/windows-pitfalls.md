# Windows / MSYS 工具坑

1. 源码级反证：把改坏的源文件复制回去之后要 `touch` 再重建。`CopyFile` 保留 mtime，ninja 不重链，你跑的仍是旧 / 坏二进制。
2. 写 `.sh`（以及任务脚本里嵌的 `cmd /c`）：`( )` 块里的括号文本放变量，或用 `rem`。裸的 `)` 会让 cmd 提前结束块，后面的有条件退出变成无条件执行。本仓入口都在 `mise-tasks/`（Python），不吃这套。
3. 比日志 / 比字节：用 Python 读 `rb` 按字节比，并给 sha256，比较前归一化路径。git-bash 的 `diff <(sed …) b.log` 进程替换会伪造出「全文都不一样」。
4. `text eol=crlf` 的 stat 假象：`git status` 说改了、`git diff --numstat` 为空、`git hash-object --path=<path>` 与索引 blob 相同，那是 stat 缓存，`git add --renormalize -- <path>` 修掉。判「零迁移」要看 numstat 与 hash-object 两处。
5. DPI 虚拟化：显示缩放不是 100% 时，DPI-unaware 的辅助进程从 `GetWindowRect` 拿到的是虚拟化坐标（一半），而 `SetCursorPos` 与截屏用物理像素，合成点击全打偏；症状是「对话框永远关不掉」而不是报错。任何窗口调用之前先 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`（失败退 `SetProcessDPIAware()`），并把真正生效的那一种记进产物。
6. `py <代码>` 那条 argv 通道上，msys 会把成对的反斜杠并成一个：源码级写两个反斜杠，送到那一头只剩一个，于是那段代码在源码级就坏了，报的是别处的语法错。带 Windows 路径的代码走 stdin（`py --` / `py -`），那条路 shell 一个字节都不改写。
7. 往别的进程的对话框里 `SendMessage(WM_SETTEXT)` 看起来成功（`WM_GETTEXTLENGTH` 从 0 变 1，长度也对得上），按「确定」的那一刻对方可能当场死掉 —— 实测过一次 `0xC0000094`。文件保存框、渲染设置框这类对话框用真鼠标键盘填；`WM_SETTEXT` 只对自己进程的窗口或主窗口上的普通控件用。`GetWindowTextW` 读不到别的进程的子控件文本，「写进去了没有」只能用不带指针的消息看。
8. 剪 wheel 自带的 Qt：Windows 的 DLL 按名字解析，进程里已经有同名模块时加载器直接给那一份，所以「wheel 里那份删掉也能 import」成立的前提是 exe 先把宿主 Qt 加载起来。反过来，先 import 绑定再加载宿主 Qt、或把宿主那份改个名字，都会静默落到 wheel 的那一份上；症状不是报错，而是 `QLibraryInfo` 指到 site-packages 而不是包内。
9. `git archive` 吐的不是提交里的字节：它按 `core.autocrlf` 与 `.gitattributes` 的 `eol` 改写行尾，拿它当「pin 处字节」比，在 `core.autocrlf=true` 的机器上会对没有行尾规则的文件假红（`git -c core.autocrlf=false archive` 只挡住配置，挡不住属性）。要原始字节就读 blob：`git ls-tree -r` + `git cat-file --batch`。
10. 起一个可能不是程序的文件：加载器对没有 MZ 映像头的文件（哪怕它叫 `.exe`）会弹「不支持的 16 位应用程序」模态框，无人值守的整跑停在那儿等人点确定，症状是挂起而不是报错。起之前先看映像头（`tests/run_all_graph.py` 的 `can_be_started`），或让 `SetErrorMode(SEM_FAILCRITICALERRORS)` 罩住这一次启动（`tools/toolchain/compiler_cache.py` 的 `_run`），那时它当场变成 `WinError 216`。夹具不要自己写这种文件，用 `tests/fake_program.py`。
