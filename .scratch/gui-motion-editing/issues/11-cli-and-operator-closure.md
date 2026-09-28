# 11: CLI 与算子闭环

**What to build:** 不用 GUI 就能完成一次完整的 FK→IK→编辑→烘焙→导出。

**Blocked by:** 10

**Status:** ready-for-agent

- [ ] 全部 FK↔IK 操作可从 Python API 与 CLI 调用；GUI 不存在也能跑完一次完整编辑
- [ ] 仓库里有一个可运行的脚本示例，把「转换 → 改一帧的目标 → 烘焙 → 导出」串起来
- [ ] 每一步的失败都用非零退出码表达，并点名是哪一步
