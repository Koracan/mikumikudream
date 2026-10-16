# 02: 手里已经握着那个句柄，却按号找回来

**What to build:** 把下面两处**换成本来就有的那个句柄**（`TerminateProcess(child.hProcess)` / `proc.kill()`），让它们与 01 同一条口径：收尾只落在**自己起的那个进程对象**上；并把这条脆弱性写成一条能失败的路（01 的三份锤子已收进 `evidence/`，直接沿用它们的形状）。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

## 为什么它是缺陷（01 实测出来的）

01 把判据侧「按裸 pid 收尾」的站点全换成了身份绑定（`tools/process_identity.py`）。它收口时报出**两处面外同类站点**，都是同一个形状的**更坏版本** —— 手里**本来就有句柄**，却丢掉它、再按号找回来：

1. **`src/cli/session_host.cpp:1007-1011`（产品侧）**：手里已经有 `child.hProcess`（`CreateProcess` 的返回），却 `OpenProcess(PROCESS_TERMINATE, FALSE, child_pid)` 再找一次。
   - **为什么坏（措辞已按实测更正，见本节末「一处更正」）**：`OpenProcess` 是按**号**找 —— 收掉的是**当时占着那个号的那个人**，不是它自己那台；而它**原本就有**那个确凿的句柄（句柄指名进程对象，不会因为号被回收而改指）。
   - **可达性（实测）**：在**这两处的现有写法下**打不到别人 —— 动手那一刻句柄还开着，而**句柄把那个号按住**（下面「一处更正」给了读数）。所以它是**潜在**（latent）缺陷：坏在**形状**，依赖一条**没写出来**的不变式（谁把 `CloseHandle(child.hProcess)` 往前挪一行、或在收尾前放掉 `Popen`，它就变成可达的）；修它的收益是**把这层依赖去掉**（起它的那个人当场就有句柄，本来就不需要「按号再找一次」这个动作）。
   - **实测形状（01 的读数）**：一台正在答请求的健康宿主被按号收掉 ⇒ 客户端读到 `the connection broke before the answer came: [WinError 10054]`；按身份走则 `someone-else`、那台活着、答案照样送到。
   - **改法**：把同一个函数里那个 `child.hProcess` 用到收尾上（不是新加机器）。
2. **`tools/mmd_harness/mmd.py:195`（工具侧）**：手里有 `Popen` 对象，却 `taskkill /PID self.proc.pid /F`。
   - **为什么坏**：`Popen.pid` 是号；`self.proc.kill()` 走的是 Python 为该子进程保留的**句柄**。
   - **改法**：一句（`self.proc.kill()`）。但要**判** —— 不然下一个人还会写回按号的形状。

## 也要看一眼的地方

- 产品那条路是不是还有人**按号找 / 按号收**：`grep` 一遍 `OpenProcess` / `TerminateProcess` / `taskkill` / `os.kill`（`src/` + `tools/` + `tests/` + `mise-tasks/`），逐个说明它凭什么认为那个号还是自己的。01 已确认**不是收尾**的两处：`tests/run_all_lock.py:57` 的 `os.kill(pid, 0)`（探活，且只在非 Windows 分支）、`tools/mmd_harness/runner.py` 与它的 `README.md` 里那两句**话**（是文字，不是站点）。
- 01 剩下的那一层窗口（「看到 witness → 开句柄」之间那一瞬）**在这里关得掉**：产品自己就是**起它的那个人**，`CreateProcess` 返回的句柄当场就有 ⇒ 不需要「再按号找一次」这个动作，窗口自然不存在。**做的时候把这一点说清** —— 它是这条票相对 01 的**实质收益**（01 只能「不再把号当身份」，这里能「从头到尾都握着句柄」）。

## 验收

- [ ] **两处都改完**，并 `grep` 一遍确认没有别的按号收站点漏下（逐条说明留在原处的为什么不是站点）。
- [ ] **能失败的路**：至少一条判据/自证**在旧形状下红、新形状下绿**（01 的先例：把旧形状注入回去 ⇒ 反证臂红并点名，正控仍绿）。措辞**不判**（只用来报），判**行为**（被误收的那台**活着**、答案照样送达）。
- [ ] **产品侧那条要有真的现场**：一台正在答请求的宿主在收尾时走身份/句柄那条路**打不到**它（01 的 `evidence/recycle.py` 与 `evidence/killprobe.py` 直接沿用；把回收号那个局面**构造出来**，不要只用「看起来对」）。
- [ ] 读数：`mise run build` + 快档 + 自检档 0/0/0；动了包验收那条路时另跑 `portable-build` + `pack_portable.py --stage-only`（**不要**跑 `mise run pack`）。**全量档使用权按当时的纪律向 tech lead 要**（同一时刻只有一个人跑）。
- [ ] 不放宽 / 跳过 / 把 `unknown` 当绿（这一台机器上 `worker … died with rc=1` 是已知假红 ⇒ **原样重跑一次**）。

## 一处更正（票面的）

票面原文说：`OpenProcess` 是按号找 ⇒ **号被回收之后**它拿到的是别人的句柄。**按本票的实测，这一句描述的路径在现有写法下走不到**：动手那一刻句柄还开着，而**句柄把那个号按住**。准确的写法是：**它收掉的是当时占着那个号的那个人，不是它自己那台；现有写法下那个人恰好就是它自己那台，但这层保证没有写在任何地方。**

**读数（lead 自己跑它那份锤子 `evidence/handle_keeps_the_number.py` 得到的，不是读它的输出）**：

- `hold_handles=False: 150 retired / 133 distinct -> hit after 4 spawns`
- `hold_handles=True : 150 retired / 150 distinct -> hit after None spawns`
- `hold_handles=False: 150 retired / 143 distinct -> hit after 2 spawns`
- `hold_handles=True : 150 retired / 150 distinct -> hit after None spawns`

⇒ **攥着句柄时那 150 个号一个都没回来；同一批放掉句柄后 2~4 次起进程就撞上一个。** 这既是「为什么现有写法打不到别人」的证据，也是「为什么这个形状仍然值得修」的证据：那层保证**只存在于一条没人写下来的不变式里**。
## Comments

- tech lead 记（2026-10-16）：这条是 01 收口时执行者按纪律**只报不改**报上来的面外站点，我立成独立票 —— 因为**它比 01 更值得修**：01 修的是「不再把号当身份」，这条修的是「本来就有的身份被丢掉了」。锤子与读数在 `.scratch/killing-a-child-by-bare-pid/evidence/`（跟票进库，`mise run clean` 冲不掉）。
