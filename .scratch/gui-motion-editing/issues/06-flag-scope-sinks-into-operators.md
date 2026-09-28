# 06: flag-scope 守卫下沉到算子层

**What to build:** 让「这个算子不接受这个开关」在算子层判定，而不是只在命令行前端——GUI 与 Python 走同一条路。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 算子在注册时**声明**自己接受哪些 flag
- [ ] 校验发生在 execute 入口：从 CLI 调用、从 Python 调用、从 GUI 调用得到同样的拒绝与退出码
- [ ] 反证：把某个算子的声明删掉，测试必须红
- [ ] 现存的 flag 适用范围表不再需要 CLI 前端那份守卫（或明确只剩展示用途）
