# 16: lint：算子链路不许用加号拼文本

**What to build:** 给源码卫生那条 lint 加两件事：算子链路与读数装配上不许用加号或累加拼文本；闭集的文本取值必须来自它的名字函数或名字表，不许在实现里写第二遍字面。规则要有词法（只判代码段，不判注释与 raw string）、有分得开的退出码，并且扫到的文件少于下限时红。

**Blocked by:** 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15

**Status:** resolved

- [x] 规则跑全树是绿的；人为写一处加号拼文本、一处闭集字面，各自被点名到行
- [x] 注释与 raw string 里的同样文本不误报
- [x] 扫到的文件少于下限时红，而不是悄悄变干净
- [x] 规则与源码卫生那条共用一套调用方式（--all / --staged），并进同一条 lint 任务

## Comments

- bdfc2535 added two rules to scripts/lint/source_hygiene.py, judged only on src/operators/ and src/session/. text-plus catches a plus sign whose adjacent operand is a literal and a += whose right side begins with one; closed-set-literal catches a param_text local compared with a literal and a parameter value cell typed as a comma-separated literal. Both reuse the existing lexer through a masked view, so comments, raw strings and literal interiors are never judged. Same three calling ways, same output shape, same 0/1/2 exit codes, and a new floor of 20 files under the two directories so a scan that read nothing is exit 2 rather than green. The two old rules are unchanged.

- Why the second rule anchors on code shape rather than on the words in every name table: the same word is two different facts in two places (camera is a row kind, an operator name and a camera source; text is a parameter type and a file encoding). A word matcher would have produced tens of false hits on this very tree, and a rule that cannot tell facts apart gets switched off.

- Fed the pre-refactor blobs, the rules fire: view_writes.cpp 58 hits, writing_family.cpp 28, gizmo.cpp 51.

- The new floor first made one existing self-test case fail, and the fix is in the product: the whole-tree entry now reports every floor it could not read in one line instead of stopping at the first, so a tree that is missing both the operator sources and the spec text says both. Test 38 is green again with its own assertion unchanged.
