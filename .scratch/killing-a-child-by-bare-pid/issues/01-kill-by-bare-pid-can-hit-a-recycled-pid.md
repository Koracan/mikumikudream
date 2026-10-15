# 01: 收尾时按裸 pid 杀子进程，会打到别人刚起的那个

**What to build:** 把"按裸 pid 收尾"换成**先确认身份再动手**（或换成句柄/job 那一类与身份绑定的收法），让收尾不可能落到一个**不是自己要收的**进程上；并把这处脆弱性写成一条能失败的路。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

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