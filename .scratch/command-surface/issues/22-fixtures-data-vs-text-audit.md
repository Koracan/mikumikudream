# 22: src/fixtures 的数据与文本审计，并把接口文本改英文

**类：** A（硬要求：产物字节逐位不变）
**档位：** 必须做（最容易误伤的一块）
**来源：** spec 的「语言」与 Further Notes 的三分法。

**What to build:** src/fixtures 里有 634 个含中日韩字符的字面量，但这一块混着两种东西：一种是我们自己写的诊断与报告行（该改英文），另一种是会写进产物字节的名字——fixture 的模型名、骨名、材质名、形态名，例如 全ての親 地面 落下物 材質 単体落下 テスト押上 壊れた剛体。后者不是我们的文本，它是 MMD 语义里的名字（全ての親 就是 MMD 的根骨名），改它就是改产物字节，会连带 assets/fixtures 的清单 sha256 与 oracle 的 provenance 全要重锚。本票先把两者逐条分清，再把文本那一类改成英文。

**Blocked by:** None (can start immediately)

**Status:** claimed（2026-10-04 派工：分支 `t22-fixtures-data-vs-text-audit`，工作树 `.dsh/wt/wt-fixtures-audit`）

- [ ] 634 个字面量逐条归类完（文本 / 数据），数据类每一条都进票 23 的 allowlist 并写一句理由（它是什么、为什么不能翻）
- [ ] 核心判据：改完之后，同一 exe 加同一输入产出的 fixture 字节逐位不变（这是本票的验收中心，比「英文对不对」重要）
- [ ] 文本类改成英文，判据里比对的期望文本同步；数据类的名字一个字符都不动
- [ ] assets/fixtures 的 manifest 里的 sha256 一条都不需要重锚；oracle 的 provenance 也不需要
- [ ] 反证：故意把根骨名翻成 root，fixture 产物的字节必须变，上一条必须红（证明这条判据真的在看着数据）
- [ ] 反证：故意留一条中文诊断不改，票 23 的整树判据必须红

## 边界

**归本票：** src/fixtures 下的字符串字面量、assets/fixtures 与 assets/oracle 的记账（只读核对，不重锚）、tests 里比对 fixture 诊断文本的期望。

**不碰：** 任何写进产物字节的名字（那是本票要保护的对象）；fixture 的形状与内容；票 23 的判据实现（本票只向它登记 allowlist 条目）。
