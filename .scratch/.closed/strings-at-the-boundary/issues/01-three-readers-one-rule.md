# 01: 一条决定：文本按读者分三档

**What to build:** 把这次讨论的口径写成一条决定：文本的三种工作（身份、诊断、呈现）各住一处；身份是 enum 加类型化参数，文本永不当身份；诊断是英文接口文本，永不进翻译目录；呈现只住界面层，按 key 取。三条约束写进去：两套渲染互不读对方、两边对同一 enum 都是全函数、文本只在入口解析一次。目录表头那句判词改成指向这条决定，不再自成一处。

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] 决定里说清三档与它们的判词，且每一档都有一个可判的例子
- [x] 目录表头不再重复判词，只指向这条决定
- [x] 决定里写明两个被否掉的替代：让英文句子当翻译 key；为全部诊断引入 message id
- [x] 不新增注释，不引用票号

## Comments

- 9a8060c2 written as docs/adr/0048-text-is-split-by-its-reader.md. The catalog header now only points at it, and the build doc no longer restates the criterion.
