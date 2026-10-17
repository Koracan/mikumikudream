# 03 真值：真 MMD 在 bow.vmd 上对髪 / ネクタイ 做了什么

Status: ready-for-agent
Type: task
Blocked by: —
Owner: 采集分支 impl/hang-oracle（工作树 .dsh/wt/hang-oracle）

## 目标

用户说「MMD 里自然下垂」。这句话必须变成**一份可以复核的观测**，而不是一张截图。

要回答的唯一问题（测量，不是猜测）：

1. 在真 MMD 上，髪 / ﾈｸﾀｲ 这些 **mode 2** 的骨，**世界位置**在弯腰姿态下有没有变（相对同一帧的 FK/建模姿态）？
   如果变了，变成什么形状（逐骨的世界矩阵 / 链的连接方向）？
2. 用同一次运行里的**对照臂**把「物理做的」和「模型自带的」分开（例如物理开 / 关、或换帧）。

## 工具与硬规则

- 唯一实现是 tools/mmd_harness/，配方在 tools/mmd_harness/README.md，用法与陷阱在
  docs/agents/mmd-harness.md。**先读它们再动手**，不要自己写一套驱动。
- 安装路径从不猜（--install 或 $MMDM_MMD_INSTALL），桌面锁必须持有并释放，安装必须逐字节还原，
  每一趟都留 run.json provenance。失败也是结果 —— 把 traceback 与截图留下。
- **同一时刻只有你能碰桌面**：本票不许与其它票并行跑 MMD。

## 交付

- 产物住 .dsh/tmp/hang-oracle/（不进库）：oracle.jsonl、run.json、provenance.json。
- 一份**能进库**的观测报告：.scratch/physics-hang/evidence/mmd-bow.md（只有你写这个文件），
  内容含：输入 sha256（miku.pmx / bow.vmd）、采集器 sha256、生效设置、逐骨读数与**它的解释**、
  以及「这一份观测支持 / 推翻了 spec 里哪一条机制」。原始 jsonl 路径与 sha256 写在报告里。
- 若真 MMD 只读到帧 0（物理没跑）或采集失败，**如实报**，并把失败形态与已经排除的候选写进报告。

## 边界

- 不改 src/**、tests/**、assets/**；只写上面那两个位置。
- 报告里不许有猜测当结论；推测必须标注「推测」并给出你要怎么验。

## 验收（本票）

- 报告里有一个可复核的数字：mode-2 链的**位置**在 MMD 上到底动没动（给出量法与原始值）；
- install_restored / provenance 齐全；
- 提交（分支与 sha 回报）。
