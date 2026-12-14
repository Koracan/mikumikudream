# 05: 内置脚本与插件走上新表面

Parent: ../spec.md

**What to build:** 内置脚本树与插件改走 mmdm.ops；mmdm.command 改名 mmdm.callback，14 个菜单行与插件那一处调用跟改。菜单落地与插件行仍各是一次撤销的一步，失败仍在窗口报一次。

**Blocked by:** 02

**Status:** resolved

- [x] 内置脚本树与插件里不再出现 invoke_operator 与 mmdm.command
- [x] 菜单行触发的脚本仍按一步撤销落地，失败在窗口报一次
- [x] 插件行与插件加载相关的用例全绿

## Comments

分支 `pas-05`（`b982c12b`、`ed2fd29a`），合并进 main 为 `13cea922`。18 个脚本文件 34 处 `invoke_operator`
改走 `mmdm.ops`（动态名字用 `getattr`），`mmdm.command` → `mmdm.callback`（commands.py 14 行、mmdm_plugins.py、
模块入口表、kCommandApi 与 kModuleDoc），`undo_group` 的 docstring 补上 `@mmdm.callback` 那句不对称说明。

集成读数（main `ec831e0b`，合并 04、05、07 之后）：fast 719/719 绿，self-test 392/392 绿。
本支单独跑时 26 例红，全部是票 04 的观察者接缝（记录打在 `mmdm.ops` 的函数上，而当时产品脚本还写着旧入口），
与 t04 合并后转绿；这不是产品回归。

偏差：

- 越界两处，经调度方授权的最小改动：`tools/package_docs/api_doc.py` 的段元组与标题改成 `scope and callback`、
`api_doc_prose.md` 第 26/27/32/40 行的标题、skill 标记、`{{module_entry:callback}}` 与示例装饰器。
- `src/python_scripts/mmdm_ik/switch.py` 的 `Refused = mmdm.ContextRefusedError` 先留着：四个旧类票 11 才删，
今天靠它让拒绝仍是裸句子、进程退出码仍是 2。票 11 删类时这一处要跟着换。

备注（并入票 11）：`api_doc_prose.md` 第 78 行与第 87 行还有两处 command 字眼，留给散文重写那一票。
