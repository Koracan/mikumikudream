# 21: 其余十个模块的接口文本改英文

**类：** A（产物字节不变；被钉着的文本变）
**档位：** 必须做（一条能一次做完的小票）
**来源：** spec 的「语言」；三分法与实测数字见 spec 的 Further Notes。

**What to build:** src/gui 与 src/fixtures 之外那十个模块里属于接口文本的中文字面量改成英文：约六十条，集中在 flag 越界的拒绝文本、Python 运行时选择与数据目录的报出、读侧与报告侧的点名信息。其中最贵的是 flag 越界那一族——它被「同一个非法组合在所有入口给出同一个结论」这条判据逐字钉着，而且是 Python 拒绝类型的文本来源。

**Blocked by:** None (can start immediately；票 03 已合入)

**Status:** claimed（2026-10-04 派工：分支 `t21-rest-modules-interface-text-english`，工作树 `.dsh/wt/wt-modules-english`）

- [ ] 十个模块里含中日韩字符的字面量逐条分成接口文本与数据两类；数据类进票 23 的 allowlist 并逐条写理由
- [ ] flag 越界的拒绝文本：命令行、Python 拒绝类型、交互入口三处逐字相同的英文（必须是同一次改动，不许只翻一处）
- [ ] 数据目录与 Python 运行时那两条报出改英文，且判据同步（它们本身是「数据真的落在那儿」的判据出口，行为不许变）
- [ ] 快档与全量档全绿；产物字节与退出码一律不变
- [ ] 反证：只翻三处中的一处，那条「逐字相同」的判据必须红

## 边界

**归本票：** src/cli、src/core、src/eval、src/export、src/io、src/operators、src/physics、src/report、src/runtime 下的接口文本字面量，以及比对它们的判据文本。

**不碰：** src/gui（票 20）；src/fixtures（票 22）；界面文本（票 13）；整树判据（票 23）；任何量、退出码、产物字节。