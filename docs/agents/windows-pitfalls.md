# Windows / MSYS 工具坑

1. **源码级反证**：把改坏的源文件复制回去之后，必须 `touch` 源文件再重建。`CopyFile` 保留源文件 mtime ⇒ ninja 不重链，你跑的仍是旧/坏二进制。
2. **写 `.bat`**：`( )` 块里不许出现裸的 `)`（包括被 `echo` 出来的括号文本）—— 会让块提前结束，后面的 `exit /b 1` 从有条件退出变成无条件执行。带括号的文本放进变量，或用 `rem`。
3. **比日志 / 比字节**：不要用 `diff <(sed …) b.log`（git-bash 进程替换会伪造出「全文都不一样」）。用 Python 读 `rb` 按字节比，并给 sha256；比较前把路径归一化。
4. **`text eol=crlf` 的 stat 假 ` M`**：`git status` 说改了、而 `git diff --numstat` 为空、`git hash-object --path=<path>` 与索引 blob 相同、`git update-index --refresh` 一直说 `needs update` ⇒ 那是 stat 缓存假象。修法：`git add --renormalize -- <path>`。判「零迁移」要同时看 `git diff --numstat -- <paths>` 与 `git hash-object --path=<path>` vs `git ls-files -s`；不要只看 `git status`。新检出不会出现这个假象。
