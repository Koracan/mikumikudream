# Windows / MSYS 工具坑

1. **源码级反证**：把改坏的源文件复制回去之后，必须 `touch` 源文件再重建。`CopyFile` 保留源文件 mtime ⇒ ninja 不重链，你跑的仍是旧/坏二进制。
2. **写 shell 脚本**（`.sh`，以及任务脚本里嵌的那段 `cmd /c`）：`( )` 块里不许出现裸的 `)`（包括被 `echo` 出来的括号文本）—— cmd 会让块提前结束，后面的 `exit /b 1` 从有条件退出变成无条件执行。带括号的文本放进变量，或用 `rem`。本仓入口都在 `mise-tasks/`（Python，不吃这套），只剩 vcvars 后面那一小段命令行要照这条走。
3. **比日志 / 比字节**：不要用 `diff <(sed …) b.log`（git-bash 进程替换会伪造出「全文都不一样」）。用 Python 读 `rb` 按字节比，并给 sha256；比较前把路径归一化。
4. **`text eol=crlf` 的 stat 假 ` M`**：`git status` 说改了、而 `git diff --numstat` 为空、`git hash-object --path=<path>` 与索引 blob 相同、`git update-index --refresh` 一直说 `needs update` ⇒ 那是 stat 缓存假象。修法：`git add --renormalize -- <path>`。判「零迁移」要同时看 `git diff --numstat -- <paths>` 与 `git hash-object --path=<path>` vs `git ls-files -s`；不要只看 `git status`。新检出不会出现这个假象。

5. **DPI 虚拟化**：显示缩放不是 100% 时，**DPI-unaware 的辅助进程**从 `GetWindowRect` 拿到的是
   **虚拟化坐标**（一半），而 `SetCursorPos` 与截屏都用**物理像素** ⇒ 算出来的「控件中心」落在目标的
   一半处，每一次合成点击都打偏；症状是「对话框永远关不掉」而不是报错，所以很容易去怀疑别的东西。
   修法：**任何**窗口调用之前先 `SetProcessDpiAwarenessContext(PER_MONITOR_AWARE_V2)`
   （失败就退 `SetProcessDPIAware()`），并把真正生效的那一种记进产物 —— 否则它只活在某个人的脑子里。
6. **参数里成对的反斜杠会被 msys/Git-bash 并成一个**：走 `py <代码>` 那条 argv 通道的 Python 代码里
   写 `path='C:\\\\…'`（源码级要一个字面反斜杠就得写两个），实测送到那一头的是 `path='C:\…'` ——
   于是那段代码**在源码级就坏了**（字符串把后面的引号吃掉，报的是别处的语法错，错误点离原因很远）。
   这类"带 Windows 路径的代码"改走 **stdin**（`py --`，或 `py -`）就没事：那条路上 shell 一个字节都
   不改写。
7. **用消息填对话框可能把程序弄死**：往**别的进程的对话框**里 `SendMessage(WM_SETTEXT)`
   **看起来是成功的**（`WM_GETTEXTLENGTH` 从 0 变成 1，长度核对得上），但按「确定 / OK」的那一刻
   对方可能当场死掉 —— 实测到过一次 `0xC0000094`（整数除零），整轮数据作废，而失败点离原因很远。
   教训有两条：**判据要落在同一份数据上**（`WM_GETTEXTLENGTH` 只证明字符串进去了，不证明对方能用它），
   以及这类对话框（文件保存框、渲染设置框）**用真鼠标键盘填**；`WM_SETTEXT` 只对**你自己进程**的窗口
   或主窗口上的普通控件用。顺带一条：`GetWindowTextW` 读不到别的进程的子控件文本，
   「有没有写进去」只能用 `WM_GETTEXTLENGTH` 这种**不带指针**的消息看。

