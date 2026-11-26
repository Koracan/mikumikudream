# 12: 死辅助与死值清扫

**What to build:** 删掉只有声明与定义、没有调用者的辅助；一次性扫描"声明了却没有任何发起点"的闭集取值，删掉或补上唯一的发起点。扫描是一次性动作，不落成常驻判据。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 没有调用者的辅助删净（含声明）
- [x] 扫描结果逐条处置：删掉或补发起点；通过别的名字发的没有被误删
- [x] 声明里的取值清单与实际可发的值一致
- [x] 没有新增判据来维持这件事

## Comments

- 2f3c353c the one-time scan deleted 122 helpers nothing called, the dead structs and the write-only members (four files removed), left every closed-set value in place because each is emitted, and deleted the two dead pieces a closed set carried: a name table nothing rendered and a parse entry nothing parsed.
