# 01: 用例适配器收成一份

Parent: ../spec.md

**What to build:** 用例树里抄了 102 份的算子调用适配器收成一份共享的，做法照 window_face_support 的先例；顺手把 6 处直连旧表面的地方（一条算子跑一次的 runner、控制端口内联脚本、菜单行猴子补丁、pmm 导入间谍、无窗口启动器的入口答复、两模型工程夹具）收到同一份上。产品一行不动，168 个用例模块的断言一行不动。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 用例树里从算子答复取 ok / data / error 的适配器只有一份
- [ ] 上面 6 处不再自己碰 invoke_operator
- [ ] 适配器交出的键覆盖各文件今天用到的那些（ok、data、error，失败时带句子），没有旁路
- [ ] 168 个模块的断言未改，fast 档全绿

