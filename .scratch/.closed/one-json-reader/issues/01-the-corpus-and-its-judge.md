# 01: 一份 JSON 案例集与它的判词

**What to build:** 一段随时能跑的差分判词：一份覆盖边角的案例集，一条内部算子（读一段文本、答一个有确定形状的回声），判词用仓库已钉住的 CPython 的 json。这张票交付的是"我们能证明读法对不对"，不是新的读法。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 案例集覆盖：空文档、只有空白、尾随字节、BOM、未闭合的串/对象/数组、控制字符、全部转义、代理对与孤立代理、星平面字符、非法 UTF-8 的几种形状、超长整数、1e400、深层嵌套、重复键、键不是字符串、"truex" 这类字面量前缀
- [x] 判词以 CPython 的 json 为准；我们刻意更严的那几条（非法 UTF-8、重复键、整数溢出）单列成"我们更严"的期望，不混进"我们同意"
- [x] 一条命令跑起来；不一致时点名到案例与位置
- [x] 那条内部算子不是对外承诺的可见条目

## Comments

- 1ce58493 the case corpus, the internal json_echo operator and the CPython judge land: 109 cases in 20 families, one command (mise run test --tier self-test --pattern test_148*), a wrong expectation reddens it naming the family and the case, and the operator answers visible=false.
