# 17: 窗口程序起不来平台插件时要自己报一句并退出，不许挂在一个消息框上

**What to build:** `mmdm_gui.exe` 在 `QT_QPA_PLATFORM` 指着一个起不来的平台时，今天走的是 Qt 自己的致命路径：它弹一个原生消息框（标题 `mmdm_gui`，正文 "This application failed to start because no Qt platform plugin could be initialized..."）然后**等人点确定**。两个后果：一、用户双击一个装坏的版本时看到的是一个要人手动关掉的框，不是一句解释；二、测试机器上任何重定向了 stdout/stderr 的子进程都看不见控制台，于是那个框一直等下去，整块判据永远不结束（运行器的停滞检测 360 秒后把 30 条判据记成未判定，整跑没有判词）。

改成：建 Qt 应用之前先看 `QT_QPA_PLATFORM`（以及插件目录里有没有对应的 `q<name>.dll`），认不出就自己打一句（英文，点名它要的平台与它找过的目录）并以非零码退出，绝不进 Qt 的致命路径。命令行那一半与窗口那一半用同一句话。

**Blocked by:** 无

**Status:** ready-for-agent

- [ ] 反证：`QT_QPA_PLATFORM=no-such-platform-at-all` 下窗口程序立即退出（非零）并打出那句话，不出现任何窗口；把 stdout/stderr 重定向到管道也一样
- [ ] 正控：正常平台下窗口程序照旧起来；`--api-json` 那一半的读数一个字节不变
- [ ] `tests/test_128_two_python_exports.py` 里那条对照臂按新行为恢复：它读产品自己那句话（原来读的是"起不来"这件事，而那是 Qt 的致命路径，不是产品的行为）
- [ ] 射程写清：它判的是"装坏的版本给出一句解释并退出"，不判 Qt 内部
