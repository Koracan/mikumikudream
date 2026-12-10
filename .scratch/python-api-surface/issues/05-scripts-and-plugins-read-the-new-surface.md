# 05: 内置脚本与插件走上新表面

Parent: ../spec.md

**What to build:** 内置脚本树与插件改走 mmdm.ops；mmdm.command 改名 mmdm.callback，14 个菜单行与插件那一处调用跟改。菜单落地与插件行仍各是一次撤销的一步，失败仍在窗口报一次。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 内置脚本树与插件里不再出现 invoke_operator 与 mmdm.command
- [ ] 菜单行触发的脚本仍按一步撤销落地，失败在窗口报一次
- [ ] 插件行与插件加载相关的用例全绿

