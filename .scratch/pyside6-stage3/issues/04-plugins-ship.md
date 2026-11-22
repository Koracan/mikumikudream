# 04: 插件随包走

**What to build:** 仓库根的 `plugins/` 是源：构建时整份拷到 exe 旁（与 `python_scripts` 同一条 custom target 的形状），便携包从同一份收进包根。user 模式下数据根搬去用户目录，解析器仍能在 exe 旁找到随包插件。文档写清三个位置：源、构建产物、包内。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] `mise run build` 之后 `build/plugins/` 是仓库根的整份拷贝
- [ ] `mise run pack` 出来的包里有 `plugins/`，解包后窗口能加载里面的插件
- [ ] 用 `MMDM_DATA_MODE=user` 启动时，随包插件仍然被找到（exe 旁那份）
- [ ] 数据根与 exe 旁同名时数据根优先，stderr 点名
- [ ] 包里文档说清插件放哪、怎么加、为什么改完要重启
