# 03 第三方兼容：vendored 树在 clang-cl 下编得过

**要建的**：按上一张票的清单，让全部目标在 `clang-cl` 下 0 error，同时今天的 `cl` 也仍然绿。
两处已知卡点：vendored Bullet 2.76 的一处窄化（一条只对该目标生效、且只在编译器是 clang 系时
给出的编译选项即清零），以及同一个库里三处一元负号的重载歧义（加显式 `static_cast<float>`，
语义零变化，与 vendor manifest 和校验脚本同一次提交）。`clang` 暴露出来的产品代码瑕疵
正经修掉，不加全局静音 define。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] `clang-cl` 下全部目标 0 error（缓存关，便携构建配置也跑一次）。
- [ ] 窄化选项只作用于 vendored Bullet 的目标；仓库级编译选项未变。
- [ ] 三处一元负号的补丁是语义零变化的，vendor manifest 与校验脚本在同一次提交里更新，校验绿。
- [ ] `cl` 上仍然全绿（补丁与选项都不改变 `cl` 编出来的东西）。
- [ ] 产品代码的 warning 修掉且没有新增全局静音 define；third_party 的 warning 不动。
