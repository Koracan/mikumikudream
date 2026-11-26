# 09: 闭集规则扩到界面层，两处取值清单由名字表生成

**What to build:** 把"闭集文本不许写第二遍"扩到界面层；语言那一格的清单由"这一版有哪几种语言"生成，面板那一格的清单由面板名字生成。

**Blocked by:** 07

**Status:** resolved

- [x] 规则覆盖界面层；规则跑全树绿
- [x] 两处取值清单由既有来源生成，声明里不再有手写的清单
- [x] 语言那一格接受读数报告的每一种语言、拒绝清单外的；面板同理
- [x] 加一种语言或一个面板只改一处

## Comments

- b730c8cf the closed-set rule now covers src/gui, and the language and panel cells are generated from their one source each (the supported-language table and session::app_panels); the dock and key cells came along, with the readings' values and the exit codes unchanged.
