# 01: 一次整跑只有一份结果：stdout 收成三行，完整结果写文件

**What to build:** runner 自己把完整结果写进 build/test-results 下按 UTC 命名的文件（按模块名排序），stdout 只留结论与失败点名；`--verbose` 保留今天的输出。串行就有用，且是后面所有并行聚合的地基。

**Blocked by:** None（可立即开始）

**Status:** ready-for-agent

- [ ] runner 自己写结果文件（UTC 时间戳命名），不再依赖人手 shell 重定向
- [ ] 文件头含：tier、jobs、pattern、被测可执行文件路径与 mtime、陈旧检查结论、UTC 时间、本次负载前提
- [ ] 文件体按**模块名排序**，每模块一节：逐用例一行 PASS / FAIL / SKIP + 失败与出错的完整 traceback + skip 逐条（用例名 + 理由），内容与今天 verbosity=2 的 stdout 等价
- [ ] stdout 只剩：一行 INFO（tier / jobs / 耗时）+ 一行通过-失败-跳过计数 + 一行结果文件路径 + 每条失败与出错的点名行（用例名 + 第一行理由）+ skip 计数与"逐条在文件里"的归属声明
- [ ] `--verbose` 恢复今天的 verbosity=2 stdout（纪律要求的取证通道）
- [ ] 退出码语义不变：0 = 全通过；1 = 有失败或出错；2 = 陈旧二进制、参数错误、找不到被测 exe
- [ ] 测试纪律里 skip 那一节改成新契约（逐条理由的去处 + stdout 的归属声明）
- [ ] 反证：结果文件不写、或模块顺序乱、或丢掉一条 skip 记录 ⇒ runner 的新测试必须红，且红里点名是哪个文件、哪条记录
- [ ] 既有的两套 runner 测试（陈旧守卫那套、test.bat 桩那套）跟到新 stdout 形状后仍然全绿

## 为什么

结果现在只活在 stdout：整跑日志是人手重定向出来的（末尾那行 SUITE_RC 不是 runner 打的），于是"一次跑过"这件事没有可复核的产物，也没法比较两次。格式统一是"让结论可查"的最小一步，而并行聚合必须先有一个稳定的落盘形状——所以它排第一。
