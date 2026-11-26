# 03: 界面层用它读答案

**What to build:** 删掉"从答案文本里取格"的扫描器，界面层读答案改用同一份读法；属性面板那一行问题与名字格从此显示完整的一整句。

**Blocked by:** 02

**Status:** resolved

- [x] 扫描器删净，界面层不再有第二份取格逻辑
- [x] 带引号、花括号、星平面字符的名字与诊断显示完整
- [x] 每次刷新读到的值与改前一致；答案字段集不变
- [x] 每次刷新仍是解析一份小文档；读数体量变大时出同一次跑内两臂的 bench 读数留痕，不设红绿

## Comments

- 2bf1d880 the cell-taking scanner is gone; the panel reads its answer through the one reader, so a bone named go"al{1} plus a star plane character now shows whole where it used to be cut at the quote, and every answer's values and field set are unchanged.
