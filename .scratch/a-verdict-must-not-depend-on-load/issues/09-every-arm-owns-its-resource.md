# 09: 共享资源每臂独占

**What to build:** 判据不再和同机别人抢一个端口号：选端口那个 helper 的契约改成「**这个号一直被握着，直到把它交出去**」。

「400 条同时连接」那条**留计数事实**（每一条要么拿到答案、要么被具名拒绝）、**删除**读答案的时长上界。

**Blocked by:** 08

**Status:** ready-for-agent

- [ ] helper 的新契约有判据（号在交出去之前一直被握着）。
- [ ] 全部调用点跟着改；全仓不再有「先占住再放掉、然后把号交给子进程」。
- [ ] 「400 条」那条留计数、删上界，判词说清它判的是哪件事（不是快慢）。
- [ ] 反证：把号放掉之后不让子进程用上 ⇒ 判据红并点名。

### 集成时补的一条（2026-10-16，lead 加）：进程号 / 尸体存活时长也是借来的资源

- [ ] `tests/test_133_the_first_windowless_host.py:798-805` 那第二半（「同一份凭据收第二次 ⇒ GONE」）改成判**承诺**：不许有第二次动手，并且那三种「什么都没做」的结局（`GONE` / `SOMEONE_ELSE` / `UNKNOWN`-因为尸体拒绝被终止）**各自被点名**、各自算「没动手」；严格的那一半（`COLLECTED` 或任何一次真动手 ⇒ 红）留着。
  - 现场（快档 -j 8）：`AssertionError: 'unknown' != 'gone'` / `pid 190716 could not be terminated (Win32 error 5), so nothing was collected`；机制与读数见 `census/load-verdict-inventory.md` 的「补记」那一节。