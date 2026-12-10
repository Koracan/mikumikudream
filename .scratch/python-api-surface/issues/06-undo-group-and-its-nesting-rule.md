# 06: 撤销的一层叫 undo_group

Parent: ../spec.md

**What to build:** scope() 改名 mmdm.undo_group()，叙述只说一次撤销的一步。已经开着一步时再开报错，而不是悄悄加入；@mmdm.callback 包住的函数在已经开着的一步里加入，不报错。这处不对称写进 docstring：前者是用户的选择，后者是菜单行、插件行、脚本收尾本来就有的那一步。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 一条脚本用 with mmdm.undo_group() 把两次写落成一步撤销
- [ ] 一步里再开 undo_group 报错，且这一层照旧收尾、没有留下半格
- [ ] 一步里调用 @mmdm.callback 包住的函数不报错，它写的东西进这一层
- [ ] 三条各有用例

