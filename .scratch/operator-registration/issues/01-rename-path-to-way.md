# 01: 把"路"这个词统一成 way

**What to build:** 代码里"一次调用走哪条路"只剩一种写法：类型叫 `Way`，位集叫 `Ways`（`kWayExecute` / `kWayInvoke`），会话声明表里参数的适用域那一格叫 `ways`，那三个位常量改成 `kOnTheSessionWay` / `kOnTheHeadlessWay` / `kAsAPinOnTheSessionWay`。规则：代码里 `path`/`paths` 只表示文件路径；中文注释里的"路"不动。

这是一次 wide refactor（机械替换，编译器找齐），单独成一票，好让后面每一票的红只指向一件事。

**Blocked by:** None（可立即开始）

**Status:** ready-for-agent

- [ ] 类型 `Way` 替换原 `ExecutionPath` 的全部引用；两个值改名后全仓编译通过
- [ ] 参数的适用域那一格与三个位常量改名；同一行里不再出现"字段叫 paths、参数名是 path、常量叫 Path"这种挤在一起的写法
- [ ] 行为零变化：机读出口的 stdout、每个算子的帮助、每条拒绝的文本逐字节不变（动手前抓一次快照，改完对照）
- [ ] 那条把三个常量名当字面量读源码的既有判据同步更新（否则它会假红），并仍然只认这一处
- [ ] 快速档全绿
