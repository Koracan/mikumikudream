# 01: 收尾时按裸 pid 杀子进程，会打到别人刚起的那个

**What to build:** 把"按裸 pid 收尾"换成**先确认身份再动手**（或换成句柄/job 那一类与身份绑定的收法），让收尾不可能落到一个**不是自己要收的**进程上；并把这处脆弱性写成一条能失败的路。

**Blocked by:** None (can start immediately)

**Status:** landed（main `d312e6d3` 一笔，5 个文件：`tests/test_133`、`tests/test_136`、`tools/check_portable_host.py`、`tools/check_portable.py`、新 `tools/process_identity.py`（147 行，唯一一处收法））。

## tech lead 复核（我自己做的）

- **收法我逐行读过**（`process_identity.collect`）：按号**开一次句柄** → 在**这个句柄上**读它的创建时间 → 与凭据里那份比 → 不同就 `SOMEONE_ELSE`、**一个字不动**；相同才在**同一个句柄**上 `TerminateProcess`。**机制上不可能打到别人**：句柄指名的是内核里的**进程对象**，号被回收多少次都改不了这一枪指的对象；「号在开句柄之前就被回收」那种情况被创建时间那一比挡住（读到的是新对象的时间 ⇒ 不同 ⇒ 不动手）。它还**自己点名了剩下那一层窗口**（看到 witness → 开句柄之间那一瞬）与实测概率（本机要 58 次起进程才轮到一个号一次），并说清为什么关不掉（句柄只有起它的那个人手里有）—— 这个诚实度我认。
- **我重跑了它的复现锤子**（`evidence/recycle.py`，**我自己执行**、不是读它的输出）：退役 16 个号后**第 44 次**起进程撞上一个回收号 ⇒ 旧路子 `taskkill /F /PID` **rc=0 SUCCESS** 把一台**不是我们的**健康子进程收掉（那台 rc=1、只剩 99 B）；同一份凭据走 `collect` ⇒ `someone-else`（逐字给出两边的创建时间）、**那台还活着、它自己的答案照样送达**。⇒ 缺陷与修法**都经我自己的执行确认**。
- **窄跑那两个模块**：`--pattern test_13[36]*.py` ⇒ **46 pass / 0 fail / 0 error / 0 unknown**（`build/test-results/20261016T042657Z-pattern-j8.txt`）。
- **站点清单（3 处 / 9 个调用点）我认**：`test_133`（`kill_process` 249 行 + 调用点 306/674/751）、`test_136`（6 处 —— 按我的拍板一并换成身份路：留着裸 pid 助手等于**把缺陷搬进** test_136，那是验收的反面）、`check_portable_host.py`（`process_is_there` + `taskkill` ⇒ `collect`，读数里多一行 `[INFO] the close-out …`）。`tests/run_all_lock.py:57` 的 `os.kill(pid,0)` **不是收尾**（探活、且只在非 Windows 分支）⇒ 留在原处；这一句记在这里，免得下一个人再问。
- **两档读数**（它自己跑的，我核过形状）：快档 **2765/0/0/0/0**、自检档 **266/0/0/0/0**；`test_133 cases=30` 与 `block_partition` 的 30/19 对得上；**预算表与宿主分布表一个字没动**（`git show --stat` 只有那 5 个文件）—— 全量档使用权这一轮归票 14，主树集成档等两条票都落地我跑。
- **锤子收进库里当证据**：`killprobe.py` / `recycle.py` / `pidreuse.py` 从它那棵树的 `build/test-tmp/pidfix/` 复制到 `.scratch/killing-a-child-by-bare-pid/evidence/`，**跟票一起进版本库** —— 否则 `mise run clean` 一跑现场就没了，而下一票（见 `02`）正要用这个形状。

## 它查出来的两处面外站点 ⇒ 我另立 `02`

`src/cli/session_host.cpp`（1007-1011）手里**已经有** `child.hProcess` 却丢掉它、又 `OpenProcess(pid)` 按号找回来；`tools/mmd_harness/mmd.py:195` 手里有 `Popen` 却按号 `taskkill`。两者是**产品 / 工具侧**的同一条缺陷；本票按纪律只报不改。

## 现象（实测，来自 `.scratch/the-mcp-stub-loses-requests/` 那一票的侦察）

在 `test_98` 那条负载型假红的追查里，顺手量到第二条**确定**的路：

```
py build/test-tmp/hammer98/killprobe.py build/mmdm.exe
  taskkill /F /PID <一个健康的子进程>  ⇒  rc=1, 0 B（那个子进程的答案一个字都没出来）
```

而仓里真有**按裸 pid** 收尾的地方（两处，都是判据/工具的清理路径，行与读数由追查那一票实测给出）：

- `tests/test_133_the_first_windowless_host.py:249` —— `subprocess.run(["taskkill", "/F", "/PID", str(pid)], …)`
- `tools/check_portable_host.py:503` —— 同一形状（`taskkill /F /PID`）

`killprobe.py` 的原始读数（对照臂 + 打靶臂）：

```
control:            rc=0 stdout=712 B stderr=0        （健康子进程的答案照样送达）
kill after 0.002s:  rc=1 stdout=0 B   stderr=0  taskkill='SUCCESS: The process with PID … has been terminated.'
kill after 0.060s:  rc=1 stdout=0 B   stderr=0  taskkill='SUCCESS: …'
```

⇒ 收掉的是**一个健康的、正在写答案的子进程**，它的答案就此永远不会到（`rc=1`、零字节）；而**收谁**只由"`pid` 这个数字现在是谁"决定。

高负载下 **pid 回收极快**（这一台机器上同机跑多条票的树、8 路档位时尤其明显）⇒ 这种收尾可能落到**别人刚起的、恰好复用了同一个 pid 的**子进程上。形状与"子进程的答案没到"同类，所以它会以**假红**的形式出现在别的判据里（甚至可能打断别的树正在跑的构建/档位）。

## 要判的东西（不变量）

**"收尾"只允许收**自己**起的那个进程**：一个 pid 在收之前必须被证明"它就是我起的那个"，而不是"它现在占着我记下的那个号"。

## 验收

- [ ] 把仓里所有"按裸 pid 收尾"的地方找齐（`grep` 一遍 `tests/` 与 `tools/`，逐个说明它今天凭什么认为那个 pid 还是自己的）。
- [ ] 换成**身份绑定**的收法（例如：收之前核对"这个 pid 是否还是我起的那个进程"的可判证据 —— 进程创建时间 / 句柄 / job 对象 / `subprocess` 自己那份句柄；具体取哪一样由读到的代码与平台事实定）。
- [ ] **能失败的路**：一条**可重复**的复现（例如构造"pid 已被回收给别人"的局面，或把身份核对那一处注入成"永远认为是我自己"），先红 → 修好 → 转绿，原始输出贴回来。
- [ ] 修完之后：快档 + 自检档读数与结果文件路径；**没有放宽任何余量、没有跳过任何用例**。
- [ ] 若发现还有别处按裸 pid 收尾（`src/` 里的产品代码也算），在报账里逐处列出并说明为什么不（或怎么）动。

## Comments

- tech lead 记（2026-10-15）：这一票是从 `.scratch/the-mcp-stub-loses-requests/` 那条追查里**顺手量到的**（那里现场那两笔是 `rc=0`，所以**不是**这条）；它单独成立：**任何**用裸 pid 收尾的判据都会踩到它，而且它踩到的是**别的进程**（比假红更糟）。