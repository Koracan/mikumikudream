# 04 集成验收（tech lead 自己跑，不外包）

Status: blocked
Type: task
Blocked by: 01, 02, 03

## 目标

1. 在 master 上按顺序合并 01（修复）与 02（判据）；冲突由**拥有那条分支的 agent** 解。
2. mise run build + mise run test（快档）绿；收尾时 mise run test --tier full，贴结果文件路径。
3. 独立复核（不看实现者的结论）：
   - 真资产 + bow.vmd：髪/ﾈｸﾀｲ 的位置今天恰好 0 —— 修后必须动，且稳态下垂；
   - MMD 采集（票 03）与修后的形状并排记下来，回答「方向对不对」；
   - 窗口探针与 CLI 在同一帧上同类结果（ADR-0017）；
   - 被记账字节（physics_probe / --synthetic / physics_selftest 的 sha256）逐条对账。
4. 清理工作树。
