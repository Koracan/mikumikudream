# 05: 便携数据目录

**What to build:** 数据跟着包走；包放在不可写的地方也不崩。

**Blocked by:** None (can start immediately)

**Status:** 已实施（落地记录见 Comments）

- [x] 探测 exe 所在目录是否可写：可写 ⇒ `config/`、`projects/`、`cache/` 落在 exe 旁；不可写 ⇒ 落 `%LOCALAPPDATA%`
- [x] 两条路都有一条**会红的断言**：强制走便携路时数据真的在 exe 旁；强制走用户目录路时数据真的在 `%LOCALAPPDATA%`
- [x] 不可写时**不许崩**，并给出一条可见提示说明数据落在哪里
- [x] 一个 CLI 出口能打印当前生效的数据目录（供用户与测试判）

## Comments

**落地**：src/runtime/data_dirs.{h,cpp}（唯一实现）、mmdm --data-dir（判据出口）、
docs/adr/0014（决定与理由）、tests/test_05_portable_data.py（6 个用例）。

**决定**：exe 旁**真的写一次**探测可写性（不是看属性位）；可写 ⇒ 数据根 = exe 所在目录
（config/ projects/ cache/）；不可写 ⇒ %LOCALAPPDATA%\MikuMikuDream 并打一条可见 [WARN]，**不崩**。
逃生口 $MMDM_DATA_DIR（权威）与 $MMDM_DATA_MODE=portable|user（强制）；认不出的 mode 报 rc=2 并点名。

**实测踩到的坑（属性位判不出可写）**：给目录加 icacls /deny 之后 FILE_ATTRIBUTE_READONLY
一点没变，而 CreateFileW 已经用 ERROR_ACCESS_DENIED(5) 拒绝了 ⇒ 判据必须是"真的写一次"。
测试里**真的**用 icacls /deny 走了一遍真探针（不是只用开关模拟），try/finally 里撤掉。

**原始输出（三种模式 + 不可写）**：
    [INFO] data mode: portable / data root: ...\build\config dir ... = ...\build/config
    [INFO] data reason: exe 所在目录可写（真的建了一个探针文件再删掉）
    [INFO] data mode: user / data root: C:\Users\korac\AppData\Local/MikuMikuDream
    [WARN] exe 所在目录不可写（在 exe 旁建不了探针文件：...（Win32 错误 5）），数据落在用户目录：...
    [FAIL] $MMDM_DATA_MODE 的值认不出：porable（只认 portable / user；空 = 自动判）   ← rc=2
    撤掉 deny 之后：data mode: portable（证明上面那条判的是真探针，不是别的东西）

**边界**：--data-dir 会**建目录**（幂等），所以它不是纯查询命令；这一点写进了 --help 与文档。
GUI 目前没有写数据的路径；将来它真要落盘时必须走同一份 resolve_data_dirs()（ADR-0014 第 5 条）。
