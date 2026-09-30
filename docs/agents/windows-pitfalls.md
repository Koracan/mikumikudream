# Windows / MSYS 工具坑（实测）

> 引用方：`docs/build/qt-gui.md`（工具坑）、`docs/adr/0014-portable-data-lives-next-to-the-exe.md`、`docs/adr/0016-line-endings-are-part-of-the-interface.md`。

## 1. `CopyFile` 保留源文件的 mtime ⇒ 源码级反证会跑到旧二进制上

Windows 的 `CopyFile` **保留源文件的 mtime**。所以做**源码级**反证时（改坏源码 → 重建 → 看红 → 把源文件复制回去 → 重建），
复制回去**不会**让 ninja 认为需要重链 ⇒ 你跑的其实还是那份"坏"的（或旧的）二进制。
**复制回去之后必须 `touch` 源文件再重建。** 这类假红 / 假绿会让一条反证**什么都没测**，与"没有反证"等价（见测试准则 §1.1）。

## 2. cmd 的 `( )` 块里出现一个裸的 `)`

cmd 的 `( )` 块里**出现一个裸的 `)`**（例如某个被 `echo` 出来的字符串里带括号）会让这个块**提前结束**，
它后面的行于是"漏"到顶层去执行 —— 实测后果是一条 `exit /b 1` 从"有条件退出"变成**无条件执行**，
于是脚本的失败码再也说明不了任何事。写 `.bat` 时把带括号的文本放进变量、或者改用 `rem` 说明。

## 3. git-bash 的进程替换 `diff` 会把每一行都报成不同

`diff <(sed …) b.log` 会把每一行都报成不同（进程替换 + MSYS 的文本模式会伪造出"全文都不一样"的假红）。
要比两份日志 / 两份字节，**按字节比**（Python 读 `rb`）并给 **sha256**；把路径归一化之后再用 Python 比。

## 3. `text eol=crlf` 的 stat 假 ` M`

`text eol=crlf` 规则下的文件，index 里缓存的**尺寸**有时是 **blob 的字节数**（LF 那个数）；
此时 `git status` 会把它报成 ` M`，而 `git diff --numstat` 是**空的**、
`git hash-object --path=<path>` 与索引 blob **相同**、`git update-index --refresh` 还一直说 `needs update`。
⇒ 那是 **stat 缓存**的假象，不是内容改动。修法：`git add --renormalize -- <path>`（blob 不变，只刷新 stat；实测立刻转干净）。
★ 新检出（`core.autocrlf` 真 / 假都一样）不会出现它；判"零迁移"要同时看 `git diff --numstat -- <paths>` 与
`git hash-object --path=<path>` vs `git ls-files -s`（索引 blob）一起看 —— **不要**只看 `git status` ★。
