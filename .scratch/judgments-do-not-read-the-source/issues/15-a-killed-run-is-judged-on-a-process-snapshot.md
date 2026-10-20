# 15: 杀完之后读进程表，没等到事件

**What to build:** `tests/test_run_all_subtree.py` 的 `test_a_killed_run_leaves_no_window_behind` 在 `-j 12` 的一次自检跑里红过一次（"the run was killed, and what the run started was still there afterwards: pid … (mmdm_gui.exe --port 0) is still in the process list"），前后两趟完整自检档都绿。它读的是进程表那一刻的**快照**，而它要判的事件是"窗口进程已经不在"——两者之间没有等待，于是这条判据的结论取决于机器当时多忙。要么给"进程消失"这件事一个有上界但由构造保证的等待（等到事件或到一个明确的失败点，且等待本身不读时长），要么换一个由产品自报的事实（子进程退出码/作业对象收回）。

**Blocked by:** 无

**Status:** ready-for-agent

- [ ] 反证：把被杀那一侧改成"故意留一个还在的进程" → 判据稳定红并点名
- [ ] 正控：正常杀 → 连续 10 次都绿（`-j 12` 下也算）
- [ ] 判据不再以"某一瞬间的进程表快照"作为结论，理由写在票面的 Comments 里
