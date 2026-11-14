# 26: 五处文本还把一步叫"手势"

**What to build:** 产品的帮助与拒绝文本里还有五处把撤销的一步叫"手势"（gesture）。手势这个机制在票 09 删掉了，一步现在是**一层作用域**（一次调用，或一整段脚本）。文本说谎就是第二份事实。

**Blocked by:** None

**Status:** ready-for-agent

- [ ] `keymap` 的帮助文本
- [ ] `move_model` 与 `delete_model` 的说明
- [ ] 曲线写拒绝那一句
- [ ] `timeline_edit` 里模型挪位那条 INFO
- [ ] 逐处改成"一次调用 / 一层作用域"的说法；英文；不引用文档
- [ ] 判据：若某句被判据钉住，改判据里钉的那句（**只改文本，不改期望的行为**），贴 `git diff` 原文

## Comments

票 10 只改了自己这条路上的两句（撤销拒绝 + 撤销答案），其余留在这里。`docs/glossary/scene-editing.md` 已经在票 10 里改过，不含"手势"。

