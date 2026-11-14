# 11e: 最后一个 `__TO_REMOVE` 的垫片——`src/eval` 不再从旧层拿东西

**What to build:** `src/core/__TO_REMOVE_operator_call.{h,cpp}` 是迁移期留下的垫片，名字里就写着它该死：它装着旧层的借条类型（`ReadingContext`、`WritingContext`、`LandTheEdit`、`TheEdits`）。而 **`src/eval`（活层）仍 include 它，也仍 include `operators/operator_call.h`**：

```
src/eval/motion_edit.h:5   #include "core/__TO_REMOVE_operator_call.h"
src/eval/motion_edit.h:8   #include "operators/operator_call.h"
```

这是**三个旧目录之外唯一**还在 include 旧层的地方（技术负责实测：`git grep -l '#include "session/|operators/|render/' -- src | grep -v 三个旧目录` 现在只剩这一个文件）。11c 要能纯删除，就得先把它清掉。

**Blocked by:** 11d

**Status:** ready-for-agent

## 先量，再动手

1. 垫片里的每个类型，谁在用：`ReadingContext`、`WritingContext`、`LandTheEdit`、`TheEdits`、`TheEditThisCall`、`missing_interface_layer_reason`。
2. 逐条判：`src/{session,operators,render}` 之外的读者是谁、读的是哪一个类型。
3. 结论只有三种落法：**搬**（活读者要的，进 `eval` 或新层）、**删**（只剩旧层读者）、**留**（若确实有活读者且无处可搬——**那就停下来告诉我**）。

## 判据

- [ ] `git grep -l '#include "session/\|#include "operators/\|#include "render/' -- src | grep -v '^src/session/\|^src/operators/\|^src/render/'` **为空**
- [ ] `src/core/__TO_REMOVE_operator_call.h` 不存在（或报告里说明它为什么必须留下、谁在读它）
- [ ] `--api-json` 72 / 111 与改动前**逐字节相同**；器械 `steps=483 failures=0`；fast 134；**self-test 383**；full 196；pack 绿
- [ ] 旧三个目录 `git diff --stat` **空**
- [ ] 报告写明：每个类型搬去哪 / 为什么删 / 谁接替了它

## Comments

为什么这一票不能并进 11c：11c 要能一眼审成“只删不改”。而这一票是**判断 + 搬家**——它要回答“这些借条类型还有没有人要”，那是需要读代码、可能推翻票面的活。
