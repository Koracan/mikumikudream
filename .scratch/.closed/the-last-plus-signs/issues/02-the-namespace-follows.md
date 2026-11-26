# 02: 前置：命名空间与包含路径跟着改

**What to build:** 整体改名：约五十七处包含、约六百五十处限定名、十四处写入器包含；删掉上一个提交留的别名。这一张只含替换。

**Blocked by:** 01

**Status:** resolved

- [x] 限定名与包含路径全改，别名删净
- [x] 编译器兜住了每一处遗漏（构建绿）
- [x] 名字说的是它真住的地方：最底层的那一层用不带限定前缀的写法
- [x] 没有行为变化

## Comments

- a7494d1a the namespace and the include paths followed (76 files), the alias and the forwarding headers are gone, and no header under src/core reaches into src/io any more.
