# 09: 便携包验收

**What to build:** 在一台剥掉 PATH 上 Qt 与 Python、清空 MMDM_* 的机器上，解压出来的便携包能打开菜单命令、弹出原生对话框并完成会话写入；包内 Qt 与 PySide6 是同一版本。

**Blocked by:** 01, 02, 08

**Status:** ready-for-agent

- [ ] 包内的 mmdm_gui 能 import PySide6 并报告 6.11.2。
- [ ] 包内跑一条替换了对话框的菜单命令，会话与文件结果与开发版一致。
- [ ] 原生模态开着时端口与键位表让路；离屏跑不挂。
- [ ] manifest 与许可含 PySide6/shiboken，包内 Qt 与 PySide6 版本一致。
