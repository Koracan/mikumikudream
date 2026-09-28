# 12: Qt 获取与构建集成

**What to build:** 换一台机器也能按钉死的版本把 Qt 装出来并构建出窗口程序。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 脚本按**钉死的 6.11.2**、win64_msvc2022_64、--archives qtbase 安装 Qt；aqtinstall 自身也钉版本
- [ ] 从零构建可复现（含第三方许可文本）
- [ ] THIRD_PARTY_NOTICES 增加 Qt 条目（版本、SPDX、许可路径与哈希、附加条款）；发布包附 LGPL-3.0 与 GPL-3.0 全文，并提供 Qt 源码获取路径
- [ ] 构建默认走 /MD（与 Qt 一致），Debug 配置同样成立
- [ ] 不改动 Qt 自身；若将来必须改，修改必须公开
- [ ] 反证：篡改 Qt 版本号或 --archives 集合时，构建必须红
